"""미국 상장 종목 목록 — DB → NASDAQ Trader → 내장 순서로.

_us_db 는 통째로 바뀐다 — 들여오지 말고 us._us_db 처럼 거쳐 읽는다."""
import logging
import os
import threading
import time
from datetime import datetime

from app.core import health

from .builtin import US_TICKERS
from .kr import _lock

log = logging.getLogger(__name__)


_us_db: list[dict] = US_TICKERS.copy()


def get_us_db() -> list[dict]:
    return _us_db


# ── 미국 종목 목록 ─────────────────────────────────────────
# 국내와 같은 순서다. DB → NASDAQ Trader → 내장 128개.
#
# 내장 128개로 도는 상태가 오래 갔다. 검색이 안 되는데 화면에는 아무 표시가
# 없어서, '미국 모든 종목이 조회 가능하면 좋겠어' 라는 말을 듣고서야 알았다.
# 그래서 국내와 마찬가지로 출처와 건수를 관리자 화면에 그대로 내보낸다.
_us_source = "내장"
_us_loaded_at: float | None = None
_us_db_rows: int | None = None
_us_error: str | None = None
_us_rows_at: datetime | None = None

US_TICKER_TTL_SEC = int(os.getenv("US_TICKER_TTL_SEC", 24 * 3600))


def us_status() -> dict:
    """지금 미국 종목 목록이 어디서 온 것인지. 관리자 화면 전용."""
    with _lock:
        n = len(_us_db)
    return {
        "source": _us_source,
        "count": n,
        "etf_count": sum(1 for t in _us_db if t.get("m") == "ETF"),
        "age_sec": None if _us_loaded_at is None else round(time.time() - _us_loaded_at),
        "builtin_count": len(US_TICKERS),
        # 내장 목록으로 돌고 있다 = 128개 밖의 미국 종목은 검색이 안 된다
        "degraded": _us_source == "내장" or n <= len(US_TICKERS),
        "db_rows": _us_db_rows,
        "db_error": _us_error,
        "ttl_sec": US_TICKER_TTL_SEC,
    }


def _us_is_stale() -> bool:
    at = _us_rows_at
    if at is None:
        return True
    try:
        now = datetime.now(at.tzinfo) if at.tzinfo else datetime.now()
        return (now - at).total_seconds() > US_TICKER_TTL_SEC
    except Exception:
        return True


def _apply_us(rows: list[dict], source: str) -> None:
    global _us_db, _us_source, _us_loaded_at, _us_rows_at
    # 내장 목록을 앞에 둔다. 한국어 별칭(KO_NAME_MAP)이 붙은 주요 종목이라
    # 검색에서 먼저 걸려야 하고, NASDAQ Trader 에 없는 것(SPCX 등)도 있다.
    본것 = {r["s"] for r in US_TICKERS}
    합친것 = US_TICKERS + [r for r in rows if r["s"] not in 본것]
    with _lock:
        _us_db = 합친것
        _us_source = source
        _us_loaded_at = time.time()
    _us_rows_at = datetime.now()


def _load_us_from_db() -> bool:
    """DB에 저장된 미국 목록을 읽는다. 평소 재시작은 여기서 끝난다."""
    global _us_db_rows, _us_error, _us_rows_at
    try:
        from sqlalchemy import select

        from app.db.database import SessionLocal
        from app.models.stock import UsTicker
        from app.services.listings.us_listing import 종류

        with SessionLocal() as db:
            rows = db.execute(select(UsTicker)).scalars().all()
            _us_db_rows = len(rows)
            if not rows:
                return False
            listing, newest = [], None
            for r in rows:
                # 거르는 규칙이 바뀌었으면 담아 둔 목록에도 바로 — 안 그러면 하루 뒤 새로 받을 때까지 옛 규칙이다
                if 갈래 := 종류(r.name or "", r.market == "ETF"):
                    listing.append({"s": r.symbol, "n": r.name, "x": r.exchange, "m": 갈래})
                if r.updated_at and (newest is None or r.updated_at > newest):
                    newest = r.updated_at
        _apply_us(listing, f"DB {len(listing)}개")
        _us_rows_at = newest          # 데이터 자체가 언제 것인지로 묵음을 판단한다
        _us_error = None
        return True
    except Exception as e:
        _us_error = f"읽기 실패: {type(e).__name__}: {e}"[:200]
        log.warning(f"미국 종목 DB 읽기 실패: {type(e).__name__}: {e}")
        return False


#: 저장해 둔 목록은 한 번에 하나만 읽는다. 못 읽었으면 이만큼(초) 지나서야 다시 해 본다
_읽기자물쇠 = threading.Lock()
_다시볼틈 = 30.0
_못읽은때 = 0.0


