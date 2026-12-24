"""야후 세션 — 요청마다 시한을 걸고, 쿠키 저장소를 먼저 열고, 열쇠(crumb)를 아껴 쓰게 한다."""
from __future__ import annotations

import logging
import os
import warnings

from app.core.lazy_modules import pd, yf
from app.services.market.yahoo_crumb import 야후열쇠_걸기

log = logging.getLogger(__name__)


# ── 야후 요청마다 시한 ─────────────────────────────────────────
# yfinance 는 요청마다 timeout 을 넘기긴 하는데 기본이 30초다(재무제표·info 따위). 야후가 답을 미루면 스레드
# 하나가 그만큼 묶이고, 종목 상세가 야후에 대여섯 가지를 한꺼번에 묻는 화면이라 풀이 금방 찬다. 요청 하나가
# 이 시한을 못 넘게 세션에 건다(이미 더 짧게 부른 것은 그대로). 환경변수 YF_REQUEST_TIMEOUT(초)으로 바꾼다.
YF_요청시한 = float(os.getenv("YF_REQUEST_TIMEOUT", 10))


def _시한_줄이기(t):
    if t is None:
        return YF_요청시한
    if isinstance(t, (int, float)):
        return min(float(t), YF_요청시한)
    if isinstance(t, tuple):
        return tuple(_시한_줄이기(x) for x in t)
    return t


def _세션에_시한(세션) -> None:
    """세션의 요청마다 시한을 건다(한 세션에 한 번만). get·post 도 안에서 request 를 부른다"""
    if 세션 is None or getattr(세션, "_시한걸림", False):
        return
    원래 = 세션.request

    def 시한있는_요청(*a, **kw):
        kw["timeout"] = _시한_줄이기(kw.get("timeout"))
        return 원래(*a, **kw)

    세션.request = 시한있는_요청
    세션._시한걸림 = True


def 야후세션_시한_걸기() -> bool:
    """yfinance 가 같이 쓰는 세션(YfData — 하나뿐이다)의 요청마다 시한을 건다. 걸었으면 True.

    세션을 한 번 갈아 끼우는 것으로는 모자란다 — yf.download 는 부를 때마다 새 세션을 지어 YfData 에 끼운다
    (market_extras 가 부른다). 그러면 그때부터 시한 없는 세션으로 돌았다(전체 시험이 잡았다). 그래서 세션을
    정하는 자리(YfData._set_session)에 걸어, 나중에 끼우는 세션에도 시한이 붙게 한다."""
    try:
        from yfinance.data import YfData
        정하기 = YfData._set_session
        if not getattr(정하기, "_시한걸기", False):
            def 시한걸어_정하기(self, session):
                _세션에_시한(session)
                return 정하기(self, session)
            시한걸어_정하기._시한걸기 = True
            YfData._set_session = 시한걸어_정하기
        _세션에_시한(getattr(YfData(), "_session", None))    # 이미 지어 둔 세션에도
        return True
    except Exception as e:                     # yfinance 속이 바뀌면 시한 없이(예전처럼) 돈다
        log.warning("야후 요청 시한을 못 걸었다: %s", type(e).__name__)
        return False


def 야후저장소_준비() -> bool:
    """yfinance 가 시간대·쿠키를 담아 두는 작은 DB(~/.cache/py-yfinance)를 한 스레드에서 먼저 연다. 열었으면 True.

    yfinance 는 처음 쓰는 순간에 그 폴더를 만드는데 '없나 보고, 없으면 만든다' 가 두 걸음이다. 새로 뜬 서버(디스크가 비어
    있다)에서 여러 스레드가 한꺼번에 처음 쓰면, 늦은 쪽이 '이미 있다' 는 오류를 받고 그 저장소를 **꺼질 때까지** 안 쓴다 —
    뜰 때마다 제비뽑기였다(실측 12번 중 쿠키 8번, 시간대 11번 꺼짐). 쿠키 저장소가 꺼지면 야후 요청마다 쿠키를 새로 받고,
    그 일을 자물쇠를 쥔 채 해서 함께 보낸 요청이 한 줄로 선다. 시간대 저장소가 꺼지면 일봉을 받을 때마다 시간대를 한 번
    더 묻는다."""
    try:
        from yfinance import cache as 저장소
        for 이름 in ("_TzDBManager", "_CookieDBManager", "_ISINDBManager"):
            if 관리 := getattr(저장소, 이름, None):
                os.makedirs(관리.get_location(), exist_ok=True)
        저장소.get_tz_cache().initialise()
        저장소.get_cookie_cache().initialise()
        return True
    except Exception as e:                     # 못 열면 예전처럼 yfinance 가 알아서 한다
        log.warning("야후 저장소를 미리 못 열었다: %s", type(e).__name__)
        return False


def 야후세션():
    """yfinance 가 지금 쓰는 세션 — yf.download(session=…) 에 넘긴다. 못 얻으면 None(그러면 yfinance 가 새로 짓는다).

    yf.download 는 안 넘기면 부를 때마다 새 세션을 지어 모두가 같이 쓰는 자리에 끼운다. 새 세션에는 쿠키도, 열어 둔 연결도
    없어서 그다음 야후 요청들이 401 을 받고 쿠키와 열쇠(crumb)를 처음부터 다시 받았다 — 금리·환율을 갱신할 때마다."""
    try:
        return getattr(yf.data.YfData(), "_session", None)
    except Exception:
        return None


# yfinance 는 처음 쓸 때 읽는다(core/lazy_modules) — 읽은 바로 뒤, 누가 쓰기 전에 시한을 걸고 저장소를 열고 열쇠를 아끼게 한다
yf.읽은뒤(야후세션_시한_걸기)
yf.읽은뒤(야후저장소_준비)
yf.읽은뒤(야후열쇠_걸기)

# 일봉은 history(raise_errors=True) 로 받는다(아래 _야후일봉). yfinance 는 이 인자 대신 전역 설정
# (yf.config.debug.hide_exceptions)을 끄라고 경고하지만, 전역을 끄면 앱의 다른 야후 호출이 모두 예외를 던지게 된다.
# 이 호출만 바꾸고 그 경고는 숨긴다
warnings.filterwarnings("ignore", message="'raise_errors' deprecated", category=DeprecationWarning)


def _야후일봉(symbol: str, **받을것) -> "pd.DataFrame | None":
    """야후 일봉 표 — 없는 종목(야후가 '자료 없음' 이라 답했다)은 None, 받다가 실패(네트워크·야후 장애)는 예외 그대로.

    yfinance 는 기본으로 둘 다 빈 표를 주고 로그만 남긴다. 그러면 부른 쪽이 둘을 가르지 못한다 — 주가예측이 없는
    종목에 '잠시 뒤 다시 해 주세요' 라고 하거나, 거꾸로 잠깐의 실패를 '없는 종목' 이라며 다시 시도를 내밀지 않는다"""
    try:
        return yf.Ticker(symbol).history(**받을것, raise_errors=True)
    except yf.exceptions.YFTickerMissingError:            # 자료 없음(YFPricesMissingError) · 시간대 없음(YFTzMissingError)
        return None
