"""
퀀트 점수 상대평가용 — 시장(KR/US/ETF)의 **전 종목** 지표 분포를 스크리닝 표에서 만든다.

── 왜 스크리닝 표인가 ─────────────────────────────────────────

예전에는 '한 번이라도 조회된 종목'(펀더멘털 캐시)마다 2년 시세·재무를 다시 모아 분포를 만들었다. 운영에서 재 보니
미국은 스무여 개, 국내는 열댓 개였다 — 백분위가 3.6~12.5점씩 뛰었고, 대형주끼리 견주느라 애플·MS 가 C 였고,
남이 새 종목을 조회하면 분포가 바뀌어 내 종목 점수가 움직였다(점검: 사용자 "퀀트점수 기준 개선할 거 있는지
알아봐줘"). 그 일 자체도 종목마다 2년 시세를 받는 무거운 배치였다.

스크리닝 표에는 이미 시장 전 종목(국내 약 2,600·미국 약 5,000)의 PER·PBR·ROE·마진·부채비율·성장률·수익률·
200일선·변동성이 있다. 그것으로 분포를 만든다 — pandas 로 몇십 ms 다. 표본이 모자란 지표는 고정 기준으로 매긴다.

── 담는 것 ───────────────────────────────────────────────────

  {"v": 3, "built_at": 초, "label": "미국 상장 주식", "n": 종목 수,
   "market": {지표: {"q": 분위수 201개, "n": 표본 수}},
   "sector": {업종: {지표: {"q": [...], "n": ...}}},          # 업종 안 비교 지표만(SECTOR_RELATIVE_METRICS)
   "scores": {지표: 종목마다 지표 점수(quant_score.점수_싸기)}}  # '상위 N%' 를 같은 지표·가중치로 재는 데 쓴다

분위수 201개(0.5% 간격)면 백분위가 0.5점 안으로 맞고, 전 종목 값을 다 담을 때보다 수십 배 작다.
작을수록 좋은 지표의 0 이하 값(적자 PER·자본잠식 부채비율)은 분포에서 뺀다 — 넣으면 '가장 싼 값' 이 된다.
금융업의 부채비율, 자본잠식인 종목의 ROE 도 뺀다 — 한 종목을 매길 때 안 보는 값이다.

판 2 는 지표 점수 대신 팩터 점수(factors)를 담았다 — 사용자가 지표를 골라 쓰면 무리와 내 종목의 지표가 갈렸다.
새 판을 지을 때까지는 그것으로 견준다(quant_score._우주).

── 언제 짓나 ─────────────────────────────────────────────────

표가 다 찼을 때만 — 서버가 막 뜬 뒤에는 미국 표가 몇백 줄로 시작해 몇 시간에 걸쳐 차는데, 그때 지으면 대형주만의
분포가 된다. 앞서 지은 분포(DB)의 80% 이상이고 시장별 최소(최소표) 이상일 때만 새로 짓고, 아니면 앞 분포를 쓴다.
일배치(scheduler)와, 분포가 6시간 넘게 묵었을 때 요청이 뒤에서 한 번 부른다.
"""
from __future__ import annotations

import asyncio
import logging
import threading
import time

from app.core.cache import cache as mem_cache
from app.core.lazy_modules import np, pd
from app.db.database import SessionLocal
from app.models.stock import QuantPercentileCache
from app.services.quant.quant_score import (
    METRIC_DEFS,
    MIN_PERCENTILE_SAMPLES,
    MIN_SECTOR_SAMPLES,
    SECTOR_RELATIVE_METRICS,
    _0도_값,
    _표에서,
    _한달뺀,
    금융업인가,
    점수_싸기,
)

log = logging.getLogger(__name__)

