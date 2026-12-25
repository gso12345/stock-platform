"""해외 순위와 전종목 표를 DB 에 남기고, 서버가 다시 뜨면 그것부터 깐다."""
import logging
import threading
import time

from app.core import memory
from app.core.cache import cache

from . import us_state
from .common import _DB_다시읽기_초, ALLOWED_CATEGORIES, US_SNAPSHOT_EVERY, _순위사진_쓰기
from .us_state import US_ROWS_CK, US_ROWS_TTL, US_SORTED_TTL, _표_잠금, _확인한것, 전종목_채움
from .us_table import _표에_쌓기

log = logging.getLogger(__name__)


# ── 마지막 해외 순위를 DB 에 남긴다 ─────────────────────────────
#: 이만큼은 쌓인 표로 만든 순위만 남긴다 — 재시작 직후 얇은 표로 만든 순위가
#: 좋은 사진을 덮어쓰지 않게
US_SNAPSHOT_MIN_ROWS = 300
_사진_남긴때 = 0.0
_사진_불러옴 = False
_사진_실패때 = [-1e9]


def _순위사진_남기기(모두: dict) -> None:
    global _사진_남긴때
    지금 = time.time()
    # DB 에 있는 것을 읽기 전에는 쓰지 않는다 — 재시작 직후 얇은 표로 만든
    # 순위가 남겨 둔 좋은 순위를 읽히기도 전에 덮지 않게
    if not _사진_불러옴 or 지금 - _사진_남긴때 < US_SNAPSHOT_EVERY:
        return
    _사진_남긴때 = 지금
    # DB 왕복을 부르는 쪽(갱신은 async 다)의 이벤트 루프에서 하지 않는다
    threading.Thread(target=_순위사진_쓰기, args=("US", 모두), daemon=True).start()


def 해외순위_사진_불러오기() -> bool:
    """DB 에 남긴 마지막 해외 순위를 캐시에 깐다(프로세스당 한 번).

    해외 순위표는 메모리에만 있어, 서버가 다시 뜨면 훑기가 표를 다시 쌓을
    때까지(그동안 야후가 막혀 있으면 계속) 해외 순위 카드가 비었다. 남겨 둔
    순위를 곧바로 보여 준다 — 줄마다 '언제 장의 값인지(as_of)' 가 실려 있어
    화면이 'M/D HH:MM 기준' 으로 알린다.

    표가 비어 있으면 그 종목들로 표도 채운다. 시가총액을 아는 줄이 생겨서,
    야후 일괄 시세가 막혀 spark(시가총액 없음)로만 받을 때도 시가총액 순위가
    선다."""
    global _사진_불러옴
    if _사진_불러옴 or time.monotonic() - _사진_실패때[0] < _DB_다시읽기_초:
        return False
    try:
        from app.db.database import SessionLocal
        from app.models.stock import RankingSnapshot
        db = SessionLocal()
        try:
            줄 = db.get(RankingSnapshot, "US")
        finally:
            db.close()
    except Exception as e:
        # 읽다가 실패한 것은 '없다' 가 아니다 — 조금 뒤에 다시 읽는다(예전엔 이 프로세스 내내 안 읽었다, 점검)
        log.debug("해외 순위 사진 읽기 실패: %s", type(e).__name__)
        _사진_실패때[0] = time.monotonic()
        return False
    _사진_불러옴 = True
    if not 줄 or not isinstance(줄.data, dict) or not 줄.data:
        return False
    for c, 줄들 in 줄.data.items():
        if c in ALLOWED_CATEGORIES and 줄들 and not cache.get(f"rank:us:{c}"):
            cache.set(f"rank:us:{c}", 줄들, US_SORTED_TTL)
    if not (cache.get(US_ROWS_CK) or cache.get_stale(US_ROWS_CK)):
        모음: dict = {}
        for 줄들 in 줄.data.values():
            for r in 줄들 or []:
                if r.get("symbol"):
                    모음[r["symbol"]] = {k: v for k, v in r.items() if k not in ("rank", "as_of")}
        if 모음:
            cache.set(US_ROWS_CK, list(모음.values()), US_ROWS_TTL)
    log.info("해외 순위 사진을 깔았다 (%s)", ", ".join(f"{c} {len(v)}" for c, v in 줄.data.items()))
    return True


