"""댓글 — 목록, 쓰기·고치기·지우기, 좋아요."""
from types import SimpleNamespace
from typing import Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Path, Query, Request
from fastapi.responses import JSONResponse
from sqlalchemy import exists, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased

from app.core import community_cache
from app.core import inputs as 한도
from app.core.cache import cache
from app.core.deps import get_current_user, require_community_active
from app.core.single_flight import 한번만_스레드
from app.db.database import get_db, 읽기만
from app.models.community import StockComment, StockCommentLike, StockPost, UserProfile

from . import reactions
from ._common import _COMMENT_VISIBLE, _POST_VISIBLE, limiter
from .blocks import 내가막은칸, 막힌사이
from .load import 사진있나칸, 프로필표
from .notifications import 알리기
from .removal import 댓글_지우기
from .schemas import CommentCreate, CommentUpdate, LikeIn
from .serialize import _ser_comment

router = APIRouter()

#: 댓글 목록을 들고 있는 시간(초) — 댓글이 바뀌거나 누가 좋아요를 누르면 바로 버린다
댓글_들고있기 = 600


# ── 댓글 목록 ─────────────────────────────────────────────────
@router.get("/posts/{post_id}/comments")
@읽기만
def list_comments(
    post_id: int = Path(...),
    sort:    str = Query(default="latest", pattern="^(latest|popular)$"),
    db:      Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """sort — latest 쓴 차례대로, popular 좋아요가 많은 것부터."""
    공통 = _같이보는댓글(db, post_id)
    if 공통 is None:
        raise HTTPException(404, "게시글을 찾을 수 없습니다")
    if sort == "popular":
        공통 = sorted(공통, key=lambda c: -c["like_count"])      # 수가 같으면 쓴 차례 그대로다
    return JSONResponse(_덧칠(db, current_user.id if current_user else None, post_id, 공통))


def _같이보는댓글(db: Session, 글: int) -> Optional[list[dict]]:
    """누가 보든 같은 댓글 목록(캐시). 글이 없거나 안 보이면 None."""
    열쇠 = f"comments:{글}:"
    담긴것 = cache.get(열쇠)
    if 담긴것 is not None:
        return 담긴것
    시작판 = community_cache.지금판(community_cache.댓글)

    def 만들기() -> Optional[list[dict]]:
        값 = _댓글읽기(db, 글)
        if 값 is not None:
            community_cache.담기(community_cache.댓글, 열쇠, 값, 댓글_들고있기, 시작판)
        return 값
    return 한번만_스레드((열쇠, 시작판), 만들기, 기다림=15)


def _댓글읽기(db: Session, 글: int) -> Optional[list[dict]]:
    """댓글과 답글을 한 번에 읽어 가지로 묶는다. 글이 보이는지도 같은 질의에서 본다."""
    줄들 = (
        db.query(StockComment.id, StockComment.parent_id, StockComment.user_id, StockComment.content,
                 StockComment.like_count, StockComment.created_at,
                 UserProfile.nickname, UserProfile.avatar_color, UserProfile.updated_at.label("프로필때"),
                 사진있나칸.label("사진있나"))
        .join(StockPost, StockPost.id == StockComment.post_id)
        .outerjoin(UserProfile, UserProfile.user_id == StockComment.user_id)
        .filter(StockComment.post_id == 글, *_COMMENT_VISIBLE, *_POST_VISIBLE)
        .order_by(StockComment.created_at.asc(), StockComment.id.asc())
        .all()
    )
    if not 줄들:
        있나 = db.query(StockPost.id).filter(StockPost.id == 글, *_POST_VISIBLE).first()
        return [] if 있나 else None

    부모 = {줄.id: 줄.parent_id for 줄 in 줄들}

    def 맨위(번호: int) -> Optional[int]:
        """이 댓글이 달린 맨 위 댓글. 위쪽 어딘가가 지워졌거나 가려졌으면 None — 같이 안 보인다."""
        본것 = set()
        while 부모.get(번호) is not None:
            if 번호 in 본것:
                return None
            본것.add(번호)
            번호 = 부모[번호]
        return 번호 if 번호 in 부모 else None

    맨위들: dict[int, dict] = {}
    답글들: list[tuple[int, dict]] = []
    for 줄 in 줄들:
        위 = 맨위(줄.id)
        if 위 is None:
            continue
        프로필 = 프로필표(줄.user_id, 줄.nickname, 줄.avatar_color, 줄.프로필때, 줄.사진있나)
        if 위 == 줄.id:
            맨위들[줄.id] = _ser_comment(줄, 프로필)
        else:
            답글들.append((위, _ser_comment(줄, 프로필, 부모=위)))
    for 위, 답글 in 답글들:                    # 쓴 차례대로다
        맨위들[위]["replies"].append(답글)
    return list(맨위들.values())


def _덧칠(db: Session, uid: Optional[int], 글: int, 공통: list[dict]) -> list[dict]:
    """나에게만 해당하는 것 — 내가 좋아요한 것, 내가 쓴 것. 내가 막은 사람의 댓글은 뺀다. 캐시에 담긴 것은 고치지 않는다."""
    if not uid or not 공통:
        return 공통
    좋아요 = exists().where(StockCommentLike.comment_id == StockComment.id, StockCommentLike.user_id == uid
                            ).correlate(StockComment)
    막음 = 내가막은칸(uid, StockComment.user_id).correlate(StockComment)
    내것 = {r[0]: (bool(r[1]), bool(r[2])) for r in
            db.query(StockComment.id, 좋아요, 막음).filter(StockComment.post_id == 글, 좋아요 | 막음).all()}

    def 칠하기(c: dict) -> dict:
        return {**c, "liked": 내것.get(c["id"], (False, False))[0], "is_mine": c["user_id"] == uid,
                "replies": [칠하기(r) for r in c["replies"] if not 내것.get(r["id"], (False, False))[1]]}
    return [칠하기(c) for c in 공통 if not 내것.get(c["id"], (False, False))[1]]


# ── 댓글 작성 ─────────────────────────────────────────────────
@router.post("/posts/{post_id}/comments", status_code=201)
@limiter.limit("20/minute")
def create_comment(
    request: Request,
    body:    CommentCreate,
    post_id: int = Path(...),
    db:      Session = Depends(get_db),
    current_user=Depends(require_community_active),
):
    나 = current_user.id
    달린수 = (select(func.count(StockComment.id))
              .where(StockComment.post_id == post_id, *_COMMENT_VISIBLE).scalar_subquery())
    내프로필 = aliased(UserProfile)
    글 = (db.query(StockPost.user_id, 달린수.label("달린수"), exists().where(막힌사이(나, StockPost.user_id))
                   .correlate(StockPost).label("막힘"),
                   내프로필.nickname, 내프로필.avatar_color, 내프로필.updated_at,
                   (func.length(func.coalesce(내프로필.avatar_url, "")) > 0).label("사진있나"))
          .outerjoin(내프로필, 내프로필.user_id == 나)
          .filter(StockPost.id == post_id, *_POST_VISIBLE).first())
    if not 글:
        raise HTTPException(404, "게시글을 찾을 수 없습니다")
    위 = _달곳(db, post_id, 나, body.parent_id) if body.parent_id else None
    if 글.막힘 or (위 is not None and 위[2]):
        raise HTTPException(403, "이 글에는 댓글을 달 수 없어요")
    if 글.달린수 >= 한도.글당댓글_최대:
        raise HTTPException(400, "이 글에는 댓글을 더 달 수 없어요")

    c = StockComment(post_id=post_id, parent_id=위[0] if 위 else None, user_id=나, content=body.content.strip())
    db.add(c)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()                   # 쓰는 사이에 글이나 댓글이 지워졌다
        raise HTTPException(404, "게시글을 찾을 수 없습니다") from None
    번호, 내용, 쓴때 = c.id, c.content, c.created_at      # 확정하고 나면 다시 읽어야 한다
    글쓴이, 답글받는이 = 글.user_id, 위[1] if 위 else None
    db.commit()
    community_cache.댓글_비우기(post_id)

    # 답글이면 그 댓글을 쓴 사람에게, 아니면 글쓴이에게 알린다.
    # 답글이 글쓴이의 댓글에 달린 경우 두 번 알리지 않는다
    if 답글받는이 is not None:
        알리기(db, user_id=답글받는이, actor_id=나, kind="reply", post_id=post_id, comment_id=번호, preview=내용)
    if 글쓴이 != 답글받는이:
        알리기(db, user_id=글쓴이, actor_id=나, kind="comment", post_id=post_id, comment_id=번호, preview=내용)

    줄 = SimpleNamespace(id=번호, user_id=나, content=내용, like_count=0, created_at=쓴때)
    프로필 = 프로필표(나, 글.nickname, 글.avatar_color, 글.updated_at, 글.사진있나)
    return {**_ser_comment(줄, 프로필, 부모=위[0] if 위 else None), "is_mine": True}


def _달곳(db: Session, 글: int, 나: int, 부모: int) -> tuple[int, int, bool]:
    """(매달 맨 위 댓글, 답글을 받는 사람, 둘 사이가 막혔나). 답글에 답글을 달면 그 답글이 달린 댓글 아래에 단다 —
    화면은 한 단만 그린다. 알림은 답글을 받은 사람에게 간다."""
    줄 = (db.query(StockComment.id, StockComment.parent_id, StockComment.user_id,
                   exists().where(막힌사이(나, StockComment.user_id)).correlate(StockComment).label("막힘"))
          .filter(StockComment.id == 부모, StockComment.post_id == 글, *_COMMENT_VISIBLE).first())
    if not 줄:
        raise HTTPException(404, "부모 댓글을 찾을 수 없습니다")
    return 줄.parent_id or 줄.id, 줄.user_id, bool(줄.막힘)


@router.put("/comments/{comment_id}")
@limiter.limit("20/minute")
def update_comment(
    request: Request,
    comment_id: int = Path(...),
    payload:    CommentUpdate = Body(...),
    db:         Session = Depends(get_db),
    current_user=Depends(require_community_active),
):
    c = db.query(StockComment).filter(StockComment.id == comment_id).first()
    if not c or c.is_deleted or (c.is_blinded and not current_user.is_admin):
        raise HTTPException(404, "댓글을 찾을 수 없습니다")
    if c.user_id != current_user.id and not current_user.is_admin:
        raise HTTPException(403, "수정 권한이 없습니다")
    내용, 글 = payload.content.strip(), c.post_id
    c.content = 내용
    db.commit()
    community_cache.댓글_비우기(글)
    return {"id": comment_id, "content": 내용}


# ── 댓글 삭제 ─────────────────────────────────────────────────
@router.delete("/comments/{comment_id}", status_code=204)
@limiter.limit("20/minute")
def delete_comment(
    request: Request,
    comment_id: int = Path(...),
    db:         Session = Depends(get_db),
    current_user=Depends(require_community_active),
):
    c = db.query(StockComment.user_id, StockComment.post_id, StockComment.is_deleted).filter(
        StockComment.id == comment_id).first()
    if not c or c.is_deleted:
        raise HTTPException(404, "댓글을 찾을 수 없습니다")
    if c.user_id != current_user.id and not current_user.is_admin:
        raise HTTPException(403, "삭제 권한이 없습니다")
    댓글_지우기(db, comment_id)
    db.commit()
    community_cache.댓글_비우기(c.post_id)


# ── 댓글 좋아요 ───────────────────────────────────────────────
@router.post("/comments/{comment_id}/like")
@limiter.limit("60/minute")
def toggle_comment_like(
    request: Request,
    comment_id: int = Path(...),
    body:       Optional[LikeIn] = Body(None),
    db:         Session = Depends(get_db),
    current_user=Depends(require_community_active),
):
    """글 좋아요(posts.toggle_post_like)와 같다 — liked 를 보내면 그대로 맞추고, 안 보내면 뒤집는다."""
    나 = current_user.id
    결과 = reactions.좋아요(db, "댓글", comment_id, 나, body.liked if body else None)
    if 결과 is None:
        raise HTTPException(404, "댓글을 찾을 수 없습니다")
    community_cache.댓글_비우기(결과.글)
    if 결과.새로:
        알리기(db, user_id=결과.글쓴이, actor_id=나, kind="comment_like",
              post_id=결과.글, comment_id=comment_id, preview=결과.내용)
    return {"liked": 결과.눌렀나, "like_count": 결과.수}
