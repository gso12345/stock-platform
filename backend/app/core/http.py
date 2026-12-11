"""외부 호출(네이버·야후·KIS·뉴스 피드…)이 함께 쓰는 SSL 설정과 클라이언트.

httpx 는 클라이언트를 만들 때마다(httpx.get 도 속으로 하나 만든다) 인증서
묶음(certifi, 270KB)을 처음부터 다시 읽어 SSL 설정을 새로 짓는다. 한 번에
25~30ms 인데, 0.15 CPU 에서 재 보니 한 번에 0.2초(최대 0.4초)였다.
`async def` 안에서 만들면 그동안 이벤트 루프가 멈춰서, 그 순간 들어온
다른 사람의 요청까지 같이 선다.

이런 곳이 서른여덟 군데였고, 서버가 깨어난 뒤 10초 동안만 130번 넘게
지었다. 공유 설정으로 바꿔 0.15 CPU 에서 재 보니 깨어난 뒤 첫 응답이
43초 → 24초로 줄었다.

그래서 한 번만 짓고 모두 `verify=SSL` 로 이것을 넘겨받는다.

· httpx.create_ssl_context() 로 짓는다 — 지금까지와 똑같이 SSL_CERT_FILE·
  SSL_CERT_DIR 환경변수를 따른다. ssl.create_default_context(certifi) 를
  직접 부르면 그 둘을 조용히 무시하게 된다.
· 여러 스레드가 같이 읽어도 안전하다. 다만 httpcore 가 연결마다
  set_alpn_protocols 로 이 설정을 고쳐 쓴다 — 모두 http/1.1 이라 늘 같은
  값을 쓰므로 괜찮지만, 어디선가 http2=True 를 켜면 그 클라이언트에는
  이것을 넘기지 말 것.

── 클라이언트도 같이 쓴다(이름마다 하나) ─────────────────────────

SSL 설정만 나눠도 클라이언트는 여전히 호출마다 새로 지었다 — 연결(TCP·TLS 악수)을 매번 새로 맺는다. 국내
종목 상세는 요청마다 네이버 두 건을 새 클라이언트로 받았고, Finnhub·DART·FMP 는 호출마다 httpx.get(속으로
새 클라이언트)이었다. 이름(원천)마다 하나를 지어 두고 같이 쓴다.

  · 공용_동기(이름)        — 스레드에서 부르는 동기 클라이언트. httpx.Client 는 여러 스레드가 같이 써도 된다.
  · 빌린_비동기(이름)      — async with 로 빌려 쓰는 비동기 클라이언트.

**AsyncClient 는 만든 이벤트 루프에서만 쓸 수 있다**(연결 풀이 그 루프에 묶인다). 그래서 서버의 루프
(lifespan 이 `서버루프_정하기` 로 알려 준다)에서 부를 때만 같이 쓰고, 다른 루프(시험의 asyncio.run, 스레드 안의
asyncio.run)에서는 예전처럼 빌릴 때마다 짓고 돌려줄 때 닫는다. 앱이 끝날 때 `같이쓰는것_닫기` 가 닫는다.

시험이 httpx.AsyncClient·httpx.Client 를 가짜로 갈아 끼우면(여러 시험이 그렇게 한다) 같이 쓰는 것을 안 쓰고
그 가짜로 매번 짓는다 — 미리 지어 둔 진짜가 가짜를 비켜 가지 않게.
"""
from __future__ import annotations

import asyncio
import contextlib
import threading

import httpx

SSL = httpx.create_ssl_context()

#: 지어 둔 진짜 클래스 — 시험이 바꿔 끼웠는지 알아보는 데 쓴다
_진짜_동기 = httpx.Client
_진짜_비동기 = httpx.AsyncClient

_자물쇠 = threading.Lock()
_동기들: dict[str, httpx.Client] = {}
_비동기들: dict[str, httpx.AsyncClient] = {}
_서버루프: list = [None]


def 서버루프_정하기(루프=None) -> None:
    """lifespan 이 부른다 — 이 루프에서만 비동기 클라이언트를 같이 쓴다."""
    _서버루프[0] = 루프 or asyncio.get_running_loop()


def 공용_동기(이름: str, **설정) -> httpx.Client:
    """이름마다 하나인 동기 클라이언트. 설정(timeout·headers 따위)은 처음 지을 때만 쓴다 — 요청마다 다른 시한은
    .get(..., timeout=) 으로 넘긴다. 닫지 말 것(같이 쓴다)."""
    if httpx.Client is not _진짜_동기:
        return httpx.Client(**설정, verify=SSL)     # 시험이 가짜를 끼웠다 — 그것으로
    c = _동기들.get(이름)
    if c is None or c.is_closed:
        with _자물쇠:
            c = _동기들.get(이름)
            if c is None or c.is_closed:
                c = httpx.Client(**설정, verify=SSL)
                _동기들[이름] = c
    return c


@contextlib.asynccontextmanager
async def 빌린_비동기(이름: str, **설정):
    """async with 빌린_비동기("naver", timeout=10, headers=…) as cl: — 서버 루프면 같이 쓰는 것, 아니면 새로 지어
    다 쓰면 닫는다."""
    try:
        지금루프 = asyncio.get_running_loop()
    except RuntimeError:
        지금루프 = None
    같이 = (지금루프 is not None and 지금루프 is _서버루프[0]
            and httpx.AsyncClient is _진짜_비동기)
    if not 같이:
        async with httpx.AsyncClient(**설정, verify=SSL) as cl:
            yield cl
        return
    cl = _비동기들.get(이름)
    if cl is None or cl.is_closed:
        cl = httpx.AsyncClient(**설정, verify=SSL)
        _비동기들[이름] = cl
    yield cl


async def 같이쓰는것_닫기() -> None:
    """앱이 끝날 때 — 열어 둔 연결을 닫는다."""
    비동기, 동기 = list(_비동기들.values()), list(_동기들.values())
    _비동기들.clear()
    with _자물쇠:
        _동기들.clear()
    for cl in 비동기:
        with contextlib.suppress(Exception):
            await cl.aclose()
    for c in 동기:
        with contextlib.suppress(Exception):
            c.close()
    _서버루프[0] = None
