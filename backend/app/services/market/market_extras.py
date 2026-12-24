"""
국내 시장 부가 데이터
- 선물 (KOSPI200 선물)
- 환율 (원/달러, 원/100엔)
- 금리 (기준금리, CD, 국채)
- 변동성 (VKOSPI)
"""
import os
import threading
import logging
import httpx
from app.core.http import SSL
from app.core.lazy_modules import pd, yf
from concurrent.futures import ThreadPoolExecutor as _ThreadPool
from app.core.config import settings
from app.core.cache import cache
from app.core.backoff import 쉼표
from app.core.fetchcache import 캐시_우선

log = logging.getLogger(__name__)


# ── 안 되는 주소는 그만 물어본다 ───────────────────────────
#
# 금리 조회는 '되는 주소를 모르니 후보를 차례로 걸어 본다' 는 방식이다.
# 뜻은 맞는데, 실패한 후보를 기억하지 않아서 5분마다 처음부터 전부
# 다시 걸었다. 목록 API 3개 × 8초 + 개별 코드 27개 × 5초 — 다 실패하면
# 한 번 갱신에 2분 넘게 잡아먹는다. 0.15 CPU 서버에서는 이것만으로
# 다른 요청이 밀린다.
#
# 뉴스 피드·국내 지수에 쓰던 것을 공용으로 뽑아 그대로 쓴다. 안 되는
# 후보는 몇 번 만에 스스로 빠지고, 20회차(약 100분)에 한 번만 다시
# 찔러본다. 후보를 더 넣어도 값이 거의 안 든다는 뜻이라, 아래에
# 콜금리·회사채·CP·코픽스 후보를 마음 놓고 늘렸다.
# 후보가 50개가 넘어서 '주기마다 전부 깨우기' 는 안 쓴다 — 깨우는 회차
# 하나가 통째로 4분짜리가 되고, 그 회차가 중간에 끊기면 뒷부분은 영영
# 안 깨어난다. 회차마다 두 칸씩 돌아가며 깨운다.
금리쉼표 = 쉼표(쉼_기준=int(os.getenv("RATE_REST_AFTER", 3)),
                되살림_칸=int(os.getenv("RATE_PROBE_SLOTS", 2)))


# ── 국내 선물 (KIS API 또는 yfinance 근사) ─────────────────
async def get_kr_futures() -> list:
    ck = "extra:kr_futures"
    # 빈 목록도 '없다' 는 답이다(아래에서 5분 담는다). 예전엔 `if c := cache.get(ck)` 라 빈 목록을 못 찾은 것으로 보고
    # 대시보드를 부를 때마다(사람마다 1분에 한 번) 다시 받았다 — KIS 키가 있으면 그때마다 KIS 를 불렀다(점검)
    if (c := cache.get(ck)) is not None:
        return c

    futures = []

    # KIS API로 선물 조회 시도
    if settings.KIS_APP_KEY:
        try:
            from app.services.market.kis_service import kis_service
            token = await kis_service._get_token()
            if token:
                import httpx as _httpx
                async with _httpx.AsyncClient(timeout=8, verify=SSL) as cl:
                    # KOSPI200 선물 근월물
                    r = await cl.get(
                        f"{kis_service.base}/uapi/domestic-futureoption/v1/quotations/inquire-futureoption-daily",
                        headers=kis_service._headers(token, "FHKIF03020100"),
                        params={"FID_COND_MRKT_DIV_CODE":"F","FID_INPUT_ISCD":"101V3000"},
                    )
                    o = r.json().get("output1", {})
                    if o.get("stck_prpr"):
                        futures.append({
                            "name":   "KOSPI200 선물",
                            "symbol": "101V3000",
                            "price":  float(o.get("stck_prpr", 0)),
                            "change": float(o.get("prdy_vrss", 0)),
                            "change_rate": float(o.get("prdy_ctrt", 0)),
                        })
        except Exception:
            pass

    # KIS 실패 또는 키 없으면 yfinance 근사 (코스피200 ETF 기반)
    if not futures:
        try:
            import asyncio as _asyncio
            loop = _asyncio.get_running_loop()
            r = await loop.run_in_executor(None, _fetch_futures_yf)
            futures = r
        except Exception:
            pass

    # 아무 데서도 못 받았으면 빈 목록으로 둔다.
    #
    # 예전에는 여기서 만들어 둔 숫자(373.85)를 돌려줬다. _demo 표시가
    # 붙긴 하지만, 화면에 뜨는 순간 사람은 그 숫자를 본다. 금융 화면에서
    # 지어낸 값은 없는 것보다 나쁘다 — 없으면 다른 데서 찾아보지만
    # 있으면 그대로 믿는다. 카드를 안 그리는 편이 옳다.
    #
    # (yfinance 폴백은 사실상 비어 있다. _fetch_futures_yf 의 specs 가
    #  빈 목록이다 — ETF 값을 선물이라고 보여 주는 것이 맞지 않아
    #  일부러 걷어낸 자리다. 즉 선물은 KIS 키가 있어야 나온다.)
    if not futures:
        cache.set(ck, [], 300)      # 없다는 사실도 잠깐 담아 둔다
        return []

    cache.set(ck, futures, 30)
    return futures


def _fetch_futures_yf() -> list:
    """yfinance로 선물 근사 (ETF 사용)"""
    results = []
    specs: list = []  # KOSPI200 ETF, KODEX 레버리지 제거
    for sym, name, unit in specs:
        try:
            t = yf.Ticker(sym)
            h = t.history(period="5d")
            c = h["Close"].dropna()
            if len(c) < 1:
                continue
            curr = float(c.iloc[-1])
            prev = float(c.iloc[-2]) if len(c) >= 2 else curr
            results.append({
                "name":   name,
                "symbol": sym,
                "price":  round(curr, 2),
                "change": round(curr - prev, 2),
                "change_rate": round((curr - prev) / prev * 100, 2) if prev else 0,
                "unit":   unit,
            })
        except Exception:
            continue
    return results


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


