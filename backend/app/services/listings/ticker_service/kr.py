"""국내 상장 종목 목록 — DB → KRX → pykrx → FinanceDataReader → 내장 순서로.

_kr_db 는 통째로 바뀐다 — 들여오지 말고 kr._kr_db 처럼 거쳐 읽는다."""
import logging
import os
import threading
import time
from datetime import datetime, timedelta

from app.core import health

from .builtin import KR_TICKERS_BUILTIN

log = logging.getLogger(__name__)


# ── 전체 DB ────────────────────────────────────────────────
_kr_db: list[dict] = []
_kr_loaded = False
_lock = threading.Lock()

# FDR 가격 캐시 (종목코드 → 가격 정보)
_fdr_price_cache: dict = {}

# 종목 목록을 어디서 가져왔는가 — 관리자 화면에 그대로 보여준다.
# 예전에는 세 단계 폴백이 전부 조용히 실패해도 화면에는 '종목 목록'으로
# 똑같이 보였다. 실제로 프로덕션이 내장 115개로 돌고 있었는데, 관리자
# 화면에 건수가 찍히기 전까지 아무도 몰랐다.
_kr_source = "미로드"
_kr_loaded_at: float | None = None
# DB에 담긴 행의 가장 최근 갱신 시각 — 갱신이 필요한지 판단하는 데만 쓴다
_db_rows_at = None
# DB에 실제로 들어있는 행 수와 마지막 오류. 저장이 조용히 실패하면
# 재시작마다 다시 밖으로 나가게 되므로, 화면에서 바로 보여야 한다
_db_rows: int | None = None
_db_error: str | None = None

# DB에 담긴 목록이 이 시간보다 오래되면 외부에서 새로 받아 갱신한다
KR_TICKER_TTL_SEC = int(os.getenv("KR_TICKER_TTL_SEC", 12 * 3600))


def kr_status() -> dict:
    """지금 종목 목록이 어디서 온 것인지. 관리자 화면 전용."""
    with _lock:
        n = len(_kr_db)
        src, at = _kr_source, _kr_loaded_at
    return {
        "source": src,
        "count": n,
        "age_sec": None if at is None else round(time.time() - at),
        "builtin_count": len(KR_TICKERS_BUILTIN),
        # 내장 폴백으로 돌고 있다 = 115개 밖의 종목은 검색도 시세도 안 된다
        "degraded": src in ("내장", "미로드") or n <= len(KR_TICKERS_BUILTIN),
        "prices": len(_fdr_price_cache),
        "ttl_sec": KR_TICKER_TTL_SEC,
        # DB에 실제로 몇 건 들어갔는지. 프로덕션에서 목록은 2,873개로 받아왔는데
        # 관리자 화면의 테이블 목록에 kr_tickers 가 안 보여, 저장이 됐는지
        # 확인할 방법이 없었다. 이게 0이면 다음 재시작에도 또 밖으로 나간다
        "db_rows": _db_rows,
        "db_error": _db_error,
    }


def _is_stale() -> bool:
    """지금 들고 있는 목록이 갱신할 만큼 묵었는가.

    '언제 적용했는지'가 아니라 '데이터 자체가 언제 것인지'로 판단한다.
    서버가 방금 떴어도 DB 목록이 어제 것이면 묵은 것이다."""
    at = _db_rows_at
    if at is None:
        return True
    try:
        now = datetime.now(at.tzinfo) if at.tzinfo else datetime.now()
        return (now - at).total_seconds() > KR_TICKER_TTL_SEC
    except Exception:
        return True


def refresh_kr_tickers_if_stale() -> bool:
    """주기 작업이 부른다. 묵었을 때만 실제로 받아온다.

    예전에는 서버가 시작할 때 딱 한 번만 확인했다. 재시작이 잦은 환경에서는
    그래도 하루에 몇 번씩 갱신됐지만, 서버가 오래 떠 있으면 신규 상장이 안
    들어오고 상장폐지된 종목이 계속 남았다.

    확인 자체는 공짜다 — 시각만 비교하고 대부분 바로 돌아온다."""
    if not _kr_loaded:
        return False           # 첫 로드가 아직 안 끝났으면 건드리지 않는다
    if not _is_stale():
        return False
    log.info("종목 목록이 오래돼 주기 갱신을 시작합니다")
    return _load_kr_direct()


def _apply(rows: list[dict], prices: dict, source: str):
    """받아온 목록을 메모리에 반영하고 출처를 기록한다"""
    global _kr_db, _kr_loaded, _fdr_price_cache, _kr_source, _kr_loaded_at, _db_rows_at
    # 밖에서 새로 받아온 것이면 데이터 나이는 '지금'이다.
    # DB 에서 읽은 경우는 _load_kr_from_db 가 실제 행 시각으로 다시 덮는다
    _db_rows_at = datetime.now()
    with _lock:
        _kr_db = rows
        if prices:
            _fdr_price_cache = prices
        _kr_loaded = True
        _kr_source = source
        _kr_loaded_at = time.time()


