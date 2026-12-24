"""국내 종목 시세 — 네이버 금융 모바일 API(무료, 실시간)."""
import asyncio
import logging
from datetime import datetime, timedelta, timezone

import httpx

from app.core.http import SSL
from app.core.utils import safe_float as _safe

log = logging.getLogger(__name__)


NAVER_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Linux; Android 10; SM-G981B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/80.0.3987.162 Mobile Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "ko-KR,ko;q=0.9",
    "Referer": "https://m.stock.naver.com/",
    "Origin": "https://m.stock.naver.com",
}


# ── 네이버 모바일 — 한국 주식 ──────────────────────────────
def _parse_kr_num(s) -> float:
    """'1,853조 2,703억', '29,704,413백만' 같은 한국식 숫자 파싱"""
    if s is None:
        return 0
    # 네이버는 주당 값에 '원' 을 붙여 준다('31,809원' · '-118원') — 예전엔 그대로 읽어 0 이 되어, 국내 EPS·BPS·예상 EPS 가
    # 스크리닝 표에서 통째로 비었다(운영: EPS 2,877곳 중 0곳, 점검)
    s = str(s).replace(",", "").replace(" ", "").replace("원", "")
    total = 0.0
    try:
        if "조" in s:
            parts = s.split("조")
            total += float(parts[0] or 0) * 1e12
            s = parts[1] if len(parts) > 1 else ""
        if "억" in s:
            parts = s.split("억")
            total += float(parts[0] or 0) * 1e8
            s = parts[1] if len(parts) > 1 else ""
        if "백만" in s:  # "만" 전에 먼저 처리 (거래대금 단위)
            parts = s.split("백만")
            total += float(parts[0] or 0) * 1e6
            s = parts[1] if len(parts) > 1 else ""
        elif "만" in s:
            parts = s.split("만")
            total += float(parts[0] or 0) * 1e4
    except (ValueError, TypeError):
        pass
    return total or _safe(s) or 0


