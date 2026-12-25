"""빈 칸의 까닭 — 스크리닝 표가 '—' 대신 적는 낱말.

사용자: "스크리닝에 안나오는 지표 없도록 해줘". 받을 수 있는 값은 다 받는다(prices · statements · quotes). 그래도 비는 칸은 못 받은 것이
아니라 값이 없는 것이다 — 적자 회사의 PER, 은행의 유동비율, 상장한 지 석 달 된 종목의 1년 수익률. 그런 칸에는 까닭을 적는다.
아직 안 물어본 칸은 '받는 중' 이다(서버가 큰 종목부터 돌아가며 묻는다 — service.돌아가며)."""
from __future__ import annotations

import math

from .columns import (
    틀린PER,
    달수칸,
    물은보수,
    물은예상,
    물은재무,
    물은정보,
    물음칸,
    받은정보,
    베타달수,
    이익없음,
    잠식칸,
)

적자, 적자예상, 흑자예상, 추정없음 = "적자", "적자 예상", "흑자 예상", "추정 없음"
흑자전환, 적자전환, 적자지속, 역성장 = "흑자 전환", "적자 전환", "적자 지속", "역성장"
자본잠식, 순현금, 매출없음 = "자본잠식", "순현금", "매출 없음"
공시전, 해당없음, 자료없음, 받는중 = "첫 공시 전", "해당 없음", "자료 없음", "받는 중"
한달미만, 석달미만, 일년미만, 세해미만 = "1개월 미만", "3개월 미만", "1년 미만", "3년 미만"

#: 1년 시세의 종가가 이보다 적으면 상장한 지 1년이 안 됐다(prices.일년_최소거래일 과 같은 수)
_일년날수 = 235
#: 시세에서 나오는 칸 → (종가가 며칠치 있어야 나오나, 모자랄 때의 낱말)
_시세칸들 = {"rsi": (15, 한달미만), "return_1m": (22, 한달미만), "return_3m": (64, 석달미만), "return_1y": (_일년날수, 일년미만),
         "pct_from_52w_high": (1, 일년미만), "pct_from_52w_low": (1, 일년미만)}


def _수(v) -> float | None:
    return float(v) if isinstance(v, (int, float)) and math.isfinite(v) else None


def _값들(값들) -> list:
    return [_수(v) for v in 값들] if isinstance(값들, list) else []


