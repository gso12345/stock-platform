"""스크리닝 원천 — 전 종목을 한 번에(또는 조금씩 돌아가며) 주는 곳들. 받기만 한다 — 언제 받을지는
service 가 정한다. 모두 {"at": 받은 때, "rows": {종목: {칸: 값}}} 꼴로 돌려주고(남길 때도 이 꼴),
못 받으면 None. 관리자 화면(시스템 → 바깥 원천)에 이름마다 성공·실패가 남는다 — 운영에서 어느 원천이
되는지는 거기서 본다(검사 환경은 바깥에 못 나가서 실제 응답을 여기서 확인할 수 없었다).
"""
from __future__ import annotations

import asyncio
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

from app.core import health
from app.core.cpu import 낮은_우선순위

log = logging.getLogger(__name__)

이름_KRX = "스크리닝 · 국내 지표(KRX)"
이름_깃헙 = "스크리닝 · 국내 산업·수익률(GitHub)"
이름_네이버 = "스크리닝 · 국내 지표(네이버 종목별)"
이름_시세 = "스크리닝 · 해외 52주·수익률(야후 1년 시세)"
이름_국내시세 = "스크리닝 · 국내 1년 수익률·RSI(야후 1년 시세)"
이름_DART = "스크리닝 · 국내 재무(DART)"
이름_SEC = "스크리닝 · 미국 재무(SEC)"
이름_야후재무 = "스크리닝 · 해외 회사 연간 재무(야후)"
이름_한글 = "스크리닝 · 해외 한글 이름(네이버)"
이름_환율 = "스크리닝 · 해외 회사 장부 돈 환율(야후 시세)"
이름_국내ETF = "스크리닝 · 국내 ETF 목록(네이버)"

#: 받는 법이 바뀐 원천의 판 — DB 에 남은 옛 판은 곧바로 새로 받는다(service). 예전엔 SEC 를 받은 지 7일이 안 됐으면
#: 새 받는 법(해외 상장사·대체 태그·해마다 순이익)이 배포 뒤 최대 7일 동안 안 들어왔다
SEC_판 = 2
#: 네이버 종목 줄의 판 — 연간 실적(매출·이익·흐름)이 붙은 줄. 옛 판 줄은 받은 지 20시간이 안 됐어도 먼저 다시 받는다.
#: 3(2026-12): 네이버가 EPS·BPS·예상 EPS 를 '31,809원' 처럼 '원' 을 붙여 줘서 못 읽던 것을 읽는다(price_fetcher._parse_kr_num)
#: — 옛 판 줄은 그 칸들이 비어 있다
네이버_판 = 3
#: 1년 시세 줄의 판 — 6개월 수익률·200일선 이격도·변동성이 붙은 줄(퀀트 점수가 전 종목 분포로 쓴다). 국내 1년
#: 수익률도 이 판부터 나온다(아래 일년_최소거래일). 옛 판 줄은 받은 지 20시간이 안 됐어도 먼저 다시 받는다
시세_판 = 2
#: 야후 재무 줄의 판. 2 — 최근 분기의 주식 수·전체 자본(남의 몫까지)을 같이 받고, SEC 에 있는 회사도 받는다
야후재무_판 = 2
#: 1년 수익률을 '받은 첫날 대비' 로 낼 만큼 긴가(거래일). 받는 기간(1y)이 1년이라 첫날이 곧 1년 전이다 — 상장한 지
#: 1년이 안 된 종목만 첫날이 상장일이라 거른다. 예전엔 245 였는데 국내 증시는 휴장일이 많아 1년 거래일이 244일
#: 안팎이다(2026년: 평일 261 − 휴장 17). 그래서 국내 주식은 거의 다 1년 수익률이 비었고, 퀀트의 12-1 모멘텀을
#: 주요 종목 281곳끼리만 견줬다(운영 확인)
일년_최소거래일 = 235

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
                            d["_연간"] = 네이버_연간_읽기(r.json())
                    except Exception:
                        pass
            if d:
                out[code] = d
        await asyncio.gather(*(하나(c) for c in 코드들))
    return out


