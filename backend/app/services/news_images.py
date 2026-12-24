"""뉴스 사진 — 그림 없는 기사의 대표 사진(og:image)을 찾는다(사용자: "뉴스 사진 모두 나오도록 해줘").

종목 뉴스 가운데 구글 뉴스 검색에서 온 기사는 그림이 없다. 구글 뉴스 RSS 는 언론사 주소 대신 돌려보내는 주소
(news.google.com/rss/articles/…)만 주고, 그 안에 사진도 없다. 그래서 두 번 묻는다.
  1) 구글 기사면에 적힌 서명(data-n-a-sg)·시각(data-n-a-ts)으로 구글에 진짜 주소를 묻는다(batchexecute — 구글 뉴스
     화면이 쓰는 것과 같은 길)
  2) 언론사 기사면의 og:image(없으면 twitter:image)를 읽는다
실측(12/20, GitHub 러너): 구글 기사 4건 모두 풀렸고(0.1~0.2초) 언론사 4곳 모두 og:image 가 있었다(1~4초).

바깥 주소를 서버가 대신 받는 일이라 막는다(SSRF).
  · 아무 주소나 받지 않는다 — 우리 종목 뉴스가 내준 '그림 없는 기사' 주소만(등록 → 라우트가 확인)
  · http(s)·기본 포트·계정 없는 주소만, 이름이 가리키는 IP 가 모두 공인이어야 한다(사설·루프백·링크로컬·예약·
    멀티캐스트 거절). 넘겨주기(redirect)는 따라가지 않고 한 번씩 다시 검사하며 3번까지. 붙은 뒤에도 상대 IP 를 본다
  · 받는 양 512KB(</head> 를 만나면 그만), 한 번에 6초, 서버 전체 동시 6건
  · 찾은 것 24시간, 못 찾은 것 1시간 기억 — 같은 기사를 다시 묻지 않는다

기억은 공용 캐시(app.core.cache)에 두지 않는다 — 공용 캐시는 쓰는 값마다 '지난 값' 사본도 남겨, 기사 주소 수천
칸이 바깥이 막혔을 때 쓸 다른 지난 값(종목 상세 따위)을 밀어낸다. 여기 상한사전 두 개로 따로 센다.
"""
from __future__ import annotations

import asyncio
import hashlib
import html as _html
import ipaddress
import json
import logging
import re
import socket
import time
from urllib.parse import quote, urljoin, urlparse

import httpx

from app.core.bounded_dict import 상한사전

log = logging.getLogger(__name__)

#: 기사면을 받을 때의 머리 — 휴대폰 크롬처럼(봇 꼴 머리를 막는 언론사가 있다)
_머리 = {
    "User-Agent": "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/131.0 Mobile Safari/537.36",
    "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.5",
    "Accept-Language": "ko-KR,ko;q=0.9,en;q=0.6",
}
#: 구글에 물을 때 — 유럽 지역 서버면 동의 화면(consent.google.com)으로 돌려보내는 일이 있어 미리 동의 쿠키를 단다
_구글머리 = {**_머리, "Cookie": "CONSENT=YES+"}

시한 = 6.0
전체시한 = 15.0
최대바이트 = 512 * 1024
넘겨주기_최대 = 3
찾음_초 = 24 * 3600
못찾음_초 = 3600
등록_초 = 24 * 3600
동시_최대 = 6

#: 열쇠 → 만료 시각. 종목 뉴스 한 번에 그림 없는 기사 수십 건 — 8천 칸이면 하루 종목 백여 개를 넉넉히 덮는다
_등록 = 상한사전(8000)
#: 열쇠 → (사진 주소 또는 "", 만료 시각)
_기억 = 상한사전(5000)
#: 시험이 가짜 운반(httpx.MockTransport)을 끼우는 자리 — 운영에서는 None(진짜 연결)
_운반: "httpx.AsyncBaseTransport | None" = None

_구글기사꼴 = re.compile(r"^/(?:rss/)?articles/([A-Za-z0-9_-]{10,1000})/?$")
_서명꼴 = re.compile(r'data-n-a-sg="([A-Za-z0-9_-]{1,500})"')
_시각꼴 = re.compile(r'data-n-a-ts="(\d{1,20})"')
_메타꼴 = re.compile(r"<meta\b[^>]*>", re.I)
_이름꼴 = re.compile(r'\s(?:property|name|itemprop)\s*=\s*["\']?([^"\'\s>]+)', re.I)
_내용꼴 = re.compile(r'\scontent\s*=\s*(?:"([^"]*)"|\'([^\']*)\'|([^\s"\'>]+))', re.I)
#: 앞에 있을수록 먼저 — og:image 가 대표 사진, twitter:image 는 그다음
_사진이름들 = ("og:image:secure_url", "og:image", "og:image:url", "twitter:image", "twitter:image:src", "image")


