"""글 사진·프로필 사진을 파일처럼 내준다 — 목록에는 주소만 싣고 사진은 브라우저가 따로 받아 둔다."""
import base64

from fastapi import APIRouter, Depends, HTTPException, Path
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.core import community_cache
from app.core.cache import cache
from app.db.database import get_db, 읽기만
from app.models.community import StockPost, StockPostImage, UserProfile

from ._common import _POST_VISIBLE, _SAFE_AVATAR_TYPES
from .content import _이미지쪼개기, decode_content

router = APIRouter()

#: 주소에 사진마다 다른 글자가 들어 있어 내용이 바뀌지 않는다 — 기기가 1주일 동안 다시 안 묻는다.
#: private — 중간에 있는 서버들은 담아 두지 않는다(지운 글의 사진이 남지 않게)
_새주소 = "private, max-age=604800, immutable"
#: 사진 표가 생기기 전의 주소는 글 번호뿐이라 사진이 바뀌어도 그대로다 — 잠깐만 둔다
_옛주소 = "private, max-age=300"


def _그림답(형식: str, 바이트: bytes, 보관: str) -> Response:
    return Response(content=바이트, media_type=형식, headers={
        "Cache-Control": 보관,
        # JPEG·PNG 는 이미 압축돼 있다. gzip 은 형식을 안 가리고 level 9 로 한 번 더 눌러서, 줄지도 않는 일에
        # CPU 0.15개를 쓴다. Content-Encoding 이 이미 있으면 건너뛴다
        "Content-Encoding": "identity",
    })


@router.get("/posts/{post_id}/images/{key}")
@읽기만
def get_post_photo(
    post_id: int = Path(...),
    key:     str = Path(..., pattern=r"^[A-Za-z0-9_-]{8,32}$"),
    db:      Session = Depends(get_db),
):
    """글에 붙은 사진 한 장. 글이 지워졌거나 가려졌으면 없는 것으로 답한다.

    한 번 내준 사진은 서버가 몇 분 들고 있는다 — 같은 글을 여럿이 이어서 볼 때 DB 에서 다시 안 읽는다."""
    담긴것 = community_cache.사진_꺼내기(post_id, key)
    if 담긴것 is None:
        시작판 = community_cache.지금판(community_cache.사진)
        줄 = (db.query(StockPostImage.mime, StockPostImage.data)
              .join(StockPost, StockPost.id == StockPostImage.post_id)
              .filter(StockPostImage.post_id == post_id, StockPostImage.key == key, *_POST_VISIBLE).first())
        if 줄 is None:
            raise HTTPException(404, "사진이 없습니다")
        담긴것 = (줄[0], bytes(줄[1]))
        community_cache.사진_담기(post_id, key, *담긴것, 시작판)
    return _그림답(*담긴것, _새주소)


@router.get("/posts/{post_id}/image")
@읽기만
def get_post_image(post_id: int, db: Session = Depends(get_db)):
    """글의 첫 사진 — 사진 표가 생기기 전의 글과, 예전 화면이 부르는 주소."""
    # 본문(content)에 사진이 들어 있는 옛 글이 아니면 본문은 작다
    줄 = (db.query(StockPost.image_mime, StockPost.image_data, StockPost.content)
          .filter(StockPost.id == post_id, *_POST_VISIBLE).first())
    if 줄 is None:
        raise HTTPException(status_code=404, detail="글을 찾을 수 없습니다")
    if 줄[1]:
        return _그림답(줄[0] or "image/jpeg", bytes(줄[1]), _옛주소)

    담긴글 = decode_content(줄[2])
    if 담긴글.get("images"):
        사진 = db.query(StockPostImage.mime, StockPostImage.data).filter(
            StockPostImage.post_id == post_id, StockPostImage.key == 담긴글["images"][0]).first()
        if 사진:
            return _그림답(사진[0], bytes(사진[1]), _옛주소)
    # 저장된 값이 깨졌으면 (None, None) — 500 으로 죽이면 그 글이 통째로 안 뜬다
    형식, 바이트 = _이미지쪼개기(담긴글.get("image") or "")
    if not 바이트:
        raise HTTPException(status_code=404, detail="이미지가 없습니다")
    return _그림답(형식, 바이트, _옛주소)


@router.get("/users/{user_id}/avatar")
@읽기만
def get_user_avatar(user_id: int, db: Session = Depends(get_db)):
    """프로필 사진 한 장 (목록에는 주소만 싣는다 — _사진주소 참고).

    주소에 고친 시각(v)이 붙어 있어 내용이 바뀌면 주소도 바뀐다. 그래서
    브라우저가 1년 동안 다시 묻지 않게 해도 안전하다. 서버에서도 풀어 둔
    것을 잠깐 들고 있는다 — 피드 한 쪽을 처음 여는 브라우저가 같은 사람
    사진을 여러 번 묻지는 않지만, 여러 사람이 같은 글쓴이를 본다."""
    ck = f"avatar:{user_id}"
    담긴것 = cache.get(ck)
    if 담긴것 is None:
        행 = db.query(UserProfile.avatar_url).filter(UserProfile.user_id == user_id).first()
        raw = (행[0] if 행 else None) or ""
        if not raw.startswith("data:image/"):
            raise HTTPException(status_code=404, detail="사진이 없습니다")
        try:
            머리, 본체 = raw.split(",", 1)
            타입 = 머리.split(";")[0][5:]
            if 타입 not in _SAFE_AVATAR_TYPES:
                raise ValueError(타입)
            담긴것 = {"type": 타입, "b64": 본체}
            base64.b64decode(본체, validate=True)
        except Exception:
            raise HTTPException(status_code=404, detail="사진을 읽을 수 없습니다") from None
        # 캐시는 JSON 으로 담기므로 base64 그대로 둔다(10분). 사진을 바꾸면
        # 주소의 v 가 바뀌지만 이 열쇠는 그대로라 — 바꾸는 쪽에서 지운다
        cache.set(ck, 담긴것, 600)
    return _그림답(담긴것["type"], base64.b64decode(담긴것["b64"]), "public, max-age=31536000, immutable")
