"""스크리닝 원천 — 야후 연간 재무. 종목마다 요청 하나(열쇠 없이 되는 길)로 네 해의 매출·순이익과 최근 1년·최근 분기 값을 받는다.

미국은 SEC 묶음 자료(sources.미국_SEC)에 없는 회사와 칸(최근 1년 실적·순부채·유동비율·EBITDA)을, 국내는 네이버 연간 실적에
없는 칸(자산·현금흐름·순부채·유동비율·EBITDA·네 번째 해)과 회사(코넥스·해외 회사)를 채운다.

부르는 쪽(service)은 sources 를 거쳐 부른다."""
from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

from app.core import health
from app.core.cpu import 낮은_우선순위
from app.services.screening.prices import 야후꼬리

이름_야후재무 = "스크리닝 · 해외 회사 연간 재무(야후)"
이름_국내재무 = "스크리닝 · 국내 회사 연간 재무(야후)"

#: 야후 재무 줄의 판. 2 — 최근 분기의 주식 수·전체 자본(남의 몫까지)을 같이 받고, SEC 에 있는 회사도 받는다.
#: 3 — 잉여현금흐름·EBITDA·세전이익·유동자산·유동부채·빚·현금, 반년마다 결산하는 회사
야후재무_판 = 3

#: 표의 칸 → 야후 재무의 항목들(앞의 것이 먼저). 벌고 쓴 돈(흐름)과 쌓인 돈(잔액)
_야후흐름칸 = {
    "revenue": ("TotalRevenue", "OperatingRevenue"),
    "earnings": ("NetIncomeCommonStockholders", "NetIncome"),
    "op_income": ("OperatingIncome", "TotalOperatingIncomeAsReported"),
    "ocf": ("OperatingCashFlow",), "capex": ("CapitalExpenditure",),
    "dividends": ("CommonStockDividendPaid", "CashDividendsPaid"),
    #: 세전이익 — 은행·보험은 영업이익 줄이 없다. 야후도 그 회사들의 영업이익률을 이것으로 낸다
    "fcf": ("FreeCashFlow",), "ebitda": ("NormalizedEBITDA",), "pretax": ("PretaxIncome",),
    #: 감가상각비 — EBITDA 를 낼 때만 쓴다(_이비타)
    "dep": ("ReconciledDepreciation", "DepreciationAndAmortization"),
}
#: 국내 회사의 영업이익은 회사가 적어 낸 것이 먼저다 — 야후가 비용을 덜 읽은 분기가 있다(에스원 2026년 3분기 654억 → 1,723억)
_국내흐름칸 = {**_야후흐름칸, "op_income": ("TotalOperatingIncomeAsReported", "OperatingIncome")}
_야후잔액칸 = {
    "equity": ("CommonStockEquity", "StockholdersEquity"),
    "liabilities": ("TotalLiabilitiesNetMinorityInterest",), "assets": ("TotalAssets",),
    #: 남의 몫(비지배지분)까지 든 자본, 그때의 주식 수 — 주당 값을 낼 주식 수를 고르는 데 쓴다(table._주당_주식수)
    "equity_all": ("TotalEquityGrossMinorityInterest",), "shares": ("OrdinarySharesNumber", "ShareIssued"),
    "cur_assets": ("CurrentAssets",), "cur_liab": ("CurrentLiabilities",), "debt": ("TotalDebt",),
    "cash": ("CashCashEquivalentsAndShortTermInvestments", "CashAndCashEquivalents"),
}
#: SEC 묶음 자료에 없는 칸 — SEC 에 연간 재무가 있는 회사도 이것은 여기서만 온다(최근값만)
_SEC에없는칸 = ("fcf", "ebitda", "pretax", "cur_assets", "cur_liab", "debt", "cash")
#: 최근 1년 감가상각비가 지난해의 이만큼도 안 되면 야후가 분기의 것을 덜 읽은 것이다(한국타이어 1조 3,828억 → 2,410억)
_상각_찬것 = 0.7
#: 둘을 빼거나 나눠 쓰는 칸 — 한때의 것끼리만 쓴다(한쪽만 최근 것이면 어긋난다)
_짝칸 = (("ocf", "capex"), ("cur_assets", "cur_liab"), ("debt", "cash"))


def _야후항목들(앞: str, 칸들: dict) -> list[str]:
    return [앞 + 이름 for 이름들 in 칸들.values() for 이름 in 이름들]


