"""야후의 '열쇠'(crumb)를 아껴 쓴다 — 실적 예상치·ETF 배당·목표주가 같은 '요약'(quoteSummary)이 운영에서 늘 거절된 까닭.

야후는 요약과 묶음 시세(v7/quote)에 쿠키와 짝이 되는 열쇠를 요구한다. 열쇠는 getcrumb 에서 받는데, 그곳은 조금만 자주 물어도
'Too Many Requests'(429)로 한동안 막는다. 그런데 yfinance(1.7.0, YfData._make_request)는
  · 열쇠가 필요 없는 주소(차트·재무 시계열)에도 요청마다 먼저 열쇠를 찾고,
  · 없는 종목의 404 하나에도 들고 있던 멀쩡한 열쇠를 버리고 새로 묻고,
  · 막힌 동안에는 요약 하나에 열쇠를 두 번씩 묻는다.
세어 보니 막힌 채로 주요 종목을 한 번 훑으면 열쇠만 900번쯤 물었다 — 막힘을 스스로 늘린 셈이다. 게다가 서버가 다시 뜨면
(디스크가 빈다) 어쩌다 받아 둔 열쇠도 사라졌다.

그래서 yfinance 가 요청을 보내는 자리만 갈아 끼운다(야후열쇠_걸기 — yf_service 가 yfinance 를 읽은 바로 뒤에 부른다).
  · 열쇠가 필요 없는 주소는 그대로 한 번 묻는다. 404 를 받아도 열쇠를 안 버린다.
  · 받은 열쇠는 쿠키와 함께 DB 에 남긴다 — 다시 뜬 서버도 그것을 쓴다(다른 세션에 옮겨 심어도 된다: 실측).
  · 열쇠가 거절되면(401) 한 번만 새로 받는다. 못 받으면 쉬었다가(5분 → 두 배씩 → 30분) 다시 묻고, 쉬는 동안에는 열쇠가 필요한
    요청을 아예 안 보내고 곧바로 YFRateLimitError 를 낸다. 예전엔 거절(401)을 yfinance 가 '자료 없음' 으로 바꿔 줘서, 부른 쪽이
    빈 값을 하루씩 담았다 — 이제 '못 받음' 과 '없음' 이 갈린다."""
from __future__ import annotations

import contextlib
import logging
import re
import threading
import time
from urllib.parse import urlsplit

log = logging.getLogger(__name__)

#: 열쇠가 있어야 답하는 길(앞부분)
_열쇠길 = ("/v10/finance/quoteSummary", "/v7/finance/quote", "/v7/finance/options", "/v1/finance/screener",
         "/v1/finance/visualization", "/v1/finance/sectors", "/v1/finance/industries")
_열쇠주소 = ("https://query1.finance.yahoo.com/v1/test/getcrumb", "https://query2.finance.yahoo.com/v1/test/getcrumb")
_쿠키주소 = "https://fc.yahoo.com"
_DB칸 = "YF_KEY"
#: 열쇠를 못 받으면 쉬는 시간(초) — 거듭 막히면 두 배씩. 자료 쪽이 429 면 열쇠는 두고 더 짧게 쉰다
첫쉼, 긴쉼 = 300.0, 1800.0
자료_첫쉼, 자료_긴쉼 = 60.0, 600.0
#: 열쇠 받는 요청 하나의 시한, 남이 받는 동안 기다려 주는 상한(초)
_열쇠시한, _열쇠기다림 = 6.0, 8.0

#: DB 에 남기고 읽나 — 검사에서는 끈다(conftest)
DB씀 = True


class _상태:
    """서버 하나에 열쇠 하나. 짝(열쇠, 쿠키들)은 통째로 갈아 끼운다 — 읽는 쪽이 반쪽을 보지 않게"""

    def __init__(self):
        self.짝: "tuple[str, tuple] | None" = None
        self.DB봄 = False
        self.쉼끝 = self.쉼 = 0.0                  # 열쇠를 다시 물을 때, 지금 쉬는 길이
        self.자료쉼끝 = self.자료쉼 = 0.0
        self.물음 = self.거절 = 0                  # 뜬 뒤로 getcrumb 에 물은 수, 그중 못 받은 수
        self.왜 = None                             # 마지막으로 못 받은 까닭 — HTTP 상태나 오류 이름


_지금 = _상태()
_문 = threading.Lock()                             # 열쇠를 받는 일은 한 번에 하나


def 다시() -> None:
    """처음으로 — 검사용"""
    global _지금
    _지금 = _상태()


def 상태() -> dict:
    """/health 에 싣는 한 줄 — 열쇠가 있나, 몇 초 더 쉬나, 뜬 뒤로 몇 번 물어 몇 번 거절됐나, 마지막 거절은 왜였나"""
    s, 지금 = _지금, time.time()
    return {"key": s.짝 is not None, "rest": max(0, round(max(s.쉼끝 if s.짝 is None else 0.0, s.자료쉼끝) - 지금)),
            "asked": s.물음, "refused": s.거절, "why": s.왜}