# ── 전 종목 표도 DB 에 남긴다 ────────────────────────────────
# 위의 사진은 순위마다 100위까지뿐이다. 표(US_ROWS)는 메모리에만 있어 서버가 다시 뜨면 빈손에서 다시 쌓는다. 나스닥
# 목록이 오면 한 번에 차지만, 안 오면 10분마다 1,500개씩이라 1만여 종목이 차는 데 한 시간이 넘는다. 그동안 스크리닝 해외
# 탭과 관심종목 지표에는 앞쪽 종목만 있었다(운영에서 확인: 뜬 지 17분에 1,315종목 — S&P500 과 A~C 로 시작하는 종목).
# 찬 만큼 남겨 두고, 다시 뜨면 그것부터 깐다. 가격은 훑기가 이어서 새것으로 바꾼다.
전종목_열쇠 = "US_ALL"
전종목_칸 = ("symbol", "name", "price", "change", "change_rate", "volume", "market_cap", "regular_time", "kind")
#: 표가 이만큼 늘 때마다 남긴다. 그대로면 전종목_간격(초)마다 — 가격만 새것으로 바뀐다(한 번에 1MB 남짓)
전종목_늘어난수 = 300
전종목_간격 = 3 * 3600
#: 마지막 체결이 가장 새 줄보다 이만큼(초) 묵은 줄은 안 남긴다 — 상장폐지된 회사가 시가총액 순위에 계속 서지 않게
전종목_묵은줄 = 7 * 86400
#: 남긴 지 이만큼(초) 지난 표는 안 깐다 — 열흘 넘게 묵은 가격을 지금 것처럼 보이느니 다시 쌓는다
전종목_못쓸때 = 10 * 86400
#: '다 찼다(full)' 의 뜻이 바뀌면 올린다 — 옛 판의 표는 깔되 다 찬 것으로 안 믿는다(2: 훑던 자리가 목록 끝에 닿은 것이 아니라
#: 모든 종목을 확인한 것)
전종목_판 = 2
_전종목_잠금 = threading.Lock()
_전종목_읽음 = False
_전종목_실패때 = [-1e9]
#: 마지막으로 남긴(또는 깐) 때의 표 줄 수 · 남긴 때(유닉스 초) · 그때 전 종목이 다 찼었나
_전종목_남긴것 = {"수": 0, "때": 0.0, "다참": False}


def _전종목_싸기(rows: list[dict]) -> list[list]:
    """표 → 남길 꼴. 체결 때를 모르는 줄(묵었는지 가릴 수 없다)과 보기용 줄은 뺀다"""
    import math
    산것 = [r for r in rows if r.get("symbol") and r.get("price") and not r.get("_demo") and (r.get("regular_time") or 0) > 0]
    if not 산것:
        return []
    선 = max(r["regular_time"] for r in 산것) - 전종목_묵은줄
    # NaN·무한대는 JSON 칸(Postgres)에 못 들어간다 — 한 값 때문에 통째로 못 남긴다
    return [[None if isinstance(v, float) and not math.isfinite(v) else v for v in map(r.get, 전종목_칸)]
            for r in 산것 if r["regular_time"] >= 선]


def _전종목_풀기(값) -> list[dict]:
    """남긴 꼴 → 표의 줄. 모양이 다르면 빈 것"""
    if not isinstance(값, dict) or not isinstance(값.get("rows"), list) or not isinstance(값.get("cols"), list):
        return []
    out = []
    for z in 값["rows"]:
        r = dict(zip(값["cols"], z))
        if not r.get("symbol") or not r.get("price"):
            continue
        if not r.get("kind"):
            r.pop("kind", None)
        out.append({**r, "amount": r["price"] * (r.get("volume") or 0), "_demo": False})
    return out