#: 요청 하나로 받는 항목 — 연간 모두, 최근 1년(trailing)의 흐름, 분기의 잔액. 총비용은 총매출을 되살릴 때 쓴다(야후재무._모으기)
_야후재무항목 = (*_야후항목들("annual", {**_야후흐름칸, **_야후잔액칸}), "annualTotalExpenses",
            *_야후항목들("trailing", _야후흐름칸), "trailingTotalExpenses", *_야후항목들("quarterly", _야후잔액칸))
#: 분기마다의 흐름 — 최근 1년 값이 미심쩍은 회사에만 한 번 더 묻는다(분기로_다시)
_야후분기흐름 = (*_야후항목들("quarterly", _야후흐름칸), "quarterlyTotalExpenses")
#: 최근 1년 매출이 지난해의 이만큼도 안 되면 미심쩍고, 분기 넷을 더한 것이 그 이만큼(배) 넘으면 덜 더한 것이다
_최근1년_의심, _덜더한배 = 0.6, 1.5
#: 마지막 회계연도가 이보다 오래됐으면(날) 재무제표를 더 안 내는 회사다 — 몇 해 묵은 이익으로 PER 을 내지 않는다
_재무_묵음 = 800
#: SEC 에 연간 재무가 있는 회사는 이보다 새 값이 있을 때만 야후 것을 얹는다(날) — 더 묵었으면 SEC 의 지난해와 다를 게 없다
_최근_묵음 = 300
#: 결산 사이가 이보다 짧으면(날) 한 해가 아니다
_한해_최소 = 300


def _회계연도들(날들: list[str]) -> list[list[str]]:
    """'연간' 기간의 끝들(오래된 것부터) → 한 해를 이루는 기간들의 묶음. 거의 다 [[날], [날], …] 이다.

    반년마다 결산하는 회사(한화리츠 같은 리츠 — 야후는 반년치를 '연간' 이라 준다)는 이어진 둘을 더해야 한 해다. 결산월을 바꾼
    회사는 사이에 짧은 해가 하나 낀다 — 그 해를 끼워 견주면 성장률이 거짓이 되니, 짧은 해가 맨 끝이면 빼고(최근 1년 값이 그
    뒤를 맡는다) 사이에 있으면 그 뒤의 해들만 쓴다"""
    사이 = [(date.fromisoformat(b) - date.fromisoformat(a)).days for a, b in zip(날들, 날들[1:])]
    if len(날들) >= 3 and all(150 < d < 220 for d in 사이):
        return [날들[i - 1:i + 1] for i in range(len(날들) - 1, 0, -2)][::-1]
    짧은 = [i for i, d in enumerate(사이, 1) if d < _한해_최소]
    if 짧은 and 짧은[-1] == len(날들) - 1:
        return _회계연도들(날들[:-1])
    return [[날] for 날 in 날들[짧은[-1] + 1 if 짧은 else 0:]]


def _매출줄(값들: dict, 앞: str) -> dict:
    return 값들.get(앞 + "TotalRevenue") or 값들.get(앞 + "OperatingRevenue") or {}


def 덜더했나(값들: dict) -> bool:
    """최근 1년 매출이 지난 회계연도의 6할도 안 되나 — 정말 줄어든 회사(바이오의 기술료)도 있어 분기를 봐야 안다"""
    일년, 해 = _매출줄(값들, "trailing"), _매출줄(값들, "annual")
    return bool(일년 and 해) and max(일년) > max(해) and 0 <= 일년[max(일년)][0] < _최근1년_의심 * 해[max(해)][0]


