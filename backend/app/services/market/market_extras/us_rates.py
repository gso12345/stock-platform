"""미국 금리·환율 배치와 환율 카드(원/100엔·원/유로)."""
import logging
import os
import threading

from app.core.cache import cache
from app.core.fetchcache import 캐시_우선
from app.core.lazy_modules import pd, yf

log = logging.getLogger(__name__)


# ── 금리 ──────────────────────────────────────────────────
def _batch_close(symbols: list) -> "pd.DataFrame | None":
    """여러 심볼을 yf.download 1회로 배치 조회 — 순차 N회 → 1회"""
    try:
        from app.services.market.yf_service.session import 야후세션
        raw = yf.download(symbols, period="5d", progress=False, auto_adjust=True, session=야후세션())
        if raw.empty:
            return None
        if hasattr(raw.columns, "levels"):
            return raw["Close"]          # MultiIndex: (metric, ticker) → DataFrame
        else:
            return raw[["Close"]].rename(columns={"Close": symbols[0]})  # 단일 ticker
    except Exception:
        return None


def _환율카드(캐시키: str, 이름: str, 환산=None) -> "dict | None":
    """해외 탭이 이미 받아 둔 환율을 한국 대시보드 카드 모양으로 꺼낸다.

    해외 탭이 5분마다 받아 캐시에 넣어 두므로(extra:usdkrw 등) 대개 새로
    받을 일이 없다. 비었을 때만 직접 받는다 — 카드 하나 때문에 0.15 CPU
    서버에 요청을 더 얹을 이유가 없다.

    환산은 단위가 다른 통화용이다(엔화는 1엔당으로 오는 것을 100엔당으로).
    값을 바꾸면 변동폭도 같은 배수로 바뀌어야 한다 — 값만 100배 하고
    변동폭을 두면 "932원, 어제보다 0.05원" 이라는 말이 안 되는 카드가 된다.
    등락률은 비율이라 단위와 무관하므로 그대로 둔다."""
    환산 = 환산 or (lambda v: v)

    """**해외 탭이 실제로 그리는 목록** 하나만 본다.

    지난번에 '해외 탭이 쓰는 묶음을 부른다' 로 고쳤는데도 여전히 안
    나왔다. 재현해 보고 알았다 — 값이 두 군데 있고 수명이 어긋난다.

      extra:us_rates  300초   해외 탭이 그리는 목록
      extra:eurkrw    360초   같은 함수가 낱개로도 담아 둔 값

    그런데 get_us_rates() 는 **캐시 우선**이다. extra:us_rates 가 살아
    있으면 _do_fetch_us_rates 를 아예 안 부른다. 그래서 낱개 열쇠가
    먼저 비면 아무도 다시 안 채운다 — 해외 탭에는 목록이 멀쩡히 떠
    있는데 국내 탭만 비는 상태가 그대로 굳는다. 재현 결과:

      extra:us_rates 살아 있음 · extra:eurkrw 만 만료
        → 국내 목록 ['한국 기준금리', 'CD금리(91일)']   · 묶음 조회 0회

    수명만 맞춰서는 부족하다. 값이 두 군데 있는 한 언젠가 또 어긋난다.
    해외 탭이 그리는 목록에서 같은 이름을 꺼내 쓴다."""
    def 만들기(항목: "dict | None") -> "dict | None":
        """어디서 꺼냈든 **같은 규칙**으로 카드를 만든다.

        두 경로에 각각 계산을 두면 언젠가 한쪽만 고쳐진다. 실제로
        엔화 단위(1엔당 vs 100엔당)가 그렇게 어긋나 100배 틀린 값이
        몇 달 떠 있었다.

        환산을 목록 값에도 그대로 건다. 목록에는 이미 100엔당으로
        담기지만(_do_fetch_us_rates), 엔화_100엔당() 은 100 이상이면
        그냥 두므로 두 번 걸어도 값이 안 바뀐다. 뮤테이션으로 확인했다 —
        환산을 빼도 검사가 안 깨진다. 그래서 '빼도 되는 줄' 이 아니라
        '걸어 두는 편이 안전한 줄' 로 남긴다. 원천이 1엔당을 흘려보내는
        날 이쪽만 못 잡으면 그게 바로 지난번 사고다."""
        if not (항목 and 항목.get("value")):
            return None
        원값 = float(항목["value"])
        값 = 환산(원값)
        배수 = (값 / 원값) if 원값 else 1
        return {"name": 이름, "unit": "원", "value": round(값, 2),
                "change": round(float(항목.get("change") or 0) * 배수, 2),
                "change_rate": round(float(항목.get("change_rate") or 0), 2)}

    for x in (cache.get("extra:us_rates") or cache.get_stale("extra:us_rates") or []):
        if x.get("name") == 이름 and x.get("value"):
            return 만들기(x)

    """목록에 없으면 낱개 열쇠를 본다.

    목록이 통째로 비었는데 낱개는 남아 있는, 위와 반대인 어긋남도
    있을 수 있다. 여기서는 받지 않는다 — 채우는 일은 부르는 쪽이
    한 번에 한다(_환율_채워두기)."""
    return 만들기(cache.get(캐시키) or cache.get_stale(캐시키))


