"""국내·미국 지수와 환율 갱신."""
import asyncio
import logging

from app.core import health
from app.core.cache import cache
from app.core.config import settings
from app.services.market.price_fetcher import (
    fetch_naver_indices,
    fetch_pykrx_index,
    fetch_yf_index_quotes,
    fetch_yf_quotes,
)

log = logging.getLogger(__name__)


# 코스닥150 을 뺐다.
#
# 네 원천(네이버·야후·pykrx·KIS)이 전부 실패했다. 네이버 모바일 API 는
# 코드 후보 다섯을 다 걸어도 HTTP 409 를 주고, 야후 ^KQ150 도 값을 안 준다.
# 화면에는 몇 달 동안 0 또는 빈 카드로 떠 있었다.
#
# 안 되는 것을 목록에 남겨 두는 건 그냥 낭비가 아니다 — 지수 갱신은
# gather 로 묶여 있어서, 안 되는 하나가 매 회차 네 원천을 순서대로
# 두드리는 동안 나머지 셋도 함께 기다린다.
# 뒤의 둘은 후보다 — 되는지 확인 못 했다. 안 되면 price_fetcher 의
# 백오프가 다섯 회차 안에 물러나게 하고, 관리자 화면에 이유가 남는다.
KR_INDICES = ["KOSPI","KOSDAQ","KOSPI200","KOSPI100"]
US_INDICES = ["SP500","NASDAQ","DOW","SOX","RUSSELL"]

KR_INDEX_DISPLAY = {
    "KOSPI":"코스피","KOSDAQ":"코스닥","KOSPI200":"코스피 200",
    "KOSPI100":"코스피 100",
}
US_INDEX_YF = {
    "SP500":"^GSPC","NASDAQ":"^IXIC","DOW":"^DJI","SOX":"^SOX","RUSSELL":"^RUT",
}
US_INDEX_DISPLAY = {
    "SP500":"S&P 500","NASDAQ":"나스닥 종합","DOW":"다우 산업","SOX":"필라델피아 반도체","RUSSELL":"러셀 2000",
}


def _한번에_하나(함수):
    """같은 갱신이 이미 돌고 있으면 새로 시작하지 않고 그것을 같이 기다린다.

    지수 갱신을 부르는 곳이 넷이다 — 시작 프리페치, 주기 갱신, 그리고
    대시보드가 캐시가 비었을 때 배경에서 부르는 것(국내·해외 따로).
    서버가 깨어난 직후에는 이들이 거의 같은 순간에 불러, 같은 지수를
    네이버·야후에 두세 번씩 동시에 물었다.

    shield 로 감싼다 — 기다리던 쪽이 시한에 걸려 취소돼도, 먼저 시작한
    갱신까지 같이 죽으면 안 된다(다른 사람이 그 결과를 기다리고 있다).
    검사는 asyncio.run 을 여러 번 돌리므로, 다른 루프에서 시작된 것은
    같이 기다리지 않는다."""
    진행중: dict = {}

    async def 감싼(*a, **k):
        t = 진행중.get("일")
        if t is None or t.done() or t.get_loop() is not asyncio.get_running_loop():
            t = asyncio.ensure_future(함수(*a, **k))
            진행중["일"] = t
        return await asyncio.shield(t)

    감싼.__name__ = 함수.__name__
    감싼.__doc__ = 함수.__doc__
    감싼.__wrapped__ = 함수
    return 감싼


