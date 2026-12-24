"""실시간 연결로 받는 메시지의 상한 — 시작 명령에 --ws-max-size 를 안 적어도 걸린다."""
import asyncio
import socket

import pytest
import uvicorn
import websockets

from app.core.body_limit import 웹소켓_상한_걸기, 웹소켓_최대


async def _작은앱(scope, receive, send):
    """받은 글자 수를 돌려주는 앱"""
    if scope["type"] != "websocket":
        return
    await receive()
    await send({"type": "websocket.accept"})
    m = await receive()
    if m["type"] == "websocket.receive":
        await send({"type": "websocket.send", "text": str(len(m.get("text") or ""))})
        await receive()


async def _보내_보기(글: str, 시작상한: int):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        문 = s.getsockname()[1]
    서버 = uvicorn.Server(uvicorn.Config(_작은앱, host="127.0.0.1", port=문, log_level="critical", lifespan="off",
                                       ws="websockets", ws_max_size=시작상한))
    일 = asyncio.ensure_future(서버.serve())
    while not 서버.started:
        await asyncio.sleep(0.01)
    try:
        async with websockets.connect(f"ws://127.0.0.1:{문}/", open_timeout=5) as w:
            await w.send(글)
            try:
                return await asyncio.wait_for(w.recv(), 5)
            except websockets.ConnectionClosed as e:
                return e.rcvd.code
    finally:
        서버.should_exit = True
        await asyncio.wait_for(일, 10)


@pytest.mark.parametrize("길이, 시작상한, 나올것", [
    (1000, 16 * 1024 * 1024, "1000"),
    (웹소켓_최대 + 1, 16 * 1024 * 1024, 1009),       # 시작 명령이 안 정했어도(uvicorn 기본 16MiB) 걸린다
    (2000, 1000, 1009),                          # 시작 명령이 더 작게 정했으면 그대로
])
def test_큰_메시지는_앱에_닿기_전에_닫는다(길이, 시작상한, 나올것):
    웹소켓_상한_걸기()
    웹소켓_상한_걸기()                              # 두 번 불러도 같다
    assert asyncio.run(_보내_보기("a" * 길이, 시작상한)) == 나올것
