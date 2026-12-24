"""퀀트 점수와 가중치 — 사용자가 고른 지표로 점수를 낸다.

원래 stocks.py 한 파일에 있던 것을 탭 단위로 가른 조각이다.
공용 폴백·시한 처리는 _common 에 있다.
"""
import asyncio
import re
from typing import Literal

from fastapi import Depends, HTTPException, Path, Query, Request
from sqlalchemy.orm import Session

from app.core import fetchcache
from app.core.cache import cache
from app.core.deps import get_current_user, require_user
from app.db.database import get_db
from app.models.stock import QuantScoreWeight
from app.services.quant.quant_score import DEFAULT_WEIGHTS, compute_quant_score

from ._common import (
    _SYMBOL_PATTERN,
    DB에서,
    QMETRICS_TTL,
    _퀀트갱신중,
    _퀀트지표_뒤로미루기,
    limiter,
    router_새로,
    예산_쓰기,
    퀀트지표_담기,
)

router = router_새로()

def _clean_enabled_metrics(raw: dict) -> dict:
    """{factor_key: [metric_key, ...]} — 알 수 없는 factor/metric 키는 제거.
    유효한 항목이 하나도 없는 factor는 결과에서 제외(= 전체 지표 사용으로 간주).
    예전 지표 키(12개월 수익률 → 12-1 등)는 새 키로 옮긴다 — 저장해 둔 고름이 조용히 다른 지표가 되지 않게"""
    from app.services.quant.quant_score import FACTOR_METRIC_KEYS, 옛지표키
    cleaned = {}
    for fkey, allowed_keys in raw.items():
        if fkey not in FACTOR_METRIC_KEYS or not isinstance(allowed_keys, list):
            continue
        valid = []
        for k in allowed_keys:
            k = 옛지표키.get(k, k)
            if k in FACTOR_METRIC_KEYS[fkey] and k not in valid:
                valid.append(k)
        if valid:
            cleaned[fkey] = valid
    return cleaned


def _저장된_가중치(db: Session, user_id):
    """저장된 가중치 한 줄 — DB 전용 풀에서 부른다(DB에서). async 라우트 안에서 그냥 부르면 그동안 서버 전체
    (이벤트 루프)가 멈춘다 — 퀀트 점수는 종목 상세마다 부르는 길이다"""
    return db.query(QuantScoreWeight).filter(QuantScoreWeight.user_id == user_id).first()


def _지표가_비었나(지표) -> bool:
    """점수에 쓸 칸이 하나도 없나 — 밑줄 칸(_v 판·_sector 업종)은 빼고 본다"""
    return not any(v is not None for k, v in (지표 or {}).items() if not str(k).startswith("_"))


def _채우는중인가(symbol: str, market: str, ck: str) -> bool:
    """지금 뒤에서 이 종목 지표를 채우고 있나 — 퀀트 지표 배경 갱신, 또는 펀더멘털·재무제표 받기(다른 탭이 받는 중)"""
    from app.services.fundamentals.fundamentals_service import 재무열쇠, 지표열쇠
    return (ck in _퀀트갱신중 or fetchcache.받는중인가(지표열쇠(symbol, market))
            or fetchcache.받는중인가(재무열쇠(symbol, market)))


