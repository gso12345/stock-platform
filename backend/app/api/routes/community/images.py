"""글 사진·프로필 사진을 파일처럼 내준다 — 목록에는 주소만 싣고 사진은 브라우저가 따로 받아 오래 둔다."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.cache import cache
from app.db.database import get_db
from app.models.community import StockPost, UserProfile

from ._common import _SAFE_AVATAR_TYPES
from .content import decode_content

router = APIRouter()


@router.get("/posts/{post_id}/image")
def get_post_image(post_id: int, db: Session = Depends(get_db)):
    """글에 붙은 이미지 한 장.

    목록 응답에서 이미지를 뺐으므로, 카드가 화면에 들어올 때 여기로 따로
    받는다. 브라우저가 캐시하도록 오래 살려 둔다 — 글에 붙은 이미지는
    바뀌지 않는다(수정하면 글이 새로 저장되고 id 도 그대로지만, 이미지를
    바꾸는 기능 자체가 없다).

    본문에는 'data:image/jpeg;base64,...' 형태로 들어 있다. 그대로 문자열로
    돌려주면 브라우저가 또 파싱해야 하므로, 실제 이미지로 디코딩해 보낸다."""
    import base64

    from fastapi.responses import Response

    # 컬럼에 있으면 그것만 읽는다 — 본문(content)을 통째로 끌어올 이유가 없다
    행 = db.query(StockPost.image_mime, StockPost.image_data).filter(
        StockPost.id == post_id,
        StockPost.is_deleted.isnot(True),
        StockPost.is_blinded.isnot(True),
    ).first()
    if 행 is None:
        raise HTTPException(status_code=404, detail="글을 찾을 수 없습니다")
    if 행[1]:
        return Response(content=행[1], media_type=행[0] or "image/jpeg",
                        headers={
                            "Cache-Control": "public, max-age=604800, immutable",
                            # JPEG·PNG 는 이미 압축돼 있다. gzip 은 형식을 안 가리고
                            # level 9 로 한 번 더 눌러서, 줄지도 않는 일에 CPU 0.15개를
                            # 쓴다. Content-Encoding 이 이미 있으면 건너뛴다.
                            "Content-Encoding": "identity",
                        })

    # 여기부터는 아직 컬럼으로 못 옮긴 옛 글. 본문에서 꺼낸다.
    post = db.query(StockPost).filter(StockPost.id == post_id).first()
    if not post:
        raise HTTPException(status_code=404, detail="글을 찾을 수 없습니다")

    raw = (decode_content(post.content) or {}).get("image") or ""
    if not raw.startswith("data:image/"):
        raise HTTPException(status_code=404, detail="이미지가 없습니다")
    try:
        머리, 본체 = raw.split(",", 1)
        타입 = 머리.split(";")[0][5:]          # data:image/jpeg;base64 → image/jpeg
        if 타입 not in _SAFE_AVATAR_TYPES:
            raise ValueError(f"허용하지 않는 형식: {타입}")
        바이트 = base64.b64decode(본체, validate=True)
    except Exception:
        # 저장된 값이 깨졌을 때 500 으로 죽이면 그 글이 통째로 안 뜬다
        raise HTTPException(status_code=404, detail="이미지를 읽을 수 없습니다")

    return Response(content=바이트, media_type=타입,
                    headers={
                            "Cache-Control": "public, max-age=604800, immutable",
                            # JPEG·PNG 는 이미 압축돼 있다. gzip 은 형식을 안 가리고
                            # level 9 로 한 번 더 눌러서, 줄지도 않는 일에 CPU 0.15개를
                            # 쓴다. Content-Encoding 이 이미 있으면 건너뛴다.
                            "Content-Encoding": "identity",
                        })


@router.get("/users/{user_id}/avatar")
def get_user_avatar(user_id: int, db: Session = Depends(get_db)):
    """프로필 사진 한 장 (목록에는 주소만 싣는다 — _사진주소 참고).

    주소에 고친 시각(v)이 붙어 있어 내용이 바뀌면 주소도 바뀐다. 그래서
    브라우저가 1년 동안 다시 묻지 않게 해도 안전하다. 서버에서도 풀어 둔
    것을 잠깐 들고 있는다 — 피드 한 쪽을 처음 여는 브라우저가 같은 사람
    사진을 여러 번 묻지는 않지만, 여러 사람이 같은 글쓴이를 본다."""
    import base64

    from fastapi.responses import Response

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
            raise HTTPException(status_code=404, detail="사진을 읽을 수 없습니다")
        # 캐시는 JSON 으로 담기므로 base64 그대로 둔다(10분). 사진을 바꾸면
        # 주소의 v 가 바뀌지만 이 열쇠는 그대로라 — 바꾸는 쪽에서 지운다
        cache.set(ck, 담긴것, 600)
    return Response(content=base64.b64decode(담긴것["b64"]), media_type=담긴것["type"],
                    headers={
                        "Cache-Control": "public, max-age=31536000, immutable",
                        # 이미 압축된 그림이다 — gzip 이 다시 누르지 않게
                        "Content-Encoding": "identity",
                    })
