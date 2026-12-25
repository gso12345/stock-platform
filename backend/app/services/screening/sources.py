"""스크리닝 원천 — 전 종목을 한 번에(또는 조금씩 돌아가며) 주는 곳들. 받기만 한다 — 언제 받을지는
service 가 정한다. 통째로 받는 것은 {"at": 받은 때, "rows": {종목: {칸: 값}}} 꼴로(못 받으면 None), 돌아가며 받는 것은
{종목: {칸: 값, "at": 받은 때}} 로 돌려준다. 관리자 화면(시스템 → 바깥 원천)에 이름마다 성공·실패가 남는다 — 운영에서
어느 원천이 되는지는 거기서 본다(검사 환경은 바깥에 못 나가서 실제 응답을 여기서 확인할 수 없었다).

여기 있는 것은 KRX·GitHub·네이버·DART·SEC·환율이고, 나머지는 갈래마다 파일이 따로 있다. service 는 모두 sources 를 거쳐 부른다:
  prices      1년 시세의 지표와 베타(야후 spark · 네이버 차트)
  statements  야후 연간 재무(해외·국내)
  quotes      예상 EPS·배당·ETF 총보수(야후 분류별 목록·묶음 호가 · 핀허브 · 네이버), 업종(야후 검색)
"""
from __future__ import annotations

import asyncio
import logging
import time
from datetime import date

from app.core import health
from app.services.screening.prices import (  # noqa: F401 — service·검사가 sources 를 거쳐 부른다
    국내_베타,
    국내_시세흐름,
    미국_베타,
    미국_시세흐름,
    시세_판,
    시세흐름_지표,
    야후꼬리,
    이름_국내시세,
    이름_베타,
    이름_시세,
    일년_최소거래일,
)
from app.services.screening.quotes import (  # noqa: F401
    ETF보수_판,
    ETF정보_판,
    국내_ETF정보,
    미국_ETF목록,
    미국_ETF보수,
    미국_ETF정보,
    미국_예상PER,
    예상PER_판,
    덜받음,
    미국_목록호가,
    미국_묶음호가,
    미국_업종,
    이름_호가,
    호가_판,
)
from app.services.screening.statements import (  # noqa: F401
    국내_연간재무,
    야후_연간재무,
    야후재무_판,
    연간재무_줄,
    이름_국내재무,
    이름_야후재무,
    최근값만,
)

log = logging.getLogger(__name__)

이름_KRX = "스크리닝 · 국내 지표(KRX)"
이름_깃헙 = "스크리닝 · 국내 산업·수익률(GitHub)"
이름_네이버 = "스크리닝 · 국내 지표(네이버 종목별)"
이름_DART = "스크리닝 · 국내 재무(DART)"
이름_SEC = "스크리닝 · 미국 재무(SEC)"
이름_한글 = "스크리닝 · 해외 한글 이름(네이버)"
이름_환율 = "스크리닝 · 해외 회사 장부 돈 환율(야후 시세)"
이름_국내ETF = "스크리닝 · 국내 ETF 목록(네이버)"

#: 받는 법이 바뀐 원천의 판 — DB 에 남은 옛 판은 곧바로 새로 받는다(service). 예전엔 SEC 를 받은 지 7일이 안 됐으면
#: 새 받는 법(해외 상장사·대체 태그·해마다 순이익)이 배포 뒤 최대 7일 동안 안 들어왔다
SEC_판 = 2
#: 네이버 종목 줄의 판 — 연간 실적(매출·이익·흐름)이 붙은 줄. 옛 판 줄은 받은 지 20시간이 안 됐어도 먼저 다시 받는다.
#: 3(2026-12): 네이버가 EPS·BPS·예상 EPS 를 '31,809원' 처럼 '원' 을 붙여 줘서 못 읽던 것을 읽는다(price_fetcher._parse_kr_num)
#: — 옛 판 줄은 그 칸들이 비어 있다. 4(2026-12): 순이익이 지배주주의 몫(EPS·PER 와 같은 기준). 5(2026-12): 예상 EPS 를 연간 실적의
#: 추정 열에서도 읽는다
네이버_판 = 5

#: 환율의 판 — 2(2026-12): '1달러 = 그 돈 얼마' 로 묻는다(환율들)
환율_판 = 2