def 쉬는중인가() -> bool:
    """열쇠가 필요한 것을 지금 물어도 소용없나"""
    s, 지금 = _지금, time.time()
    return 지금 < s.자료쉼끝 or (s.짝 is None and 지금 < s.쉼끝)


def 되는중인가() -> bool:
    """열쇠를 들고 있고 쉬지도 않나 — 요약에 기대는 큰 일(시장 전체 다시 훑기)은 이럴 때만 미리 한다"""
    return _지금.짝 is not None and not 쉬는중인가()


def 열쇠드나(주소: str) -> bool:
    """열쇠가 있어야 답하는 주소인가"""
    return urlsplit(주소).path.startswith(_열쇠길)


# ── 쿠키 ────────────────────────────────────────────────────
def _쿠키통(세션):
    return getattr(세션.cookies, "jar", 세션.cookies)       # curl_cffi · requests


def _쿠키들(세션) -> list:
    """세션이 들고 있는 야후 쿠키 [(이름, 값, 도메인, 길)]"""
    통 = _쿠키통(세션)
    with getattr(통, "_cookies_lock", None) or contextlib.nullcontext():
        return [(c.name, c.value, c.domain, c.path) for c in 통 if (c.domain or "").lstrip(".") == "yahoo.com" and c.value]


def _심기(세션, 쿠키: tuple) -> None:
    """열쇠와 짝이 되는 쿠키를 세션에 — 다른 답이 쿠키를 바꿔 놓았거나 세션이 새것이면 열쇠가 거절된다"""
    있는 = {(이름, 도메인, 길): 값 for 이름, 값, 도메인, 길 in _쿠키들(세션)}
    for 이름, 값, 도메인, 길 in 쿠키:
        if 있는.get((이름, 도메인, 길)) != 값:
            세션.cookies.set(이름, 값, domain=도메인, path=길)


def _쿠키_새로(세션) -> None:
    통 = _쿠키통(세션)
    for 이름, _값, 도메인, 길 in _쿠키들(세션):
        with contextlib.suppress(KeyError):
            통.clear(도메인, 길, 이름)
    with contextlib.suppress(Exception):                # 404 로 답하지만 쿠키는 준다. 안 되면 열쇠 쪽에서 드러난다
        세션.get(url=_쿠키주소, timeout=_열쇠시한, allow_redirects=True)


# ── 열쇠 ────────────────────────────────────────────────────
def _묻기(세션, 주소: str) -> "tuple[int, str]":
    _지금.물음 += 1
    try:
        r = 세션.get(url=주소, timeout=_열쇠시한, allow_redirects=True)
        return r.status_code, (r.text or "").strip()
    except Exception as e:
        return 0, type(e).__name__


def _열쇠인가(상태값: int, 글: str) -> bool:
    """막히면 'Too Many Requests', 동의 화면이면 HTML, 쿠키가 틀리면 JSON 이 온다 — 그것을 열쇠로 들고 다니지 않게"""
    return 상태값 == 200 and 0 < len(글) <= 40 and not re.search(r"[\s<{]", 글)


def _새로받기(야후) -> bool:
    """getcrumb 에 묻는다 → 받았나. 못 받으면 쉰다"""
    세션 = 야후._session
    if not _쿠키들(세션):
        _쿠키_새로(세션)
    상태값, 글 = _묻기(세션, _열쇠주소[0])
    if not _열쇠인가(상태값, 글):
        _쿠키_새로(세션)                              # 쿠키가 낡았을 수 있다 — 새것으로 다른 주소에 한 번 더
        상태값, 글 = _묻기(세션, _열쇠주소[1])
    if not _열쇠인가(상태값, 글) and 상태값 not in (0, 429):
        with contextlib.suppress(Exception):            # 유럽처럼 동의가 먼저인 곳 — yfinance 의 동의 절차를 빌린다
            야후._cookie = None
            if 야후._get_cookie_csrf(_열쇠시한):
                상태값, 글 = _묻기(세션, _열쇠주소[1])
    if not _열쇠인가(상태값, 글):
        _지금.거절 += 1
        _지금.왜 = 상태값 or 글
        _쉬기()
        log.info("야후 열쇠를 못 받았다(%s) — %d초 쉰다", 상태값 or 글, _지금.쉼)
        return False
    _지금.짝, _지금.쉼, _지금.쉼끝, _지금.왜 = (글, tuple(_쿠키들(세션))), 0.0, 0.0, None
    return True


