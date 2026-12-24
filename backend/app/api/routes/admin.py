"""관리자 전용 API"""
import json
import re
import logging
import os
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Literal, Optional
from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from sqlalchemy.orm import Session, defer, selectinload
from sqlalchemy import text
from pydantic import BaseModel, Field
from app.core.config import settings
from app.core.deps import require_user
from app.db.database import get_db, engine
from app.models.user import User
from app.models.stock import WatchlistItem, PortfolioItem
from app.core.cache import cache

log = logging.getLogger(__name__)

# 프로세스가 시작된 시각 — 재시작이 잦은지 판단하는 데 쓴다
_STARTED_AT = time.time()
from slowapi import Limiter
from app.core.rate_limit_key import 제한열쇠
from fastapi import Request

router = APIRouter(prefix="/admin", tags=["관리자"])

"""관리자 API 에도 상한을 둔다.

인가로 이미 막혀 있지만, 잘못 짠 스크립트가 관리자 토큰으로 돌면
0.15 CPU 서버가 그대로 멈춘다. 사람이 손으로 누르는 속도보다는 넉넉하게,
자동 반복은 걸리도록 잡는다."""
# 열쇠 범위는 '길(함수)' 단위 — 기본(url)은 주소마다 따로 세어, 주소 속 값(종목·글 번호 등)만 바꾸면 제한이 새로 시작됐다(core/rate_limit_key 참고)
limiter = Limiter(key_func=제한열쇠, key_style="endpoint")


def require_admin(current_user: User = Depends(require_user)):
    if not current_user.is_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="관리자 권한이 필요합니다")
    return current_user


def 관리기록(db: Session, actor: User, action: str,
             target_type: str = "", target_id: str = "", detail: str = "") -> None:
    """관리자가 한 일을 남긴다.

    로그 파일에만 남기던 것을 DB 로 옮긴 이유 —
      · 예전 로그에는 '누가' 가 없었다. ADMIN_USERNAME 은 쉼표로 여러 명을
        받으므로 관리자가 둘 이상이면 누가 했는지 알 수 없었다.
      · Render 무료 플랜은 재시작이 잦아 로그가 곧 흘러간다.

    기록에 실패했다고 본 작업까지 막지는 않는다 — 글을 지웠는데 기록이
    안 남는 것보다, 기록 때문에 지우기가 실패하는 쪽이 더 곤란하다.
    다만 조용히 넘어가지는 않고 로그에는 남긴다."""
    from app.models.admin_log import AdminLog
    try:
        db.add(AdminLog(
            actor_id=actor.id,
            actor_name=actor.username or "",
            action=action,
            target_type=target_type,
            target_id=str(target_id)[:80],
            detail=detail[:2000],
        ))
        db.commit()
    except Exception as e:
        db.rollback()
        log.warning("관리 기록 실패 (%s): %s", action, type(e).__name__)
    # 로그에도 남긴다 — 이제는 누가 했는지 함께
    log.info("[관리] %s 가 %s %s %s %s", actor.username, action, target_type, target_id, detail[:120])



# ── 통계 ────────────────────────────────────────────────────────────────────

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


@router.get("/db-stats")
def get_db_stats(_: User = Depends(require_admin)):
    """PostgreSQL DB 용량 현황"""
    try:
        with engine.connect() as conn:
            size_row = conn.execute(text(
                "SELECT pg_database_size(current_database()), "
                "pg_size_pretty(pg_database_size(current_database()))"
            )).fetchone()

            table_rows = conn.execute(text("""
                SELECT
                    tablename,
                    pg_total_relation_size(quote_ident(tablename)) AS bytes,
                    pg_size_pretty(pg_total_relation_size(quote_ident(tablename))) AS pretty
                FROM pg_tables
                WHERE schemaname = 'public'
                ORDER BY pg_total_relation_size(quote_ident(tablename)) DESC
                LIMIT 8
            """)).fetchall()

        return {
            "total_bytes":  size_row[0],
            "total_pretty": size_row[1],
            "tables": [{"name": r[0], "bytes": r[1], "pretty": r[2]} for r in table_rows],
        }
    except Exception as e:
        raise HTTPException(500, f"DB 통계 조회 실패: {type(e).__name__}")


@router.get("/system")
def get_system(_: User = Depends(require_admin)):
    """시스템 상태"""
    from app.core.cache import cache

    db_ok = True
    db_latency_ms = 0
    try:
        import time
        t0 = time.perf_counter()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        db_latency_ms = round((time.perf_counter() - t0) * 1000, 1)
    except Exception:
        db_ok = False

    from app.core import security
    return {
        "db_ok":         db_ok,
        "db_latency_ms": db_latency_ms,
        "cache_size":    cache.size(),
        "server_time":   datetime.now(timezone.utc).isoformat(),
        # 서명 키 상태(새 칸 — 관리자 화면이 읽는다). 환경변수로 넣었나, 지금 서명에 쓰는 키가 어디서 왔나
        # ("env"|"db"|"derived"). derived 면 DATABASE_URL 을 아는 사람이 토큰을 위조할 수 있다
        "secret_key_from_env": settings.secret_key_from_env(),
        "jwt_key_source":      security.키_출처,
    }


def _news_status() -> dict:
    """뉴스 캐시는 압축돼 있어 한 번 읽을 때마다 압축을 푼다.
    같은 캐시를 세 번 읽으면 그만큼 헛일이라 한 번만 읽는다."""
    from app.core.cache import cache
    from app.services import news_service
    from app.services.market.market_extras import get_kr_rates
    kr = cache.get_stale("news:kr") or []
    us = cache.get_stale("news:us") or []
    쉬는곳 = sorted(이름 for 이름, _ in news_service.KR_FEEDS + news_service.US_FEEDS
                    if news_service._쉬는가(이름))
    return {
        "kr_feeds":   len(news_service.KR_FEEDS),
        "us_feeds":   len(news_service.US_FEEDS),
        #: 0 이면 매 회차 살아 있는 곳을 전부 가져온다
        "batch":      news_service._FEED_BATCH,
        "kr_cached":  len(kr),
        "us_cached":  len(us),
        "kr_sources": sorted({a.get("source") for a in kr if a.get("source")}),
        # 계속 실패해서 뒤로 물린 곳. '지금 실패 중' 과 갈라 보여 줘야
        # 관리자가 '서버가 매 회차 여기에 시간을 쓰고 있다' 고 오해하지 않는다
        "resting":    쉬는곳,
        "rest_after": news_service._쉼_기준,
        "probe":      news_service._되살림_칸,
        # 금리·지수도 같은 방식으로 쉬는 곳을 둔다. 여기 안 보이면
        # '왜 콜금리가 화면에 없나' 를 서버 로그로 뒤져야 했다.
        "rate_resting":  _쉬는금리(get_kr_rates()),
        "index_resting": _쉬는지수(),
    }


def _쉬는금리(지금값: "list | None" = None) -> list:
    """아직 화면에 못 올린 금리.

    이름 그대로여야 한다. 처음에는 '쉬는 후보 코드' 만 보고 이름을
    넣었는데, 그래서 **이미 나가고 있는 금리가 '아직 못 받은' 칸에도
    같이 떴다.** 콜금리·회사채·CD·국고채 3년이 위아래 양쪽에 있었다 —
    화면이 스스로 모순되는 말을 한 셈이다.

    원인은 이렇다. 콜금리는 네이버 모바일 API 후보(CALL·CALLRATE…)가
    전부 쉬고 있지만, 시장지표(HTML) 경로에서는 멀쩡히 받아 온다.
    후보만 보면 '못 받았다' 가 되고, 결과를 보면 '받았다' 가 된다.

    그래서 지금 실제로 나가는 목록을 먼저 빼고 센다."""
    try:
        from app.services.market import market_extras as me
        나가는것 = {x.get("name") for x in (지금값 or [])}
        쉬는코드 = set(me.금리쉼표.쉬는것들()) | set(me.지표쉼표.쉬는것들())
        못찾은것 = [이름 for 이름, _, 코드들 in me._네이버_금리후보
                    if all(f"rate:{c}" in 쉬는코드 for c in 코드들)]
        못찾은것 += [이름 for 이름, 코드 in me._시장지표_금리
                     if f"지표:{코드}" in 쉬는코드]
        return sorted(set(못찾은것) - 나가는것)
    except Exception:
        return []


