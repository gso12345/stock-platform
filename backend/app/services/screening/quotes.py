"""스크리닝 원천 — 한 번에 60종목씩 묻는 야후 묶음 호가에서 읽는 것(내년 예상 EPS·최근 1년 EPS·배당, ETF 의 PER·총보수·순자산),
국내 ETF 의 총보수·분배금(네이버), 나스닥 목록에 업종이 없는 종목의 업종(야후 검색).

종목마다 야후 상세(quoteSummary)를 묻는 것은 주요 종목 몇백 곳뿐이라, 나머지는 예상 PER 이 아예 없었다(운영: 시가총액
500위 밖 해외 종목의 90~100%). 묶음 호가는 같은 값을 요청 하나로 60곳씩 준다 — 대신 야후 열쇠(yahoo_crumb)가 있어야 한다.

부르는 쪽(service)은 sources 를 거쳐 부른다."""
from __future__ import annotations

import asyncio
import logging
import time

from app.core import health
from app.core.utils import safe_float as _수

log = logging.getLogger(__name__)

이름_호가 = "스크리닝 · 해외 예상 EPS·배당(야후 묶음 호가)"
이름_ETF정보 = "스크리닝 · 해외 ETF PER·총보수(야후 묶음 호가)"
이름_국내ETF정보 = "스크리닝 · 국내 ETF 총보수·분배금(네이버)"
이름_업종 = "스크리닝 · 해외 업종(야후 검색)"

#: 받는 법의 판(줄마다의 'v')
호가_판, ETF정보_판 = 1, 1
_묶음 = 60
_주식칸 = ("epsForward,epsTrailingTwelveMonths,dividendYield,trailingAnnualDividendRate,trailingAnnualDividendYield,"
        "regularMarketPrice")
_ETF칸 = "trailingPE,netExpenseRatio,dividendYield,trailingAnnualDividendYield,netAssets,regularMarketPrice"
#: 한 주 이익이 주가의 이 배를 넘으면 틀린 값이다 — 주식을 수백 대 1로 합친 작은 회사에 야후가 옛 주식 수로 센 EPS 를 준다
EPS_상한배 = 5


def _재기(시작: float) -> float:
    return (time.time() - 시작) * 1000


def _묶음호가(심볼들: list[str], 칸들: str, 이름: str) -> list[dict]:
    """야후 묶음 호가의 줄들. 열쇠가 막혔으면 거기서 그친다"""
    from app.services.market.price_fetcher.yahoo_quotes import _fetch_yf_quotes_authed_sync
    시작, 줄들 = time.time(), []
    for i in range(0, len(심볼들), _묶음):
        받음 = _fetch_yf_quotes_authed_sync(심볼들[i:i + _묶음], 칸들)
        if 받음 is None:
            break
        줄들 += [q for q in 받음 if isinstance(q, dict) and q.get("symbol")]
    if 줄들:
        health.record_ok(이름, _재기(시작), f"{len(줄들)}/{len(심볼들)}종목")
    elif 심볼들:
        health.record_fail(이름, f"{len(심볼들)}종목 중 하나도 못 받음(야후 열쇠가 막혔거나 쉬는 중)")
    return 줄들


def _배당률(q: dict) -> float:
    """묶음 호가의 배당수익률(%) — 앞으로 1년(dividendYield, 이미 %)이 먼저, 없으면 지난 1년. 둘 다 없으면 배당을 안 주는 것이라 0
    (배당 칸이 빈 해외 종목 50곳을 하나씩 확인했다 — 모두 배당이 없는 회사다). ADR 은 지난 1년치가 0 으로 오기도 한다(사노피·에릭슨)"""
    앞 = _수(q.get("dividendYield"))
    if 앞 and 앞 > 0:
        return round(앞, 2)
    뒤 = _수(q.get("trailingAnnualDividendYield"))
    return round(뒤 * 100, 2) if 뒤 and 뒤 > 0 else 0.0


def 호가_읽기(q: dict) -> dict:
    """묶음 호가 한 줄 → {forward_eps, eps, dividend_yield} — 아는 것만. EPS 는 시세와 같은 1주(ADR 1주)·달러다"""
    out: dict = {"dividend_yield": _배당률(q)}
    주가 = _수(q.get("regularMarketPrice"))
    for 칸, 이름 in (("forward_eps", "epsForward"), ("eps", "epsTrailingTwelveMonths")):
        v = _수(q.get(이름))
        if v and (not 주가 or abs(v) <= 주가 * EPS_상한배):
            out[칸] = round(v, 4)
    return out


def 미국_묶음호가(심볼들: list[str]) -> dict[str, dict]:
    """미국 종목들 → {종목: {forward_eps(내년 예상), eps(최근 1년), dividend_yield, "at"}} — 받은 것만"""
    지금 = time.time()
    return {q["symbol"]: {**호가_읽기(q), "at": 지금} for q in _묶음호가(심볼들, _주식칸, 이름_호가)}


