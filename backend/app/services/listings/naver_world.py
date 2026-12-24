"""미국 종목의 한글 이름·주식 수·배당 — 네이버 해외주식 시가총액 목록.

사용자: "국내 해외 모두 한글로된 회사명이 나오도록 해줘". 미국 종목의 한글 이름은 코드에 적어 둔
주요 159곳(ticker_service.KO_NAME_MAP)뿐이었다. 네이버 해외주식은 거래소별 시가총액 순 목록에
종목마다 한글 이름(stockName, 예: '엔비디아')을 붙여 준다 — 쪽(100곳)마다 한 번이면 전 종목이다.

이 목록은 응답 모양을 여기서 확인할 수 없었다(검사 환경은 바깥에 못 나간다). 그래서
  · 종목 목록이 응답 어디에 있든 'stockName' 을 가진 dict 들의 목록을 찾아 읽고
  · 한글이 든 이름만 받고
  · 전부 합쳐 500곳이 안 되면 못 받은 것으로 친다(관리자 화면 '해외 한글 이름(네이버)' 에 남는다).
못 받으면 KO_NAME_MAP 과 영문 이름으로 나온다.

같은 목록에 달러 시가총액·시세·1년 주당 배당도 있다(2026-12-24 확인 — 72쪽, 7,040종목). 나스닥 목록은 주식을 쪼갠 뒤 몇
주씩 옛 주식 수를 주고(샌디스크가 8분의 1), 배당은 아예 안 준다 — 요청을 늘리지 않고 여기서 함께 읽는다
(market/share_counts · screening/table 이 쓴다).

ETF 는 목록이 따로다(5,871곳). 여기서는 주식 수와 1년 분배금만 읽는다 — 이름이 영문이다. 야후의 요약(순자산·배당)이 막힌
서버에서도 되는 길이고, 배당은 이쪽이 더 맞다: 순자산 10억 달러가 넘는 1,040곳을 실제로 준 분배금(야후 차트)과 견주면 두 배
넘게 어긋나는 곳이 야후 요약 92곳, 네이버 50곳이다(네이버와 다른 곳은 거의 차트에 12월 분배금이 아직 없는 곳이다). 야후 요약은
SPYI 를 0.48%(준 것은 12.4%), EWY 를 1.4%(12.7%)로 적었다.
"""
from __future__ import annotations

import logging
import re
import time
from datetime import datetime, timedelta, timezone

import httpx

from app.core.http import SSL

log = logging.getLogger(__name__)

목록주소 = "https://api.stock.naver.com/stock/exchange/{거래소}/marketValue"
거래소들 = ("NASDAQ", "NYSE", "AMEX")
쪽크기 = 100
ETF주소 = "https://api.stock.naver.com/etf/marketValue"
#: 이 목록은 한 쪽에 60곳까지만 준다(100 을 달라면 400 이다). 98쪽이면 다 받는다
ETF쪽크기, ETF최대쪽 = 60, 150
#: 거래소마다 이만큼까지만 넘긴다 — 시가총액 순이라 뒤쪽은 거래가 거의 없는 종목이다
최대쪽 = 60
최소이름수 = 500
#: 마지막 배당이 이만큼 지났으면 그만둔 것으로 친다 — 한 해에 한 번 주는 회사도 이보다는 자주 준다
배당_묵은날 = 400
_HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Referer": "https://m.stock.naver.com/"}
_한글 = re.compile(r"[가-힣]")
_심볼꼴 = re.compile(r"^[A-Z0-9][A-Z0-9.\-]{0,9}$")


def _종목들(j) -> list[dict]:
    """응답에서 종목 목록을 찾는다 — 'stockName' 을 가진 dict 가 든 첫 목록"""
    할일 = [j]
    while 할일:
        x = 할일.pop(0)
        if isinstance(x, list):
            if x and all(isinstance(v, dict) for v in x) and any("stockName" in v for v in x):
                return x
            할일.extend(v for v in x if isinstance(v, (dict, list)))
        elif isinstance(x, dict):
            할일.extend(v for v in x.values() if isinstance(v, (dict, list)))
    return []


def _티커(z: dict) -> str | None:
    """우리(야후) 꼴의 티커 — 'BRK.B' → 'BRK-B'. 티커 꼴이 아니면(우선주 'ABR PRD') None"""
    sym = str(z.get("symbolCode") or "").strip().upper()
    if not sym:
        sym = str(z.get("reutersCode") or "").strip().upper().split(".")[0]
    sym = sym.replace(".", "-")
    return sym if _심볼꼴.match(sym) else None


