"""미국 상장사 재무 — SEC(미국 증권거래위원회) XBRL frames.

스크리닝의 미국 재무(매출·순이익·PER·배당 …)는 종목마다 야후 상세(info)로 받았는데, 운영 서버에서는
야후가 그 응답을 막아 가격만 남았다(ranking_service 주석: v7/quote 도 막혀 spark 로만 받는다).
SEC 는 공시된 재무를 '개념 하나·기간 하나 → 모든 회사' 로 한 번에 준다(frames). 요청 열 몇 번이면
미국 상장사 대부분의 연간 매출·순이익·영업이익·EPS·자본·부채·주당배당·영업현금흐름·설비투자가 온다.

  · company_tickers.json                       — 회사 번호(CIK) ↔ 티커
  · frames/us-gaap/{개념}/{단위}/CY{해}.json     — 그해(달력 기준 1년) 값
  · frames/us-gaap/{개념}/{단위}/CY{해}Q4I.json  — 그해 말의 값(자본·부채처럼 '시점' 값)

매출·EPS 는 앞의 세 해도 받는다 — 스크리닝의 4년 막대(매출·EPS 흐름)와 3년 성장률이다.

해외 상장사(20-F — TSMC·ASML·노보·KB금융 …)는 국제회계기준(ifrs-full)이나 자기 나라 돈으로 적는다. 예전엔
달러로 적은 미국 회계기준 값만 받아 이 회사들이 통째로 빠졌다(사용자: "스크리닝 지표가 아예 안나오는 종목이
있어"). 이제 그 값도 받아 환율(spark)로 달러로 바꾸고 'foreign' 을 적는다 — 주당 값(EPS)은 원주 1주의 값이라
ADR 1주와 다르다(표가 시가총액 ÷ 순이익으로 PER 을 낸다). SEC 는 연락처가 든 User-Agent 를 요구하고,
초당 열 번을 넘으면 막는다.
"""
from __future__ import annotations

import logging
import re
import time
from datetime import date, datetime

import httpx

from app.core.http import SSL

log = logging.getLogger(__name__)

TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
FRAMES_URL = "https://data.sec.gov/api/xbrl/frames/{분류}/{개념}/{단위}/{기간}.json"
_HEADERS = {"User-Agent": "StockPlatform screener stock-platform@users.noreply.github.com",
            "Accept": "application/json"}
#: 마지막으로 못 받은 까닭 — 관리자 화면(바깥 원천)에 적는다(sources.미국_SEC). 받으면 비운다
마지막_실패: list[str] = [""]


#: 관리자 화면에서 넣은 SEC 연락 이메일(app_settings) — 요청마다 DB 를 읽지 않게 잠깐 들고 있는다
연락처열쇠 = "sec_contact_email"
앱이름 = "StockPlatform"
_연락처: dict = {"값": "", "때": float("-inf")}
_연락처_다시읽기 = 60.0
_이메일꼴 = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,}$")
#: 받을 수 없는 주소 — SEC 가 연락할 수 없다. 깃헙의 noreply 주소는 SEC 가 실제로 막는다(시험해 봄)
_못받는도메인 = ("example.com", "example.org", "example.net", "localhost")
_못받는끝 = (".example", ".invalid", ".test", ".localhost")


def 저장된_연락처(새로: bool = False) -> str:
    """관리자 화면에서 넣은 이메일('' = 없음). 1분은 들고 있는 값 — 못 읽으면 들고 있던 값"""
    지금 = time.monotonic()
    if not 새로 and 지금 - _연락처["때"] < _연락처_다시읽기:
        return _연락처["값"]
    값 = _연락처["값"]
    try:
        from app.db.database import SessionLocal
        from app.models.app_setting import AppSetting
        db = SessionLocal()
        try:
            줄 = db.get(AppSetting, 연락처열쇠)
            값 = (줄.value or "").strip() if 줄 else ""
        finally:
            db.close()
    except Exception as e:
        log.debug("SEC 연락처 읽기 실패: %s", type(e).__name__)
    _연락처.update(값=값, 때=지금)
    return 값