# ── DB (PostgreSQL) ────────────────────────────────────────
def _load_kr_from_db() -> bool:
    """DB에 저장된 목록을 읽는다.

    이 경로에는 FinanceDataReader 도 pykrx 도 필요 없다. 평소 재시작은
    전부 여기서 끝나므로, 무거운 라이브러리를 아예 안 불러도 된다."""
    global _db_rows_at, _db_rows, _db_error
    try:
        from sqlalchemy import select

        from app.db.database import SessionLocal
        from app.models.stock import KrTicker

        with SessionLocal() as db:
            rows = db.execute(select(KrTicker)).scalars().all()
            _db_rows = len(rows)
            if not rows:
                return False
            listing, prices, newest = [], {}, None
            for r in rows:
                listing.append({"s": r.symbol, "n": r.name, "x": r.market, "m": "KR", "c": r.code})
                if r.price:
                    prices[r.symbol] = {
                        "symbol": r.symbol, "name": r.name, "price": r.price,
                        "change": r.change or 0, "change_rate": r.change_rate or 0,
                        "volume": int(r.volume or 0), "market_cap": int(r.market_cap or 0),
                        # 이게 빠져 있어서 재시작마다 시가총액 계산이 통째로
                        # 무너졌다 — 시총 = 현재가 × 상장주식수 다
                        "shares": int(r.shares or 0),
                        "currency": "KRW",
                        "high": r.high or 0, "low": r.low or 0, "open": r.open or 0,
                    }
                if r.updated_at and (newest is None or r.updated_at > newest):
                    newest = r.updated_at
        _apply(listing, prices, "DB")
        log.info(f"DB에서 국내 종목 {len(listing)}개 로드 (시세 {len(prices)}개)")
        health.record_ok("종목목록", detail=f"DB {len(listing)}개")
        _db_rows_at = newest
        _db_error = None
        return True
    except Exception as e:
        # 여기는 debug 로 두지 않는다 — 조용히 실패하던 게 문제의 근원이었다
        _db_error = f"읽기 실패: {type(e).__name__}: {e}"[:200]
        log.warning(f"DB 종목 목록 읽기 실패: {type(e).__name__}: {e}")
        return False


def _save_kr_to_db(rows: list[dict], prices: dict) -> bool:
    """받아온 목록을 DB에 써 둔다. 다음 재시작은 이걸 읽는다."""
    global _db_rows, _db_error
    if not rows:
        return False
    try:
        from app.db.database import SessionLocal
        from app.models.stock import KrTicker

        # 컬럼이 허용하는 글자 수에 맞춰 자른다.
        #
        # market 을 VARCHAR(10) 으로 잡았다가 'KOSDAQ GLOBAL'(13자) 하나 때문에
        # 2,873개 저장이 통째로 실패했다. 컬럼은 늘렸지만, 예상 못 한 값이 또
        # 와도 저장 전체가 무너지지는 않게 여기서 한 번 더 막는다. 길이는
        # 모델에서 읽으므로 컬럼을 바꾸면 자동으로 따라온다.
        _limit = {
            c.name: c.type.length
            for c in KrTicker.__table__.columns
            if getattr(c.type, "length", None)
        }

        def _fit(col: str, v):
            n = _limit.get(col)
            if n and isinstance(v, str) and len(v) > n:
                log.warning(f"kr_tickers.{col} 값이 {len(v)}자로 한도({n}자)를 넘어 잘랐습니다: {v!r}")
                return v[:n]
            return v

        with SessionLocal() as db:
            existing = {r.symbol: r for r in db.query(KrTicker).all()}
            seen = set()
            for it in rows:
                sym = it["s"]
                seen.add(sym)
                p = prices.get(sym) or {}
                vals = {
                    "code": _fit("code", it.get("c", "")),
                    "name": _fit("name", it["n"]),
                    "market": _fit("market", it.get("x", "KOSPI")),
                    "price": p.get("price"), "change": p.get("change"),
                    "change_rate": p.get("change_rate"), "volume": p.get("volume"),
                    "market_cap": p.get("market_cap"),
                    "shares": p.get("shares"),
                    "open": p.get("open"), "high": p.get("high"), "low": p.get("low"),
                }
                row = existing.get(sym)
                if row is None:
                    db.add(KrTicker(symbol=_fit("symbol", sym), **vals))
                else:
                    for k, v in vals.items():
                        setattr(row, k, v)
            # 상장폐지된 종목은 지운다
            for sym, row in existing.items():
                if sym not in seen:
                    db.delete(row)
            db.commit()
        _db_rows, _db_error = len(rows), None
        log.info(f"국내 종목 {len(rows)}개를 DB에 저장")
        return True
    except Exception as e:
        # 조용히 실패하면 재시작마다 다시 밖으로 나가고, 그때마다 실패할 수 있다
        _db_error = f"저장 실패: {type(e).__name__}: {e}"[:200]
        log.error(f"국내 종목 DB 저장 실패 — 다음 재시작에도 외부 조회가 필요합니다: "
                  f"{type(e).__name__}: {e}")
        return False


