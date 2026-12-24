"""
WebSocket — 캐시에서만 읽음 (네트워크 호출 없음)
데이터 갱신은 services/scheduler/ 가 담당

연결이 열려 있는 동안 그 종목을 watched 레지스트리에 등록한다. 스케줄러는
그 목록만 빠르게 갱신하므로, 여기서 등록을 빠뜨리면 해당 종목은 실시간이
아니라 5분짜리 느린 경로로 떨어진다.
"""
import asyncio
import contextlib
import ipaddress
import json
import logging
import time

from fastapi import WebSocket, WebSocketDisconnect

from app.core.cache import cache
from app.core.rate_limit_key import 제한열쇠
from app.services.market import watched
from app.services.market.yf_service.symbols import INDEX_NAMES

log = logging.getLogger(__name__)

#: 접속 주소 → 열린 WebSocket 수. 0 이 되면 지운다 — 예전엔 0 으로 남겨, 주소를 바꿔 가며 붙었다 끊으면 그 칸이
#  끝없이 쌓였다(점검: 연결 50번에 353KB)
_ws_connections: dict[str, int] = {}
_ws_lock = asyncio.Lock()
# 한 접속 주소가 열 수 있는 최대 WebSocket 수.
#
# 주소는 HTTP 요청 제한과 같은 믿을 주소로 센다(core.제한열쇠 — 앞단이 덮어쓰는 True-Client-IP). 예전엔
# ws.client.host 를 썼는데, uvicorn 이 --forwarded-allow-ips='*' 라 그 값이 X-Forwarded-For 의 맨 앞 —
# 접속하는 쪽이 마음대로 적는 칸 — 이었다. 연결마다 다른 값을 적으면 상한이 없었다(점검).
# 한 집·한 회사가 한 주소를 나눠 쓰니 넉넉히 둔다. 서버 전체 상한(MAX_WS_TOTAL)이 따로 있다.
MAX_WS_PER_IP = 100
#: 서버 전체에서 열어 둘 WebSocket 수 — 0.15 CPU 서버가 연결마다 1초에 한 번 캐시를 본다
MAX_WS_TOTAL = 500
_ws_total = [0]

# 이 나이를 넘긴 캐시는 '멈춘 값'으로 표시해 내보낸다.
# 외부 API가 막혀 갱신이 끊겨도 화면은 정상으로 보이던 문제를 드러내기 위한 것이다.
STALE_AFTER_SEC = 180

# 한 연결이 구독할 수 있는 최대 종목 수.
# 스트림 자체는 캐시만 읽으므로 비용이 거의 없지만, 이 종목들이 곧
# '갱신 대상'이 되므로 무한정 열어두지는 않는다.
MAX_STREAM_SYMBOLS = 200

#: 한 접속 주소가 모든 연결을 합쳐 구독할 수 있는 종목 수. 연결 하나에 200개 상한만 있어서, 연결을 100개 열면
#  한 주소가 2만 종목을 '보는 중' 으로 올려 실시간 갱신 대상(watched)을 채울 수 있었다(점검). 화면 하나(관심종목·
#  보유종목)는 200개를 넘지 않으니 탭 두 개까지는 넉넉하다. 꽉 차면 새 연결을 1008 로 닫는다
MAX_SUBS_PER_IP = 400
#: 접속 주소 → 모든 연결에서 구독 중인 종목 수
_ip_구독수: dict[str, int] = {}

#: 캐시를 들여다보는 간격(초). 값이 바뀌었을 때만 보낸다.
#
# 예전에는 '몇 초마다 보낸다' 였고 그 간격의 바닥이 시세 10초·지수 15초로
# 박혀 있었다. 서버가 5초마다 새 값을 받아 와도 화면에는 10~15초마다만
# 반영됐다. 캐시 읽기는 외부 호출이 없어 1초마다 봐도 싸다 — 새 값이
# 들어오면 1초 안에 나가고, 안 바뀌면 아무것도 안 보낸다.
살피는_간격 = 1.0
#: 값이 안 바뀌어도 이만큼마다 한 번은 보낸다 — 연결이 살아 있다는 표시이자
#  '몇 초 전 값인지(age)' 를 화면이 새로 그릴 수 있게
최소_전송_간격 = 15.0

KR_INDICES = ["KOSPI", "KOSDAQ", "KOSPI200"]
US_INDICES = ["SP500", "NASDAQ", "DOW", "SOX", "RUSSELL"]


def _cached_index(name: str) -> dict:
    fresh = cache.get(f"idx:{name}")
    if fresh and fresh.get("value", 0) > 0:
        return fresh
    stale = cache.get_stale(f"idx:{name}")
    if stale and stale.get("value", 0) > 0:
        return stale
    return {"index": name, "name": INDEX_NAMES.get(name, name), "value": 0, "change": 0, "change_rate": 0}


