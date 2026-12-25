"""글 — 종목별 목록, 쓰기·고치기·지우기, 좋아요·저장, 하나 보기, 투표."""
import logging
from typing import Literal, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Path, Query, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core import community_cache
from app.core.deps import get_current_user, require_community_active
from app.db.database import get_db, 읽기만
from app.models.community import StockPost

from . import photos, reactions, views
from ._common import _POST_VISIBLE, _SYMBOL_RE, limiter, 피드캐시_비우기
from .content import _plain, decode_content, encode_content, 검색문장
from .load import 같이보는목록, 글목록, 글하나, 목록_들고있기
from .notifications import 알리기
from .removal import 글_지우기
from .schemas import LikeIn, PostCreate, PostUpdate, SaveIn
from .serialize import _개인화
from .shared_portfolio import 담을것
from .views import 보는이

log = logging.getLogger(__name__)
router = APIRouter()


# ── 게시글 목록 ────────────────────────────────────────────────
@router.get("/{market}/{symbol}/posts")
@읽기만
def list_posts(
    market: Literal["KR", "US", "ETF"],
    symbol: str = Path(..., pattern=_SYMBOL_RE),
    page:   int = Query(1, ge=1, le=100_000),
    limit:  int = Query(20, ge=1, le=50),
    sort:   Literal["latest", "likes"] = Query("latest"),
    db:     Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """종목 화면의 토론 — 피드와 같은 꼴·같은 캐시. 글이 없는 종목(대부분)도 담아 두어, 다시 열 때 DB 에 안 묻는다."""
    sym = symbol.upper()

    def 만들기() -> dict:
        차례 = ((StockPost.like_count.desc(), StockPost.created_at.desc(), StockPost.id.desc()) if sort == "likes"
                else (StockPost.created_at.desc(), StockPost.id.desc()))
        글들, 전체 = 글목록(db, StockPost.symbol == sym, StockPost.market == market,
                          차례=차례, 건너뛰기=(page - 1) * limit, 몇개=limit)
        return {"total": 전체, "page": page, "items": 글들}

    공통 = 같이보는목록(f"feed:stock:{market}:{sym}:{sort}:{page}:{limit}", 만들기, 목록_들고있기(page))
    return JSONResponse(_개인화(db, current_user.id if current_user else None, 공통))


# ── 게시글 작성 ────────────────────────────────────────────────
@router.post("/{market}/{symbol}/posts", status_code=201)
@limiter.limit("10/minute")
def create_post(
    request: Request,
    body:         PostCreate,
    market:       Literal["KR", "US", "ETF"],
    symbol:       str = Path(..., pattern=_SYMBOL_RE),
    db:           Session = Depends(get_db),
    current_user=Depends(require_community_active),
):
    나, 종목 = current_user.id, symbol.upper()
    사진들 = photos.올린사진(body.images or ([body.image] if body.image else []))
    이름들 = [photos.새이름() for _ in 사진들]
    본문 = encode_content(body.title, body.body, "", body.poll, body.tags,
                         담을것(body.portfolio, body.portfolio_amounts),
                         images=이름들, portfolio_amounts=body.portfolio_amounts)
    try:
        글 = db.execute(
            text("""
                INSERT INTO stock_posts (symbol, market, user_id, content, is_deleted, like_count, has_image, search_text)
                VALUES (:symbol, :market, :user_id, :content, false, 0, :has_image, :search_text)
                RETURNING id
            """),
            {"symbol": 종목, "market": market, "user_id": 나, "content": 본문, "has_image": bool(사진들),
             # 여기서 안 채우면 방금 쓴 글만 검색에 안 걸린다 — 제일
             # 알아채기 어려운 종류의 구멍이다
             "search_text": 검색문장(body.title, body.body, 종목, _plain(body.tags))},
        ).scalar_one()
        photos.넣기(db, 글, [(이름, 형식, 바이트) for 이름, (형식, 바이트) in zip(이름들, 사진들)])
        db.commit()
    except Exception:
        # 예전에는 예외 원문을 그대로 돌려줘 테이블·컬럼 구조가 노출됐다.
        # 원인은 서버 로그로 남기고 사용자에게는 상황만 알린다
        db.rollback()
        log.exception("글 등록 실패 (user=%s, symbol=%s)", 나, 종목)
        raise HTTPException(status_code=500, detail="글 등록에 실패했습니다. 잠시 후 다시 시도해 주세요") from None

    피드캐시_비우기()   # 방금 쓴 글이 목록에 바로 보여야 한다
    # 목록과 똑같은 꼴로 돌려준다 — 화면이 목록을 다시 받기 전에 맨 위에 끼워 보여 준다
    return 글하나(db, 글, 나)


@router.put("/{market}/{symbol}/posts/{post_id}")
@limiter.limit("20/minute")
def update_post(
    request: Request,
    market:   Literal["KR", "US", "ETF"],
    symbol:   str = Path(..., pattern=_SYMBOL_RE),
    post_id:  int = Path(...),
    payload:  PostUpdate = Body(...),
    db:       Session = Depends(get_db),
    current_user=Depends(require_community_active),
):
    나, 관리자 = current_user.id, bool(current_user.is_admin)
    줄 = _고칠글(db, post_id, market, symbol)
    if 줄 is None or 줄.is_deleted or (줄.is_blinded and not 관리자):
        raise HTTPException(404, "게시글을 찾을 수 없습니다")
    if 줄.user_id != 나 and not 관리자:
        raise HTTPException(403, "수정 권한이 없습니다")
    있던글 = decode_content(줄.content)
    제목, 본문 = payload.title.strip(), payload.body.strip()
    태그 = _plain(payload.tags) if payload.tags is not None else 있던글.get("tags")
    # 투표가 이미 있으면 못 바꾼다 — 보기를 바꾸면 이미 받은 표의 뜻이 달라진다
    투표 = 있던글.get("poll") or payload.poll

    새목록 = _새사진목록(payload, 있던글)
    이름들 = photos.고치기(db, post_id, 있던글, bool(줄.has_image), 새목록) if 새목록 is not None else None
    사진안바뀜 = 이름들 is None
    금액도 = bool(있던글.get("portfolio_amounts"))
    담을글 = encode_content(제목, 본문, 있던글.get("image", "") if 사진안바뀜 else "", 투표, 태그,
                          담을것(있던글.get("portfolio"), 금액도),
                          images=있던글.get("images") if 사진안바뀜 else 이름들, portfolio_amounts=금액도)
    db.execute(
        text("UPDATE stock_posts SET content = :content, search_text = :search_text"
             + ("" if 사진안바뀜 else ", has_image = :has_image, image_mime = NULL, image_data = NULL")
             + " WHERE id = :id"),
        {"content": 담을글, "id": post_id,
         # 제목을 고쳐 놓고 옛 제목으로 검색되면 더 이상하다
         "search_text": 검색문장(제목, 본문, symbol.upper(), 태그),
         **({} if 사진안바뀜 else {"has_image": bool(이름들)})},
    )
    db.commit()
    if not 사진안바뀜:
        community_cache.사진_비우기(post_id)
    피드캐시_비우기()   # 고친 제목이 목록에도 반영돼야 한다
    return 글하나(db, post_id, 나) or {"id": post_id, "title": 제목, "body": 본문}


def _고칠글(db: Session, 글: int, market: str, symbol: str):
    """고치거나 지울 글 — 주소에 적힌 종목의 글이어야 한다."""
    return db.execute(
        text("SELECT user_id, content, has_image, is_deleted, is_blinded FROM stock_posts "
             "WHERE id = :id AND market = :market AND symbol = :symbol"),
        {"id": 글, "market": market, "symbol": symbol.upper()}).first()


def _새사진목록(payload: PostUpdate, 있던글: dict) -> Optional[list[str]]:
    """사진을 어떻게 고칠까. None 이면 그대로 둔다.

    지금 화면은 images 에 남길 사진(주소)과 새 사진(data)을 차례대로 보낸다. 예전 화면은 image 하나만 보낸다 — 새 사진이면
    그것으로 바꾸고, 빈 글자면 본문 안에 있던 사진을 뺀다(본문 밖의 사진은 그 화면에 안 나왔으니 그대로 둔다)."""
    if payload.images is not None:
        return payload.images
    if payload.image:
        return None if payload.image == 있던글.get("image") else [payload.image]
    if payload.image == "" and 있던글.get("image"):
        return []
    return None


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
    줄 = _고칠글(db, post_id, market, symbol)
    if 줄 is None or 줄.is_deleted:
        raise HTTPException(404, "게시글을 찾을 수 없습니다")
    if 줄.user_id != current_user.id and not current_user.is_admin:
        raise HTTPException(403, "삭제 권한이 없습니다")
    글_지우기(db, post_id)
    db.commit()
    community_cache.글_비우기(post_id)
    피드캐시_비우기()   # 지운 글이 목록에 남아 있으면 눌렀을 때 404 다


# ── 게시글 좋아요 ──────────────────────────────────────────────
@router.post("/posts/{post_id}/like")
@limiter.limit("60/minute")
def toggle_post_like(
    request: Request,
    post_id: int = Path(...),
    body:    Optional[LikeIn] = Body(None),
    db:      Session = Depends(get_db),
    current_user=Depends(require_community_active),
):
    """좋아요를 켜거나 끈다. 어느 쪽인지(liked)를 보내면 그대로 맞춘다 — 두 번 눌려도 뒤집히지 않는다. 안 보내면 뒤집는다."""
    나 = current_user.id
    결과 = reactions.좋아요(db, "글", post_id, 나, body.liked if body else None)
    if 결과 is None:
        raise HTTPException(404, "게시글을 찾을 수 없습니다")
    if 결과.새로:
        알리기(db, user_id=결과.글쓴이, actor_id=나, kind="post_like", post_id=post_id)
    return {"liked": 결과.눌렀나, "like_count": 결과.수}


# ── 글 저장 ───────────────────────────────────────────────────
@router.post("/posts/{post_id}/save")
@limiter.limit("60/minute")
def save_post(
    request: Request,
    post_id: int = Path(...),
    body:    SaveIn = Body(...),
    db:      Session = Depends(get_db),
    current_user=Depends(require_community_active),
):
    """나중에 볼 글로 저장하거나 저장을 푼다. 나만 안다 — 글쓴이에게 알리지 않고 수도 세지 않는다."""
    if not reactions.저장(db, post_id, current_user.id, body.saved):
        raise HTTPException(404, "게시글을 찾을 수 없습니다")
    return {"saved": body.saved}


# ── 게시글 단건 조회 ──────────────────────────────────────────
@router.get("/posts/{post_id}")
@읽기만
def get_post(
    post_id: int = Path(...),
    누구:    Optional[int] = Depends(보는이),
    db:      Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    글 = 글하나(db, post_id, current_user.id if current_user else None)
    if 글 is None:
        raise HTTPException(404, "게시글을 찾을 수 없습니다")
    글["view_count"] += views.세기(post_id, 누구)
    return JSONResponse(글)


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
    나 = current_user.id
    줄 = db.query(StockPost.content).filter(StockPost.id == post_id, *_POST_VISIBLE).first()
    if not 줄:
        raise HTTPException(404, "게시글을 찾을 수 없습니다")
    투표 = decode_content(줄[0]).get("poll")
    if not 투표:
        raise HTTPException(400, "투표가 없는 게시글입니다")
    보기 = 투표.get("options", [])
    if option_index < 0 or option_index >= len(보기):
        raise HTTPException(400, "유효하지 않은 선택지입니다")
    if not reactions.투표(db, post_id, 나, option_index):
        raise HTTPException(404, "게시글을 찾을 수 없습니다")
    표 = reactions.표수(db, post_id)
    return {"total": sum(표.values()), "counts": [표.get(i, 0) for i in range(len(보기))], "my_vote": option_index}
