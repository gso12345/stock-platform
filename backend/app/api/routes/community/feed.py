"""전체 피드 — 정렬·시장·검색. 공통 부분은 캐시에 두고 보는 사람마다 다른 것만 붙인다."""
from types import SimpleNamespace
from typing import Literal, Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from sqlalchemy import and_, case, func, select
from sqlalchemy.orm import Session, defer

from app.core.cache import cache
from app.core.deps import get_current_user
from app.db.database import get_db
from app.models.community import (
    StockComment,
    StockPost,
    StockPostPollVote,
    UserFollow,
    UserProfile,
)
from app.models.user import User

from ._common import _COMMENT_VISIBLE
from .content import _SEARCH_Q_MAX
from .serialize import _ser_post, _개인화

router = APIRouter()


#: 피드 공통 부분을 캐시에 두는 시간(초).
#
#  글이 바뀌면 피드캐시_비우기() 로 바로 버리므로, 길게 잡아도 새 글·지운 글은 곧바로 보인다. 이 시간만큼 늦을 수
#  있는 것은 댓글 수처럼 '조금 늦어도 되는' 값뿐이다. 짧게 잡으면(예전 30초·180초) 그때마다 누군가가 글 스무 개와
#  작성자·투표·댓글 수를 DB 에서 다시 모으는 값을 통째로 치러 '들어갈 때마다 느리다' 가 된다(DB 가 멀리 있다).
FEED_TTL = 900