@router.get("/rates-diagnosis")
def get_rates_diagnosis(_: User = Depends(require_admin)):
    """국내 금리를 원천별로 뭘 해 봤고 뭐가 돌아왔는지.

    "콜금리 회사채 안뜸" 을 두 번 들었는데, 두 번 다 원인을 화면에서
    확인할 방법이 없었다. 작업 환경에서는 네이버·KRX·ECOS 가 전부
    막혀 있어 코드를 고쳐도 맞는지 알 수가 없고, 배포한 뒤에도 '안
    나온다' 만 보일 뿐 왜 안 나오는지는 안 보였다.

    이 화면을 보면 다음 한 번에 고칠 수 있다 —
      · '실패(...)' 면 그 원천에 서버가 못 닿는 것이다
      · '빈손' 이면 닿기는 하는데 그 항목을 안 주는 것이다(코드가 틀렸다)
      · ECOS 가 계속 빈손이면 BOK_API_KEY 를 봐야 한다. 기본값 'sample'
        은 대부분의 통계가 막혀 있다 — ecos.bok.or.kr 에서 무료로 받는다.
    """
    from app.services.market.market_extras import 금리진단, get_kr_rates
    from app.core.config import settings as _s
    지금값 = get_kr_rates()
    키 = getattr(_s, "BOK_API_KEY", "sample") or "sample"
    return {
        "원천별": 금리진단(),
        "지금_나가는_것": [x.get("name") for x in 지금값],
        "쉬는_후보": _쉬는금리(지금값),
        "bok_api_key": "기본값 sample (대부분 통계 막힘)" if 키 == "sample" else "설정됨",
    }


@router.get("/errors")
def get_errors(개수: int = Query(default=50, ge=1, le=200),
               _: User = Depends(require_admin)):
    """최근에 터진 오류.

    지금까지 서버가 터지면 로그에만 찍혔다. Render 무료 플랜은 재시작이
    잦아 로그가 곧 흘러가고, 그래서 문제를 전부 사용자 제보로 알았다 —
    엔비디아가 순위에서 사라진 것도, 콜금리가 안 뜨는 것도.
    사용자가 제보자 역할을 하지 않아도 되게 하는 것이 목적이다."""
    from app.core import errors
    return {"요약": errors.요약(), "목록": errors.목록(개수)}


@router.delete("/errors")
def clear_errors(_: User = Depends(require_admin)):
    """다 보고 나서 비운다. 고친 뒤 다시 터지는지 보려면 한 번 비워야
    '새로 터진 것' 과 '아까 것' 을 가를 수 있다."""
    from app.core import errors
    errors.비우기()
    return {"ok": True}


def _쉬는지수() -> list:
    try:
        from app.services.market import price_fetcher as pf
        return pf.지수쉼표.쉬는것들()
    except Exception:
        return []


@router.get("/runtime")
def get_runtime(_: User = Depends(require_admin)):
    """서버 자원과 백그라운드 작업 상태.

    이 화면이 없어서, 메모리 한도 초과나 백그라운드 루프 중단 같은 문제를
    Render 알림 메일이나 사용자 제보로 뒤늦게 알았다. 지금 무엇이 돌고 있고
    자원을 얼마나 쓰는지 한 화면에서 보이게 한다."""
    from app.core.cache import cache
    from app.core import memory, cpu, activity, health, libmem
    from app.services import scheduler, news_service
    from app.services.market import watched, market_hours
    from app.services.listings import ticker_service

    used_mb = memory.rss_mb()
    limit_mb = memory.MEMORY_LIMIT_MB
    cache_stats = cache.stats()

    tasks = []
    for t in scheduler._tasks:
        err = None
        if t.done() and not t.cancelled():
            e = t.exception()
            err = f"{type(e).__name__}: {e}" if e else None
        tasks.append({
            "name":    t.get_name(),
            "running": not t.done(),
            "error":   err,
        })
    # 떠 있어야 하는데 목록에 없는 루프도 드러낸다
    expected = {"startup-prefetch", "periodic-refresh", "watched-prices"}
    for name in sorted(expected - {t["name"] for t in tasks}):
        tasks.append({"name": name, "running": False, "error": "시작되지 않음"})

    idle_sec = activity.seconds_since_last_request()
    from app.api.websocket.price_stream import _ws_connections, MAX_WS_PER_IP
    kr, us = market_hours.kr_session(), market_hours.us_session()
    watched_stats = watched.stats()

    return {
        "memory": {
            "used_mb":   round(used_mb, 1) if used_mb else None,
            "limit_mb":  limit_mb,
            "percent":   round(used_mb / limit_mb * 100) if used_mb else None,
            "cache_mb":  cache_stats["mb"],
            "cache_limit_mb": cache_stats["limit_mb"],
            "cache_items":    cache_stats["items"],
            "cache_packed":   cache_stats["packed"],
            # 만료된 값 보관분. 예전에는 이 몫이 보고에서 빠져 있어,
            # 화면에 10MB 로 보이는 동안 실제로는 수백 MB 였다.
            "cache_fresh_mb": cache_stats["fresh_mb"],
            "cache_stale_mb": cache_stats["stale_mb"],
            "cache_stale_items": cache_stats["stale_items"],
        },
        "cpu": {
            "quota":        round(cpu.cpu_quota(), 2),
            "reported":     os.cpu_count(),
            "news_workers": news_service._FEED_WORKERS,
        },
        "tasks": tasks,
        "market": {
            "kr": kr, "us": us,
            "kr_label": market_hours.session_label("KR"),
            "us_label": market_hours.session_label("US"),
            "price_interval_sec": market_hours.refresh_interval(
                [kr, us], symbol_count=sum(1 for _, m in watched.snapshot() if m == "KR")
            ),
        },
        "watched": watched_stats,
        "idle": {
            "seconds":   round(idle_sec),
            "paused":    idle_sec > scheduler.IDLE_PAUSE_SEC,
            "pause_after_sec": scheduler.IDLE_PAUSE_SEC,
        },
        "news": _news_status(),
        "heavy_prefetch": scheduler.HEAVY_PREFETCH,
        # 최근 성공/실패 이력 — '언제 마지막으로 성공했는지'가 없어서
        # 문제를 찾는 데 매번 오래 걸렸다
        "health": health.snapshot(),
        # '나머지 411MB' 한 줄로 뭉쳐 있던 것을 쪼갠다 —
        # 어떤 라이브러리가 얼마를 쓰는지, 어떤 데이터가 몇 건 올라와 있는지
        # '파이썬 자체·기타'가 무엇인지 커널에게 직접 물어본다.
        # 코드(공유)와 데이터(전용)를 나누면 줄일 수 있는 부분이 드러난다
        "proc": memory.proc_breakdown(),
        "objects": memory.object_stats(),
        "mem_trend": memory.trend(),
        # 무엇이 늘고 있는지 (MEM_TRACE=1 일 때만)
        "alloc_growth": memory.alloc_growth(),
        # 파이썬이 못 보는 영역 — C 라이브러리가 들고 있는 메모리
        "native": memory.native_breakdown(),
        "last_trim": memory.last_trim(),
        "libraries": libmem.report(),
        "data_stores": memory.data_stores(),
        # 종목 목록이 어디서 왔는지. 세 단계 폴백이 전부 조용히 실패해
        # 내장 115개로 서비스하던 것을 아무도 몰랐던 적이 있다
        "kr_tickers": ticker_service.kr_status(),
        # 미국도 같은 이유다. 코드에 적어둔 128개로 도는 동안 화면에는
        # 아무 표시가 없었고, 사용자가 '미국 모든 종목이 조회 가능하면
        # 좋겠어'라고 말하고서야 알았다
        "us_tickers": ticker_service.us_status(),
        "cache_breakdown": cache.by_prefix()[:10],
        "websocket": {
            "connections": sum(_ws_connections.values()),
            "limit_per_ip": MAX_WS_PER_IP,
        },
        "uptime_sec": round(time.time() - _STARTED_AT),
        "server_time": datetime.now(timezone.utc).isoformat(),
    }


@router.post("/cache/clear")
@limiter.limit("30/minute")
def clear_cache(request: Request, db: Session = Depends(get_db), current: User = Depends(require_admin)):
    """인메모리 캐시 전체 초기화"""
    from app.core.cache import cache
    size_before = cache.size()
    cache.clear()
    관리기록(db, current, "cache.clear", "cache", "*", f"{size_before}건 삭제")
    return {"cleared": size_before}


@router.get("/cache")
def list_cache(prefix: str = "", _: User = Depends(require_admin)):
    """인메모리 캐시 키 전체 목록 (prefix로 필터링 가능)"""
    from app.core.cache import cache
    items = cache.keys_with_ttl()
    if prefix:
        items = [i for i in items if i["key"].startswith(prefix)]
    return {"count": len(items), "items": items}


