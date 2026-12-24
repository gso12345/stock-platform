"""비율 — 배당수익률, 장부 돈과 시세 돈이 다른 회사(TSMC·토요타 …)의 PBR·PSR·기업가치 배수 바로잡기."""
from __future__ import annotations

from typing import Optional

from app.core.utils import safe_float as _safe


def _퍼센트(v) -> Optional[float]:
    """야후의 비율(0.153)을 퍼센트(15.3)로. 0 도 값이다 — 영업이익률 0% 는 '모름'이 아니다."""
    v = _safe(v)
    return None if v is None else round(v * 100, 2)


def _연배당금(info: dict, 시세: Optional[float]) -> Optional[float]:
    """1주에 한 해 배당 얼마. 안 주는 종목은 0, 모르면 None.
    ETF 는 비율(yield 0.0298)로 낸다 — 연 배당금 칸은 0(SCHD·JEPI)이나 모자란 값(SPY 0.78%, 맞는 값 1.03%)으로 온다."""
    if (비율 := _safe(info.get("yield"))) is not None:
        return 비율 * 시세 if 시세 else None
    v = _safe(info.get("dividendRate"))
    return v if v is not None else _safe(info.get("trailingAnnualDividendRate"))


def _배당수익률(info: dict, 시세: Optional[float]) -> Optional[float]:
    """연 배당금 ÷ 지금 시세(%).

    야후의 dividendYield 는 버전에 따라 0.02 로도 2.0 으로도 와서 믿기 어렵다 — 1 보다 작으면 비율로 보고 100을 곱하던
    때는 배당이 0.3% 아래인 종목이 100배로 나오고(0.25% → 25%), 애플(0.32%)은 32% 라 엉터리로 보고 버렸다.
    배당을 안 주는 종목은 0 이다 — '모름'으로 두면 '배당 1% 이하'를 찾을 때 무배당주가 빠진다."""
    연배당 = _연배당금(info, 시세)
    return round(연배당 / 시세 * 100, 2) if 연배당 is not None and 시세 else None


#: 야후의 PBR 이 자본으로 낸 것과 이만큼(배) 넘게 다르면 돈이나 주식의 단위가 어긋난 것일 수 있다 — 재무상태표에서 확인한다.
#: 어긋난 곳은 0.5배·2배(트랜스오션·인포시스)부터 52배(ASML)였다(2026-12-23, 시가총액 큰 930곳)
PBR_어긋남 = 1.5
#: 미국 회사는 다른 종류 주식의 주당 장부가로 나눈 것만 잡는다(버크셔 B — A 주의 53만 달러로 나눠 0.001배). 나머지는 야후 값이
#: 맞는데, 비지배 지분이 큰 회사는 아래의 어림이 몇 배씩 다르다
PBR_어긋남_미국 = 10


