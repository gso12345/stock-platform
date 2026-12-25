"""나스닥 종목 목록 — 요청 한 번으로 미국 상장 전종목의 시세·시가총액·업종·나라·상장한 해."""
import logging
import os
import re
import sys
import threading
import time

import httpx

from app.core import memory
from app.core.cache import cache
from app.core.http import SSL

from . import us_state
from .common import _DB_다시읽기_초
from .us_state import US_ROWS_CK, US_ROWS_TTL, _표_잠금
from .us_table import _아는값_지키기

log = logging.getLogger(__name__)


# ── 전종목 — 나스닥 종목 목록 ──────────────────────────────────
# 해외 순위표는 미국 상장 전종목(약 6,800)을 기준으로 해야 한다. 그런데 표를
# 채우는 길이 야후뿐이었고, 프로덕션에서는 야후 일괄 시세(v7/quote, 인증 토큰
# 필요)가 막혀 spark 로만 받는다(관리자 화면 '해외 순위표 · 야후 spark(v7)').
#   · spark 는 시가총액을 안 준다 — 해외 순위의 첫 탭 '시가총액' 이 서지 못했다
#   · 서버가 뜨면 300종목만 훑고(메모리) 나머지는 30분마다 1,500개씩 이어 훑어,
#     전종목이 차기까지 두 시간이 넘었다. 재배포·재시작마다 300 부터 다시였다
#     — 관리자 화면에 '279/300종목 · 표 352줄' 로 찍힌 것이 그 상태다
#
# 나스닥 종목 목록(screener)은 요청 한 번에 전종목의 가격·등락·거래량·시가총액을
# 준다. 서버가 뜰 때와 장이 하나 끝날 때마다 받아 표를 전종목으로 채운다.
# 같은 응답에서 '주식 수'(시가총액 ÷ 가격)도 구해 두고, 야후 spark 로 받은 지금
# 가격에 곱해 시가총액을 낸다.
#
# 장중에는 이 목록이 오늘 값인지 어제 마감 값인지 여기서 가릴 수 없다. 그래서
# '마지막으로 끝난 장' 의 값으로 넣는다 — 오늘 등락률 순위(한 장끼리만 견준다)
# 에는 야후로 방금 받은 종목만 들어가고, 이 줄들은 장이 끝나 다시 받을 때 든다.
NASDAQ_SCREENER = "https://api.nasdaq.com/api/screener/stocks"
_나스닥_H = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Origin": "https://www.nasdaq.com",
    "Referer": "https://www.nasdaq.com/",
}
#: 못 받았으면 다시 묻기까지(초). 처음 두 번은 나스닥_첫실패쉼 뒤에 다시 묻는다 — 서버가 막 떠 바쁠 때(0.15 CPU) 끊긴
#: 것일 수 있는데, 한 번 끊겼다고 한 시간을 쉬면 그동안 전 종목 표가 안 찬다
나스닥_실패쉼 = int(os.getenv("US_NASDAQ_RETRY_SEC", 3600))
나스닥_첫실패쉼 = 600
#: 장이 끝나고 이만큼 지나서 받는다(분) — 마감 직후에는 목록이 덜 고쳐져 있을 수 있다
나스닥_마감여유분 = 30
_나스닥_시도때 = 0.0
_나스닥_실패수 = 0           # 잇달아 못 받은 수(받으면 0)
_주식수_불러옴 = False
_나스닥_자물쇠 = threading.Lock()


def _나스닥수(v) -> "float | None":
    """'$227.52' · '3,456,789,000,000.00' · '-0.537%' → 수. 'NA'·빈칸은 None."""
    글 = str(v or "").replace("$", "").replace(",", "").replace("%", "").strip()
    try:
        return float(글)
    except ValueError:
        return None


_이름꼬리 = re.compile(
    r"\s+(?:Class [A-Z]\s+)?(?:Common Stock|Common Shares|Ordinary Shares?|"
    r"American Depositary Shares?|American Depository Shares?|Depositary Shares?)\b.*$", re.I)