분포판 = 3
#: 읽어서 쓰는 판 — 옛 판(2)은 새 판을 지을 때까지만(분포 가 뒤에서 새로 짓게 맡긴다)
읽는판 = (2, 3)
#: 이만큼 종목이 있어야 분포를 짓는다 — 서버가 막 뜬 뒤의 반쪽 표로 짓지 않게
최소표 = {"KR": 1500, "US": 2000, "ETF": 100}
#: 이보다 오래된 분포는 표가 다 찼으면 뒤에서 새로 짓는다. 예전엔 6시간 — 배포 뒤 다시 받는 1년 시세(국내 1년
#: 수익률·변동성 …)가 표에 차도 분포에는 반나절 가까이 안 들어갔다. 짓는 데는 몇십 ms 라 1시간이면 넉넉하다
새로짓는주기 = 3600
분위수칸 = 200
시장이름 = {"KR": "국내 상장 주식", "US": "미국 상장 주식", "ETF": "미국 상장 ETF"}


def _ck(시장: str) -> str:
    return f"quant_dist{분포판}:{시장}"


def _db_get(market: str) -> dict | None:
    db = SessionLocal()
    try:
        row = db.query(QuantPercentileCache).filter(QuantPercentileCache.market == market).first()
        return row.data if row else None
    except Exception as e:
        log.debug(f"퀀트 분포 DB 읽기 실패 {market}: {e}")
        return None
    finally:
        db.close()


def _db_set(market: str, data: dict):
    db = SessionLocal()
    try:
        row = db.query(QuantPercentileCache).filter(QuantPercentileCache.market == market).first()
        if row:
            row.data = data
        else:
            row = QuantPercentileCache(market=market, data=data)
            db.add(row)
        db.commit()
    except Exception as e:
        db.rollback()
        log.debug(f"퀀트 분포 DB 저장 실패 {market}: {e}")
    finally:
        db.close()


def _읽기(시장: str) -> dict:
    """메모리(1시간) → DB. 읽는 판이 아니면(옛 꼴) 없는 것으로 친다"""
    d = mem_cache.get(_ck(시장))
    if d is None:
        d = _db_get(시장) or {}
        if d.get("v") not in 읽는판:
            d = {}
        mem_cache.set(_ck(시장), d, 3600)
    return d


_짓는중: set[str] = set()
_짓기잠금 = threading.Lock()


def 분포(시장: str) -> dict:
    """그 시장의 분포 — 없으면 {}(고정 기준으로 매긴다). 묵었거나 옛 판이면 지금 것으로 답하고 뒤에서 새로 짓는다
    (표가 덜 찼으면 못 짓고 지금 것을 그대로 쓴다)"""
    d = _읽기(시장)
    if not d or d.get("v") != 분포판 or time.time() - float(d.get("built_at") or 0) > 새로짓는주기:
        _뒤에서_짓기(시장)
    return d


def _뒤에서_짓기(시장: str) -> None:
    with _짓기잠금:
        if 시장 in _짓는중:
            return
        _짓는중.add(시장)

    def 일():
        try:
            새로짓기(시장)
        except Exception as e:
            log.warning("퀀트 분포 짓기 실패 [%s]: %s", 시장, type(e).__name__)
        finally:
            _짓는중.discard(시장)

    try:
        from app.core.executor import background_executor
        background_executor.submit(일)
    except Exception:
        _짓는중.discard(시장)


# ── 표 → 분포 ─────────────────────────────────────────────────