def 쪽_읽기(j) -> dict[str, str]:
    """한 쪽 → {티커: 한글 이름}"""
    out: dict[str, str] = {}
    for z in _종목들(j):
        이름 = str(z.get("stockName") or "").strip()
        if 이름 and _한글.search(이름) and (sym := _티커(z)):
            out[sym] = 이름
    return out


def _수(v) -> float | None:
    try:
        return float(str(v).replace(",", ""))
    except ValueError:
        return None


def 쪽_값들(j, 지금: datetime | None = None) -> dict[str, tuple[float | None, float | None]]:
    """한 쪽 → {티커: (주식 수 = 시가총액 ÷ 시세, 1년 주당 배당)}. 모르면 None, 달러가 아닌 줄은 둘 다 None.
    마지막으로 준 지 오래된 배당은 그만둔 것이라 0 으로 친다"""
    옛날 = ((지금 or datetime.now(timezone.utc)) - timedelta(days=배당_묵은날)).strftime("%Y-%m-%d")
    out: dict[str, tuple[float | None, float | None]] = {}
    for z in _종목들(j):
        if not (sym := _티커(z)):
            continue
        돈 = z.get("currencyType")
        if (돈.get("code") if isinstance(돈, dict) else None) not in (None, "USD"):
            out[sym] = (None, None)
            continue
        시총, 배당 = _수(z.get("marketValueRaw")), _수(z.get("dividend"))
        시세 = _수(z.get("closePriceRaw") or z.get("closePrice"))      # ETF 목록에는 글자('673.60')로만 있다
        준때 = str(z.get("dividendPayAt") or "")[:10]
        out[sym] = (시총 / 시세 if 시총 and 시세 and 시총 > 0 and 시세 > 0 else None,
                    0.0 if 배당 and 준때 and 준때 < 옛날 else 배당)
    return out


def _쪽들(client: httpx.Client, 주소: str, 크기: int, 최대: int):
    """목록을 앞쪽부터 한 쪽씩. 못 받거나, 빈 쪽이거나, 쪽을 넘겨도 같은 쪽이 오면 거기까지"""
    본것: set[str] = set()
    for 쪽 in range(1, 최대 + 1):
        try:
            r = client.get(주소, params={"page": 쪽, "pageSize": 크기})
            if r.status_code != 200:
                return
            j = r.json()
            온것 = 쪽_값들(j)
        except Exception as e:
            log.debug("네이버 해외 목록 %s %d쪽 실패: %s", 주소.rsplit("/", 2)[-2], 쪽, type(e).__name__)
            return
        if not 온것.keys() - 본것:
            return
        본것 |= 온것.keys()
        yield j, 온것
        time.sleep(0.1)


def 받기() -> dict[str, dict]:
    """{"names": {티커: 한글 이름}, "shares": {티커: 주식 수}, "dps": {티커: 1년 주당 배당(달러)}} — 주식 수·배당에는 ETF 도
    든다. 이름이 모자라면(최소이름수 미만) 빈 것 — 부르는 쪽이 지난 것을 쓴다"""
    이름들: dict[str, str] = {}
    값들: dict[str, tuple[float | None, float | None]] = {}
    with httpx.Client(follow_redirects=True, verify=SSL, headers=_HEADERS, timeout=15) as client:
        for 거래소 in 거래소들:
            for j, 온것 in _쪽들(client, 목록주소.format(거래소=거래소), 쪽크기, 최대쪽):
                온이름 = 쪽_읽기(j)
                for t in 온것.keys() - 값들.keys():
                    값들[t] = 온것[t]
                    if t in 온이름:
                        이름들[t] = 온이름[t]
        if len(이름들) < 최소이름수:
            log.warning("네이버 해외 한글 이름이 모자람(%d곳)", len(이름들))
            return {}
        for _, 온것 in _쪽들(client, ETF주소, ETF쪽크기, ETF최대쪽):
            값들 = {**온것, **값들}
    return {"names": 이름들, "shares": {t: n for t, (n, _) in 값들.items() if n},
            "dps": {t: d for t, (_, d) in 값들.items() if d is not None}}