@router.delete("/cache/{key:path}")
@limiter.limit("60/minute")
def delete_cache_key(request: Request, key: str, db: Session = Depends(get_db), current: User = Depends(require_admin)):
    """특정 캐시 키 삭제"""
    from app.core.cache import cache
    cache.delete(key)
    관리기록(db, current, "cache.delete", "cache", key)
    return {"deleted": key}


@router.delete("/cache")
@limiter.limit("30/minute")
def delete_cache_prefix(request: Request, prefix: str, db: Session = Depends(get_db), current: User = Depends(require_admin)):
    """prefix로 시작하는 캐시 키 일괄 삭제"""
    from app.core.cache import cache
    count = cache.delete_pattern(prefix)
    관리기록(db, current, "cache.delete_prefix", "cache", prefix, f"{count}건")
    return {"deleted_count": count, "prefix": prefix}


# ── SEC 연락 이메일 ──────────────────────────────────────────────────────────
"""SEC 는 자료를 받아 가는 앱에 '이름 + 연락받을 이메일' 을 요구한다. 없으면 투자 대가 메뉴(13F)와 미국 종목
재무(frames)가 통째로 막힌다. Render 환경변수(SEC_USER_AGENT)로만 넣을 수 있었는데, 관리자가 Render 대시보드를
찾아 들어가기 어려웠다(사용자: "다른 방법 없어") — 여기서 넣는다. 저장소가 공개라 코드에는 못 넣는다.
이메일은 DB 에만 두고, 화면에는 가려서만 보인다."""


class SEC연락처요청(BaseModel):
    email: str = Field(..., max_length=200)


def _가린이메일(이메일: str) -> str:
    """name@gmail.com → na••@gmail.com — 관리자 화면을 남이 같이 볼 수도 있다"""
    이름, _, 도메인 = 이메일.partition("@")
    보일 = 이름[:2] if len(이름) > 3 else 이름[:1]
    return f"{보일}{'•' * max(2, min(6, len(이름) - len(보일)))}@{도메인}"


def _sec연락처_상태() -> dict:
    from app.services.fundamentals import sec_frames
    from app.services.market import gurus
    환경 = (getattr(settings, "SEC_USER_AGENT", "") or "").strip()
    저장 = sec_frames.저장된_연락처(새로=True)
    try:
        대가 = gurus.받기상태()
    except Exception as e:
        log.warning("투자 대가 상태 읽기 실패: %s", type(e).__name__)
        대가 = None
    return {"source": "env" if 환경 else ("admin" if 저장 else "none"),
            "masked": _가린이메일(저장) if 저장 else None,
            "gurus": 대가, "frames_error": sec_frames.마지막_실패[0] or ""}


def _sec_다시받기() -> None:
    """실패해서 쉬던 SEC 일들을 풀고 바로 다시 받게 한다"""
    from app.services.market import gurus
    from app.services.screening import service as screening
    for 이름, 일 in (("투자 대가", gurus.다시_받게), ("미국 재무", lambda: screening.원천_다시("us_sec"))):
        try:
            일()
        except Exception as e:
            log.warning("SEC 다시 받기(%s) 실패: %s", 이름, type(e).__name__)


@router.get("/sec-contact")
def get_sec_contact(_: User = Depends(require_admin)):
    return _sec연락처_상태()


@router.put("/sec-contact")
@limiter.limit("10/minute")
def put_sec_contact(request: Request, body: SEC연락처요청, db: Session = Depends(get_db),
                    current: User = Depends(require_admin)):
    """이메일을 SEC 에 한 번 시험해 보고 저장한다. SEC 가 그 주소를 막으면 저장하지 않는다"""
    from app.services.fundamentals import sec_frames
    try:
        이메일 = sec_frames.연락처_고르기(body.email)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    받음, 까닭 = sec_frames.연락처_시험(sec_frames.머리글(이메일))
    if 받음 is False:
        raise HTTPException(status_code=400, detail=f"SEC 가 이 이메일을 받아 주지 않았어요 — 다른 이메일로 해 주세요 ({까닭})")
    sec_frames.연락처_바꾸기(db, 이메일)
    관리기록(db, current, "sec.contact", "setting", "sec_contact", _가린이메일(이메일))
    _sec_다시받기()
    return {**_sec연락처_상태(), "checked": 받음, "check_reason": 까닭}


@router.delete("/sec-contact")
@limiter.limit("10/minute")
def delete_sec_contact(request: Request, db: Session = Depends(get_db), current: User = Depends(require_admin)):
    from app.services.fundamentals import sec_frames
    sec_frames.연락처_바꾸기(db, "")
    관리기록(db, current, "sec.contact_clear", "setting", "sec_contact")
    return _sec연락처_상태()


# ── 유저 관리 ────────────────────────────────────────────────────────────────

@router.get("/users")
def get_users(
    status: str = Query(default="all", pattern="^(all|active|inactive|admin)$"),
    page:   int = Query(1, ge=1, le=100_000),
    limit:  int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    q = db.query(User).order_by(User.id.desc())
    if status == "active":
        q = q.filter(User.is_active == True)
    elif status == "inactive":
        q = q.filter(User.is_active == False)
    elif status == "admin":
        # 관리자만 — 모르는 관리자가 있는지 한눈에 본다
        q = q.filter(User.is_admin == True)  # noqa: E712
    total = q.count()
    users = q.offset((page - 1) * limit).limit(limit).all()
    return {
        "total": total,
        "items": [
            {
                "id":                  u.id,
                "username":            u.username,
                "email":               u.email,
                "is_active":           u.is_active,
                #: 탈퇴한 때 — 정지(관리자가 닫음)와 탈퇴(본인이 닫음)를 가른다
                "withdrawn_at":        u.withdrawn_at.isoformat() if u.withdrawn_at else None,
                "is_admin":            u.is_admin,
                "is_community_banned": bool(getattr(u, "is_community_banned", False)),
                "created_at":          str(u.created_at) if u.created_at else None,
            }
            for u in users
        ]
    }


@router.patch("/users/{user_id}/active")
@limiter.limit("30/minute")
def toggle_active(request: Request, user_id: int, db: Session = Depends(get_db), current: User = Depends(require_admin)):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="사용자를 찾을 수 없습니다")
    if user.id == current.id:
        raise HTTPException(status_code=400, detail="자신의 계정은 변경할 수 없습니다")
    # 동료 관리자를 정지시킬 수 있으면 서로 잠글 수 있다
    if user.is_admin:
        raise HTTPException(status_code=400, detail="관리자 계정은 변경할 수 없습니다")
    user.is_active = not user.is_active
    db.commit()
    관리기록(db, current, "user.active", "user", user.id,
             f"{user.username} → {'활성' if user.is_active else '정지'}")
    return {"id": user.id, "is_active": user.is_active}


@router.patch("/users/{user_id}/community-ban")
@limiter.limit("30/minute")
def toggle_community_ban(request: Request, user_id: int, db: Session = Depends(get_db), current: User = Depends(require_admin)):
    """커뮤니티 차단/해제 — 로그인 자체는 유지, 커뮤니티 쓰기만 차단"""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="사용자를 찾을 수 없습니다")
    if user.id == current.id:
        raise HTTPException(status_code=400, detail="자신의 계정은 변경할 수 없습니다")
    if user.is_admin:
        raise HTTPException(status_code=400, detail="관리자 계정은 변경할 수 없습니다")
    current_val = bool(getattr(user, "is_community_banned", False))
    user.is_community_banned = not current_val
    db.commit()
    관리기록(db, current, "user.community_ban", "user", user.id,
             f"{user.username} → {'차단' if user.is_community_banned else '해제'}")
    return {"id": user.id, "is_community_banned": user.is_community_banned}


@router.delete("/users/{user_id}/admin")
@limiter.limit("10/minute")
def revoke_admin(request: Request, user_id: int, db: Session = Depends(get_db), current: User = Depends(require_admin)):
    """관리자 권한 내리기.

    권한은 환경변수 ADMIN_USERNAME 에 적힌 아이디가 로그인할 때 켜지고, 거기서 이름을 빼도 DB 에 남는다 — 그 남은
    것을 여기서 내린다. 서버 주인(환경변수를 고칠 수 있는 사람)이 정한 관리자끼리 서로 밀어내지 못하게:
      · 지금 ADMIN_USERNAME 에 적힌 관리자만 내릴 수 있다
      · ADMIN_USERNAME 에 적힌 사람은 못 내린다 — 거기서 먼저 뺀다(안 빼면 다시 로그인할 때 도로 켜진다)"""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="사용자를 찾을 수 없습니다")
    if not user.is_admin:
        raise HTTPException(status_code=400, detail="관리자가 아닙니다")
    if user.id == current.id:
        raise HTTPException(status_code=400, detail="자신의 권한은 내릴 수 없습니다")
    정한관리자 = settings.관리자_아이디들()
    if current.username not in 정한관리자:
        raise HTTPException(status_code=403, detail="서버 설정(ADMIN_USERNAME)에 적힌 관리자만 할 수 있습니다")
    if user.username in 정한관리자:
        raise HTTPException(status_code=400, detail="서버 설정(ADMIN_USERNAME)에서 이 아이디를 먼저 빼 주세요")
    user.is_admin = False
    db.commit()
    관리기록(db, current, "user.admin_off", "user", user.id, f"{user.username} → 관리자 권한 내림")
    return {"id": user.id, "is_admin": False}