def _환율_채워두기() -> None:
    """원/달러·원/유로·원/100엔을 **해외 탭이 쓰는 그 묶음**으로 채운다.

    get_us_rates() 는 여덟 심볼을 한 번에 받고(_batch_close), 받은 환율을
    extra:usdkrw·extra:eurkrw·extra:jpykrw 에 그대로 담는다. 캐시 우선이라
    해외 탭이 이미 받아 뒀으면 요청이 하나도 안 늘어난다.

    이미 꺼낼 수 있으면 아예 안 부른다 — 국내 탭 때문에 미국 금리까지
    받아 올 이유는 없다.

    '있나' 를 낱개 열쇠로만 보면 안 된다. 해외 탭이 그리는 목록에는
    멀쩡히 있는데 낱개만 만료된 상태가 흔하고(수명이 300초 대 360초로
    다르다), 그때 여기서 또 받으면 이미 손에 있는 값을 위해 왕복을
    하나 더 태우는 셈이다. **화면이 실제로 꺼내 쓰는 그 경로**로 본다.

    ── 없으면 배경에 맡긴다 ──

    여기서 기다리면 안 된다. 이 함수는 _do_fetch_kr_rates() 안에서
    불리는데, 그 함수 전체를 라우트가 **5초**에서 끊는다. 재 보니
    실패할 때 32.8초였다 — 여기서 왕복을 하나 더 얹으면 그만큼 더
    자주 끊기고, 끊기면 금리 목록이 통째로 빈 채로 화면에 나간다.

    받아 두면 다음 요청이 쓴다. 이번 요청은 이미 있는 것만 쓴다.
    """
    if get_eurkrw() and get_jpykrw_100():
        return
    try:
        from app.core.executor import background_executor
        background_executor.submit(get_us_rates)
    except Exception as e:
        log.debug("환율 묶음 배경 맡기기 실패: %s", type(e).__name__)


def get_jpykrw_100() -> "dict | None":
    """원/100엔. 야후는 1엔당으로 주므로 100을 곱한다."""
    return _환율카드("extra:jpykrw", "원/100엔", 엔화_100엔당)


def get_eurkrw() -> "dict | None":
    """원/유로. 달러·엔과 달리 단위를 손댈 것이 없다."""
    return _환율카드("extra:eurkrw", "원/유로")


# ── 캐시 우선으로 내주는 공통 규칙 ─────────────────────────
#
# 여기 있던 `_캐시_우선` 을 app/core/fetchcache.py 로 옮겼다. 같은 결함이
# 환율·국내 금리·미국 금리에 이어 재무제표·컨센서스에도 있었다 — 다섯
# 곳이면 더는 '여기 사정' 이 아니라 공통 규칙이다.
#
# 이름은 그대로 둔다. 이 파일 안에서 부르는 자리와 시험이 이 이름을 쓴다.
MISS_TTL = int(os.getenv("EXTRAS_MISS_TTL", 60))


def _캐시_우선(ck: str, 받기, 빈값):
    """캐시 → 지난 값 → (한 번만) 직접. 요청을 오래 잡지 않는 것이 규칙이다."""
    return 캐시_우선(ck, 받기, 빈값, miss_ttl=MISS_TTL)


_FX_CACHE_MAP = {
    "USDKRW=X": ("extra:usdkrw", "USDKRW", "원/달러 환율"),
    "EURKRW=X": ("extra:eurkrw", "EURKRW", "원/유로 환율"),
    "JPYKRW=X": ("extra:jpykrw", "JPYKRW", "원/100엔"),
}


