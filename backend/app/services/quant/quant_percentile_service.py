"""
퀀트 점수 상대평가용 — 시장(KR/US/ETF)의 **전 종목** 지표 분포를 스크리닝 표에서 만든다.

── 왜 스크리닝 표인가 ─────────────────────────────────────────

예전에는 '한 번이라도 조회된 종목'(펀더멘털 캐시)마다 2년 시세·재무를 다시 모아 분포를 만들었다. 운영에서 재 보니
미국은 스무여 개, 국내는 열댓 개였다 — 백분위가 3.6~12.5점씩 뛰었고, 대형주끼리 견주느라 애플·MS 가 C 였고,
남이 새 종목을 조회하면 분포가 바뀌어 내 종목 점수가 움직였다(점검: 사용자 "퀀트점수 기준 개선할 거 있는지
알아봐줘"). 그 일 자체도 종목마다 2년 시세를 받는 무거운 배치였다.

스크리닝 표에는 이미 시장 전 종목(국내 약 2,600·미국 약 5,000)의 PER·PBR·ROE·마진·부채비율·성장률·수익률이
있다. 그것으로 분포를 만든다 — pandas 로 몇십 ms 다. 표에 없는 지표(2년 시세로만 나오는 6-1 모멘텀·200일선·
변동성)는 고정 기준으로 매긴다(quant_score).

── 담는 것 ───────────────────────────────────────────────────

  {"v": 2, "built_at": 초, "label": "미국 상장 주식", "n": 종목 수,
   "market": {지표: {"q": 분위수 201개, "n": 표본 수}},
   "sector": {업종: {지표: {"q": [...], "n": ...}}},          # 업종 안 비교 지표만(SECTOR_RELATIVE_METRICS)
   "factors": {팩터: [종목마다 팩터 점수 또는 None]}}        # '상위 N%' 를 같은 가중치로 재는 데 쓴다

분위수 201개(0.5% 간격)면 백분위가 0.5점 안으로 맞고, 전 종목 값을 다 담을 때보다 수십 배 작다.
작을수록 좋은 지표의 0 이하 값(적자 PER·자본잠식 부채비율)은 분포에서 뺀다 — 넣으면 '가장 싼 값' 이 된다.

── 언제 짓나 ─────────────────────────────────────────────────

표가 다 찼을 때만 — 서버가 막 뜬 뒤에는 미국 표가 몇백 줄로 시작해 몇 시간에 걸쳐 차는데, 그때 지으면 대형주만의
분포가 된다. 앞서 지은 분포(DB)의 80% 이상이고 시장별 최소(최소표) 이상일 때만 새로 짓고, 아니면 앞 분포를 쓴다.
일배치(scheduler)와, 분포가 6시간 넘게 묵었을 때 요청이 뒤에서 한 번 부른다.
"""
import asyncio
import logging
import threading
import time

import numpy as np
import pandas as pd

from app.db.database import SessionLocal
from app.models.stock import QuantPercentileCache
from app.core.cache import cache as mem_cache
from app.services.quant.quant_score import (
    METRIC_DEFS, SECTOR_RELATIVE_METRICS, MIN_PERCENTILE_SAMPLES, MIN_SECTOR_SAMPLES, _표에서)

log = logging.getLogger(__name__)

분포판 = 2
#: 이만큼 종목이 있어야 분포를 짓는다 — 서버가 막 뜬 뒤의 반쪽 표로 짓지 않게
최소표 = {"KR": 1500, "US": 2000, "ETF": 100}
#: 이보다 오래된 분포는 표가 다 찼으면 뒤에서 새로 짓는다
새로짓는주기 = 6 * 3600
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
    """메모리(1시간) → DB. 판이 다르면(옛 꼴) 없는 것으로 친다"""
    d = mem_cache.get(_ck(시장))
    if d is None:
        d = _db_get(시장) or {}
        if d.get("v") != 분포판:
            d = {}
        mem_cache.set(_ck(시장), d, 3600)
    return d


_짓는중: set[str] = set()
_짓기잠금 = threading.Lock()