def _fetch_kr_rates_naver() -> "tuple[list, dict | None]":
    """네이버 모바일 API (m.stock.naver.com) — 한국 금리 조회.
    주식·환율과 동일 도메인이라 서버 환경에서 접근 가능.
    전체 목록 API → 개별 코드 순으로 시도.
    """
    _H = {
        "User-Agent": "Mozilla/5.0 (Linux; Android 10; SM-G981B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/80.0.3987.162 Mobile Safari/537.36",
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "ko-KR,ko;q=0.9",
        "Referer": "https://m.stock.naver.com/",
        "Origin": "https://m.stock.naver.com",
    }

    def _sf(v) -> float:
        try: return float(str(v or 0).replace(",", ""))
        except: return 0.0

    def _display(raw: str) -> "str | None":
        """네이버가 준 이름 → 화면에 쓸 이름. 모르는 것은 None 이라 버려진다.

        여기가 좁아서 받아 놓고 버리던 것이 있었다. 위의 목록 API 는 국내
        금리를 통째로 주는데, 이 함수가 다섯 개만 알아보고 나머지는 전부
        None 으로 떨궜다. 선물을 응답에 담아 놓고 화면에서 안 쓰던 것과
        같은 모양이다.

        아래를 더 알아보게 했다 — 콜금리, 회사채(AA-/BBB-), CP, COFIX.
        전부 금리 화면에 흔히 함께 놓이는 것들이다.

        새 주소를 찍는 것이 아니라 이미 오는 것을 안 버리는 것뿐이라,
        네이버가 그 항목을 안 주면 예전과 똑같이 아무 일도 안 일어난다.
        없던 실패가 생기지 않는다."""
        if not raw: return None
        if "기준금리" in raw: return "한국 기준금리"
        if "CD" in raw and ("91" in raw or "일" in raw): return "CD금리(91일)"
        if ("국고채" in raw or "국고" in raw) and "3년" in raw: return "국고채 3년"
        if ("국고채" in raw or "국고" in raw) and "5년" in raw: return "국고채 5년"
        if ("국고채" in raw or "국고" in raw) and "10년" in raw: return "국고채 10년"
        # ── 여기부터가 예전에 버려지던 것들 ──
        if "콜" in raw and "금리" in raw: return "콜금리(1일)"
        if "회사채" in raw and "AA" in raw.upper(): return "회사채 AA- 3년"
        if "회사채" in raw and "BBB" in raw.upper(): return "회사채 BBB- 3년"
        if raw.upper().startswith("CP") or ("CP" in raw.upper() and "91" in raw):
            return "CP금리(91일)"
        if "COFIX" in raw.upper() or "코픽스" in raw: return "코픽스"
        return None

    def _extract(d: dict) -> "tuple[float, float]":
        val = _sf(d.get("closePrice") or d.get("currentPrice") or d.get("close") or 0)
        chg = _sf(d.get("compareToPreviousClosePrice") or d.get("change") or
                  d.get("priceChange") or 0)
        return val, chg

    def _entry(name: str, val: float, chg: float) -> dict:
        return {"name": name, "value": round(val, 3), "change": round(chg, 3),
                "change_rate": round(chg, 3), "unit": "%", "is_rate": True}

    rates: list = []
    cd_rate = None

    # ── 1순위: 전체 목록 API (한 번에 모든 금리 반환) ─────────
    # 목록 주소와 아래 개별 코드를 한 목록으로 모아 한 번만 거른다.
    # 갱신 한 번이 한 회차여야 '몇 회차마다 하나씩 깨운다' 가 뜻대로 돈다.
    후보전체 = ([("목록", None, u) for u in _네이버_금리목록주소]
              + [(이름, is_cd, 코드)
                 for 이름, is_cd, 코드들 in _네이버_금리후보 for 코드 in 코드들])
    이번에 = 금리쉼표.돌아가며_깨우기(후보전체, lambda t: f"rate:{t[2]}")
    원천 = "네이버 모바일 API"
    if (쉬는수 := len(후보전체) - len(이번에)) > 0:
        _응답_남기기(원천, f"연속 실패로 쉬는 후보 {쉬는수}개")

    for list_url in [t[2] for t in 이번에 if t[0] == "목록"]:
        try:
            r = httpx.get(list_url, headers=_H, timeout=8, verify=SSL)
            if r.status_code != 200:
                _응답_남기기(원천, f"HTTP {r.status_code}")
                금리쉼표.기록(f"rate:{list_url}", True)
                continue
            data = r.json()
            items = data if isinstance(data, list) else next(
                (v for v in (data.values() if isinstance(data, dict) else []) if isinstance(v, list)), []
            )
            seen: set = set()
            for item in items:
                raw_name = (item.get("rateName") or item.get("name") or
                            item.get("symbolName") or item.get("itemName") or "")
                name = _display(raw_name)
                if not name or name in seen:
                    continue
                val, chg = _extract(item)
                if val <= 0:
                    continue
                seen.add(name)
                e = _entry(name, val, chg)
                if name == "CD금리(91일)":
                    cd_rate = e
                else:
                    rates.append(e)
            금리쉼표.기록(f"rate:{list_url}", not (rates or cd_rate))
            if rates:
                return rates, cd_rate
            if not cd_rate:
                _응답_남기기(원천, "목록에 금리 없음")
        except Exception as e:
            _응답_남기기(원천, f"연결 실패({type(e).__name__})")
            금리쉼표.기록(f"rate:{list_url}", True)
            continue

    # ── 2순위: 개별 코드 조회 (후보 코드 여러 개 시도) ────────
    # 네이버 내부 코드를 확인할 방법이 없어 그럴듯한 후보를 차례로 건다.
    # 콜금리·회사채·CP·코픽스는 예전에는 아예 없었다 — 후보를 넣으면
    # 실패해도 5분마다 그 값을 다시 치르니 넣기가 부담스러웠다.
    # 이제 실패한 후보는 세 번 만에 스스로 빠지므로 넉넉히 넣는다.
    찾음: set = set()
    for name, is_cd, code in 이번에:
        if name == "목록" or name in 찾음:
            continue                      # 이 이름은 앞 후보에서 이미 됐다
        열쇠 = f"rate:{code}"
        try:
            r = httpx.get(
                f"https://m.stock.naver.com/api/rate/{code}/basic",
                headers=_H, timeout=5, verify=SSL,
            )
            if r.status_code != 200:
                _응답_남기기(원천, f"HTTP {r.status_code}")
                금리쉼표.기록(열쇠, True)
                continue
            d = r.json()
            if isinstance(d, list):
                d = d[0] if d else {}
            val, chg = _extract(d)
            if val <= 0:
                _응답_남기기(원천, "값 없음")
                금리쉼표.기록(열쇠, True)
                continue
            금리쉼표.기록(열쇠, False)
            e = _entry(name, val, chg)
            if is_cd:
                cd_rate = e
            else:
                rates.append(e)
            찾음.add(name)
        except Exception as e:
            _응답_남기기(원천, f"연결 실패({type(e).__name__})")
            금리쉼표.기록(열쇠, True)
            continue

    return rates, cd_rate


#: 국내 금리를 통째로 준다고 알려진 목록 주소 후보
_네이버_금리목록주소 = [
    "https://m.stock.naver.com/api/rate/domestic",
    "https://m.stock.naver.com/api/rate/index",
    "https://m.stock.naver.com/api/market/domestic/interest",
]

#: 네이버 시장지표의 새 API — 네이버 증권 '시장지표' 화면이 쓰는 주소다. 세 번 물으면 국내 금리가 다 온다
_네이버지표_주소 = "https://api.stock.naver.com/marketindex/"
_네이버지표_길 = ("standardInterest", "domesticInterest", "bond/nation/KOR")

#: 그 API 의 코드 → 화면 이름(실측 12/23: 기준금리 3.25 · CD 3.42 · 콜 3.266 · 국고채 3년 3.475 …)
_네이버지표_이름 = {
    "KROCRT=ECIX": "한국 기준금리",
    "KFIA114000":  "CD금리(91일)",
    "KR3YT=RR":    "국고채 3년",
    "KR5YT=RR":    "국고채 5년",
    "KR10YT=RR":   "국고채 10년",
    "KRCALLBOKK":  "콜금리(1일)",
    "KFIA103009":  "회사채 AA- 3년",
    "KFIA103010":  "회사채 BBB- 3년",
    "KRCOFIXMANF": "코픽스",
}

#: 이보다 오래전에 바뀐 값에는 변동을 적지 않는다(일). 기준금리·코픽스는 한 번 정해지면 몇 주씩 그대로인데, API 는 '지난
#: 결정과의 차이' 를 계속 준다 — 그대로 실으면 화면에 '+25.0bp' 가 몇 주씩 떠 오늘 오른 것처럼 읽힌다
_금리변동_며칠 = 5