def 우주(시장: str, df: pd.DataFrame) -> pd.DataFrame:
    """분포에 넣을 줄 — 한 회사의 다른 종류 주식(_숨김), 시가총액이 없는 줄, 국내 스팩은 뺀다. ETF 는 미국 것만
    (국내 ETF 는 국내 종목으로 점수를 매긴다)이고, 시가총액 대신 시세가 있는 줄 — ETF 의 순자산(시가총액 칸)은
    종목별 야후 줄이 있는 주요 ETF(80곳 남짓)만 알아, 시가총액으로 거르면 무리가 최소(100)를 못 넘어 ETF 순위가
    영영 안 났다(운영 확인)"""
    고름 = np.ones(len(df), dtype=bool)
    if "_숨김" in df.columns:
        고름 &= ~df["_숨김"].fillna(False).to_numpy(dtype=bool)
    if 시장 == "ETF":
        if "price" in df.columns:
            고름 &= (pd.to_numeric(df["price"], errors="coerce") > 0).to_numpy(dtype=bool)
    elif "market_cap" in df.columns:
        고름 &= (pd.to_numeric(df["market_cap"], errors="coerce") > 0).to_numpy(dtype=bool)
    if 시장 == "KR" and "name" in df.columns:
        고름 &= ~df["name"].astype(str).str.contains("스팩", regex=False).to_numpy(dtype=bool)
    if 시장 == "ETF" and "market" in df.columns:
        고름 &= (df["market"].astype(str) != "KR").to_numpy(dtype=bool)
    return df[고름]


def 표지표_틀(df: pd.DataFrame) -> pd.DataFrame:
    """스크리닝 표 → 퀀트 지표 칸(quant_score.표지표 와 같은 셈을 한꺼번에)"""
    out = pd.DataFrame(index=df.index)
    for k, 칸 in _표에서.items():
        if 칸 in df.columns:
            out[k] = pd.to_numeric(df[칸], errors="coerce")
    if "return_1m" in df.columns:
        한달 = pd.to_numeric(df["return_1m"], errors="coerce")
        for 키, 칸 in _한달뺀:
            if 칸 in df.columns:
                긴 = pd.to_numeric(df[칸], errors="coerce")
                out[키] = (((1 + 긴 / 100) / (1 + 한달.where(한달 > -100) / 100) - 1) * 100).round(2)
    return out


def 자본잠식들(줄들: pd.DataFrame) -> np.ndarray:
    """표의 줄마다 자본잠식인가 — 표가 가려 둔 것(columns.잠식칸 — SEC·DART 로 낸 PBR 은 자본이 양수일 때만 있어, 그런 회사는 자본으로
    가린다)과 음수 PBR·부채비율. 한 종목을 모을 때(collect_quant_metrics)도 같은 칸으로 가린다"""
    from app.services.screening.table import 잠식칸
    잠식 = 줄들[잠식칸].notna().to_numpy(dtype=bool) if 잠식칸 in 줄들.columns else np.zeros(len(줄들), dtype=bool)
    for k in ("pbr", "debt_ratio"):
        if k in 줄들.columns:
            잠식 = 잠식 | (줄들[k].to_numpy(dtype=float) < 0)
    return 잠식


def 규칙대로(지표: pd.DataFrame, 업종: np.ndarray, 잠식: np.ndarray) -> pd.DataFrame:
    """한 종목을 매길 때 안 보는 값을 지운 지표 — 금융업의 부채비율, 자본잠식인 종목의 ROE(부호가 뒤집힌 값).
    분포에도 점수에도 이것을 쓴다(quant_score.지표점수 와 같은 규칙)"""
    out = 지표.copy()
    if "debt_ratio" in out.columns:
        금융 = np.array([금융업인가(u) for u in 업종], dtype=bool)
        out.loc[금융, "debt_ratio"] = np.nan
    if "roe" in out.columns:
        out.loc[잠식, "roe"] = np.nan
    return out


def _분위수(값들: np.ndarray) -> list[float]:
    return [round(float(x), 4) for x in np.quantile(값들, np.linspace(0, 1, 분위수칸 + 1))]


def _뜻없음(mkey: str, direction: str, x: np.ndarray) -> np.ndarray:
    """quant_score.뜻없는값 을 한꺼번에 — 작을수록 좋은 지표의 0 이하(부채비율은 0 보다 작은 것). NaN 은 거짓"""
    if direction != "low":
        return np.zeros(len(x), dtype=bool)
    with np.errstate(invalid="ignore"):
        return (x < 0) if mkey in _0도_값 else (x <= 0)