#: 미국에 상장한 해외 회사(ADR·20-F)가 장부를 쓰는 돈 — 그 재무를 달러로 바꾼다(TSMC 대만 달러, ASML 유로 …)
장부돈들 = ("TWD", "EUR", "JPY", "CNY", "KRW", "GBP", "DKK", "CHF", "INR", "BRL", "CAD", "AUD", "HKD", "SEK",
         "NOK", "MXN", "ILS", "ZAR", "SGD", "IDR", "PHP", "THB", "CLP", "COP", "PEN", "ARS", "TRY", "PLN", "NZD")


def _재기(시작: float) -> float:
    return (time.time() - 시작) * 1000


#: KRX 가 지난번에 로그인을 요구했나 — 회원 아이디가 없으면 다시 물어도 같으니 오래 쉰다(service)
KRX_로그인막힘 = [False]


def 국내_KRX() -> dict | None:
    """전 종목 PER·PBR·EPS·BPS·주당배당·배당수익률·업종·1/3/12개월 수익률(KRX). KRX 는 로그인한 세션에만
    자료를 준다 — settings.KRX_ID·KRX_PW 가 있으면 로그인해서 받는다"""
    from app.core.config import settings
    from app.services.listings import krx_listing
    시작 = time.time()
    try:
        줄들, 기준일 = krx_listing.fetch_screening_bulk(settings.KRX_ID, settings.KRX_PW)
    except krx_listing.KRX로그인필요:
        KRX_로그인막힘[0] = True
        health.record_fail(이름_KRX, "KRX 가 로그인을 요구함 — Render 환경변수 KRX_ID·KRX_PW(KRX 정보데이터시스템 "
                                   "회원)를 넣으면 켜진다. 그동안은 GitHub·네이버로 채운다")
        return None
    except Exception as e:
        health.record_fail(이름_KRX, f"{type(e).__name__}")
        return None
    if not 줄들:
        health.record_fail(이름_KRX, "지표를 못 받음(KRX 가 막혔거나 응답 모양이 바뀜)")
        return None
    업종수 = sum(1 for r in 줄들.values() if r.get("sector"))
    KRX_로그인막힘[0] = False
    health.record_ok(이름_KRX, _재기(시작), f"{len(줄들):,}종목 · 업종 {업종수:,} · {기준일}")
    return {"at": time.time(), "ymd": 기준일, "rows": 줄들}


def 국내_GitHub() -> dict | None:
    """국내 전 종목 산업(한국표준산업분류)·누리집·1/3개월 수익률 — KRX 에 로그인해 받은 표를 FinanceData 가 날마다
    GitHub 에 올린다(krx_listing.fetch_github_bulk). KRX 를 못 받는 동안 산업·업종·로고·수익률을 채운다"""
    from app.services.listings import krx_listing
    시작 = time.time()
    try:
        줄들, 기준일 = krx_listing.fetch_github_bulk()
    except Exception as e:
        health.record_fail(이름_깃헙, f"{type(e).__name__}")
        return None
    if len(줄들) < 500:
        health.record_fail(이름_깃헙, f"{len(줄들)}종목뿐(GitHub 에 그날 CSV 가 없거나 모양이 바뀜)")
        return None
    산업수 = sum(1 for r in 줄들.values() if r.get("industry"))
    수익률수 = sum(1 for r in 줄들.values() if r.get("return_1m") is not None)
    health.record_ok(이름_깃헙, _재기(시작), f"{len(줄들):,}종목 · 산업 {산업수:,} · 수익률 {수익률수:,} · {기준일}")
    return {"at": time.time(), "ymd": 기준일, "rows": 줄들}


NAVER_연간 = "https://m.stock.naver.com/api/stock/{코드}/finance/annual"


