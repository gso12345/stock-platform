"""글 읽기 — 피드·종목 토론·내 글·글 하나가 모두 여기서 읽는다.

DB 가 멀리 있어 질의 하나에 0.1초쯤 든다. 예전에는 글·글쓴이·프로필·댓글 수·좋아요·팔로우·투표를 하나씩 물어 종목 토론을
한 번 여는 데 일고여덟 번을 오갔다. 여기서는 **한 번에** 읽는다.

  · 글쓴이의 별명·색·사진 유무는 글 줄에 붙인다. 프로필 사진(원본, 한 장에 수 KB)은 안 읽는다 — 주소만 보낸다
  · 댓글 수는 글 줄마다 센다(지운 것·가린 것 빼고). 전체 개수도 같은 질의에서 받는다
  · 보는 사람마다 다른 것(좋아요·저장·팔로우)은 uid 를 준 때만 같은 줄에 붙인다
  · 투표는 투표가 달린 글이 있을 때만 한 번 더 묻는다

여럿이 같이 보는 목록(피드·종목 토론)은 uid 없이 만들어 캐시에 두고, 꺼낼 때 덧칠한다(serialize._개인화)."""
import re
from types import SimpleNamespace
from typing import Callable, Optional

from sqlalchemy import and_, case, exists, func, literal, select
from sqlalchemy.orm import Session

from app.core import community_cache
from app.core.cache import cache
from app.core.single_flight import 한번만_스레드
from app.models.community import StockComment, StockPost, StockPostLike, StockPostSave, UserFollow, UserProfile

from ._common import _COMMENT_VISIBLE, _POST_VISIBLE
from .serialize import _ser_post, _투표집계

#: 투표가 달린 글인가 — 없는 글은 "poll": null 이다. 본문에 사람이 적은 따옴표는 \\" 로 담겨 걸리지 않는다
_투표있나 = re.compile(r'"poll"\s*:\s*\{')
#: 글 줄마다 보이는 댓글 수
댓글수칸 = (select(func.count(StockComment.id))
            .where(StockComment.post_id == StockPost.id, *_COMMENT_VISIBLE)
            .correlate(StockPost).scalar_subquery())
#: 프로필 사진이 있나 — 원본을 읽지 않고 있는지만
사진있나칸 = case((and_(UserProfile.avatar_url.isnot(None), UserProfile.avatar_url != ""), True), else_=False)


def 프로필표(번호, 별명, 색, 고친때, 사진있나) -> SimpleNamespace:
    """질의에서 받은 칸을 프로필처럼 — _사진주소 는 사진이 '있는지' 와 고친 때만 본다."""
    return SimpleNamespace(user_id=번호, nickname=별명, avatar_color=색 or 0, updated_at=고친때,
                           avatar_url="있음" if 사진있나 else None)


def _아니오():
    return literal(False)