def _load_kr_from_fdr():
    """FinanceDataReader로 KRX 전체 상장 종목 로드 (가격 포함)"""
    global _kr_db, _kr_loaded, _fdr_price_cache
    try:
        import FinanceDataReader as fdr
        df = fdr.StockListing("KRX")
        if df is None or df.empty:
            return False
        results = []
        prices = {}
        for _, row in df.iterrows():
            code = str(row.get("Code", "")).zfill(6)
            name = str(row.get("Name", "")).strip()
            market = str(row.get("Market", "KOSPI")).strip()
            if not code or not name or len(code) != 6:
                continue
            suffix = ".KS" if market == "KOSPI" else ".KQ"
            sym = f"{code}{suffix}"
            results.append({"s": sym, "n": name, "x": market, "m": "KR", "c": code})
            # 가격 정보도 캐시
            close = row.get("Close", 0)
            if close and float(close) > 0:
                prices[sym] = {
                    "symbol": sym, "name": name, "price": float(close),
                    "change": float(row.get("Changes", 0) or 0),
                    "change_rate": float(row.get("ChagesRatio", 0) or 0),
                    "volume": int(row.get("Volume", 0) or 0),
                    "market_cap": int(row.get("Marcap", 0) or 0),
                    "currency": "KRW",
                    "high": float(row.get("High", 0) or 0),
                    "low":  float(row.get("Low", 0) or 0),
                    "open": float(row.get("Open", 0) or 0),
                }
        if results:
            _apply(results, prices, "FinanceDataReader")
            log.info(f"FDR 한국 종목 {len(results)}개 로드 완료 (가격 {len(prices)}개 캐시)")
            health.record_ok("종목목록", detail=f"FinanceDataReader {len(results)}개")
            _save_kr_to_db(results, prices)
            return True
        log.warning("FDR 응답에서 쓸 수 있는 종목이 0개")
    except ModuleNotFoundError:
        # 이게 프로덕션에서 실제로 벌어진 일이다. requirements.txt 에
        # finance-datareader 를 안 넣어서 1순위가 항상 여기서 죽었고,
        # log.debug 였던 탓에 로그에도 안 남았다
        log.warning("FinanceDataReader 가 설치되지 않았습니다 — requirements.txt 확인 필요")
        health.record_fail("종목목록", "FinanceDataReader 미설치")
    except Exception as e:
        log.warning(f"FDR 종목 목록 실패: {type(e).__name__}: {e}")
        health.record_fail("종목목록", f"FDR {type(e).__name__}")
    return False


def _load_kr_direct() -> bool:
    """KRX 에서 직접 받아온다 — 라이브러리 없이 httpx 요청 두 번.

    이게 1순위인 이유: 메모리를 0MB 쓴다. FinanceDataReader 는 같은 일을
    하면서 약 120MB를 영구히 점유했다(파이썬은 올린 모듈을 못 내려놓는다)."""
    try:
        from app.services.listings import krx_listing
        listing, prices, 출처 = krx_listing.fetch_listing()
        if listing:
            _apply(listing, prices, 출처)
            health.record_ok("종목목록", detail=f"{출처} {len(listing)}개")
            _save_kr_to_db(listing, prices)
            return True
    except Exception as e:
        log.warning(f"KRX 직접 조회 실패: {type(e).__name__}: {e}")
        health.record_fail("종목목록", f"KRX 직접 {type(e).__name__}")
    return False


def _refresh_kr_outside() -> bool:
    """밖에서 새 목록을 받아온다. 가벼운 순서대로 시도한다.

    KRX 직접(0MB) → pykrx(3.7MB) → FinanceDataReader(약 120MB).
    FDR 이 마지막인 이유는 무게 때문이다. 그래도 남겨둔 이유는, 앞의 둘이
    모두 막혔을 때 종목이 115개로 떨어지는 것보다는 낫기 때문이다.
    설치만 되어 있고 import 하지 않으면 메모리는 0MB 다."""
    if _load_kr_direct():
        return True
    log.warning("KRX 직접 조회가 안 돼 pykrx 로 넘어갑니다")
    if _load_kr_from_pykrx_only():
        return True
    log.warning("pykrx 도 안 돼 FinanceDataReader 로 넘어갑니다 (메모리 약 120MB 사용)")
    return _load_kr_from_fdr()