class _형편:
    """한 종목의 사정 — 칸마다 까닭을 고를 때 본다. r 은 표의 한 줄(안쪽 칸까지), 줄은 화면에 보낼 꼴"""

    def __init__(self, r: dict, 줄: dict):
        def 수(칸: str) -> float | None:
            return _수(r.get(칸))
        self.r, self.줄, self.수 = r, 줄, 수
        self.물음 = int(수(물음칸) or 0)
        self.종가수, self.달수 = 수("_종가수"), 수(달수칸)
        self.갓상장 = self.종가수 is not None and 0 < self.종가수 < _일년날수
        self.eps, self.순이익, self.매출 = 수("eps"), 수("earnings"), 수("revenue")
        self.선행 = 수("forward_eps")

    def 재무있나(self) -> bool:
        return self.순이익 is not None or self.매출 is not None or self.수("_자본") is not None

    def 재무없음(self) -> str | None:
        """재무를 물어봤는데 그 값이 없다. 아직 안 물었으면 모름"""
        if not self.물음 & 물은재무:
            return None
        return 공시전 if self.갓상장 and not self.재무있나() else 자료없음

    def 나뉘지않음(self) -> str | None:
        """재무상태표는 있는데(자산으로 낸 ROA 가 있다) 그 줄이 없다 — 은행·보험·리츠는 유동자산이나 EBITDA 를 따로 적지 않는다"""
        return 해당없음 if self.물음 & 물은재무 and self.수("roa") is not None else self.재무없음()

    def 그밖(self) -> str | None:
        """시가총액·배당·업종 — 여러 곳에서 오는 값이라, 재무든 정보든 물어봤는데 비었으면 없는 것이다"""
        return 자료없음 if self.물음 & (물은재무 | 물은정보) else None

    def 나라(self) -> str | None:
        """나스닥 목록에 없으면 예상 PER 을 물을 때 같이 묻는다"""
        return 자료없음 if self.물음 & 물은예상 and self.물음 & 물은재무 else None

    # ── 칸마다 ──────────────────────────────────────────
    def per(self) -> str | None:
        이익 = self.eps or self.순이익                  # EPS 0 은 반올림된 것일 수 있다 — 순이익으로 가른다
        if 이익 == 0 or (이익 is None and self.eps == 0):
            return 해당없음                              # 이익도 손실도 없다
        return self.재무없음() if 이익 is None else 적자 if 이익 < 0 else self.재무없음()

    def forward_per(self) -> str | None:
        배수 = self.수("forward_per")
        if (self.선행 is not None and self.선행 <= 0) or (배수 is not None and 배수 <= 0):
            return 적자예상
        return 추정없음 if self.물음 & 물은예상 else None

    def forward_eps_growth(self) -> str | None:
        if self.선행 is None:
            return self.forward_per()
        if self.eps is None:
            return self.재무없음()
        return 흑자예상 if self.선행 > 0 else 적자예상

    def pbr(self) -> str | None:
        자본 = self.수("_자본")
        if self.수(잠식칸) or (자본 is not None and 자본 <= 0):
            return 자본잠식
        return self.재무없음()

    def peg_ratio(self) -> str | None:
        if self.줄.get("per") is None:
            return self.per()
        성장들 = [v for 칸 in ("eps_cagr_3y", "forward_eps_growth") if (v := self.수(칸)) is not None]
        if 성장들:
            return 역성장
        return 추정없음 if self.물음 & 물은예상 and self.물음 & 물은재무 else None

    def ev_ebitda(self) -> str | None:
        이익, 시총, 순부채, 배수 = (self.수(칸) for 칸 in ("_ebitda", "market_cap", "net_debt", "ev_ebitda"))
        if (이익 if 이익 is not None else 배수 if 배수 is not None else 1.0) <= 0:
            return 적자
        if 이익 is not None and 시총 is not None and 순부채 is not None and 시총 + 순부채 <= 0:
            return 순현금
        return self.나뉘지않음()

    def revenue(self) -> str | None:
        """이익은 있는데 매출만 없다 — 신약 개발사·스팩. 물어보기 전이면(SEC 의 매출 이름표가 다른 은행) 아직 모른다"""
        if not self.물음 & 물은재무:
            return None
        return 매출없음 if self.재무있나() else self.재무없음()

    def ps_ratio(self) -> str | None:
        return self.revenue() if self.매출 is None else 매출없음 if self.매출 <= 0 else self.재무없음()

    def rev_hist(self) -> str | None:
        return self.revenue() if self.매출 is None else self.재무없음()

    @staticmethod
    def 모자란해(흐름: list) -> str | None:
        """3년 성장률에는 네 해가 있어야 한다 — 네 해가 안 되는 회사와, 해는 되는데 처음이나 끝 해의 값만 못 구한 회사를 가른다"""
        return 세해미만 if len(흐름) < 4 else 자료없음 if 흐름[0] is None or 흐름[-1] is None else None

    def rev_cagr_3y(self) -> str | None:
        흐름 = _값들(self.줄.get("rev_hist"))
        if not any(v is not None for v in 흐름):
            return self.rev_hist()
        if 까닭 := self.모자란해(흐름):
            return 까닭 if self.물음 & 물은재무 else None
        return 매출없음 if 흐름[0] <= 0 or 흐름[-1] <= 0 else self.재무없음()

    def eps_cagr_3y(self) -> str | None:
        흐름 = _값들(self.줄.get("eps_hist"))
        if not any(v is not None for v in 흐름):
            return self.재무없음()
        if 까닭 := self.모자란해(흐름):
            return 까닭 if self.물음 & 물은재무 else None
        처음, 끝 = 흐름[0], 흐름[-1]
        if 처음 <= 0:
            return 적자지속 if 끝 <= 0 else 흑자전환
        return 적자전환 if 끝 <= 0 else self.재무없음()

    def beta(self) -> str | None:
        if self.달수 is None:
            return None
        return 일년미만 if 0 < self.달수 < 베타달수 or self.갓상장 else 자료없음

    def 시세칸(self, 칸: str) -> str | None:
        날수, 낱말 = _시세칸들[칸]
        if self.종가수 is None:
            return None
        return 낱말 if 0 < self.종가수 < 날수 else 자료없음

    def 총보수(self) -> str | None:
        return 자료없음 if self.물음 & 물은보수 else None

    def ETF_per(self) -> str | None:
        """채권·원자재 ETF 는 이익이 없어 PER 도 없다 — 야후가 그 ETF 를 알고도 안 준 때만 그렇게 적는다. 틀린 값이라 뺀 것
        (corrections._ETF_PER_고르기)과, PER 을 주는 곳이 없는 국내 ETF 는 자료가 없는 것이다"""
        if self.물음 & 틀린PER or self.r.get("market") == "KR":
            return 자료없음
        if self.물음 & 이익없음:
            return 해당없음
        if not self.물음 & 물은정보:
            return None
        return 해당없음 if self.물음 & 받은정보 and not self.갓상장 else 자료없음


