"""국내 지수의 지금 값과 일봉 — 네이버 금융."""
import asyncio
import logging
import os

import httpx

from app.core.backoff import 쉼표
from app.core.cache import cache
from app.core.http import SSL
from app.core.utils import safe_float as _safe

from .naver_stocks import NAVER_HEADERS

log = logging.getLogger(__name__)


# ── 네이버 모바일 — 한국 지수 ──────────────────────────────
# 네이버가 지수를 부르는 내부 코드.
#
# 코스닥150 이 화면에 0 으로 떠 있었다. 조회 경로는 넷이나 되는데
# (네이버 → 야후 → pykrx → KIS) 그중 어느 것도 이 지수를 못 가져왔다.
# 코드가 하나뿐이면 그게 틀렸을 때 그냥 조용히 실패한다 — 그래서
# 후보를 여러 개 두고 되는 것을 만나면 거기서 멈춘다.
# (금리·VKOSPI 조회가 이미 쓰는 방식이다)
#
# 아래 셋(KOSPI·KOSDAQ·KOSPI200)은 프로덕션에서 실제로 되는 것이 확인됐다.
# 그 아래 후보들은 확인하지 못했다 — 이 작업 환경은 네이버가 막혀 있다.
#
# 그래도 넣는 이유는, 위의 백오프가 붙어서 넣어 보는 값이 거의 0 이
# 됐기 때문이다. 다섯 회차 안에 안 되면 스스로 물러나고, 그 뒤로는
# 60회차(약 30분)에 한 번만 다시 찔러본다. 관리자 화면에는 왜 안 되는지가
# 이름과 함께 남는다.
#
# 확인 못 한 것을 넣는 것 자체가 코스닥150 을 만든 원인이었다. 달라진
# 것은 '넣어도 안전한가' 다 — 예전에는 안 되는 지수 하나가 매 회차
# 네 원천을 두드리며 나머지를 붙잡고 있었다.
NAVER_INDEX_CODES = {
    # ── 되는 것이 확인됨 ──
    "KOSPI":     ["KOSPI"],
    "KOSDAQ":    ["KOSDAQ"],
    "KOSPI200":  ["KPI200", "KOSPI200"],
    # ── 후보 (안 되면 스스로 물러난다) ──
    #
    # KRX300 을 뺐다. 코드 후보 셋을 다 걸어도 값이 안 왔고, 그 상태로
    # 화면에 자리를 차지했다 — 코스닥150 과 똑같은 일이 되풀이됐다.
    #
    # 여기 넣는 것은 '되는 걸 확인한 것' 만으로 한다. 확인 못 한 후보를
    # 넣어 두면 백오프가 요청은 막아 주지만, 그 지수가 화면 목록에는
    # 계속 남아서 "왜 안 나오냐" 를 다시 듣게 된다. 화면이 서버가 준
    # 것만 그리게 바꿨으므로(아래 fetch_naver_indices 참고) 여기서
    # 빠지면 화면에서도 저절로 빠진다.
    "KOSPI100":  ["KPI100", "KOSPI100", "KOSPI_100"],
}

#: 네이버에서 왜 못 가져왔는지 — 갱신 쪽에서 관리자 화면에 남길 때 쓴다
_네이버_지수_실패이유: dict[str, str] = {}
INDEX_DISPLAY = {
    "KOSPI":"코스피","KOSDAQ":"코스닥","KOSPI200":"코스피 200",
    "KOSPI100":"코스피 100",
}


