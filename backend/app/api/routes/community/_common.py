"""커뮤니티의 여러 조각이 같이 쓰는 것 — 횟수 제한, 보이는 글의 조건, 프로필 이름·사진 주소, 사진 검사."""
import base64
import logging
from typing import Optional

from fastapi import HTTPException, Request
from slowapi import Limiter
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core import community_cache
from app.core.names import 보이는이름
from app.core.rate_limit_key import 제한열쇠
from app.core.security import decode_token
from app.models.community import StockComment, StockPost, UserProfile

log = logging.getLogger(__name__)


def 피드캐시_비우기() -> None:
    """글이 바뀌었으니 목록 캐시를 버린다.

    페이지·정렬·시장·검색어마다 칸이 따로 있어서 한 글이 바뀌면 어느 칸에
    들어 있는지 알 수 없다. 전부 버리는 편이 맞다 — 다시 채우는 값이
    묵은 목록을 보여주는 것보다 싸다."""
    community_cache.목록_비우기()


def _account_key(request: Request) -> str:
    """쓰기 요청 횟수를 계정 기준으로 센다.

    IP로 세면 양쪽이 다 어긋난다. 회사·학교·모바일망처럼 여러 사람이 한 IP를
    쓰면 한 명 때문에 나머지가 막히고, 반대로 IP만 바꾸면 제한이 그냥 풀린다.
    커뮤니티 쓰기는 전부 로그인이 필요하므로 계정으로 세는 게 맞다.
    토큰을 읽지 못한 요청(=어차피 401로 막힐 요청)만 IP로 되돌린다."""
    auth = request.headers.get("authorization") or ""
    if auth[:7].lower() == "bearer ":
        data = decode_token(auth[7:].strip())
        if data and data.get("sub"):
            return f"community-user:{data['sub']}"
    return 제한열쇠(request)


# 쓰기 엔드포인트에는 아무 제한이 없었다. 자동화 도구로 글·댓글·좋아요를
# 초당 수십 번 보내면 피드가 도배되고 DB 쓰기가 그대로 늘어난다.
# 사람이 손으로 쓰는 속도보다 넉넉하게, 자동 반복은 걸리도록 잡는다.
# 열쇠 범위는 '길(함수)' 단위(key_style=endpoint) — 계정 기준으로 세려던 뜻에 맞춘다. 기본(url)은 주소마다 따로 세어,
# 글 번호만 바꿔 가며 댓글·좋아요를 보내면 글마다 제한이 새로 시작됐다. 쪽지(dm)도 이 limiter 를 같이 쓴다 — 값은 그대로
limiter = Limiter(key_func=_account_key, key_style="endpoint")

_SYMBOL_RE = r"^[A-Za-z0-9.\-]{1,20}$"

# 블라인드(신고 누적·관리자 조치로 가려진 글·댓글)는 목록에서만 빠졌고
# 단건 조회·좋아요·댓글 작성·투표는 그대로 통과했다. 목록에서 사라진 글도
# 주소만 알면 계속 읽히고 반응이 달렸다는 뜻이다. 모든 접근 경로가 목록과
# 같은 기준을 쓰도록 조건을 한곳에 모은다.
# (관리자 화면은 routes/admin 의 별도 질의를 쓰므로 여기 조건에 영향받지 않는다)
_POST_VISIBLE    = (StockPost.is_deleted.isnot(True),    StockPost.is_blinded.isnot(True))
_COMMENT_VISIBLE = (StockComment.is_deleted.isnot(True), StockComment.is_blinded.isnot(True))

_SAFE_AVATAR_TYPES = frozenset({"image/jpeg", "image/png", "image/gif", "image/webp"})