async def _종목_퀀트지표(request: Request, symbol: str, market: str, ck: str) -> dict:
    """한 종목의 퀀트 지표 — 비교 화면(get_quant_score_compare)과 같은 순서로 캐시부터 본다:
    메모리 → 메모리 지난 값(곧바로 답하고 뒤에서 새로) → DB(신선하면 담고, 묵었으면 그것으로 답하고 뒤에서 새로)
    → 지금 모으기.

    예전엔 부를 때마다 처음부터 모았다(펀더멘털·재무제표·2년 시세를 매번 다시 맞추고, 다 모은 것이면 매번
    DB 에 썼다). 이제 **새로 모았을 때만** DB 에 남긴다(반쪽은 quant_store 가 거른다). 바깥에 나갈 때만
    외부예산(quant)을 쓴다 — 지난 값이 있으면 다 써도 지난 값으로 답하고, 아무것도 없으면 429.

    통째로 빈 지표(모으기가 다 시한에 걸렸다)는 담겨 있어도 없는 셈 치고 다시 모은다 — 화면이 'pending' 을
    보고 잠시 뒤 다시 물을 때, 그 사이 다른 탭이 받아 둔 펀더멘털로 채워지게."""
    from app.core.executor import db_executor
    from app.services.quant import quant_store
    from app.services.quant.quant_score import collect_quant_metrics, 지표가_반쪽인가

    if (c := cache.get(ck)) is not None and not _지표가_비었나(c):
        return dict(c)
    지난값 = cache.get_stale(ck)
    if 지난값 is not None and not _지표가_비었나(지난값):
        if ck not in _퀀트갱신중 and 예산_쓰기(request, "quant", 지난값) is None:
            _퀀트지표_뒤로미루기(symbol, market, ck)
        return dict(지난값)

    저장된 = await DB에서(quant_store.여럿읽기, [(symbol, market)])
    if (symbol, market) in 저장된:
        남긴것, 지난초 = 저장된[(symbol, market)]
        if 지난초 < QMETRICS_TTL:
            cache.set(ck, 남긴것, int(QMETRICS_TTL - 지난초))
        else:
            # 메모리에도 지난 값으로 둔다(곧 묵는다) — 뒤에서 받은 것이 반쪽이면 이것으로 빈칸을 채운다(비교와 같다)
            cache.set(ck, 남긴것, 1)
            if ck not in _퀀트갱신중 and 예산_쓰기(request, "quant", 남긴것) is None:
                _퀀트지표_뒤로미루기(symbol, market, ck)
        return dict(남긴것)

    예산_쓰기(request, "quant")                  # 아무것도 없다 — 바깥에 나간다(다 썼으면 429 + Retry-After)
    새것 = await collect_quant_metrics(symbol, market)
    # 반쪽(서버가 막 떠 스크리닝 표가 아직 없거나 조회가 시한에 걸렸다)이면 퀀트지표_담기 가 메모리 지난 값으로 빈칸을
    # 채워 짧게만 둔다. 담은 것을 그대로 쓰면 점수를 매기다 담긴 지표가 바뀐다 — 한 벌 떠서 쓴다
    metrics = dict(퀀트지표_담기(ck, dict(새것), market))
    if not 지표가_반쪽인가(새것, market):
        # 남겨 둔다 — 응답은 기다리지 않는다(DB 전용 풀)
        asyncio.get_running_loop().run_in_executor(db_executor, quant_store.저장, symbol, market, dict(새것))
    return metrics