#: 칸 → 까닭을 고르는 법
_주식 = {
    "per": _형편.per, "forward_per": _형편.forward_per, "forward_eps_growth": _형편.forward_eps_growth, "peg_ratio": _형편.peg_ratio,
    "pbr": _형편.pbr, "roe": _형편.pbr, "debt_ratio": _형편.pbr, "ev_ebitda": _형편.ev_ebitda,
    "revenue": _형편.revenue, "ps_ratio": _형편.ps_ratio, "operating_margin": _형편.ps_ratio, "profit_margin": _형편.ps_ratio,
    "eps": _형편.재무없음, "earnings": _형편.재무없음, "roa": _형편.재무없음, "fcf": _형편.재무없음,
    "net_debt": _형편.나뉘지않음, "current_ratio": _형편.나뉘지않음,
    "rev_hist": _형편.rev_hist, "eps_hist": _형편.재무없음, "rev_cagr_3y": _형편.rev_cagr_3y, "eps_cagr_3y": _형편.eps_cagr_3y,
    "beta": _형편.beta, "market_cap": _형편.그밖, "dividend_yield": _형편.그밖, "sector": _형편.그밖, "industry": _형편.그밖,
    "country": _형편.나라,
}
_상장지수펀드 = {"per": _형편.ETF_per, "beta": _형편.beta, "market_cap": _형편.그밖, "dividend_yield": _형편.그밖,
            "expense_ratio": _형편.총보수}


def _비었나(값) -> bool:
    return 값 is None or (isinstance(값, list) and all(v is None for v in 값))


def 까닭들(r: dict, 줄: dict, ETF: bool = False) -> dict[str, str]:
    """화면에 보낼 줄(r 은 표의 한 줄 — 안쪽 칸까지)의 빈 칸 → 까닭. 고르는 법이 모른다(None)고 한 것은 아직 안 물어본 것이다"""
    형편 = _형편(r, 줄)
    글들 = {칸: 고르기(형편) for 칸, 고르기 in (_상장지수펀드 if ETF else _주식).items() if _비었나(줄.get(칸))}
    글들 |= {칸: 형편.시세칸(칸) for 칸 in _시세칸들 if _비었나(줄.get(칸))}
    return {칸: 글 or 받는중 for 칸, 글 in 글들.items()}