def 해외_전종목_깔기() -> bool:
    """DB 에 남긴 전 종목 표를 지금 표 밑에 깐다(프로세스당 한 번). 깔았으면 True.

    DB 를 읽으므로 이벤트 루프에서 부르지 않는다. 같이 부른 쪽은 다 깔 때까지 기다린다 — 덜 깔린 표로 스크리닝 표를
    짓지 않게. 메모리가 빠듯하거나 DB 를 못 읽었으면 표시하지 않는다(다음에 다시 본다)."""
    global _전종목_읽음
    if _전종목_읽음:
        return False
    with _전종목_잠금:
        if _전종목_읽음 or time.monotonic() - _전종목_실패때[0] < _DB_다시읽기_초:
            return False
        if not memory.has_headroom("해외 전종목(남긴 표 깔기)", 더쓸mb=15):
            return False
        try:
            from app.db.database import SessionLocal
            from app.models.stock import RankingSnapshot
            db = SessionLocal()
            try:
                줄 = db.get(RankingSnapshot, 전종목_열쇠)
                값 = 줄.data if 줄 else None
            finally:
                db.close()
        except Exception as e:
            log.debug("해외 전종목 표 읽기 실패: %s", type(e).__name__)
            _전종목_실패때[0] = time.monotonic()
            return False
        줄들 = _전종목_풀기(값)
        지난초 = time.time() - float(값.get("at") or 0) if 줄들 else 0.0
        if not 줄들 or 지난초 > 전종목_못쓸때:
            _전종목_읽음 = True
            return False
        with _표_잠금:
            표 = _표에_쌓기(cache.get(US_ROWS_CK) or cache.get_stale(US_ROWS_CK) or [], 지난표=줄들)
            cache.set(US_ROWS_CK, 표, US_ROWS_TTL)
        다찬표 = bool(값.get("full")) and 값.get("v") == 전종목_판
        _전종목_남긴것.update(수=len(표), 때=float(값["at"]), 다참=다찬표)
        us_state._이어갈곳 = int(값.get("cursor") or 0)
        if 지난초 < 86400:             # 하루 안의 표다 — 여기 든 종목은 서둘러 훑지 않고 평소 간격으로 새로 받는다
            us_state._한바퀴 = us_state._한바퀴 or 다찬표
            if not us_state._한바퀴:
                _확인한것.update(r["symbol"] for r in 줄들)
        _전종목_읽음 = True
        log.info("해외 전종목 표를 깔았다 — %d종목(%.0f분 전 것), 표 %d줄", len(줄들), 지난초 / 60, len(표))
        return True


def _전종목_남기기(rows: list[dict]) -> bool:
    """전 종목 표를 DB 에 남긴다 — 표가 늘었거나 이제 다 찼으면 곧바로, 아니면 전종목_간격마다. 남겼으면 True.
    남겨 둔 것을 깔기 전에는 안 쓴다 — 막 떠 얇은 표가 다 찬 표를 덮지 않게"""
    앞, 찼나, 지금 = _전종목_남긴것, 전종목_채움(), time.time()
    if not _전종목_읽음:
        return False
    if (len(rows) < 앞["수"] + 전종목_늘어난수 and (앞["다참"] or not 찼나) and 지금 - 앞["때"] < 전종목_간격):
        return False
    줄들 = _전종목_싸기(rows)
    if len(줄들) < US_SNAPSHOT_MIN_ROWS:
        return False
    값 = {"at": 지금, "cols": list(전종목_칸), "rows": 줄들, "cursor": max(us_state._us_cursor, us_state._이어갈곳), "full": 찼나,
          "v": 전종목_판}
    try:
        from datetime import datetime

        from app.db.database import SessionLocal
        from app.models.stock import RankingSnapshot
        db = SessionLocal()
        try:
            # 있던 것을 읽지 않고 바로 덮는다 — 1MB 를 헛되이 받아 오지 않게
            칸들 = {"data": 값, "fetched_at": datetime.utcnow()}
            if not db.query(RankingSnapshot).filter_by(market=전종목_열쇠).update(칸들, synchronize_session=False):
                db.add(RankingSnapshot(market=전종목_열쇠, **칸들))
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()
    except Exception as e:
        log.debug("해외 전종목 표 남기기 실패: %s", type(e).__name__)      # 다음 회차에 다시 남긴다
        return False
    앞.update(수=len(rows), 때=지금, 다참=찼나)
    return True
