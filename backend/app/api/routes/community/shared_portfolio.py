"""글에 붙은 포트폴리오 — 종목마다 비중만 담는다. 수량과 평균단가는 글쓴이가 함께 보이기로 고른 글에만 담는다.

비중 셈은 화면의 utils/sharedPortfolioWeights.ts(종목별비중)와 같다. 화면이 비중을 보내지 않은 글(예전에 쓴 글 포함)은
여기서 낸다."""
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
    수량, 평단, 지금값 = _수(종목.get("shares")), _수(종목.get("avg_price")), _수(종목.get("current_price"))
    입력환율 = _수(종목.get("input_exchange_rate")) or 환율
    해외 = 종목.get("market") in _해외
    if 지금값 > 0:
        return 지금값 * (입력환율 if 해외 else 1) * 수량
    배수 = 입력환율 if 종목.get("currency") == "USD" else (환율 if 해외 else 1)
    return 평단 * 배수 * 수량


def 비중으로(종목들: list[dict], 환율: Optional[float] = None) -> list[dict]:
    """[{symbol, market, name, asset_class, weight}] — 같은 종목은 합치고 큰 것부터. 비중은 0~1 이고 더하면 1 이다."""
    보낸비중 = bool(종목들) and all(_수(i.get("weight")) > 0 for i in 종목들)
    환율 = 환율 or (0.0 if 보낸비중 else _지금환율())
    모음: dict[str, dict] = {}
    for i in 종목들:
        몫 = _수(i.get("weight")) if 보낸비중 else _값(i, 환율)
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
    환율 = _지금환율()
    전체 = sum(_값(i, 환율) for i in 종목들) or 1.0
    return [{**{k: i.get(k) for k in (*_남길칸, *_금액칸)}, "weight": round(_값(i, 환율) / 전체, 6)} for i in 종목들]


def 보일것(담긴글: dict) -> Optional[list[dict]]:
    """화면에 보낼 목록 — 금액을 보이기로 한 글이 아니면 비중만.

    shares·avg_price 는 비워 보낸다(0) — 비중을 모르는 예전 화면이 열려 있는 동안에도 깨지지 않는다."""
    종목들 = [i for i in (담긴글.get("portfolio") or []) if isinstance(i, dict)]
    if not 종목들:
        return None
    if 담긴글.get("portfolio_amounts"):
        return 종목들
    return [{**c, "shares": 0, "avg_price": 0} for c in 비중으로(종목들)] or None