def _fetch_kr_rates_네이버지표() -> "tuple[list, dict | None]":
    """네이버 시장지표 새 API 로 국내 금리를 받는다 → (금리들, CD금리).

    아래 두 옛 주소(모바일 /api/rate/…, PC marketindex/interestDailyQuote)는 네이버가 없앴다(실측 12/23: 404·410).
    그래서 화면의 기준금리·CD금리가 코드에 적어 둔 값(2.75%·3.62%)에 멈춰 있었고 — 진짜는 3.25%·3.42% — 국고채·콜금리·
    회사채는 아예 안 떴다."""
    import datetime
    원천 = "네이버 시장지표(API)"
    머리 = {"User-Agent": "Mozilla/5.0 (Linux; Android 10; SM-G981B) AppleWebKit/537.36 (KHTML, like Gecko) "
                          "Chrome/120.0 Mobile Safari/537.36",
            "Accept": "application/json, text/plain, */*", "Referer": "https://m.stock.naver.com/"}

    def 받기(길: str) -> list:
        try:
            r = httpx.get(_네이버지표_주소 + 길, headers=머리, timeout=6, verify=SSL)
            if r.status_code != 200:
                _응답_남기기(원천, f"{길} HTTP {r.status_code}")
                return []
            d = r.json()
        except Exception as e:
            _응답_남기기(원천, f"{길} 연결 실패({type(e).__name__})")
            return []
        if isinstance(d, list):
            return d
        _응답_남기기(원천, f"{길} 모양이 다름")
        return []

    풀 = _ThreadPool(max_workers=len(_네이버지표_길))
    try:
        묶음들 = list(풀.map(받기, _네이버지표_길))
    finally:
        풀.shutdown(wait=False)

    오늘 = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).date()
    모은: dict = {}
    for x in (x for 묶음 in 묶음들 for x in 묶음 if isinstance(x, dict)):
        이름 = _네이버지표_이름.get(str(x.get("reutersCode") or ""))
        if not 이름 or 이름 in 모은:
            continue
        try:
            값 = float(str(x.get("closePrice") or "").replace(",", ""))
        except ValueError:
            continue
        if not 0 < 값 < 30:
            continue
        try:
            변동 = float(str(x.get("fluctuations") or 0).replace(",", ""))
            날 = datetime.date.fromisoformat(str(x.get("localTradedAt") or "")[:10])
            if (오늘 - 날).days > _금리변동_며칠:
                변동 = 0.0
        except ValueError:
            변동 = 0.0
        모은[이름] = {"name": 이름, "value": round(값, 3), "change": round(변동, 3), "change_rate": round(변동, 3),
                      "unit": "%", "is_rate": True}
    # 화면에 놓이는 차례는 위 표를 따른다
    금리들 = [모은[이름] for 이름 in _네이버지표_이름.values() if 이름 in 모은]
    return [x for x in 금리들 if x["name"] != "CD금리(91일)"], 모은.get("CD금리(91일)")


#: 네이버 개별 금리 코드 후보. (화면 이름, CD인가, 후보 코드들)
_네이버_금리후보: list = [
    ("한국 기준금리", False, ["BASERATE", "IRR_BASERATE"]),
    ("CD금리(91일)",  True,  ["CD91", "IRR_CD91", "CD_91"]),
    ("국고채 3년",    False, ["GOV3YR", "GOV3Y", "KTB3YR", "KTB3Y", "IRR_GOV3YR",
                               "IRR_GOV3Y", "GB3YR", "NGS3Y", "NGOV3Y"]),
    ("국고채 5년",    False, ["GOV5YR", "GOV5Y", "KTB5YR", "KTB5Y", "IRR_GOV5YR",
                               "IRR_GOV5Y", "GB5YR", "NGS5Y"]),
    ("국고채 10년",   False, ["GOV10YR", "GOV10Y", "KTB10YR", "KTB10Y", "IRR_GOV10YR",
                                "IRR_GOV10Y", "GB10YR", "NGS10Y"]),
    ("콜금리(1일)",   False, ["CALL", "CALLRATE", "CALL1D", "IRR_CALL", "KORCALL"]),
    ("회사채 AA- 3년", False, ["CB3YR_AA", "CORP3YR_AA", "CORPAA3Y", "CB_AA3Y",
                                "IRR_CB3YR_AA"]),
    ("회사채 BBB- 3년", False, ["CB3YR_BBB", "CORP3YR_BBB", "CORPBBB3Y", "CB_BBB3Y",
                                 "IRR_CB3YR_BBB"]),
    ("CP금리(91일)",  False, ["CP91", "CP_91", "IRR_CP91"]),
    ("코픽스",        False, ["COFIX", "COFIX_NEW", "IRR_COFIX"]),
]


def _fetch_bok_rates_ecos() -> "tuple[dict | None, list]":
    """한국은행 ECOS Open API — 기준금리(월별) + 국고채 수익률(일별).

    API 키: settings.BOK_API_KEY (기본값 'sample' 은 대부분의 통계가 막혀 있다).

    국고채 항목 코드를 외워 적지 않는다. 예전에는 010190000·010300000·
    010400000 을 3·5·10년으로 적어 두었는데, 아래 시장금리표(_ecos_항목목록)
    를 만들 때 이미 '맞는지 확인할 방법이 없다' 고 적어 둔 그 코드다.
    키를 넣는 순간 다른 금리(회사채 등)가 '국고채' 이름으로 뜰 수 있다.
    표의 항목 이름에서 코드를 찾고, 받은 줄의 이름(ITEM_NAME1)이 정말
    국고채 그 만기인지 확인한 뒤에만 쓴다."""
    import datetime
    원천 = "ECOS 기준금리·국고채"
    api_key = getattr(settings, "BOK_API_KEY", "sample") or "sample"
    base_url = f"https://ecos.bok.or.kr/api/StatisticSearch/{api_key}/json/kr"

    today = datetime.date.today()
    end_date  = today.strftime("%Y%m%d")
    start_date = (today - datetime.timedelta(days=14)).strftime("%Y%m%d")
    end_month  = today.strftime("%Y%m")
    start_month = (today - datetime.timedelta(days=180)).strftime("%Y%m")

    bok_base = None
    bok_bonds: list = []

    try:
        r = httpx.get(
            f"{base_url}/1/5/722Y001/M/{start_month}/{end_month}/0101000/",
            timeout=8, verify=SSL,
        )
        rows = _ecos_줄들(r, 원천)
        if rows:
            val = float(rows[-1].get("DATA_VALUE") or 0)
            if val > 0:
                bok_base = {
                    "name": "한국 기준금리", "value": round(val, 3),
                    "change": 0.0, "change_rate": 0.0,
                    "unit": "%", "is_rate": True,
                }
                cache.set("extra:kr_base_rate", bok_base, 86400)
    except Exception as e:
        _응답_남기기(원천, f"연결 실패({type(e).__name__})")

    항목 = _ecos_항목목록()
    for 화면이름, 표이름, 예비코드 in _ECOS_국고채:
        코드 = 항목.get(표이름) or 예비코드
        if (한줄 := _ecos_한줄(코드, 화면이름, start_date, end_date,
                               원천=원천, 이름확인=("국고채", 표이름[3:]))):
            bok_bonds.append(한줄)

    return bok_base, bok_bonds


#: 한국은행 ECOS '시장금리(일별)' 통계표. 콜금리·CD·CP·회사채가 한 표에 있다.
_ECOS_시장금리 = "817Y002"

#: 국고채 세 줄 — (화면 이름, 시장금리표의 항목 이름, 항목목록을 못 받았을 때의 코드).
#: 코드는 항목목록이 비었을 때만 쓰고, 그때도 받은 줄의 이름이 맞아야 쓴다.
_ECOS_국고채 = [
    ("국고채 3년",  "국고채(3년)",  "010200000"),
    ("국고채 5년",  "국고채(5년)",  "010200001"),
    ("국고채 10년", "국고채(10년)", "010210000"),
]


def _ecos_줄들(r, 원천: str) -> list:
    """ECOS 응답 → 줄 목록. 없으면 왜 없는지 남긴다.

    ECOS 는 키가 틀리거나 자료가 없어도 HTTP 200 을 준다 — 대신 본문에
    {"RESULT": {"CODE": "INFO-100", "MESSAGE": "인증키가 유효하지 않습니다."}}
    같은 것을 싣는다. 그걸 안 보면 '빈손' 만 남는다."""
    if r.status_code != 200:
        _응답_남기기(원천, f"HTTP {r.status_code}")
        return []
    try:
        j = r.json()
    except Exception:
        _응답_남기기(원천, "JSON 아님")
        return []
    rows = (j.get("StatisticSearch") or {}).get("row") or []
    if not rows:
        결과 = j.get("RESULT") or (j.get("StatisticSearch") or {}).get("RESULT") or {}
        _응답_남기기(원천, f"ECOS {결과.get('CODE', '?')} {결과.get('MESSAGE', '자료 없음')}".strip())
    return rows


