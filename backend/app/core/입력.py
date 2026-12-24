"""화면이 보내는 값의 공통 한도.

· **수는 유한한 것만** — JSON 의 1e999 는 파이썬에서 무한(inf)이 되어 '0보다 크다' 검사를 그냥 지난다. 저장되면 그
  목록을 내보낼 때마다(JSON 은 무한을 못 적는다) 목록 전체가 500 이 난다. 곱해도(수량 × 가격 × 환율) 유한하도록
  위쪽도 막는다.
· **한 사람이 쌓을 수 있는 수** — 저장하는 길에 상한이 없으면 계정 하나가 DB 를 가득 채울 수 있다. 보통 쓰는
  사람은 닿을 일이 없게 넉넉히 둔다.
"""
from datetime import date
from typing import Annotated, Optional

from fastapi import HTTPException
from pydantic import BeforeValidator, Field

#: 주식 수·가격·금액의 위쪽(10조)
큰수 = 1e13

수량 = Annotated[float, Field(gt=0, le=큰수, allow_inf_nan=False)]
금액 = Annotated[float, Field(ge=0, le=큰수, allow_inf_nan=False)]
환율 = Annotated[float, Field(ge=0, le=100_000, allow_inf_nan=False)]


def _날짜(v):
    """'YYYY-MM-DD' 인 진짜 날짜만. 빈 글자는 없는 것으로 — 화면의 날짜 칸을 비우면 빈 글자가 온다"""
    if v is None or v == "":
        return None
    if not isinstance(v, str) or len(v) != 10:
        raise ValueError("날짜는 2026-01-31 처럼 적어 주세요")
    try:
        return date.fromisoformat(v).isoformat()
    except ValueError:
        raise ValueError("없는 날짜예요") from None


날짜 = Annotated[Optional[str], BeforeValidator(_날짜)]

# ── 한 사람이 쌓을 수 있는 수 ───────────────────────────────
포트폴리오_최대 = 50
보유종목_최대 = 2_000
매매기록_최대 = 20_000
관심폴더_최대 = 100
관심종목_최대 = 2_000
스크리닝보기_최대 = 100
#: 알림을 켠 기기 — 넘으면 거절하지 않고 가장 오래된 기기를 뺀다
알림기기_최대 = 20
#: 글 하나에 달리는 댓글(답글 포함) — 댓글 목록은 한 번에 모두 읽는다
글당댓글_최대 = 2_000


def 자리있나(지금수: int, 최대: int, 무엇: str, 더할수: int = 1) -> None:
    """더 저장할 자리가 없으면 400"""
    if 지금수 + 더할수 > 최대:
        raise HTTPException(status_code=400,
                            detail=f"{무엇} {최대:,}개까지 저장할 수 있어요. 안 쓰는 것을 지워 주세요")
