"""지금 화면에서 보고 있는 종목만 빠르게 갱신 — WebSocket 이 열려 있는 종목."""
import asyncio
import logging
import time

from app.core import health
from app.core.cache import cache
from app.services.market import market_hours, watched
from app.services.market.price_fetcher import fetch_naver_prices_light, fetch_yf_quotes_with_fallback

log = logging.getLogger(__name__)


# ── 지금 보고 있는 종목만 빠르게 갱신 ──────────────────────
#
# 예전에는 모든 사용자의 보유·관심종목을 5분마다 통째로 갱신했다. 그래서
# WebSocket이 30초마다 값을 밀어도 실제 숫자는 5분에 한 번만 바뀌었다
# (같은 값이 10~14번 반복 전송됐다).
#
# 지금은 WebSocket이 열려 있는 종목 = 누군가 화면에서 보고 있는 종목만
# 갱신한다. 대상이 수십 개로 줄어드는 대신 주기를 장중 15초까지 당길 수 있다.
# 아무도 안 보고 있으면 아무것도 하지 않는다.

_WATCH_TTL_MULTIPLIER = 3   # TTL = 주기 × 3 (한두 번 실패해도 만료되지 않게)


def _국내시세_담기(code6: str, q: dict, ttl: int) -> None:
    """가격만 새로 받았으므로 기존 값(시가총액·PER 등) 위에 덮어쓴다 — 꼬리 없는 것·.KS·.KQ 셋 다"""
    for key in (code6, f"{code6}.KS", f"{code6}.KQ"):
        prev = cache.get_stale(f"price:{key}") or {}
        cache.set(f"price:{key}", {**prev, **q, "symbol": prev.get("symbol") or q["symbol"]}, ttl)


def _해외시세_담기(sym: str, q: dict, ttl: int) -> bool:
    """빈 칸(None)으로 알던 값을 지우지 않는다. 가격이 없으면 안 담고 False"""
    if not q.get("price"):
        return False
    prev = cache.get_stale(f"price:{sym}") or {}
    cache.set(f"price:{sym}", {**prev, **{k: v for k, v in q.items() if v is not None}}, ttl)
    return True


async def _refresh_watched_once() -> tuple[int, int]:
    """보고 있는 종목을 한 번 갱신하고 (성공, 시도) 를 돌려준다"""
    pairs = watched.snapshot()
    if not pairs:
        return 0, 0

    kr_codes = sorted({s.replace(".KS", "").replace(".KQ", "") for s, m in pairs if m == "KR"})
    us_syms  = sorted({s for s, m in pairs if m != "KR"})

    # 국내는 종목당 1요청, 미국은 배치 1회로 끝나므로 국내 종목 수가 비용을 좌우한다
    interval = market_hours.refresh_interval(
        ([market_hours.kr_session()] if kr_codes else []) +
        ([market_hours.us_session()] if us_syms else []),
        symbol_count=len(kr_codes),
    )
    ttl = max(60, interval * _WATCH_TTL_MULTIPLIER)
    ok = 0

    if kr_codes:
        try:
            _t = time.monotonic()
            data = await fetch_naver_prices_light(kr_codes)
            if data:
                health.record_ok("네이버 시세", (time.monotonic() - _t) * 1000, f"{len(data)}/{len(kr_codes)}종목")
            else:
                health.record_fail("네이버 시세", f"{len(kr_codes)}종목 모두 실패")
            for code6, q in data.items():
                _국내시세_담기(code6, q, ttl)
                ok += 1
            if len(data) < len(kr_codes):
                log.warning(f"실시간 국내 시세 일부 실패: {len(data)}/{len(kr_codes)}")
        except Exception as e:
            health.record_fail("네이버 시세", f"{type(e).__name__}: {e}")
            log.warning(f"실시간 국내 시세 갱신 실패: {type(e).__name__}: {e}")

    if us_syms:
        try:
            _t = time.monotonic()
            # 배치가 막혀도 단건 폴백으로 메운다.
            #
            # 예전에는 여기서 배치만 썼다. 배치가 야후 인증 때문에 100% 실패하는
            # 동안, 화면(REST)은 폴백 덕에 멀쩡했지만 이 루프는 해외 종목 캐시를
            # 못 채웠다. 그래서 해외는 실시간(15초) 갱신 없이 60초 REST 에만
            # 의존했다 — 국내보다 눈에 띄게 느렸고, 아무도 그 이유를 몰랐다.
            data, filled = await fetch_yf_quotes_with_fallback(us_syms)
            _ms = (time.monotonic() - _t) * 1000
            if data and not filled:
                health.record_ok("야후 시세", _ms, f"{len(data)}/{len(us_syms)}종목")
            elif data:
                # 폴백이 받쳐준 상태 — 사용자에게는 영향이 없으므로 실패로 세지
                # 않는다. 붉은 경고가 계속 떠 있으면 진짜 문제가 묻힌다
                health.record_ok("야후 시세", _ms,
                                 f"{len(data)}/{len(us_syms)}종목 · 배치 막혀 단건 폴백 {filled}개")
            else:
                health.record_fail("야후 시세", f"{len(us_syms)}종목 응답 없음 — 배치·단건 모두 실패")
            if not data:
                # 예전에는 여기서 조용히 넘어가 몇 시간 된 값이 계속 나갔다
                log.warning(f"실시간 해외 시세 응답 없음 ({len(us_syms)}종목) — 배치·단건 모두 실패")
            for sym, q in data.items():
                if _해외시세_담기(sym, q, ttl):
                    ok += 1
        except Exception as e:
            health.record_fail("야후 시세", f"{type(e).__name__}: {e}")
            log.warning(f"실시간 해외 시세 갱신 실패: {type(e).__name__}: {e}")

    return ok, len(kr_codes) + len(us_syms)


async def refresh_watched_loop():
    """보고 있는 종목 전용 루프.

    periodic_refresh 안에 두지 않는 이유: 그 루프는 작업을 순서대로 await 해서
    한 사이클이 5.5~7분까지 늘어난다. 여기 얹으면 '15초 주기'가 이름뿐이 된다.
    벽시계 기준으로 다음 틱을 맞춰 작업 시간이 주기에 누적되지 않게 한다."""
    log.info("실시간 시세 루프 시작")
    while True:
        started = time.monotonic()
        pairs = watched.snapshot()
        kr_n = sum(1 for _, m in pairs if m == "KR")
        interval = market_hours.refresh_interval(
            [market_hours.kr_session(), market_hours.us_session()], symbol_count=kr_n
        )
        try:
            t0 = time.monotonic()
            ok, total = await _refresh_watched_once()
            if total:
                health.record_ok("실시간 시세", (time.monotonic() - t0) * 1000, f"{ok}/{total}종목")
        except Exception as e:
            health.record_fail("실시간 시세", f"{type(e).__name__}: {e}")
            log.warning(f"실시간 시세 루프 오류: {type(e).__name__}: {e}")
        elapsed = time.monotonic() - started
        await asyncio.sleep(max(1.0, interval - elapsed))