def 분기로_다시(값들: dict, 분기: dict) -> dict:
    """야후가 분기를 덜 더해 준 '최근 1년' 을 분기 넷의 합으로 바꾼 새 값들 — 푸투는 최근 1년 매출이 83억 홍콩달러로 왔는데 네 분기를
    더하면 253억이다(지난해 228억). 그대로 쓰면 PER 이 세 배가 된다. 분기 넷이 이어져 있고 그 합이 훨씬 클 때만(_덜더한배) — 조금
    다른 것은 정의가 달라서고, 견줘 보면 야후의 최근 1년이 맞다. 분기가 다 없는 항목은 뺀다(덜 더한 값이다)"""
    일년, 분기매출 = _매출줄(값들, "trailing"), _매출줄(분기, "quarterly")
    끝 = max(일년)
    넷 = sorted(날 for 날 in 분기매출 if 날 <= 끝)[-4:]
    사이 = [(date.fromisoformat(b) - date.fromisoformat(a)).days for a, b in zip(넷, 넷[1:])]
    if len(사이) < 3 or 넷[-1] != 끝 or not all(80 <= d <= 100 for d in 사이):
        return 값들

    def 합(줄: dict) -> dict:
        return {끝: (sum(줄[날][0] for 날 in 넷), 줄[끝][1])} if all(날 in 줄 for 날 in 넷) else {}
    if 합(분기매출)[끝][0] <= _덜더한배 * 일년[끝][0]:
        return 값들
    고친 = {k: 합(분기.get("quarterly" + k.removeprefix("trailing")) or {}) for k in 값들 if k.startswith("trailing")}
    return {**값들, **고친, "trailingTotalRevenue": 합(분기매출)}       # 매출의 이름은 두 답이 다를 수 있다(_모으기)


def _이비타(줄: dict) -> None:
    """EBITDA = 영업이익 + 감가상각비. 야후 요약(종목 상세)의 EV/EBITDA 가 이 셈이다 — 야후가 따로 적는 EBITDA(NormalizedEBITDA)는 지분법
    이익 같은 영업 밖의 돈까지 들어, 견준 스무 곳에서 엑슨모빌 7.8배(요약 8.7 · 이 셈 8.6)처럼 어긋났다. 둘 중 하나를 모르면 그것을 둔다"""
    지난해, 일년 = 줄.pop("dep", None), 줄.pop("dep_now", None)
    if 일년 is None or (지난해 is not None and 일년 < _상각_찬것 * 지난해):
        일년 = 지난해
    for 끝말, 상각 in (("", 지난해), ("_now", 일년)):
        if 상각 is not None and (이익 := 줄.get(f"op_income{끝말}")) is not None:
            줄[f"ebitda{끝말}"] = 이익 + 상각