def _쓸값(x: np.ndarray, direction: str, mkey: str = "") -> np.ndarray:
    """분포에 넣을 값 — 유한하고, 뜻을 잃는 값(작을수록 좋은 지표의 0 이하)이 아닌 것"""
    return np.isfinite(x) & ~_뜻없음(mkey, direction, x)


def 백분위들(x: np.ndarray, q: list[float], direction: str) -> np.ndarray:
    """quant_score._percentile_score 를 한꺼번에(같은 셈)"""
    qa = np.asarray(q, dtype=float)
    n = len(qa)
    if direction == "high":
        return np.searchsorted(qa, x, side="right") / n * 100
    return (n - np.searchsorted(qa, x, side="left")) / n * 100


def 고정들(x: np.ndarray, direction: str, lo: float, hi: float) -> np.ndarray:
    """quant_score._score_metric 을 한꺼번에(0 이하 처리는 부르는 쪽이 한다)"""
    if direction == "low":
        return np.where(x <= lo, 100.0, np.where(x >= hi, 0.0, (hi - x) / (hi - lo) * 100))
    return np.where(x <= lo, 0.0, np.where(x >= hi, 100.0, (x - lo) / (hi - lo) * 100))


def 점수들(mkey: str, direction: str, lo: float, hi: float, x: np.ndarray, 업종: np.ndarray, d: dict) -> np.ndarray:
    """전 종목의 한 지표 점수 — 종목 하나를 매길 때(quant_score.지표점수)와 같은 규칙. 없으면 NaN"""
    s = np.full(len(x), np.nan)
    남은 = np.isfinite(x)
    나쁨 = 남은 & _뜻없음(mkey, direction, x)
    s[나쁨] = 0.0
    남은 &= ~나쁨
    if mkey in SECTOR_RELATIVE_METRICS:
        for 업 in {u for u in 업종[남은] if isinstance(u, str) and u}:
            ud = ((d.get("sector") or {}).get(업) or {}).get(mkey)
            if ud and ud.get("n", 0) >= MIN_SECTOR_SAMPLES:
                칸 = 남은 & (업종 == 업)
                s[칸] = 백분위들(x[칸], ud["q"], direction)
                남은 &= ~칸
    md = (d.get("market") or {}).get(mkey)
    if md and md.get("n", 0) >= MIN_PERCENTILE_SAMPLES:
        s[남은] = 백분위들(x[남은], md["q"], direction)
    else:
        s[남은] = 고정들(x[남은], direction, lo, hi)
    return s


def 지표별_점수(지표: pd.DataFrame, 업종: np.ndarray, 잠식: np.ndarray, d: dict) -> dict[str, np.ndarray]:
    """전 종목의 지표마다 점수(없으면 NaN) — 한 종목을 매길 때(quant_score.지표점수)와 같은 규칙:
    금융업 부채비율은 뺀다 · 자본잠식이면 ROE 는 빼고 PBR·부채비율은 최저점 · 작을수록 좋은 지표의 0 이하는 최저점 ·
    업종 → 시장 → 고정 기준. 지표는 규칙대로 지운 것을 받는다(빼는 것은 거기서 — 금융업 부채비율·잠식 ROE)"""
    금융 = np.array([금융업인가(u) for u in 업종], dtype=bool)
    out: dict[str, np.ndarray] = {}
    for defs in METRIC_DEFS.values():
        for mkey, _label, direction, lo, hi, _unit in defs:
            if mkey not in 지표.columns:
                continue
            s = 점수들(mkey, direction, lo, hi, 지표[mkey].to_numpy(dtype=float), 업종, d)
            # 자본잠식이면 값이 없어도 최저점(빚이 자산보다 많다) — 금융업의 부채비율은 그래도 안 본다
            if mkey == "pbr":
                s[잠식] = 0.0
            elif mkey == "debt_ratio":
                s[잠식 & ~금융] = 0.0
            out[mkey] = s
    return out


