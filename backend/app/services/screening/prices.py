"""스크리닝 원천 — 시세에서 나오는 지표: 52주 고저·기간 수익률·RSI·이격도·변동성(1년 일별 종가)과 베타(다섯 해 월별 종가).
야후 묶음 시세(spark — 열쇠 없이 되는 길)로 묻고, 거기 없는 국내 종목만 네이버 차트에 종목마다 묻는다.

부르는 쪽(service)은 sources 를 거쳐 부른다."""
from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime, timezone

from app.core import health

log = logging.getLogger(__name__)

이름_시세 = "스크리닝 · 해외 52주·수익률(야후 1년 시세)"
이름_국내시세 = "스크리닝 · 국내 1년 수익률·RSI(야후 1년 시세)"
이름_베타 = "스크리닝 · 베타(야후 다섯 해 월별 시세)"

#: 1년 시세 줄의 판 — 6개월 수익률·200일선 이격도·변동성이 붙은 줄(퀀트 점수가 전 종목 분포로 쓴다). 국내 1년
#: 수익률도 이 판부터 나온다(아래 일년_최소거래일). 옛 판 줄은 받은 지 20시간이 안 됐어도 먼저 다시 받는다.
#: 3 — 베타와 종가 수(days)가 붙은 줄
시세_판 = 3
#: 1년 수익률을 '받은 첫날 대비' 로 낼 만큼 긴가(거래일). 받는 기간(1y)이 1년이라 첫날이 곧 1년 전이다 — 상장한 지
#: 1년이 안 된 종목만 첫날이 상장일이라 거른다. 예전엔 245 였는데 국내 증시는 휴장일이 많아 1년 거래일이 244일
#: 안팎이다(2026년: 평일 261 − 휴장 17). 그래서 국내 주식은 거의 다 1년 수익률이 비었고, 퀀트의 12-1 모멘텀을
#: 주요 종목 281곳끼리만 견줬다(운영 확인)
일년_최소거래일 = 235

#: 국내 거래소 → 야후 종목 꼬리. 코스닥 글로벌은 이름만 다른 코스닥이고, 코넥스도 야후에서는 .KQ 다(20곳 중 16곳이 온다 — 나머지는
#: 네이버). 예전엔 둘을 몰라 1년 시세를 아예 안 물었다(사용자: "스크리닝에 안나오는 지표 없도록 해줘")
야후꼬리 = {"KOSPI": ".KS", "KOSDAQ": ".KQ", "KOSDAQ GLOBAL": ".KQ", "KONEX": ".KQ"}

#: 베타를 재는 잣대 — 야후와 같다(다섯 해 월별 종가, 미국 S&P 500 · 국내 코스피)
미국지수, 국내지수 = "^GSPC", "^KS11"
#: 견줄 달이 이보다 적으면 베타를 안 낸다 — 몇 달치로는 다음 달에 딴 숫자가 된다
베타_최소달 = 12
#: 국내 종목은 한 달 새 이 배 넘게 뛰거나 이 배의 하나로 준 달을 뺀다. 거래가 멈춘 사이 주식을 합치거나 줄인(감자) 종목의 월별 시세를 야후가
#: 안 고쳐 준다(STX 가 한 달에 116배 — 베타 −114.9, 빼면 2.33). 국내는 하루 30% 가 끝이라 그런 달이 실제로는 거의 없다. 미국은 실제로
#: 한 달에 스무 배 넘게 뛰는 종목이 있어(샤프링크 24배) 그대로 센다
국내_튄달 = 5
#: 야후에 없는 종목을 네이버에 묻는 수의 상한(한 차례) — 야후가 도중에 막혀 많이 비면 네이버에 몰아 묻지 않고 다음 차례로 미룬다
네이버_최대 = 60


def _재기(시작: float) -> float:
    return (time.time() - 시작) * 1000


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


def _시세줄(종가들: list[float]) -> dict:
    """한 종목의 줄 — 지표와 종가 수(days: 막 상장해 빈 칸의 까닭을 적는 데 쓴다). 갓 상장해 지표를 못 내는 종목도 그동안의
    고저는 있다"""
    if not 종가들:
        return {}
    고저 = {"high_52w": round(max(종가들), 4), "low_52w": round(min(종가들), 4)}
    return {**고저, **시세흐름_지표(종가들), "days": len(종가들)}