def 분포(시장: str) -> dict:
    """그 시장의 분포 — 없으면 {}(고정 기준으로 매긴다). 묵었으면 지금 것으로 답하고 뒤에서 새로 짓는다"""
    d = _읽기(시장)
    if not d or time.time() - float(d.get("built_at") or 0) > 새로짓는주기:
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
    (국내 ETF 는 국내 종목으로 점수를 매긴다)"""
    고름 = np.ones(len(df), dtype=bool)
    if "_숨김" in df.columns:
        고름 &= ~df["_숨김"].fillna(False).to_numpy(dtype=bool)
    if "market_cap" in df.columns:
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
    if "return_1y" in df.columns and "return_1m" in df.columns:
        일년 = pd.to_numeric(df["return_1y"], errors="coerce")
        한달 = pd.to_numeric(df["return_1m"], errors="coerce")
        out["mom_12_1"] = (((1 + 일년 / 100) / (1 + 한달.where(한달 > -100) / 100) - 1) * 100).round(2)
    return out


def _분위수(값들: np.ndarray) -> list[float]:
    return [round(float(x), 4) for x in np.quantile(값들, np.linspace(0, 1, 분위수칸 + 1))]


def _쓸값(x: np.ndarray, direction: str) -> np.ndarray:
    """분포에 넣을 값 — 유한하고, 작을수록 좋은 지표는 0 보다 큰 것만"""
    ok = np.isfinite(x)
    if direction == "low":
        ok &= x > 0
    return ok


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
    if direction == "low":
        나쁨 = 남은 & (x <= 0)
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


def 표에서_분포(시장: str, df: pd.DataFrame) -> dict:
    """스크리닝 표 → 분포(위 머리말의 꼴)"""
    줄들 = 우주(시장, df)
    지표 = 표지표_틀(줄들)
    업종 = (줄들["sector"].to_numpy(dtype=object) if "sector" in 줄들.columns
            else np.array([None] * len(줄들), dtype=object))
    시장분포: dict = {}
    업종분포: dict = {}
    for defs in METRIC_DEFS.values():
        for mkey, _label, direction, *_rest in defs:
            if mkey not in 지표.columns:
                continue
            x = 지표[mkey].to_numpy(dtype=float)
            ok = _쓸값(x, direction)
            if ok.sum() >= MIN_PERCENTILE_SAMPLES:
                시장분포[mkey] = {"q": _분위수(x[ok]), "n": int(ok.sum())}
            if mkey in SECTOR_RELATIVE_METRICS:
                for 업 in {u for u in 업종[ok] if isinstance(u, str) and u}:
                    칸 = ok & (업종 == 업)
                    if 칸.sum() >= MIN_SECTOR_SAMPLES:
                        업종분포.setdefault(업, {})[mkey] = {"q": _분위수(x[칸]), "n": int(칸.sum())}
    d = {"v": 분포판, "built_at": time.time(), "label": 시장이름.get(시장, 시장), "n": int(len(줄들)),
         "market": 시장분포, "sector": 업종분포}

    # 전 종목의 팩터 점수 — '상위 N%' 를 요청 때 같은 가중치로 잰다(quant_score.상위비율)
    팩터: dict = {}
    for fkey, defs in METRIC_DEFS.items():
        합 = np.zeros(len(줄들))
        수 = np.zeros(len(줄들))
        for mkey, _label, direction, lo, hi, _unit in defs:
            if mkey not in 지표.columns:
                continue
            s = 점수들(mkey, direction, lo, hi, 지표[mkey].to_numpy(dtype=float), 업종, d)
            잼 = ~np.isnan(s)
            합[잼] += s[잼]
            수[잼] += 1
        평균 = np.where(수 > 0, 합 / np.maximum(수, 1), np.nan)
        팩터[fkey] = [None if np.isnan(v) else round(float(v), 1) for v in 평균]
    d["factors"] = 팩터
    return d


def 새로짓기(시장: str) -> bool:
    """지금 들고 있는 스크리닝 표가 다 찼으면 분포를 새로 지어 DB·메모리에 둔다 — 지었으면 True"""
    from app.services.screening import service as 스크리닝
    표 = 스크리닝.지금표(시장)
    if 표 is None or 스크리닝.표가_반쪽(시장):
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