_ECOS_항목_CK = f"extra:ecos_items:{_ECOS_시장금리}"


def _ecos_주소() -> str:
    키 = getattr(settings, "BOK_API_KEY", "sample") or "sample"
    return f"https://ecos.bok.or.kr/api/StatisticSearch/{키}/json/kr"


def _ecos_항목목록() -> dict:
    """시장금리표가 담고 있는 항목의 '이름 → 코드' 를 받아 온다.

    코드를 외워 적지 않는 이유가 있다. 이 파일 위쪽 국고채 코드
    (010190000 등)는 누가 언젠가 적어 넣은 것인데, 맞는지 확인할 방법이
    지금은 없다. 코드를 잘못 적으면 오류가 아니라 '빈 결과' 가 조용히
    돌아온다 — 그러면 왜 안 나오는지 찾는 데 한참 걸린다. VKOSPI 를
    지수 이름으로 찾게 바꾼 것과 같은 이유다.

    ECOS 에 '이 표에 무슨 항목이 있느냐' 고 먼저 묻고, 돌아온 이름에서
    콜금리·회사채를 골라낸다. 이름은 사람이 읽는 것이라 잘 안 바뀐다.
    하루에 한 번만 물어본다.
    """
    if (c := cache.get(_ECOS_항목_CK)) is not None:
        return c
    키 = getattr(settings, "BOK_API_KEY", "sample") or "sample"
    표: dict = {}
    try:
        r = httpx.get(
            f"https://ecos.bok.or.kr/api/StatisticItemList/{키}/json/kr"
            f"/1/500/{_ECOS_시장금리}/",
            timeout=8, verify=SSL,
        )
        if r.status_code == 200:
            j = r.json()
            for row in (j.get("StatisticItemList") or {}).get("row") or []:
                이름, 코드 = row.get("ITEM_NAME"), row.get("ITEM_CODE")
                if 이름 and 코드:
                    표[str(이름)] = str(코드)
            if not 표:
                결과 = j.get("RESULT") or {}
                _응답_남기기("ECOS 시장금리표",
                             f"항목목록 ECOS {결과.get('CODE', '?')} {결과.get('MESSAGE', '비어 있음')}")
        else:
            _응답_남기기("ECOS 시장금리표", f"항목목록 HTTP {r.status_code}")
    except Exception as e:
        _응답_남기기("ECOS 시장금리표", f"항목목록 연결 실패({type(e).__name__})")
        log.debug("ECOS 항목목록 실패: %s", type(e).__name__)
    # 빈손이어도 담아 둔다 — 5분마다 다시 묻지 않게. 다만 짧게.
    cache.set(_ECOS_항목_CK, 표, 86400 if 표 else 600)
    return 표


def _ecos_한줄(코드: str, 이름: str, 시작: str, 끝: str,
              원천: str = "ECOS 시장금리표", 이름확인: tuple = ()) -> "dict | None":
    """항목 하나의 최근 값과 전일 대비.

    이름확인 — 받은 줄의 항목 이름(ITEM_NAME1)에 이 말들이 다 들어 있어야
    쓴다. 코드가 틀려 다른 금리가 오면 그 이름이 다르므로 버려진다."""
    try:
        r = httpx.get(f"{_ecos_주소()}/1/5/{_ECOS_시장금리}/D/{시작}/{끝}/{코드}/",
                      timeout=8, verify=SSL)
        rows = _ecos_줄들(r, 원천)
        if not rows:
            return None
        받은이름 = str(rows[-1].get("ITEM_NAME1") or "")
        if 이름확인 and not all(k in 받은이름 for k in 이름확인):
            _응답_남기기(원천, f"항목 이름이 다름({받은이름 or '없음'})")
            return None
        값 = float(rows[-1].get("DATA_VALUE") or 0)
        전 = float(rows[-2].get("DATA_VALUE") or 값) if len(rows) >= 2 else 값
        if 값 <= 0:
            return None
        변동 = round(값 - 전, 3)
        return {"name": 이름, "value": round(값, 3), "change": 변동,
                "change_rate": 변동, "unit": "%", "is_rate": True}
    except Exception as e:
        _응답_남기기(원천, f"연결 실패({type(e).__name__})")
        return None


#: 시장금리표에서 찾아 쓸 것들. (화면 이름, 항목 이름에 들어 있어야 할 말들)
_ECOS_그밖 = [
    ("콜금리(1일)",     ("콜금리",), ("중개",)),
    ("CD금리(91일)",    ("CD",), ()),
    ("CP금리(91일)",    ("CP",), ()),
    ("회사채 AA- 3년",  ("회사채", "AA-"), ()),
    ("회사채 BBB- 3년", ("회사채", "BBB-"), ()),
]


def _fetch_bok_그밖_ecos() -> list:
    """콜금리·CP·회사채. 국고채와 같은 표에서 나온다.

    회사채는 KRX 쪽(_fetch_kr_bonds_pykrx)에서도 나오지만 콜금리는
    거기 없다. 그래서 이 경로가 따로 필요하다.
    """
    import datetime
    # 항목목록이 비면 아래 for 문이 후보를 하나도 못 찾아 그대로 지나간다.
    # 따로 막지 않는다 — 여기서 미리 돌려보내 봐야 같은 일이고, 대신
    # '없으면 코드를 외워 적어 두자' 는 유혹만 남는다. 그 코드가 틀리면
    # 오류가 아니라 빈 결과가 조용히 돌아온다.
    항목 = _ecos_항목목록()
    오늘 = datetime.date.today()
    끝 = 오늘.strftime("%Y%m%d")
    시작 = (오늘 - datetime.timedelta(days=14)).strftime("%Y%m%d")

    결과: list = []
    for 화면이름, 있어야할것, 없어야할것 in _ECOS_그밖:
        후보 = [(이름, 코드) for 이름, 코드 in 항목.items()
                if all(k in 이름 for k in 있어야할것)
                and not any(k in 이름 for k in 없어야할것)]
        if not 후보:
            continue
        # 이름이 짧은 쪽이 대표 항목이다 — '콜금리' 와 '콜금리(중개회사거래)'
        # 가 같이 있으면 앞의 것을 쓴다.
        후보.sort(key=lambda x: len(x[0]))
        열쇠 = f"ecos:{후보[0][1]}"
        if (한줄 := _ecos_한줄(후보[0][1], 화면이름, 시작, 끝, 이름확인=있어야할것)):
            금리쉼표.기록(열쇠, False)
            결과.append(한줄)
        else:
            금리쉼표.기록(열쇠, True)
    return 결과