def ETF호가_읽기(q: dict) -> dict:
    """미국 ETF 의 묶음 호가 한 줄 → {per, expense_ratio(%), dividend_yield(%), net_assets(달러)} — 아는 것만"""
    out: dict = {"dividend_yield": _배당률(q)}
    for 칸, 이름, 자리 in (("per", "trailingPE", 2), ("expense_ratio", "netExpenseRatio", 4), ("net_assets", "netAssets", 0)):
        v = _수(q.get(이름))
        if v and v > 0:
            out[칸] = round(v, 자리)
    return out


def 미국_ETF정보(심볼들: list[str]) -> dict[str, dict]:
    지금 = time.time()
    return {q["symbol"]: {**ETF호가_읽기(q), "at": 지금} for q in _묶음호가(심볼들, _ETF칸, 이름_ETF정보)}


NAVER_종합 = "https://m.stock.naver.com/api/stock/{코드}/integration"


def 국내ETF정보_읽기(j) -> dict:
    """네이버 종목 종합의 etfKeyIndicator → {expense_ratio(총보수 %), dividend_yield(지난 1년 분배율 %)} — 아는 것만"""
    칸들 = j.get("etfKeyIndicator") if isinstance(j, dict) else None
    if not isinstance(칸들, dict):
        return {}
    out = {}
    for 칸, 이름, 자리 in (("expense_ratio", "totalFee", 4), ("dividend_yield", "dividendYieldTtm", 2)):
        v = _수(칸들.get(이름))
        if v is not None and v >= 0:
            out[칸] = round(v, 자리)
    return out


async def _국내ETF_여럿(코드들: list[str], 동시: int) -> dict[str, dict]:
    import httpx

    from app.core.http import SSL
    from app.services.market.price_fetcher import NAVER_HEADERS
    sem = asyncio.Semaphore(동시)

    async def 하나(cl, 코드: str) -> dict:
        async with sem:
            try:
                r = await cl.get(NAVER_종합.format(코드=코드))
                return 국내ETF정보_읽기(r.json()) if r.status_code == 200 else {}
            except (httpx.HTTPError, ValueError):
                return {}

    async with httpx.AsyncClient(timeout=10, headers=NAVER_HEADERS, verify=SSL) as cl:
        return dict(zip(코드들, await asyncio.gather(*(하나(cl, c) for c in 코드들))))


def 국내_ETF정보(코드들: list[str], 동시: int = 4) -> dict[str, dict]:
    """국내 ETF 들 → {코드: {expense_ratio, dividend_yield, "at"}} — 종목마다 한 번씩 묻는다"""
    if not 코드들:
        return {}
    시작 = time.time()
    try:
        받음 = asyncio.run(_국내ETF_여럿(코드들, 동시))
    except Exception as e:
        health.record_fail(이름_국내ETF정보, f"{type(e).__name__}")
        return {}
    지금 = time.time()
    out = {c: {**v, "at": 지금} for c, v in 받음.items() if v}
    if out:
        health.record_ok(이름_국내ETF정보, _재기(시작), f"{len(out)}/{len(코드들)}종목")
    else:
        health.record_fail(이름_국내ETF정보, f"{len(코드들)}종목 중 하나도 못 받음")
    return out


_검색길 = "https://query2.finance.yahoo.com/v1/finance/search"


def 업종_읽기(j, 심볼: str) -> dict:
    """야후 검색 응답에서 바로 그 종목의 업종·산업 — 비슷한 이름의 다른 종목은 안 쓴다"""
    for q in (j.get("quotes") if isinstance(j, dict) else None) or []:
        if isinstance(q, dict) and q.get("symbol") == 심볼 and q.get("sector"):
            return {k: str(q[k]) for k in ("sector", "industry") if q.get(k)}
    return {}


async def _업종_여럿(심볼들: list[str], 동시: int) -> dict[str, dict]:
    import httpx

    from app.core.http import SSL
    from app.services.market.price_fetcher.yahoo_base import YF_HEADERS
    sem = asyncio.Semaphore(동시)

    async def 하나(cl, s: str) -> dict:
        async with sem:
            try:
                r = await cl.get(_검색길, params={"q": s, "quotesCount": 6, "newsCount": 0})
                return 업종_읽기(r.json(), s) if r.status_code == 200 else {}
            except (httpx.HTTPError, ValueError):
                return {}

    async with httpx.AsyncClient(timeout=10, headers=YF_HEADERS, verify=SSL) as cl:
        return dict(zip(심볼들, await asyncio.gather(*(하나(cl, s) for s in 심볼들))))


def 미국_업종(심볼들: list[str], 동시: int = 3) -> dict[str, dict]:
    """나스닥 목록에 업종이 없는 미국 종목들 → {종목: {sector, industry}}(야후의 영어 이름 — 표가 한글로 바꾼다). 받은 것만"""
    if not 심볼들:
        return {}
    시작 = time.time()
    try:
        받음 = {s: v for s, v in asyncio.run(_업종_여럿(심볼들, 동시)).items() if v}
    except Exception as e:
        health.record_fail(이름_업종, f"{type(e).__name__}")
        return {}
    health.record_ok(이름_업종, _재기(시작), f"{len(받음)}/{len(심볼들)}종목")
    return 받음