def 연락처_고르기(글: str) -> str:
    """관리자가 넣은 글 → 이메일. 틀리면 ValueError(사람이 읽을 까닭)"""
    이메일 = (글 or "").strip()
    if not 이메일:
        raise ValueError("이메일을 넣어 주세요")
    if len(이메일) > 100 or not _이메일꼴.fullmatch(이메일):
        raise ValueError("이메일 모양이 아니에요 (예: name@gmail.com)")
    도메인 = 이메일.rsplit("@", 1)[1].lower()
    if ("noreply" in 이메일.lower() or "no-reply" in 이메일.lower() or 도메인 in _못받는도메인
            or 도메인.endswith(_못받는끝)):
        raise ValueError("실제로 메일을 받을 수 있는 주소를 넣어 주세요 — SEC 가 연락할 때 써요")
    return 이메일


def 머리글(이메일: str) -> str:
    """SEC 가 바라는 꼴 — '서비스 이름 연락이메일'"""
    return f"{앱이름} {이메일}"


def 연락처_바꾸기(db, 이메일: str) -> None:
    """이메일을 저장한다(빈 글이면 지운다). 다음 요청부터 그 머리로 묻는다"""
    from app.models.app_setting import AppSetting
    try:
        줄 = db.get(AppSetting, 연락처열쇠)
        if not 이메일:
            if 줄:
                db.delete(줄)
        elif 줄:
            줄.value, 줄.updated_at = 이메일, datetime.utcnow()
        else:
            db.add(AppSetting(key=연락처열쇠, value=이메일, updated_at=datetime.utcnow()))
        db.commit()
    except Exception:
        db.rollback()
        raise
    _연락처.update(값=이메일, 때=time.monotonic())


def _머리() -> dict:
    """SEC 에 보낼 머리 — 환경변수(SEC_USER_AGENT)가 있으면 그것, 없으면 관리자 화면에서 넣은 이메일. SEC 는
    회사·서비스 이름과 연락받을 이메일이 든 User-Agent 를 요구한다. 기본값의 연락처는 가짜라, 깃헙 서버에서 같은 머리로
    물었더니 data.sec.gov 가 '신고 안 된 자동화 도구(Undeclared Automated Tool)' 라며 막았다 — 운영의 미국 표에
    SEC 재무가, 투자 대가 메뉴에 13F 가 비어 있었다"""
    from app.core.config import settings
    ua = (getattr(settings, "SEC_USER_AGENT", "") or "").strip()
    if not ua:
        이메일 = 저장된_연락처()
        ua = 머리글(이메일) if 이메일 else ""
    return {**_HEADERS, "User-Agent": ua} if ua else dict(_HEADERS)


def 연락처로_막힘(e: Exception) -> bool:
    """SEC 가 '신고 안 된 자동화 도구' 라며 막았나 — 연락처(이메일)가 없거나 받아 주지 않는 주소일 때"""
    if not isinstance(e, httpx.HTTPStatusError):
        return False
    try:
        return "Undeclared Automated Tool" in e.response.text[:5000]
    except Exception:
        return False


#: 연락처를 시험할 곳 — 투자 대가 메뉴가 맨 먼저 묻는 곳(버크셔 해서웨이의 공시 목록)
시험URL = "https://data.sec.gov/submissions/CIK0001067983.json"


def 연락처_시험(ua: str) -> tuple["bool | None", str]:
    """이 머리로 SEC 에 한 번 물어본다 → (True, '') 받아 줌 · (False, 까닭) 이 연락처를 막음 · (None, 까닭) 모름
    (SEC 에 닿지 못했거나 다른 까닭으로 실패 — 저장은 해 두고 다음에 받을 때 본다)"""
    try:
        r = httpx.get(시험URL, headers={**_HEADERS, "User-Agent": ua}, timeout=15.0, verify=SSL,
                      follow_redirects=True)
        r.raise_for_status()
        return True, ""
    except Exception as e:
        return (False if 연락처로_막힘(e) else None), 실패_까닭(e)