async def _fetch_naver_one(cl: httpx.AsyncClient, code6: str) -> dict | None:
    """공유 AsyncClient로 단일 네이버 종목 조회 (connection pool 재사용)"""
    try:
        basic_r, intg_r = await asyncio.gather(
            cl.get(f"https://m.stock.naver.com/api/stock/{code6}/basic"),
            cl.get(f"https://m.stock.naver.com/api/stock/{code6}/integration"),
            return_exceptions=True,
        )

        if not isinstance(basic_r, Exception) and basic_r.status_code == 200:
            b = basic_r.json()
        else:
            return None
        curr = _safe(b.get("closePrice"))
        if curr is None:
            return None
        chg  = _safe(b.get("compareToPreviousClosePrice")) or 0
        chgr = _safe(b.get("fluctuationsRatio")) or 0

        info: dict = {}
        if not isinstance(intg_r, Exception) and intg_r.status_code == 200:
            for item in (intg_r.json().get("totalInfos") or []):
                code_key = str(item.get("code","")).lower()
                info[code_key] = item.get("value","")

        def num(key): return _parse_kr_num(info.get(key.lower()))
        def pct(key):
            v = str(info.get(key.lower(),"")).replace("%","").replace("배","").replace(",","")
            return _safe(v)

        exchange = str(b.get("stockExchangeType", {}).get("code", "KS"))
        market_suffix = ".KQ" if "KQ" in exchange or "KOSDAQ" in exchange.upper() else ".KS"

        return {
            "symbol":         f"{code6}{market_suffix}",
            "name":           b.get("stockName",""),
            "price":          curr,
            "prev_close":     _parse_kr_num(info.get("lastcloseprice")) or (curr - chg),
            "change":         round(chg, 2),
            "change_rate":    round(chgr, 2),
            "open":           num("openPrice") or None,
            "high":           num("highPrice") or None,
            "low":            num("lowPrice") or None,
            "volume":         int(num("accumulatedTradingVolume")),
            "amount":         int(num("accumulatedTradingValue")),
            "market_cap":     int(num("marketValue")),
            "per":            pct("per"),
            "forward_per":    pct("cnsPer"),
            "pbr":            pct("pbr"),
            "eps":            num("eps") or None,
            # 선행 EPS 는 **한 번도 나온 적이 없었다.**
            #
            # info 의 열쇠는 위에서 전부 소문자로 낮춰 담는다(code_key).
            # 그런데 여기만 `info.get("cnsEps")` 로 대문자 E 를 섞어 찾고
            # 있었다 — 담긴 것은 "cnseps" 이므로 늘 None 이다.
            #
            # 바로 옆 선행 PER 은 멀쩡히 나왔다. 그쪽은 pct("cnsPer") 로
            # 부르고 pct 는 안에서 key.lower() 를 하기 때문이다. 그래서
            # '선행 PER 은 되는데 선행 EPS 만 빈칸' 이라는, 원인을 짐작하기
            # 어려운 모양이 됐다.
            #
            # 이제 셋 다 num() 으로 부른다 — num 도 안에서 소문자로
            # 낮추므로 같은 실수가 다시 날 자리가 없다.
            #
            # (주석을 문자열로 쓰면 안 된다. 파이썬은 나란한 문자열을
            #  이어 붙이므로 그 글이 **열쇠 이름에 붙어** forward_eps 가
            #  통째로 사라진다. 실제로 한 번 그렇게 썼다가 확인하고 고쳤다.)
            "forward_eps":    num("cnsEps") or None,
            "bps":            num("bps") or None,
            "dividend_yield": pct("dividendYieldRatio"),
            #: 지난 1년 주당 배당(특별 배당까지) — 위 배당수익률의 분자
            "dps":            num("dividend") or None,
            "week52_high":    num("highPriceOf52Weeks") or None,
            "week52_low":     num("lowPriceOf52Weeks") or None,
            "foreign_rate":   pct("foreignRate"),
            "currency":       "KRW",
            "market":         "KOSDAQ" if "KQ" in exchange else "KOSPI",
        }
    except Exception as e:
        log.debug(f"네이버 주식 {code6} 실패: {e}")
        return None


async def fetch_naver_stock(code6: str) -> dict | None:
    """네이버 모바일 API (basic + integration) 로 한국 종목 실시간 조회.

    클라이언트는 빌려 쓴다(core/http.빌린_비동기) — 서버 루프에서는 연결을 같이 쓰고, 다른 루프에서는 예전처럼
    지었다 닫는다. 예전엔 부를 때마다 새로 지어 TLS 악수를 매번 새로 했다(종목 상세가 요청마다 부른다)."""
    from app.core.http import 빌린_비동기
    async with 빌린_비동기("naver", timeout=10, headers=NAVER_HEADERS) as cl:
        return await _fetch_naver_one(cl, code6)


async def _fetch_naver_price_only(cl: httpx.AsyncClient, code6: str) -> dict | None:
    """가격·등락만 가져온다 (basic 1회).

    전체 조회(_fetch_naver_one)는 종목당 basic + integration 2회를 쓴다.
    integration 이 주는 값(시가총액·PER·52주 등)은 초 단위로 변하지 않으므로,
    자주 도는 실시간 갱신에서는 가격만 받아 기존 캐시에 덮어쓰면 된다.
    요청 수가 절반이 되어 그만큼 주기를 당길 수 있다."""
    try:
        r = await cl.get(f"https://m.stock.naver.com/api/stock/{code6}/basic")
        if r.status_code != 200:
            return None
        b = r.json()
        curr = _safe(b.get("closePrice"))
        if curr is None:
            return None
        exchange = str(b.get("stockExchangeType", {}).get("code", "KS"))
        suffix = ".KQ" if "KQ" in exchange or "KOSDAQ" in exchange.upper() else ".KS"
        return {
            "symbol":      f"{code6}{suffix}",
            "name":        b.get("stockName", ""),
            "price":       curr,
            "change":      round(_safe(b.get("compareToPreviousClosePrice")) or 0, 2),
            "change_rate": round(_safe(b.get("fluctuationsRatio")) or 0, 2),
            "currency":    "KRW",
            "market":      "KOSDAQ" if "KQ" in exchange else "KOSPI",
        }
    except Exception:
        return None


