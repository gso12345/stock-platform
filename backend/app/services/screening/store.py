"""스크리닝 원천에서 받은 덩어리를 DB 에 남긴다 — 서버가 잠들었다 깨도 곧바로 쓰게.

시장 사진(yf_service._사진_남기기)과 같은 표(screening_snapshots)에 열쇠만 달리 남긴다:

통째로 받는 것 — {"at": 받은 때, "rows": {종목: {칸: 값}}}
  KR_KRX    국내 전 종목 지표·업종·기간 수익률(KRX)
  KR_GIT    국내 산업·누리집·1/3개월 수익률(GitHub 에 올라오는 KRX 표)
  KR_DART   국내 매출·영업이익·순이익·자산·부채·자본(DART — 키가 있을 때)
  US_SEC    미국 매출·순이익·영업이익·EPS·주당배당·현금흐름·자본·부채(SEC)
  US_KO     미국 종목 한글 이름 · 주식 수 · 1년 주당 배당(네이버)
  US_FX     해외 회사 장부 돈의 환율

종목마다 돌아가며 받는 것 — {"at", "idx": [종목 …], "cols": {칸: [값 …]}}(칸별로). 줄마다 칸 이름을 되풀이하지 않아 몇 배 작다.
예전 꼴("rows")로 남은 것도 읽는다
  KR_NAVER  국내 예상 PER·EPS·52주 고저·연간 실적(네이버)
  KR_PX · US_PX · ETF_PX   1년 시세의 지표와 베타
  KR_FIN · US_FIN          야후 연간 재무
  US_Q      해외 예상 EPS·최근 1년 EPS·배당(야후 묶음 호가)
  US_FH     해외 예상 EPS(핀허브 — 야후가 안 준 종목)
  ETF_INFO  ETF 의 PER·총보수·분배금
  ETF_FEE   해외 ETF 의 총보수(네이버 — 야후가 안 준 종목)
"""
from __future__ import annotations

import logging
import math
import time
from datetime import datetime

from app.core.lazy_modules import pd

log = logging.getLogger(__name__)


def 칸별로(df: pd.DataFrame) -> dict:
    """표 → {"idx": [종목 …], "cols": {칸: [값 …]}} — 모르는 값은 None, 다 모르는 칸은 뺀다. 딱 떨어지는 수는 정수로(글자가 짧다)"""
    칸들 = {}
    for 칸 in df.columns:
        값들 = [None if v is None or v != v or v in (math.inf, -math.inf)
              else int(v) if isinstance(v, float) and v.is_integer() and abs(v) < 2 ** 53 else v
              for v in df[칸].tolist()]
        if any(v is not None for v in 값들):
            칸들[칸] = 값들
    return {"idx": [str(s) for s in df.index], "cols": 칸들}


def 표로(값: dict) -> pd.DataFrame:
    """칸별로 의 거꾸로"""
    return pd.DataFrame(값["cols"], index=pd.Index(값["idx"], dtype=object))


def _깨끗이(v):
    """NaN·무한대는 JSON 칸(Postgres)에 못 들어간다 — 비운다"""
    if isinstance(v, float) and not math.isfinite(v):
        return None
    if isinstance(v, dict):
        return {k: _깨끗이(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_깨끗이(x) for x in v]
    return v


def 읽기(열쇠: str) -> tuple[dict | None, float]:
    """(남긴 것, 남긴 때 유닉스 초). 없거나 못 읽으면 (None, 0)"""
    try:
        from app.db.database import SessionLocal
        from app.models.stock import ScreeningSnapshot
        db = SessionLocal()
        try:
            줄 = db.query(ScreeningSnapshot).filter_by(market=열쇠).first()
        finally:
            db.close()
        if not 줄 or not isinstance(줄.data, dict) or not 줄.fetched_at:
            return None, 0.0
        return 줄.data, time.time() - (datetime.utcnow() - 줄.fetched_at).total_seconds()
    except Exception as e:
        log.debug("스크리닝 원천 %s 읽기 실패: %s", 열쇠, type(e).__name__)
        return None, 0.0


def 남기기(열쇠: str, 값: dict) -> bool:
    try:
        from app.db.database import SessionLocal
        from app.models.stock import ScreeningSnapshot
        db = SessionLocal()
        try:
            줄 = db.query(ScreeningSnapshot).filter_by(market=열쇠).first()
            깨끗 = _깨끗이(값)
            if 줄:
                줄.data, 줄.fetched_at = 깨끗, datetime.utcnow()
            else:
                db.add(ScreeningSnapshot(market=열쇠, data=깨끗, fetched_at=datetime.utcnow()))
            db.commit()
            return True
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()
    except Exception as e:
        log.debug("스크리닝 원천 %s 남기기 실패: %s", 열쇠, type(e).__name__)
        return False