async def fetch_naver_index(name: str) -> dict | None:
    """네이버 모바일 API로 한국 지수 조회.

    코드 후보를 차례로 걸어 본다. 되는 것을 만나면 그 코드를 기억해
    다음부터는 그것만 쓴다 — 매번 네 번씩 두드릴 이유가 없다."""
    codes = NAVER_INDEX_CODES.get(name)
    if not codes:
        return None

    # 지난번에 통한 코드가 있으면 그것부터
    if 기억 := cache.get(f"naver_idx_code:{name}"):
        codes = [기억] + [c for c in codes if c != 기억]

    마지막이유 = "코드 후보를 다 걸어 봤지만 응답이 없다"
    try:
        async with httpx.AsyncClient(timeout=8, headers=NAVER_HEADERS, verify=SSL) as cl:
            for code in codes:
                try:
                    r = await cl.get(f"https://m.stock.naver.com/api/index/{code}/basic")
                except Exception as e:
                    마지막이유 = f"연결 실패 ({type(e).__name__})"
                    continue
                if r.status_code != 200:
                    마지막이유 = f"HTTP {r.status_code} (코드 {code})"
                    continue
                try:
                    d = r.json()
                except Exception:
                    마지막이유 = f"JSON 이 아님 (코드 {code})"
                    continue
                curr = _safe(d.get("closePrice") or d.get("currentIndexValue") or d.get("indexValue"))
                if curr is None or curr <= 0:
                    마지막이유 = f"값이 비어 있음 (코드 {code})"
                    continue
                chg  = _safe(d.get("compareToPreviousClosePrice") or d.get("changeValue") or d.get("priceChange"))
                chgr = _safe(d.get("fluctuationsRatio") or d.get("changeRate") or d.get("rateOfChange"))
                # 통한 코드를 기억해 둔다 (하루)
                cache.set(f"naver_idx_code:{name}", code, 86400)
                return {
                    "index":       name,
                    "name":        INDEX_DISPLAY.get(name, name),
                    "value":       round(curr, 2),
                    "change":      round(chg or 0, 2),
                    "change_rate": round(chgr or 0, 2),
                }
    except Exception as e:
        마지막이유 = f"{type(e).__name__}"
    log.debug("네이버 지수 %s 실패: %s", name, 마지막이유)
    _네이버_지수_실패이유[name] = 마지막이유
    return None


# ── 안 되는 지수는 스스로 물러난다 ──────────────────────────
#
# 코스닥150 을 빼면서 배운 것. 안 되는 지수 하나가 목록에 남아 있으면
# 매 회차 네 원천(네이버·야후·pykrx·KIS)을 순서대로 두드리고, 그동안
# 나머지 지수도 함께 기다린다. 몇 달을 그렇게 돌았다.
#
# 그래서 지수 목록에 새 후보를 넣는 것 자체가 위험한 일이 됐다 —
# 맞는지 확인할 방법이 없으면 넣어 볼 수도 없다.
#
# 뉴스 피드에 쓴 방식을 그대로 가져온다. 연속으로 실패하면 쉬게 하고,
# 가끔만 다시 찔러본다. 그러면 후보를 넣어 보는 값이 거의 0 이 된다 —
# 되면 얻고, 안 되면 몇 분 만에 스스로 빠진다. 관리자 화면에는 왜
# 안 되는지가 남는다.
# 세는 일은 app/core/backoff.py 에 모았다 — 뉴스 피드·국내 금리도 같은
# 것을 각자 들고 있었다. 여기 이름들은 그대로 두고 속만 공용으로 바꾼다.
#
# 지수는 다섯 개뿐이라 '주기마다 전부 깨우기' 를 그대로 쓴다. 후보가
# 쉰 개가 넘는 금리 쪽과 달리, 다섯 개를 한꺼번에 깨워도 부담이 없다.
지수쉼표 = 쉼표(
    쉼_기준=int(os.getenv("INDEX_REST_AFTER", 5)),        #: 이만큼 연속 실패하면 쉰다
    되살림_주기=int(os.getenv("INDEX_PROBE_EVERY", 60)),   #: 몇 회차마다 다시 찔러보는지
)

#: 같은 딕셔너리를 가리킨다 (새로 만들면 두 벌이 따로 논다)
_지수_연속실패: dict[str, int] = 지수쉼표._연속실패
_지수_쉼_기준 = 지수쉼표.쉼_기준
_지수_되살림_주기 = 지수쉼표.되살림_주기


def 지수_실패기록(이름: str, 실패했나: bool) -> None:
    지수쉼표.기록(이름, 실패했나)


def 이번회차_지수(전체: list) -> list:
    """이번에 물어볼 지수. 쉬는 것은 가끔만 낀다.

    전부 쉬는 중이면 그래도 하나는 본다 — 아무것도 안 하면 되살아날
    길까지 막힌다. (골라내기가 그 규칙을 갖고 있다)"""
    return 지수쉼표.골라내기(전체)