def _시세흐름(심볼들: list[str], 이름: str, 모자란것=None) -> dict[str, dict]:
    """야후 종목들의 1년 일별 종가(spark) → {야후 종목: {52주 고저·수익률·RSI, "days", "at"}} — 받은 것만.
    모자란것: 야후에 없던 종목을 다른 데서 받는 함수({야후 종목: 종가들})"""
    if not 심볼들:
        return {}
    from app.services.market.price_fetcher import fetch_yf_closes
    시작 = time.time()
    try:
        받음 = asyncio.run(fetch_yf_closes(심볼들))
    except Exception as e:
        health.record_fail(이름, f"{type(e).__name__}")
        return {}
    더 = {}
    if 모자란것 is not None and 받음 and (빈 := [s for s in 심볼들 if not 받음.get(s)]):
        더 = 모자란것(빈)
    지금 = time.time()
    out = {s: {**줄, "at": 지금} for s, v in {**받음, **더}.items() if (줄 := _시세줄(v))}
    if out:
        health.record_ok(이름, _재기(시작), f"{len(out)}/{len(심볼들)}종목" + (f" · 네이버 {len(더)}" if 더 else ""))
    else:
        health.record_fail(이름, f"{len(심볼들)}종목 중 하나도 못 받음(spark 가 막혔거나 쉬는 중)")
    return out


def 미국_시세흐름(심볼들: list[str]) -> dict[str, dict]:
    """미국 종목들의 1년 시세 → {종목: {52주 고저·수익률·RSI, "at"}}. 주요 500여 곳 밖의 전 종목은 종목별 야후 줄이
    없어 52주 고점 대비·수익률·RSI 가 비었다 — service 가 시가총액 큰 것부터 나눠 부른다"""
    return _시세흐름(심볼들, 이름_시세)


def _네이버_종가(코드들: list[str], 단위: str = "day", 며칠: int = 380) -> dict[str, list]:
    """네이버 차트의 종가 — 못 받으면 빈 것(야후로 받은 것은 그대로 쓴다)"""
    from app.services.market.price_fetcher import fetch_naver_closes
    try:
        return asyncio.run(fetch_naver_closes(코드들[:네이버_최대], 단위, 며칠))
    except Exception as e:
        log.info("네이버 차트 종가 실패: %s", type(e).__name__)
        return {}


def 국내_시세흐름(거래소: dict[str, str]) -> dict[str, dict]:
    """국내 종목들(코드 → KOSPI·KOSDAQ·KONEX …)의 1년 시세(야후 005930.KS·247540.KQ) → {코드: {52주 고저·수익률·RSI, "at"}}.
    KRX 가 로그인을 요구한 뒤로 1년 수익률·RSI 는 주요 종목(야후 줄)에만 있었다(GitHub 에는 1년 전 표가 없다). 야후가
    모르는 종목(코넥스 일부, 숫자·글자가 섞인 새 코드)은 네이버 차트로 메운다"""
    야후 = {f"{c}{야후꼬리[x]}": c for c, x in 거래소.items() if x in 야후꼬리}

    def 네이버로(빈: list[str]) -> dict[str, list[float]]:
        받음 = _네이버_종가([야후[s] for s in 빈])
        return {s: [v for _, v in 받음[야후[s]]] for s in 빈 if 야후[s] in 받음}
    return {야후[s]: v for s, v in _시세흐름(list(야후), 이름_국내시세, 네이버로).items() if s in 야후}


# ── 베타 ────────────────────────────────────────────────────
def _달마다(짝들: list[tuple[int, float]]) -> dict[int, float]:
    """[(유닉스 초, 종가)] → {그달(해×12+달): 그달의 마지막 종가}. 야후의 월별 봉은 그 거래소의 달 첫날 0시라 UTC 로는 전달
    마지막 날일 수 있다(서울 −9시간) — 열두 시간을 더해 달을 읽는다"""
    out: dict[int, float] = {}
    for 때, 값 in sorted(짝들):
        날 = datetime.fromtimestamp(때 + 43200, tz=timezone.utc)
        out[날.year * 12 + 날.month] = 값
    return out