async def _네이버_여럿(코드들: list[str], 동시: int) -> dict[str, dict]:
    import httpx

    from app.core.http import SSL
    from app.services.market.price_fetcher import NAVER_HEADERS
    from app.services.market.price_fetcher.naver_stocks import _fetch_naver_one
    sem = asyncio.Semaphore(동시)
    out: dict[str, dict] = {}
    async with httpx.AsyncClient(timeout=10, headers=NAVER_HEADERS, verify=SSL) as cl:
        async def 하나(code: str):
            async with sem:
                try:
                    d = await asyncio.wait_for(_fetch_naver_one(cl, code), timeout=15)
                except Exception:
                    d = None
                if d:
                    # 연간 실적(매출·영업이익·순이익·EPS·ROE·부채비율) — DART 키가 없고 KRX 가 로그인을 요구하는
                    # 동안 국내 재무 칸은 여기서만 온다. 못 받아도 위의 지표는 쓴다
                    try:
                        r = await asyncio.wait_for(cl.get(NAVER_연간.format(코드=code)), timeout=10)
                        if r.status_code == 200:
                            j = r.json()
                            d["_연간"] = 네이버_연간_읽기(j)
                            if d.get("forward_eps") is None:
                                d["forward_eps"] = 네이버_예상EPS(j)
                    except Exception:
                        pass
            if d:
                out[code] = d
        await asyncio.gather(*(하나(c) for c in 코드들))
    return out


#: 네이버 종목 응답에서 스크리닝이 쓰는 칸
_네이버칸 = ("forward_per", "forward_eps", "per", "pbr", "eps", "bps", "dividend_yield", "dps")


def _네이버수(v) -> float | None:
    """'3,008,709' · '-1,234' · '12.5' → 수. '-'·'N/A'·빈칸은 None"""
    글 = str(v if v is not None else "").replace(",", "").strip()
    try:
        return float(글)
    except ValueError:
        return None


def _네이버행들(info: dict) -> dict[str, dict]:
    """rowList → {제목: 열마다 값}"""
    행: dict[str, dict] = {}
    for r in info.get("rowList") or []:
        if isinstance(r, dict) and isinstance(r.get("columns"), dict):
            행.setdefault(str(r.get("title") or "").strip(), r["columns"])
    return 행


def _네이버행(행: dict[str, dict], *머리들: str) -> dict | None:
    """그 제목의 행 — 같은 제목이 없으면 그 머리로 시작하는 행('EPS(원)'·'ROE(지배주주)'). 비율 행('영업이익률'·
    '매출액증가율')은 금액 행이 아니다"""
    for 머리 in 머리들:
        후보 = [칸 for 제목, 칸 in 행.items() if 제목 == 머리] or [
            칸 for 제목, 칸 in 행.items()
            if 제목.startswith(머리) and not any(글 in 제목[len(머리):] for 글 in ("률", "율"))]
        if 후보:
            return 후보[0]
    return None


def _네이버칸값(열: dict | None, k: str) -> float | None:
    """한 행의 한 열 값 — {key: {value: '1,234'}} 와 {key: '1,234'} 둘 다"""
    if not isinstance(열, dict):
        return None
    v = 열.get(k)
    return _네이버수(v.get("value") if isinstance(v, dict) else v)