async def fetch_naver_indices(names: "list[str] | None" = None) -> dict[str, dict]:
    """국내 지수 병렬 조회. 쉬는 지수는 빼고 묻는다."""
    전체 = names if names is not None else list(NAVER_INDEX_CODES)
    물어볼것 = 이번회차_지수(전체)
    results = await asyncio.gather(*[fetch_naver_index(n) for n in 물어볼것],
                                   return_exceptions=True)
    out = {}
    for name, r in zip(물어볼것, results):
        됐나 = isinstance(r, dict) and bool(r)
        지수_실패기록(name, not 됐나)
        if 됐나:
            out[name] = r
    return out


def _거래량(v) -> int:
    """빈 거래량(NaN)은 0 — int(NaN) 이 터지면 그 지수의 일봉 전체를 잃었다"""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return 0
    return int(f) if f == f and f not in (float("inf"), float("-inf")) else 0


#: 네이버 지수 일봉의 지수 코드 — 국내 지수 넷(대시보드 KR_INDICES)
NAVER_INDEX_CHART_CODE = {"KOSPI": "KOSPI", "KOSDAQ": "KOSDAQ", "KOSPI200": "KPI200", "KOSPI100": "KPI100"}
#: 기간 → 거슬러 볼 날 수(pykrx 와 같다). 'max' 는 네이버가 가진 첫날부터(코스피100 은 2014-11-17)
_지수기간_날수 = {"1d": 5, "5d": 9, "1mo": 31, "3mo": 92, "6mo": 183,
                 "1y": 366, "2y": 731, "3y": 1100, "5y": 1830, "10y": 3660}


def _네이버지수봉_읽기(줄들) -> list:
    """api.stock.naver.com 지수 일봉 → [{date, open, high, low, close, volume}] — 날짜 차례로, 종가가 없거나 0 이하인 날은 뺀다"""
    if not isinstance(줄들, list):
        return []
    out = []
    for 줄 in 줄들:
        if not isinstance(줄, dict):
            continue
        날 = str(줄.get("localDate") or "")
        종가 = _safe(줄.get("closePrice"))
        if len(날) != 8 or not 날.isdigit() or not 종가 or 종가 <= 0:
            continue
        시, 고, 저 = (_safe(줄.get(k)) for k in ("openPrice", "highPrice", "lowPrice"))
        out.append({"date": f"{날[:4]}-{날[4:6]}-{날[6:]}",
                    "open": round(float(시 if 시 and 시 > 0 else 종가), 2),
                    "high": round(float(고 if 고 and 고 > 0 else 종가), 2),
                    "low": round(float(저 if 저 and 저 > 0 else 종가), 2),
                    "close": round(float(종가), 2),
                    "volume": _거래량(줄.get("accumulatedTradingVolume", 0))})
    out.sort(key=lambda r: r["date"])
    return out


def fetch_naver_index_ohlcv(name: str, period: str = "1y") -> list:
    """네이버 지수 일봉 — 코스피100 처럼 야후에 없는 국내 지수의 차트(사용자: "코스피 100은 네이버 지수 자료로 채워줘").

    KRX(pykrx)는 이제 로그인을 요구해 코스피100 차트가 늘 비었다. 네이버 차트 자료는 한 번에 처음부터 끝까지 준다
    (확인: 코스피100 2014-11-17 ~ 2,961일, 값은 소수 둘째 자리까지). 동기 함수 — 부르는 쪽이 run_in_executor 로."""
    코드 = NAVER_INDEX_CHART_CODE.get((name or "").upper())
    if not 코드:
        return []
    import datetime as dt
    오늘 = dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).date()
    날수 = _지수기간_날수.get(period)
    시작 = (오늘 - dt.timedelta(days=날수)).strftime("%Y%m%d") if 날수 else "19900101"
    주소 = (f"https://api.stock.naver.com/chart/domestic/index/{코드}/day"
            f"?startDateTime={시작}0000&endDateTime={오늘.strftime('%Y%m%d')}2359")
    try:
        with httpx.Client(timeout=10, headers=NAVER_HEADERS, verify=SSL) as c:
            r = c.get(주소)
        if r.status_code != 200:
            log.debug("네이버 지수 일봉 %s: %s", 코드, r.status_code)
            return []
        return _네이버지수봉_읽기(r.json())
    except Exception as e:
        log.debug("네이버 지수 일봉 %s 실패: %s", 코드, type(e).__name__)
        return []