def 실패_까닭(e: Exception) -> str:
    """받기 실패 → 사람이 읽을 까닭. SEC 가 막은 것이면 막은 페이지의 사유를 가린다"""
    if isinstance(e, httpx.HTTPStatusError):
        r = e.response
        try:
            글 = r.text[:5000]
        except Exception:
            글 = ""
        if "Undeclared Automated Tool" in 글:
            사유 = ("신고 안 된 자동화 도구라며 막음 — 관리자 화면 › 시스템 › 'SEC 연락 이메일'(또는 환경변수 "
                  "SEC_USER_AGENT)에 받을 수 있는 이메일을 넣으면 풀린다")
        elif "Request Rate Threshold" in 글:
            사유 = "요청이 너무 많다며 막음(여럿이 같이 쓰는 서버 주소면 그럴 수 있다)"
        else:
            사유 = ""
        return f"HTTP {r.status_code}" + (f" · {사유}" if 사유 else "")
    return type(e).__name__
_TIMEOUT = 30.0
#: 요청 사이 쉬는 시간(초) — SEC 는 초당 열 번까지
_간격 = 0.2

#: 칸 → (단위, 시점 값인가, 개념들). 개념은 앞의 것부터 — 회사마다 매출을 적는 개념이 다르다
#: (2018년 회계기준이 바뀌며 RevenueFromContractWithCustomer… 로 옮긴 회사가 많다)
#: 뒤에 붙인 개념들 — 기본·희석 EPS 가 같아 한 개념(BasicAndDiluted)으로 적는 회사(엑슨모빌 따위), 판매세를
#: 매출에 넣어 적는 회사(정유·담배), 보통주 몫 순이익만 적는 회사, 비지배지분까지 든 자본만 적는 회사
개념들: dict[str, tuple[str, bool, tuple[str, ...]]] = {
    "revenue":     ("USD", False, ("Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax",
                                    "SalesRevenueNet", "RevenuesNetOfInterestExpense",
                                    "RevenueFromContractWithCustomerIncludingAssessedTax")),
    "earnings":    ("USD", False, ("NetIncomeLoss", "ProfitLoss", "NetIncomeLossAvailableToCommonStockholdersBasic")),
    "op_income":   ("USD", False, ("OperatingIncomeLoss",)),
    "eps":         ("USD-per-shares", False, ("EarningsPerShareDiluted", "EarningsPerShareBasic",
                                              "EarningsPerShareBasicAndDiluted")),
    "dps":         ("USD-per-shares", False, ("CommonStockDividendsPerShareDeclared",
                                              "CommonStockDividendsPerShareCashPaid")),
    "ocf":         ("USD", False, ("NetCashProvidedByUsedInOperatingActivities",)),
    "capex":       ("USD", False, ("PaymentsToAcquirePropertyPlantAndEquipment",)),
    "equity":      ("USD", True, ("StockholdersEquity",
                                  "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest")),
    "liabilities": ("USD", True, ("Liabilities",)),
    "assets":      ("USD", True, ("Assets",)),
}
#: 해외 상장사의 국제회계기준(IFRS) 개념 — 칸 → (시점 값인가, 개념들). 단위는 그 회사의 돈('TWD'·'TWD-per-shares')
IFRS개념: dict[str, tuple[bool, tuple[str, ...]]] = {
    "revenue":     (False, ("Revenue", "RevenueFromContractsWithCustomers")),
    "earnings":    (False, ("ProfitLossAttributableToOwnersOfParent", "ProfitLoss")),
    "op_income":   (False, ("ProfitLossFromOperatingActivities",)),
    "eps":         (False, ("DilutedEarningsLossPerShare", "BasicEarningsLossPerShare")),
    "ocf":         (False, ("CashFlowsFromUsedInOperatingActivities",)),
    "capex":       (False, ("PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities",)),
    "equity":      (True, ("EquityAttributableToOwnersOfParent", "Equity")),
    "liabilities": (True, ("Liabilities",)),
    "assets":      (True, ("Assets",)),
}
#: 미국 회계기준이지만 자기 나라 돈으로 적는 해외 상장사(알리바바 위안 …) — 주당배당은 뺀다(ADR 몫과 섞인다)
해외GAAP개념: dict[str, tuple[bool, tuple[str, ...]]] = {
    칸: (시점, 이름들) for 칸, (_단위, 시점, 이름들) in 개념들.items() if 칸 != "dps"}
