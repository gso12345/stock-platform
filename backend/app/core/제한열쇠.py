"""요청 제한(slowapi)이 '누구의 요청' 으로 셀지 — 접속한 곳의 주소.

── 왜 따로 있나 ──────────────────────────────────────────────

운영은 uvicorn 을 `--proxy-headers --forwarded-allow-ips='*'` 로 띄운다(render.yaml). 그러면 uvicorn 이
request.client.host 를 X-Forwarded-For 의 **맨 앞** 으로 바꾸는데, 그 칸은 요청하는 쪽이 마음대로 적어
보낼 수 있다 — 프록시는 받은 값 뒤에 덧붙일 뿐 지우지 않는다. 요청마다 다른 값을 적어 보내면 로그인 시도
제한을 비롯한 모든 요청 제한을 피할 수 있었다(점검에서 찾음). 열둘이던 Limiter 가 모두 그 주소로 셌다.

Cloudflare 를 거쳐 온 요청에는 CF-Connecting-IP 가 붙는다. Cloudflare 가 **실제로 접속한 주소로 덮어써**
넣으므로 요청하는 쪽이 적은 값은 남지 않는다. 그 칸이 있으면 그것으로 세고, 없으면 예전대로 uvicorn 이 잡은
주소로 센다 — 그 칸이 없는 곳(내 컴퓨터·시험)에서는 하나도 안 달라진다.

운영에서 정말 막히는지는 배포한 뒤 바깥에서 X-Forwarded-For 를 바꿔 가며 보내 확인한다.
"""
from slowapi.util import get_remote_address
from starlette.requests import Request


def 제한열쇠(request: Request) -> str:
    cf = (request.headers.get("cf-connecting-ip") or "").strip()
    if cf:
        return cf
    return get_remote_address(request)
