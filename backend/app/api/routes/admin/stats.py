"""관리자 통계 — 회원·글 수, 인기 종목, 방문 추이, 가입 추이, 검색어, 화면 사용."""
import re
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.stock import PortfolioItem, WatchlistItem
from app.models.user import User

from ._common import require_admin

router = APIRouter()



@router.get("/stats")
def get_stats(db: Session = Depends(get_db), _: User = Depends(require_admin)):
    from app.core.activity import online_count, today_visitor_count, 오늘_방문_요약
    row = db.execute(text("""
        SELECT
            (SELECT COUNT(*) FROM users)                                           AS total_users,
            (SELECT COUNT(*) FROM users WHERE is_active = TRUE)                    AS active_users,
            (SELECT COUNT(*) FROM watchlist_items)                                 AS watchlist_cnt,
            (SELECT COUNT(*) FROM portfolios)                                      AS portfolio_cnt,
            (SELECT COUNT(*) FROM watchlist_folders)                               AS folder_cnt,
            (SELECT COUNT(*) FROM stock_posts    WHERE is_deleted IS NOT TRUE)     AS post_cnt,
            (SELECT COUNT(*) FROM stock_comments WHERE is_deleted IS NOT TRUE)     AS comment_cnt,
            (SELECT COUNT(*) FROM reports        WHERE status = 'pending')         AS pending_reports
    """)).fetchone()
    return {
        "total_users":       row[0] or 0,
        "active_users":      row[1] or 0,
        "watchlist_items":   row[2] or 0,
        "portfolio_items":   row[3] or 0,
        "watchlist_folders": row[4] or 0,
        "total_posts":       row[5] or 0,
        "total_comments":    row[6] or 0,
        "pending_reports":   row[7] or 0,
        "online_users":      online_count(),
        "today_visitors":    today_visitor_count(),
        # 로그인/비로그인을 갈라 준다. 예전에는 로그인한 사람만 세어서
        # 방문자의 대부분이 안 보였다 — 광고·제휴 심사에서 묻는 것도,
        # 무엇을 먼저 만들지 정하는 데 필요한 것도 이 숫자다.
        "visits":            오늘_방문_요약(),
    }


def _인기종목_키(symbol: str, market: str) -> tuple[str, str]:
    """같은 종목을 한 줄로 모으는 열쇠 (시장 묶음, 종목코드).

    국내는 '005930' 과 '005930.KS' 가 섞여 들어올 수 있어 접미사를 뗀다.
    해외 ETF 는 'US' 로도 'ETF' 로도 담기므로 국내가 아니면 한 묶음으로 본다."""
    코드 = (symbol or "").strip().upper()
    if (market or "").upper() == "KR":
        return "KR", re.sub(r"\.(KS|KQ)$", "", 코드)
    return "US", 코드


def _인기종목_집계(줄들, 개수: int = 10) -> list[dict]:
    """(종목코드, 시장, 이름, 계정) 줄들 → 그 종목을 가진 **계정 수** 가 많은 순.

    예전에는 보유 **줄** 수를 셌다. 한 사람이 포트폴리오 셋에 같은 종목을
    담으면 3명으로 셌고(화면은 'N명' 이라고 적는다), 이름까지 묶음 기준에
    넣어서 같은 종목이 이름이 다르게 저장돼 있으면 두 줄로 쪼개져 셌다."""
    from collections import Counter

    from app.core.trends import 종목명_찾기
    from app.services.listings.ticker_service import get_display_name

    모음: dict[tuple[str, str], dict] = {}
    for symbol, market, name, 계정 in 줄들:
        if 계정 is None or not (symbol or "").strip():
            continue
        열쇠 = _인기종목_키(symbol, market)
        항목 = 모음.setdefault(열쇠, {"계정": set(), "이름": Counter(), "시장": Counter()})
        항목["계정"].add(계정)
        if name:
            항목["이름"][name.strip()] += 1
        항목["시장"][market or 열쇠[0]] += 1

    순서 = sorted(모음.items(), key=lambda kv: (-len(kv[1]["계정"]), kv[0][1]))[:개수]
    결과 = []
    for (묶음, 코드), 항목 in 순서:
        이름 = 항목["이름"].most_common(1)[0][0] if 항목["이름"] else ""
        시장 = 항목["시장"].most_common(1)[0][0]
        결과.append({
            "symbol": 코드,
            # 해외 종목은 한글 이름(별칭 → 네이버) — 담을 때 적힌 이름은 영문일 수 있다
            "name":   get_display_name(코드, 시장, 이름 or 종목명_찾기(코드, 묶음) or 코드),
            "market": 시장,
            "count":  len(항목["계정"]),
        })
    return 결과


@router.get("/popular-stocks")
def get_popular_stocks(
    basis: str = "watchlist",
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    """인기 종목 TOP 10 — 그 종목을 담은 **계정 수** 순.

    basis: watchlist(관심종목) | portfolio(보유종목). 탈퇴한 계정은 세지
    않는다 — 기록은 보존하지만(탈퇴 정책) '지금 쓰는 사람' 은 아니다."""
    from app.models.stock import Watchlist
    if basis == "portfolio":
        줄들 = (
            db.query(PortfolioItem.symbol, PortfolioItem.market,
                     PortfolioItem.name, PortfolioItem.user_id)
            .join(User, User.id == PortfolioItem.user_id)
            .filter(User.withdrawn_at.is_(None))
            .distinct()
            .all()
        )
    else:
        # 관심종목은 관심목록(watchlists)을 거쳐 계정에 붙는다
        줄들 = (
            db.query(WatchlistItem.symbol, WatchlistItem.market,
                     WatchlistItem.name, Watchlist.user_id)
            .join(Watchlist, Watchlist.id == WatchlistItem.watchlist_id)
            .join(User, User.id == Watchlist.user_id)
            .filter(User.withdrawn_at.is_(None))
            .distinct()
            .all()
        )
    return _인기종목_집계(줄들)


@router.get("/visitor-trend")
def get_visitor_trend(_: User = Depends(require_admin)):
    """최근 30일 일별 방문자 수"""
    from app.core.activity import get_visitor_trend
    return get_visitor_trend(30)


@router.get("/signups")
def get_signups(db: Session = Depends(get_db), _: User = Depends(require_admin)):
    """최근 30일 일별 가입자 수"""
    cutoff = datetime.now(timezone.utc) - timedelta(days=29)
    users = db.query(User.created_at).filter(User.created_at >= cutoff).all()

    daily: dict[str, int] = defaultdict(int)
    for (created_at,) in users:
        if created_at:
            try:
                dt = created_at if created_at.tzinfo else created_at.replace(tzinfo=timezone.utc)
                daily[dt.strftime("%Y-%m-%d")] += 1
            except Exception:
                pass

    result = []
    for i in range(29, -1, -1):
        day = (datetime.now(timezone.utc) - timedelta(days=i)).strftime("%Y-%m-%d")
        result.append({"date": day, "count": daily.get(day, 0)})
    return result


# ── 트렌드 / 사용 통계 ──────────────────────────────────────────────────────────

@router.get("/search-trends")
def get_search_trends(_: User = Depends(require_admin)):
    """검색으로 찾은 종목 TOP 20 — DB(usage_counters)에 쌓여 배포·재시작 후에도 남는다"""
    from app.core.trends import get_search_trends as _trends
    return _trends(top_n=20)


@router.get("/usage-stats")
def get_usage_stats(_: User = Depends(require_admin)):
    """기능별 사용 통계 — DB(usage_counters)에 쌓여 배포·재시작 후에도 남는다"""
    from app.core.trends import get_usage_stats as _stats
    return _stats()