def 베타_셈(종목: dict[int, float], 지수: dict[int, float], 튄달: float | None = None) -> tuple[float | None, int]:
    """달마다의 종가 둘 → (베타, 견준 달 수). 야후와 같은 셈 — 월 수익률의 공분산 ÷ 지수의 분산. 견줄 달이 모자라면 (None, 달 수).
    튄달 — 한 달 새 이 배 넘게(또는 이 배의 하나로) 바뀐 달은 뺀다"""
    짝들 = []
    for 달 in sorted(종목):
        if 달 - 1 in 종목 and 달 in 지수 and 달 - 1 in 지수 and 종목[달 - 1] > 0 and 지수[달 - 1] > 0:
            배 = 종목[달] / 종목[달 - 1]
            if 튄달 is None or 1 / 튄달 < 배 < 튄달:
                짝들.append((배 - 1, 지수[달] / 지수[달 - 1] - 1))
    n = len(짝들)
    if n < 베타_최소달:
        return None, n
    평균x, 평균y = sum(x for x, _ in 짝들) / n, sum(y for _, y in 짝들) / n
    분산 = sum((y - 평균y) ** 2 for _, y in 짝들)
    if 분산 <= 0:
        return None, n
    return round(sum((x - 평균x) * (y - 평균y) for x, y in 짝들) / 분산, 3), n


def _베타들(심볼들: list[str], 지수: str, 모자란것=None, 튄달: float | None = None) -> dict[str, dict]:
    if not 심볼들:
        return {}
    from app.services.market.price_fetcher import fetch_yf_closes
    from app.services.market.price_fetcher.yahoo_spark import 날짜종가들_읽기
    시작 = time.time()
    try:
        받음 = asyncio.run(fetch_yf_closes([지수, *심볼들], 기간="5y", 읽기=날짜종가들_읽기, 간격="1mo"))
    except Exception as e:
        health.record_fail(이름_베타, f"{type(e).__name__}")
        return {}
    지수달 = _달마다(받음.pop(지수, []))
    if len(지수달) <= 베타_최소달:
        health.record_fail(이름_베타, f"지수({지수})의 월별 종가를 못 받음")
        return {}
    if 모자란것 is not None and 받음 and (빈 := [s for s in 심볼들 if not 받음.get(s)]):
        받음 = {**받음, **모자란것(빈)}
    out = {}
    for s in 심볼들:
        if 짝들 := 받음.get(s):
            베타, 달수 = 베타_셈(_달마다(짝들), 지수달, 튄달)
            out[s] = {"months": 달수, **({} if 베타 is None else {"beta": 베타})}
    if out:
        health.record_ok(이름_베타, _재기(시작), f"{len(out)}/{len(심볼들)}종목 · {지수}")
    else:
        health.record_fail(이름_베타, f"{len(심볼들)}종목 중 하나도 못 받음")
    return out


def 미국_베타(심볼들: list[str]) -> dict[str, dict]:
    """{종목: {"beta": S&P 500 에 견준 베타, "months": 견준 달 수}} — 견줄 달이 모자라면 달 수만. 야후가 주요 종목에 주는 베타와
    같은 정의라 섞어 세워도 된다(재어 보니 가운데 차이 0.03)"""
    return _베타들(심볼들, 미국지수)


def 국내_베타(거래소: dict[str, str]) -> dict[str, dict]:
    """국내 종목들(코드 → 거래소) → {코드: {"beta": 코스피에 견준 베타, "months"}}. 야후가 모르는 종목은 네이버 월봉으로"""
    야후 = {f"{c}{야후꼬리[x]}": c for c, x in 거래소.items() if x in 야후꼬리}

    def 네이버로(빈: list[str]) -> dict[str, list]:
        받음 = _네이버_종가([야후[s] for s in 빈], "month", 5 * 366)
        return {s: 받음[야후[s]] for s in 빈 if 야후[s] in 받음}
    return {야후[s]: v for s, v in _베타들(list(야후), 국내지수, 네이버로, 국내_튄달).items() if s in 야후}