def _fetch_kr_bonds_pykrx() -> "tuple[list, dict | None, list]":
    """pykrx로 KRX 장외 채권수익률 조회.

    KRX 가 이 한 번의 요청에 돌려주는 표는 이렇다:

        국고채 1/2/3/5/10/20/30년, 국민주택 1종 5년,
        회사채 AA-(무보증 3년), 회사채 BBB- (무보증 3년), CD(91일)

    회사채 두 줄이 여기 이미 들어 있었다. 그런데 아래 for 문이 국고채
    3·5·10년과 CD 만 집어 가고 나머지는 버렸다 — 받아 놓고 안 쓰는
    자리가 또 하나 있었던 것이다. '콜금리·회사채가 안 뜬다' 의 절반은
    새 원천이 없어서가 아니라 오던 것을 버리고 있어서였다.

    돌려주는 것: (국고채, CD, 그 밖의 금리)
    """
    try:
        import datetime
        from app.core import pykrx_light
        krx_bond = pykrx_light.bond()

        today = datetime.date.today()
        df = None
        for days_back in range(0, 7):
            d = today - datetime.timedelta(days=days_back)
            try:
                tmp = krx_bond.get_otc_treasury_yields(d.strftime("%Y%m%d"))
                if tmp is not None and not tmp.empty:
                    df = tmp
                    break
                _응답_남기기("KRX 장외채권(pykrx)", "표가 비어 있음")
            except Exception as e:
                _응답_남기기("KRX 장외채권(pykrx)", f"{type(e).__name__}")
                continue

        if df is None or df.empty:
            return [], None, []

        def _줄(krx_name: str, display_name: str) -> "dict | None":
            if krx_name not in df.index:
                return None
            row = df.loc[krx_name]
            val = float(row["수익률"])
            chg = float(row["대비"]) if "대비" in row.index else 0.0
            return {"name": display_name, "value": round(val, 3),
                    "change": round(chg, 3), "change_rate": round(chg, 3),
                    "unit": "%", "is_rate": True}

        def _찾기(후보: list, display_name: str) -> "dict | None":
            """KRX 가 이름에 공백을 어떻게 넣는지가 표마다 조금씩 다르다
            ('회사채 BBB- (무보증 3년)' 처럼 괄호 앞에 공백이 있는 줄이 있다).
            정확히 일치하는 것을 먼저 보고, 없으면 공백을 지우고 견준다."""
            for 이름 in 후보:
                if (r := _줄(이름, display_name)):
                    return r
            납작 = {str(i).replace(" ", ""): i for i in df.index}
            for 이름 in 후보:
                키 = 이름.replace(" ", "")
                if 키 in 납작:
                    return _줄(납작[키], display_name)
            return None

        bonds = [b for b in (_줄(n, n) for n in
                             ("국고채 3년", "국고채 5년", "국고채 10년")) if b]

        cd = _찾기(["CD(91일)", "CD91일", "CD"], "CD금리(91일)")

        # 표에 이미 들어 있던 회사채 두 줄. 예전에는 여기서 버려졌다.
        그밖 = [x for x in (
            _찾기(["회사채 AA-(무보증 3년)", "회사채 AA- (무보증 3년)",
                   "회사채AA-(무보증3년)"], "회사채 AA- 3년"),
            _찾기(["회사채 BBB- (무보증 3년)", "회사채 BBB-(무보증 3년)",
                   "회사채BBB-(무보증3년)"], "회사채 BBB- 3년"),
        ) if x]

        return bonds, cd, 그밖
    except Exception:
        return [], None, []


_VKOSPI_CK = "extra:vkospi"

# 네이버 모바일이 이 지수를 무슨 코드로 부르는지 확인할 방법이 지금 없어서
# (작업 환경에서 외부 인터넷이 막혀 있다) 그럴듯한 후보를 차례로 걸어 본다.
# 금리 조회에서 이미 쓰고 있는 방식이다 — 되는 것을 만나면 거기서 멈춘다.
_VKOSPI_네이버코드 = ["VKOSPI", "VKOSPI200", "KOSPI200VOL"]


def _fetch_vkospi_naver() -> "dict | None":
    """네이버 모바일 지수 API. 국내 지수 4종이 이미 이 경로로 들어온다."""
    from app.services.market.price_fetcher import NAVER_HEADERS

    for code in _VKOSPI_네이버코드:
        try:
            r = httpx.get(f"https://m.stock.naver.com/api/index/{code}/basic",
                          headers=NAVER_HEADERS, timeout=6, verify=SSL)
            if r.status_code != 200:
                continue
            d = r.json()
            값 = d.get("closePrice") or d.get("currentIndexValue") or d.get("indexValue")
            if 값 in (None, ""):
                continue
            def _수(x):
                try:
                    return float(str(x or 0).replace(",", ""))
                except (TypeError, ValueError):
                    return 0.0
            현재 = _수(값)
            if 현재 <= 0:
                continue
            return {
                "value": round(현재, 2),
                "change": round(_수(d.get("compareToPreviousClosePrice") or d.get("changeValue")), 2),
                "change_rate": round(_수(d.get("fluctuationsRatio") or d.get("changeRate")), 2),
            }
        except Exception:
            continue
    return None


def _fetch_vkospi_pykrx() -> "dict | None":
    """KRX 공식 데이터. 네이버가 안 되면 이쪽으로.

    지수 코드를 외우지 않고 이름으로 찾는다 — 코드를 잘못 적으면 빈
    데이터가 조용히 돌아와서(지난번 ETF 보유비중 때 그랬다) 원인을
    찾는 데 한참 걸린다."""
    try:
        from app.core import pykrx_light
        import datetime as dt

        pkrx = pykrx_light.stock()
        티커 = None
        for t in pkrx.get_index_ticker_list(market="KRX"):
            이름 = pkrx.get_index_ticker_name(t) or ""
            if "변동성" in 이름:
                티커 = t
                break
        if not 티커:
            return None

        오늘 = dt.date.today()
        df = pkrx.get_index_ohlcv_by_date(
            (오늘 - dt.timedelta(days=10)).strftime("%Y%m%d"),
            오늘.strftime("%Y%m%d"), 티커)
        df = df[df["종가"] > 0]
        if len(df) < 1:
            return None
        현재 = float(df["종가"].iloc[-1])
        if len(df) >= 2:
            전일 = float(df["종가"].iloc[-2])
            변동 = 현재 - 전일
            비율 = (변동 / 전일 * 100) if 전일 else 0.0
        else:
            변동 = 비율 = 0.0
        return {"value": round(현재, 2), "change": round(변동, 2),
                "change_rate": round(비율, 2)}
    except Exception as e:
        log.debug("VKOSPI pykrx 실패: %s", type(e).__name__)
        return None


def vkospi_캐시() -> "dict | None":
    """VKOSPI — 캐시만 읽는다. 받아 오는 일은 국내 금리 새로고침이 스레드에서 한다(get_kr_rates → get_vkospi).
    요청을 처리하는 자리(이벤트 루프)에서 get_vkospi 를 부르면, 캐시가 빈 때 네이버·KRX 를 동기로 물어 그동안 서버
    전체(다른 요청·실시간 시세)가 몇 초씩 멈췄다(점검: /dashboard/kr/extras 한 번에 2.5초)"""
    return cache.get_stale(_VKOSPI_CK)


def get_vkospi() -> "dict | None":
    """코스피200 변동성지수.

    해외 탭에는 VIX 가 있는데 국내에는 변동성 지표가 없었다. 지수가
    올랐는지만 보면 '왜 이렇게 출렁였는지' 는 안 보인다.

    못 가져오면 None 을 돌려준다 — 화면에서는 카드가 안 그려질 뿐이고,
    엉뚱한 값을 채워 넣지 않는다."""
    if c := cache.get(_VKOSPI_CK):
        return c
    결과 = _fetch_vkospi_naver() or _fetch_vkospi_pykrx()
    if not 결과:
        # 장 마감 뒤나 일시 장애일 수 있다. 지난 값이라도 있으면 그걸 쓴다
        return cache.get_stale(_VKOSPI_CK)
    항목 = {"name": "VKOSPI", "unit": "pt", **결과}
    cache.set(_VKOSPI_CK, 항목, 300)
    return 항목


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


# ── 왜 안 왔는지 남긴다 ────────────────────────────────────
#
# "콜금리 회사채 안뜸" 을 두 번 들었다. 첫 번째에 고쳤다고 했는데 또
# 안 됐다. 원인을 못 짚은 게 아니라 **짚을 방법이 없었다** — 작업
# 환경에서는 네이버·KRX·ECOS 가 전부 막혀 있어서, 코드를 고쳐도 그게
# 맞는지 프로덕션에 올려 보기 전에는 알 수가 없다. 그리고 올린 뒤에도
# 화면에 안 뜨는 것만 보일 뿐 왜 안 뜨는지는 안 보인다.
#
# 그래서 원천마다 '뭘 해 봤고 뭐가 돌아왔는지' 를 남긴다. 관리자 화면에서
# 이걸 보면 다음 한 번에 고칠 수 있다 — 지금처럼 짐작으로 후보를 바꿔
# 가며 배포를 되풀이하지 않아도 된다.
_금리진단: dict = {}


