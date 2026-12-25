"""글에 붙은 포트폴리오 — 종목마다 비중만 담는다. 수량과 평균단가는 글쓴이가 함께 보이기로 고른 글에만 담는다.

비중은 글을 쓰는 화면이 지금 시세로 셈해 보낸다(hooks/community/useSharedPortfolio.ts) — 글쓴이가 미리 본 것과 올라간 것이
같다. 비중이 없는 글(예전에 쓴 글)은 적혀 있는 수량과 값으로 여기서 낸다."""
from typing import Optional

from .content import _plain

_해외 = ("US", "ETF")
#: 비중과 함께 늘 남기는 것
_남길칸 = ("symbol", "market", "name", "asset_class")
_금액칸 = ("shares", "avg_price", "currency", "input_exchange_rate", "current_price")


def _지금환율() -> float:
    from app.services.portfolio.portfolio_snapshot import _환율
    return _환율() or 1400.0


def _수(값) -> float:
    try:
        v = float(값 or 0)
        return v if v == v and abs(v) != float("inf") else 0.0
    except (TypeError, ValueError):
        return 0.0


def _값(종목: dict, 환율: float) -> float:
    """원화로 얼마어치인가 — 그때 시세가 있으면 시세로, 없으면(현금·시세 없는 종목) 평균단가로"""
    수량, 평단, 지금값 = _수(종목.get("shares")), _수(종목.get("avg_price")), _수(종목.get("current_price"))
    입력환율 = _수(종목.get("input_exchange_rate")) or 환율
    해외 = 종목.get("market") in _해외
    if 지금값 > 0:
        return 지금값 * (입력환율 if 해외 else 1) * 수량
    # 평균단가는 적은 통화 그대로다 — 해외 종목도 원화로 적을 수 있다
    통화 = 종목.get("currency") or ("USD" if 해외 else "KRW")
    return 평단 * (입력환율 if 통화 == "USD" else 1) * 수량


def _몫들(종목들: list[dict], 환율: Optional[float] = None) -> list[float]:
    보낸비중 = [_수(i.get("weight")) for i in 종목들]
    if all(몫 > 0 for 몫 in 보낸비중):
        return 보낸비중
    환율 = 환율 or _지금환율()
    return [_값(i, 환율) for i in 종목들]


def 비중으로(종목들: list[dict], 환율: Optional[float] = None) -> list[dict]:
    """[{symbol, market, name, asset_class, weight}] — 같은 종목은 합치고 큰 것부터. 비중은 0~1 이고 더하면 1 이다."""
    모음: dict[str, dict] = {}
    for i, 몫 in zip(종목들, _몫들(종목들, 환율)):
        if 몫 <= 0:
            continue
        칸 = 모음.setdefault(str(i.get("symbol")), {**{k: i.get(k) for k in _남길칸}, "weight": 0.0})
        칸["weight"] += 몫
    전체 = sum(c["weight"] for c in 모음.values())
    if 전체 <= 0:
        return []
    return [{**c, "weight": round(c["weight"] / 전체, 6)}
            for c in sorted(모음.values(), key=lambda c: -c["weight"])]


def 담을것(보낸것, 금액도: bool) -> Optional[list[dict]]:
    """저장할 목록. 금액도 — 글쓴이가 수량·평균단가까지 보이기로 골랐나."""
    종목들 = _plain(보낸것) or []
    if not 종목들:
        return None
    if not 금액도:
        return 비중으로(종목들) or None
    몫들 = _몫들(종목들)
    전체 = sum(몫들) or 1.0
    return [{**{k: i.get(k) for k in (*_남길칸, *_금액칸)}, "weight": round(몫 / 전체, 6)} for i, 몫 in zip(종목들, 몫들)]


def 보일것(담긴글: dict) -> Optional[list[dict]]:
    """화면에 보낼 목록 — 금액을 보이기로 한 글이 아니면 비중만.

    shares·avg_price 는 비워 보낸다(0) — 비중을 모르는 예전 화면이 열려 있는 동안에도 깨지지 않는다."""
    종목들 = [i for i in (담긴글.get("portfolio") or []) if isinstance(i, dict)]
    if not 종목들:
        return None
    if 담긴글.get("portfolio_amounts"):
        return 종목들
    return [{**c, "shares": 0, "avg_price": 0} for c in 비중으로(종목들)] or None
