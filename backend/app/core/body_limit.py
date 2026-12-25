"""받는 것의 크기 상한 — 요청 본문(넘으면 앱이 읽기 전에 413)과 실시간 연결(WebSocket)의 메시지.

── 왜 ────────────────────────────────────────────────────────

본문 크기를 막는 곳이 없었다. FastAPI 는 본문을 통째로 메모리에 읽은 뒤 JSON 으로 풀고 나서야 모양을 본다 —
칸마다 글자 수 상한을 걸어 둬도 그건 **다 읽고 난 뒤** 의 일이다. 수십 MB 짜리 JSON 하나면 512MB 서버가 풀다가
메모리를 넘겨 재시작된다(점검에서 찾음). 이 앱의 요청은 거의 다 몇 KB 다. 가장 큰 것은 사진을 붙인 글인데, 화면이
사진들을 합쳐 이 안에 들게 줄여 보낸다(frontend/src/utils/image.ts).

길이를 밝힌 요청(Content-Length)은 그 수로 바로 거른다. 안 밝힌 요청(chunked)은 상한까지만 먼저 받아 두었다가
넘으면 거르고, 안 넘으면 받아 둔 그대로 앱에 넘긴다 — 앱이 읽기 시작한 뒤에 끊으면 응답을 못 보낸다.
"""
import functools

from starlette.responses import JSONResponse

#: 1MB. 사진을 다 붙인 글이 들어갈 만큼
본문최대 = 1024 * 1024
#: 실시간 연결로 받는 메시지 하나. 화면은 이 길로 아무것도 안 보낸다(price_stream 은 무엇이 오든 닫는다)
웹소켓_최대 = 64 * 1024

_본문있는것 = {"POST", "PUT", "PATCH"}


class 본문크기제한:
    def __init__(self, app, 최대: int = 본문최대):
        self.app = app
        self.최대 = 최대

    async def _너무큼(self, scope, receive, send):
        await JSONResponse({"detail": "요청이 너무 커요"}, status_code=413)(scope, receive, send)

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope.get("method") not in _본문있는것:
            return await self.app(scope, receive, send)
        길이 = dict(scope.get("headers") or []).get(b"content-length")
        if 길이 is not None:
            try:
                넘나 = int(길이) > self.최대
            except ValueError:
                넘나 = False             # 길이가 숫자가 아니면 서버(uvicorn)가 이미 거른다
            if 넘나:
                return await self._너무큼(scope, receive, send)
            return await self.app(scope, receive, send)

        조각들: list[bytes] = []
        받은 = 0
        while True:
            m = await receive()
            if m["type"] != "http.request":
                # 받는 도중 끊겼다 — 앱에 그대로 알린다
                남은것 = [m]
                break
            조각 = m.get("body", b"")
            받은 += len(조각)
            if 받은 > self.최대:
                return await self._너무큼(scope, receive, send)
            조각들.append(조각)
            if not m.get("more_body"):
                남은것 = []
                break
        본문 = b"".join(조각들)
        보냄 = False

        async def 다시주기():
            nonlocal 보냄
            if not 보냄:
                보냄 = True
                if 남은것:
                    return 남은것[0]
                return {"type": "http.request", "body": 본문, "more_body": False}
            return await receive()

        return await self.app(scope, 다시주기, send)


def 웹소켓_상한_걸기(최대: int = 웹소켓_최대) -> None:
    """실시간 연결로 받는 메시지의 상한을 건다 — uvicorn 의 `--ws-max-size` 와 같은 일이다.

    시작 명령은 배포하는 곳의 설정 화면에 따로 적혀 있어 저장소의 것(render.yaml)과 어긋날 수 있다. 어느 쪽으로 떠도
    같게 코드에서도 건다. 시작 명령이 더 작게 정했으면 그대로 둔다."""
    from uvicorn.protocols.websockets.websockets_impl import WebSocketProtocol as 규약
    원래 = getattr(규약.__init__, "__wrapped__", 규약.__init__)      # 두 번 불러도 한 겹만

    @functools.wraps(원래)
    def 상한_걸고(self, config, *args, **kwargs):
        config.ws_max_size = min(config.ws_max_size, 최대)
        원래(self, config, *args, **kwargs)

    규약.__init__ = 상한_걸고
