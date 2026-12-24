"""글 — 종목별 목록, 쓰기·고치기·지우기, 좋아요, 하나 보기, 투표."""
import logging
from typing import Literal

from fastapi import APIRouter, Body, Depends, HTTPException, Path, Query, Request
from sqlalchemy import func, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, defer, selectinload

from app.core.deps import get_current_user, require_community_active
from app.db.database import engine, get_db
from app.models.community import (
    StockPost,
    StockPostLike,
    StockPostPollVote,
    UserFollow,
    UserProfile,
)

from ._common import (
    _POST_VISIBLE,
    _SYMBOL_RE,
    _validate_uploaded_image,
    get_profile,
    limiter,
    피드캐시_비우기,
)
from .content import _plain, _이미지쪼개기, decode_content, encode_content, 검색문장
from .notifications import _notify
from .schemas import PostCreate, PostUpdate
from .serialize import _liked_post_ids, _ser_post, _댓글수

log = logging.getLogger(__name__)
router = APIRouter()


# ── 게시글 목록 ────────────────────────────────────────────────
@router.get("/{market}/{symbol}/posts")
def list_posts(
    market: Literal["KR", "US", "ETF"],
    symbol: str = Path(..., pattern=_SYMBOL_RE),
    page:   int = Query(1, ge=1, le=100_000),
    limit:  int = Query(20, ge=1, le=50),
    sort:   Literal["latest", "likes"] = Query("latest"),
    db:     Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    sym = symbol.upper()
    uid = current_user.id if current_user else None

    q = db.query(StockPost).filter(
        StockPost.symbol == sym, StockPost.market == market,
        StockPost.is_deleted.isnot(True), StockPost.is_blinded.isnot(True)
    )
    total = q.count()
    if sort == "likes":
        q = q.order_by(StockPost.like_count.desc(), StockPost.created_at.desc())
    else:
        q = q.order_by(StockPost.created_at.desc())

    # defer: DB에 없는 컬럼은 SELECT 제외 → 쿼리 실패 방지
    # selectinload: likes/user 일괄 조회 → N+1 제거
    posts = (
        q.options(
            defer(StockPost.comment_count),
            defer(StockPost.updated_at),
            # 이미지를 안 읽는 것이 목록 속도의 핵심이다. 응답에서만 빼면
            # SELECT 는 여전히 이미지를 통째로 끌어온다.
            defer(StockPost.image_data),
            selectinload(StockPost.user),
        )
        .offset((page - 1) * limit)
        .limit(limit)
        .all()
    )
    post_ids = [p.id for p in posts]
    user_ids = list({p.user_id for p in posts})

    profiles_map = (
        {up.user_id: up for up in db.query(UserProfile).filter(UserProfile.user_id.in_(user_ids)).all()}
        if user_ids else {}
    )
    # 댓글 수 일괄 집계 (comment_count 컬럼 불사용)
    comment_counts: dict = {}
    if post_ids:
        comment_counts = _댓글수(db, post_ids)
    lp_following_ids: set = set()
    if uid and user_ids:
        others = [uid2 for uid2 in user_ids if uid2 != uid]
        if others:
            fol_rows = db.query(UserFollow.following_id).filter(
                UserFollow.follower_id == uid, UserFollow.following_id.in_(others)
            ).all()
            lp_following_ids = {r[0] for r in fol_rows}
    lp_liked_ids = _liked_post_ids(db, uid, post_ids)
    # 투표 일괄 조회 (N+1 방지)
    lp_poll_votes: dict = {}
    if post_ids:
        for v in db.query(StockPostPollVote).filter(StockPostPollVote.post_id.in_(post_ids)).all():
            lp_poll_votes.setdefault(v.post_id, []).append(v)
    return {"total": total, "page": page, "items": [
        _ser_post(p, uid, db, profiles_map, comment_counts, lp_following_ids, lp_poll_votes,
                  lp_liked_ids) for p in posts
    ]}


# ── 게시글 작성 ────────────────────────────────────────────────
@router.post("/{market}/{symbol}/posts", status_code=201)
@limiter.limit("10/minute")
def create_post(
    request: Request,
    body:         PostCreate,
    market:       Literal["KR", "US", "ETF"],
    symbol:       str = Path(..., pattern=_SYMBOL_RE),
    current_user=Depends(require_community_active),
):
    # admin/announcement과 동일하게 engine.connect() + raw SQL 사용.
    # ORM 세션을 쓰면 commit 후 lazy-load가 발생해 Render 커넥션 풀 고갈로 500.
    uid_val   = current_user.id
    uname_val = current_user.username
    sym_upper = symbol.upper()
    image_val = _validate_uploaded_image(body.image, "첨부 이미지")
    # 이미지는 본문 밖 컬럼으로 넣는다
    형식, 바이트 = _이미지쪼개기(image_val)
    # 쪼개지면 content 에서는 뺀다 — 목록 조회가 이미지를 안 읽게 하는 것이 목적이다
    content_val = encode_content(body.title, body.body,
                                 "" if 바이트 else image_val,
                                 body.poll, body.tags, body.portfolio)

    try:
        with engine.connect() as conn:
            result = conn.execute(
                text("""
                    INSERT INTO stock_posts (symbol, market, user_id, content, is_deleted, like_count,
                                             has_image, image_mime, image_data, search_text)
                    VALUES (:symbol, :market, :user_id, :content, false, 0,
                            :has_image, :image_mime, :image_data, :search_text)
                    RETURNING id
                """),
                {"symbol": sym_upper, "market": market, "user_id": uid_val, "content": content_val,
                 "has_image": bool(바이트) or bool(image_val),
                 "image_mime": 형식, "image_data": 바이트,
                 # 여기서 안 채우면 방금 쓴 글만 검색에 안 걸린다 — 제일
                 # 알아채기 어려운 종류의 구멍이다
                 "search_text": 검색문장(body.title, body.body, sym_upper, _plain(body.tags))},
            )
            # 돌려받은 id 를 먼저 읽고 확정한다 — SQLite 는 RETURNING 줄을 다 읽기 전에 확정하면 'SQL statements in
            # progress' 로 막는다(로컬·검사에서 글쓰기가 500). Postgres 는 어느 차례든 같다
            row = result.fetchone()
            conn.commit()
            post_id = row[0]
    except Exception:
        # 예전에는 예외 원문을 그대로 돌려줘 테이블·컬럼 구조가 노출됐다.
        # 원인은 서버 로그로 남기고 사용자에게는 상황만 알린다
        log.exception("글 등록 실패 (user=%s, symbol=%s)", uid_val, sym_upper)
        raise HTTPException(status_code=500, detail="글 등록에 실패했습니다. 잠시 후 다시 시도해 주세요")

    피드캐시_비우기()   # 방금 쓴 글이 목록에 바로 보여야 한다
    return {
        "id":            post_id,
        "symbol":        sym_upper,
        "market":        market,
        "user_id":       uid_val,
        "username":      uname_val,
        "avatar_color":  0,
        "title":         body.title.strip() if body.title else "",
        "body":          body.body,
        "image":         image_val,
        "poll":          None,
        "tags":          _plain(body.tags),
        "portfolio":     _plain(body.portfolio),
        "like_count":    0,
        "comment_count": 0,
        "liked":         False,
        "created_at":    "",
        "is_mine":       True,
    }

@router.put("/{market}/{symbol}/posts/{post_id}")
@limiter.limit("20/minute")
def update_post(
    request: Request,
    market:   Literal["KR", "US", "ETF"],
    symbol:   str = Path(..., pattern=_SYMBOL_RE),
    post_id:  int = Path(...),
    payload:  PostUpdate = Body(...),
    current_user=Depends(require_community_active),
):
    with engine.connect() as conn:
        row = conn.execute(
            text("SELECT user_id, content, is_deleted FROM stock_posts WHERE id = :id"),
            {"id": post_id},
        ).fetchone()
        if not row or row[2]:
            raise HTTPException(404, "게시글을 찾을 수 없습니다")
        if row[0] != current_user.id and not current_user.is_admin:
            raise HTTPException(403, "수정 권한이 없습니다")
        parsed = decode_content(row[1])
        new_title = payload.title.strip()
        new_body  = payload.body.strip()
        new_tags  = payload.tags if payload.tags is not None else parsed.get("tags")
        existing_poll = parsed.get("poll")
        new_poll  = existing_poll if existing_poll else payload.poll
        new_image = (_validate_uploaded_image(payload.image, "첨부 이미지")
                     if payload.image is not None else parsed.get("image", ""))
        new_content = encode_content(
            new_title, new_body,
            new_image, new_poll,
            new_tags, parsed.get("portfolio"),
        )
        conn.execute(
            text("UPDATE stock_posts SET content = :content, search_text = :search_text WHERE id = :id"),
            {"content": new_content, "id": post_id,
             # 제목을 고쳐 놓고 옛 제목으로 검색되면 더 이상하다
             "search_text": 검색문장(new_title, new_body, symbol.upper(), _plain(new_tags))},
        )
        conn.commit()
    피드캐시_비우기()   # 고친 제목이 목록에도 반영돼야 한다
    return {"id": post_id, "title": new_title, "body": new_body}


# ── 게시글 삭제 ────────────────────────────────────────────────
@router.delete("/{market}/{symbol}/posts/{post_id}", status_code=204)
@limiter.limit("20/minute")
def delete_post(
    request: Request,
    market:  Literal["KR", "US", "ETF"],
    symbol:  str = Path(..., pattern=_SYMBOL_RE),
    post_id: int = Path(...),
    db:      Session = Depends(get_db),
    current_user=Depends(require_community_active),
):
    post = (
        db.query(StockPost)
        .filter(StockPost.id == post_id)
        .options(defer(StockPost.comment_count), defer(StockPost.updated_at))
        .first()
    )
    if not post or post.is_deleted:
        raise HTTPException(404, "게시글을 찾을 수 없습니다")
    if post.user_id != current_user.id and not current_user.is_admin:
        raise HTTPException(403, "삭제 권한이 없습니다")
    # 알림이 이 글·댓글을 참조하므로 먼저 지운다. 남겨두면 외래키 때문에
    # 글 삭제 자체가 실패한다
    db.execute(text("DELETE FROM notifications WHERE post_id = :pid"), {"pid": post_id})
    db.execute(text("DELETE FROM stock_post_poll_votes WHERE post_id = :pid"), {"pid": post_id})
    db.execute(text("DELETE FROM stock_comment_likes WHERE comment_id IN (SELECT id FROM stock_comments WHERE post_id = :pid)"), {"pid": post_id})
    db.execute(text("DELETE FROM stock_comments WHERE post_id = :pid"), {"pid": post_id})
    db.execute(text("DELETE FROM stock_post_likes WHERE post_id = :pid"), {"pid": post_id})
    db.delete(post)
    db.commit()
    피드캐시_비우기()   # 지운 글이 목록에 남아 있으면 눌렀을 때 404 다


# ── 게시글 좋아요 ──────────────────────────────────────────────
@router.post("/posts/{post_id}/like")
@limiter.limit("60/minute")
def toggle_post_like(
    request: Request,
    post_id: int = Path(...),
    db:      Session = Depends(get_db),
    current_user=Depends(require_community_active),
):
    post = (
        db.query(StockPost)
        .filter(StockPost.id == post_id, *_POST_VISIBLE)
        .options(defer(StockPost.comment_count), defer(StockPost.updated_at))
        .first()
    )
    if not post:
        raise HTTPException(404, "게시글을 찾을 수 없습니다")
    existing = db.query(StockPostLike).filter(
        StockPostLike.post_id == post_id, StockPostLike.user_id == current_user.id
    ).first()
    if existing:
        db.delete(existing)
        post.like_count = max(0, post.like_count - 1)
        liked = False
    else:
        db.add(StockPostLike(post_id=post_id, user_id=current_user.id))
        post.like_count += 1
        liked = True
    like_count = post.like_count
    author_id = post.user_id
    try:
        db.commit()
    except IntegrityError:
        # 같은 사람이 같은 글에 두 번 넣으려 했다. (post_id, user_id) 에
        # 유일 제약이 있어 DB 가 막아 준다 — 두 번 눌린 것뿐이니 500 을
        # 낼 일이 아니다. 지금 상태를 다시 읽어 그대로 알려준다.
        db.rollback()
        liked = db.query(StockPostLike).filter(
            StockPostLike.post_id == post_id, StockPostLike.user_id == current_user.id
        ).first() is not None
        like_count = db.query(func.count(StockPostLike.id)).filter(
            StockPostLike.post_id == post_id
        ).scalar() or 0
        return {"liked": liked, "like_count": like_count}
    if liked:
        _notify(db, user_id=author_id, actor_id=current_user.id,
                kind="post_like", post_id=post_id)
    return {"liked": liked, "like_count": like_count}


# ── 게시글 단건 조회 ──────────────────────────────────────────
@router.get("/posts/{post_id}")
def get_post(
    post_id: int = Path(...),
    db:      Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    uid = current_user.id if current_user else None
    post = (
        db.query(StockPost)
        .filter(StockPost.id == post_id, *_POST_VISIBLE)
        .options(
            defer(StockPost.comment_count),
            defer(StockPost.updated_at),
            selectinload(StockPost.user),
        )
        .first()
    )
    if not post:
        raise HTTPException(404, "게시글을 찾을 수 없습니다")
    # 조회수 증가 (게시글 확인 후)
    try:
        db.execute(text("UPDATE stock_posts SET view_count = COALESCE(view_count, 0) + 1 WHERE id = :id"), {"id": post_id})
        db.commit()
    except Exception:
        db.rollback()
    profile = get_profile(db, post.user_id) if post.user else None
    count_row = db.execute(
        text("SELECT COUNT(*) FROM stock_comments WHERE post_id = :pid AND is_deleted IS NOT TRUE AND is_blinded IS NOT TRUE"),
        {"pid": post_id},
    ).fetchone()
    comment_count = count_row[0] if count_row else 0
    following_ids: set = set()
    if uid and post.user_id != uid:
        is_fol = db.query(UserFollow).filter(
            UserFollow.follower_id == uid, UserFollow.following_id == post.user_id
        ).first()
        if is_fol:
            following_ids.add(post.user_id)
    # 투표 일괄 조회
    gp_poll_votes: dict = {}
    for v in db.query(StockPostPollVote).filter(StockPostPollVote.post_id == post_id).all():
        gp_poll_votes.setdefault(v.post_id, []).append(v)
    return _ser_post(post, uid, db, {post.user_id: profile} if profile else None,
                     {post_id: comment_count}, following_ids, gp_poll_votes,
                     _liked_post_ids(db, uid, [post_id]))


# ── 투표 ─────────────────────────────────────────────────────
@router.post("/posts/{post_id}/poll/vote")
@limiter.limit("30/minute")
def vote_poll(
    request: Request,
    post_id: int = Path(...),
    option_index: int = Body(..., embed=True),
    db: Session = Depends(get_db),
    current_user=Depends(require_community_active),
):
    post = (
        db.query(StockPost)
        .filter(StockPost.id == post_id, *_POST_VISIBLE)
        .options(defer(StockPost.comment_count), defer(StockPost.updated_at))
        .first()
    )
    if not post:
        raise HTTPException(404, "게시글을 찾을 수 없습니다")
    parsed = decode_content(post.content)
    if not parsed.get("poll"):
        raise HTTPException(400, "투표가 없는 게시글입니다")
    options = parsed["poll"].get("options", [])
    if option_index < 0 or option_index >= len(options):
        raise HTTPException(400, "유효하지 않은 선택지입니다")
    existing = db.query(StockPostPollVote).filter(
        StockPostPollVote.post_id == post_id,
        StockPostPollVote.user_id == current_user.id,
    ).first()
    if existing:
        existing.option_index = option_index
    else:
        db.add(StockPostPollVote(post_id=post_id, user_id=current_user.id, option_index=option_index))
    db.commit()
    votes = db.query(StockPostPollVote).filter(StockPostPollVote.post_id == post_id).all()
    counts = [0] * len(options)
    for v in votes:
        if 0 <= v.option_index < len(counts):
            counts[v.option_index] += 1
    return {"total": len(votes), "counts": counts, "my_vote": option_index}