def 바로잡은_비율(info: dict, 시세: Optional[float], 환율: Optional[float], 자본찾기=None) -> dict:
    """야후의 PBR·주당 장부가·PSR·기업가치가 서로 다른 돈이나 주식을 섞어 나눈 회사 — 달러로 다시 낸다 → {칸: 값(모르면
    None)}. 손댈 것이 없으면 {}. 환율 — 장부 돈 1 = 몇 달러(장부도 달러면 안 본다). 자본찾기 — 부르면 재무상태표의 자본(달러,
    못 받으면 None)을 주는 함수. 야후의 PBR 을 못 믿을 때만 부른다(열에 하나도 안 된다).

    미국에 상장한 해외 회사는 야후가 달러 시가총액을 제 나라 돈 장부로 그냥 나누고, 주당 장부가는 시세 1주(ADR)가 아니라
    원주의 것을 쓴다. 운영에서 TSMC 의 PBR 이 67배(맞는 값 8.5배)·PSR 이 0.36배(12배), ASML 의 PBR 이 1,159배(22배)였고,
    달러로 장부를 쓰는 HSBC 도 PBR 이 6.1배(1.3배)였다. 시가총액·PER·EPS 는 달러로 맞게 온다.

    먼저 야후가 같이 준 수로 자본을 어림한다 — 빚 ÷ 부채비율, 순이익 ÷ ROE. 야후 PBR 이 둘 중 하나와 맞으면 맞는 값이다.
    안 맞을 때 어림을 그대로 쓰면 안 된다 — 비지배 지분이 큰 회사(브룩필드·NIO)는 야후가 맞고 어림이 틀린다. 그래서 진짜
    자본으로 가린다. 자본이 마이너스인 회사의 음수 PBR 은 그대로 둔다(퀀트가 자본잠식을 그것으로 안다).
    이익(EBITDA)이 없는 곳(은행)의 기업가치는 뜻이 없어 비운다."""
    from app.services.market.foreign_cap import 고르기
    장부돈, 나라 = info.get("financialCurrency"), info.get("country")
    다른돈 = bool(장부돈) and 장부돈 != "USD"
    미국 = not 다른돈 and (not 나라 or 나라 == "United States")
    pbr = _safe(info.get("priceToBook"))
    if info.get("currency") != "USD" or (미국 and (pbr is None or pbr <= 0)):
        return {}
    배 = _safe(환율) if 다른돈 else 1.0
    수 = {k: _safe(info.get(k)) for k in ("marketCap", "totalRevenue", "ebitda", "totalDebt", "totalCash", "debtToEquity",
                                         "netIncomeToCommon", "returnOnEquity")}
    주식수 = _safe(info.get("impliedSharesOutstanding")) or _safe(info.get("sharesOutstanding"))
    시총 = 고르기(수["marketCap"], 배, 시세 * 주식수 if 시세 and 주식수 else None)
    자본들 = []
    if 수["totalDebt"] and (수["debtToEquity"] or 0) > 0:
        자본들.append(수["totalDebt"] / (수["debtToEquity"] / 100))
    if 수["netIncomeToCommon"] and abs(수["returnOnEquity"] or 0) >= 0.01:
        자본들.append(수["netIncomeToCommon"] / 수["returnOnEquity"])
    어림들 = [시총 / (자본 * 배) for 자본 in 자본들 if 자본 > 0] if 시총 and 배 else []
    허용 = PBR_어긋남_미국 if 미국 else PBR_어긋남

    def 맞나(다른값: float) -> bool:
        return bool(pbr) and bool(다른값) and 1 / 허용 <= pbr / 다른값 <= 허용
    맞음 = any(맞나(v) for v in 어림들)
    if not 맞음 and 시총 and (어림들 or not 미국):
        if 진짜자본 := 자본찾기() if 자본찾기 else None:
            if not (맞음 := 맞나(시총 / 진짜자본)):
                pbr = 시총 / 진짜자본
        elif 어림들 and max(어림들) <= min(어림들) * PBR_어긋남 and (pbr or 0) >= 0:
            pbr = 어림들[0]                 # 못 물었다 — 두 어림이 서로 맞으면 그것으로
        elif 다른돈:
            pbr = pbr if (pbr or 0) < 0 else None
        else:
            맞음 = True                     # 가릴 길이 없다 — 야후 값 그대로
    if not 다른돈 and (맞음 or not 시총 or (미국 and not 어림들)):
        return {}

    def 나눔(위: Optional[float], 아래: Optional[float]) -> Optional[float]:
        return round(위 / 아래, 2) if 위 is not None and 아래 else None
    달러 = {k: 수[k] * 배 if 수[k] is not None and 배 else None
          for k in ("totalRevenue", "ebitda", "totalDebt", "totalCash")}
    기업가치 = (시총 + (달러["totalDebt"] or 0) - (달러["totalCash"] or 0)
              if 시총 and 달러["ebitda"] and (달러["totalDebt"], 달러["totalCash"]) != (None, None) else None)
    return {"pbr": 나눔(pbr, 1), "bps": 나눔(시세, pbr), "psr": 나눔(시총, 달러["totalRevenue"]),
            "enterprise_value": 기업가치, "ev_ebitda": 나눔(기업가치, 달러["ebitda"]),
            "ev_revenue": 나눔(기업가치, 달러["totalRevenue"])}
