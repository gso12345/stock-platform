"""서버 상태 — DB 크기, 바깥 원천(뉴스·금리·지수)이 쉬는지, 메모리, 오류 기록, 캐시 비우기."""
import os
import time
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.cache import cache
from app.core.config import settings
from app.db.database import engine, get_db
from app.models.user import User

from ._common import limiter, require_admin, 관리기록

router = APIRouter()


# 프로세스가 시작된 시각 — 재시작이 잦은지 판단하는 데 쓴다
_STARTED_AT = time.time()


def _사람글크기(바이트: int) -> str:
    """pg_size_pretty 처럼 — 12 MB, 340 kB"""
    for 단위, 크기 in (("GB", 1024 ** 3), ("MB", 1024 ** 2), ("kB", 1024)):
        if 바이트 >= 크기 * 10 or (단위 == "kB" and 바이트 >= 크기):
            return f"{바이트 / 크기:.0f} {단위}"
    return f"{바이트} bytes"


def _sqlite_용량(conn) -> dict:
    """개발용 DB(sqlite) — 파일 크기와 표마다 차지하는 크기. 표 크기(dbstat)는 sqlite 를 만들 때 켠 곳에만 있다"""
    전체 = conn.execute(text("PRAGMA page_count")).scalar() * conn.execute(text("PRAGMA page_size")).scalar()
    try:
        표들 = conn.execute(text("""
            SELECT m.tbl_name, SUM(s.pgsize) FROM dbstat s JOIN sqlite_master m ON m.name = s.name
            GROUP BY m.tbl_name ORDER BY 2 DESC LIMIT 8
        """)).fetchall()
    except Exception:
        표들 = []
    return {
        "total_bytes":  전체,
        "total_pretty": _사람글크기(전체),
        "tables": [{"name": 이름, "bytes": 크기, "pretty": _사람글크기(크기)} for 이름, 크기 in 표들],
    }


@router.get("/db-stats")
def get_db_stats(_: User = Depends(require_admin)):
    """DB 용량 현황 — 전체와 큰 표 여덟"""
    try:
        with engine.connect() as conn:
            if engine.dialect.name == "sqlite":
                return _sqlite_용량(conn)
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
    from app.services import news_service
    from app.services.market.market_extras.kr_rates import get_kr_rates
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
        from app.services.market.market_extras.diagnosis import 금리쉼표
        from app.services.market.market_extras.rates_naver import _네이버_금리후보, _시장지표_금리, 지표쉼표
        나가는것 = {x.get("name") for x in (지금값 or [])}
        쉬는코드 = set(금리쉼표.쉬는것들()) | set(지표쉼표.쉬는것들())
        못찾은것 = [이름 for 이름, _, 코드들 in _네이버_금리후보
                    if all(f"rate:{c}" in 쉬는코드 for c in 코드들)]
        못찾은것 += [이름 for 이름, 코드 in _시장지표_금리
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
    from app.core.config import settings as _s
    from app.services.market.market_extras.diagnosis import 금리진단
    from app.services.market.market_extras.kr_rates import get_kr_rates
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
    from app.core import activity, cpu, health, libmem, memory
    from app.services import news_service
    from app.services.listings import ticker_service
    from app.services.market import market_hours, watched
    from app.services.scheduler import periodic as 주기갱신
    from app.services.scheduler import prefetch as 선제캐싱
    from app.services.scheduler import tasks as 백그라운드

    used_mb = memory.rss_mb()
    limit_mb = memory.MEMORY_LIMIT_MB
    cache_stats = cache.stats()

    tasks = []
    for t in 백그라운드._tasks:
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
    from app.api.websocket.price_stream import MAX_WS_PER_IP, _ws_connections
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
            "paused":    idle_sec > 주기갱신.IDLE_PAUSE_SEC,
            "pause_after_sec": 주기갱신.IDLE_PAUSE_SEC,
        },
        "news": _news_status(),
        "heavy_prefetch": 선제캐싱.HEAVY_PREFETCH,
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
    size_before = cache.size()
    cache.clear()
    관리기록(db, current, "cache.clear", "cache", "*", f"{size_before}건 삭제")
    return {"cleared": size_before}


@router.get("/cache")
def list_cache(prefix: str = "", _: User = Depends(require_admin)):
    """인메모리 캐시 키 전체 목록 (prefix로 필터링 가능)"""
    items = cache.keys_with_ttl()
    if prefix:
        items = [i for i in items if i["key"].startswith(prefix)]
    return {"count": len(items), "items": items}


@router.delete("/cache/{key:path}")
@limiter.limit("60/minute")
def delete_cache_key(request: Request, key: str, db: Session = Depends(get_db), current: User = Depends(require_admin)):
    """특정 캐시 키 삭제"""
    cache.delete(key)
    관리기록(db, current, "cache.delete", "cache", key)
    return {"deleted": key}


@router.delete("/cache")
@limiter.limit("30/minute")
def delete_cache_prefix(request: Request, prefix: str, db: Session = Depends(get_db), current: User = Depends(require_admin)):
    """prefix로 시작하는 캐시 키 일괄 삭제"""
    count = cache.delete_pattern(prefix)
    관리기록(db, current, "cache.delete_prefix", "cache", prefix, f"{count}건")
    return {"deleted_count": count, "prefix": prefix}
