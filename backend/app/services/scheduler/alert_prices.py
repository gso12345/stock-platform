"""가격 알림을 걸어 둔 종목의 시세를 받고 알림을 확인한다 — 아무도 화면을 안 봐도 돈다."""
import asyncio
import logging
import re
import time

from app.core import health
from app.core.bounded_dict import 상한사전 as _상한사전
from app.core.cache import cache
from app.services.market import market_hours
from app.services.market.price_fetcher import fetch_naver_prices_light, fetch_yf_quotes_with_fallback

from .watched_prices import _WATCH_TTL_MULTIPLIER, _국내시세_담기, _해외시세_담기

log = logging.getLogger(__name__)


# ── 가격 알림 종목 ─────────────────────────────────────────
#
# 알림 확인(alert_checker.확인하기)은 이미 받아 둔 price 캐시만 읽는다. 그런데 시세를 새로
# 받는 종목은 국내 인기 10종목·미국 S&P500·지금 누가 화면에 띄운 종목뿐이었다(보유·관심
# 종목을 돌며 받던 refresh_held_symbols 는 진작 뺐다). 그래서 에코프로에 알림을 걸고 앱을
# 닫으면, 아무도 그 종목을 안 보는 동안 값이 멈춰 알림이 영영 안 울렸다.
#
# 켜진 알림이 걸린 종목만 1분마다 받는다. 다른 루프가 그사이 받은 종목은 건너뛰고,
# 장이 닫힌 시장은 값이 안 변하므로 받지 않는다.

#: 알림 확인 간격(초). 주기 갱신 루프 안에 있을 때는 그 루프가 작업을 차례로 기다려 한 바퀴가
#  몇 분까지 늘어, '30초' 가 이름뿐이었다 — 따로 돈다.
알림_확인_간격 = 30
#: 알림 종목 시세를 다시 받는 간격(초). 이보다 최근에 누가(보는 종목 루프 등) 받은 값이면 그대로 쓴다.
알림시세_간격 = 60
#: 한 차례에 받는 최대 종목 수(시장마다). 국내는 종목당 1요청이다 — 초당 상한(MAX_REQ_PER_SEC=8)이면
#  60초에 480건인데 보는 종목 루프와 나눠 쓰므로 절반 아래로. 넘치면 가장 오래 묵은 것부터 받는다.
알림시세_한번에 = 200
#: 받으려 했는데 값이 안 온 종목(상장 폐지·잘못 건 기호 등)은 이만큼(초) 쉰다. 묵은 순으로 고르면 '한 번도 못
#  받은' 것이 늘 맨 앞이라, 그런 종목이 한 차례 상한(알림시세_한번에)을 채워 멀쩡한 종목이 밀렸다(점검)
알림시세_쉼초 = 600
_알림시세_쉼: "_상한사전" = _상한사전(4096)


def _쉬는중(칸: str, 이름: str) -> bool:
    때 = _알림시세_쉼.get((칸, 이름))
    return bool(때) and time.time() - 때 < 알림시세_쉼초

#: 국내 종목 코드 — 6자리(새 코드는 영문이 섞인다: 0091C0 등), 꼬리(.KS·.KQ)는 있어도 없어도
_국내코드 = re.compile(r"^[0-9][0-9A-Z]{5}(\.K[SQ])?$")


def _알림_받을종목(쌍, 국내장: bool, 미국장: bool, 나이=None) -> tuple[list[str], list[str]]:
    """켜진 알림의 (종목, 시장) 중 지금 받을 것 — (국내 6자리 코드들, 해외 기호들).

    국내 상장 ETF 는 시장이 'ETF' 로 와도 코드가 6자리라 국내로 받는다(야후에 물으면 없는 기호다)."""
    나이 = 나이 or cache.age
    국내: dict[str, float] = {}
    해외: dict[str, float] = {}
    for sym, mkt in 쌍:
        sym = (sym or "").strip().upper()
        if not sym:
            continue
        if mkt == "KR" or _국내코드.match(sym):
            if not 국내장:
                continue
            code6 = sym.split(".")[0]
            if _쉬는중("국내", code6):
                continue                      # 10분 안에 받으려다 값이 안 왔다
            나이들 = [나이(f"price:{k}") for k in (code6, f"{code6}.KS", f"{code6}.KQ")]
            묵음 = min((n for n in 나이들 if n is not None), default=None)
            칸, 이름 = 국내, code6
        else:
            if not 미국장 or _쉬는중("해외", sym):
                continue
            묵음 = 나이(f"price:{sym}")
            칸, 이름 = 해외, sym
        if 묵음 is not None and 묵음 < 알림시세_간격 - 5:
            continue                      # 1분 안에 누가 받았다 — 그 값으로 확인한다
        칸[이름] = float("inf") if 묵음 is None else 묵음

    def 오래된것부터(칸: dict[str, float]) -> list[str]:
        # 같은 나이면 들어온 순서(켜진_알림종목 이 사람마다 고르게 늘어놓은 순서)를 지킨다 — sorted 는 안정 정렬이다
        return [k for k, _ in sorted(칸.items(), key=lambda kv: -kv[1])][:알림시세_한번에]
    return 오래된것부터(국내), 오래된것부터(해외)


