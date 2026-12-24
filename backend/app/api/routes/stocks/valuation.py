"""가치 위치 — 지금 PER·PBR 이 이 종목의 지난날(최대 5년) 가운데 어디쯤인지(services/fundamentals/valuation). 예측이 아니다.

종목 상세 → 재무제표 → 밸류에이션이 묻는다. 예전엔 주가예측 화면의 한 칸이라 /predict/{market}/{symbol}/valuation 에
있었는데, 주가예측 메뉴를 지우면서(사용자: "주가예측메뉴 완전히 삭제(가치 위치 기능만 종목상세탭에 추가)") 종목 길로
옮겼다. 셈과 담아 두는 법은 그대로다.

로그인 없이 본다(누구나 보는 시세·공시로 셈한다). 5년치 일봉을 받는 일이 무겁다 — 일봉은 yf_service 가 6시간 들고
있고, 셈한 결과는 여기서 한 시간 들고 있는다(하루 한 번 바뀌는 종가로 셈하니까).
"""
import asyncio
import logging
import math
from typing import Literal

from fastapi import HTTPException, Path, Request

from app.core.cache import cache
from app.services.fundamentals import fundamentals_service
from app.services.fundamentals import kr_quarterly
from app.services.fundamentals import valuation
from app.services.market.bars import 종가정리
from app.services.market.yf_service import yf_service

from ._common import _SYMBOL_PATTERN, limiter, router_새로, 예산_쓰기

#: 가치 위치의 시세(일봉 여러 해) 기다림 상한(초). 예전엔 상한이 없어, 야후가 멈추면 이 요청이 풀 스레드와 함께
#: 끝없이 붙잡혔다(점검). 넘기면 503 — 받기는 뒤에서 이어 가 캐시에 담기고 다음 요청이 그것을 쓴다
시세_기다림 = 20

router = router_새로()
log = logging.getLogger(__name__)

#: 셈한 결과를 들고 있는 시간(초) — 종가가 하루 한 번 바뀌니 한 시간이면 넉넉하다
보관초 = 3600
#: 실적을 못 받았을 때는 짧게만 들고 있는다 — 뒤에서 마저 받은 것을 곧 다시 셈하게
빈손보관초 = 300
#: 받는 일봉 — 지난날(최대 5년)을 본다
받을기간 = "5y"
#: 재무·투자지표가 어디에도 없을 때 받아 오기를 기다려 주는 상한(초). 퀀트 점수와 같다
재무기다림 = 15


def _공식값(v) -> float | None:
    """투자지표의 PER·PBR — 0 보다 큰 수만(적자면 원천이 비우거나 음수를 준다)"""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) and f > 0 else None


async def _받기(일, 기본):
    """재무·투자지표 받기 — 실패하면 기본(이 칸이 없을 뿐 화면은 그대로)"""
    try:
        return await 일
    except Exception as e:
        log.info("가치 위치 재무 실패 %s", type(e).__name__)
        return 기본


@router.get("/{market}/{symbol}/valuation-position")
# 30/분이던 것을 60/분으로 — 종목을 넘겨 보는 사람도 막지 않게. 바깥(여러 해 시세·재무)에 나가는 것은 캐시에 없을
# 때뿐이라 그때만 사람(IP)마다 외부예산(valuation 20/분)으로 센다
@limiter.limit("60/minute")
async def valuation_position(
    request: Request,
    market: Literal["KR", "US", "ETF"],
    symbol: str = Path(..., pattern=_SYMBOL_PATTERN),
):
    """가치 위치 — now 는 종목 정보와 같은 공식 값, 위치는 날마다 '주가 ÷ 그날 알려진 최근 1년 순이익(순자산)' 으로 센 것"""
    if market == "ETF":
        raise HTTPException(status_code=404, detail="ETF 는 PER·PBR 위치를 셈하지 않아요")
    #: v2 — 국내는 DART 분기(2016년~)를 합쳐 셈한다(kr_quarterly). 옛 판(최근 5분기만)으로 셈한 것을 주지 않는다
    열쇠 = f"valuation:position:v2:{market}:{symbol.upper()}"
    if (있던것 := cache.get(열쇠)) is not None:
        return 있던것
    # 바깥에 나갈 참이다 — 예산을 쓴다. 다 썼으면 지난 셈(있으면)으로 답하고, 없으면 429 + Retry-After
    if (지난 := 예산_쓰기(request, "valuation", cache.get_stale(열쇠))) is not None:
        return 지난
    loop = asyncio.get_running_loop()
    try:
        봉들 = await asyncio.wait_for(
            loop.run_in_executor(None, yf_service.get_ohlcv, symbol, 받을기간, "1d", market), 시세_기다림)
    except Exception as e:
        log.info("가치 위치 시세 실패 %s:%s %s", market, symbol, type(e).__name__)
        raise HTTPException(status_code=503, detail="시세를 받지 못했어요. 잠시 뒤 다시 해 주세요")
    날들, 종가 = 종가정리(봉들)
    if not 날들:
        raise HTTPException(status_code=404, detail="이 종목의 시세를 찾지 못했어요")
    async def _없음():
        return None

    재무, 지표, 분기 = await asyncio.gather(
        _받기(fundamentals_service.get_financials(symbol, market, 기다림=재무기다림), {}),
        _받기(fundamentals_service.get_fundamentals(symbol, market, 기다림=재무기다림), {}),
        # 국내 — 야후·네이버는 분기를 최근 5분기만 준다. DART 분기(2016년~)를 합쳐 5년 내내 최근 4분기로 셈한다
        _받기(kr_quarterly.받기(symbol), None) if market == "KR" else _없음())
    재무 = kr_quarterly.합치기(재무 if isinstance(재무, dict) else None, 분기)
    결과 = valuation.가치위치(날들, 종가, 재무 if isinstance(재무, dict) else None)
    지표 = 지표 if isinstance(지표, dict) else {}
    for 칸 in ("per", "pbr"):
        결과[칸]["now"] = _공식값(지표.get(칸))
    결과.update(symbol=symbol, market=market)
    if market == "KR":
        #: 국내 분기 자료가 어디서 왔나(DART 일괄이면 처음 분기·분기 수, 못 받았으면 그 까닭)
        결과["quarterly_source"] = kr_quarterly.출처(symbol, 분기)
    받았나 = isinstance(재무, dict) and bool(재무.get("annual") or 재무.get("quarterly"))
    #: 국내인데 DART 분기를 못 받았으면(파일이 아직 없거나 막힘) 짧게만 — 받게 되면 곧 긴 분기로 다시 셈한다
    다받았나 = 받았나 and (market != "KR" or 분기 is not None)
    cache.set(열쇠, 결과, 보관초 if 다받았나 else 빈손보관초)
    return 결과