def 네이버_연간_읽기(j) -> dict:
    """네이버 종목 연간 실적(m.stock.naver.com/api/stock/{코드}/finance/annual) → 스크리닝 원천 칸 —
    rev_years·rev_hist·eps_years·eps_hist(해마다), revenue·op_income·net_income·roe·debt_ratio(마지막 해),
    op_income_prev·net_income_prev(그 앞 해). 금액은 억원 → 원. 추정(isConsensus 'Y')은 뺀다.
    응답: financeInfo.trTitleList[{key: '202412', isConsensus: 'N'}] · rowList[{title: '매출액', columns: {key: {value}}}]
    (운영에서 받아 본 모양과 같다 — 2026-12, 값은 '3,336,059' 같은 글, 추정 없는 칸은 '-')"""
    info = j.get("financeInfo") if isinstance(j, dict) else None
    if not isinstance(info, dict):
        return {}
    열들 = sorted({(int(k[:4]), k) for t in info.get("trTitleList") or []
                 if isinstance(t, dict) and str(t.get("isConsensus") or "N").upper() != "Y"
                 and len(k := str(t.get("key") or "")) >= 4 and k[:4].isdigit()})
    행 = _네이버행들(info)
    if not 열들 or not 행:
        return {}

    def 줄(*머리들: str) -> list:
        """그 머리의 행 — 해마다 값"""
        열 = _네이버행(행, *머리들)
        return [_네이버칸값(열, k) for _y, k in 열들] if 열 is not None else [None] * len(열들)

    억 = 1e8
    해들 = [y for y, _k in 열들]
    매출 = [None if v is None else v * 억 for v in 줄("매출액", "영업수익", "순영업수익")]
    영업 = [None if v is None else v * 억 for v in 줄("영업이익")]
    # 순이익은 지배주주의 몫 — EPS·PER·ROE 가 그 기준이다(DART·야후 쪽도 같다). 전체 순이익으로는 LG에너지솔루션이 PER '적자' 에 순이익
    # +808억이었다(자회사의 남의 몫까지 더한 것). 그 줄이 덜 찬 회사(별도 재무제표만 내는 곳)는 전체 순이익이 곧 제 몫이다
    전체, 지배 = 줄("당기순이익", "순이익"), 줄("지배주주순이익")
    순익 = [None if v is None else v * 억
          for v in (전체 if any(a is not None and b is None for a, b in zip(전체, 지배)) else 지배)]
    eps, roe, 부채 = 줄("EPS"), 줄("ROE"), 줄("부채비율")
    있는해 = [i for i in range(len(해들)) if 매출[i] is not None or 순익[i] is not None]
    out: dict = {}
    if any(v is not None for v in 매출):
        out["rev_years"], out["rev_hist"] = 해들, 매출
    if any(v is not None for v in eps):
        out["eps_years"], out["eps_hist"] = 해들, eps
    if 있는해:
        i = 있는해[-1]
        out.update(fin_year=해들[i], revenue=매출[i], op_income=영업[i], net_income=순익[i], roe=roe[i],
                   debt_ratio=부채[i])
        if i > 0:
            out.update(op_income_prev=영업[i - 1], net_income_prev=순익[i - 1])
    return {k: v for k, v in out.items() if v is not None}


#: 네이버 연간 실적의 추정 열 → 컨센서스 칸 (칸, 행 머리들, 금액인가 — 금액은 억원이라 원으로)
_컨센서스칸 = (
    ("revenue_est",    ("매출액", "영업수익", "순영업수익"), True),
    ("op_income_est",  ("영업이익",), True),
    ("net_income_est", ("당기순이익", "순이익"), True),
    ("eps_est",        ("EPS",), False),
    ("per_est",        ("PER",), False),
    ("bps_est",        ("BPS",), False),
    ("pbr_est",        ("PBR",), False),
    ("roe_est",        ("ROE",), False),
    ("op_margin_est",  ("영업이익률",), False),
    ("net_margin_est", ("순이익률",), False),
    ("debt_ratio_est", ("부채비율",), False),
    ("dps_est",        ("주당배당금",), False),
)


def 네이버_컨센서스_읽기(j) -> list[dict]:
    """네이버 종목 연간 실적의 추정 열(isConsensus 'Y' — 증권사 추정의 평균) → 연간 컨센서스 줄
    [{period: '2026', type: 'forecast', source: 'naver', revenue_est, op_income_est, net_income_est, eps_est,
    per_est, bps_est, pbr_est, roe_est, op_margin_est, net_margin_est, …}]. 금액은 억원 → 원, '-'(추정 없음)는 뺀다.

    야후는 국내 종목의 영업이익·순이익·PER·PBR·ROE 추정을 주지 않는다 — 재무 탭 예상(E) 열이 매출·EPS 두 줄뿐이었다
    (사용자: "예상 매출액나오는 건 좋은데 다른 지표는 없어서 허전해"). 운영에서 받아 본 모양(2026-12, 005930·000660):
    실적 세 해 + 추정 한 해, 추정 열의 부채비율·지배주주순이익은 '-'."""
    info = j.get("financeInfo") if isinstance(j, dict) else None
    if not isinstance(info, dict):
        return []
    열들 = sorted({(k[:4], k) for t in info.get("trTitleList") or []
                 if isinstance(t, dict) and str(t.get("isConsensus") or "N").upper() == "Y"
                 and len(k := str(t.get("key") or "")) >= 4 and k[:4].isdigit()})
    행 = _네이버행들(info)
    out: list[dict] = []
    for 해, k in 열들:
        줄: dict = {"period": 해, "type": "forecast", "source": "naver"}
        for 칸, 머리들, 금액 in _컨센서스칸:
            # 머리마다 차례로 — 첫 머리의 행이 있어도 그 열이 '-' 면 다음 머리(금융사의 '영업수익' 따위)를 본다
            for 머리 in 머리들:
                v = _네이버칸값(_네이버행(행, 머리), k)
                if v is not None:
                    줄[칸] = v * 1e8 if 금액 else v
                    break
        if len(줄) > 3:
            out.append(줄)
    return out