def 연간재무_줄(값들: dict, 오늘: date | None = None, 바꿀: str = "USD") -> dict:
    """야후 재무 값(골라받기 — {항목: {기간 끝: (값, 돈)}}) → SEC 줄과 같은 꼴(시세의 돈으로, 지금 환율). 매출도 순이익도 없으면(펀드·
    우선주) 빈 것. 환율을 못 받으면 예외 — 틀린 돈으로 적느니 다음에 다시 묻는다.

    마지막 회계연도 뒤의 최근 1년 실적·최근 분기 재무상태가 있으면 '…_now' 칸에 따로 넣는다. 표는 그것으로 PER·PBR 을 낸다 —
    종목 상세(야후)와 같은 기준이고, 지난해 이익이 거의 없던 회사가 PER 2,100배(BP — 최근 1년으로는 12.7배)로 서지 않는다.
    성장률·흐름은 회계연도끼리 견준다.
    EPS 는 안 넣는다 — 원주 1주의 값이라 ADR 1주와 다르다. 표가 순이익 × 시세 ÷ 시가총액으로 낸다(table._시세주_EPS)"""
    from app.services.market import yahoo_financials as 야후재무
    배들: dict[str | None, float] = {}                 # 돈 → 시세의 돈(장부 돈을 바꾼 회사는 해마다 다르다)

    def 칸별(앞: str, 칸들: dict) -> dict[str, dict]:
        """{칸: {기간 끝: (값, 돈)}} — 앞의 항목이 덮는다"""
        return {칸: {날: 짝 for 이름 in reversed(이름들) for 날, 짝 in (값들.get(앞 + 이름) or {}).items()}
                for 칸, 이름들 in 칸들.items()}

    def 바꾼값(표: dict, 칸: str, 날: str) -> float | None:
        if (짝 := 표.get(칸, {}).get(날)) is None:
            return None
        v, 돈 = 짝
        if 칸 == "shares":
            return round(v)                             # 주식 수 — 돈 이름이 같이 오지만 돈이 아니다
        if 돈 not in 배들:
            if (배 := 야후재무.환율(돈, 바꿀)) is None:
                raise OSError(f"환율을 못 받았다: {돈}")
            배들[돈] = 배
        v = round(v * 배들[돈])
        return abs(v) if 칸 in ("capex", "dividends") else v       # 나간 돈이라 음수로 온다 — SEC 는 양수로 적는다

    def 해값(칸: str, 해: list[str]) -> float | None:
        """한 회계연도의 값 — 쌓인 돈은 해 끝의 것, 벌고 쓴 돈은 그해 기간들의 합"""
        if 칸 in _야후잔액칸:
            return 바꾼값(해표, 칸, 해[-1])
        값들_ = [바꾼값(해표, 칸, 날) for 날 in 해]
        return None if None in 값들_ else sum(값들_)

    흐름칸 = _국내흐름칸 if 바꿀 == "KRW" else _야후흐름칸
    해표 = 칸별("annual", {**흐름칸, **_야후잔액칸})
    날들 = sorted({*해표["revenue"], *해표["earnings"]})
    해들 = _회계연도들(날들)[-4:]
    if not 해들 or date.fromisoformat(해들[-1][-1]) < (오늘 or date.today()) - timedelta(days=_재무_묵음):
        return {}
    끝 = 해들[-1][-1]
    #: 52·53주로 세는 회사는 한 해가 1월 초에 끝나기도 한다(2026-01-03 → 2025년)
    햇수들 = [(date.fromisoformat(해[-1]) - timedelta(days=7)).year for 해 in 해들]
    줄: dict = {칸: v for 칸 in 해표 if (v := 해값(칸, 해들[-1])) is not None}
    if "revenue" not in 줄 and "earnings" not in 줄:
        return {}
    if 햇수들[-2:-1] == [햇수들[-1] - 1]:              # 바로 앞 해가 비면 두 해 성장이 '전년 대비' 가 된다
        줄.update({f"{칸}_prev": v for 칸 in ("earnings", "op_income") if (v := 해값(칸, 해들[-2])) is not None})
    줄.update(fin_year=햇수들[-1], fin_years=햇수들,
             rev_hist=[해값("revenue", 해) for 해 in 해들], ni_hist=[해값("earnings", 해) for 해 in 해들])
    if 바꿀 == "USD":
        줄["foreign"] = 1.0
    if len(해들[-1]) > 1:
        줄["half"] = 1.0                               # 반년마다 결산한다 — 네이버는 반년치를 한 해라고 준다(table)
    if (돈 := next(칸들[끝][1] for 칸들 in (해표["revenue"], 해표["earnings"]) if 끝 in 칸들)) not in (None, 바꿀):
        줄["fin_fx"] = 돈
    if "debt" not in 줄 and "cash" in 줄 and "assets" in 줄:
        줄["debt"] = 0                                 # 재무상태표는 있는데 빚 줄만 없다 — 야후는 0 인 줄을 빼고 준다

    # 마지막 회계연도 뒤의 값 — 한 때의 것끼리만(매출만 최근 1년이고 순이익은 지난해면 이익률이 어긋난다)
    줄["fin_end"] = int(끝.replace("-", ""))
    최근흐름 = 칸별("trailing", 흐름칸)
    if len(해들[-1]) > 1:                              # 반년 결산 회사의 '최근 1년' 은 마지막 반년치다
        최근흐름 = {칸: {} for 칸 in 최근흐름}
    분기잔액 = 칸별("quarterly", _야후잔액칸)
    if 줄.get("debt") == 0 and not 분기잔액["debt"]:
        분기잔액["debt"] = {날: (0.0, None) for 날 in 분기잔액["cash"]}
    for 표, 있어야 in ((최근흐름, [칸 for 칸 in ("revenue", "earnings") if 칸 in 줄]), (분기잔액, ["equity"])):
        때들 = set.intersection(*({날 for 날 in 표[칸] if 날 > 끝} for 칸 in 있어야))
        새 = {칸: v for 칸 in 표 if (v := 바꾼값(표, 칸, max(때들))) is not None} if 때들 else {}
        if "revenue" in 새 or "earnings" in 새:
            줄["fin_end"] = int(max(때들).replace("-", ""))
        for 짝 in _짝칸:
            if 짝[0] in 표:                            # 둘 다 있는 마지막 때의 것으로
                같이 = [날 for 날 in 표[짝[0]] if 날 > 끝 and 날 in 표[짝[1]]]
                for 칸 in 짝:
                    새.pop(칸, None)
                    if 같이:
                        새[칸] = 바꾼값(표, 칸, max(같이))
        줄.update({f"{칸}_now": v for 칸, v in 새.items()})
    _이비타(줄)
    return 줄


