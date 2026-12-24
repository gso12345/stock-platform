"""종목별 기록 — 여러 목록을 이름으로 합쳐 메모리와 DB(ipo_snapshots)에 쌓는다.

_기록·_판·_상태·_받은때 는 통째로 바뀐다 — 들여오지 말고 store._기록 처럼 거쳐 읽고 쓴다."""
from __future__ import annotations

import logging
import threading
from datetime import date, datetime, timezone

from .values import _d, 새규칙_시작, 열쇠, 오늘, 종류

log = logging.getLogger(__name__)


# ── 기록 합치기 ────────────────────────────────────────────
def 합치기(기록: dict, 줄들: list) -> dict:
    """줄마다 그 종목 기록에 덮어쓴다 — 값이 있는 칸만(없는 칸이 알던 값을 지우지 않게). 원천 목록에 다시 보이면
    '일정표에서 빠짐' 표시(gone — _빠진것_표시)를 뗀다."""
    for r in 줄들:
        k = 열쇠(r.get("name"))
        if not k:
            continue
        옛 = dict(기록.get(k) or {"name": r["name"], "kind": 종류(r["name"])})
        옛.pop("gone", None)
        for f, v in r.items():
            if v is not None and v != "":
                옛[f] = v
        기록[k] = 옛
    return 기록


#: 원천의 일정표와 그 표의 날짜 칸 — 상장 전 공모주가 여기서 빠지면 공모를 철회했거나 미룬 것이다(_빠진것_표시)
_일정목록 = {"수요예측일정": "forecast_date", "청약": "sub_start"}
#: 한 일정표에서 받은 범위 안의 공모주가 이만큼 넘게 빠졌으면 철회가 아니라 표를 잘못 읽은 것으로 본다(그 표는 안 쓴다)
빠짐_한도 = 1 / 3


def _본것(목록: str, 줄들: list) -> "tuple[set, date | None]":
    """일정표 한 번 받은 것 → (본 종목 열쇠들, 받은 줄들의 가장 이른 날짜). 원천 목록은 최근 날짜부터라, 그 날짜
    뒤의 공모주는 아직 일정표에 있다면 이번에 받은 쪽들 안에 있어야 한다."""
    날짜들 = [d for r in 줄들 if (d := _d(r.get(_일정목록[목록])))]
    return {열쇠(r.get("name")) for r in 줄들}, (min(날짜들) if 날짜들 else None)


def _빠진것_표시(기록: dict, 본것: dict) -> list:
    """본것: 일정표 → _본것. 상장 전인데, 그 종목의 날짜가 받은 범위 안인 일정표 모두에서 빠졌으면 gone(빠진 날)을
    단다 — 원천은 철회·연기한 공모주를 일정표에서 지운다. 씨앤엠·제이앤티지가 2026-11-11 수요예측 뒤 상장을 철회했는데
    받아 둔 일정(청약 11/12~13)이 남아, 공모주 메뉴에 '확정 공모가가 나오면 예측해요' 로 청약 날까지 떠 있었고 청약 아침
    알림·달력에도 남았다. 다시 보이면 합치기가 뗀다. 범위 안의 3분의 1 넘게 빠진 표는 잘못 읽은 것으로 보고 안 쓴다.
    새로 단 공모주 이름들"""
    def 범위안(r: dict, 칸: str, 처음: date) -> bool:
        return not r.get("open_price") and bool((d := _d(r.get(칸))) and d >= 처음)

    믿을표 = {}
    for 목록, (열쇠들, 처음) in 본것.items():
        if not 열쇠들 or 처음 is None:
            continue
        안 = [k for k, r in 기록.items() if not r.get("gone") and 범위안(r, _일정목록[목록], 처음)]
        if 안 and sum(k not in 열쇠들 for k in 안) <= 빠짐_한도 * len(안):
            믿을표[목록] = (열쇠들, 처음)
    새로 = []
    for k, r in list(기록.items()):
        if r.get("gone") or r.get("open_price"):
            continue
        볼 = [열쇠들 for 목록, (열쇠들, 처음) in 믿을표.items() if 범위안(r, _일정목록[목록], 처음)]
        if 볼 and all(k not in 열쇠들 for 열쇠들 in 볼):
            기록[k] = {**r, "gone": 오늘().isoformat()}      # 새 dict — 받기 전 기록(_기록)과 나눠 쓰는 줄을 고치지 않게
            새로.append(r.get("name"))
    return 새로