#: IFRS 로 적는 돈(달러로 적는 셸·HSBC·BHP 도) · 자기 나라 돈의 미국 회계기준으로 적는 돈
IFRS돈 = ("USD", "EUR", "JPY", "TWD", "KRW", "GBP", "CNY", "DKK", "CHF", "INR", "BRL", "CAD", "AUD", "SEK",
         "NOK", "MXN", "ZAR", "HKD", "ILS", "CLP", "COP", "ARS", "PEN", "IDR", "PHP", "TRY", "PLN", "SGD")
해외GAAP돈 = ("CNY", "JPY", "EUR", "INR", "TWD", "KRW", "HKD", "BRL", "MXN", "GBP", "CAD")
#: 주당 값 칸 — 단위가 '돈-per-shares'
주당칸 = frozenset({"eps", "dps"})
#: 4년 흐름(막대)을 내는 칸과 해 수 — 그해와 앞의 세 해
#: 순이익도 해마다 받는다 — EPS 를 주식 종류별로만 적는 회사(알파벳 A·B·C)는 EPS 흐름이 없어서, 표가 해마다 순이익
#: ÷ 지금 주식 수로 어림한다(table)
흐름칸 = ("revenue", "eps", "earnings")
흐름해수 = 4
#: 지난해 값도 받는 칸 — 퀀트 성장 점수(순이익·영업이익 전년 대비)
전해칸 = ("earnings", "op_income")
#: 그해 값이 이보다 적게 모였으면 아직 공시가 덜 됐다(연초) — 한 해 앞을 쓴다
최소회사수 = 1500
#: 티커표가 이보다 작으면 엉뚱한 것을 받은 것이다(실제로는 1만 곳이 넘는다)
최소티커수 = 1000


def 티커표_읽기(j) -> dict[int, list[str]]:
    """company_tickers.json → {CIK: [티커, …]}. 한 회사가 여러 종목(GOOGL·GOOG)일 수 있다"""
    out: dict[int, list[str]] = {}
    for v in (j.values() if isinstance(j, dict) else []):
        if not isinstance(v, dict):
            continue
        try:
            cik = int(v.get("cik_str"))
        except (TypeError, ValueError):
            continue
        t = str(v.get("ticker") or "").strip().upper().replace(".", "-")
        if t:
            out.setdefault(cik, []).append(t)
    return out


def 틀_읽기(j) -> dict[int, float]:
    """frames 응답 → {CIK: 값}. 한 회사에 여럿이면 마지막 것(나중에 고쳐 낸 공시)"""
    out: dict[int, float] = {}
    for p in (j.get("data") if isinstance(j, dict) else None) or []:
        try:
            cik, 값 = int(p["cik"]), float(p["val"])
        except (KeyError, TypeError, ValueError):
            continue
        out[cik] = 값
    return out


def _기간(해: int, 시점: bool) -> str:
    return f"CY{해}Q4I" if 시점 else f"CY{해}"


def _받기(client: httpx.Client, 주소: str, 머리: dict | None = None):
    r = client.get(주소, headers=머리 or _머리(), timeout=_TIMEOUT)
    if r.status_code == 404:
        return None                         # 그 개념·기간의 값이 없다
    r.raise_for_status()
    return r.json()


def 받을해(오늘: date | None = None) -> int:
    """어느 해의 값을 쓸까 — 지난해. 연간 보고서는 대개 3월까지 나온다"""
    return (오늘 or date.today()).year - 1


