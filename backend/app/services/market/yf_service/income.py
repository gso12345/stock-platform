"""손익계산서 읽기 — 야후가 줄 이름을 바꾸거나 뺀 것을 메우고, 매출·EPS 의 연간 흐름을 낸다."""
from __future__ import annotations

import math
from typing import Optional

from app.core.lazy_modules import pd
from app.core.utils import safe_float as _safe

#: 연간 재무 흐름(4년 매출·EPS 막대와 3년 성장률)이 줄에 붙는 칸. fin_at 은 받은 때
흐름_칸 = ("fin_years", "rev_hist", "eps_hist", "rev_cagr_3y", "eps_cagr_3y", "eps_basis", "fin_at", "fin_v")
#: 흐름을 셈하는 법의 판 — 예전 판으로 받아 둔 흐름은 흐름_수명을 기다리지 않고 다시 받는다. 2: 매출을 총매출로(되살린_총매출)
흐름_판 = 2
#: 연간 재무는 분기마다 바뀐다 — 시세처럼 30분마다 물을 일이 없어 이만큼 둔다(초)
흐름_수명 = 7 * 86400


def _연평균성장(값들: list) -> Optional[float]:
    """3년 전 → 마지막 해 연평균 성장률(%). 어느 한쪽이라도 없거나 0 이하면 모른다 —
    적자에서 흑자로 돌아선 것은 성장률로 말할 수 없다"""
    if len(값들) < 4:
        return None
    처음, 끝 = 값들[-4], 값들[-1]
    if 처음 is None or 끝 is None or 처음 <= 0 or 끝 <= 0:
        return None
    return round(((끝 / 처음) ** (1 / 3) - 1) * 100, 1)


def _옛판흐름(r: dict) -> bool:
    """예전 판(흐름_판)으로 받아 둔 흐름인가 — 흐름_수명(7일)을 기다리지 않고 다시 받는다. 받을 때 늘 판을 단다(빈
    흐름이어도) — 한 번 다시 받으면 끝난다"""
    return bool(r.get("fin_at")) and r.get("fin_v") != 흐름_판


def _어림주식수(r: dict) -> "float | None":
    """EPS 를 어림할 지금 주식 수 — 시가총액 ÷ 시세. 장부 돈이 달러가 아니면(TSMC·ADR) 안 낸다 — 장부 돈
    순이익을 시세 1주(ADR)로 나누면 돈도 주식도 어긋난다. 시세가 달러가 아니어도 안 낸다"""
    시총, 시세 = r.get("market_cap"), r.get("price")
    if r.get("fin_currency") not in (None, "USD") or r.get("currency") not in (None, "USD"):
        return None
    try:
        시총, 시세 = float(시총), float(시세)
    except (TypeError, ValueError):
        return None
    return 시총 / 시세 if 시총 > 0 and 시세 > 0 and math.isfinite(시총 / 시세) else None


#: 야후 손익계산서 줄 이름 — 앞의 것부터 찾는다. 2026-12 야후가 'Total Revenue'·EPS(Diluted·Basic)·'EBITDA'·(국내)
#: 'Gross Profit' 줄을 빼고 'Operating Revenue'·'Normalized EBITDA'·'Cost Of Revenue' 만 준다(확인: AAPL·NVDA·JPM·
#: 삼성전자·SK하이닉스·NAVER·KB금융). 재무제표(_yf_financials)와 지표 이력(metrics)이 'Total Revenue' 만 찾아
#: 모든 종목의 매출이 비었다 — 손익계산서 그래프·표에 매출이 안 나왔다(사용자: "손익계산서에 매출이 안나옴")
야후줄 = {
    "매출": ("Total Revenue", "Operating Revenue"),
    "매출원가": ("Cost Of Revenue", "Reconciled Cost Of Revenue"),
    "매출총이익": ("Gross Profit",),
    "영업이익": ("Operating Income", "Total Operating Income As Reported"),
    "순이익": ("Net Income", "Net Income Common Stockholders",
              "Net Income From Continuing Operation Net Minority Interest"),
    "EBIT": ("EBIT",),
    "EBITDA": ("EBITDA", "Normalized EBITDA"),
    "EPS": ("Diluted EPS", "Basic EPS"),
    "이자비용": ("Interest Expense", "Interest Expense Non Operating"),
}


def 야후값(표, 이름들, 칸) -> Optional[float]:
    """표(줄 = 항목, 칸 = 기간)에서 이름들 가운데 그 칸에 값이 있는 첫 줄의 값. NaN·무한·없음은 다음 이름으로,
    다 없으면 None — 앞 이름의 줄이 있어도 그 해만 비었으면 뒤 이름으로 메운다"""
    if 표 is None or getattr(표, "empty", True):
        return None
    for 이름 in 이름들:
        if 이름 not in 표.index:
            continue
        try:
            v = float(표.at[이름, 칸])
        except Exception:
            continue
        if math.isfinite(v):
            return v
    return None


#: 'Operating Revenue' 와 되살린 총매출이 이만큼은 달라야(비율) 다른 것으로 본다 — 그 안쪽은 반올림·작은 기타 수익이다
총매출_어긋남 = 0.02