def ensure_us_db() -> bool:
    """저장해 둔 미국 목록을 읽어 둔다 → 읽혀 있나. 벌써 읽었으면 바로 돌아온다.

    서버가 뜨면 이 목록은 지수·국내 목록 다음 차례라(init_ticker_db) 1분쯤 내장 목록뿐이다. 목록이 다 있어야 맞는
    화면(투자 대가 — 구글 A·C 를 한 회사로 묶고 상장 폐지된 회사를 뺀다)은 이걸 먼저 부른다. DB 를 읽는 일이라 이벤트
    루프에서는 부르지 않는다(0.15 CPU 로 2초쯤)"""
    global _못읽은때
    if _us_loaded_at is not None:
        return True
    with _읽기자물쇠:
        if _us_loaded_at is not None:
            return True
        if time.time() - _못읽은때 < _다시볼틈:
            return False
        if _load_us_from_db():
            return True
        _못읽은때 = time.time()
        return False


def _save_us_to_db(rows: list[dict]) -> bool:
    """받아온 목록을 DB에 써 둔다. 다음 재시작은 이걸 읽는다."""
    global _us_db_rows, _us_error
    if not rows:
        return False
    try:
        from app.db.database import SessionLocal
        from app.models.stock import UsTicker

        # 국내에서 'KOSDAQ GLOBAL'(13자) 하나가 2,873개 저장을 통째로
        # 무너뜨린 적이 있다. 길이는 모델에서 읽으므로 컬럼을 바꾸면 따라온다.
        _limit = {c.name: c.type.length for c in UsTicker.__table__.columns
                  if getattr(c.type, "length", None)}

        def _fit(col: str, v):
            n = _limit.get(col)
            if n and isinstance(v, str) and len(v) > n:
                return v[:n]
            return v

        with SessionLocal() as db:
            existing = {r.symbol: r for r in db.query(UsTicker).all()}
            seen = set()
            for it in rows:
                sym = _fit("symbol", it["s"])
                seen.add(sym)
                vals = {"name": _fit("name", it["n"]),
                        "exchange": _fit("exchange", it.get("x", "")),
                        "market": _fit("market", it.get("m", "US"))}
                row = existing.get(sym)
                if row is None:
                    db.add(UsTicker(symbol=sym, **vals))
                else:
                    for k, v in vals.items():
                        setattr(row, k, v)
            # 상장폐지된 종목은 지운다
            for sym, row in existing.items():
                if sym not in seen:
                    db.delete(row)
            db.commit()
        _us_db_rows, _us_error = len(rows), None
        log.info(f"미국 종목 {len(rows)}개를 DB에 저장")
        return True
    except Exception as e:
        _us_error = f"저장 실패: {type(e).__name__}: {e}"[:200]
        log.error(f"미국 종목 DB 저장 실패 — 다음 재시작에도 외부 조회가 필요합니다: "
                  f"{type(e).__name__}: {e}")
        return False


def _refresh_us_outside() -> bool:
    """밖에서 새 목록을 받아온다.

    빈손으로 돌아오면 아무것도 하지 않는다 — 지난 목록이 그대로 남는 게
    128개로 떨어지는 것보다 낫다."""
    global _us_error
    try:
        from app.services.listings import us_listing
        rows, 출처 = us_listing.fetch_listing()
        if not rows:
            log.warning(f"미국 종목 목록을 받지 못했습니다 ({출처}) — 지난 목록을 유지합니다")
            health.record_fail("미국종목목록", 출처)
            return False
        _apply_us(rows, 출처)
        health.record_ok("미국종목목록", detail=f"{len(rows)}개")
        _save_us_to_db(rows)
        return True
    except Exception as e:
        log.warning(f"미국 종목 목록 갱신 실패: {type(e).__name__}: {e}")
        health.record_fail("미국종목목록", f"{type(e).__name__}")
        return False


def load_us_tickers() -> None:
    """서버 시작 때 한 번. DB가 신선하면 외부 호출 없이 끝난다. 먼저 온 화면이 벌써 읽었으면(ensure_us_db) 다시 안 읽는다."""
    with _읽기자물쇠:
        읽음 = _us_loaded_at is not None or _load_us_from_db()
    if 읽음 and not _us_is_stale():
        return
    _refresh_us_outside()


def refresh_us_tickers_if_stale() -> bool:
    """주기 작업이 부른다. 묵었을 때만 실제로 받아온다.

    확인 자체는 공짜다 — 시각만 비교하고 대부분 바로 돌아온다."""
    if not _us_is_stale():
        return False
    log.info("미국 종목 목록이 오래돼 주기 갱신을 시작합니다")
    return _refresh_us_outside()