async def 알림종목_시세_받기() -> tuple[int, int]:
    """켜진 알림이 걸린 종목 중 시세가 묵은 것을 받는다. (받은 수, 받으려던 수) 를 돌려준다."""
    국내장 = market_hours.kr_session() != "closed"
    미국장 = market_hours.us_session() != "closed"
    if not (국내장 or 미국장):
        return 0, 0
    from app.services.alert_checker import 켜진_알림종목
    쌍 = await asyncio.to_thread(켜진_알림종목)
    if not 쌍:
        return 0, 0
    kr_codes, us_syms = _알림_받을종목(쌍, 국내장, 미국장)
    if not (kr_codes or us_syms):
        return 0, 0

    ttl = 알림시세_간격 * _WATCH_TTL_MULTIPLIER
    ok = 0
    _t = time.monotonic()
    받은것: set = set()
    try:
        if kr_codes:
            for code6, q in (await fetch_naver_prices_light(kr_codes)).items():
                _국내시세_담기(code6, q, ttl)
                받은것.add(("국내", code6))
                ok += 1
        if us_syms:
            data, _ = await fetch_yf_quotes_with_fallback(us_syms)
            for sym, q in data.items():
                if _해외시세_담기(sym, q, ttl):
                    받은것.add(("해외", sym))
                    ok += 1
        # 값이 안 온 종목은 10분 쉰다(알림시세_쉼초). 통째로 터진 때(아래 except)는 원천이 막힌 것이라 쉬게 하지 않는다
        if ok:
            지금 = time.time()
            for 칸, 이름 in [("국내", c) for c in kr_codes] + [("해외", s) for s in us_syms]:
                if (칸, 이름) not in 받은것:
                    _알림시세_쉼[(칸, 이름)] = 지금
    except Exception as e:
        health.record_fail("가격 알림 시세", f"{type(e).__name__}: {e}")
        log.warning("가격 알림 종목 시세 실패: %s", type(e).__name__)
        return ok, len(kr_codes) + len(us_syms)

    받으려던 = len(kr_codes) + len(us_syms)
    if ok:
        health.record_ok("가격 알림 시세", (time.monotonic() - _t) * 1000, f"{ok}/{받으려던}종목")
    else:
        health.record_fail("가격 알림 시세", f"{받으려던}종목 모두 실패")
    return ok, 받으려던


async def 가격알림_루프():
    """알림 종목 시세를 받고 → 걸어 둔 알림을 확인하고 → 공모주 청약 아침 알림 때인지 본다.
    벽시계로 간격을 맞춘다(작업 시간이 쌓이지 않게).

    서버가 막 떴을 때는 한 간격 쉬고 시작한다 — 깨운 사람의 첫 화면과 부딪치지 않게.

    공모주 아침 알림(평일 8:30~9:00 에 한 번)이 여기 있는 까닭 — 예전에는 주기 갱신(periodic_refresh)
    안에 있었는데, 그 루프는 사람이 10분 동안 안 쓰면 통째로 쉰다. 아무도 앱을 안 여는 이른 아침에는
    서버가 깨어 있어도 알림이 안 나갔다. 이 루프는 쉬지 않는다(앱을 닫고 기다리는 알림이 할 일이다)."""
    log.info("가격 알림 루프 시작")
    await asyncio.sleep(알림_확인_간격)
    while True:
        시작 = time.monotonic()
        try:
            await 알림종목_시세_받기()
        except Exception as e:
            log.warning("가격 알림 종목 시세 건너뜀: %s", type(e).__name__)
        try:
            from app.services.alert_checker import 확인하기
            await asyncio.get_running_loop().run_in_executor(None, 확인하기)
        except Exception as e:
            log.debug("가격 알림 확인 건너뜀: %s", type(e).__name__)
        try:
            from app.services import push_service
            await asyncio.get_running_loop().run_in_executor(None, push_service.아침_챙기기)
        except Exception as e:
            log.debug("공모주 아침 알림 건너뜀: %s", type(e).__name__)
        await asyncio.sleep(max(1.0, 알림_확인_간격 - (time.monotonic() - 시작)))