def 네이버_예상EPS(j) -> float | None:
    """네이버 종목 연간 실적 → 가장 가까운 추정 해의 EPS. 종목 종합의 '추정 EPS' 가 N/A 인 종목도 여기에는 든 곳이 많다(한미반도체
    2,761원 — '추정 없음' 이던 시가총액 1,000위 안 120곳 가운데 58곳). 둘 다 있는 30곳을 견줘 보니 모두 같은 값이다"""
    return next((v for 줄 in 네이버_컨센서스_읽기(j) if (v := 줄.get("eps_est"))), None)


def 국내_네이버(코드들: list[str], 동시: int = 4) -> dict[str, dict]:
    """종목마다 PER·PBR·EPS·BPS·배당수익률·예상 PER·예상 EPS·52주 고저 — KRX 가 로그인을 요구해 막힌 동안
    국내 지표는 주로 여기서 온다. {코드: {칸: 값, "at": 받은 때}} — 받은 것만. 종목마다 두 번 묻는 일이라
    service 가 시가총액 큰 것부터 몇십 곳씩 나눠 부른다"""
    if not 코드들:
        return {}
    시작 = time.time()
    try:
        받음 = asyncio.run(_네이버_여럿(코드들, 동시))
    except Exception as e:
        health.record_fail(이름_네이버, f"{type(e).__name__}")
        return {}
    지금 = time.time()
    out: dict[str, dict] = {}
    for code, d in 받음.items():
        줄 = {k: d[k] for k in _네이버칸 if d.get(k) is not None}
        if d.get("week52_high"):
            줄["high_52w"] = d["week52_high"]
        if d.get("week52_low"):
            줄["low_52w"] = d["week52_low"]
        줄.update(d.get("_연간") or {})
        줄["at"], 줄["v"] = 지금, 네이버_판
        out[code] = 줄
    if out:
        연간수 = sum(1 for d in 받음.values() if d.get("_연간"))
        health.record_ok(이름_네이버, _재기(시작), f"{len(out)}/{len(코드들)}종목 · 연간 실적 {연간수}")
    else:
        health.record_fail(이름_네이버, f"{len(코드들)}종목 중 하나도 못 받음")
    return out


#: 네이버 국내 ETF 목록 — 한 번에 국내 상장 ETF 전부(1,200곳 남짓)
NAVER_ETF = "https://finance.naver.com/api/sise/etfItemList.nhn"


def 국내_ETF_읽기(본문: object) -> dict[str, dict]:
    """네이버 ETF 목록 응답 → {코드: 스크리닝 기초 줄}. 시가총액(marketSum, 억원)은 ETF 의 순자산에 가깝다(스크리닝
    ETF 칸 이름 '순자산'), 거래대금(amonut)은 백만원, 3개월 수익률은 %. 모르는 꼴은 빈 것"""
    try:
        목록 = 본문["result"]["etfItemList"]  # type: ignore[index]
    except (KeyError, TypeError):
        return {}
    out: dict[str, dict] = {}
    for x in 목록 if isinstance(목록, list) else []:
        if not isinstance(x, dict):
            continue
        code = str(x.get("itemcode") or "").strip().upper()
        가격 = x.get("nowVal")
        if len(code) != 6 or not code.isalnum() or not isinstance(가격, (int, float)) or 가격 <= 0:
            continue

        def 수(k: str) -> float | None:
            v = x.get(k)
            return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None
        시총, 대금 = 수("marketSum"), 수("amonut")
        out[code] = {
            "symbol": code, "name": str(x.get("itemname") or code).strip(), "market": "KR", "exchange": "KOSPI",
            "price": float(가격), "change_rate": 수("changeRate"), "volume": 수("quant"),
            "market_cap": 시총 * 1e8 if 시총 else None, "return_3m": 수("threeMonthEarnRate"),
            "currency": "KRW", "country": "대한민국", "_거래대금": 대금 * 1e6 if 대금 else 0.0,
        }
    return out


