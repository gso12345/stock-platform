"""VKOSPI — 코스피200 변동성 지수."""
import logging

import httpx

from app.core.cache import cache
from app.core.http import SSL

log = logging.getLogger(__name__)


_VKOSPI_CK = "extra:vkospi"

# 네이버 모바일이 이 지수를 무슨 코드로 부르는지 확인할 방법이 지금 없어서
# (작업 환경에서 외부 인터넷이 막혀 있다) 그럴듯한 후보를 차례로 걸어 본다.
# 금리 조회에서 이미 쓰고 있는 방식이다 — 되는 것을 만나면 거기서 멈춘다.
_VKOSPI_네이버코드 = ["VKOSPI", "VKOSPI200", "KOSPI200VOL"]


def _fetch_vkospi_naver() -> "dict | None":
    """네이버 모바일 지수 API. 국내 지수 4종이 이미 이 경로로 들어온다."""
    from app.services.market.price_fetcher import NAVER_HEADERS

    for code in _VKOSPI_네이버코드:
        try:
            r = httpx.get(f"https://m.stock.naver.com/api/index/{code}/basic",
                          headers=NAVER_HEADERS, timeout=6, verify=SSL)
            if r.status_code != 200:
                continue
            d = r.json()
            값 = d.get("closePrice") or d.get("currentIndexValue") or d.get("indexValue")
            if 값 in (None, ""):
                continue
            def _수(x):
                try:
                    return float(str(x or 0).replace(",", ""))
                except (TypeError, ValueError):
                    return 0.0
            현재 = _수(값)
            if 현재 <= 0:
                continue
            return {
                "value": round(현재, 2),
                "change": round(_수(d.get("compareToPreviousClosePrice") or d.get("changeValue")), 2),
                "change_rate": round(_수(d.get("fluctuationsRatio") or d.get("changeRate")), 2),
            }
        except Exception:
            continue
    return None


def _fetch_vkospi_pykrx() -> "dict | None":
    """KRX 공식 데이터. 네이버가 안 되면 이쪽으로.

    지수 코드를 외우지 않고 이름으로 찾는다 — 코드를 잘못 적으면 빈
    데이터가 조용히 돌아와서(지난번 ETF 보유비중 때 그랬다) 원인을
    찾는 데 한참 걸린다."""
    try:
        import datetime as dt

        from app.core import pykrx_light

        pkrx = pykrx_light.stock()
        티커 = None
        for t in pkrx.get_index_ticker_list(market="KRX"):
            이름 = pkrx.get_index_ticker_name(t) or ""
            if "변동성" in 이름:
                티커 = t
                break
        if not 티커:
            return None

        오늘 = dt.date.today()
        df = pkrx.get_index_ohlcv_by_date(
            (오늘 - dt.timedelta(days=10)).strftime("%Y%m%d"),
            오늘.strftime("%Y%m%d"), 티커)
        df = df[df["종가"] > 0]
        if len(df) < 1:
            return None
        현재 = float(df["종가"].iloc[-1])
        if len(df) >= 2:
            전일 = float(df["종가"].iloc[-2])
            변동 = 현재 - 전일
            비율 = (변동 / 전일 * 100) if 전일 else 0.0
        else:
            변동 = 비율 = 0.0
        return {"value": round(현재, 2), "change": round(변동, 2),
                "change_rate": round(비율, 2)}
    except Exception as e:
        log.debug("VKOSPI pykrx 실패: %s", type(e).__name__)
        return None


def vkospi_캐시() -> "dict | None":
    """VKOSPI — 캐시만 읽는다. 받아 오는 일은 국내 금리 새로고침이 스레드에서 한다(get_kr_rates → get_vkospi).
    요청을 처리하는 자리(이벤트 루프)에서 get_vkospi 를 부르면, 캐시가 빈 때 네이버·KRX 를 동기로 물어 그동안 서버
    전체(다른 요청·실시간 시세)가 몇 초씩 멈췄다(점검: /dashboard/kr/extras 한 번에 2.5초)"""
    return cache.get_stale(_VKOSPI_CK)


def get_vkospi() -> "dict | None":
    """코스피200 변동성지수.

    해외 탭에는 VIX 가 있는데 국내에는 변동성 지표가 없었다. 지수가
    올랐는지만 보면 '왜 이렇게 출렁였는지' 는 안 보인다.

    못 가져오면 None 을 돌려준다 — 화면에서는 카드가 안 그려질 뿐이고,
    엉뚱한 값을 채워 넣지 않는다."""
    if c := cache.get(_VKOSPI_CK):
        return c
    결과 = _fetch_vkospi_naver() or _fetch_vkospi_pykrx()
    if not 결과:
        # 장 마감 뒤나 일시 장애일 수 있다. 지난 값이라도 있으면 그걸 쓴다
        return cache.get_stale(_VKOSPI_CK)
    항목 = {"name": "VKOSPI", "unit": "pt", **결과}
    cache.set(_VKOSPI_CK, 항목, 300)
    return 항목