@router.delete("/users/{user_id}")
@limiter.limit("10/minute")
def delete_user(request: Request, user_id: int, db: Session = Depends(get_db), current: User = Depends(require_admin)):
    """계정 삭제.

    예전에는 db.delete(user) 한 줄이었다. 그런데 users.id 를 참조하는 표가
    열 개가 넘는데(글·댓글·좋아요·팔로우·투표·프로필·신고·알림·관심종목·
    포트폴리오) User 쪽에는 cascade 선언이 없다. 프로덕션(PostgreSQL)에서는
    외래키 위반으로 500 이 나고, SQLite 에서는 주인 없는 행이 남는다.
    화면에 이 버튼이 없어서 아무도 안 밟았을 뿐이다.

    사람이 남긴 글까지 통째로 지우는 것은 되돌릴 수 없는 일이라, 기본은
    '비활성화' 를 권한다(계정 정지). 그래도 지워야 할 때가 있으므로
    (탈퇴 요청·스팸 계정) 딸린 것을 순서대로 정리하고 지운다.
    """
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="사용자를 찾을 수 없습니다")
    if user.id == current.id:
        raise HTTPException(status_code=400, detail="자신의 계정은 삭제할 수 없습니다")
    # 동료 관리자를 지울 수 있으면 한 사람이 나머지를 다 밀어낼 수 있다
    if user.is_admin:
        raise HTTPException(status_code=400, detail="관리자 계정은 삭제할 수 없습니다. 먼저 권한을 내려 주세요")

    이름 = user.username
    try:
        # 순서·범위는 한 곳(services/account_delete)에서만 정한다 —
        # 본인 탈퇴도 같은 함수를 쓴다
        from app.services.account_delete import 회원지우기
        지운수 = 회원지우기(db, user)
        db.commit()
    except Exception as e:
        db.rollback()
        log.error("계정 삭제 실패 user_id=%s: %s: %s", user_id, type(e).__name__, e)
        raise HTTPException(status_code=500, detail="삭제하지 못했습니다. 계정 정지를 대신 사용해 주세요")

    관리기록(db, current, "user.delete", "user", user_id,
             f"{이름} · 함께 지운 것 {지운수}")
    return {"message": "삭제 완료", "deleted": 지운수}