def 엔화_100엔당(값: float) -> float:
    """야후의 JPYKRW=X 는 1엔당 원화(약 9.3원)를 준다.

    한국에서는 엔화를 늘 100엔당으로 말한다(약 930원). 그런데 이름만
    '원/100엔' 으로 붙여 놓고 값은 1엔당 그대로 내보내고 있었다 —
    해외 탭에 "원/100엔 9.32원" 이 떠 있었다는 뜻이다. 100배 어긋난 값이다.

    원천이 이미 100엔당으로 주는 경우도 있어서 자릿수를 보고 판단한다.
    1엔당은 5~20원, 100엔당은 500~2000원이라 두 범위가 겹치지 않는다.
    (엔화가 100엔당 100원 밑으로 가는 일은 현실적으로 없다)
    """
    try:
        v = float(값)
    except (TypeError, ValueError):
        return 값
    if v <= 0:
        return v
    return v * 100 if v < 100 else v


#: 미국 금리·환율 배치는 한 번에 하나만 돈다 (_do_fetch_us_rates 참고)
_us_rates_잠금 = threading.Lock()
#: 이미 돌고 있는 배치를 기다려 주는 한도(초). 넘기면 있는 값으로 답한다.
US_RATES_WAIT_SEC = float(os.getenv("US_RATES_WAIT_SEC", 30))


def _do_fetch_us_rates() -> list:
    """미국 금리·환율 배치. 여럿이 동시에 부르면 한 번만 받는다.

    부르는 곳이 넷이다 — 환율 갱신(refresh_exchange), 미국 금리
    (get_us_rates), 환율 조회(price_fetcher._환율배치_한번만), 주기 갱신.
    서버가 깨어나면 이들이 거의 같은 순간에 불러, 같은 여덟 종목을 야후에서
    두세 번 동시에 받았다. 한 번에 종목마다 스레드를 띄우는 일이라 0.15 CPU
    에서는 겹칠수록 모두가 같이 늦게 끝난다.

    이미 누가 받고 있으면 그게 끝나길 기다렸다가 그 결과를 쓴다."""
    if _us_rates_잠금.acquire(blocking=False):
        try:
            return _us_rates_받기()
        finally:
            _us_rates_잠금.release()
    if _us_rates_잠금.acquire(timeout=US_RATES_WAIT_SEC):
        _us_rates_잠금.release()
    return cache.get("extra:us_rates") or cache.get_stale("extra:us_rates") or []


def _us_rates_받기() -> list:
    ck = "extra:us_rates"
    # 원달러·원유로·원엔 모두 yfinance history 방식으로 통일 (rt_cache_key 없음)
    specs = [
        ("USDKRW=X",  "원/달러",          "원",  False),
        ("EURKRW=X",  "원/유로",          "원",  False),
        ("JPYKRW=X",  "원/100엔",         "원",  False),
        ("^IRX",      "미국 단기금리(3M)", "%",   True),
        ("^FVX",      "미국 5년 국채",     "%",   True),
        ("^TNX",      "미국 10년 국채",    "%",   True),
        ("^TYX",      "미국 30년 국채",    "%",   True),
        ("^VIX",      "VIX 공포지수",      "pt",  False),
    ]
    close_data = _batch_close([s[0] for s in specs])

    results = []
    for sym, name, unit, is_rate in specs:
        try:
            c2 = close_data[sym].dropna() if (close_data is not None and sym in close_data.columns) \
                 else yf.Ticker(sym).history(period="5d")["Close"].dropna()
            if len(c2) < 1:
                continue
            curr, prev = float(c2.iloc[-1]), float(c2.iloc[-2]) if len(c2) >= 2 else float(c2.iloc[-1])
            # 엔화만 단위를 맞춘다 — 이름은 '원/100엔' 인데 값은 1엔당이었다.
            # 등락률은 비율이라 단위와 무관하지만, 변동폭(chg)은 같이 100배가
            # 되어야 하므로 나누기 전에 바꾼다
            if sym == "JPYKRW=X":
                curr, prev = 엔화_100엔당(curr), 엔화_100엔당(prev)
            chg  = curr - prev
            chgr = chg / prev * 100 if prev and not is_rate else chg
            item = {
                "name": name, "value": round(curr, 3 if is_rate else 2),
                "change": round(chg, 3 if is_rate else 2),
                "change_rate": round(chgr, 3 if is_rate else 2),
                "unit": unit, "is_rate": is_rate,
            }
            results.append(item)
            # 환율은 개별 캐시에도 저장 (get_usdkrw/get_eurkrw 하위 호환)
            if sym in _FX_CACHE_MAP and curr > 0:
                fx_ck, symbol, fx_name = _FX_CACHE_MAP[sym]
                cache.set(fx_ck, {**item, "symbol": symbol, "name": fx_name, "value": round(curr, 2)}, 360)
        except Exception:
            continue

    if results:
        cache.set(ck, results, 300)
    return results


def get_us_rates() -> list:
    return _캐시_우선("extra:us_rates", _do_fetch_us_rates, [])