def 나스닥_목록_읽기(j) -> list:
    """나스닥 종목 목록 응답 → 표의 줄 모양(가격이 있는 것만).

    download=true 면 data.rows, 아니면 data.table.rows 에 줄이 온다. 우선주·
    클래스는 'BRK/B' 처럼 오는데 우리(야후) 꼴은 'BRK-B' 다. 이름 끝의
    'Common Stock' 같은 꼬리는 뗀다."""
    if not isinstance(j, dict):
        return []
    data = j.get("data") or {}
    줄들 = data.get("rows") or (data.get("table") or {}).get("rows") or []
    out = []
    for z in 줄들:
        if not isinstance(z, dict):
            continue
        sym = str(z.get("symbol") or "").strip().upper().replace("/", "-").replace("^", "-")
        가격 = _나스닥수(z.get("lastsale"))
        if not sym or not 가격 or 가격 <= 0:
            continue
        cap = _나스닥수(z.get("marketCap"))
        거래량 = _나스닥수(z.get("volume")) or 0
        이름 = _이름꼬리.sub("", str(z.get("name") or "")).strip() or sym
        out.append({
            "symbol": sym, "name": 이름, "price": 가격,
            "change": _나스닥수(z.get("netchange")) or 0,
            "change_rate": _나스닥수(z.get("pctchange")) or 0,
            "volume": int(거래량), "amount": 가격 * 거래량,
            "market_cap": cap if cap and cap > 0 else 0,
        })
    return out


def 나스닥_분류_읽기(j) -> dict:
    """나스닥 종목 목록 응답 → {심볼: (업종, 산업, 국가)} — 스크리닝의 섹터·산업·국가 칸.

    순위표의 줄에는 넣지 않는다. 표의 줄은 야후 시세로 자주 덮이는데(_아는값_지키기 는 시가총액·
    이름만 지킨다) 그때 이 칸들이 사라진다. 그래서 따로 둔다(나스닥_분류)."""
    if not isinstance(j, dict):
        return {}
    data = j.get("data") or {}
    줄들 = data.get("rows") or (data.get("table") or {}).get("rows") or []
    out = {}
    for z in 줄들:
        if not isinstance(z, dict):
            continue
        sym = str(z.get("symbol") or "").strip().upper().replace("/", "-").replace("^", "-")
        칸 = tuple(sys.intern(str(z.get(k) or "").strip()) for k in ("sector", "industry", "country"))
        if sym and any(칸):
            out[sym] = 칸
    return out


def 나스닥_상장해_읽기(j) -> dict:
    """나스닥 종목 목록 응답 → {심볼: 상장한 해}. 스크리닝이 새로 상장한 종목(첫 연간 공시 전이라 재무 칸이 빈다 —
    스페이스X·SK하이닉스 ADR)을 알린다"""
    if not isinstance(j, dict):
        return {}
    data = j.get("data") or {}
    줄들 = data.get("rows") or (data.get("table") or {}).get("rows") or []
    out = {}
    for z in 줄들:
        if not isinstance(z, dict):
            continue
        sym = str(z.get("symbol") or "").strip().upper().replace("/", "-").replace("^", "-")
        해 = str(z.get("ipoyear") or "").strip()
        if sym and len(해) == 4 and 해.isdigit():
            out[sym] = int(해)
    return out


#: {심볼: (업종, 산업, 국가)} — 나스닥 전종목을 받을 때 채운다. 비었으면 DB 에서 한 번 읽는다
_나스닥_분류: dict = {}
_나스닥_분류_읽음 = False
#: {심볼: 상장한 해} — 분류와 같이 받고 같은 줄에 남긴다
_나스닥_상장해: dict = {}
_나스닥_상장해_읽음 = False


def _분류_db(쓰기: "dict | None" = None, 상장해: "dict | None" = None, 칸: str = "classes") -> dict:
    """DB(ranking_snapshots 의 'US_CLS' 줄)에서 읽거나(칸 — 'classes' 분류, 'ipo_years' 상장한 해) 쓴다.
    실패하면 빈 것."""
    from datetime import datetime

    from app.db.database import SessionLocal
    from app.models.stock import RankingSnapshot
    db = SessionLocal()
    try:
        줄 = db.get(RankingSnapshot, "US_CLS")
        if 쓰기 is None:
            if 줄 and isinstance(줄.data, dict) and isinstance(줄.data.get(칸), dict):
                if 칸 == "ipo_years":
                    return {k: int(v) for k, v in 줄.data[칸].items() if isinstance(v, int)}
                return {k: tuple(v) for k, v in 줄.data[칸].items() if isinstance(v, list)}
            return {}
        값 = {"classes": {k: list(v) for k, v in 쓰기.items()}, "ipo_years": dict(상장해 or {}), "source": "nasdaq"}
        if 줄:
            줄.data, 줄.fetched_at = 값, datetime.utcnow()
        else:
            db.add(RankingSnapshot(market="US_CLS", data=값, fetched_at=datetime.utcnow()))
        db.commit()
        return 쓰기
    except Exception as e:
        db.rollback()
        log.debug("나스닥 분류 DB 실패: %s", type(e).__name__)
        # 읽다가 실패한 것은 '없다' 가 아니다 — None 이면 부르는 쪽이 조금 뒤에 다시 읽는다
        return None if 쓰기 is None else {}
    finally:
        db.close()