@router.get("/feed")
def get_feed(
    page:      int = Query(1, ge=1, le=100_000),
    limit:     int = Query(20, ge=1, le=50),
    sort:      Literal["latest", "likes"] = Query("latest"),
    market:    Optional[str] = Query(None),
    following: bool = Query(False),
    q:         Optional[str] = Query(None, max_length=_SEARCH_Q_MAX),
    db:        Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    uid = current_user.id if current_user else None
    검색어 = (q or "").strip().lower()
    if market not in ("KR", "US", "ETF"):
        market = None          # 모르는 값은 전체로 — 그대로 두면 아래 캐시 이름이 보낸 글자마다 하나씩 생긴다

    # ── 캐시 ──
    # 피드 한 번 여는 데 DB 왕복이 최대 7번이다 (전체 개수·글·프로필·
    # 댓글 수·팔로우·좋아요·투표). DB 가 원격이라 왕복마다 지연이 붙고,
    # CPU 0.15개에서는 그게 그대로 체감된다.
    #
    # 그런데 그중 대부분은 '누가 보든 같은' 내용이다. 사람마다 다른 건
    # 좋아요 눌렀는지·내 글인지·팔로우 중인지·어디에 투표했는지 네 가지뿐.
    # 그래서 공통 부분만 캐시하고 개인 항목은 꺼낸 뒤 덧칠한다.
    #
    # '팔로잉만 보기'는 애초에 사람마다 목록이 달라 캐시하지 않는다.
    # 검색 결과도 '누가 보든 같은' 내용이라 캐시가 그대로 먹는다. 다만
    # 검색어마다 칸이 따로 생기므로, 키에 검색어를 넣되 길이를 이미 막아 뒀다
    캐시키 = (None if (following and uid)
              else f"feed:{sort}:{market or 'ALL'}:{page}:{limit}:{검색어}")
    공통 = cache.get(캐시키) if 캐시키 else None
    if 공통 is not None:
        return _피드응답(_개인화(db, uid, 공통, 팔로우=False))


    질의 = db.query(StockPost).filter(StockPost.is_deleted.isnot(True), StockPost.is_blinded.isnot(True))

    if following and uid:
        followed_ids = [
            r[0] for r in db.query(UserFollow.following_id).filter(UserFollow.follower_id == uid).all()
        ]
        if followed_ids:
            질의 = 질의.filter(StockPost.user_id.in_(followed_ids))
        else:
            return {"total": 0, "page": page, "items": []}

    if market:
        질의 = 질의.filter(StockPost.market == market)
    if 검색어:
        # LIKE 의 와일드카드를 검색어에 그대로 두면 "%" 한 글자로 전체가
        # 걸린다. 이스케이프하고 escape 문자를 명시한다 (DB 기본값이 다르다)
        패턴 = "%" + 검색어.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        질의 = 질의.filter(StockPost.search_text.like(패턴, escape="\\"))
    if sort == "likes":
        질의 = 질의.order_by(StockPost.like_count.desc(), StockPost.created_at.desc())
    else:
        질의 = 질의.order_by(StockPost.created_at.desc())
    """왕복을 줄인다. 예전엔 전체 개수·글·작성자·프로필·댓글 수·투표를 하나씩 물어, 캐시가 빈 첫 사람이 DB 를
    여섯 번 오갔다(로그인했으면 덧칠까지 아홉 번 — 원격 DB 라 한 번마다 지연이 붙는다).

      · 전체 개수는 글과 같이 — 창 함수 count() over () 는 LIMIT 전의 줄 수다
      · 댓글 수는 글 줄마다 붙인다(지운 것·가린 것 빼고 — _댓글수 와 같은 조건)
      · 작성자와 프로필은 한 번에. 프로필 사진(base64 원본, 한 장에 수 KB)은 안 읽는다 — 목록에는
        주소만 싣는다(_사진주소). 있는지와 고친 때만 있으면 된다
      · 투표는 투표가 달린 글이 있을 때만"""
    전체수 = func.count(StockPost.id).over().label("전체수")
    댓글수 = (select(func.count(StockComment.id))
              .where(StockComment.post_id == StockPost.id, *_COMMENT_VISIBLE)
              .correlate(StockPost)
              .scalar_subquery()
              .label("댓글수"))
    줄들 = (
        질의.add_columns(전체수, 댓글수)
        .options(
            defer(StockPost.comment_count),
            defer(StockPost.updated_at),
            # 이미지를 안 읽는 것이 목록 속도의 핵심이다. 응답에서만 빼면
            # SELECT 는 여전히 이미지를 통째로 끌어온다.
            defer(StockPost.image_data),
        )
        .offset((page - 1) * limit)
        .limit(limit)
        .all()
    )
    posts = [줄[0] for 줄 in 줄들]
    # 끝을 넘긴 쪽이면 줄이 없어 개수도 없다 — 그때만 따로 센다
    total = int(줄들[0][1]) if 줄들 else (질의.order_by(None).count() if page > 1 else 0)
    feed_comment_counts = {줄[0].id: int(줄[2] or 0) for 줄 in 줄들}

    user_ids = list({p.user_id for p in posts})
    users_map: dict = {}
    profiles_map: dict = {}
    if user_ids:
        사진있음 = case((and_(UserProfile.avatar_url.isnot(None), UserProfile.avatar_url != ""), True),
                       else_=False)
        for 번호, 이름, 프로필번호, 별명, 색, 고친때, 사진 in (
            db.query(User.id, User.username, UserProfile.id, UserProfile.nickname,
                     UserProfile.avatar_color, UserProfile.updated_at, 사진있음)
              .outerjoin(UserProfile, UserProfile.user_id == User.id)
              .filter(User.id.in_(user_ids))
              .all()
        ):
            users_map[번호] = SimpleNamespace(id=번호, username=이름)
            if 프로필번호 is not None:
                #: _사진주소 는 사진이 '있는지' 와 고친 때만 본다 — 원본 대신 표시만 담는다
                profiles_map[번호] = SimpleNamespace(user_id=번호, nickname=별명, avatar_color=색,
                                                     updated_at=고친때, avatar_url="있음" if 사진 else None)

    # 투표 일괄 조회 (N+1 방지) — 투표가 달린 글만. 본문(JSON)에 "poll" 이 없으면 투표가 없다
    feed_poll_votes: dict = {}
    투표글 = [p.id for p in posts if '"poll"' in (p.content or "")]
    if 투표글:
        for v in db.query(StockPostPollVote).filter(StockPostPollVote.post_id.in_(투표글)).all():
            feed_poll_votes.setdefault(v.post_id, []).append(v)

    # 공통 부분만 만든다 — uid 를 넘기지 않으므로 개인 항목은 전부 비어 있다.
    # 팔로우 여부는 피드 화면이 안 쓴다 — 싣지도 묻지도 않는다(덧칠 때 왕복 하나가 줄어든다)
    공통 = {"total": total, "page": page, "items": [
        {k: v for k, v in _ser_post(p, None, db, profiles_map, feed_comment_counts, set(), feed_poll_votes, set(),
                                    이미지빼기=True, users_map=users_map).items() if k != "is_following"}
        for p in posts
    ]}
    if 캐시키:
        cache.set(캐시키, 공통, FEED_TTL)
    return _피드응답(_개인화(db, uid, 공통, 팔로우=False))


def _피드응답(본문: dict) -> JSONResponse:
    """피드는 JSON 으로 바로 낸다 — 돌려준 dict 를 FastAPI 가 jsonable_encoder 로 한 칸씩 다시 훑는데, 캐시에서
    꺼내 덧칠만 한 응답에서는 그게 CPU 의 절반 가까이였다(점검). 담긴 값은 전부 JSON 그대로의 꼴(글자·수·참거짓·
    목록·사전)이다 — 날짜도 이미 글자로 바꿔 담는다(_ser_post)."""
    return JSONResponse(본문)