#: 네이버 종목 응답에서 스크리닝이 쓰는 칸
_네이버칸 = ("forward_per", "forward_eps", "per", "pbr", "eps", "bps", "dividend_yield")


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
    순익 = [None if v is None else v * 억 for v in 줄("당기순이익", "순이익")]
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


def 시세흐름_지표(종가들: list[float]) -> dict:
    """일별 종가(오래된 날부터, 1년 남짓) → 52주 고저·1/3/6/12개월 수익률·RSI(14)·200일선 이격도·연환산 변동성.
    거래일로 센다(21·63·126·252일). 200일선·변동성은 퀀트 점수가 한 종목을 매길 때와 같은 셈
    (quant_score.compute_momentum_volatility) — 전 종목 분포와 한 종목의 값이 같은 정의여야 견줄 수 있다"""
    if len(종가들) < 15:
        return {}
    import pandas as pd

    from app.services.market.yf_service.screening_row import _rsi14
    from app.services.quant.quant_score import compute_momentum_volatility
    끝 = 종가들[-1]
    일년 = 종가들[-252:]
    out = {"high_52w": round(max(일년), 4), "low_52w": round(min(일년), 4), "rsi": _rsi14(pd.Series(종가들))}
    for 칸, 날 in (("return_1m", 21), ("return_3m", 63), ("return_6m", 126), ("return_1y", 252)):
        자리 = len(종가들) - 1 - 날
        if 칸 == "return_1y" and 자리 < 0 and len(종가들) >= 일년_최소거래일:
            자리 = 0                                   # 휴장일만큼 모자란 1년 — 첫날로
        if 자리 >= 0 and 종가들[자리] > 0:
            out[칸] = round((끝 / 종가들[자리] - 1) * 100, 2)
    셈 = compute_momentum_volatility(list(종가들))
    for 칸 in ("ma200_dev", "volatility"):
        if 셈.get(칸) is not None:
            out[칸] = 셈[칸]
    return {k: v for k, v in out.items() if v is not None}


def _시세흐름(심볼들: list[str], 이름: str) -> dict[str, dict]:
    """야후 종목들의 1년 일별 종가(spark) → {야후 종목: {52주 고저·수익률·RSI, "at"}} — 받은 것만"""
    if not 심볼들:
        return {}
    from app.services.market.price_fetcher import fetch_yf_closes
    시작 = time.time()
    try:
        받음 = asyncio.run(fetch_yf_closes(심볼들))
    except Exception as e:
        health.record_fail(이름, f"{type(e).__name__}")
        return {}
    지금 = time.time()
    out = {s: {**지표, "at": 지금} for s, v in 받음.items() if (지표 := 시세흐름_지표(v))}
    if out:
        health.record_ok(이름, _재기(시작), f"{len(out)}/{len(심볼들)}종목")
    else:
        health.record_fail(이름, f"{len(심볼들)}종목 중 하나도 못 받음(spark 가 막혔거나 쉬는 중)")
    return out


def 미국_시세흐름(심볼들: list[str]) -> dict[str, dict]:
    """미국 종목들의 1년 시세 → {종목: {52주 고저·수익률·RSI, "at"}}. 주요 500여 곳 밖의 전 종목은 종목별 야후 줄이
    없어 52주 고점 대비·수익률·RSI 가 비었다 — service 가 시가총액 큰 것부터 나눠 부른다"""
    return _시세흐름(심볼들, 이름_시세)


#: 국내 거래소 → 야후 종목 꼬리. 코넥스는 야후에 없다
야후꼬리 = {"KOSPI": ".KS", "KOSDAQ": ".KQ"}