def _쉬기() -> None:
    _지금.쉼 = min(max(_지금.쉼 * 2, 첫쉼), 긴쉼)
    _지금.쉼끝 = time.time() + _지금.쉼


def _자료_쉬기() -> None:
    _지금.자료쉼 = min(max(_지금.자료쉼 * 2, 자료_첫쉼), 자료_긴쉼)
    _지금.자료쉼끝 = time.time() + _지금.자료쉼


def _DB에서() -> None:
    """지난 프로세스가 받아 둔 열쇠"""
    from app.services.screening import store
    값, _때 = store.읽기(_DB칸)
    try:
        if 값 and _열쇠인가(200, 값["crumb"]) and (쿠키 := tuple((n, v, d, p) for n, v, d, p in 값["cookies"])):
            _지금.짝 = (값["crumb"], 쿠키)
    except (KeyError, TypeError, ValueError):
        pass


def _열쇠얻기(야후) -> "str | None":
    """지금 쓸 열쇠 — 들고 있는 것, DB 에 남긴 것, 새로 받은 것 순. 쉬는 중이거나 못 받으면 None"""
    if time.time() < _지금.자료쉼끝:
        return None
    if (짝 := _지금.짝) is None:
        if not _문.acquire(timeout=_열쇠기다림):
            return None
        try:
            새것 = False
            if _지금.짝 is None and not _지금.DB봄:
                _지금.DB봄 = True
                if DB씀:
                    _DB에서()
            if _지금.짝 is None:
                if time.time() < _지금.쉼끝:
                    return None
                새것 = _새로받기(야후)
            짝 = _지금.짝
        finally:
            _문.release()
        if 짝 is None:
            return None
        if 새것 and DB씀:
            from app.services.screening import store
            store.남기기(_DB칸, {"crumb": 짝[0], "cookies": [list(c) for c in 짝[1]]})
    _심기(야후._session, 짝[1])
    return 짝[0]


def _버리기(열쇠: str) -> None:
    """거절된 열쇠 — 그새 남이 새로 받아 둔 것은 안 버린다"""
    with _문:
        if _지금.짝 is not None and _지금.짝[0] == 열쇠:
            _지금.짝 = None


def 야후열쇠_걸기() -> bool:
    """yfinance 가 요청을 보내는 자리(YfData._make_request)를 갈아 끼운다. 갈아 끼웠으면 True"""
    try:
        from yfinance.config import YfConfig
        from yfinance.data import YfData, _is_transient_error, _normalize_proxy
        from yfinance.exceptions import YFException, YFRateLimitError
        YfData._make_request
    except Exception as e:                     # yfinance 속이 바뀌면 예전처럼 yfinance 가 알아서 한다
        log.warning("야후 열쇠를 아껴 쓰게 못 했다: %s", type(e).__name__)
        return False

    def 보내기(보내는법, 요청: dict):
        for 번 in range(YfConfig.network.retries + 1):
            try:
                return 보내는법(**요청)
            except Exception as e:
                if 번 >= YfConfig.network.retries or not _is_transient_error(e):
                    raise
                time.sleep(2 ** 번)

    def _make_request(self, url, request_method, body=None, params=None, timeout=30, data=None):
        if YfConfig.network.proxy is not None:
            self._session.proxies = _normalize_proxy(YfConfig.network.proxy)
        if "crumb" in (params or {}):
            raise YFException("Don't manually add 'crumb' to params dict, let data.py handle it")
        요청 = {"url": url, "params": dict(params or {}), "timeout": timeout}
        if body:
            요청["json"] = body
        if data:
            요청["data"], 요청["headers"] = data, {"Content-Type": "application/json"}

        if not 열쇠드나(url):
            답 = 보내기(request_method, 요청)
            if 답.status_code >= 500:
                답 = 보내기(request_method, 요청)          # 잠깐의 장애 — 한 번만 더
            if 답.status_code == 429:
                raise YFRateLimitError()
            if 답.status_code != 401:
                return 답
            # 열쇠를 요구하게 바뀐 주소 — 아래에서 열쇠를 들고 다시
        for _ in range(2):
            if (열쇠 := _열쇠얻기(self)) is None:
                raise YFRateLimitError()
            답 = 보내기(request_method, {**요청, "params": {**요청["params"], "crumb": 열쇠}})
            if 답.status_code == 401:
                _버리기(열쇠)
                continue
            if 답.status_code == 429:
                _자료_쉬기()
                raise YFRateLimitError()
            if 답.status_code >= 500:                     # yfinance 는 이것도 '자료 없음' 으로 바꾼다
                raise OSError(f"야후 HTTP {답.status_code}")
            _지금.자료쉼 = 0.0
            return 답
        _쉬기()                                          # 새 열쇠도 거절됐다
        raise YFRateLimitError()

    _make_request._열쇠아낌 = True
    YfData._make_request = _make_request
    return True