def _열쇠(링크: str) -> str:
    return hashlib.sha1(링크.encode("utf-8", "replace"), usedforsecurity=False).hexdigest()[:20]


# ── 등록 — 우리가 내준 주소만 받는다 ────────────────────────────────

def 등록(링크들) -> None:
    """종목 뉴스 라우트가 부른다 — 그림 없는 기사의 주소를 '물어봐도 되는 것' 으로 적어 둔다"""
    끝 = time.time() + 등록_초
    for 링크 in 링크들 or ():
        if isinstance(링크, str) and 링크.startswith(("http://", "https://")) and len(링크) <= 2000:
            _등록[_열쇠(링크)] = 끝


def 등록됐나(링크: str) -> bool:
    if not isinstance(링크, str) or not 링크:
        return False
    끝 = _등록.get(_열쇠(링크))
    return 끝 is not None and 끝 > time.time()


def 기억(링크: str) -> str | None:
    """찾아 둔 것 — 사진 주소, 못 찾았으면 "" , 아직 안 물었거나 기억이 지났으면 None"""
    값 = _기억.get(_열쇠(링크))
    if not 값 or 값[1] <= time.time():
        return None
    return 값[0]


def _기억하기(링크: str, 사진: str | None) -> None:
    _기억[_열쇠(링크)] = (사진 or "", time.time() + (찾음_초 if 사진 else 못찾음_초))


def 비우기() -> None:
    """시험마다 새로"""
    _등록.clear()
    _기억.clear()


# ── 주소 검사 ─────────────────────────────────────────────────────

def _공인ip(값: str) -> bool:
    try:
        ip = ipaddress.ip_address(값.split("%")[0])
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return bool(ip.is_global) and not (ip.is_multicast or ip.is_unspecified or ip.is_reserved
                                       or ip.is_loopback or ip.is_link_local or ip.is_private)


async def _공인주소인가(주소: str) -> bool:
    try:
        p = urlparse(주소)
        port = p.port
    except ValueError:
        return False
    if p.scheme not in ("http", "https") or not p.hostname or p.username or p.password:
        return False
    if port not in (None, 80, 443):
        return False
    try:
        정보 = await asyncio.get_running_loop().getaddrinfo(
            p.hostname, port or (443 if p.scheme == "https" else 80), type=socket.SOCK_STREAM)
    except Exception:
        return False
    return bool(정보) and all(_공인ip(str(i[4][0])) for i in 정보)


def _붙은곳이_공인인가(응답) -> bool:
    """이름을 검사한 뒤 붙는 사이에 IP 가 바뀌었을 수 있다(DNS 되붙이기) — 실제로 붙은 상대를 본다. 못 보면 통과"""
    try:
        연결 = 응답.extensions.get("network_stream")
        상대 = 연결.get_extra_info("server_addr") if 연결 is not None else None
    except Exception:
        return True
    return True if not 상대 else _공인ip(str(상대[0]))


# ── 구글 뉴스 주소 풀기 ───────────────────────────────────────────

def 구글기사인가(링크: str) -> bool:
    try:
        p = urlparse(링크)
    except ValueError:
        return False
    return p.scheme == "https" and p.hostname == "news.google.com" and bool(_구글기사꼴.match(p.path))


async def _구글풀기(cl, 링크: str) -> str | None:
    gid = _구글기사꼴.match(urlparse(링크).path).group(1)
    r = await cl.get(f"https://news.google.com/rss/articles/{gid}", headers=_구글머리, follow_redirects=True)
    if r.status_code != 200 or r.url.host != "news.google.com":
        return None
    서명, 시각 = _서명꼴.search(r.text), _시각꼴.search(r.text)
    if not (서명 and 시각):
        return None
    묻기 = [["Fbv4je", (
        '["garturlreq",[["X","X",["X","X"],null,null,1,1,"US:en",null,1,null,null,null,null,null,0,1],'
        f'"X","X",1,[1,1,1],1,1,null,0,0,null,0],"{gid}",{시각.group(1)},"{서명.group(1)}"]'
    )]]
    r2 = await cl.post(
        "https://news.google.com/_/DotsSplashUi/data/batchexecute",
        content=("f.req=" + quote(json.dumps([묻기]))).encode(),
        headers={**_구글머리, "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8"},
    )
    if r2.status_code != 200:
        return None
    try:
        주소 = json.loads(json.loads(r2.text.split("\n\n")[1])[:-2][0][2])[1]
    except Exception:
        return None
    return 주소 if isinstance(주소, str) and 주소.startswith(("http://", "https://")) and len(주소) <= 2000 else None


# ── 기사면에서 대표 사진 ─────────────────────────────────────────