def 국내_시세흐름(거래소: dict[str, str]) -> dict[str, dict]:
    """국내 종목들(코드 → KOSPI·KOSDAQ)의 1년 시세(야후 005930.KS·247540.KQ) → {코드: {52주 고저·수익률·RSI, "at"}}.
    KRX 가 로그인을 요구한 뒤로 1년 수익률·RSI 는 주요 종목(야후 줄)에만 있었다(GitHub 에는 1년 전 표가 없다)"""
    야후 = {f"{c}{야후꼬리[x]}": c for c, x in 거래소.items() if x in 야후꼬리}
    return {야후[s]: v for s, v in _시세흐름(list(야후), 이름_국내시세).items() if s in 야후}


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


#: 표의 칸 → 야후 재무의 항목들(앞의 것이 먼저). 벌고 쓴 돈(흐름)과 쌓인 돈(잔액)
_야후흐름칸 = {
    "revenue": ("TotalRevenue", "OperatingRevenue"),
    "earnings": ("NetIncomeCommonStockholders", "NetIncome"),
    "op_income": ("OperatingIncome", "TotalOperatingIncomeAsReported"),
    "ocf": ("OperatingCashFlow",), "capex": ("CapitalExpenditure",),
    "dividends": ("CommonStockDividendPaid", "CashDividendsPaid"),
}
_야후잔액칸 = {
    "equity": ("CommonStockEquity", "StockholdersEquity"),
    "liabilities": ("TotalLiabilitiesNetMinorityInterest",), "assets": ("TotalAssets",),
    #: 남의 몫(비지배지분)까지 든 자본, 그때의 주식 수 — 주당 값을 낼 주식 수를 고르는 데 쓴다(table._주당_주식수)
    "equity_all": ("TotalEquityGrossMinorityInterest",), "shares": ("OrdinarySharesNumber", "ShareIssued"),
}


def _야후항목들(앞: str, 칸들: dict) -> list[str]:
    return [앞 + 이름 for 이름들 in 칸들.values() for 이름 in 이름들]


#: 요청 하나로 받는 항목 — 연간 모두, 최근 1년(trailing)의 흐름, 분기의 잔액. 총비용은 총매출을 되살릴 때 쓴다(야후재무._모으기)
_야후재무항목 = (*_야후항목들("annual", {**_야후흐름칸, **_야후잔액칸}), "annualTotalExpenses",
            *_야후항목들("trailing", _야후흐름칸), "trailingTotalExpenses", *_야후항목들("quarterly", _야후잔액칸))
#: 마지막 회계연도가 이보다 오래됐으면(날) 재무제표를 더 안 내는 회사다 — 몇 해 묵은 이익으로 PER 을 내지 않는다
_재무_묵음 = 800
#: SEC 에 연간 재무가 있는 회사는 이보다 새 값이 있을 때만 야후 것을 얹는다(날) — 더 묵었으면 SEC 의 지난해와 다를 게 없다
_최근_묵음 = 300