@router.get("/users/{user_id}/detail")
def get_user_detail(user_id: int, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    """유저 상세 정보 (통계 + 최근 게시글)"""
    from app.models.community import StockPost
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(404, "사용자를 찾을 수 없습니다")
    row = db.execute(text("""
        SELECT
            (SELECT COUNT(*) FROM stock_posts    WHERE user_id = :uid AND is_deleted IS NOT TRUE) AS post_cnt,
            (SELECT COUNT(*) FROM stock_comments WHERE user_id = :uid AND is_deleted IS NOT TRUE) AS comment_cnt,
            (SELECT COUNT(*) FROM reports        WHERE reporter_id = :uid)                        AS report_sent,
            (SELECT COUNT(*) FROM user_follows   WHERE follower_id  = :uid)                      AS following_cnt,
            (SELECT COUNT(*) FROM user_follows   WHERE following_id = :uid)                      AS follower_cnt
    """), {"uid": user_id}).fetchone()
    recent_posts = (
        db.query(StockPost)
        .filter(StockPost.user_id == user_id, StockPost.is_deleted.isnot(True))
        .order_by(StockPost.created_at.desc())
        .limit(5)
        .all()
    )
    posts_list = []
    for p in recent_posts:
        try:
            cd = json.loads(p.content)
            title = (cd.get("title") or cd.get("body") or "")[:100]
        except Exception:
            title = str(p.content)[:100]
        posts_list.append({
            "id": p.id, "symbol": p.symbol, "market": p.market,
            "title": title, "created_at": p.created_at.isoformat() if p.created_at else None,
        })
    return {
        "id":                  user.id,
        "username":            user.username,
        "email":               user.email,
        "is_active":           user.is_active,
        "withdrawn_at":        user.withdrawn_at.isoformat() if user.withdrawn_at else None,
        "is_admin":            user.is_admin,
        "is_community_banned": bool(getattr(user, "is_community_banned", False)),
        "created_at":          str(user.created_at) if user.created_at else None,
        "post_count":          row[0] or 0,
        "comment_count":       row[1] or 0,
        "report_sent_count":   row[2] or 0,
        "following_count":     row[3] or 0,
        "follower_count":      row[4] or 0,
        "recent_posts":        posts_list,
    }


@router.get("/users/{user_id}/items")
def get_user_items(
    user_id: int,
    kind: Literal["posts", "comments", "reports", "followers", "following"] = Query(...),
    limit:  int = Query(30, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    """유저 상세의 숫자를 눌렀을 때 나오는 실제 내용.

    예전에는 '게시글 12 · 댓글 30 · 신고 보냄 3' 처럼 숫자만 있었다. 그런데
    관리자가 이 화면을 여는 이유는 대개 '이 사람이 무슨 글을 썼길래' 를
    확인하려는 것이라, 숫자만 봐서는 다음 행동을 정할 수 없었다.

    삭제·블라인드된 것도 보여 준다 — 관리자에게는 그게 오히려 봐야 할
    대상이다. 대신 상태를 함께 준다.
    """
    if not db.query(User.id).filter(User.id == user_id).first():
        raise HTTPException(404, "사용자를 찾을 수 없습니다")

    def _제목(내용: str) -> str:
        """글 본문은 JSON 으로 저장돼 있다(제목·본문·이미지)."""
        try:
            cd = json.loads(내용)
            return (cd.get("title") or cd.get("body") or "")[:120]
        except Exception:
            return str(내용)[:120]

    if kind == "posts":
        총 = db.execute(text("SELECT COUNT(*) FROM stock_posts WHERE user_id = :u"),
                        {"u": user_id}).scalar() or 0
        rows = db.execute(text("""
            SELECT id, symbol, market, content, is_deleted, is_blinded,
                   like_count, comment_count, created_at
            FROM stock_posts WHERE user_id = :u
            ORDER BY created_at DESC LIMIT :l OFFSET :o
        """), {"u": user_id, "l": limit, "o": offset}).mappings().all()
        items = [{
            "id": r["id"], "symbol": r["symbol"], "market": r["market"],
            "text": _제목(r["content"]),
            "deleted": bool(r["is_deleted"]), "blinded": bool(r["is_blinded"]),
            "likes": r["like_count"] or 0, "comments": r["comment_count"] or 0,
            "created_at": str(r["created_at"]) if r["created_at"] else None,
        } for r in rows]

    elif kind == "comments":
        총 = db.execute(text("SELECT COUNT(*) FROM stock_comments WHERE user_id = :u"),
                        {"u": user_id}).scalar() or 0
        rows = db.execute(text("""
            SELECT c.id, c.post_id, c.content, c.is_deleted, c.is_blinded,
                   c.like_count, c.created_at, p.symbol, p.market
            FROM stock_comments c
            LEFT JOIN stock_posts p ON p.id = c.post_id
            WHERE c.user_id = :u
            ORDER BY c.created_at DESC LIMIT :l OFFSET :o
        """), {"u": user_id, "l": limit, "o": offset}).mappings().all()
        items = [{
            "id": r["id"], "post_id": r["post_id"],
            "symbol": r["symbol"], "market": r["market"],
            "text": str(r["content"] or "")[:120],
            "deleted": bool(r["is_deleted"]), "blinded": bool(r["is_blinded"]),
            "likes": r["like_count"] or 0,
            "created_at": str(r["created_at"]) if r["created_at"] else None,
        } for r in rows]

    elif kind == "reports":
        총 = db.execute(text("SELECT COUNT(*) FROM reports WHERE reporter_id = :u"),
                        {"u": user_id}).scalar() or 0
        rows = db.execute(text("""
            SELECT id, post_id, comment_id, reason, status, created_at
            FROM reports WHERE reporter_id = :u
            ORDER BY created_at DESC LIMIT :l OFFSET :o
        """), {"u": user_id, "l": limit, "o": offset}).mappings().all()
        items = [{
            "id": r["id"], "post_id": r["post_id"], "comment_id": r["comment_id"],
            "text": r["reason"] or "", "status": r["status"] or "pending",
            "created_at": str(r["created_at"]) if r["created_at"] else None,
        } for r in rows]

    else:
        # 팔로워는 나를 따르는 사람, 팔로잉은 내가 따르는 사람
        내칸, 상대칸 = (("following_id", "follower_id") if kind == "followers"
                        else ("follower_id", "following_id"))
        총 = db.execute(text(f"SELECT COUNT(*) FROM user_follows WHERE {내칸} = :u"),
                        {"u": user_id}).scalar() or 0
        rows = db.execute(text(f"""
            SELECT f.{상대칸} AS uid, u.username, u.is_active, u.created_at
            FROM user_follows f
            LEFT JOIN users u ON u.id = f.{상대칸}
            WHERE f.{내칸} = :u
            ORDER BY f.created_at DESC LIMIT :l OFFSET :o
        """), {"u": user_id, "l": limit, "o": offset}).mappings().all()
        items = [{
            "id": r["uid"], "username": r["username"] or f"(탈퇴 {r['uid']})",
            "is_active": bool(r["is_active"]) if r["is_active"] is not None else None,
            "created_at": str(r["created_at"]) if r["created_at"] else None,
        } for r in rows]

    return {"kind": kind, "total": 총, "items": items}


@router.get("/community/posts/{post_id}/likes")
def admin_post_likes(
    post_id: int,
    limit:  int = Query(100, ge=1, le=300),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    """이 글에 좋아요를 누른 사람들.

    화면에는 개수만 있었다. 그런데 좋아요가 갑자기 몰리면 관리자가 보고
    싶은 것은 '몇 개' 가 아니라 '누가' 다 — 같은 사람이 여러 계정으로
    누르는지, 서로 밀어 주는 무리가 있는지는 이름을 봐야 알 수 있다.

    관리자 전용이다. 일반 사용자에게는 이 목록을 주지 않는다 —
    누가 눌렀는지는 그 사람의 활동 기록이고, 공개할 이유가 없다.
    """
    총 = db.execute(text("SELECT COUNT(*) FROM stock_post_likes WHERE post_id = :p"),
                    {"p": post_id}).scalar() or 0
    rows = db.execute(text("""
        SELECT l.user_id, u.username, u.is_active, u.is_admin
        FROM stock_post_likes l
        LEFT JOIN users u ON u.id = l.user_id
        WHERE l.post_id = :p
        ORDER BY l.id DESC LIMIT :l OFFSET :o
    """), {"p": post_id, "l": limit, "o": offset}).mappings().all()
    return {
        "total": 총,
        "items": [{
            "id": r["user_id"],
            # 탈퇴한 사람도 좋아요 행은 남는다 — 빈 줄이 되지 않게 표시한다
            "username": r["username"] or f"(탈퇴 {r['user_id']})",
            "is_active": bool(r["is_active"]) if r["is_active"] is not None else None,
            "is_admin": bool(r["is_admin"]) if r["is_admin"] is not None else False,
        } for r in rows],
    }


# ── 커뮤니티 관리 ────────────────────────────────────────────────────────────

@router.get("/community/posts")
def admin_list_posts(
    page:   int           = Query(1, ge=1, le=100_000),
    limit:  int           = Query(20, ge=1, le=50),
    market: Optional[str] = Query(None),
    db:     Session       = Depends(get_db),
    _:      User          = Depends(require_admin),
):
    from app.models.community import StockPost
    q = db.query(StockPost).filter(StockPost.is_deleted.isnot(True))
    if market and market in ("KR", "US", "ETF"):
        q = q.filter(StockPost.market == market)
    total = q.count()
    posts = (
        q.options(
            defer(StockPost.comment_count),
            defer(StockPost.updated_at),
            selectinload(StockPost.user),
        )
        .order_by(StockPost.created_at.desc())
        .offset((page - 1) * limit)
        .limit(limit)
        .all()
    )
    result = []
    for p in posts:
        try:
            cd = json.loads(p.content)
            title = cd.get("title", "")[:200]
            body  = cd.get("body",  "")[:200]
        except Exception:
            title = ""
            body  = str(p.content)[:200]
        result.append({
            "id":         p.id,
            "symbol":     p.symbol,
            "market":     p.market,
            "user_id":    p.user_id,
            "username":   p.user.username if p.user else "—",
            "title":      title,
            "body":       body,
            "like_count": getattr(p, "like_count", 0) or 0,
            "is_blinded": bool(getattr(p, "is_blinded", False)),
            "created_at": p.created_at.isoformat(),
        })
    return {"total": total, "items": result}


@router.delete("/community/posts/{post_id}", status_code=204)
@limiter.limit("60/minute")
def admin_delete_post(
    request: Request,
    post_id: int     = Path(...),
    db:      Session = Depends(get_db),
    current: User    = Depends(require_admin),
):
    from app.models.community import StockPost
    post = (
        db.query(StockPost)
        .filter(StockPost.id == post_id)
        .options(defer(StockPost.comment_count), defer(StockPost.updated_at))
        .first()
    )
    if not post:
        raise HTTPException(404, "게시글을 찾을 수 없습니다")
    db.execute(text("DELETE FROM stock_post_poll_votes WHERE post_id = :pid"), {"pid": post_id})
    db.delete(post)
    db.commit()
    관리기록(db, current, "post.delete", "post", post_id)


@router.patch("/community/posts/{post_id}/blind")
def admin_blind_post(
    post_id: int     = Path(...),
    db:      Session = Depends(get_db),
    current: User    = Depends(require_admin),
):
    from app.models.community import StockPost
    post = db.query(StockPost).filter(StockPost.id == post_id).first()
    if not post:
        raise HTTPException(404, "게시글을 찾을 수 없습니다")
    post.is_blinded = True
    db.commit()
    관리기록(db, current, "post.blind", "post", post_id)
    return {"id": post_id, "is_blinded": True}


@router.patch("/community/posts/{post_id}/unblind")
def admin_unblind_post(
    post_id: int     = Path(...),
    db:      Session = Depends(get_db),
    current: User    = Depends(require_admin),
):
    from app.models.community import StockPost
    post = db.query(StockPost).filter(StockPost.id == post_id).first()
    if not post:
        raise HTTPException(404, "게시글을 찾을 수 없습니다")
    post.is_blinded = False
    db.commit()
    관리기록(db, current, "post.unblind", "post", post_id)
    return {"id": post_id, "is_blinded": False}


# ── 댓글 관리 ────────────────────────────────────────────────────────────────

@router.get("/community/comments")
def admin_list_comments(
    page:    int           = Query(1, ge=1, le=100_000),
    limit:   int           = Query(20, ge=1, le=50),
    post_id: Optional[int] = Query(None),
    db:      Session       = Depends(get_db),
    _:       User          = Depends(require_admin),
):
    from app.models.community import StockComment
    q = db.query(StockComment).filter(StockComment.is_deleted.isnot(True))
    if post_id:
        q = q.filter(StockComment.post_id == post_id)
    total = q.count()
    comments = (
        q.options(selectinload(StockComment.user))
        .order_by(StockComment.created_at.desc())
        .offset((page - 1) * limit)
        .limit(limit)
        .all()
    )
    return {
        "total": total,
        "items": [
            {
                "id":         c.id,
                "post_id":    c.post_id,
                "user_id":    c.user_id,
                "username":   c.user.username if c.user else "—",
                "content":    str(c.content)[:300],
                "is_blinded": bool(getattr(c, "is_blinded", False)),
                "parent_id":  c.parent_id,
                "created_at": c.created_at.isoformat() if c.created_at else None,
            }
            for c in comments
        ],
    }


@router.delete("/community/comments/{comment_id}", status_code=204)
@limiter.limit("60/minute")
def admin_delete_comment(
    request: Request,
    comment_id: int     = Path(...),
    db:         Session = Depends(get_db),
    current:    User    = Depends(require_admin),
):
    from app.models.community import StockComment
    comment = db.query(StockComment).filter(StockComment.id == comment_id).first()
    if not comment:
        raise HTTPException(404, "댓글을 찾을 수 없습니다")
    comment.is_deleted = True
    db.commit()
    관리기록(db, current, "comment.delete", "comment", comment_id)


@router.patch("/community/comments/{comment_id}/blind")
def admin_blind_comment(
    comment_id: int     = Path(...),
    db:         Session = Depends(get_db),
    current:    User    = Depends(require_admin),
):
    from app.models.community import StockComment
    comment = db.query(StockComment).filter(StockComment.id == comment_id).first()
    if not comment:
        raise HTTPException(404, "댓글을 찾을 수 없습니다")
    comment.is_blinded = True
    db.commit()
    관리기록(db, current, "comment.blind", "comment", comment_id)
    return {"id": comment_id, "is_blinded": True}


@router.patch("/community/comments/{comment_id}/unblind")
def admin_unblind_comment(
    comment_id: int     = Path(...),
    db:         Session = Depends(get_db),
    current:    User    = Depends(require_admin),
):
    from app.models.community import StockComment
    comment = db.query(StockComment).filter(StockComment.id == comment_id).first()
    if not comment:
        raise HTTPException(404, "댓글을 찾을 수 없습니다")
    comment.is_blinded = False
    db.commit()
    관리기록(db, current, "comment.unblind", "comment", comment_id)
    return {"id": comment_id, "is_blinded": False}


# ── 공지사항 ──────────────────────────────────────────────────────────────────

#: 공지·팝업은 앱을 여는 모든 사람이 부른다(Layout). 바뀌는 일은 드문데
#: 그때마다 DB 를 읽었다 — 그 자리에서 첫 화면 요청들과 연결을 다툰다.
#: 잠깐 들고 있고, 관리자가 바꾸면 그 자리에서 버린다.
_공지_열쇠 = "site:announcement"
_팝업_열쇠 = "site:popups"
_배너_수명 = 300


@router.get("/announcement")
def get_announcement():
    if (담긴것 := cache.get(_공지_열쇠)) is not None:
        return 담긴것
    try:
        with engine.connect() as conn:
            row = conn.execute(text("SELECT value FROM system_settings WHERE key = 'announcement'")).fetchone()
            답 = {"text": row[0] if row else ""}
    except Exception:
        return {"text": ""}               # 못 읽은 것은 담지 않는다 — 다음 요청이 다시 본다
    cache.set(_공지_열쇠, 답, _배너_수명)
    return 답


class 공지요청(BaseModel):
    """공지는 모든 사용자가 보는 글이다.

    예전에는 body: dict 로 받고 `(body.get("text") or "")[:500]` 했다.
    text 자리에 숫자나 dict 가 오면 그 자리에서 500 이 난다 — 관리자만
    부르는 곳이라 급하진 않지만, 형식을 적어 두면 그런 요청은 422 로
    또렷하게 돌려보낸다."""
    text: str = Field(default="", max_length=500)


@router.post("/announcement")
def set_announcement(body: 공지요청, db: Session = Depends(get_db),
                     current: User = Depends(require_admin)):
    text_val = body.text
    try:
        with engine.connect() as conn:
            conn.execute(
                text("INSERT INTO system_settings (key, value) VALUES ('announcement', :v) ON CONFLICT (key) DO UPDATE SET value = :v"),
                {"v": text_val},
            )
            conn.commit()
        cache.delete(_공지_열쇠)
        관리기록(db, current, "announcement.set", "announcement", "-",
                 text_val[:200] or "(지움)")
        return {"text": text_val}
    except Exception as e:
        log.error(f"공지사항 저장 실패: {e}")
        raise HTTPException(status_code=500, detail="저장 실패")


# ── 팝업 관리 ──────────────────────────────────────────────────────────────────

def _popup_dict(p) -> dict:
    return {
        "id":         p.id,
        "popup_type": p.popup_type,
        "title":      p.title,
        "content":    p.content,
        "link_url":   p.link_url,
        "link_text":  p.link_text,
        "bg_color":   p.bg_color,
        "is_active":  p.is_active,
        "starts_at":  p.starts_at.isoformat() if p.starts_at else None,
        "ends_at":    p.ends_at.isoformat() if p.ends_at else None,
        "created_at": p.created_at.isoformat() if p.created_at else None,
    }


def _시각(v) -> "datetime | None":
    """저장된 시각(ISO 문자열) → 시간대가 붙은 datetime. 시간대가 없으면 UTC 로 본다."""
    if not v:
        return None
    t = datetime.fromisoformat(v)
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


@router.get("/popups/active")
def get_active_popups(db: Session = Depends(get_db)):
    """현재 노출 중인 팝업 목록 (인증 불필요 — 프론트엔드 레이아웃에서 호출)

    켜 둔 팝업 **전부**를 잠깐 들고 있고, 노출 기간은 요청마다 지금 시각으로
    다시 거른다. 걸러 낸 결과를 담으면, 예약해 둔 팝업이 시작 시각에 늦게
    뜨고 끝난 팝업이 수명만큼 더 남는다."""
    from app.models.community import SitePopup
    켜진것 = cache.get(_팝업_열쇠)
    if 켜진것 is None:
        켜진것 = [_popup_dict(p) for p in
                  db.query(SitePopup).filter(SitePopup.is_active == True)
                  .order_by(SitePopup.id.desc()).all()]
        cache.set(_팝업_열쇠, 켜진것, _배너_수명)
    now = datetime.now(timezone.utc)
    return [p for p in 켜진것
            if (not p["starts_at"] or _시각(p["starts_at"]) <= now)
            and (not p["ends_at"] or _시각(p["ends_at"]) >= now)]


@router.get("/popups")
def list_popups(db: Session = Depends(get_db), _: User = Depends(require_admin)):
    from app.models.community import SitePopup
    popups = db.query(SitePopup).order_by(SitePopup.id.desc()).all()
    return [_popup_dict(p) for p in popups]


def _safe_link_url(raw):
    """팝업 배너의 이동 주소 — http/https만 허용한다.

    관리자만 입력하지만 모든 사용자에게 노출되는 링크다. 계정이 탈취되면
    javascript: 같은 실행 가능한 스킴이 들어갈 수 있고, 배너를 누른 사용자의
    브라우저에서 우리 사이트 권한으로 코드가 돈다.
    """
    if raw is None or raw == "":
        return None
    if not isinstance(raw, str):
        raise HTTPException(422, "링크 형식이 올바르지 않습니다")
    cleaned = re.sub(r"[\s\x00-\x1f]+", "", raw)
    if not cleaned:
        return None
    if cleaned.startswith("//"):
        return "https:" + raw.strip()
    scheme = cleaned.split(":", 1)[0].lower() if ":" in cleaned else ""
    if scheme in ("http", "https"):
        return raw.strip()
    raise HTTPException(422, "링크는 http:// 또는 https:// 로 시작해야 합니다")


class 팝업요청(BaseModel):
    """팝업도 모든 사용자가 보는 것이다.

    예전에는 body: dict 였고 세 가지가 새어 나갔다.
      · content·link_text 에 길이 제한이 없었다. 몇 MB 짜리 글이 그대로
        DB 에 들어간다.
      · starts_at·ends_at 을 문자열 그대로 DateTime 칸에 넣었다.
        모양이 틀리면 그 자리에서 500 이 난다.
      · popup_type 에 숫자가 오면 `[:20]` 이 터진다.

    관리자만 부르는 곳이라 공격보다는 '실수로 화면을 망가뜨리는' 쪽이
    문제다. 그래도 형식을 적어 두면 잘못된 요청이 422 로 또렷하게 돌아간다."""
    popup_type: str = Field(default="info", max_length=20)
    title: str = Field(default="", max_length=200)
    content: Optional[str] = Field(default=None, max_length=4000)
    link_url: Optional[str] = None
    link_text: Optional[str] = Field(default=None, max_length=100)
    bg_color: str = Field(default="blue", max_length=20)
    is_active: bool = True
    starts_at: Optional[datetime] = None
    ends_at: Optional[datetime] = None


@router.post("/popups", status_code=201)
def create_popup(body: 팝업요청, db: Session = Depends(get_db),
                 current: User = Depends(require_admin)):
    from app.models.community import SitePopup
    popup = SitePopup(
        popup_type=body.popup_type,
        title=body.title,
        content=body.content,
        link_url=_safe_link_url(body.link_url),
        link_text=body.link_text,
        bg_color=body.bg_color,
        is_active=body.is_active,
        starts_at=body.starts_at,
        ends_at=body.ends_at,
    )
    db.add(popup)
    db.commit()
    db.refresh(popup)
    cache.delete(_팝업_열쇠)
    관리기록(db, current, "popup.create", "popup", popup.id, body.title[:200])
    return _popup_dict(popup)


@router.put("/popups/{popup_id}")
def update_popup(
    popup_id: int,
    body: 팝업요청,
    db: Session = Depends(get_db),
    current: User = Depends(require_admin),
):
    from app.models.community import SitePopup
    popup = db.query(SitePopup).filter(SitePopup.id == popup_id).first()
    if not popup:
        raise HTTPException(404, "팝업을 찾을 수 없습니다")
    """보낸 칸만 고친다.

    exclude_unset 이 핵심이다. 이걸 안 쓰면 모델의 기본값(popup_type="info",
    is_active=True …)이 안 보낸 칸까지 덮어써서, 제목만 고치려다 꺼 둔
    팝업이 켜진다."""
    for 이름, 값 in body.model_dump(exclude_unset=True).items():
        if 이름 == "link_url":
            popup.link_url = _safe_link_url(값)
        else:
            setattr(popup, 이름, 값)
    db.commit()
    db.refresh(popup)
    cache.delete(_팝업_열쇠)
    관리기록(db, current, "popup.update", "popup", popup_id, popup.title[:200] or "")
    return _popup_dict(popup)


@router.delete("/popups/{popup_id}", status_code=204)
def delete_popup(popup_id: int, db: Session = Depends(get_db),
                 current: User = Depends(require_admin)):
    from app.models.community import SitePopup
    popup = db.query(SitePopup).filter(SitePopup.id == popup_id).first()
    if not popup:
        raise HTTPException(404, "팝업을 찾을 수 없습니다")
    제목 = popup.title or ""
    db.delete(popup)
    db.commit()
    cache.delete(_팝업_열쇠)
    관리기록(db, current, "popup.delete", "popup", popup_id, 제목[:200])


# ── 신고 관리 ─────────────────────────────────────────────────────────────────

@router.get("/reports")
def list_reports(
    status: str = Query(default="pending", pattern="^(pending|resolved|dismissed|all)$"),
    page:  int  = Query(1, ge=1, le=100_000),
    limit: int  = Query(20, ge=1, le=50),
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    from app.models.community import Report, StockPost, StockComment, DmMessage
    q = db.query(Report).options(selectinload(Report.reporter))
    if status != "all":
        q = q.filter(Report.status == status)
    total = q.count()
    reports = q.order_by(Report.created_at.desc()).offset((page - 1) * limit).limit(limit).all()

    # 배치 조회로 N+1 제거
    post_ids    = list({r.post_id    for r in reports if r.post_id})
    comment_ids = list({r.comment_id for r in reports if r.comment_id})
    message_ids = list({r.message_id for r in reports if getattr(r, "message_id", None)})

    posts_map: dict = {}
    comments_map: dict = {}
    messages_map: dict = {}
    author_ids: set = set()

    if post_ids:
        for p in db.query(StockPost).filter(StockPost.id.in_(post_ids)).all():
            posts_map[p.id] = p
            author_ids.add(p.user_id)
    if comment_ids:
        for c in db.query(StockComment).filter(StockComment.id.in_(comment_ids)).all():
            comments_map[c.id] = c
            author_ids.add(c.user_id)
    #: 1:1 메시지 — 신고된 **그 메시지만** 본다(대화의 다른 메시지는 안 싣는다)
    if message_ids:
        for m in db.query(DmMessage).filter(DmMessage.id.in_(message_ids)).all():
            messages_map[m.id] = m
            author_ids.add(m.sender_id)

    users_map: dict = {}
    if author_ids:
        for u in db.query(User).filter(User.id.in_(author_ids)).all():
            users_map[u.id] = u

    result = []
    for r in reports:
        post_title = post_body = post_author = None
        comment_preview = comment_author = None
        post_is_blinded = comment_is_blinded = False
        post_is_deleted = comment_is_deleted = False
        message_preview = message_author = None
        message_is_blinded = message_is_deleted = False

        if r.post_id and r.post_id in posts_map:
            post = posts_map[r.post_id]
            post_is_blinded = bool(post.is_blinded)
            post_is_deleted = bool(post.is_deleted)
            try:
                cd = json.loads(post.content)
                post_title = (cd.get("title") or "")[:200]
                post_body  = (cd.get("body") or "")[:300]
            except Exception:
                post_body = str(post.content)[:300]
            author = users_map.get(post.user_id)
            post_author = author.username if author else "—"

        if r.comment_id and r.comment_id in comments_map:
            comment = comments_map[r.comment_id]
            comment_is_blinded = bool(comment.is_blinded)
            comment_is_deleted = bool(comment.is_deleted)
            comment_preview = str(comment.content)[:300]
            author = users_map.get(comment.user_id)
            comment_author = author.username if author else "—"

        if getattr(r, "message_id", None) and r.message_id in messages_map:
            msg = messages_map[r.message_id]
            message_is_blinded = bool(msg.is_blinded)
            message_is_deleted = bool(msg.is_deleted)
            message_preview = str(msg.body or "")[:300]
            author = users_map.get(msg.sender_id)
            message_author = author.username if author else "—"

        result.append({
            "id":                 r.id,
            "reporter_id":        r.reporter_id,
            "reporter":           r.reporter.username if r.reporter else "—",
            "post_id":            r.post_id,
            "comment_id":         r.comment_id,
            "post_title":         post_title,
            "post_body":          post_body,
            "post_author":        post_author,
            "comment_preview":    comment_preview,
            "comment_author":     comment_author,
            "post_is_blinded":    post_is_blinded,
            "comment_is_blinded": comment_is_blinded,
            "post_is_deleted":    post_is_deleted,
            "comment_is_deleted": comment_is_deleted,
            "message_id":         getattr(r, "message_id", None),
            "message_preview":    message_preview,
            "message_author":     message_author,
            "message_is_blinded": message_is_blinded,
            "message_is_deleted": message_is_deleted,
            "reason":             r.reason,
            "status":             r.status,
            #: 처리할 때 무엇을 했나 — 화면이 '처리 취소' 확인 문구를 고른다
            "action":             _처리한것(db, r) if r.status != "pending" else None,
            "created_at":         r.created_at.isoformat() if r.created_at else None,
        })
    return {"total": total, "items": result}


@router.patch("/reports/{report_id}/blind")
def blind_content(report_id: int, db: Session = Depends(get_db), current: User = Depends(require_admin)):
    """신고된 게시글·댓글·메시지를 블라인드 처리"""
    from app.models.community import Report, StockPost, StockComment
    report = db.query(Report).filter(Report.id == report_id).first()
    if not report:
        raise HTTPException(404, "신고를 찾을 수 없습니다")
    if report.post_id:
        post = db.query(StockPost).filter(StockPost.id == report.post_id).first()
        if post:
            post.is_blinded = True
    if report.comment_id:
        comment = db.query(StockComment).filter(StockComment.id == report.comment_id).first()
        if comment:
            comment.is_blinded = True
    msg = _신고메시지(db, report)
    if msg:
        msg.is_blinded = True
    report.status = "resolved"
    report.action = "blind"
    db.commit()
    관리기록(db, current, "report.blind", "report", report_id, _대상글(report))
    return {"message": "블라인드 처리 완료", "report_id": report_id}


@router.patch("/reports/{report_id}/unblind")
def unblind_content(report_id: int, db: Session = Depends(get_db), current: User = Depends(require_admin)):
    """블라인드 처리된 게시글·댓글·메시지를 복구"""
    from app.models.community import Report, StockPost, StockComment
    report = db.query(Report).filter(Report.id == report_id).first()
    if not report:
        raise HTTPException(404, "신고를 찾을 수 없습니다")
    if report.post_id:
        post = db.query(StockPost).filter(StockPost.id == report.post_id).first()
        if post:
            post.is_blinded = False
    if report.comment_id:
        comment = db.query(StockComment).filter(StockComment.id == report.comment_id).first()
        if comment:
            comment.is_blinded = False
    msg = _신고메시지(db, report)
    if msg:
        msg.is_blinded = False
    report.status = "dismissed"
    report.action = "dismiss"
    db.commit()
    관리기록(db, current, "report.unblind", "report", report_id, _대상글(report))
    return {"message": "블라인드 복구 완료", "report_id": report_id}


@router.patch("/reports/{report_id}/dismiss")
def dismiss_report(report_id: int, db: Session = Depends(get_db), current: User = Depends(require_admin)):
    """신고 기각"""
    from app.models.community import Report
    report = db.query(Report).filter(Report.id == report_id).first()
    if not report:
        raise HTTPException(404, "신고를 찾을 수 없습니다")
    report.status = "dismissed"
    report.action = "dismiss"
    db.commit()
    관리기록(db, current, "report.dismiss", "report", report_id)
    return {"message": "신고 기각 완료", "report_id": report_id}


@router.delete("/reports/{report_id}/content", status_code=204)
def delete_reported_content(report_id: int, db: Session = Depends(get_db), current: User = Depends(require_admin)):
    """신고된 게시글·댓글을 삭제 처리.

    1:1 메시지는 지우지 않는다 — 블라인드로 가린다. 메시지의 '삭제' 표시는 보낸 사람이 스스로 지운 것과 같은 칸이라,
    관리자가 지운 뒤 '처리 취소' 하면 보낸 사람이 지운 메시지까지 되살아난다. 가리면 두 사람 모두에게 안 보이니 할 일은 같다."""
    from app.models.community import Report, StockPost, StockComment
    report = db.query(Report).filter(Report.id == report_id).first()
    if not report:
        raise HTTPException(404, "신고를 찾을 수 없습니다")
    if getattr(report, "message_id", None) and not report.post_id and not report.comment_id:
        raise HTTPException(400, "메시지는 블라인드로 가려 주세요")
    if report.post_id:
        post = db.query(StockPost).filter(StockPost.id == report.post_id).first()
        if post:
            post.is_deleted = True
    if report.comment_id:
        comment = db.query(StockComment).filter(StockComment.id == report.comment_id).first()
        if comment:
            comment.is_deleted = True
    report.status = "resolved"
    report.action = "delete"
    db.commit()
    관리기록(db, current, "report.delete_content", "report", report_id, _대상글(report))


def _신고메시지(db: Session, report):
    """신고가 가리키는 1:1 메시지(없으면 None)"""
    if not getattr(report, "message_id", None):
        return None
    from app.models.community import DmMessage
    return db.query(DmMessage).filter(DmMessage.id == report.message_id).first()


def _대상글(report) -> str:
    """관리 기록에 남길 대상 — 메시지 신고면 메시지 번호까지"""
    글 = f"글 {report.post_id} · 댓글 {report.comment_id}"
    return 글 + (f" · 메시지 {report.message_id}" if getattr(report, "message_id", None) else "")


#: 관리 기록의 이름 → 신고 처리 종류. action 칸이 생기기 전에 처리한 신고를 위해
_기록으로본처리 = {"report.blind": "blind", "report.delete_content": "delete",
                  "report.dismiss": "dismiss", "report.unblind": "dismiss"}


def _처리한것(db: Session, report) -> str | None:
    """이 신고를 처리할 때 무엇을 했나.

    action 칸이 있으면 그것. 칸이 생기기 전에 처리한 신고는 관리 기록에서
    찾는다. 둘 다 없으면 None — 모르는 것을 짐작해서 되돌리지 않는다."""
    if getattr(report, "action", None):
        return report.action
    from app.models.admin_log import AdminLog
    기록 = (db.query(AdminLog)
            .filter(AdminLog.target_type == "report", AdminLog.target_id == str(report.id),
                    AdminLog.action.in_(list(_기록으로본처리)))
            .order_by(AdminLog.created_at.desc()).first())
    if 기록:
        return _기록으로본처리.get(기록.action)
    return _상태로본처리(db, report)


def _상태로본처리(db: Session, report) -> str | None:
    """기록이 아예 없는 옛 신고 — 글의 상태로 짐작한다. '처리됨' 일 때만.

    짐작해도 되는 근거: 게시글을 **숨김 삭제(is_deleted)** 하는 곳은 신고의
    '콘텐츠 삭제' 하나뿐이다. 작성자가 지우거나 커뮤니티 탭에서 지우면 줄
    자체가 사라진다(되살릴 것도 없다). 그러니 처리된 신고의 글이 숨김
    삭제돼 있으면 신고로 지운 것이다. 블라인드도 관리자만 거는 것이라
    풀어도 관리자가 한 일을 되돌리는 것이다.

    관리 기록은 2026-08-23 부터 남았다. 그 전에 처리한 신고가 이 길로 온다."""
    if report.status != "resolved":
        return None
    from app.models.community import StockPost, StockComment
    대상들 = []
    if report.post_id:
        대상들.append(db.query(StockPost).filter(StockPost.id == report.post_id).first())
    if report.comment_id:
        대상들.append(db.query(StockComment).filter(StockComment.id == report.comment_id).first())
    #: 메시지는 넣지 않는다 — 메시지 신고는 처음부터 action 을 남기고(이 길로 안 온다), 메시지의 삭제 표시는
    #  보낸 사람이 지운 것이라 '신고로 지웠다' 는 짐작이 틀린다
    대상들 = [x for x in 대상들 if x is not None]
    if any(x.is_deleted for x in 대상들):
        return "delete"
    if any(x.is_blinded for x in 대상들):
        return "blind"
    return None


@router.patch("/reports/{report_id}/reopen")
def reopen_report(report_id: int, db: Session = Depends(get_db), current: User = Depends(require_admin)):
    """처리한 신고를 **취소**하고 다시 '대기' 로 돌린다.

    처리할 때 한 일을 되돌린다 — 블라인드는 풀고, 삭제한 글은 되살린다
    (삭제는 is_deleted 표시라 되살릴 수 있다). 기각은 상태만 돌린다.

    다만 **이 신고가 한 일만** 되돌린다.
      · 같은 글이 다른 신고로도 블라인드·삭제돼 있으면 글은 그대로 둔다 —
        그 신고는 여전히 처리된 상태다
      · 무엇을 했는지 기록이 없는 옛 신고는 글의 상태로 짐작한다
        (_상태로본처리 — 숨김 삭제는 신고 처리로만 생긴다)"""
    from app.models.community import Report, StockPost, StockComment, DmMessage
    report = db.query(Report).filter(Report.id == report_id).first()
    if not report:
        raise HTTPException(404, "신고를 찾을 수 없습니다")
    if report.status == "pending":
        raise HTTPException(400, "아직 처리하지 않은 신고입니다")

    한것 = _처리한것(db, report)
    되돌린것: list[str] = []
    남긴것: list[str] = []
    칸 = {"blind": "is_blinded", "delete": "is_deleted"}.get(한것 or "")
    if 칸:
        for 종류, 모델, 번호, 열 in (("글", StockPost, report.post_id, Report.post_id),
                                    ("댓글", StockComment, report.comment_id, Report.comment_id),
                                    # 메시지는 블라인드만 되돌린다 — '삭제' 로는 처리되지 않는다(delete_reported_content 가
                                    # 거절). 메시지의 삭제 표시는 보낸 사람이 스스로 지운 것이라 여기서 되살리면 안 된다
                                    ("메시지", DmMessage, getattr(report, "message_id", None), Report.message_id)):
            if not 번호:
                continue
            대상 = db.query(모델).filter(모델.id == 번호).first()
            if not 대상 or not getattr(대상, 칸):
                continue
            다른신고 = [r for r in db.query(Report).filter(
                열 == 번호, Report.id != report.id, Report.status == "resolved").all()
                if _처리한것(db, r) == 한것]
            if 다른신고:
                남긴것.append(f"{종류} #{번호} (신고 #{다른신고[0].id} 로도 처리됨)")
                continue
            setattr(대상, 칸, False)
            되돌린것.append(f"{종류} #{번호} {'블라인드 해제' if 한것 == 'blind' else '복구'}")

    report.status = "pending"
    report.action = None
    db.commit()
    관리기록(db, current, "report.reopen", "report", report_id,
             f"취소한 처리 {한것 or '모름'} · 되돌림 {되돌린것 or '없음'}"
             + (f" · 그대로 둠 {남긴것}" if 남긴것 else ""))
    return {"message": "처리를 취소했습니다", "report_id": report_id,
            "undone": 되돌린것, "kept": 남긴것, "action": 한것}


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


# ── 관리자 행위 기록 ────────────────────────────────────────────
@router.get("/logs")
def get_admin_logs(
    request: Request,
    action: str = Query("", max_length=40),
    limit:  int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    """누가·언제·무엇을 했는지.

    지우기와 정지는 되돌릴 수 없다. 되돌릴 수 없다면 최소한 무슨 일이
    있었는지는 알 수 있어야 한다 — 특히 관리자가 여럿일 때.
    """
    from app.models.admin_log import AdminLog
    q = db.query(AdminLog)
    if action:
        # 앞부분만 줘도 걸리게 한다("user" 로 user.delete·user.ban 을 함께)
        q = q.filter(AdminLog.action.like(f"{action}%"))
    total = q.count()
    rows = (q.order_by(AdminLog.created_at.desc())
              .offset(offset).limit(limit).all())
    return {
        "total": total,
        "items": [{
            "id": r.id,
            "actor": r.actor_name,
            "action": r.action,
            "target_type": r.target_type,
            "target_id": r.target_id,
            "detail": r.detail,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        } for r in rows],
    }