def 금리진단() -> dict:
    """관리자 화면용 — 원천별 마지막 시도 결과."""
    return dict(_금리진단)


#: 원천마다 이번 회차에 무엇을 받았는지 — HTTP 상태, '숫자 없음', ECOS 결과
#: 메시지 같은 것. '빈손' 한 마디로는 '막혔다'(접근 문제)와 '닿았는데 모양이
#: 바뀌었다'(코드 문제)를 가를 수 없었다 — 관리자 화면에 여섯 원천이 모두
#: '빈손' 으로 떠 있어도 무엇을 고쳐야 할지 알 수 없었다.
_응답기록: dict = {}


def _응답_남기기(원천: str, 무엇: str) -> None:
    from collections import Counter
    _응답기록.setdefault(원천, Counter())[무엇] += 1


def _응답_요약(원천: str) -> str:
    """이번 회차에 그 원천에서 받은 것을 한 줄로 — 그리고 비운다."""
    기록 = _응답기록.pop(원천, None)
    if not 기록:
        return ""
    return ", ".join(f"{k} ×{n}" if n > 1 else k for k, n in 기록.most_common(4))


def _남기기(원천: str, 결과: str, 개수: int = 0, 받은것: "list | None" = None):
    import datetime
    요약 = _응답_요약(원천)
    if 요약 and not 결과.startswith(("받음", "건너뜀")):
        결과 = f"{결과} — {요약}"
    _금리진단[원천] = {
        "결과": 결과, "개수": 개수,
        "받은것": [x.get("name") for x in (받은것 or [])][:12],
        "언제": datetime.datetime.now().strftime("%m/%d %H:%M:%S"),
    }


#: 네이버 시장지표 페이지의 금리 코드. 주소에 그대로 드러나 있는 값들이라
#: (finance.naver.com/marketindex/interestDailyQuote.naver?marketindexCd=…)
#: 모바일 JSON API 코드를 짐작하던 것보다 근거가 있다.
지표쉼표 = 쉼표(쉼_기준=int(os.getenv("RATE_REST_AFTER", 3)),
                되살림_칸=int(os.getenv("RATE_PROBE_SLOTS", 2)))

_시장지표_금리 = [
    ("콜금리(1일)",      "IRR_CALL"),
    ("CD금리(91일)",     "IRR_CD91"),
    ("CP금리(91일)",     "IRR_CP91"),
    ("국고채 3년",       "IRR_GOVT03Y"),
    ("국고채 5년",       "IRR_GOVT05Y"),
    ("국고채 10년",      "IRR_GOVT10Y"),
    ("회사채 AA- 3년",   "IRR_CORP03Y"),
]


def _fetch_kr_rates_시장지표() -> list:
    """네이버 금융 '시장지표' 페이지에서 금리를 읽는다.

    지금까지 두드리던 곳은 m.stock.naver.com 의 JSON API 였는데, 거기
    금리 코드는 짐작이었다. 이 페이지는 다르다 — 코드가 공개된 주소에
    그대로 들어 있다. 사람이 브라우저로 열어 확인할 수 있는 값이라
    짐작이 아니다.

    HTML 을 읽는 것이 마음에 들지는 않는다. 그래도 —
      · 이 페이지는 십수 년째 같은 모양이다(표 한 줄에 날짜·금리)
      · 키가 필요 없다. ECOS 는 한국은행 API 키가 있어야 하는데
        기본값이 'sample' 이라 대부분의 통계가 막혀 있다
      · 실패해도 백오프가 알아서 물러난다

    숫자를 아주 헐겁게 찾는다. 표 구조가 바뀌어도 '첫 번째로 나오는
    소수점 있는 숫자' 는 대개 그대로다. 금리 범위(0~20%)를 벗어나면
    버린다 — 엉뚱한 숫자를 금리라고 보여 주느니 안 보여 주는 게 낫다."""
    import re as _re
    _H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36",
          "Accept-Language": "ko-KR,ko;q=0.9",
          "Referer": "https://finance.naver.com/marketindex/"}
    결과: list = []
    원천 = "네이버 시장지표(HTML)"
    # 쉼표를 따로 둔다. 금리쉼표와 후보 목록이 달라서, 같이 쓰면 깨울
    # 자리를 세는 커서가 서로 엇갈린다.
    이번에 = 지표쉼표.돌아가며_깨우기(_시장지표_금리, lambda t: f"지표:{t[1]}")
    if (쉬는수 := len(_시장지표_금리) - len(이번에)) > 0:
        _응답_남기기(원천, f"연속 실패로 쉬는 코드 {쉬는수}개")
    for 이름, 코드 in 이번에:
        열쇠 = f"지표:{코드}"
        try:
            # 네이버가 금융 페이지를 새 주소로 옮기고 있다. 옮긴 곳으로
            # 보내는 응답(3xx)을 따라가지 않으면 '200 이 아니다' 로 끝났다
            r = httpx.get(
                "https://finance.naver.com/marketindex/interestDailyQuote.naver",
                params={"marketindexCd": 코드}, headers=_H, timeout=6, verify=SSL,
                follow_redirects=True)
            옮김 = getattr(getattr(r, "url", None), "host", "finance.naver.com")
            if 옮김 and 옮김 != "finance.naver.com":
                _응답_남기기(원천, f"주소 이동 → {옮김}")
            if r.status_code != 200:
                _응답_남기기(원천, f"HTTP {r.status_code}")
                지표쉼표.기록(열쇠, True)
                continue
            본문 = r.text
            # 표의 첫 줄이 가장 최근 값이다. 날짜(2026.08.24)는 건너뛰고
            # 소수점 있는 두 자리 이하 숫자만 본다.
            숫자들 = _re.findall(r">\s*(\d{1,2}\.\d{2,3})\s*<", 본문)
            값 = next((float(x) for x in 숫자들 if 0 < float(x) < 20), None)
            if 값 is None:
                _응답_남기기(원천, f"200 인데 금리 숫자 없음(본문 {len(본문):,}자)")
                지표쉼표.기록(열쇠, True)
                continue
            전 = next((float(x) for x in 숫자들[1:] if 0 < float(x) < 20), 값)
            지표쉼표.기록(열쇠, False)
            결과.append({"name": 이름, "value": round(값, 3),
                         "change": round(값 - 전, 3), "change_rate": round(값 - 전, 3),
                         "unit": "%", "is_rate": True})
        except Exception as e:
            _응답_남기기(원천, f"연결 실패({type(e).__name__})")
            지표쉼표.기록(열쇠, True)
            continue
    return 결과


#: 화면에 늘 함께 놓는 국고채 세 줄. 하나만 있으면 나머지를 더 찾아야 한다.
_국고채_세줄 = ("국고채 3년", "국고채 5년", "국고채 10년")


def _빠진_국고채(bonds: list) -> list:
    """세 줄 중 아직 없는 것.

    `if not bonds` 로 판단하던 자리를 대신한다. 그 조건은 국고채 3년
    하나만 받아도 "있음" 으로 봐서, 5년·10년을 받을 기회를 없앴다.
    실제로 그랬다 — 네이버 시장지표가 3년만 주는데 그걸로 bonds 가
    채워져서 yfinance 도 pykrx 도 안 돌았다.

    '몇 개 있느냐' 가 아니라 '무엇이 빠졌느냐' 를 물어야 한다."""
    있는것 = {x.get("name") for x in bonds}
    return [n for n in _국고채_세줄 if n not in 있는것]


def _국고채_채우기(bonds: list, 새것: list) -> list:
    """빠진 것만 채운다. 이미 있는 것은 먼저 온 원천을 그대로 둔다.

    앞 원천이 더 믿을 만해서다(네이버 시장지표 > yfinance). 그리고
    같은 이름이 두 줄 뜨는 것을 막는다.

    화면에서 3·5·10년이 순서대로 붙어 보이도록 정렬해서 돌려준다 —
    한 묶음으로 읽는 값이라 사이가 뒤바뀌면 눈이 걸린다."""
    있는것 = {x.get("name") for x in bonds}
    합친것 = bonds + [x for x in (새것 or []) if x.get("name") not in 있는것]
    차례 = {n: i for i, n in enumerate(_국고채_세줄)}
    return sorted(합친것, key=lambda x: 차례.get(x.get("name"), 99))