def 대표사진(본문: str, 기준: str) -> str | None:
    """<meta property="og:image" content="…"> 꼴을 읽는다(속성 차례·따옴표가 제각각). 상대 주소는 기사 주소로 풀고,
    http 는 https 로(화면의 CSP 가 https 그림만 받는다)"""
    from app.services.news_service import _safe_url
    찾은 = {}
    for 태그 in _메타꼴.findall(본문 or ""):
        이름, 내용 = _이름꼴.search(태그), _내용꼴.search(태그)
        if not 이름 or not 내용:
            continue
        k = 이름.group(1).lower()
        if k in _사진이름들 and k not in 찾은:
            찾은[k] = next(g for g in 내용.groups() if g is not None)
    for k in _사진이름들:
        v = (찾은.get(k) or "").strip()
        if not v:
            continue
        주소 = urljoin(기준, _html.unescape(v))
        if 주소.startswith("http://"):
            주소 = "https://" + 주소[len("http://"):]
        주소 = _safe_url(주소)
        if 주소 and 주소.startswith("https://") and len(주소) <= 2000:
            return 주소
    return None


async def _기사면받기(cl, 주소: str) -> tuple[str | None, str]:
    """넘겨주기를 손으로 따라가며(매번 검사) 기사면 머리(<head>)까지만 받는다 → (글, 마지막 주소)"""
    for _ in range(넘겨주기_최대 + 1):
        if not await _공인주소인가(주소):
            return None, 주소
        async with cl.stream("GET", 주소, headers=_머리, follow_redirects=False) as r:
            if not _붙은곳이_공인인가(r):
                return None, 주소
            if r.status_code in (301, 302, 303, 307, 308):
                다음 = r.headers.get("location")
                if not 다음:
                    return None, 주소
                주소 = urljoin(주소, 다음)
                continue
            if r.status_code != 200 or "html" not in (r.headers.get("content-type") or "html").lower():
                return None, 주소
            모음 = bytearray()
            async for 조각 in r.aiter_bytes():
                시작 = max(0, len(모음) - 8)
                모음 += 조각
                if len(모음) >= 최대바이트 or 모음.find(b"</head>", 시작) != -1 or 모음.find(b"</HEAD>", 시작) != -1:
                    break
            return bytes(모음[:최대바이트]).decode(r.encoding or "utf-8", "replace"), str(r.url)
    return None, 주소


# ── 바깥에서 부르는 것 ────────────────────────────────────────────

_자리표: dict[int, asyncio.Semaphore] = {}


def _자리() -> asyncio.Semaphore:
    """서버 전체 동시 6건 — 세마포어는 이벤트 루프에 묶여 루프마다 하나"""
    루프 = asyncio.get_running_loop()
    s = _자리표.get(id(루프))
    if s is None:
        _자리표.clear()
        s = _자리표[id(루프)] = asyncio.Semaphore(동시_최대)
    return s


async def _찾기(링크: str) -> str | None:
    """기사마다 새 클라이언트 — 같이 쓰는 클라이언트면 언론사마다 남기는 쿠키가 한없이 쌓인다. 구글 두 번은
    한 연결로 간다"""
    from app.core.http import SSL
    async with httpx.AsyncClient(timeout=시한, verify=SSL, transport=_운반) as cl:
        주소 = 링크
        if 구글기사인가(링크):
            주소 = await _구글풀기(cl, 링크)
            if not 주소:
                return None
        본문, 마지막 = await _기사면받기(cl, 주소)
        return 대표사진(본문, 마지막) if 본문 else None


async def _찾고_기억(링크: str) -> str | None:
    async with _자리():
        있던 = 기억(링크)                     # 기다리는 사이 다른 요청이 찾았을 수 있다
        if 있던 is not None:
            return 있던 or None
        try:
            사진 = await asyncio.wait_for(_찾기(링크), timeout=전체시한)
        except Exception as e:                     # 시한·연결 실패·꼴이 다른 답 — 못 찾은 것으로(1시간)
            log.info("뉴스 사진 못 찾음 %s: %s", urlparse(링크).hostname, type(e).__name__)
            사진 = None
    _기억하기(링크, 사진)
    return 사진


async def 사진찾기(링크: str) -> str | None:
    """링크(구글 돌려보내는 주소 또는 언론사 주소)의 대표 사진 주소 — 못 찾으면 None. 결과를 기억한다.
    같은 기사를 여럿이 한꺼번에 물으면 한 번만 찾는다(core/single_flight)"""
    있던 = 기억(링크)
    if 있던 is not None:
        return 있던 or None
    from app.core.single_flight import 한번만
    return await 한번만(("뉴스사진", _열쇠(링크)), lambda: _찾고_기억(링크))