def 표에서_분포(시장: str, df: pd.DataFrame) -> dict:
    """스크리닝 표 → 분포(위 머리말의 꼴)"""
    줄들 = 우주(시장, df)
    업종 = (줄들["sector"].to_numpy(dtype=object) if "sector" in 줄들.columns
            else np.array([None] * len(줄들), dtype=object))
    날것 = 표지표_틀(줄들)
    잠식 = 자본잠식들(줄들)
    지표 = 규칙대로(날것, 업종, 잠식)
    시장분포: dict = {}
    업종분포: dict = {}
    for defs in METRIC_DEFS.values():
        for mkey, _label, direction, *_rest in defs:
            if mkey not in 지표.columns:
                continue
            x = 지표[mkey].to_numpy(dtype=float)
            ok = _쓸값(x, direction, mkey)
            if ok.sum() >= MIN_PERCENTILE_SAMPLES:
                시장분포[mkey] = {"q": _분위수(x[ok]), "n": int(ok.sum())}
            if mkey in SECTOR_RELATIVE_METRICS:
                for 업 in {u for u in 업종[ok] if isinstance(u, str) and u}:
                    칸 = ok & (업종 == 업)
                    if 칸.sum() >= MIN_SECTOR_SAMPLES:
                        업종분포.setdefault(업, {})[mkey] = {"q": _분위수(x[칸]), "n": int(칸.sum())}
    d = {"v": 분포판, "built_at": time.time(), "label": 시장이름.get(시장, 시장), "n": int(len(줄들)),
         "market": 시장분포, "sector": 업종분포}

    # 전 종목의 지표마다 점수 — '상위 N%' 를 요청 때 내 종목과 같은 지표·가중치로 잰다(quant_score.상위비율).
    # 한 종목도 값이 없는 지표는 안 담는다
    d["scores"] = {k: 점수_싸기(s) for k, s in 지표별_점수(지표, 업종, 잠식, d).items() if np.isfinite(s).any()}
    return d


def 새로짓기(시장: str) -> bool:
    """지금 들고 있는 스크리닝 표가 다 찼으면 분포를 새로 지어 DB·메모리에 둔다 — 지었으면 True"""
    from app.services.screening import service as 스크리닝
    표 = 스크리닝.지금표(시장)
    if 표 is None:
        # 표가 아직 없다 — 짓게 맡기고 다음 요청에 본다(ETF 표는 누가 ETF 탭을 열 때만 지어져 ETF 순위가 없었다)
        스크리닝.표_짓게(시장)
        return False
    if 스크리닝.표가_반쪽(시장):
        return False
    수 = len(우주(시장, 표.df))
    앞 = _읽기(시장)
    if 수 < 최소표.get(시장, 10 ** 9) or (앞.get("n") and 수 < 0.8 * 앞["n"]):
        log.info("퀀트 분포 [%s] — 표가 덜 찼다(%d줄, 앞 분포 %s줄) · 앞 분포를 그대로 쓴다", 시장, 수, 앞.get("n"))
        return False
    d = 표에서_분포(시장, 표.df)
    _db_set(시장, d)
    mem_cache.set(_ck(시장), d, 3600)
    log.info("퀀트 분포 [%s] — %d종목 · 지표 %d · 업종 %d", 시장, d["n"], len(d["market"]), len(d["sector"]))
    return True


async def rebuild_all_distributions():
    """KR/US/ETF — 스크리닝 표가 다 찼으면 분포를 새로 짓는다(일배치·서버 시작 때 scheduler 가 부른다)"""
    loop = asyncio.get_running_loop()
    for market in ("KR", "US", "ETF"):
        try:
            await loop.run_in_executor(None, 새로짓기, market)
        except Exception as e:
            log.warning(f"퀀트 분포 갱신 실패 [{market}]: {e}")