@router.get("/quant-score/weights")
def get_quant_score_weights(
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """로그인한 사용자가 저장한 퀀트 점수 팩터 가중치/사용 지표 (없으면 기본값 반환)"""
    if current_user:
        row = db.query(QuantScoreWeight).filter(QuantScoreWeight.user_id == current_user.id).first()
        if row and row.weights:
            return {"weights": row.weights, "enabled_metrics": row.enabled_metrics or {}, "is_default": False}
    return {"weights": DEFAULT_WEIGHTS, "enabled_metrics": {}, "is_default": True}


@router.put("/quant-score/weights")
def save_quant_score_weights(
    payload: dict,
    current_user=Depends(require_user),
    db: Session = Depends(get_db),
):
    """퀀트 점수 팩터 가중치 + 팩터별 사용 지표 저장 (로그인 필요)
    weights: value/quality/momentum/growth/risk, 0~100
    enabled_metrics: {"value": ["per","pbr"], "quality": [...]} — 팩터를 생략하면 해당 팩터는 전체 지표 사용"""
    weights = payload.get("weights")
    if not isinstance(weights, dict):
        raise HTTPException(400, "weights 형식이 올바르지 않습니다")

    cleaned = {}
    for key in DEFAULT_WEIGHTS:
        v = weights.get(key, DEFAULT_WEIGHTS[key])
        try:
            v = float(v)
        except (TypeError, ValueError):
            raise HTTPException(400, f"{key} 가중치가 올바르지 않습니다")
        if v < 0 or v > 100:
            raise HTTPException(400, f"{key} 가중치는 0~100 사이여야 합니다")
        cleaned[key] = v
    if sum(cleaned.values()) <= 0:
        raise HTTPException(400, "가중치 합이 0보다 커야 합니다")

    enabled_metrics_raw = payload.get("enabled_metrics")
    enabled_metrics = _clean_enabled_metrics(enabled_metrics_raw) if isinstance(enabled_metrics_raw, dict) else {}

    row = db.query(QuantScoreWeight).filter(QuantScoreWeight.user_id == current_user.id).first()
    if row:
        row.weights = cleaned
        row.enabled_metrics = enabled_metrics
    else:
        row = QuantScoreWeight(user_id=current_user.id, weights=cleaned, enabled_metrics=enabled_metrics)
        db.add(row)
    db.commit()
    return {"weights": cleaned, "enabled_metrics": enabled_metrics}


#: 비교 한 번에 받는 종목 수 — 예전엔 30(화면이 30에서 잘랐다). 처음 보는 종목도 뒤로 넘기니 늘려도 응답이 안 늘어진다
비교_최대 = 60
#: 처음 보는 종목(지표가 어디에도 없다)을 기다려 주는 시간(초). 넘으면 '모으는 중(pending)' 으로 답하고 뒤에서 마저
#: 모은다 — 화면이 몇 초 뒤 다시 묻는다. 예전엔 다 모을 때까지(종목마다 최대 15초) 표 전체가 기다렸다(사용자:
#: "퀀트점수 너무 느려. 종목이 많아도 빠르게 불러올 수 있도록 해줘")
비교_기다림 = 2.5
#: 처음 보는 종목 지표를 서버 전체에서 동시에 몇 개까지 모으나(루프마다 하나)
비교_동시 = 6
_비교자리표: dict[int, asyncio.Semaphore] = {}


def _비교자리() -> asyncio.Semaphore:
    루프 = asyncio.get_running_loop()
    s = _비교자리표.get(id(루프))
    if s is None:
        _비교자리표.clear()
        s = _비교자리표[id(루프)] = asyncio.Semaphore(비교_동시)
    return s


async def _비교지표_모으기(sym: str, mkt: str, metrics_ck: str) -> dict:
    """비교 화면이 처음 보는 종목의 지표를 모아 담고 남긴다. 같은 종목은 한 번만 — 화면이 '모으는 중' 을 보고 다시
    물어도 새로 시작하지 않고 돌던 것을 기다린다(core/single_flight)"""
    from app.core.executor import db_executor
    from app.core.single_flight import 한번만
    from app.services.quant import quant_store
    from app.services.quant.quant_score import collect_quant_metrics

    async def 일() -> dict:
        async with _비교자리():
            새것 = await collect_quant_metrics(sym, mkt, fetch_ohlcv=True)
        # 가치 지표나 시세가 통째로 빈 것(시한에 걸렸다)은 짧게만 — 곧 다시 받는다. 담은 것을 그대로 쓰면 점수를
        # 매기다 담긴 지표가 바뀐다 — 한 벌 떠서 쓴다
        담은 = dict(퀀트지표_담기(metrics_ck, dict(새것), mkt))
        # 남겨 둔다 — 응답은 기다리지 않는다(반쪽짜리는 quant_store 가 안 남긴다)
        asyncio.get_running_loop().run_in_executor(db_executor, quant_store.저장, sym, mkt, dict(새것))
        return 담은
    return await 한번만(("비교지표", metrics_ck), 일)


@router.get("/quant-score/compare")
# 10/분이던 것을 30/분으로 — 처음 보는 종목은 뒤로 넘기고(비교_기다림) 화면이 몇 초 뒤 다시 묻는다. 무거운 모으기는
# 종목마다 한 번(겹침)·서버 전체 6개(비교_동시)로 따로 묶여, 다시 묻는 요청은 캐시에서 점수만 매긴다
@limiter.limit("30/minute")
async def get_quant_score_compare(
    request: Request,
    symbols: str = Query(..., description="쉼표로 구분된 종목코드"),
    markets: str = Query(..., description="쉼표로 구분된 시장(symbols와 동일 순서, KR/US/ETF)"),
    w_value: float | None = Query(None, ge=0, le=100),
    w_quality: float | None = Query(None, ge=0, le=100),
    w_momentum: float | None = Query(None, ge=0, le=100),
    w_growth: float | None = Query(None, ge=0, le=100),
    w_risk: float | None = Query(None, ge=0, le=100),
    metrics_value: str | None = Query(None),
    metrics_quality: str | None = Query(None),
    metrics_momentum: str | None = Query(None),
    metrics_growth: str | None = Query(None),
    metrics_risk: str | None = Query(None),
    # 로그인 필수. 화면은 원래 로그인해야 쓸 수 있었는데 API 는 열려 있었다.
    # 요청 하나가 최대 30종목을 채점하고, 캐시가 없으면 종목마다 OHLCV 를
    # 받아온다 — 0.15 CPU 에서 가장 비싼 경로다
    current_user=Depends(require_user),
    db: Session = Depends(get_db),
):
    """관심종목 등 사용자가 직접 고른 소수 종목들의 퀀트 점수를 같은 기준(가중치/사용 지표)으로
    나란히 비교. 전체 시장을 스캔하는 방식과 달리 지정된 종목만 조회하므로
    캐시 여부와 무관하게 항상 최신 점수를 보여줄 수 있다."""
    from app.services.quant.quant_percentile_service import 분포 as 분포읽기

    sym_list = [s.strip() for s in symbols.split(",") if s.strip()]
    mkt_list = [m.strip().upper() for m in markets.split(",") if m.strip()]
    if not sym_list or len(sym_list) != len(mkt_list):
        raise HTTPException(400, "symbols와 markets 개수가 일치해야 합니다")
    if any(not re.match(_SYMBOL_PATTERN, s) for s in sym_list):
        raise HTTPException(400, "유효하지 않은 심볼이 포함돼 있습니다")
    if len(sym_list) > 비교_최대:
        raise HTTPException(400, f"한 번에 최대 {비교_최대}개까지 비교할 수 있습니다")
    if any(m not in ("KR", "US", "ETF") for m in mkt_list):
        raise HTTPException(400, "markets는 KR/US/ETF만 허용됩니다")

    override = {"value": w_value, "quality": w_quality, "momentum": w_momentum, "growth": w_growth, "risk": w_risk}
    saved_row = None
    if current_user:
        saved_row = await DB에서(_저장된_가중치, db, current_user.id)

    if any(v is not None for v in override.values()):
        weights = {k: (v if v is not None else DEFAULT_WEIGHTS[k]) for k, v in override.items()}
    else:
        weights = saved_row.weights if (saved_row and saved_row.weights) else DEFAULT_WEIGHTS

    metrics_override = {
        "value": metrics_value, "quality": metrics_quality,
        "momentum": metrics_momentum, "growth": metrics_growth, "risk": metrics_risk,
    }
    if any(v is not None for v in metrics_override.values()):
        enabled_metrics = _clean_enabled_metrics({
            k: v.split(",") for k, v in metrics_override.items() if v is not None
        })
    else:
        enabled_metrics = (saved_row.enabled_metrics if (saved_row and saved_row.enabled_metrics) else {})

    dist_cache: dict[str, dict] = {}

    def _dist(mkt: str) -> dict:
        if mkt not in dist_cache:
            dist_cache[mkt] = 분포읽기(mkt)
        return dist_cache[mkt]

    # 메모리에 지난 값조차 없는 종목은 DB 에 남겨 둔 지표를 한 번에 읽는다
    # (서버가 잠들었다 깨면 메모리가 텅 빈다 — quant_store 참고)
    from app.services.quant import quant_store
    빈것 = [(s, m) for s, m in zip(sym_list, mkt_list)
            if cache.get_stale(f"qmetrics:{m}:{s}") is None]
    저장된 = await DB에서(quant_store.여럿읽기, 빈것) if 빈것 else {}

    async def _score_one(sym: str, mkt: str) -> dict:
        """한 종목 채점.

        느렸던 이유가 여기 있었다. 캐시가 5분이라 그 뒤에 들어온 사람은
        종목마다 OHLCV 를 새로 받는 값을 다 치렀다 — 관심종목 20개면
        20번이다. 퀀트 지표는 재무(하루 단위)와 가격(분 단위)이 섞인
        값이라 5분은 지나치게 짧다.

        두 가지를 바꿨다.
          · 신선 기간을 30분으로. 이 화면에서 5분과 30분의 차이는 눈에
            띄지 않지만, 다시 계산하는 값은 그대로 응답 시간이 된다.
          · 지났어도 마지막 값이 있으면 그걸 쓰고 새로 받기는 뒤로 미룬다.
            기다리게 하는 것보다 30분 지난 점수를 보여 주는 편이 낫다.
        """
        metrics_ck = f"qmetrics:{mkt}:{sym}"
        cached_metrics = cache.get(metrics_ck)
        if cached_metrics is None:
            # 지난 값이라도 있으면 그것으로 답하고, 새로 받는 것은 뒤로 미룬다
            지난값 = cache.get_stale(metrics_ck)
            if 지난값 is not None:
                _퀀트지표_뒤로미루기(sym, mkt, metrics_ck)
                metrics = dict(지난값)
            elif (sym, mkt) in 저장된:
                # DB 에 남겨 둔 것 — 아직 신선하면 그대로 담고, 지났으면 그것으로
                # 답하면서 새 값은 뒤에서 받는다(메모리 지난 값과 같은 방식)
                남긴것, 지난초 = 저장된[(sym, mkt)]
                if 지난초 < QMETRICS_TTL:
                    cache.set(metrics_ck, 남긴것, int(QMETRICS_TTL - 지난초))
                else:
                    # 메모리에도 지난 값으로 둔다(곧 묵는다) — 뒤에서 받은 것이 반쪽이면 이것으로 빈칸을 채운다
                    # (퀀트지표_담기). 안 두면 서버가 막 떠 표가 없을 때 받은 반쪽이 멀쩡한 이 값을 덮었다
                    cache.set(metrics_ck, 남긴것, 1)
                    _퀀트지표_뒤로미루기(sym, mkt, metrics_ck)
                metrics = dict(남긴것)
            else:
                # 처음 보는 종목 — 마감(비교_기다림)까지만 기다리고, 못 끝나면 '모으는 중' 으로 답한다. 모으기는
                # 뒤에서 계속 돌아(겹침이 shield 로 감싼다) 다음 물음에 캐시에서 나간다
                작업 = asyncio.ensure_future(_비교지표_모으기(sym, mkt, metrics_ck))
                작업.add_done_callback(lambda t: t.cancelled() or t.exception())   # 못 기다린 것의 오류를 줍는다
                남은 = max(0.05, 마감 - asyncio.get_running_loop().time())
                try:
                    metrics = dict(await asyncio.wait_for(asyncio.shield(작업), timeout=남은))
                except asyncio.TimeoutError:
                    return {"symbol": sym, "market": mkt, "total_score": None, "grade": None, "rank_pct": None,
                            "factors": [], "pending": True}
                except Exception:
                    return {"symbol": sym, "market": mkt, "total_score": None, "grade": None, "rank_pct": None,
                            "factors": []}
        else:
            metrics = dict(cached_metrics)
        result = compute_quant_score(metrics, weights, _dist(mkt), enabled_metrics, mkt)
        return {"symbol": sym, "market": mkt, **result}

    마감 = asyncio.get_running_loop().time() + 비교_기다림
    items = await asyncio.gather(*[_score_one(s, m) for s, m in zip(sym_list, mkt_list)])

    # pending — 아직 모으는 종목 수. 화면은 0 이 될 때까지 몇 초마다 다시 묻는다
    return {"weights": weights, "enabled_metrics": enabled_metrics, "items": list(items),
            "pending": sum(1 for it in items if it.get("pending"))}


@router.get("/{market}/{symbol}/quant-score")
# 30/분이던 것을 120/분으로 — 종목 상세와 관심종목 미리보기가 같이 불러, 1분에 20종목을 넘겨 보는 사람이 막혔다.
# 바깥(펀더멘털·재무제표·2년 시세)에 나가는 것은 지표가 캐시에 없을 때뿐이라 그때만 외부예산(quant 40/분)으로 센다
@limiter.limit("120/minute")
async def get_quant_score(
    request: Request,
    market: Literal["KR","US","ETF"], symbol: str = Path(..., pattern=_SYMBOL_PATTERN),
    w_value: float | None = Query(None, ge=0, le=100),
    w_quality: float | None = Query(None, ge=0, le=100),
    w_momentum: float | None = Query(None, ge=0, le=100),
    w_growth: float | None = Query(None, ge=0, le=100),
    w_risk: float | None = Query(None, ge=0, le=100),
    metrics_value: str | None = Query(None, description="쉼표로 구분된 가치 팩터 사용 지표 키 (미지정 시 저장된 설정/전체 지표)"),
    metrics_quality: str | None = Query(None, description="쉼표로 구분된 품질 팩터 사용 지표 키 (미지정 시 저장된 설정/전체 지표)"),
    metrics_momentum: str | None = Query(None, description="쉼표로 구분된 모멘텀 팩터 사용 지표 키 (미지정 시 저장된 설정/전체 지표)"),
    metrics_growth: str | None = Query(None, description="쉼표로 구분된 성장 팩터 사용 지표 키 (미지정 시 저장된 설정/전체 지표)"),
    metrics_risk: str | None = Query(None, description="쉼표로 구분된 안정성 팩터 사용 지표 키 (미지정 시 저장된 설정/전체 지표)"),
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """가치/품질/모멘텀/성장/안정성 5팩터 기반 퀀트 종합 점수 + 시장 안 순위(상위 N%) + 등급(S~F)
    w_* 쿼리 파라미터가 하나라도 오면 저장된 가중치 대신 즉시 미리보기로 사용(저장 안 함)
    metrics_* 쿼리 파라미터가 오면 해당 팩터에서 지정한 지표만 즉시 미리보기로 사용(저장 안 함)
    지표 점수는 같은 시장 전 종목(스크리닝 표) 가운데 백분위 — 업종 차이가 큰 지표는 같은 업종 안에서.
    전 종목 표에 없는 지표는 고정 기준(quant_score 머리말)

    응답의 pending — 지표가 통째로 비었는데 뒤에서 채우는 중이면 true(화면이 잠시 뒤 다시 묻는다)."""
    from app.services.quant.quant_percentile_service import 분포 as 분포읽기

    override = {"value": w_value, "quality": w_quality, "momentum": w_momentum, "growth": w_growth, "risk": w_risk}
    saved_row = None
    if current_user:
        saved_row = await DB에서(_저장된_가중치, db, current_user.id)

    if any(v is not None for v in override.values()):
        weights = {k: (v if v is not None else DEFAULT_WEIGHTS[k]) for k, v in override.items()}
    else:
        weights = saved_row.weights if (saved_row and saved_row.weights) else DEFAULT_WEIGHTS

    metrics_override = {
        "value": metrics_value, "quality": metrics_quality,
        "momentum": metrics_momentum, "growth": metrics_growth, "risk": metrics_risk,
    }
    if any(v is not None for v in metrics_override.values()):
        enabled_metrics = _clean_enabled_metrics({
            k: v.split(",") for k, v in metrics_override.items() if v is not None
        })
    else:
        enabled_metrics = (saved_row.enabled_metrics if (saved_row and saved_row.enabled_metrics) else {})

    # 비교 화면과 같은 메모리 칸(qmetrics:{시장}:{종목})을 캐시부터 본다(_종목_퀀트지표)
    metrics_ck = f"qmetrics:{market}:{symbol}"
    metrics = await _종목_퀀트지표(request, symbol, market, metrics_ck)
    분포 = await DB에서(분포읽기, market)

    result = compute_quant_score(metrics, weights, 분포, enabled_metrics, market)
    result["weights"] = weights
    result["enabled_metrics"] = enabled_metrics
    # 지표가 통째로 비었는데 지금 뒤에서 채우는 중(다른 탭이 펀더멘털을 받는 중 등)이면 true — 화면은 '—' 점수
    # 대신 '계산 중' 을 보이고 잠시 뒤 다시 묻는다. 그 밖에는 늘 false(새 응답 칸 — 화면이 읽는다)
    result["pending"] = _지표가_비었나(metrics) and _채우는중인가(symbol, market, metrics_ck)
    return result