def 되살린_총매출(영업수익: dict, 영업이익: dict, 총비용: dict) -> "tuple[dict, bool]":
    """야후의 세 줄({기간: 수}) → ({기간: 총매출}, 영업수익과 어긋난 기간이 있나).

    야후가 'Total Revenue' 를 빼서(2026-12) 'Operating Revenue' 를 매출로 읽는데, 둘이 다른 회사가 있다 — 세금·환급을 빼기
    전의 판매액이거나(필립모리스 2.3배·노보노디스크 2.4배·비자 1.3배) 매출의 한 갈래다(쿠팡 0.76배·델타항공 0.83배). 야후의
    영업이익은 총매출 − 총비용이라, 더하면 총매출이 되돌아온다. 1,400곳을 재 보니(2026-12-24) 연간이 어긋난 회사는 되살린 쪽이
    야후 상세의 매출과 같았고(연간·최근 1년), 분기만 어긋난 회사도 발표한 매출과 같았다(스냅 2025년 4분기 17.2억 달러 — 야후
    줄은 22.3억). 총비용을 안 주는 은행·보험은 되살릴 수 없다 — 빈 것"""
    합 = {날: v for 날 in 영업수익 if 날 in 영업이익 and 날 in 총비용 and (v := 영업이익[날] + 총비용[날]) > 0}
    어긋난 = {날 for 날, v in 합.items() if abs(영업수익[날] / v - 1) > 총매출_어긋남}
    return {날: v if 날 in 어긋난 else 영업수익[날] for 날, v in 합.items()}, bool(어긋난)


def 야후손익(표, 칸) -> dict:
    """한 기간의 손익 — 매출·영업이익·순이익·매출총이익·EBIT·EBITDA·EPS·이자비용(없으면 None).
    매출총이익 줄이 없으면 매출 − 매출원가(국내 종목은 이제 그 줄을 안 준다)"""
    값 = {k: 야후값(표, 이름들, 칸) for k, 이름들 in 야후줄.items()}
    if 값["매출총이익"] is None and 값["매출"] is not None and 값["매출원가"] is not None:
        값["매출총이익"] = 값["매출"] - 값["매출원가"]
    return 값


def 연간흐름(표, 주식수: "float | None" = None) -> dict:
    """야후 연간 손익계산서(줄 = 항목, 칸 = 회계연도 끝) → {fin_years, rev_hist, eps_hist,
    rev_cagr_3y, eps_cagr_3y, eps_basis}. 오래된 해부터, 값이 없는 해는 None(막대 자리를 비운다).

    참고한 스크리너는 10년 막대를 그리지만 야후는 연간 손익을 4년치쯤만 준다 — 있는 만큼 그린다.
    5년 성장률도 그래서 못 낸다.

    야후는 이제 연간 손익에 EPS 줄(Diluted·Basic EPS)을 안 준다(2026-12 확인: AAPL·MSFT·JPM 모두 매출은
    'Operating Revenue', 순이익은 'Net Income Common Stockholders' 뿐). 그래서 미국 EPS 3년 성장률이 전 종목
    비었다(점검). EPS 줄이 없으면 해마다 보통주 순이익 ÷ 지금 주식 수(주식수 — 시가총액 ÷ 시세)로 어림한다 —
    표가 알파벳 같은 회사에 쓰는 어림과 같고(table.원천에서_낸값), 성장률은 순이익의 성장률이 된다(자사주
    매입으로 주식 수가 준 몫은 빠진다). 어림했으면 eps_basis='implied'(화면이 '순이익 ÷ 지금 주식 수로 어림')"""
    if 표 is None or getattr(표, "empty", True):
        return {}
    해들 = sorted(표.columns, key=lambda c: pd.Timestamp(c))

    def 줄(이름들):
        for 이름 in 이름들:
            if 이름 in 표.index:
                return [_safe(표.at[이름, c]) for c in 해들]
        return [None] * len(해들)

    매출 = 줄(("Total Revenue", "Operating Revenue"))
    if "Total Revenue" not in 표.index:
        되살린, 어긋남 = 되살린_총매출(*({c: v for c, v in zip(해들, 줄((이름,))) if v is not None}
                                  for 이름 in ("Operating Revenue", "Operating Income", "Total Expenses")))
        if 어긋남:
            매출 = [되살린.get(c) for c in 해들]
    eps = 줄(("Diluted EPS", "Basic EPS"))
    어림 = False
    if all(v is None for v in eps) and 주식수 and 주식수 > 0:
        순익 = 줄(("Diluted NI Availto Com Stockholders", "Net Income Common Stockholders"))
        if any(v is not None for v in 순익):
            eps, 어림 = [None if v is None else v / 주식수 for v in 순익], True
    # 야후는 맨 앞(가장 오래된) 해를 비워 두기도 한다 — 앞쪽의 빈 해만 뺀다(가운데를 빼면
    # '3년 전' 이 4년 전이 된다)
    시작 = next((i for i in range(len(해들)) if 매출[i] is not None or eps[i] is not None), None)
    if 시작 is None:
        return {}
    해들, 매출, eps = 해들[시작:], 매출[시작:], eps[시작:]
    return {
        "fin_years": [pd.Timestamp(c).year for c in 해들],
        "rev_hist": [None if v is None else round(v) for v in 매출],
        "eps_hist": [None if v is None else round(v, 2) for v in eps],
        "rev_cagr_3y": _연평균성장(매출),
        "eps_cagr_3y": _연평균성장(eps),
        # 늘 싣는다 — 다음에 받은 흐름에 진짜 EPS 가 있으면 지난번 '어림' 표시를 지워야 한다(r.update)
        "eps_basis": "implied" if 어림 else None,
    }