def 최근값만(줄: dict, 오늘: date | None = None) -> dict:
    """SEC 에 연간 재무가 있는 회사의 야후 줄에서 가장 최근 값만 → {칸_now: 값, 장부가 달러가 아니면 "fin_fx": 그 돈}. 해마다의
    값·성장률은 SEC 것을 쓰니 들고 있지 않는다. 야후의 마지막 값이 묵었으면(_최근_묵음) SEC 의 지난해를 쓰고, SEC 묶음 자료에 아예
    없는 칸(_SEC에없는칸 — 순부채·유동비율·EBITDA)만 남긴다"""
    끝 = 줄.get("fin_end")
    if not 끝:
        return {}
    새것 = date(끝 // 10000, 끝 // 100 % 100, 끝 % 100) >= (오늘 or date.today()) - timedelta(days=_최근_묵음)
    칸들 = (*_야후흐름칸, *_야후잔액칸) if 새것 else _SEC에없는칸
    값 = {f"{칸}_now": v for 칸 in 칸들 if (v := 줄.get(f"{칸}_now", 줄.get(칸))) is not None}
    return {**값, "fin_fx": 줄["fin_fx"]} if 값 and 줄.get("fin_fx") else 값


def 야후_연간재무(심볼들: list[str], 동시: int = 3, 바꿀: str = "USD", 이름: str = 이름_야후재무) -> dict[str, dict]:
    """야후 종목들 → {종목: {**연간재무_줄, "at"}} — 받은 것만(재무제표가 없는 종목은 "at" 만). 돈은 시세의 돈(바꿀)으로.

    국제회계기준으로 적는 해외 회사(SAP·노보노디스크·소니·HSBC·셸 …)는 SEC 의 묶음 자료(frames — 미국 회계기준만)에 없다. 그래서
    스크리닝 해외 상위 2천 곳 가운데 해외 회사 387곳의 절반(204곳)이 PER·PBR 도 매출도 비어 있었다(운영 확인
    2026-12-24; 사용자: "스크리닝 지표가 아예 안나오는 종목이 있어"). 재무제표 탭과 같은 곳에 종목마다 요청 하나로
    묻는다 — service 가 시가총액 큰 것부터 나눠 부른다. 처음 열 곳이 다 막히면 그만 묻는다"""
    from app.services.market import yahoo_financials as 야후재무
    시작, out, 까닭 = time.time(), {}, ""

    def 하나(s: str):
        try:
            값들 = 야후재무.골라받기(s, _야후재무항목)
            if 덜더했나(값들):
                값들 = 분기로_다시(값들, 야후재무.골라받기(s, _야후분기흐름))
            return 연간재무_줄(값들, 바꿀=바꿀)
        except Exception as e:
            return e

    with ThreadPoolExecutor(max_workers=동시, thread_name_prefix="yf-fin", initializer=낮은_우선순위) as 일꾼:
        for i in range(0, len(심볼들), 10):
            묶음 = 심볼들[i:i + 10]
            for s, 줄 in zip(묶음, 일꾼.map(하나, 묶음)):
                if isinstance(줄, dict):
                    out[s] = {**줄, "at": time.time()}
                else:
                    까닭 = f"{type(줄).__name__} {줄}"[:80]
            if not out:
                break
    if out:
        health.record_ok(이름, (time.time() - 시작) * 1000, f"{len(out)}/{len(심볼들)}종목 · 재무제표 있음 "
                                                         f"{sum('fin_year' in v for v in out.values())}")
    elif 심볼들:
        health.record_fail(이름, f"{len(심볼들)}종목 중 하나도 못 받음 — {까닭}")
    return out


def 국내_연간재무(거래소: dict[str, str]) -> dict[str, dict]:
    """국내 상장사들(코드 → KOSPI·KOSDAQ·KONEX …) → {코드: {**연간재무_줄(원화로), "at"}}. 네이버 연간 실적은 세 해의 매출·영업이익·
    순이익·EPS·ROE·부채비율만 준다 — 자산·현금흐름·순부채·유동비율·EBITDA 는 주요 종목 281곳(야후 상세) 말고는 비어 있었다
    (DART 키가 없는 동안)"""
    야후 = {f"{c}{야후꼬리[x]}": c for c, x in 거래소.items() if x in 야후꼬리}
    return {야후[s]: v for s, v in 야후_연간재무(list(야후), 바꿀="KRW", 이름=이름_국내재무).items()}