def _cached_price(symbol: str, market: str) -> dict:
    """캐시 값에 '언제 것인지'를 붙여 보낸다.

    예전에는 만료 여부를 구분하지 않고 그대로 내보내, 외부 API가 막혀
    몇 시간 된 값이 반복 전송돼도 화면은 정상 갱신과 똑같아 보였다."""
    data = cache.get_stale(f"price:{symbol}")
    if not data:
        return {"symbol": symbol, "market": market, "price": None, "change_rate": 0}
    age = cache.age(f"price:{symbol}")
    out = {**data, "market": market}
    if age is not None:
        out["age"] = round(age)
        out["stale"] = age > STALE_AFTER_SEC
    return out


def _바뀐것만(data) -> str:
    """보낼지 가를 때 쓰는 지문 — 매초 늘어나는 age 는 빼고 본다.
    age 까지 넣으면 늘 '바뀜' 이 되어 1초마다 보내게 된다."""
    def 벗기기(x):
        if isinstance(x, dict):
            return {k: 벗기기(v) for k, v in x.items() if k != "age"}
        if isinstance(x, list):
            return [벗기기(v) for v in x]
        return x
    return json.dumps(벗기기(data), sort_keys=True, default=str)


async def _바뀔때_보내기(ws: WebSocket, 만들기, 종류: str, 덧붙이기=None) -> None:
    """1초마다 캐시를 보고, 바뀌었거나 오래 안 보냈으면 보낸다."""
    지난지문 = None
    지난전송 = 0.0
    while True:
        data = 만들기()
        지문 = _바뀐것만(data)
        지금 = time.monotonic()
        if 지문 != 지난지문 or 지금 - 지난전송 >= 최소_전송_간격:
            msg = {"type": 종류, "data": data}
            if 덧붙이기:
                msg.update(덧붙이기())
            await ws.send_text(json.dumps(msg))
            지난지문, 지난전송 = 지문, 지금
        await asyncio.sleep(살피는_간격)


def _cached_forex() -> dict:
    """환율 캐시 반환 (WebSocket 실시간 스트림용). 예전엔 미국 금리 목록에서 이름에 '금' 이 든 것을 '금(Gold)' 으로
    보냈는데, 그 목록에 금은 없어 '미국 단기금리(3M)' 가 금으로 나갔다(점검) — 화면도 안 쓴다"""
    usdkrw = cache.get_stale("extra:usdkrw")
    result: dict = {}
    if usdkrw:
        result["usdkrw"] = usdkrw
    return result


def _접속주소(ws: WebSocket) -> str:
    """연결을 셀 주소 — HTTP 요청 제한과 같은 믿을 주소. 주소 꼴이 아니면(긴 글자 따위) 하나로 묶는다 — 칸이 길게
    쌓이지 않게"""
    try:
        return str(ipaddress.ip_address((제한열쇠(ws) or "").strip()))
    except Exception:
        return "unknown"


async def _자리잡기(주소: str) -> bool:
    """연결 한 자리를 잡는다 — 그 주소나 서버 전체가 꽉 찼으면 거짓"""
    async with _ws_lock:
        if _ws_connections.get(주소, 0) >= MAX_WS_PER_IP or _ws_total[0] >= MAX_WS_TOTAL:
            return False
        _ws_connections[주소] = _ws_connections.get(주소, 0) + 1
        _ws_total[0] += 1
        return True


async def _자리놓기(주소: str) -> None:
    async with _ws_lock:
        남 = _ws_connections.get(주소, 0) - 1
        if 남 > 0:
            _ws_connections[주소] = 남
        else:
            _ws_connections.pop(주소, None)
        _ws_total[0] = max(0, _ws_total[0] - 1)


def 구독할_짝들(심볼들: list, 시장들: list) -> list[tuple[str, str]]:
    """실시간 시세로 구독할 (종목, 시장) — 거를 것은 거르고 나머지로 연결한다(하나 틀렸다고 연결을 닫지 않는다).

    거르는 것(점검): 종목 꼴은 다른 종목 길과 같은 꼴(_SYMBOL_PATTERN — 예전 꼴은 '..'·'-' 도 받았다), 시장은
    KR·US·ETF 만(예전엔 아무 글자나 받아 갱신 대상의 시장 칸에 그대로 들어갔다), 같은 (종목, 시장) 은 한 번만,
    다 받은 상장 목록에 없는 종목은 뺀다(상장됐나 가 False — 목록이 덜 찼거나 ETF 면 모르니 둔다). 이 목록이 곧
    스케줄러가 바깥(네이버·야후)에 묻는 '갱신 대상'(watched)이 된다. 시장이 모자라면 US 로 본다(예전 그대로)."""
    import re

    from app.api.routes.stocks._common import _SYMBOL_PATTERN
    from app.services.listings.ticker_service import 상장됐나
    꼴 = re.compile(_SYMBOL_PATTERN)
    짝들: list[tuple[str, str]] = []
    for s, m in zip(심볼들, list(시장들) + ["US"] * len(심볼들)):
        s, m = str(s).strip(), str(m).strip().upper()
        if not 꼴.match(s) or m not in ("KR", "US", "ETF"):
            continue
        if 상장됐나(s, m) is False:
            continue
        짝들.append((s, m))
    return list(dict.fromkeys(짝들))[:MAX_STREAM_SYMBOLS]