def 글목록(db: Session, *조건, 차례=(), 건너뛰기: int = 0, 몇개: Optional[int] = None, uid: Optional[int] = None,
          붙일표=None, 팔로우: bool = False) -> tuple[list[dict], int]:
    """(글들, 전체 수). 조건·차례는 SQLAlchemy 식. 붙일표 — (표, 조건)으로 이어 붙일 표(내가 좋아요한 글 등).

    보이는 글(지운 것·가린 것 빼고)만 읽는다."""
    나 = uid or 0
    내좋아요 = exists().where(StockPostLike.post_id == StockPost.id, StockPostLike.user_id == 나).correlate(StockPost)
    내저장 = exists().where(StockPostSave.post_id == StockPost.id, StockPostSave.user_id == 나).correlate(StockPost)
    내팔로우 = exists().where(UserFollow.follower_id == 나, UserFollow.following_id == StockPost.user_id).correlate(StockPost)
    질의 = (
        db.query(StockPost.id, StockPost.symbol, StockPost.market, StockPost.user_id, StockPost.content,
                 StockPost.like_count, StockPost.view_count, StockPost.has_image, StockPost.created_at,
                 댓글수칸.label("댓글수"), func.count(StockPost.id).over().label("전체수"),
                 UserProfile.nickname, UserProfile.avatar_color, UserProfile.updated_at.label("프로필때"),
                 사진있나칸.label("사진있나"),
                 (내좋아요 if uid else _아니오()).label("좋아요"),
                 (내저장 if uid else _아니오()).label("저장"),
                 (내팔로우 if uid and 팔로우 else _아니오()).label("팔로우"))
        .select_from(StockPost)
        .outerjoin(UserProfile, UserProfile.user_id == StockPost.user_id)
        .filter(*_POST_VISIBLE, *조건)
    )
    if 붙일표 is not None:
        질의 = 질의.join(*붙일표)
    쪽 = 질의.order_by(*(차례 or (StockPost.created_at.desc(), StockPost.id.desc())))
    if 건너뛰기:
        쪽 = 쪽.offset(건너뛰기)
    if 몇개 is not None:
        쪽 = 쪽.limit(몇개)
    줄들 = 쪽.all()
    # 끝을 넘긴 쪽이면 줄이 없어 전체 수도 없다 — 그때만 따로 센다
    전체 = int(줄들[0].전체수) if 줄들 else (질의.count() if 건너뛰기 else 0)
    표, 내투표 = _투표집계(db, uid, [줄.id for 줄 in 줄들 if _투표있나.search(줄.content or "")])
    return [_ser_post(줄, uid,
                      프로필표(줄.user_id, 줄.nickname, 줄.avatar_color, 줄.프로필때, 줄.사진있나),
                      댓글수=int(줄.댓글수 or 0), 표=표.get(줄.id), 내투표=내투표.get(줄.id),
                      좋아요=bool(줄.좋아요), 저장=bool(줄.저장), 팔로우=bool(줄.팔로우) if 팔로우 else None)
            for 줄 in 줄들], 전체


def 글하나(db: Session, 번호: int, uid: Optional[int] = None) -> Optional[dict]:
    """글 하나 — 목록과 같은 꼴에 '이 사람을 팔로우하나' 를 더해서."""
    글들, _ = 글목록(db, StockPost.id == 번호, 몇개=1, uid=uid, 팔로우=True)
    return 글들[0] if 글들 else None


# ── 여럿이 같이 보는 목록 ──────────────────────────────────────
#: 목록의 공통 부분을 캐시에 두는 시간(초).
#
#  글이 바뀌면 피드캐시_비우기() 로 바로 버리므로, 길게 잡아도 새 글·지운 글은 곧바로 보인다. 이 시간만큼 늦을 수
#  있는 것은 댓글 수처럼 '조금 늦어도 되는' 값뿐이다. 짧게 잡으면(예전 30초·180초) 그때마다 누군가가 글 스무 개와
#  작성자·투표·댓글 수를 DB 에서 다시 모으는 값을 통째로 치러 '들어갈 때마다 느리다' 가 된다(DB 가 멀리 있다).
FEED_TTL = 900
#: 드물게 보는 것 — 검색 결과와 뒤쪽. 칸이 끝없이 생길 수 있어 잠깐만 둔다
FEED_TTL_드문것 = 60


def 목록_들고있기(page: int, 검색어: str = "") -> int:
    return FEED_TTL_드문것 if 검색어 or page > 5 else FEED_TTL


def 같이보는목록(열쇠: str, 만들기: Callable[[], dict], 초: int, 새로: bool = False) -> dict:
    """캐시에 있으면 그것을, 없으면 만들어 담는다. 여럿이 한꺼번에 들어와도 한 번만 만든다. 새로 — 있어도 다시 만들어
    바꿔 담는다(그동안 다른 사람은 있던 것을 받는다).

    만드는 사이에 글이 바뀌었으면 담지 않는다(core/community_cache). 돌려준 것은 캐시에 담긴 그것이라 고치지 않는다."""
    담긴것 = None if 새로 else cache.get(열쇠)
    if 담긴것 is not None:
        return 담긴것
    시작판 = community_cache.지금판(community_cache.목록)

    def 만들어담기() -> dict:
        값 = 만들기()
        community_cache.담기(community_cache.목록, 열쇠, 값, 초, 시작판)
        return 값
    return 한번만_스레드((열쇠, 시작판), 만들어담기, 기다림=15)
