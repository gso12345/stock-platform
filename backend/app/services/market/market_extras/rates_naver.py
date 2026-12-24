"""네이버에서 받는 금리 — 목록 API, 지표 API, 시장지표 페이지(HTML)."""
import os
from concurrent.futures import ThreadPoolExecutor as _ThreadPool

import httpx

from app.core.backoff import 쉼표
from app.core.http import SSL

from .diagnosis import _응답_남기기, 금리쉼표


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
        try:
            return float(str(v or 0).replace(",", ""))
        except (TypeError, ValueError):
            return 0.0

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