def 흐름_줄(cik: int, 해들: list[int], 흐름: dict[str, dict[int, dict[int, float]]]) -> dict:
    """한 회사의 4년 흐름 → {fin_years, rev_hist, eps_hist, ni_hist}. 오래된 해부터, 값이 없는 해는 None.
    앞쪽의 빈 해만 뺀다 — 가운데를 빼면 '3년 전' 이 4년 전이 된다(yf_service.연간흐름 과 같다)"""
    매출 = [흐름["revenue"].get(y, {}).get(cik) for y in 해들]
    eps = [흐름["eps"].get(y, {}).get(cik) for y in 해들]
    순익 = [흐름.get("earnings", {}).get(y, {}).get(cik) for y in 해들]
    시작 = next((i for i in range(len(해들)) if 매출[i] is not None or eps[i] is not None), None)
    if 시작 is None:
        return {}
    out = {"fin_years": 해들[시작:],
           "rev_hist": [None if v is None else round(v) for v in 매출[시작:]],
           "eps_hist": [None if v is None else round(v, 2) for v in eps[시작:]]}
    if any(v is not None for v in 순익[시작:]):
        out["ni_hist"] = [None if v is None else round(v) for v in 순익[시작:]]
    return out


def fetch_fundamentals(해: int | None = None, 환율: dict[str, float] | None = None) -> tuple[dict[str, dict], int]:
    """미국 상장사 연간 재무 → ({티커: {revenue, earnings, op_income, eps, dps, ocf, capex, equity, liabilities,
    assets, fin_years, rev_hist, eps_hist, earnings_prev, op_income_prev[, foreign, fin_fx]}}, 쓴 해). 못 받으면 ({}, 0).
    개념 하나를 못 받아도 나머지는 쓴다.

    환율 — {돈: 달러 값}. 있으면 해외 상장사(IFRS·자기 나라 돈)의 값도 달러로 바꿔 넣는다(모르는 돈은 건너뛴다).
    달러로 적은 미국 회계기준 값이 있는 칸은 그것이 이긴다."""
    해 = 해 or 받을해()
    머리 = _머리()
    마지막_실패[0] = ""
    with httpx.Client(follow_redirects=True, verify=SSL) as client:
        try:
            티커 = 티커표_읽기(_받기(client, TICKERS_URL, 머리))
        except Exception as e:
            마지막_실패[0] = 실패_까닭(e)
            log.warning("SEC 티커표 실패: %s", 마지막_실패[0])
            return {}, 0
        if len(티커) < 최소티커수:
            log.warning("SEC 티커표가 너무 작다(%d)", len(티커))
            return {}, 0

        def 모으기(분류: str, 이름들: tuple[str, ...], 단위: str, 기간: str) -> dict[int, float]:
            모음: dict[int, float] = {}
            for 이름 in 이름들:
                time.sleep(_간격)
                try:
                    j = _받기(client, FRAMES_URL.format(분류=분류, 개념=이름, 단위=단위, 기간=기간), 머리)
                except Exception as e:
                    log.debug("SEC %s/%s/%s %s 실패: %s", 분류, 이름, 단위, 기간, type(e).__name__)
                    if not 마지막_실패[0]:
                        마지막_실패[0] = 실패_까닭(e)        # 다 막혀 빈손이면 이 까닭을 알린다
                    continue
                for cik, 값 in 틀_읽기(j).items():
                    모음.setdefault(cik, 값)      # 앞 개념이 이긴다
            return 모음

        def 한칸(칸: str, 그해: int) -> dict[int, float]:
            단위, 시점, 이름들 = 개념들[칸]
            return 모으기("us-gaap", 이름들, 단위, _기간(그해, 시점))

        매출 = 한칸("revenue", 해)
        if len(매출) < 최소회사수:
            해 -= 1
            매출 = 한칸("revenue", 해)
        if len(매출) < 최소회사수:
            log.warning("SEC 매출이 너무 적다(%d곳)%s", len(매출), f" — {마지막_실패[0]}" if 마지막_실패[0] else "")
            return {}, 0
        값들 = {"revenue": 매출}
        for 칸 in 개념들:
            if 칸 != "revenue":
                값들[칸] = 한칸(칸, 해)
        해들 = list(range(해 - 흐름해수 + 1, 해 + 1))
        흐름 = {칸: {해: 값들[칸]} for 칸 in 흐름칸}
        for 칸 in 흐름칸:
            for 그해 in 해들[:-1]:
                흐름[칸][그해] = 한칸(칸, 그해)
        전해 = {칸: 한칸(칸, 해 - 1) for 칸 in 전해칸}
        해외 = _해외_넣기(모으기, 해, 해들, 환율 or {}, 값들, 흐름, 전해)

    out: dict[str, dict] = {}
    for cik, 티커들 in 티커.items():
        줄 = {칸: 표[cik] for 칸, 표 in 값들.items() if cik in 표}
        if 줄:
            줄.update(흐름_줄(cik, 해들, 흐름))
            줄.update({f"{칸}_prev": 표[cik] for 칸, 표 in 전해.items() if cik in 표})
            if cik in 해외:
                줄["foreign"] = 1.0
                if 해외[cik] != "USD":
                    줄["fin_fx"] = 해외[cik]
            for t in 티커들:
                out[t] = 줄
    log.info("SEC 재무(%d년) — 회사 %d곳(해외 %d) · 종목 %d", 해, len({c for 표 in 값들.values() for c in 표}),
             len(해외), len(out))
    return out, 해