def 국내_ETF() -> dict[str, dict] | None:
    """국내 상장 ETF 전부 — 사용자: "스크리닝에 안나오는 종목들 나오도록 해줘". 스크리닝 ETF 탭이 손으로 적은 23곳뿐
    이었다(국내는 KODEX 200 등 넷). 못 받으면 None"""
    import json

    import httpx

    from app.core.http import SSL
    시작 = time.time()
    try:
        r = httpx.get(NAVER_ETF, params={"etfType": 0, "targetColumn": "market_sum", "sortOrder": "desc"},
                      headers={"User-Agent": "Mozilla/5.0", "Referer": "https://finance.naver.com/sise/etf.naver"},
                      timeout=15, verify=SSL)
        r.raise_for_status()
        줄들 = 국내_ETF_읽기(json.loads(r.content.decode("euc-kr", "replace")))
    except Exception as e:
        health.record_fail(이름_국내ETF, f"{type(e).__name__}")
        return None
    if not 줄들:
        health.record_fail(이름_국내ETF, "목록이 비었음(응답 모양이 바뀜)")
        return None
    health.record_ok(이름_국내ETF, _재기(시작), f"{len(줄들):,}곳")
    return 줄들


def DART_해(오늘: date | None = None) -> str:
    """사업보고서가 다 나온 해 — 3월 말까지 공시하므로 4월부터는 지난해, 그 전엔 지지난해"""
    오늘 = 오늘 or date.today()
    return str(오늘.year - 1 if 오늘.month >= 4 else 오늘.year - 2)


def _매출흐름_잇기(줄들: dict[str, dict], 지난: dict[str, dict]) -> None:
    """그해 사업보고서의 매출 흐름(전전기·전기·당기)에 지난해 보고서의 전전기를 붙여 네 해로 — 3년 성장률은
    네 해가 있어야 낸다. 두 보고서에 다 있는 해는 그해 보고서의 값(고쳐 적은 값)을 쓴다"""
    for code, 줄 in 줄들.items():
        옛 = 지난.get(code) or {}
        해마다 = {y: v for y, v in zip(옛.get("rev_years") or [], 옛.get("rev_hist") or []) if v is not None}
        해마다.update({y: v for y, v in zip(줄.get("rev_years") or [], 줄.get("rev_hist") or []) if v is not None})
        if 해마다:
            줄["rev_years"] = sorted(해마다)
            줄["rev_hist"] = [해마다[y] for y in 줄["rev_years"]]


def 국내_DART(코드들: list[str]) -> dict | None:
    """국내 상장사의 매출·영업이익·순이익·자산·부채·자본(사업보고서 주요계정)과 네 해 매출 흐름(그해와
    지난해 사업보고서). DART 키가 없으면 None"""
    from app.core.config import settings
    if not settings.DART_API_KEY:
        return None
    from app.services.fundamentals.dart_service import dart_service
    시작, 해 = time.time(), DART_해()
    try:
        줄들 = dart_service.get_main_accounts_multi(코드들, 해)
    except Exception as e:
        health.record_fail(이름_DART, f"{type(e).__name__}")
        return None
    if len(줄들) < 300:
        health.record_fail(이름_DART, f"{len(줄들)}곳뿐({해}년)")
        return None
    try:
        _매출흐름_잇기(줄들, dart_service.get_main_accounts_multi(list(줄들), str(int(해) - 1)))
    except Exception as e:
        log.info("DART 지난해 사업보고서 실패(흐름은 세 해만): %s", type(e).__name__)
    health.record_ok(이름_DART, _재기(시작), f"{len(줄들):,}곳 · {해}년 사업보고서")
    return {"at": time.time(), "year": 해, "rows": 줄들}