async def _구독자리_잡기(주소: str, 개수: int) -> bool:
    """그 주소의 구독 종목 수를 개수만큼 올린다 — 합쳐 MAX_SUBS_PER_IP 를 넘으면 거짓(안 올린다)"""
    async with _ws_lock:
        if _ip_구독수.get(주소, 0) + 개수 > MAX_SUBS_PER_IP:
            return False
        _ip_구독수[주소] = _ip_구독수.get(주소, 0) + 개수
        return True


async def _구독자리_놓기(주소: str, 개수: int) -> None:
    async with _ws_lock:
        남 = _ip_구독수.get(주소, 0) - 개수
        if 남 > 0:
            _ip_구독수[주소] = 남
        else:
            _ip_구독수.pop(주소, None)


async def _받으면_닫기(ws: WebSocket) -> None:
    """화면은 이 연결로 아무것도 안 보낸다 — 무엇이 오든 닫는다. 예전엔 받은 것을 아예 안 읽어, 서버(uvicorn)가 받은
    메시지를 쌓아 두었다(한 개 16MiB 까지, 32개 — 압축해 보내면 적은 바이트로 512MB 서버를 넘길 수 있었다, 점검).
    끊김도 여기서 바로 안다"""
    msg = await ws.receive()
    if msg.get("type") == "websocket.receive":
        await ws.close(code=1008)


async def _보내며_지키기(ws: WebSocket, 보내기) -> None:
    """보내는 일과 받으면 닫는 일을 함께 — 어느 하나가 끝나면(끊김·닫음·오류) 다른 것도 멈춘다"""
    일들 = {asyncio.ensure_future(보내기), asyncio.ensure_future(_받으면_닫기(ws))}
    try:
        끝남, 남은것 = await asyncio.wait(일들, return_when=asyncio.FIRST_COMPLETED)
    finally:
        for t in 일들:
            if not t.done():
                t.cancel()
        for t in 일들:
            with contextlib.suppress(BaseException):
                await t


async def stream_indices(ws: WebSocket, interval: int = 30):
    client_ip = _접속주소(ws)
    if not await _자리잡기(client_ip):
        await ws.close(code=1008)
        return
    try:
        # accept()는 반드시 try 안에서 — 밖에 두면 핸드셰이크 실패 시
        # 위에서 올린 카운터가 영원히 안 내려간다
        await ws.accept()

        def 지수들():
            payload = {"kr": [_cached_index(n) for n in KR_INDICES],
                       "us": [_cached_index(n) for n in US_INDICES]}
            forex = _cached_forex()
            if forex:
                payload["forex"] = forex
            return payload

        #: interval 은 옛 화면이 보내는 값이라 받기만 한다 — 이제는 바뀔 때 보낸다
        await _보내며_지키기(ws, _바뀔때_보내기(ws, 지수들, "indices"))
    except WebSocketDisconnect:
        pass
    except Exception as e:
        log.debug(f"지수 스트림 종료: {type(e).__name__}")
    finally:
        await _자리놓기(client_ip)


async def stream_prices(ws: WebSocket, symbols: list[str], markets: list[str], interval: int = 15):
    client_ip = _접속주소(ws)
    if not await _자리잡기(client_ip):
        await ws.close(code=1008)
        return

    # 같은 (종목, 시장) 은 한 번만 — 같은 것을 여러 번 적어 구독 수·갱신 순위를 부풀리지 못하게
    pairs = list(dict.fromkeys(zip(symbols, markets)))[:MAX_STREAM_SYMBOLS]
    if not await _구독자리_잡기(client_ip, len(pairs)):
        # 이 주소가 이미 다른 연결들로 구독 상한을 채웠다
        await _자리놓기(client_ip)
        await ws.close(code=1008)
        return
    subscribed = False
    try:
        # accept()가 try 밖에 있으면 핸드셰이크 도중 끊겼을 때 위에서 올린
        # 카운터가 영원히 안 내려간다. 재접속을 반복하는 사용자가 스스로를
        # 차단하게 되므로 반드시 try 안에서 호출한다.
        await ws.accept()
        # 이 연결이 살아 있는 동안 이 종목들을 '보고 있는 중'으로 등록한다.
        # 스케줄러는 이 목록만 짧은 주기로 갱신한다.
        await watched.subscribe(pairs, client_ip)
        subscribed = True

        await _보내며_지키기(ws, _바뀔때_보내기(
            ws, lambda: [_cached_price(s, m) for s, m in pairs], "prices",
            # 화면이 '언제 값인지'를 표시할 수 있도록 서버 시각을 함께 보낸다
            lambda: {"sent_at": int(time.time() * 1000)}))
    except WebSocketDisconnect:
        pass
    except Exception as e:
        log.debug(f"시세 스트림 종료: {type(e).__name__}")
    finally:
        if subscribed:
            await watched.unsubscribe(pairs, client_ip)
        await _구독자리_놓기(client_ip, len(pairs))
        await _자리놓기(client_ip)