def _해외_넣기(모으기, 해: int, 해들: list[int], 환율: dict[str, float], 값들: dict, 흐름: dict, 전해: dict) -> dict[int, str]:
    """해외 상장사(IFRS 의 모든 돈 · 자기 나라 돈의 미국 회계기준)의 값을 달러로 바꿔, 아직 빈 칸에만 넣는다 →
    {넣은 회사: 원래 돈}. 그 돈으로 적은 회사가 하나도 없으면(그해 매출·순이익이 둘 다 비면) 그 돈은 더 묻지 않는다 —
    돈마다 개념을 다 물으면 요청이 수백 번이다"""
    해외: dict[int, str] = {}
    갈래 = [("ifrs-full", 돈, IFRS개념) for 돈 in IFRS돈] + [("us-gaap", 돈, 해외GAAP개념) for 돈 in 해외GAAP돈]
    for 분류, 돈, 개념표 in 갈래:
        r = 1.0 if 돈 == "USD" else 환율.get(돈)
        if not r or r <= 0:
            continue

        def 받음(칸: str, 그해: int) -> dict[int, float]:
            시점, 이름들 = 개념표[칸]
            단위 = f"{돈}-per-shares" if 칸 in 주당칸 else 돈
            return {cik: round(v * r, 4) for cik, v in 모으기(분류, 이름들, 단위, _기간(그해, 시점)).items()}

        그해매출 = 받음("revenue", 해)
        그해순익 = 받음("earnings", 해)
        if not 그해매출 and not 그해순익:
            continue
        새로: set[int] = set()

        def 채움(표: dict[int, float], 받은: dict[int, float]) -> None:
            for cik, v in 받은.items():
                if cik not in 표:
                    표[cik] = v
                    새로.add(cik)

        채움(값들["revenue"], 그해매출)
        채움(값들["earnings"], 그해순익)
        for 칸 in 개념표:
            if 칸 not in ("revenue", "earnings"):
                채움(값들.setdefault(칸, {}), 받음(칸, 해))
        for 칸 in 흐름칸:
            for 그해 in 해들[:-1]:
                채움(흐름[칸].setdefault(그해, {}), 받음(칸, 그해))
        for 칸 in 전해칸:
            채움(전해[칸], 받음(칸, 해 - 1))
        for cik in 새로:
            해외.setdefault(cik, 돈)
    return 해외