async def fetch_naver_prices_light(codes: list[str], concurrency: int = 20) -> dict[str, dict]:
    """여러 국내 종목의 가격만 조회.

    동시 요청 수를 제한한다. 예전 fetch_naver_stocks 는 종목 수만큼 무제한으로
    gather 해서, 종목이 많으면 httpx 커넥션 풀(기본 100)을 넘겨 대기하다
    타임아웃으로 조용히 실패했다."""
    if not codes:
        return {}
    sem = asyncio.Semaphore(concurrency)

    async def one(cl, code):
        async with sem:
            return await _fetch_naver_price_only(cl, code)

    async with httpx.AsyncClient(timeout=8, headers=NAVER_HEADERS, verify=SSL) as cl:
        results = await asyncio.gather(*[one(cl, c) for c in codes], return_exceptions=True)
    return {c: r for c, r in zip(codes, results) if isinstance(r, dict) and r}


async def fetch_naver_stocks(codes: list[str]) -> dict[str, dict]:
    """여러 한국 종목 병렬 조회 — 단일 AsyncClient로 connection pool 재사용"""
    if not codes:
        return {}
    async with httpx.AsyncClient(timeout=10, headers=NAVER_HEADERS, verify=SSL) as cl:
        results = await asyncio.gather(
            *[_fetch_naver_one(cl, c) for c in codes],
            return_exceptions=True,
        )
    out = {}
    for code, r in zip(codes, results):
        if isinstance(r, dict) and r:
            out[code] = r
    return out


#: 종목 하나의 종가 차트 — 단위는 day·month
_차트길 = "https://api.stock.naver.com/chart/domestic/item/{코드}/{단위}"


def 네이버차트_읽기(j) -> list[tuple[int, float]]:
    """[{"localDate": "20261224", "closePrice": 1234}] → [(그날 0시(UTC)의 유닉스 초, 종가)] 오래된 날부터.
    종가가 없는 날은 뺀다"""
    out = []
    for x in j if isinstance(j, list) else []:
        날, 값 = (str(x.get("localDate") or ""), _safe(x.get("closePrice"))) if isinstance(x, dict) else ("", None)
        if len(날) == 8 and 날.isdigit() and 값 and 값 > 0:
            out.append((int(datetime.strptime(날, "%Y%m%d").replace(tzinfo=timezone.utc).timestamp()), 값))
    return sorted(out)


async def fetch_naver_closes(codes: list[str], 단위: str = "day", 며칠: int = 380,
                             concurrency: int = 4) -> dict[str, list[tuple[int, float]]]:
    """국내 종목의 종가 → {코드: [(유닉스 초, 종가)]}. 종목마다 한 번씩 묻는다 — 야후 묶음 시세에 없는 종목(코넥스 일부, 새
    꼴의 종목 코드)에만 쓴다"""
    if not codes:
        return {}
    끝 = datetime.now(timezone(timedelta(hours=9)))
    값들 = {"startDateTime": f"{끝 - timedelta(days=며칠):%Y%m%d}0000", "endDateTime": f"{끝:%Y%m%d}2359"}
    sem = asyncio.Semaphore(concurrency)

    async def 하나(cl, 코드: str) -> list[tuple[int, float]]:
        async with sem:
            try:
                r = await cl.get(_차트길.format(코드=코드, 단위=단위), params=값들)
                return 네이버차트_읽기(r.json()) if r.status_code == 200 else []
            except (httpx.HTTPError, ValueError):
                return []

    async with httpx.AsyncClient(timeout=10, headers=NAVER_HEADERS, verify=SSL) as cl:
        받음 = await asyncio.gather(*(하나(cl, c) for c in codes))
    return {c: v for c, v in zip(codes, 받음) if v}