def _코드붙이기(기록: dict) -> None:
    """상장한 종목에 코드·시장을 붙인다(종목 화면으로 이어 주려고)."""
    try:
        from app.services.listings.ticker_service import get_kr_db
        이름표 = {열쇠(t["n"]): t for t in get_kr_db() if t.get("n") and t.get("c")}
    except Exception:
        return
    for r in 기록.values():
        if not r.get("code") and (t := 이름표.get(열쇠(r.get("name")))):
            r["code"], r["market"] = t["c"], t.get("x")


# ── 저장 ──────────────────────────────────────────────────
_기록: "dict | None" = None
_받은때: float = 0.0
_상태: dict = {}          # 목록별 {"rows", "reason", "at"}
_갱신중 = False
_시도때: float = 0.0       # 마지막으로 받으러 간 때(성공·실패 모두)
_자물쇠 = threading.Lock()
#: 기록이 메모리에서 바뀔 때마다 하나씩 올린다 — 보관한 화면 값(_예측보관)이 지금 기록으로 셈한 것인가.
#  예전엔 바뀔 때마다 보관한 값을 비웠다(clear) — 그 뒤 처음 연 사람이 화면 값을 통째로 셈하는 동안 기다렸다
_판 = 0
#: 기록을 DB 에 마지막으로 남긴 때(DB 의 fetched_at) — 서버가 다시 떠도 같은 값이라, DB 에 남긴 화면 값이
#  그 기록으로 셈한 것인지 견줄 수 있다
_저장때: float = 0.0


def _db_읽기() -> "tuple[dict, float, dict]":
    try:
        from app.db.database import SessionLocal
        from app.models.stock import IpoSnapshot
        db = SessionLocal()
        try:
            줄 = db.get(IpoSnapshot, "records")
            if 줄 and isinstance(줄.data, dict):
                at = 줄.fetched_at.replace(tzinfo=timezone.utc).timestamp() if 줄.fetched_at else 0.0
                return dict(줄.data.get("records") or {}), at, dict(줄.data.get("status") or {})
        finally:
            db.close()
    except Exception as e:
        log.debug("공모주 기록 읽기 실패: %s", type(e).__name__)
    return {}, 0.0, {}


def _db_쓰기(기록: dict, 상태: dict) -> None:
    try:
        from app.db.database import SessionLocal
        from app.models.stock import IpoSnapshot
        db = SessionLocal()
        try:
            global _저장때
            줄 = db.get(IpoSnapshot, "records")
            값 = {"records": 기록, "status": 상태}
            그때 = datetime.utcnow()
            if 줄:
                줄.data, 줄.fetched_at = 값, 그때
            else:
                db.add(IpoSnapshot(key="records", data=값, fetched_at=그때))
            db.commit()
            _저장때 = 그때.replace(tzinfo=timezone.utc).timestamp()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()
    except Exception as e:
        log.warning("공모주 기록 남기기 실패: %s", type(e).__name__)


def 기록들() -> dict:
    """메모리에 든 기록. 처음 부를 때 DB 에서 읽는다."""
    global _기록, _받은때, _상태, _저장때
    if _기록 is None:
        with _자물쇠:
            if _기록 is None:
                _기록, _받은때, _상태 = _db_읽기()
                _저장때 = _받은때          # DB 의 fetched_at 그대로
    return _기록


def _결과수(기록: dict) -> int:
    return sum(1 for r in 기록.values()
               if r.get("kind") == "normal" and r.get("open_price") and r.get("offer_price")
               and (d := _d(r.get("list_date"))) and d >= 새규칙_시작)
