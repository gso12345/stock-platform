"""요청 제한(slowapi)이 '누구의 요청' 으로 셀지 — 접속한 곳의 주소.

── 왜 따로 있나 ──────────────────────────────────────────────

운영은 uvicorn 을 `--proxy-headers --forwarded-allow-ips='*'` 로 띄운다(render.yaml). 그러면 uvicorn 이
request.client.host 를 X-Forwarded-For 의 **맨 앞** 으로 바꾸는데, 그 칸은 요청하는 쪽이 마음대로 적어
보낼 수 있다 — 앞단(Cloudflare·Render)은 받은 값 뒤에 덧붙일 뿐 지우지 않는다. 요청마다 다른 값을 적어
보내면 로그인 시도 제한을 비롯한 모든 요청 제한을 피할 수 있었다(점검에서 찾음).

── 무엇을 믿나 — 운영에서 재 본 것 ─────────────────────────────

· CF-Connecting-IP — **믿으면 안 된다.** 처음엔 이것을 썼는데, 운영에서 요청마다 다른 값을 적어 보내 보니
  서른여섯 번이 다 통과했다(제한이 하나도 안 걸렸다) — 적어 보낸 값이 그대로 앱까지 왔다.
· True-Client-IP — 앞단이 **실제로 접속한 주소로 덮어쓴다.** 12월 6일 운영에서 확인했다: 이 칸을 요청마다
  다른 값으로 바꿔 보내도 31번째 요청부터 막혔다(30/분 제한) — 적어 보낸 값은 버려지고 진짜 주소로 셌다.
· 그래도 값의 꼴은 본다. 주소 꼴(ipaddress 로 읽히는 것)이 아니면 무시하고 예전 방식(uvicorn 이 잡은 주소)으로
  센다 — 앞단 설정이 바뀌어 아무 글자나 흘러들어와도, 그 글자로 칸을 끝없이 새로 만들지 못하게.
· 그 칸이 없으면(내 컴퓨터·시험) 예전대로 uvicorn 이 잡은 주소로 센다 — 거기서는 하나도 안 달라진다.

── 제한기는 모두 '엔드포인트' 로 센다 ────────────────────────────

slowapi 0.1.9 의 Limiter 는 기본 key_style 이 "url" 이라 제한 범위가 **요청 경로 전체**(심볼 포함)였다.
`/stocks/KR/005930/detail` 과 `/stocks/KR/000660/detail` 이 서로 다른 칸이라, 종목만 바꿔 가며 부르면 제한이
사실상 없었다(점검). 이제 모든 Limiter 를 key_style="endpoint" 로 만든다 — 한 주소가 그 엔드포인트 전체에서
몇 번 불렀는지를 센다. 그만큼 칸이 넓어졌으니 값은 '정상 사용자가 종목을 빠르게 넘겨 봐도 안 막히는' 선으로
다시 잡았다(stocks/_common 머리말).
"""
import ipaddress

from slowapi.util import get_remote_address
from starlette.requests import Request


def _주소꼴(값: str) -> str | None:
    """주소로 읽히면 정규화한 글자, 아니면 None"""
    try:
        return str(ipaddress.ip_address(값))
    except ValueError:
        return None


def 제한열쇠(request: Request) -> str:
    진짜 = (request.headers.get("true-client-ip") or "").strip()
    if 진짜 and (주소 := _주소꼴(진짜)):
        return 주소
    return get_remote_address(request)