#: 늦을 수 있는 원천을 기다리는 상한(초). 넘기면 그 원천만 빼고 목록을 만든다
#: — KRX(pykrx) 가 답을 안 주면 목록 전체가 영영 안 채워져 대시보드 국내 탭에
#: 원/달러만 남았다
느린원천_상한 = float(os.getenv("KR_RATES_SLOW_SOURCE_SEC", 30))


def _상한안에(부르기, 초: float):
    """부르기() 를 따로 돌려 초 안에 끝난 것만 쓴다. 넘기면 TimeoutError — 그 일은
    뒤에서 마저 돌다 버려진다(늦은 원천 하나가 금리 목록 전체를 붙잡지 않게)."""
    풀 = _ThreadPool(max_workers=1)
    try:
        return 풀.submit(부르기).result(timeout=초)
    finally:
        풀.shutdown(wait=False)


def _do_fetch_kr_rates() -> list:
    ck = "extra:kr_rates"

    base: "dict | None" = None
    bonds: list = []
    그밖: list = []                  # 콜금리·회사채·CP·코픽스 등
    cd_override: "dict | None" = None

    def _갈라담기(받은: list, cd: "dict | None") -> None:
        """국고채와 '그 밖의 금리' 를 갈라, 아직 없는 것만 담는다.

        예전에는 국고채만 골라 담고 나머지(콜금리·회사채·CP·코픽스)는 버렸다."""
        nonlocal base, bonds, 그밖, cd_override
        if not base and (새기준 := next((r for r in 받은 if "기준금리" in r["name"]), None)):
            base = 새기준
            cache.set("extra:kr_base_rate", base, 86400)
        bonds = _국고채_채우기(bonds, [r for r in 받은 if "국고채" in r["name"]])
        있는것 = {x["name"] for x in 그밖}
        그밖 = 그밖 + [r for r in 받은 if "국고채" not in r["name"] and "기준금리" not in r["name"] and r["name"] not in 있는것]
        cd_override = cd_override or cd

    # 1순위: 네이버 시장지표의 새 API — 세 번 물으면 아래 원천들이 나눠 맡던 것이 다 온다
    try:
        새금리, 새cd = _fetch_kr_rates_네이버지표()
        _갈라담기(새금리, 새cd)
        받은것 = 새금리 + ([새cd] if 새cd else [])
        _남기기("네이버 시장지표(API)", "받음" if 받은것 else "빈손", len(받은것), 받은것)
    except Exception as e:
        _남기기("네이버 시장지표(API)", f"실패({type(e).__name__})")

    있는이름 = {x["name"] for x in 그밖}
    다있나 = bool(base and cd_override and not _빠진_국고채(bonds)
                  and {"콜금리(1일)", "회사채 AA- 3년", "회사채 BBB- 3년"} <= 있는이름)

    # 2순위: 네이버 모바일 API 의 옛 주소. 12/23 현재 다 없어진 주소지만(404·410) 위가 모자랄 때를 위해 남겨 둔다 —
    # 안 되는 후보는 스스로 쉰다(금리쉼표)
    if 다있나:
        _남기기("네이버 모바일 API", "건너뜀(이미 있음)")
    else:
        try:
            naver_rates, naver_cd = _fetch_kr_rates_naver()
            _갈라담기(naver_rates, naver_cd)
            _남기기("네이버 모바일 API", "받음" if naver_rates else "빈손",
                    len(naver_rates), naver_rates)
        except Exception as e:
            _남기기("네이버 모바일 API", f"실패({type(e).__name__})")

    def _채우기(원천: str, 부르기, 조건: bool = True):
        """원천 하나를 시도하고, 없던 것만 채우고, 결과를 남긴다.

        예전에는 원천마다 try/except 를 따로 썼고 실패는 pass 로 삼켰다.
        그래서 '콜금리가 왜 안 오는지' 를 볼 방법이 아무 데도 없었다."""
        nonlocal 그밖
        if not 조건:
            _남기기(원천, "건너뜀(이미 있음)")
            return
        try:
            받은것 = 부르기() or []
            있는것 = {x["name"] for x in 그밖} | {x["name"] for x in bonds}
            새것 = [x for x in 받은것 if x["name"] not in 있는것]
            그밖 = 그밖 + 새것
            _남기기(원천, "받음" if 받은것 else "빈손", len(받은것), 받은것)
        except Exception as e:
            _남기기(원천, f"실패({type(e).__name__}: {str(e)[:60]})")

    # 3순위: 네이버 시장지표 페이지 (키가 필요 없고, 코드가 주소에 드러나 있다)
    #
    # 콜금리·회사채·CP 가 여기 다 있었다. 이 주소도 이제 없다(12/23 실측 404) — 위가 모자랄 때만 묻는다.
    부족한것 = {"콜금리", "회사채", "CP"}
    있는이름 = " ".join(x["name"] for x in 그밖)
    if not 다있나 and any(k not in 있는이름 for k in 부족한것):
        _채우기("네이버 시장지표(HTML)", _fetch_kr_rates_시장지표)
        # 여기서 국고채도 같이 오면 그쪽으로도 채운다
        국고채들 = [x for x in 그밖 if "국고채" in x["name"]]
        if 국고채들 and not bonds:
            bonds = 국고채들
            그밖 = [x for x in 그밖 if "국고채" not in x["name"]]
        if not cd_override:
            cd_override = next((x for x in 그밖 if "CD금리" in x["name"]), None)
            if cd_override:
                그밖 = [x for x in 그밖 if "CD금리" not in x["name"]]

    # 4순위: 한국은행 ECOS API — 기준금리·국고채
    if not base or _빠진_국고채(bonds):
        try:
            bok_base, bok_bonds = _fetch_bok_rates_ecos()
            if not base and bok_base:
                base = bok_base
            bonds = _국고채_채우기(bonds, bok_bonds)
            _남기기("ECOS 기준금리·국고채",
                    "받음" if (bok_base or bok_bonds) else "빈손(API 키 확인)",
                    len(bok_bonds) + (1 if bok_base else 0), bok_bonds)
        except Exception as e:
            _남기기("ECOS 기준금리·국고채", f"실패({type(e).__name__})")
    else:
        _남기기("ECOS 기준금리·국고채", "건너뜀(이미 있음)")

    # (yfinance 국고채 경로는 없앴다. KR3YT=RR 같은 로이터 코드로 야후에
    #  묻고 있었는데, 야후에는 그런 종목이 없어 늘 '빈손' 이었다 — 3분마다
    #  헛요청 세 개를 보내고 관리자 화면에 실패 한 줄을 늘 남겼다.)

    # 5순위: pykrx (KRX 장외채권수익률)
    #
    # 이 표 하나에 국고채 1~30년과 회사채 AA-/BBB- 가 다 들어 있다.
    # 위 원천들이 국고채 3년·회사채 AA- 만 주는 일이 잦아서, 여기가
    # 나머지를 메우는 자리가 된다.
    #
    # 조건을 두 번 고쳤다. 처음엔 `if not bonds` 라 국고채가 하나만
    # 있어도 건너뛰었고, 다음엔 회사채만 봤다. 지금은 국고채 3·5·10년과
    # 회사채 AA-·BBB- 중 하나라도 빠졌으면 부른다 — 어차피 요청 한 번에
    # 표 전체가 온다.
    빠진회사채 = [n for n in ("회사채 AA- 3년", "회사채 BBB- 3년")
                  if not any(x["name"] == n for x in 그밖)]
    if _빠진_국고채(bonds) or 빠진회사채:
        try:
            pkrx_bonds, pkrx_cd, pkrx_그밖 = _상한안에(_fetch_kr_bonds_pykrx, 느린원천_상한)
            bonds = _국고채_채우기(bonds, pkrx_bonds)
            if pkrx_cd and not cd_override:
                cd_override = pkrx_cd
            있는것 = {x["name"] for x in 그밖}
            그밖 = 그밖 + [x for x in pkrx_그밖 if x["name"] not in 있는것]
            _남기기("KRX 장외채권(pykrx)",
                    "받음" if (pkrx_bonds or pkrx_그밖) else "빈손",
                    len(pkrx_bonds) + len(pkrx_그밖), pkrx_bonds + pkrx_그밖)
        except Exception as e:
            _남기기("KRX 장외채권(pykrx)", f"실패({type(e).__name__}: {str(e)[:60]})")
    else:
        _남기기("KRX 장외채권(pykrx)", "건너뜀(국고채·회사채 다 있음)")

    # 6순위: ECOS 시장금리표 — 콜금리가 여기에도 있다
    _채우기("ECOS 시장금리표", _fetch_bok_그밖_ecos,
            조건=not any("콜금리" in x["name"] for x in 그밖))
    if not cd_override:
        cd_override = next((x for x in 그밖 if "CD금리" in x["name"]), None)
    그밖 = [x for x in 그밖 if "CD금리" not in x["name"]]

    # CD금리: 위 소스 중 하나에서 얻었거나, 캐시·정적 값
    cd_rate = cd_override or cache.get_stale("extra:cd_rate") or \
        {"name": "CD금리(91일)", "value": 3.42, "change": 0.0, "change_rate": 0.0, "unit": "%", "is_rate": True, "_static": True}
    cache.set("extra:cd_rate", cd_rate, 86400)

    # 기준금리: 위 소스 없으면 캐시 or 정적 값 (BOK 변경 빈도 낮음)
    if not base:
        base = cache.get_stale("extra:kr_base_rate") or \
            {"name": "한국 기준금리", "value": 3.25, "change": 0.0, "change_rate": 0.0, "unit": "%", "is_rate": True, "_static": True}

    # 순서: 원/유로 → 원/100엔 → 기준금리 → CD금리 → 국고채 3/5/10년 → VKOSPI
    #
    # 환율을 맨 앞에 두는 이유 — 화면은 원/달러를 이 목록보다 먼저 그린다.
    # 그래야 환율 셋이 붙어 있고 금리가 그 뒤로 이어진다.
    # 달러·유로·엔 순서는 해외 탭이 쓰는 차례와 맞췄다.
    # VKOSPI 는 성격이 달라서(변동성) 맨 뒤에 둔다.
    #
    # 하나가 실패해도 금리 목록은 그대로 나와야 한다. 곁들이 때문에
    # 있던 것까지 사라지면 고친 게 아니라 망가뜨린 것이다.
    #
    # 셋을 **동시에** 부른다. 차례로 부르면 셋이 다 캐시에 없을 때
    # 왕복이 셋으로 줄줄이 이어진다 — 위 금리 원천들이 이미 몇 초를
    # 쓰고 난 뒤라, 그 뒤에 붙는 시간이 그대로 화면 대기가 된다.
    # (셋 다 캐시에 있으면 어차피 즉시라, 손해 볼 것이 없다)
    #
    # 환율 묶음과 VKOSPI 를 **동시에** 받는다. 서로 상관없는 원천이라
    # 차례로 부르면 왕복이 줄줄이 이어진다 — 위 금리 원천들이 이미 몇
    # 초를 쓰고 난 뒤라, 뒤에 붙는 시간이 그대로 화면 대기가 된다.
    # (둘 다 캐시에 있으면 어차피 즉시라 손해 볼 것이 없다)
    #
    # 유로·엔은 여기 안 넣는다. 그 둘은 환율 묶음이 채워 둔 캐시를
    # **읽기만** 하므로, 같이 돌리면 아직 안 채워진 캐시를 읽는다.
    #
    # 끝나기를 무작정 기다리지 않는다(풀을 닫을 때도) — VKOSPI 는 KRX 까지 가는 원천이라
    # 답이 없으면 여기서 목록 전체가 멈췄다. 상한을 넘기면 그것만 빼고 간다
    곁들이: dict[str, "dict | None"] = {}
    풀 = _ThreadPool(max_workers=2)
    맡김 = {"환율묶음": 풀.submit(_환율_채워두기),
            "vkospi": 풀.submit(get_vkospi)}
    풀.shutdown(wait=False)
    for 키, 일 in 맡김.items():
        try:
            곁들이[키] = 일.result(timeout=느린원천_상한)
        except Exception as e:          # 상한을 넘긴 것(TimeoutError)도 여기로
            log.debug("%s 실패: %s", 키, type(e).__name__)
            곁들이[키] = None
    # 묶음이 끝난 뒤에 읽는다 — 둘 다 캐시만 보므로 즉시다
    for 키, 부르기 in (("유로", get_eurkrw), ("엔화", get_jpykrw_100)):
        try:
            곁들이[키] = 부르기()
        except Exception as e:
            log.debug("%s 실패: %s", 키, type(e).__name__)
            곁들이[키] = None

    # 순서: 환율 → 정책·단기금리 → 국고채 → 그 밖의 금리 → VKOSPI
    #
    # '그 밖' 을 국고채 뒤에 두는 이유 — 국고채 3/5/10년은 한 묶음으로
    # 읽는 값이라 사이에 다른 것이 끼면 눈이 걸린다.
    rates = [x for x in ([곁들이["유로"], 곁들이["엔화"]]
                         + [base, cd_rate] + bonds + 그밖
                         + [곁들이["vkospi"]]) if x]

    # 값이 상식 범위를 벗어나면 기록해 둔다.
    #
    # 원/100엔이 1엔당 값으로 몇 달 떠 있었는데 아무 오류도 안 났다.
    # 조회가 성공하면 그걸로 끝이었기 때문이다. 금융 화면에서 틀린 숫자는
    # 없는 것보다 나쁘다 — 없으면 다른 데서 찾아보지만 틀린 값은 믿는다.
    # 값을 고치지는 않는다(고칠 수 있으면 이상한 게 아니다). 관리자 화면에
    # 뜨게만 한다.
    try:
        from app.core import sanity
        sanity.환율금리_확인(rates)
        for it in rates:
            sanity.움직이는지_확인(f"환율금리:{it.get('name')}", it.get("value"))
    except Exception as e:
        log.debug("이상값 확인 건너뜀: %s", type(e).__name__)

    """반쪽짜리 목록은 **짧게만** 담는다.

    덜 채워진 값을 완성품처럼 얼려 두면, 그 사이 원천이 살아나도 5분
    내내 옛 목록을 준다. 자산 스냅샷에서 고친 것과 같은 결함이다.

    무엇을 '반쪽' 으로 볼지는 이 목록이 **책임지는 것**으로 정한다.
    한때 여기서 환율(원/유로·원/100엔)이 있나를 봤는데, 그건 이제 이
    목록의 몫이 아니다 — 라우트가 캐시에서 따로 붙인다(kr_extras).
    금리 원천이 32초씩 걸려 목록이 통째로 비어도 환율은 뜨게 하려고
    그렇게 갈랐다.

    그래서 여기서는 **원천에서 실제로 받은 것이 있나**만 본다.

    '금리가 하나라도 있나' 로는 안 된다 — 아무 데서도 못 받으면 위에서
    정적 기본값(기준금리)을 하나 세우기 때문에 그 조건이 늘 참이
    된다. 검사로 잡았다. 정적 표시(_static)가 붙은 것을 빼고 센다."""
    받아온것 = [x for x in rates if x.get("is_rate") and not x.get("_static")]
    온전한가 = bool(받아온것)
    cache.set(ck, rates, 300 if 온전한가 else 30)
    return rates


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


def get_kr_rates() -> list:
    return _캐시_우선("extra:kr_rates", _do_fetch_kr_rates, [])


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