def _사진주소(profile) -> Optional[str]:
    """목록에 싣는 프로필 사진 — 사진 자체가 아니라 **주소**만.

    사진은 data URL(base64) 로 저장돼 있다. 예전에는 그걸 글·댓글·알림
    하나하나에 통째로 실었다 — 한 장에 9천 자 남짓이라, 피드 한 쪽이면
    같은 사람의 사진이 스무 번 넘게 실려 응답이 수백 KB 가 됐다(그걸 매번
    JSON 으로 만들고, 압축하고, 폰이 다시 읽는다).

    주소로 보내면 사진은 브라우저가 따로 받아 오래 캐시한다. 주소에 고친
    시각(v)을 붙여 두므로 사진을 바꾸면 주소가 바뀌어 새 사진을 받는다.
    API 주소 기준의 상대 경로다 — 화면이 앞에 API 주소를 붙인다."""
    if not profile or not profile.avatar_url:
        return None
    판 = int(profile.updated_at.timestamp()) if getattr(profile, "updated_at", None) else 0
    return f"/community/users/{profile.user_id}/avatar?v={판}"

# 화면은 800px·품질 0.7 JPEG로 줄여 보내므로 보통 200KB 안쪽이다. 상한은 그보다
# 넉넉히 잡되 무제한은 아니게 둔다 — 글 이미지에는 상한이 아예 없어서, API를
# 직접 호출하면 수십 MB짜리 글을 만들 수 있었다. 그 글은 목록에 뜨는 것만으로
# 모든 사용자의 피드 응답에 그대로 실려 나간다.
_IMAGE_MAX_CHARS = 1_500_000


def _validate_uploaded_image(value: str, field: str = "이미지") -> str:
    """게시글·프로필에 첨부되는 이미지를 검증한다.

    화면에서는 캔버스로 압축한 data:image/jpeg 만 보내지만, API는 누구나 직접
    호출할 수 있다. 외부 주소(https://…)를 넣으면 그 글을 보는 모든 사용자의
    접속 정보가 작성자가 지정한 서버로 전달돼 추적에 쓰일 수 있고,
    data:text/html 같은 형식은 브라우저·환경에 따라 다르게 해석될 수 있다.
    그래서 프로필 사진과 동일하게 허용된 이미지 형식만 받는다.
    """
    if not value:
        return ""
    if len(value) > _IMAGE_MAX_CHARS:
        raise HTTPException(422, f"{field}가 너무 큽니다 (약 1.5MB 이하)")
    if not value.startswith("data:"):
        raise HTTPException(422, f"{field}는 파일 첨부만 가능합니다")
    mime = value[5:].split(";")[0]
    if mime not in _SAFE_AVATAR_TYPES or not _사진머리_맞나(mime, value):
        raise HTTPException(422, "지원하지 않는 이미지 형식입니다 (JPEG, PNG, GIF, WebP만 허용)")
    return value


#: 형식마다 파일 맨 앞에 적힌 표시
_사진머리 = {"image/jpeg": (b"\xff\xd8\xff",), "image/png": (b"\x89PNG\r\n\x1a\n",),
             "image/gif": (b"GIF87a", b"GIF89a"), "image/webp": (b"RIFF",)}


def _사진머리_맞나(mime: str, value: str) -> bool:
    """적어 보낸 형식과 실제 내용이 맞나 — 맨 앞 몇 글자만 풀어 본다."""
    try:
        앞 = base64.b64decode(value.partition(",")[2][:32], validate=True)
    except Exception:
        return False
    return 앞.startswith(_사진머리[mime]) and (mime != "image/webp" or 앞[8:12] == b"WEBP")


# ── 프로필 헬퍼 ───────────────────────────────────────────────
def get_profile(db: Session, user_id: int) -> UserProfile:
    """프로필을 고치려고 꺼낸다 — 없으면 만든다. 읽기만 할 때는 쓰지 않는다(읽는 요청이 DB 에 쓰게 된다)."""
    찾기 = db.query(UserProfile).filter(UserProfile.user_id == user_id)
    p = 찾기.first()
    if p is None:
        # 처음 저장을 두 번 누르면 둘 다 '없다' 고 본다. 먼저 넣은 쪽의 줄을 같이 쓴다
        db.execute(text("INSERT INTO user_profiles (user_id, avatar_color) VALUES (:u, 0) ON CONFLICT DO NOTHING"),
                   {"u": user_id})
        p = 찾기.first()
    return p

def display_name(user, profile: Optional[UserProfile]) -> str:
    """다른 사람에게 보이는 이름 — 별명이 없으면 '투자자 12'(core/names)."""
    return 보이는이름(user.id if user else None, profile.nickname if profile else None)
