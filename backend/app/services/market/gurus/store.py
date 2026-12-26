"""받아 둔 자료 — 메모리의 값들과, 그것을 DB(GuruSnapshot)에서 읽고 쓰기.

여기 값(_자료·_티커표·_분할증거·_수익률)은 통째로 바꿔 끼운다. 다른 파일은 들여오지 말고 store._자료 처럼 거쳐 읽는다 —
들여오면(from .store import _자료) 바꿔 끼우기 전의 옛것을 계속 본다."""
from __future__ import annotations

import logging
import threading
from datetime import datetime

from .people import _대가

log = logging.getLogger(__name__)


#: 분할 증거(split_evidence 가 채운다) —
#  {"key": 그때의 공시들, "at": 받은 때(초), "sec": {"cusip|앞|지금": [배, 다덮음]}, "yahoo": {"cusip|앞|지금": 배}}
_분할증거: dict = {}
_자료: "dict[str, dict] | None" = None     # 대가 id → 저장한 값
#: CUSIP 에 대해 아는 것 — {"ftd": {CUSIP: [티커, 설명]}, "miss": {못 찾은 CUSIP: 때}, "seen": {훑은 반달: 때}, "v": 판,
#:  "alias": {새 번호: 옛 번호}(번호가 바뀐 종목 — 분기별 흐름에서 옛 분기를 찾는다),
#:  "live": {"at": 때, "yms": [본 반달], "off": {거래가 끊긴 CUSIP: 1}}(tickers.티커_다시보기)}
_티커표: dict = {"ftd": {}, "miss": {}}
_자물쇠 = threading.Lock()
_상태: dict = {"reason": "", "failed": [], "at": None, "needs_contact": False}
_판 = [0]
_화면캐시: dict = {}
#: 대가 id → 분기별 흐름 {"periods": {분기: {"filed", "total", "count", "w": {cusip: 비중}, "src"}}} (DB 'flow:<id>').
#: 받는 쪽은 사본을 고친 뒤 통째로 바꿔 끼운다 — 화면이 읽는 도중에 바뀌지 않게
_흐름: dict[str, dict] = {}
#: 공시 뒤 수익률 {"at": 잰 때(초), "seen": {id: 그때의 공시일}, "gurus": {id: {"period", "since", "asof", "ret",
#: "cover", "spy"}}} (DB 'returns'). 바꿀 때는 통째로 바꿔 끼운다
_수익률: dict = {}


def _db_읽기() -> "tuple[dict, dict] | None":
    """저장한 대가들·CUSIP→티커 표를 읽는다. 분할 증거(splits)는 _분할증거 에 넣는다. DB 에 못 닿았으면 None — '아직 받은
    것이 없다'(빈 것)와 다르다. 빈 것으로 알면 다 있는 자료를 SEC 에서 처음부터 다시 받고, 그동안 화면이 빈다"""
    global _분할증거, _수익률
    자료, 표 = {}, {"ftd": {}, "miss": {}}
    try:
        from app.db.database import SessionLocal
        from app.models.stock import GuruSnapshot
        db = SessionLocal()
        try:
            for 줄 in db.query(GuruSnapshot).all():
                if not isinstance(줄.data, dict):
                    continue
                if 줄.key == "tickers":
                    표 = {**줄.data, **{k: dict(줄.data.get(k) or {}) for k in ("ftd", "miss", "seen", "alias")}}
                elif 줄.key.startswith("guru:") and 줄.key[5:] in _대가:
                    자료[줄.key[5:]] = 줄.data
                elif 줄.key == "splits":
                    _분할증거 = dict(줄.data)
                elif 줄.key.startswith("flow:") and 줄.key[5:] in _대가:
                    _흐름[줄.key[5:]] = 줄.data
                elif 줄.key == "returns":
                    _수익률 = dict(줄.data)
        finally:
            db.close()
    except Exception as e:
        log.warning("투자 대가 기록 읽기 실패: %s", type(e).__name__)
        return None
    return 자료, 표


def _db_쓰기(열쇠: str, 값: dict) -> None:
    try:
        from app.db.database import SessionLocal
        from app.models.stock import GuruSnapshot
        db = SessionLocal()
        try:
            줄 = db.get(GuruSnapshot, 열쇠)
            그때 = datetime.utcnow()
            if 줄:
                줄.data, 줄.fetched_at = 값, 그때
            else:
                db.add(GuruSnapshot(key=열쇠, data=값, fetched_at=그때))
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()
    except Exception as e:
        log.warning("투자 대가 기록 남기기 실패: %s", type(e).__name__)