def _load_kr_from_pykrx():
    """DB → KRX 직접 → pykrx → FinanceDataReader → 내장 목록 순으로 시도한다.

    DB를 맨 앞에 둔 이유: 평소 재시작에서 외부 호출도, 무거운 라이브러리도
    필요 없게 만들려는 것이다. DB가 비었거나 오래됐을 때만 밖으로 나간다."""
    global _kr_db, _kr_loaded, _kr_source, _kr_loaded_at

    # 0순위: DB. 신선하면 여기서 끝 — 외부 호출도 라이브러리도 없다
    if _load_kr_from_db():
        if not _is_stale():
            return
        log.info("DB 종목 목록이 오래됐습니다 — 갱신 시도")
        # 갱신은 가벼운 경로만 쓴다. 지난 목록이 이미 있으므로, 굳이
        # 120MB를 써 가며 최신으로 맞출 이유가 없다
        if not _load_kr_direct():
            log.info("갱신 실패 — DB에서 읽은 지난 목록을 그대로 씁니다")
        return

    # 1순위부터: 밖에서 받아온다
    if _refresh_kr_outside():
        return

    # 마지막: 내장 목록. 여기까지 왔다는 것은 115개로 서비스한다는 뜻이다
    _fall_back_to_builtin()


def _load_kr_from_pykrx_only() -> bool:
    """pykrx 로 목록을 받는다. 종목당 이름 조회를 한 번씩 하므로 느리다.

    matplotlib 없이 불러온다 (pykrx_light 참고: 약 120MB 차이). 시세는 주지
    않으므로 목록만 채워진다."""
    try:
        from app.core import pykrx_light
        stock = pykrx_light.stock()
        ymd = (datetime.now() - timedelta(days=1)).strftime("%Y%m%d")
        results = []
        for market in ["KOSPI", "KOSDAQ"]:
            try:
                tickers = stock.get_market_ticker_list(ymd, market=market)
                for ticker in (tickers or []):
                    try:
                        name = stock.get_market_ticker_name(ticker)
                        if name:
                            suffix = ".KS" if market == "KOSPI" else ".KQ"
                            results.append({"s": f"{ticker}{suffix}", "n": name,
                                            "x": market, "m": "KR", "c": ticker})
                    except Exception:
                        continue
            except Exception as e:
                log.warning(f"pykrx {market} 종목 목록 실패: {type(e).__name__}: {e}")
        if results:
            _apply(results, {}, "pykrx")
            log.info(f"pykrx 한국 종목 {len(results)}개 로드 완료")
            health.record_ok("종목목록", detail=f"pykrx {len(results)}개")
            _save_kr_to_db(results, {})
            return True
        log.warning("pykrx 에서 받은 종목이 0개")
    except Exception as e:
        log.warning(f"pykrx 종목 목록 실패: {type(e).__name__}: {e}")
    return False


def _fall_back_to_builtin():
    """어디서도 목록을 못 받았을 때. 115개로 서비스한다는 뜻이고, 그 밖의
    종목은 검색도 시세 조회도 되지 않는다. 조용히 넘기면 안 된다."""
    log.error(
        f"국내 종목 목록을 어디서도 받지 못해 내장 {len(KR_TICKERS_BUILTIN)}개로 동작합니다 "
        "— 그 밖의 종목은 검색·시세 조회가 되지 않습니다"
    )
    health.record_fail("종목목록", f"내장 {len(KR_TICKERS_BUILTIN)}개로 축소 동작")
    _apply(KR_TICKERS_BUILTIN.copy(), {}, "내장")


def get_fdr_price(symbol: str) -> dict | None:
    """FDR 캐시에서 한국 종목 가격 조회"""
    return _fdr_price_cache.get(symbol)


def ensure_kr_loaded():
    global _kr_loaded
    if not _kr_loaded:
        _load_kr_from_pykrx()


def get_kr_db() -> list[dict]:
    ensure_kr_loaded()
    return _kr_db or KR_TICKERS_BUILTIN


def 들고있는_국내() -> list[dict]:
    """이미 읽어 둔 목록 — 새로 받지 않는다(get_kr_db 는 비어 있으면 그 자리에서 받아 와 요청이 기다린다).
    아직 못 읽었으면 내장 목록"""
    return _kr_db or KR_TICKERS_BUILTIN