def 연간재무_줄(값들: dict, 오늘: date | None = None) -> dict:
    """야후 재무 값(골라받기 — {항목: {기간 끝: (값, 돈)}}) → SEC 줄과 같은 꼴(달러로, 지금 환율). 매출도 순이익도 없으면(펀드·
    우선주) 빈 것. 환율을 못 받으면 예외 — 틀린 돈으로 적느니 다음에 다시 묻는다.

    마지막 회계연도 뒤의 최근 1년 실적·최근 분기 재무상태가 있으면 '…_now' 칸에 따로 넣는다. 표는 그것으로 PER·PBR 을 낸다 —
    종목 상세(야후)와 같은 기준이고, 지난해 이익이 거의 없던 회사가 PER 2,100배(BP — 최근 1년으로는 12.7배)로 서지 않는다.
    성장률·흐름은 회계연도끼리 견준다.
    EPS 는 안 넣는다 — 원주 1주의 값이라 ADR 1주와 다르다. 표가 순이익 × 시세 ÷ 시가총액으로 낸다(table._시세주_EPS)"""
    from app.services.market import yahoo_financials as 야후재무
    배들: dict[str | None, float] = {}                 # 돈 → 달러(장부 돈을 바꾼 회사는 해마다 다르다)

    def 칸별(앞: str, 칸들: dict) -> dict[str, dict]:
        """{칸: {기간 끝: (값, 돈)}} — 앞의 항목이 덮는다"""
        return {칸: {날: 짝 for 이름 in reversed(이름들) for 날, 짝 in (값들.get(앞 + 이름) or {}).items()}
                for 칸, 이름들 in 칸들.items()}

    def 달러(표: dict, 칸: str, 날: str) -> float | None:
        if (짝 := 표.get(칸, {}).get(날)) is None:
            return None
        v, 돈 = 짝
        if 칸 == "shares":
            return round(v)                             # 주식 수 — 돈 이름이 같이 오지만 돈이 아니다
        if 돈 not in 배들:
            if (배 := 야후재무.환율(돈, "USD")) is None:
                raise OSError(f"환율을 못 받았다: {돈}")
            배들[돈] = 배
        v = round(v * 배들[돈])
        return abs(v) if 칸 in ("capex", "dividends") else v       # 나간 돈이라 음수로 온다 — SEC 는 양수로 적는다

    해표 = 칸별("annual", {**_야후흐름칸, **_야후잔액칸})
    해들 = sorted({*해표["revenue"], *해표["earnings"]})[-4:]
    if not 해들 or date.fromisoformat(해들[-1]) < (오늘 or date.today()) - timedelta(days=_재무_묵음):
        return {}
    끝 = 해들[-1]
    #: 52·53주로 세는 회사는 한 해가 1월 초에 끝나기도 한다(2026-01-03 → 2025년)
    햇수들 = [(date.fromisoformat(날) - timedelta(days=7)).year for 날 in 해들]
    줄: dict = {칸: v for 칸 in 해표 if (v := 달러(해표, 칸, 끝)) is not None}
    if 햇수들[-2:-1] == [햇수들[-1] - 1]:              # 바로 앞 해가 비면 두 해 성장이 '전년 대비' 가 된다
        줄.update({f"{칸}_prev": v for 칸 in ("earnings", "op_income") if (v := 달러(해표, 칸, 해들[-2])) is not None})
    줄.update(fin_year=햇수들[-1], fin_years=햇수들, foreign=1.0,
             rev_hist=[달러(해표, "revenue", 날) for 날 in 해들], ni_hist=[달러(해표, "earnings", 날) for 날 in 해들])
    if (돈 := next(칸들[끝][1] for 칸들 in (해표["revenue"], 해표["earnings"]) if 끝 in 칸들)) not in (None, "USD"):
        줄["fin_fx"] = 돈

    # 마지막 회계연도 뒤의 값 — 한 때의 것끼리만(매출만 최근 1년이고 순이익은 지난해면 이익률이 어긋난다)
    줄["fin_end"] = int(끝.replace("-", ""))
    for 표, 있어야 in ((칸별("trailing", _야후흐름칸), [칸 for 칸 in ("revenue", "earnings") if 칸 in 줄]),
                    (칸별("quarterly", _야후잔액칸), ["equity"])):
        때들 = set.intersection(*({날 for 날 in 표[칸] if 날 > 끝} for 칸 in 있어야))
        새 = {칸: v for 칸 in 표 if (v := 달러(표, 칸, max(때들))) is not None} if 때들 else {}
        if "revenue" in 새 or "earnings" in 새:
            줄["fin_end"] = int(max(때들).replace("-", ""))
        if ("ocf" in 새) != ("capex" in 새):            # 잉여현금흐름은 둘의 차다
            새.pop("ocf", None), 새.pop("capex", None)
        줄.update({f"{칸}_now": v for 칸, v in 새.items()})
    return 줄