#: 마지막으로 DB 읽기에 실패한 때 — 그 뒤 _DB_다시읽기_초 동안은 다시 안 읽는다(요청마다 DB 를 두드리지 않게)
_분류_실패때 = {"classes": -1e9, "ipo_years": -1e9}


def 나스닥_분류() -> dict:
    """{심볼: (업종, 산업, 국가)}. 이 프로세스에서 아직 안 받았으면 DB 에 남긴 것을 쓴다."""
    global _나스닥_분류, _나스닥_분류_읽음
    if not _나스닥_분류 and not _나스닥_분류_읽음 and time.monotonic() - _분류_실패때["classes"] >= _DB_다시읽기_초:
        값 = _분류_db()
        if 값 is None:
            _분류_실패때["classes"] = time.monotonic()
        else:
            _나스닥_분류_읽음 = True
            _나스닥_분류 = 값
    return _나스닥_분류


def 나스닥_상장해() -> dict:
    """{심볼: 상장한 해}. 이 프로세스에서 아직 안 받았으면 DB 에 남긴 것을 쓴다."""
    global _나스닥_상장해, _나스닥_상장해_읽음
    if not _나스닥_상장해 and not _나스닥_상장해_읽음 and time.monotonic() - _분류_실패때["ipo_years"] >= _DB_다시읽기_초:
        값 = _분류_db(칸="ipo_years")
        if 값 is None:
            _분류_실패때["ipo_years"] = time.monotonic()
        else:
            _나스닥_상장해_읽음 = True
            _나스닥_상장해 = 값
    return _나스닥_상장해


def 마친장(now_utc=None) -> "tuple":
    """마지막으로 끝난 미국 정규장 — (그날, 마감 시각 유닉스 초).

    마감(16:00 ET) 뒤 나스닥_마감여유분 이 지나야 그날 장이 '끝난' 것으로 본다.
    휴장일(공휴일)은 모른다 — 그날을 끝난 장으로 볼 뿐, 값은 그 전 장 그대로다."""
    from datetime import datetime as _dt
    from datetime import time as _t
    from datetime import timedelta as _td
    from datetime import timezone as _tz

    from app.services.market.market_hours import _et_now
    et = _et_now(now_utc or _dt.now(_tz.utc))
    날 = et.date()
    if et.weekday() >= 5 or et.time() < _t(16, 나스닥_마감여유분):
        날 -= _td(days=1)
    while 날.weekday() >= 5:
        날 -= _td(days=1)
    마감 = _dt(날.year, 날.month, 날.day, 16, 0, tzinfo=et.tzinfo)
    return 날, int(마감.timestamp())


def _나스닥_쌓기(줄들: list, 마감: int) -> int:
    """전종목 줄을 표에 넣는다. 야후로 받은 더 새 값(같은 장이나 뒤 장)이 있으면 그
    가격은 두고 모르는 시가총액만 채운다. 표의 줄 수를 돌려준다."""
    with _표_잠금:
        표 = cache.get(US_ROWS_CK) or cache.get_stale(US_ROWS_CK) or []
        모음 = {r["symbol"]: r for r in 표 if r.get("symbol")}
        for z in 줄들:
            z = {**z, "regular_time": 마감}
            옛 = 모음.get(z["symbol"])
            if 옛 and (옛.get("regular_time") or 0) >= 마감:
                if not 옛.get("market_cap") and (n := us_state._주식수.get(z["symbol"])) and 옛.get("price"):
                    모음[z["symbol"]] = {**옛, "market_cap": n * 옛["price"]}
                continue
            모음[z["symbol"]] = _아는값_지키기(옛, z)
        cache.set(US_ROWS_CK, list(모음.values()), US_ROWS_TTL)
    return len(모음)