@_한번에_하나
async def refresh_kr_indices():
    """네이버 금융으로 국내 지수 갱신"""
    from app.services.market.yf_service import yf_service
    naver_data = await fetch_naver_indices()
    ok = 0
    resolved = set()
    # 지수마다 '어느 원천이 됐는지' 를 들고 간다.
    #
    # 코스닥150 이 화면에 0 으로 떠 있었는데(그래서 결국 뺐다),
    # 기록이 "3/4개" 한 줄뿐이라
    # 어느 지수가 왜 안 되는지 알 수가 없었다. 뉴스 때와 똑같은 상황이다 —
    # 조회 경로가 넷이나 되니(네이버·야후·pykrx·KIS) 어디까지 갔다가
    # 무엇 때문에 멈췄는지가 있어야 고칠 수 있다.
    원천: dict[str, str] = {}
    for name in KR_INDICES:
        if name in naver_data:
            cache.set(f"idx:{name}", naver_data[name], 30)
            ok += 1
            resolved.add(name)
            원천[name] = "네이버"

    # Naver에서 가져오지 못한 지수는 Yahoo Finance async로 보완 (빠름)
    failed = [n for n in KR_INDICES if n not in resolved]
    if failed:
        from app.services.market.yf_service.symbols import INDEX_NAMES, INDEX_SYMBOLS
        yf_syms = [INDEX_SYMBOLS.get(n, n) for n in failed]
        try:
            yf_data = await asyncio.wait_for(fetch_yf_quotes(yf_syms), timeout=8)
            for name in list(failed):
                sym = INDEX_SYMBOLS.get(name, name)
                if q := yf_data.get(sym):
                    entry = {
                        "index": name,
                        "name":  INDEX_NAMES.get(name, name),
                        "value": q["price"],
                        "change": q["change"],
                        "change_rate": q["change_rate"],
                    }
                    cache.set(f"idx:{name}", entry, 60)
                    ok += 1
                    resolved.add(name)
                    원천[name] = "야후"
                    failed.remove(name)
        except Exception:
            pass

    # 그래도 안 된 지수는 yfinance 동기 함수로 보완
    for name in [n for n in KR_INDICES if n not in resolved]:
        try:
            loop = asyncio.get_running_loop()
            result = await asyncio.wait_for(
                loop.run_in_executor(None, yf_service.get_market_index, name),
                timeout=8,
            )
            if result and result.get("value", 0) > 0:
                cache.set(f"idx:{name}", result, 60)
                ok += 1
                resolved.add(name)
                원천[name] = "야후(동기)"
        except Exception:
            pass

    # Naver/yfinance 모두 실패한 지수는 pykrx(KRX 공식 데이터)로 보완
    # (네이버 내부 코드 추정이나 야후 심볼이 실제와 다를 때)
    still_failed = [n for n in KR_INDICES if n not in resolved]
    for name in still_failed:
        try:
            loop = asyncio.get_running_loop()
            result = await asyncio.wait_for(
                loop.run_in_executor(None, fetch_pykrx_index, name),
                timeout=25,
            )
            if result and result.get("value", 0) > 0:
                cache.set(f"idx:{name}", result, 60)
                ok += 1
                resolved.add(name)
                원천[name] = "KRX(pykrx)"
        except Exception:
            pass

    # KIS API 보강
    if settings.KIS_APP_KEY:
        from app.services.market.kis_service import kis_service
        KIS_MAP = {"KOSPI":"0001","KOSDAQ":"1001","KOSPI200":"2001"}
        for name, code in KIS_MAP.items():
            if name in resolved:
                continue  # 이미 다른 소스로 갱신됨
            try:
                r = await asyncio.wait_for(
                    kis_service.get_index(code, name, KR_INDEX_DISPLAY[name]), timeout=8
                )
                if r and r.get("value", 0) > 0:
                    cache.set(f"idx:{name}", r, 30)
                    ok += 1
                    resolved.add(name)
                    원천[name] = "KIS"
            except Exception:
                pass

    # 지수마다 따로 남긴다. 묶음 한 줄("3/4개")로는 어느 것이 왜 안 되는지
    # 알 수 없어서 그때 코스닥150 이 0 으로 떠 있는 걸 한참 못 찾았다.
    from app.services.market.price_fetcher.naver_index import _네이버_지수_실패이유
    for name in KR_INDICES:
        if name in resolved:
            health.record_ok(f"지수:{name}", None, 원천.get(name, ""))
        else:
            이유 = _네이버_지수_실패이유.get(name) or "원인 미상"
            health.record_fail(f"지수:{name}", f"네 곳 모두 실패 — 네이버: {이유}")

    # 받아온 값 자체가 이상한지도 본다.
    #
    # '조회 성공' 과 '값이 맞다' 는 다른 이야기다. 코스닥150 은 0 을 받아
    # 들고도 성공으로 세어졌고, 그래서 화면에 0 이 떴다.
    try:
        from app.core import sanity
        받은값 = [cache.get(f"idx:{n}") or cache.get_stale(f"idx:{n}") for n in KR_INDICES]
        sanity.지수_확인([x for x in 받은값 if x])
        for x in 받은값:
            if x:
                sanity.움직이는지_확인(f"지수:{x.get('index')}", x.get("value"))
    except Exception as e:
        log.debug("지수 이상값 확인 건너뜀: %s", type(e).__name__)

    if ok:
        안된것 = [n for n in KR_INDICES if n not in resolved]
        상세 = f"{ok}/{len(KR_INDICES)}개"
        if 안된것:
            상세 += f" · 실패 {', '.join(안된것)}"
        health.record_ok("국내 지수", None, 상세)
    else:
        health.record_fail("국내 지수", "전부 실패")
    log.info(f"국내 지수 {ok}/{len(KR_INDICES)}개 갱신")
    return ok


