"""스크리닝 사진 — 시장마다 마지막으로 찍은 줄들. 서버가 다시 떠도 쓰게 DB(ScreeningSnapshot)에도 남긴다."""
from __future__ import annotations

import math
import os
import threading
import time

from app.services.market.yahoo_crumb import 되는중인가 as 요약_되는중인가

from .income import 흐름_칸
from .screening_row import 스크리닝줄_판

# ── 스크리닝 사진 (YFinanceService.스크리닝_전체 참고) ──────────
#: 시장 → (줄들, 찍은 시각)
_스크리닝_사진: dict[str, tuple[list, float]] = {}
_스크리닝_잠금들: dict[str, threading.Lock] = {}
_스크리닝_새로찍는중: set[str] = set()
_스크리닝_시작잠금 = threading.Lock()
#: 사진이 아예 없어 처음 짓는 중인 시장 → {"줄들": 받은 줄, "받은": 물어본 수, "전체": 종목 수, "끝": Event}.
#: 시장 전체를 받는 데 0.15 CPU 로 1~3분 걸린다 — 그동안 받은 줄부터 화면에 보여 준다
_스크리닝_짓기: dict[str, dict] = {}
#: 처음 짓다가 한 줄도 못 받은 때(야후가 막혔다). 잠깐 다시 짓지 않는다 — 막힌 곳을 두드리지 않게
_스크리닝_실패: dict[str, float] = {}
SCREEN_FAIL_COOLDOWN = 120
#: 사진이 없을 때 짓기 시작한 요청이 기다려 주는 시간(초). 그 안에 다 못 지으면 받은 줄부터 돌려준다 —
#  시총 큰 종목부터 묻으므로 5초면 위쪽 수십 곳은 받는다
SCREEN_FIRST_WAIT = float(os.getenv("SCREEN_FIRST_WAIT_SEC", 5))
#: 이보다 오래된 DB 사진은 안 쓴다 — 재무는 분기마다, 가격은 매일 바뀐다
SCREEN_SNAPSHOT_MAX_AGE = 7 * 86400


def _스크리닝_잠금(market: str) -> threading.Lock:
    return _스크리닝_잠금들.setdefault(market, threading.Lock())


#: 종목마다 통째로 받는 일은 시장을 가리지 않고 한 번에 하나만 — 미국·국내·ETF 를 겹쳐 받으면
#  동시에 묻는 수가 세 배가 된다
_스크리닝_한시장씩 = threading.Semaphore(1)
#: 통째로 찍어 봤는데 한 줄도 못 받아(야후가 막혔다) 사진이 여전히 옛것이면 이만큼 쉬고 다시 — 안 쉬면 물을 때마다 시장 전체를
#: 다시 묻는다
SCREEN_FULL_RETRY = 1800
_통째_해본때: "dict[str, float]" = {}
#: 새 목록에서 빠진 종목(어제 거래대금 60위 안이던 ETF)의 줄도 받은 지 이만큼은 둔다. 서버가 막 떠 미국 시세표가 앞쪽
#: 몇백 곳뿐일 때 목록을 고르면 SCHD·JEPI 처럼 그 표에 아직 없는 ETF 의 줄이 통째로 사라졌다(운영, 2026-12-24)
SCREEN_ROW_KEEP = 86400


def _마지막_통째(줄들: list) -> float:
    """사진을 마지막으로 종목마다 통째로 받은 때 — 줄이 받은 때(scanned_at) 중 가장 늦은 것.
    가장 이른 것으로 하면 계속 못 받는 종목 하나 때문에 5분마다 시장 전체를 다시 받는다."""
    return max((float(r.get("scanned_at") or 0) for r in 줄들), default=0.0)


def _요약이_밀렸나(줄들: list) -> bool:
    """재무·배수가 옛 셈인 줄이 절반을 넘는데 이제 야후 요약이 되나 — 되면 6시간을 기다리지 않고 새로 찍는다. 막혀 있으면
    아니다: 다시 찍어도 1년 시세만 되풀이해 받는다"""
    if not 요약_되는중인가():
        return False
    return sum(r.get("v") != 스크리닝줄_판 for r in 줄들) * 2 > len(줄들)


def _사진_읽기(market: str) -> "tuple[list, float] | None":
    """DB 에 남겨 둔 사진. 없거나 너무 오래됐거나 못 읽으면 None."""
    try:
        from datetime import datetime

        from app.db.database import SessionLocal
        from app.models.stock import ScreeningSnapshot
        db = SessionLocal()
        try:
            줄 = db.query(ScreeningSnapshot).filter_by(market=market).first()
        finally:
            db.close()
        if not 줄 or not 줄.data or not 줄.fetched_at:
            return None
        지난초 = (datetime.utcnow() - 줄.fetched_at).total_seconds()
        if 지난초 > SCREEN_SNAPSHOT_MAX_AGE:
            return None
        return list(줄.data), time.time() - 지난초
    except Exception:
        return None


def _사진_남기기(market: str, 줄들: list) -> None:
    """사진을 DB 에 남긴다. 실패해도 조용히 — 메모리에는 이미 있다."""
    if not 줄들:
        return
    try:
        from datetime import datetime

        from app.db.database import SessionLocal
        from app.models.stock import ScreeningSnapshot
        깨끗 = [{k: (None if isinstance(v, float) and not math.isfinite(v) else v) for k, v in r.items()}
                for r in 줄들]
        db = SessionLocal()
        try:
            줄 = db.query(ScreeningSnapshot).filter_by(market=market).first()
            if 줄:
                줄.data, 줄.fetched_at = 깨끗, datetime.utcnow()
            else:
                db.add(ScreeningSnapshot(market=market, data=깨끗, fetched_at=datetime.utcnow()))
            db.commit()
        except Exception:
            db.rollback()
        finally:
            db.close()
    except Exception:
        pass


def _흐름_잇기(market: str, 줄들: list) -> None:
    """지난 사진의 줄에 붙여 둔 연간 흐름을 새 줄로 옮긴다. 시세는 30분마다 새로 받지만
    연간 재무는 분기마다 바뀌어 흐름_수명 동안 다시 물을 일이 없다 — 사진(DB 에도 남는다)이
    그 사이 보관함 노릇을 한다."""
    지난 = (_스크리닝_사진.get(market) or ([], 0.0))[0]
    있던 = {r.get("symbol"): r for r in 지난 if r.get("fin_at")}
    for r in 줄들:
        p = 있던.get(r.get("symbol"))
        if p and not r.get("fin_at"):
            for k in 흐름_칸:
                if k in p:
                    r[k] = p[k]


def 스크리닝_사진_비우기() -> None:
    """메모리와 DB 의 사진을 모두 버린다 (검사용). 뒤에서 찍던 것이 있으면 끝나기를 잠깐 기다린다 —
    안 그러면 앞 검사가 시작한 일이 다음 검사의 사진을 덮는다."""
    끝 = time.time() + 10
    while _스크리닝_새로찍는중 and time.time() < 끝:
        time.sleep(0.02)
    _스크리닝_사진.clear()
    _스크리닝_실패.clear()
    _통째_해본때.clear()
    try:
        from app.db.database import SessionLocal
        from app.models.stock import ScreeningSnapshot
        db = SessionLocal()
        try:
            db.query(ScreeningSnapshot).delete()
            db.commit()
        finally:
            db.close()
    except Exception:
        pass