def _주식수_db(쓰기: "dict | None" = None) -> "tuple[dict, float]":
    """DB(ranking_snapshots 의 'US_SHARES' 줄)에서 읽거나 쓴다."""
    from datetime import datetime
    from datetime import timezone as _tz

    from app.db.database import SessionLocal
    from app.models.stock import RankingSnapshot
    db = SessionLocal()
    try:
        줄 = db.get(RankingSnapshot, "US_SHARES")
        if 쓰기 is None:
            if 줄 and isinstance(줄.data, dict) and 줄.data.get("shares"):
                at = 줄.fetched_at.replace(tzinfo=_tz.utc).timestamp() if 줄.fetched_at else 0.0
                return dict(줄.data["shares"]), at
            return {}, 0.0
        값 = {"shares": 쓰기, "source": "nasdaq"}
        if 줄:
            줄.data, 줄.fetched_at = 값, datetime.utcnow()
        else:
            db.add(RankingSnapshot(market="US_SHARES", data=값, fetched_at=datetime.utcnow()))
        db.commit()
        return 쓰기, time.time()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def 나스닥_챙기기() -> int:
    """전종목 목록을 준비한다. 이번에 받아 표에 넣은 줄 수(안 받았으면 0).

    · 처음 부르면 DB 의 주식 수부터 읽는다 — 받기 전에도 시가총액을 낼 수 있게
    · 이 프로세스에서 아직 안 받았거나 장이 하나 더 끝났으면 받는다. 못 받으면
      한동안(처음 두 번은 나스닥_첫실패쉼, 그 뒤로는 나스닥_실패쉼) 다시 묻지 않는다
    순위표를 쌓기 전에 부른다(뒤에서 도는 일이라 받는 동안 기다려도 된다)."""
    global _나스닥_시도때, _나스닥_실패수, _주식수_불러옴, _나스닥_분류, _나스닥_상장해
    from app.core import health
    if not _나스닥_자물쇠.acquire(blocking=False):
        return 0                       # 다른 쪽이 받는 중
    try:
        if not _주식수_불러옴:
            _주식수_불러옴 = True
            try:
                있던것, _ = _주식수_db()
                if 있던것:
                    us_state._주식수 = 있던것
            except Exception as e:
                log.debug("주식 수 읽기 실패: %s", type(e).__name__)
        장, 마감 = 마친장()
        쉼 = min(나스닥_첫실패쉼, 나스닥_실패쉼) if _나스닥_실패수 <= 2 else 나스닥_실패쉼
        if us_state._나스닥_장 == 장 or time.time() - _나스닥_시도때 < 쉼:
            return 0
        if not memory.has_headroom("해외 전종목(나스닥 목록)", 더쓸mb=25):
            return 0
        _나스닥_시도때, _나스닥_실패수 = time.time(), _나스닥_실패수 + 1       # 다 받으면 아래에서 0 으로
        try:
            r = httpx.get(NASDAQ_SCREENER, params={"tableonly": "true", "download": "true"},
                          headers=_나스닥_H, timeout=30, verify=SSL)
        except Exception as e:
            health.record_fail("해외 전종목(나스닥)", f"연결 실패({type(e).__name__})")
            return 0
        if r.status_code != 200:
            health.record_fail("해외 전종목(나스닥)", f"HTTP {r.status_code}")
            return 0
        try:
            j = r.json()
            줄들 = 나스닥_목록_읽기(j)
            분류 = 나스닥_분류_읽기(j)
            상장해 = 나스닥_상장해_읽기(j)
        except Exception:
            줄들, 분류, 상장해 = [], {}, {}
        r = j = None
        if len(분류) >= 500:
            _나스닥_분류, _나스닥_상장해 = 분류, 상장해
            _분류_db(분류, 상장해)
        if len(줄들) < 500:
            health.record_fail("해외 전종목(나스닥)", f"목록이 비었거나 모양이 바뀜({len(줄들)}종목)")
            return 0
        us_state._주식수 = {z["symbol"]: z["market_cap"] / z["price"] for z in 줄들 if z["market_cap"]}
        try:
            _주식수_db(us_state._주식수)
        except Exception as e:
            log.debug("주식 수 남기기 실패: %s", type(e).__name__)
        표줄수 = _나스닥_쌓기(줄들, 마감)
        # 쉼은 못 받았을 때만이다 — 받았으면 다음 장이 끝나는 대로 받는다
        us_state._나스닥_장, us_state._나스닥_줄수, _나스닥_시도때, _나스닥_실패수 = 장, len(줄들), 0.0, 0
        health.record_ok("해외 전종목(나스닥)", None,
                         f"{len(줄들):,}종목 · {장.month}/{장.day} 장 · 순위표 {표줄수:,}줄")
        return len(줄들)
    finally:
        _나스닥_자물쇠.release()