@_한번에_하나
async def refresh_us_indices():
    """미국 지수 갱신 — YF v7 → yfinance fast_info 폴백"""
    from app.core.lazy_modules import yf

    yf_symbols = list(US_INDEX_YF.values())
    data = await fetch_yf_index_quotes(yf_symbols)
    ok = 0

    for name, yf_sym in US_INDEX_YF.items():
        q = data.get(yf_sym)
        if q and q.get("price", 0) > 0:
            entry = {
                "index": name,
                "name":  US_INDEX_DISPLAY.get(name, name),
                "value": round(q["price"], 2),
                "change": round(q["change"], 2),
                "change_rate": round(q["change_rate"], 2),
            }
            cache.set(f"idx:{name}", entry, 60)
            ok += 1
            continue

        # YF v7 실패 시 fast_info → history 순으로 시도
        try:
            loop = asyncio.get_running_loop()
            def _fast(sym):
                # 1차: fast_info
                try:
                    fi = yf.Ticker(sym).fast_info
                    price = float(getattr(fi, "last_price", 0) or 0)
                    prev  = float(getattr(fi, "previous_close", 0) or 0)
                    if price > 0:
                        chg = round(price - prev, 2)
                        chgr = round(chg / prev * 100, 2) if prev else 0
                        return price, chg, chgr
                except Exception:
                    pass
                # 2차: history (fast_info 실패 시)
                try:
                    hist = yf.Ticker(sym).history(period="2d", interval="1d")
                    if not hist.empty and len(hist) >= 1:
                        price = float(hist["Close"].iloc[-1])
                        prev  = float(hist["Close"].iloc[-2]) if len(hist) >= 2 else price
                        chg   = round(price - prev, 2)
                        chgr  = round(chg / prev * 100, 2) if prev else 0
                        return price, chg, chgr
                except Exception:
                    pass
                return None, None, None

            price, chg, chgr = await asyncio.wait_for(
                loop.run_in_executor(None, _fast, yf_sym), timeout=12
            )
            if price:
                entry = {
                    "index": name,
                    "name":  US_INDEX_DISPLAY.get(name, name),
                    "value": round(price, 2),
                    "change": chg,
                    "change_rate": chgr,
                }
                cache.set(f"idx:{name}", entry, 60)
                ok += 1
        except Exception:
            pass

    if ok:
        health.record_ok("미국 지수", None, f"{ok}/{len(US_INDICES)}개")
    else:
        health.record_fail("미국 지수", "전부 실패")
    log.info(f"미국 지수 {ok}/{len(US_INDICES)}개 갱신")
    return ok


async def refresh_exchange():
    """환율 갱신 — 원달러·원유로·원엔 모두 us_rates 배치(yfinance history)로 통일"""
    try:
        loop = asyncio.get_running_loop()
        from app.services.market.market_extras.us_rates import _do_fetch_us_rates
        await loop.run_in_executor(None, _do_fetch_us_rates)
        from app.core.cache import cache as _cache
        for ck, sym in [("extra:usdkrw", "USD"), ("extra:eurkrw", "EUR"), ("extra:jpykrw", "JPY")]:
            v = _cache.get(ck)
            if v and v.get("value", 0) > 0:
                log.info(f"{sym}/KRW: {v['value']} ({v.get('change', 0):+.2f})")
    except Exception as e:
        log.debug(f"환율 갱신 실패: {e}")
