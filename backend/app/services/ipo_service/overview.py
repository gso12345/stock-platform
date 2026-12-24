"""화면 값 셈하기 — 무거워서(느린 서버로 2~4초) 뒤에서 미리 셈해 메모리와 DB 에 들고 있는다."""
from __future__ import annotations

import logging
import threading
from datetime import date, datetime, timedelta

from . import store
from .store import _결과수, 기록들
from .validation import _검증, _모델들, _방식대로, 검증_곳
from .values import KST, _d, 새규칙_시작, 오늘

log = logging.getLogger(__name__)


# ── 화면에 줄 것 ───────────────────────────────────────────
def 단계(r: dict, 기준일: date) -> str:
    상장 = _d(r.get("list_date"))
    if r.get("open_price"):
        return "상장"
    if 상장 and 상장 <= 기준일:
        return "상장"
    if 상장:
        return "상장 예정"
    if r.get("sub_ratio") is not None:
        return "청약 완료"
    끝 = _d(r.get("sub_end"))
    if 끝 and 끝 >= 기준일 and r.get("inst_ratio") is not None:
        return "청약 예정"
    if r.get("inst_ratio") is not None:
        return "수요예측 완료"
    return "수요예측 전"


def _다가오는(기록: dict, 기준일: date) -> list:
    """아직 시초가가 없는 최근·앞으로의 공모주. 원천 일정표에서 빠진 것(철회·연기 — gone)은 뺀다."""
    out = []
    for r in 기록.values():
        if r.get("open_price") or r.get("gone"):
            continue
        날짜들 = [d for k in ("list_date", "sub_end", "sub_start", "forecast_date") if (d := _d(r.get(k)))]
        if not 날짜들 or max(날짜들) < 기준일 - timedelta(days=7):
            continue
        out.append(r)
    out.sort(key=lambda r: (_d(r.get("list_date")) or date.max,
                            _d(r.get("sub_start")) or date.max, r.get("name") or ""))
    return out


_예측보관: dict = {}
#: 화면 값 셈하기는 한 번에 하나만 — 동시에 비어 있으면 여럿이 같은 셈을 했다(잠금이 없었다)
_셈중 = threading.Lock()
#: DB 에 남긴 화면 값을 한 번 읽어 봤나 — 없을 때 열 때마다 DB 를 두드리지 않게
_남긴값_읽음 = False
#: ipo_snapshots 에서 화면 값을 담는 줄
화면값_열쇠 = "overview"


def _보관열(기록: dict, 기준일: date) -> tuple:
    """보관한 화면 값이 지금 것인가를 가르는 열 — 기록(다른 기록이면 다르다)·받은 때·판(기록이 바뀌면 오른다)·날"""
    return (id(기록), store._받은때, store._판, 기준일)


def _보관(열: tuple, 값: dict, 지금: dict, 기준일: date) -> None:
    """셈한 화면 값을 메모리에 바꿔 끼우고 DB 에도 남긴다(서버가 다시 떠도 곧바로 주게)"""
    _예측보관.update(열=열, 값=값, 지금=지금)
    _남긴값_쓰기({"값": 값, "지금": 지금, "기준일": 기준일.isoformat(), "저장때": store._저장때})


def _남긴값_꺼내기() -> "dict | None":
    """DB 에 남긴 화면 값 — 서버가 뜬 뒤 한 번만 읽는다"""
    global _남긴값_읽음
    if _남긴값_읽음:
        return None
    _남긴값_읽음 = True
    남긴것 = _남긴값_읽기()
    return 남긴것 if isinstance(남긴것, dict) and isinstance(남긴것.get("값"), dict) else None


def _남긴값_읽기() -> "dict | None":
    try:
        from app.db.database import SessionLocal
        from app.models.stock import IpoSnapshot
        db = SessionLocal()
        try:
            줄 = db.get(IpoSnapshot, 화면값_열쇠)
            return 줄.data if 줄 and isinstance(줄.data, dict) else None
        finally:
            db.close()
    except Exception as e:
        log.debug("공모주 화면 값 읽기 실패: %s", type(e).__name__)
        return None


def _남긴값_쓰기(값: dict) -> None:
    try:
        from app.db.database import SessionLocal
        from app.models.stock import IpoSnapshot
        db = SessionLocal()
        try:
            줄 = db.get(IpoSnapshot, 화면값_열쇠)
            if 줄:
                줄.data, 줄.fetched_at = 값, datetime.utcnow()
            else:
                db.add(IpoSnapshot(key=화면값_열쇠, data=값, fetched_at=datetime.utcnow()))
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()
    except Exception as e:
        log.warning("공모주 화면 값 남기기 실패: %s", type(e).__name__)


def _뒤에서_셈하기() -> None:
    """화면 값을 뒤에서 새로 셈한다 — 이미 셈하는 중이면 안 한다. 화면 요청보다 CPU 를 먼저 쓰지 않게
    낮은 우선순위로(screening 과 같다)"""
    if _셈중.locked():
        return

    def 일():
        from app.core.cpu import 낮은_우선순위
        낮은_우선순위()
        _데우기()
    threading.Thread(target=일, daemon=True, name="ipo-overview").start()


def _한눈에값(기록: dict, 기준일: date) -> tuple:
    """(화면에 줄 값, 지금 쓰는 방식) — 방식마다 걸어가며 맞혀 보느라 무겁다(보관해 두고 쓴다)."""
    검증, 지금 = _검증(기록, 검증_곳, 기준일)
    모델들 = _모델들(기록, 지금)
    다가옴 = [{**_공개(r), "stage": 단계(r, 기준일), "prediction": _방식대로(모델들, r, 기준일, 지금)}
              for r in _다가오는(기록, 기준일)]
    값 = {
        "as_of": datetime.fromtimestamp(store._받은때, KST).isoformat() if store._받은때 else None,
        "upcoming": 다가옴,
        "recent": 검증.pop("rows"),
        "accuracy": 검증,
        "train_since": 새규칙_시작.isoformat(),
        "n_records": len(기록),
        "n_results": _결과수(기록),
        "source": {"name": "38커뮤니케이션", "lists": {k: {"rows": v.get("rows", 0), "reason": v.get("reason", "")}
                                                      for k, v in store._상태.items()}},
    }
    return 값, 지금


def _데우기() -> None:
    """새로 받은 뒤 화면 값을 미리 셈해 둔다 — 그 뒤 처음 여는 사람이 기다리지 않게. 셈하는 동안에도 앞 값을
    그대로 주고, 다 되면 바꿔 끼운다. 이미 지금 것이면 안 셈한다."""
    with _셈중:
        try:
            기록 = 기록들()
            기준일 = 오늘()
            열 = _보관열(기록, 기준일)
            if _예측보관.get("값") and _예측보관.get("열") == 열:
                return
            값, 지금 = _한눈에값(기록, 기준일)
            _보관(열, 값, 지금, 기준일)
        except Exception as e:
            log.warning("공모주 화면 값 미리 셈하기 실패: %s", type(e).__name__)


_공개칸 = ("name", "code", "market", "kind", "forecast_date", "band_low", "band_high",
          "offer_price", "offer_amount", "inst_ratio", "lockup_pct", "sub_start", "sub_end",
          "sub_ratio", "list_date", "underwriter",
          # 상세 페이지에서 읽은 것 — 못 읽었으면 None
          "float_pct", "equal_shares", "sub_accounts", "prop_ratio", "old_pct")


def _공개(r: dict) -> dict:
    return {k: r.get(k) for k in _공개칸}
