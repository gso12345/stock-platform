"""전체 피드 — 정렬·시장·검색·팔로잉, 새 글이 있나 묻기. 공통 부분은 캐시에 두고 보는 사람마다 다른 것만 붙인다."""
import logging
from datetime import datetime, timedelta, timezone
from typing import Literal, Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import after_answer
from app.core.cache import cache
from app.core.deps import get_current_user
from app.db.database import SessionLocal, get_db, 읽기만, 읽기엔진
from app.models.community import StockPost, UserBlock, UserFollow

from .blocks import 내가막은칸
from .content import _SEARCH_Q_MAX
from .load import FEED_TTL, 같이보는목록, 글목록, 댓글수칸, 목록_들고있기
from .serialize import _개인화

log = logging.getLogger(__name__)
router = APIRouter()

#: '오늘 인기' 가 보는 시간. 시간이 흐르는 것만으로 목록이 달라지므로 캐시도 짧게 둔다
오늘 = timedelta(hours=24)
오늘인기_들고있기 = 300
#: 화면이 처음에 부르는 쪽의 크기 — 미리 만들어 두는 것도 이 크기다
첫쪽_크기 = 20


@router.get("/feed")
@읽기만
def get_feed(
    page:      int = Query(1, ge=1, le=100_000),
    limit:     int = Query(20, ge=1, le=50),
    sort:      Literal["latest", "likes", "hot"] = Query("latest"),
    market:    Optional[str] = Query(None),
    following: bool = Query(False),
    q:         Optional[str] = Query(None, max_length=_SEARCH_Q_MAX),
    db:        Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """sort — latest 최신, likes 좋아요 많은 순, hot 오늘 인기(하루 안에 쓴 글 중 좋아요·댓글이 많은 순)."""
    uid = current_user.id if current_user else None
    검색어 = (q or "").strip().lower()
    if market not in ("KR", "US", "ETF"):
        market = None          # 모르는 값은 전체로 — 그대로 두면 아래 캐시 이름이 보낸 글자마다 하나씩 생긴다

    # '팔로잉만 보기'는 사람마다 목록이 달라 캐시하지 않는다
    if following and uid:
        내가따르는 = select(UserFollow.following_id).where(UserFollow.follower_id == uid)
        글들, 전체 = 글목록(db, StockPost.user_id.in_(내가따르는), ~내가막은칸(uid, StockPost.user_id).correlate(StockPost),
                          *_조건(sort, market, 검색어), 차례=_차례(sort),
                          건너뛰기=(page - 1) * limit, 몇개=limit, uid=uid)
        return JSONResponse({"total": 전체, "page": page, "items": 글들})
    return JSONResponse(_개인화(db, uid, _공통피드(db, sort, market, page, limit, 검색어)))


def _공통피드(db: Session, sort: str, market: Optional[str], page: int, limit: int, 검색어: str = "",
            새로: bool = False) -> dict:
    """누가 보든 같은 부분. 사람마다 다른 것(좋아요·저장·투표)은 꺼낸 뒤 덧칠한다 — 그래서 캐시 하나를 모두가 쓴다."""
    def 만들기() -> dict:
        글들, 전체 = 글목록(db, *_조건(sort, market, 검색어), 차례=_차례(sort),
                          건너뛰기=(page - 1) * limit, 몇개=limit)
        return {"total": 전체, "page": page, "items": 글들}

    초 = 오늘인기_들고있기 if sort == "hot" and not 검색어 else 목록_들고있기(page, 검색어)
    # 검색어마다 칸이 따로 생기지만 검색어 길이를 이미 막아 뒀다
    return 같이보는목록(f"feed:{sort}:{market or 'ALL'}:{page}:{limit}:{검색어}", 만들기, 초, 새로)


def _조건(sort: str, market: Optional[str], 검색어: str) -> list:
    조건 = []
    if market:
        조건.append(StockPost.market == market)
    if 검색어:
        # LIKE 의 와일드카드를 검색어에 그대로 두면 "%" 한 글자로 전체가
        # 걸린다. 이스케이프하고 escape 문자를 명시한다 (DB 기본값이 다르다)
        패턴 = "%" + 검색어.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        조건.append(StockPost.search_text.like(패턴, escape="\\"))
    if sort == "hot":
        조건 += [StockPost.created_at >= datetime.now(timezone.utc) - 오늘, _반응수() > 0]
    return 조건


def _반응수():
    return func.coalesce(StockPost.like_count, 0) + 댓글수칸


def _차례(sort: str) -> tuple:
    최신 = (StockPost.created_at.desc(), StockPost.id.desc())
    if sort == "likes":
        return (StockPost.like_count.desc(), *최신)
    if sort == "hot":
        return (_반응수().desc(), *최신)
    return 최신


# ── 새 글이 있나 ──────────────────────────────────────────────
@router.get("/feed/latest")
@읽기만
def count_new_posts(
    after:  int = Query(..., ge=0),
    market: Optional[str] = Query(None),
    db:     Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """화면에 떠 있는 가장 새 글(after) 뒤로 몇 개가 더 올라왔나 — '새 글 보기' 버튼. 한 쪽을 넘으면 capped.

    최신순 첫 쪽(대개 캐시에 있다)에서 센다. 내가 쓴 글과 내가 막은 사람의 글은 빼고 센다."""
    if market not in ("KR", "US", "ETF"):
        market = None
    글들 = _공통피드(db, "latest", market, 1, 첫쪽_크기)["items"]
    새글 = [g for g in 글들 if g["id"] > after]
    if current_user and 새글:
        새글 = [g for g in 새글 if g["user_id"] != current_user.id]
        막은 = _그중막은(db, current_user.id, {g["user_id"] for g in 새글})
        새글 = [g for g in 새글 if g["user_id"] not in 막은]
    return JSONResponse({"count": len(새글), "capped": len(새글) >= 첫쪽_크기})


def _그중막은(db: Session, 나: int, 사람들: set[int]) -> set[int]:
    if not 사람들:
        return set()
    return {r[0] for r in db.query(UserBlock.blocked_id)
            .filter(UserBlock.blocker_id == 나, UserBlock.blocked_id.in_(사람들)).all()}


# ── 미리 만들어 두기 ──────────────────────────────────────────
def 첫쪽_데우기(새로: bool = False) -> None:
    """피드의 첫 쪽(최신순·전체)을 만들어 둔다 — 글이 바뀌어 캐시를 비운 뒤, 서버가 뜬 뒤, 캐시가 끝나기 전에.
    그다음 들어온 사람은 만들어진 것을 받는다."""
    db = SessionLocal(bind=읽기엔진)
    try:
        _공통피드(db, "latest", None, 1, 첫쪽_크기, 새로=새로)
    except Exception as e:
        log.info("피드 첫 쪽을 미리 못 만들었습니다: %s", type(e).__name__)
    finally:
        db.close()


def 첫쪽_챙기기() -> None:
    """첫 쪽이 없거나 2분 안에 끝나면 새로 만들게 맡긴다 — 1분마다(scheduler/periodic)."""
    열쇠 = f"feed:latest:ALL:1:{첫쪽_크기}:"
    나이 = cache.age(열쇠)
    if cache.get(열쇠) is None or 나이 is None or 나이 > FEED_TTL - 120:
        after_answer.뒤에서(첫쪽_데우기, True)