def 최근값만(줄: dict, 오늘: date | None = None) -> dict:
    """SEC 에 연간 재무가 있는 회사의 야후 줄에서 가장 최근 값만 → {칸_now: 값, 장부가 달러가 아니면 "fin_fx": 그 돈}. 해마다의
    값·성장률은 SEC 것을 쓰니 들고 있지 않는다(3천 줄이면 몇 MB). 야후의 마지막 값이 묵었으면 빈 것 — SEC 의 지난해를 쓴다"""
    끝 = 줄.get("fin_end")
    if not 끝 or date(끝 // 10000, 끝 // 100 % 100, 끝 % 100) < (오늘 or date.today()) - timedelta(days=_최근_묵음):
        return {}
    값 = {f"{칸}_now": v for 칸 in (*_야후흐름칸, *_야후잔액칸) if (v := 줄.get(f"{칸}_now", 줄.get(칸))) is not None}
    return {**값, "fin_fx": 줄["fin_fx"]} if 값 and 줄.get("fin_fx") else 값


def 야후_연간재무(심볼들: list[str], 동시: int = 3) -> dict[str, dict]:
    """SEC 에 연간 재무가 없는 종목 → {종목: {**연간재무_줄, "at"}} — 받은 것만(재무제표가 없는 종목은 "at" 만).

    국제회계기준으로 적는 해외 회사(SAP·노보노디스크·소니·HSBC·셸 …)가 그렇다 — SEC 의 묶음 자료(frames)에는 미국 회계기준만
    있다. 그래서 스크리닝 해외 상위 2천 곳 가운데 해외 회사 387곳의 절반(204곳)이 PER·PBR 도 매출도 비어 있었다(운영 확인
    2026-12-24; 사용자: "스크리닝 지표가 아예 안나오는 종목이 있어"). 재무제표 탭과 같은 곳에 종목마다 요청 하나로
    묻는다 — service 가 시가총액 큰 것부터 나눠 부른다. 처음 열 곳이 다 막히면 그만 묻는다"""
    from app.services.market import yahoo_financials as 야후재무
    시작, out, 까닭 = time.time(), {}, ""

    def 하나(s: str):
        try:
            return 연간재무_줄(야후재무.골라받기(s, _야후재무항목))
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
        health.record_ok(이름_야후재무, _재기(시작), f"{len(out)}/{len(심볼들)}종목 · 재무제표 있음 "
                                            f"{sum('foreign' in v for v in out.values())}")
    elif 심볼들:
        health.record_fail(이름_야후재무, f"{len(심볼들)}종목 중 하나도 못 받음 — {까닭}")
    return out


def 환율들(돈들: tuple[str, ...] = 장부돈들) -> dict | None:
    """돈 1 = 달러 얼마 → {"at", "rows": {돈: {"usd": 값}}}. 야후 환율 종목(TWDUSD=X …)의 5일 종가 중 마지막(spark —
    운영에서 야후 상세가 막혀도 되는 길). 받은 것만 — 모르는 돈의 재무는 바꾸지 않는다(틀린 순서보다 '모름' 이 낫다)"""
    from app.services.market.price_fetcher import fetch_yf_closes
    심볼 = {f"{d}USD=X": d for d in 돈들 if d != "USD"}
    if not 심볼:
        return None
    시작 = time.time()
    try:
        받음 = asyncio.run(fetch_yf_closes(list(심볼), 기간="5d"))
    except Exception as e:
        health.record_fail(이름_환율, f"{type(e).__name__}")
        return None
    줄들 = {심볼[s]: {"usd": float(v[-1])} for s, v in 받음.items()
          if s in 심볼 and v and isinstance(v[-1], (int, float)) and v[-1] > 0}
    if not 줄들:
        health.record_fail(이름_환율, f"{len(심볼)}개 돈 중 하나도 못 받음(spark 가 막혔거나 쉬는 중)")
        return None
    health.record_ok(이름_환율, _재기(시작), f"{len(줄들)}/{len(심볼)}개 돈")
    return {"at": time.time(), "rows": 줄들}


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
