"""일봉 다루기 — 여러 셈(가치 위치·팩터 백테스트)이 같이 쓰는 작은 것.

주가예측 메뉴를 지우면서(사용자: "주가예측메뉴 완전히 삭제(가치 위치 기능만 종목상세탭에 추가)") 그 예측 셈 파일
(services/predict/forecast)에 있던 것을 여기로 옮겼다 — 가치 위치와 팩터 백테스트가 빌려 쓰고 있었다.
"""
from __future__ import annotations

import math
from typing import Optional

from app.core.lazy_modules import np


def 종가정리(봉들: Optional[list]) -> tuple[list[str], np.ndarray]:
    """일봉 → (날짜들, 종가들). 날짜 차례로 세우고, 같은 날은 마지막 것, 비었거나 0 이하인 종가는 뺀다"""
    표: dict[str, float] = {}
    for b in 봉들 or []:
        if not isinstance(b, dict):
            continue
        d = str(b.get("date") or "")[:10]
        try:
            c = float(b.get("close"))
        except (TypeError, ValueError):
            continue
        if d and math.isfinite(c) and c > 0:
            표[d] = c
    날들 = sorted(표)
    return 날들, np.array([표[d] for d in 날들], dtype=float)
