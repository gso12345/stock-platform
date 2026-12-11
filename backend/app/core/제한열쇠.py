"""요청 제한(slowapi)이 '누구의 요청' 으로 셀지 — 접속한 곳의 주소.

── 왜 따로 있나 ──────────────────────────────────────────────

운영은 uvicorn 을 `--proxy-headers --forwarded-allow-ips='*'` 로 띄운다(render.yaml). 그러면 uvicorn 이
request.client.host 를 X-Forwarded-For 의 **맨 앞** 으로 바꾸는데, 그 칸은 요청하는 쪽이 마음대로 적어
보낼 수 있다 — 앞단(Cloudflare·Render)은 받은 값 뒤에 덧붙일 뿐 지우지 않는다. 요청마다 다른 값을 적어
보내면 로그인 시도 제한을 비롯한 모든 요청 제한을 피할 수 있었다(점검에서 찾음).

── 무엇을 믿나 — 운영에서 재 본 것 ─────────────────────────────

· CF-Connecting-IP — **믿으면 안 된다.** 처음엔 이것을 썼는데, 운영에서 요청마다 다른 값을 적어 보내 보니
  서른여섯 번이 다 통과했다(제한이 하나도 안 걸렸다) — 적어 보낸 값이 그대로 앱까지 왔다.
· True-Client-IP — 앞단이 **실제로 접속한 주소로 덮어쓴다**(Render 위에서 잰 공개 시험들의 결과). 배포한 뒤
  운영에서 이 칸을 바꿔 가며 보내 막히는지 확인한다.
· 그 칸이 없으면(내 컴퓨터·시험) 예전대로 uvicorn 이 잡은 주소로 센다 — 거기서는 하나도 안 달라진다.
"""
from slowapi.util import get_remote_address
from starlette.requests import Request


def 제한열쇠(request: Request) -> str:
    진짜 = (request.headers.get("true-client-ip") or "").strip()
    if 진짜:
        return 진짜
    return get_remote_address(request)