def 미국_SEC() -> dict | None:
    """미국 상장사 연간 매출·순이익·영업이익·EPS·주당배당·현금흐름·설비투자·자본·부채·자산(SEC frames). 미국 회계기준을
    자기 나라 돈으로 적는 해외 상장사(MUFG 엔 · 엔브리지 캐나다 달러 …)는 지금 환율로 달러로 바꿔 넣는다. 국제회계기준으로
    적는 곳(SAP·소니 …)은 여기 없다 — 야후_연간재무"""
    from app.services.fundamentals import sec_frames
    시작 = time.time()
    받은환율 = 환율들() or {}
    달러 = {돈: 줄["usd"] for 돈, 줄 in (받은환율.get("rows") or {}).items()}
    try:
        줄들, 해 = sec_frames.fetch_fundamentals(환율=달러)
    except Exception as e:
        health.record_fail(이름_SEC, f"{type(e).__name__}")
        return None
    if not 줄들:
        까닭 = sec_frames.마지막_실패[0]
        health.record_fail(이름_SEC, f"못 받음 — {까닭}" if 까닭 else "못 받음(SEC 가 막혔거나 응답 모양이 바뀜)")
        return None
    해외 = sum(1 for 줄 in 줄들.values() if 줄.get("foreign"))
    health.record_ok(이름_SEC, _재기(시작), f"{len(줄들):,}종목(해외 {해외:,}) · {해}년"
                     + ("" if 달러 else " · 환율을 못 받아 자기 나라 돈으로 적는 회사는 빠짐"))
    return {"at": time.time(), "year": 해, "rows": 줄들, "v": SEC_판}


def 환율들(돈들: tuple[str, ...] = 장부돈들) -> dict | None:
    """돈 1 = 달러 얼마 → {"at", "v", "rows": {돈: {"usd": 값}}}. 야후 환율 종목의 5일 종가 중 마지막(spark — 운영에서 야후
    상세가 막혀도 되는 길). 받은 것만 — 모르는 돈의 재무는 바꾸지 않는다(틀린 순서보다 '모름' 이 낫다).

    '1달러 = 그 돈 얼마'(USDKRW=X)로 묻고 뒤집는다. spark 는 소수 넷째 자리에서 반올림해 줘서 거꾸로 물으면 작은 돈이 뭉개진다 —
    원화가 0.00075 대신 0.0007(6.6% 어긋남, 날에 따라 0.0008), 루피아가 0.0001(84%), 베트남 동은 0 이었다(운영)"""
    from app.services.market.price_fetcher import fetch_yf_closes
    심볼 = {f"USD{d}=X": d for d in 돈들 if d != "USD"}
    if not 심볼:
        return None
    시작 = time.time()
    try:
        받음 = asyncio.run(fetch_yf_closes(list(심볼), 기간="5d"))
    except Exception as e:
        health.record_fail(이름_환율, f"{type(e).__name__}")
        return None
    줄들 = {심볼[s]: {"usd": 1 / float(v[-1])} for s, v in 받음.items()
          if s in 심볼 and v and isinstance(v[-1], (int, float)) and v[-1] > 0}
    if not 줄들:
        health.record_fail(이름_환율, f"{len(심볼)}개 돈 중 하나도 못 받음(spark 가 막혔거나 쉬는 중)")
        return None
    health.record_ok(이름_환율, _재기(시작), f"{len(줄들)}/{len(심볼)}개 돈")
    return {"at": time.time(), "v": 환율_판, "rows": 줄들}


#: 네이버 해외 목록에서 읽는 것이 바뀌면 올린다 — 2: 한글 이름에 주식 수·배당을 더했다. 3: ETF 의 주식 수·분배금
네이버목록_판 = 3


def 미국_한글이름() -> dict | None:
    """네이버 해외주식 시가총액 목록 → {"at", "v", "rows": {티커: 한글 이름}, "shares": {티커: 주식 수}, "dps": {티커: 1년
    주당 배당(달러)}}"""
    from app.services.listings import naver_world
    시작 = time.time()
    try:
        받음 = naver_world.받기()
    except Exception as e:
        health.record_fail(이름_한글, f"{type(e).__name__}")
        return None
    if not 받음:
        health.record_fail(이름_한글, "못 받음(네이버가 막혔거나 응답 모양이 바뀜) — 주요 159곳만 한글")
        return None
    health.record_ok(이름_한글, _재기(시작), f"{len(받음['names']):,}종목 · 주식 수 {len(받음['shares']):,}종목")
    return {"at": time.time(), "v": 네이버목록_판, "rows": 받음["names"], "shares": 받음["shares"], "dps": 받음["dps"]}
