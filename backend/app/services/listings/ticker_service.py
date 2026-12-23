"""
전체 상장 종목 DB 서비스

국내 목록은 이 순서로 찾는다.

  0. PostgreSQL(kr_tickers)  — 외부 호출도 라이브러리도 없다
  1. KRX 직접 조회           — httpx 요청 두 번, 약 0MB
  2. pykrx                   — 약 3.7MB (matplotlib 은 pykrx_light 로 차단)
  3. FinanceDataReader       — 약 120MB, 앞의 둘이 다 막혔을 때만
  4. 내장 목록 115개         — 여기까지 오면 사실상 서비스 불능

DB를 맨 앞에 둔 이유는 두 가지다.

  · 평소 재시작에서 외부 호출이 필요 없다.
  · 갱신이 실패해도 지난 목록이 남는다. 예전에는 세 단계가 전부 실패하면
    코드에 적어둔 115개로 조용히 떨어졌고, 프로덕션이 실제로 그 상태였다 —
    그 목록에 없는 종목은 검색도 시세 조회도 되지 않았다.

미국은 내장 데이터 + Finnhub/FMP 동적 조회.
"""
import logging
import os
import threading
import time
from datetime import datetime, timedelta

from app.core import health

log = logging.getLogger(__name__)

# ── 미국 종목 한국어 이름 매핑 ──────────────────────────────
KO_NAME_MAP: dict[str, list[str]] = {
    "AAPL":  ["애플"],          "NVDA":  ["엔비디아"],       "MSFT":  ["마이크로소프트"],
    "AMZN":  ["아마존"],        "META":  ["메타"],            "TSLA":  ["테슬라"],
    "GOOGL": ["구글","알파벳"], "GOOG":  ["구글","알파벳"],   "AVGO":  ["브로드컴"],
    "JPM":   ["JP모건"],        "LLY":   ["일라이릴리"],       "V":     ["비자"],
    "UNH":   ["유나이티드헬스"], "XOM":   ["엑슨모빌"],        "MA":    ["마스터카드"],
    "COST":  ["코스트코"],       "HD":    ["홈디포"],          "WMT":   ["월마트"],
    "PG":    ["P&G","프록터앤갬블"], "JNJ": ["존슨앤존슨"],   "MRK":   ["머크"],
    "ABBV":  ["애브비"],         "CVX":   ["쉐브론"],          "CRM":   ["세일즈포스"],
    "BAC":   ["뱅크오브아메리카"], "AMD":  ["AMD","어드밴스드마이크로디바이시스"],
    "KO":    ["코카콜라"],       "ACN":   ["액센추어"],        "PEP":   ["펩시"],
    "TMO":   ["써모피셔"],       "NFLX":  ["넷플릭스"],        "WFC":   ["웰스파고"],
    "DIS":   ["디즈니"],         "MCD":   ["맥도날드"],        "ADBE":  ["어도비"],
    "ORCL":  ["오라클"],         "IBM":   ["IBM"],             "QCOM":  ["퀄컴"],
    "TXN":   ["텍사스인스트루먼트"], "INTC": ["인텔"],          "GE":   ["GE항공"],
    "CAT":   ["캐터필러"],       "BA":    ["보잉"],            "GS":    ["골드만삭스"],
    "BLK":   ["블랙록"],         "AMGN":  ["암젠"],            "AXP":   ["아메리칸익스프레스"],
    "HON":   ["허니웰"],         "LMT":   ["록히드마틴"],       "T":     ["AT&T"],
    "VZ":    ["버라이즌"],       "CMCSA": ["컴캐스트"],         "NEE":   ["넥스트에라에너지"],
    "RTX":   ["레이시온"],       "DHR":   ["다나허"],           "PM":    ["필립모리스"],
    "NOW":   ["서비스나우"],      "ISRG":  ["인튜이티브서지컬"], "BKNG": ["부킹홀딩스"],
    "LRCX":  ["램리서치"],       "KLAC":  ["KLA"],             "PANW":  ["팔로알토"],
    "PYPL":  ["페이팔"],         "UBER":  ["우버"],             "ABNB":  ["에어비앤비"],
    "SHOP":  ["쇼피파이"],        "COIN":  ["코인베이스"],       "PLTR":  ["팔란티어"],
    "ARM":   ["ARM홀딩스"],       "CRWD":  ["크라우드스트라이크"],"DDOG": ["데이터독"],
    "SNOW":  ["스노우플레이크"],  "SMCI":  ["슈퍼마이크로컴퓨터"],"MSTR": ["마이크로스트래티지"],
    "TSM":   ["TSMC","대만반도체"], "ASML": ["ASML"],           "NIO":   ["니오"],
    "BABA":  ["알리바바"],        "JD":    ["JD닷컴"],          "PDD":   ["핀둬둬"],
    "BIDU":  ["바이두"],          "NKE":   ["나이키"],           "SBUX":  ["스타벅스"],
    "MMM":   ["쓰리엠"],
    "SPY":   ["S&P500 ETF","스파이"], "QQQ": ["나스닥 ETF","큐큐큐"],
    "IWM":   ["러셀2000 ETF"],    "GLD":   ["금 ETF"],          "TQQQ":  ["나스닥 3배 레버리지"],
    "SQQQ":  ["나스닥 인버스 3배"], "ARKK": ["아크 이노베이션"],
    "SPCX":  ["스페이스X","스페이스엑스"],
    "MU":    ["마이크론","마이크론테크놀로지"], "SNDK": ["샌디스크"],
    "WDC":   ["웨스턴디지털"],                 "STX":  ["시게이트"],
    "ON":    ["온세미","온세미컨덕터"],          "MRVL": ["마벨테크놀로지"],
    "NXPI":  ["NXP반도체"],                     "MCHP": ["마이크로칩테크놀로지"],
    # 미국 전 종목을 붙이고 나서 채운 것들. 목록에는 6,700개가 다 들어왔지만,
    # 어느 게 사람들이 찾는 것인지 알려주는 건 이 별칭뿐이라 '버크셔'·'화이자'로
    # 검색해도 안 나왔다.
    "BRK-B": ["버크셔해서웨이","버크셔"],        "BRK-A": ["버크셔해서웨이","버크셔"],
    "C":     ["씨티그룹","시티은행"],            "MS":    ["모건스탠리"],
    "SCHW":  ["찰스슈왑"],                       "COF":   ["캐피털원"],
    "USB":   ["US뱅코프"],                       "PNC":   ["PNC파이낸셜"],
    "TFC":   ["트루이스트"],                     "SPGI":  ["S&P글로벌"],
    "MCO":   ["무디스"],                         "ICE":   ["인터콘티넨털익스체인지"],
    "CME":   ["CME그룹"],                        "NDAQ":  ["나스닥거래소"],
    "PFE":   ["화이자"],                         "BMY":   ["브리스톨마이어스","BMS"],
    "GILD":  ["길리어드"],                       "REGN":  ["리제네론"],
    "VRTX":  ["버텍스","버텍스파마"],            "MRNA":  ["모더나"],
    "CVS":   ["CVS헬스"],                        "CI":    ["시그나"],
    "ELV":   ["엘레반스헬스"],                    "F":     ["포드","포드자동차"],
    "GM":    ["제너럴모터스","GM"],              "RIVN":  ["리비안"],
    "LCID":  ["루시드"],                         "DAL":   ["델타항공"],
    "MAR":   ["메리어트"],                       "LULU":  ["룰루레몬"],
    "SPOT":  ["스포티파이"],                     "APP":   ["앱러빈"],
    "HOOD":  ["로빈후드"],                       "RBLX":  ["로블록스"],
    "DASH":  ["도어대시"],                       "LYFT":  ["리프트"],
    "MELI":  ["메르카도리브레"],                 "GEV":   ["GE버노바"],
    "VST":   ["비스트라"],                       "CEG":   ["컨스텔레이션에너지"],
    "SO":    ["서던컴퍼니"],                     "DUK":   ["듀크에너지"],
    "SCHD":  ["슈왑 배당 ETF","슈드"],           "JEPI":  ["JEPI 커버드콜"],
    "JEPQ":  ["JEPQ 커버드콜"],                  "SMH":   ["반도체 ETF"],
    "SOXL":  ["반도체 3배 레버리지"],             "IBIT":  ["비트코인 ETF"],
    "BND":   ["미국 채권 ETF"],                   "IEF":   ["미국 중기국채 ETF"],
    "SHY":   ["미국 단기국채 ETF"],               "VEA":   ["선진국 ETF"],
    "VWO":   ["신흥국 ETF"],                      "VIG":   ["배당성장 ETF"],
    "VOO":   ["뱅가드 S&P500 ETF"],               "VTI":   ["미국 전체시장 ETF"],
    "SLV":   ["은 ETF"],                          "DIA":   ["다우 ETF"],
    "TLT":   ["미국 장기국채 ETF"],
}

# ── 미국 종목 한글 이름 ─────────────────────────────────────
# 사용자: "해외종목들 회사이름 모두 한국어로 나오도록 해줘". 네이버 해외주식에서 받은 전 종목 한글 이름(스크리닝 원천
# us_ko — 이레마다 받아 DB 에 남긴다)을 스크리닝·대시보드만 쓰고, 관심종목·내 자산·종목 상세·검색·투자 대가는 위의
# 주요 159곳(KO_NAME_MAP)만 써서 나머지가 영어로 나왔다. 한글 이름을 정하는 곳을 여기 하나로 모은다.
#   · 순서: 위에 적어 둔 별칭(사람들이 부르는 이름 — '구글') → 네이버 이름('크래프트 하인즈') → 없음
#   · 네이버 이름은 스크리닝 표를 짓지 않아도(메모리가 빠듯하면 안 짓는다) 쓸 수 있게, 처음 물을 때 DB 에서 한 번 읽는다
_ko_names: dict[str, str] = {}
_ko_판 = [0]
_ko_읽음 = [False]
_ko_잠금 = threading.Lock()


def _한글_검색표(네이버: dict[str, str]) -> dict[str, tuple[str, ...]]:
    """종목 → 검색에 맞춰 볼 한글 이름들(소문자·띄어쓰기 뺀 것). 별칭이 먼저"""
    out: dict[str, list[str]] = {}
    for s, 별칭들 in KO_NAME_MAP.items():
        out[s] = [a.lower().replace(" ", "") for a in 별칭들]
    for s, 이름 in 네이버.items():
        k = 이름.lower().replace(" ", "")
        줄 = out.setdefault(s, [])
        if k and k not in 줄:
            줄.append(k)
    return {s: tuple(v) for s, v in out.items()}


_ko_검색 = _한글_검색표({})


def set_ko_names(names: dict[str, str]) -> None:
    """네이버 해외주식 한글 이름을 바꿔 끼운다(스크리닝 원천이 새로 받았거나 DB 에서 읽었을 때)"""
    global _ko_names, _ko_검색
    이름들 = {str(k).upper(): str(v).strip() for k, v in (names or {}).items() if k and v and str(v).strip()}
    _ko_names, _ko_검색 = 이름들, _한글_검색표(이름들)
    _ko_판[0] += 1
    _ko_읽음[0] = True


def _ko_불러오기() -> None:
    if _ko_읽음[0]:
        return
    with _ko_잠금:
        if _ko_읽음[0]:
            return
        try:
            from app.services.screening import store
            값, _때 = store.읽기("US_KO")
            줄들 = (값 or {}).get("rows") or {}
            if isinstance(줄들, dict) and 줄들 and not _ko_names:
                set_ko_names(줄들)
        except Exception as e:
            log.debug("미국 종목 한글 이름 읽기 실패: %s", type(e).__name__)
        finally:
            _ko_읽음[0] = True        # 못 읽었어도 한 번만 — 이름을 물을 때마다 DB 를 두드리지 않게


def _기호꼴들(symbol: str) -> tuple[str, ...]:
    """같은 종목의 기호 꼴들 — 우리 DB 는 'BRK-B', 주소·핀허브·네이버는 'BRK.B'·'BRK/B' 로도 쓴다.
    예전엔 꼴이 다르면 한글 이름을 못 찾아 '/stocks/US/BRK.B' 가 영문(Berkshire Hathaway Inc)으로 나왔다"""
    s = str(symbol or "").strip().upper()
    if not s:
        return ()
    줄표 = s.replace(".", "-").replace("/", "-")
    return tuple(dict.fromkeys((s, 줄표, 줄표.replace("-", "."))))


def ko_name(symbol: str) -> str | None:
    """미국·ETF 종목의 한글 이름 — 별칭(KO_NAME_MAP) → 네이버 해외주식 이름. 모르면 None.
    'BRK.B' · 'BRK/B' 도 'BRK-B' 와 같게 본다(_기호꼴들)"""
    꼴들 = _기호꼴들(symbol)
    for s in 꼴들:
        별칭 = KO_NAME_MAP.get(s)
        if 별칭:
            return 별칭[0]
    if not 꼴들:
        return None
    _ko_불러오기()
    for s in 꼴들:
        if _ko_names.get(s):
            return _ko_names[s]
    return None


def ko_search_names(symbol: str) -> tuple[str, ...]:
    """검색에 맞춰 볼 한글 이름들(소문자·띄어쓰기 뺀 것)"""
    _ko_불러오기()
    for s in _기호꼴들(symbol):
        if s in _ko_검색:
            return _ko_검색[s]
    return ()


def ko_version() -> int:
    """한글 이름이 바뀔 때마다 올라간다 — 이름을 담아 둔 화면 캐시의 열쇠에 넣는다"""
    _ko_불러오기()
    return _ko_판[0]


def get_display_name(symbol: str, market: str, fallback: str = "") -> str:
    """해외(US/ETF) 종목은 한글 이름(별칭 → 네이버)이 있으면 그걸로, 없으면 받은 이름"""
    if market in ("US", "ETF") and symbol:
        이름 = ko_name(symbol)
        if 이름:
            return 이름
    return fallback or symbol


def with_ko_name(row: dict, market: str | None = None, symbol: str | None = None) -> dict:
    """한 줄(검색 결과·종목 상세)의 name 을 한글 이름으로, 받은 영문 이름은 name_en 으로 — 새 dict.
    받은 dict 는 캐시에 담긴 것일 수 있어 고치지 않는다. 국내·모르는 종목은 그대로"""
    if not isinstance(row, dict) or (market or row.get("market")) not in ("US", "ETF"):
        return row
    코드 = symbol or row.get("symbol") or ""
    한글 = ko_name(코드)
    영문 = row.get("name")
    if not 한글 or 한글 == 영문:
        return row
    영문 = 영문 if isinstance(영문, str) and 영문.strip() and 영문 != 코드 else row.get("name_en")
    return {**row, "name": 한글, "name_en": 영문 or None}


# 미국 주요 상장 종목 (S&P500 + NASDAQ100 + 기타 인기)
US_TICKERS: list[dict] = [
    # ── S&P 500 대형주 ──
    {"s":"SPCX","n":"Space Exploration Technologies Corp.","x":"NASDAQ","m":"US"},
    {"s":"AAPL","n":"Apple Inc.","x":"NASDAQ","m":"US"},
    {"s":"MSFT","n":"Microsoft Corporation","x":"NASDAQ","m":"US"},
    {"s":"NVDA","n":"NVIDIA Corporation","x":"NASDAQ","m":"US"},
    {"s":"GOOGL","n":"Alphabet Inc. Class A","x":"NASDAQ","m":"US"},
    {"s":"GOOG","n":"Alphabet Inc. Class C","x":"NASDAQ","m":"US"},
    {"s":"AMZN","n":"Amazon.com Inc.","x":"NASDAQ","m":"US"},
    {"s":"META","n":"Meta Platforms Inc.","x":"NASDAQ","m":"US"},
    {"s":"TSLA","n":"Tesla Inc.","x":"NASDAQ","m":"US"},
    {"s":"AVGO","n":"Broadcom Inc.","x":"NASDAQ","m":"US"},
    {"s":"JPM","n":"JPMorgan Chase & Co.","x":"NYSE","m":"US"},
    {"s":"LLY","n":"Eli Lilly and Company","x":"NYSE","m":"US"},
    {"s":"V","n":"Visa Inc.","x":"NYSE","m":"US"},
    {"s":"UNH","n":"UnitedHealth Group Inc.","x":"NYSE","m":"US"},
    {"s":"XOM","n":"Exxon Mobil Corporation","x":"NYSE","m":"US"},
    {"s":"MA","n":"Mastercard Incorporated","x":"NYSE","m":"US"},
    {"s":"COST","n":"Costco Wholesale Corporation","x":"NASDAQ","m":"US"},
    {"s":"HD","n":"The Home Depot Inc.","x":"NYSE","m":"US"},
    {"s":"WMT","n":"Walmart Inc.","x":"NYSE","m":"US"},
    {"s":"PG","n":"Procter & Gamble Company","x":"NYSE","m":"US"},
    {"s":"JNJ","n":"Johnson & Johnson","x":"NYSE","m":"US"},
    {"s":"MRK","n":"Merck & Co. Inc.","x":"NYSE","m":"US"},
    {"s":"ABBV","n":"AbbVie Inc.","x":"NYSE","m":"US"},
    {"s":"CVX","n":"Chevron Corporation","x":"NYSE","m":"US"},
    {"s":"CRM","n":"Salesforce Inc.","x":"NYSE","m":"US"},
    {"s":"BAC","n":"Bank of America Corporation","x":"NYSE","m":"US"},
    {"s":"AMD","n":"Advanced Micro Devices Inc.","x":"NASDAQ","m":"US"},
    {"s":"KO","n":"The Coca-Cola Company","x":"NYSE","m":"US"},
    {"s":"ACN","n":"Accenture plc","x":"NYSE","m":"US"},
    {"s":"PEP","n":"PepsiCo Inc.","x":"NASDAQ","m":"US"},
    {"s":"TMO","n":"Thermo Fisher Scientific Inc.","x":"NYSE","m":"US"},
    {"s":"NFLX","n":"Netflix Inc.","x":"NASDAQ","m":"US"},
    {"s":"WFC","n":"Wells Fargo & Company","x":"NYSE","m":"US"},
    {"s":"DIS","n":"The Walt Disney Company","x":"NYSE","m":"US"},
    {"s":"MCD","n":"McDonald's Corporation","x":"NYSE","m":"US"},
    {"s":"ADBE","n":"Adobe Inc.","x":"NASDAQ","m":"US"},
    {"s":"ORCL","n":"Oracle Corporation","x":"NYSE","m":"US"},
    {"s":"IBM","n":"International Business Machines","x":"NYSE","m":"US"},
    {"s":"QCOM","n":"Qualcomm Incorporated","x":"NASDAQ","m":"US"},
    {"s":"TXN","n":"Texas Instruments Incorporated","x":"NASDAQ","m":"US"},
    {"s":"INTC","n":"Intel Corporation","x":"NASDAQ","m":"US"},
    {"s":"INTU","n":"Intuit Inc.","x":"NASDAQ","m":"US"},
    {"s":"AMAT","n":"Applied Materials Inc.","x":"NASDAQ","m":"US"},
    {"s":"GE","n":"GE Aerospace","x":"NYSE","m":"US"},
    {"s":"CAT","n":"Caterpillar Inc.","x":"NYSE","m":"US"},
    {"s":"BA","n":"The Boeing Company","x":"NYSE","m":"US"},
    {"s":"GS","n":"The Goldman Sachs Group Inc.","x":"NYSE","m":"US"},
    {"s":"BLK","n":"BlackRock Inc.","x":"NYSE","m":"US"},
    {"s":"SPGI","n":"S&P Global Inc.","x":"NYSE","m":"US"},
    {"s":"AMGN","n":"Amgen Inc.","x":"NASDAQ","m":"US"},
    {"s":"AXP","n":"American Express Company","x":"NYSE","m":"US"},
    {"s":"HON","n":"Honeywell International Inc.","x":"NASDAQ","m":"US"},
    {"s":"LMT","n":"Lockheed Martin Corporation","x":"NYSE","m":"US"},
    {"s":"MMM","n":"3M Company","x":"NYSE","m":"US"},
    {"s":"T","n":"AT&T Inc.","x":"NYSE","m":"US"},
    {"s":"VZ","n":"Verizon Communications Inc.","x":"NYSE","m":"US"},
    {"s":"CMCSA","n":"Comcast Corporation","x":"NASDAQ","m":"US"},
    {"s":"NEE","n":"NextEra Energy Inc.","x":"NYSE","m":"US"},
    {"s":"UPS","n":"United Parcel Service Inc.","x":"NYSE","m":"US"},
    {"s":"RTX","n":"RTX Corporation","x":"NYSE","m":"US"},
    {"s":"DHR","n":"Danaher Corporation","x":"NYSE","m":"US"},
    {"s":"PM","n":"Philip Morris International","x":"NYSE","m":"US"},
    {"s":"NOW","n":"ServiceNow Inc.","x":"NYSE","m":"US"},
    {"s":"ISRG","n":"Intuitive Surgical Inc.","x":"NASDAQ","m":"US"},
    {"s":"BKNG","n":"Booking Holdings Inc.","x":"NASDAQ","m":"US"},
    {"s":"LRCX","n":"Lam Research Corporation","x":"NASDAQ","m":"US"},
    {"s":"KLAC","n":"KLA Corporation","x":"NASDAQ","m":"US"},
    {"s":"MU","n":"Micron Technology Inc.","x":"NASDAQ","m":"US"},
    {"s":"SNDK","n":"Sandisk Corporation","x":"NASDAQ","m":"US"},
    {"s":"WDC","n":"Western Digital Corporation","x":"NASDAQ","m":"US"},
    {"s":"STX","n":"Seagate Technology Holdings plc","x":"NASDAQ","m":"US"},
    {"s":"ON","n":"ON Semiconductor Corporation","x":"NASDAQ","m":"US"},
    {"s":"MRVL","n":"Marvell Technology Inc.","x":"NASDAQ","m":"US"},
    {"s":"NXPI","n":"NXP Semiconductors N.V.","x":"NASDAQ","m":"US"},
    {"s":"MCHP","n":"Microchip Technology Inc.","x":"NASDAQ","m":"US"},
    {"s":"PANW","n":"Palo Alto Networks Inc.","x":"NASDAQ","m":"US"},
    {"s":"SNPS","n":"Synopsys Inc.","x":"NASDAQ","m":"US"},
    {"s":"CDNS","n":"Cadence Design Systems Inc.","x":"NASDAQ","m":"US"},
    {"s":"MELI","n":"MercadoLibre Inc.","x":"NASDAQ","m":"US"},
    {"s":"MDLZ","n":"Mondelez International Inc.","x":"NASDAQ","m":"US"},
    {"s":"REGN","n":"Regeneron Pharmaceuticals","x":"NASDAQ","m":"US"},
    {"s":"GILD","n":"Gilead Sciences Inc.","x":"NASDAQ","m":"US"},
    {"s":"VRTX","n":"Vertex Pharmaceuticals Inc.","x":"NASDAQ","m":"US"},
    {"s":"PYPL","n":"PayPal Holdings Inc.","x":"NASDAQ","m":"US"},
    {"s":"UBER","n":"Uber Technologies Inc.","x":"NYSE","m":"US"},
    {"s":"ABNB","n":"Airbnb Inc.","x":"NASDAQ","m":"US"},
    {"s":"SHOP","n":"Shopify Inc.","x":"NYSE","m":"US"},
    {"s":"COIN","n":"Coinbase Global Inc.","x":"NASDAQ","m":"US"},
    {"s":"PLTR","n":"Palantir Technologies Inc.","x":"NYSE","m":"US"},
    {"s":"ARM","n":"Arm Holdings plc","x":"NASDAQ","m":"US"},
    {"s":"CRWD","n":"CrowdStrike Holdings Inc.","x":"NASDAQ","m":"US"},
    {"s":"DDOG","n":"Datadog Inc.","x":"NASDAQ","m":"US"},
    {"s":"SNOW","n":"Snowflake Inc.","x":"NYSE","m":"US"},
    {"s":"RBLX","n":"Roblox Corporation","x":"NYSE","m":"US"},
    {"s":"RIVN","n":"Rivian Automotive Inc.","x":"NASDAQ","m":"US"},
    {"s":"LCID","n":"Lucid Group Inc.","x":"NASDAQ","m":"US"},
    {"s":"NIO","n":"NIO Inc.","x":"NYSE","m":"US"},
    {"s":"BIDU","n":"Baidu Inc.","x":"NASDAQ","m":"US"},
    {"s":"BABA","n":"Alibaba Group Holding","x":"NYSE","m":"US"},
    {"s":"JD","n":"JD.com Inc.","x":"NASDAQ","m":"US"},
    {"s":"PDD","n":"PDD Holdings Inc.","x":"NASDAQ","m":"US"},
    {"s":"TEMU","n":"Temu (PDD Holdings)","x":"NASDAQ","m":"US"},
    {"s":"TSM","n":"Taiwan Semiconductor Manufacturing","x":"NYSE","m":"US"},
    {"s":"ASML","n":"ASML Holding N.V.","x":"NASDAQ","m":"US"},
    {"s":"SMCI","n":"Super Micro Computer Inc.","x":"NASDAQ","m":"US"},
    {"s":"MSTR","n":"MicroStrategy Inc.","x":"NASDAQ","m":"US"},
    # ── 빠져 있던 대형주 ──
    #
    # 미국 전 종목 목록을 붙이고 나서야 알았다. 'BRK' 를 치면 버크셔가 아니라
    # BRKH·BRKHU 가 먼저 나왔다 — 목록에는 6,700개가 다 있는데, 어느 게 사람들이
    # 찾는 것인지 알려주는 게 이 내장 목록뿐이기 때문이다. 한국어로도 안 찾아졌다.
    {"s":"BRK-B","n":"Berkshire Hathaway Inc. Class B","x":"NYSE","m":"US"},
    {"s":"BRK-A","n":"Berkshire Hathaway Inc. Class A","x":"NYSE","m":"US"},
    {"s":"C","n":"Citigroup Inc.","x":"NYSE","m":"US"},
    {"s":"MS","n":"Morgan Stanley","x":"NYSE","m":"US"},
    {"s":"SCHW","n":"Charles Schwab Corporation","x":"NYSE","m":"US"},
    {"s":"COF","n":"Capital One Financial Corporation","x":"NYSE","m":"US"},
    {"s":"USB","n":"U.S. Bancorp","x":"NYSE","m":"US"},
    {"s":"PNC","n":"PNC Financial Services Group","x":"NYSE","m":"US"},
    {"s":"TFC","n":"Truist Financial Corporation","x":"NYSE","m":"US"},
    {"s":"SPGI","n":"S&P Global Inc.","x":"NYSE","m":"US"},
    {"s":"MCO","n":"Moody's Corporation","x":"NYSE","m":"US"},
    {"s":"ICE","n":"Intercontinental Exchange Inc.","x":"NYSE","m":"US"},
    {"s":"CME","n":"CME Group Inc.","x":"NASDAQ","m":"US"},
    {"s":"NDAQ","n":"Nasdaq Inc.","x":"NASDAQ","m":"US"},
    {"s":"PFE","n":"Pfizer Inc.","x":"NYSE","m":"US"},
    {"s":"BMY","n":"Bristol-Myers Squibb Company","x":"NYSE","m":"US"},
    {"s":"GILD","n":"Gilead Sciences Inc.","x":"NASDAQ","m":"US"},
    {"s":"REGN","n":"Regeneron Pharmaceuticals Inc.","x":"NASDAQ","m":"US"},
    {"s":"VRTX","n":"Vertex Pharmaceuticals Inc.","x":"NASDAQ","m":"US"},
    {"s":"MRNA","n":"Moderna Inc.","x":"NASDAQ","m":"US"},
    {"s":"CVS","n":"CVS Health Corporation","x":"NYSE","m":"US"},
    {"s":"CI","n":"The Cigna Group","x":"NYSE","m":"US"},
    {"s":"ELV","n":"Elevance Health Inc.","x":"NYSE","m":"US"},
    {"s":"F","n":"Ford Motor Company","x":"NYSE","m":"US"},
    {"s":"GM","n":"General Motors Company","x":"NYSE","m":"US"},
    {"s":"RIVN","n":"Rivian Automotive Inc.","x":"NASDAQ","m":"US"},
    {"s":"LCID","n":"Lucid Group Inc.","x":"NASDAQ","m":"US"},
    {"s":"DAL","n":"Delta Air Lines Inc.","x":"NYSE","m":"US"},
    {"s":"MAR","n":"Marriott International Inc.","x":"NASDAQ","m":"US"},
    {"s":"LULU","n":"Lululemon Athletica Inc.","x":"NASDAQ","m":"US"},
    {"s":"SPOT","n":"Spotify Technology S.A.","x":"NYSE","m":"US"},
    {"s":"APP","n":"AppLovin Corporation","x":"NASDAQ","m":"US"},
    {"s":"HOOD","n":"Robinhood Markets Inc.","x":"NASDAQ","m":"US"},
    {"s":"RBLX","n":"Roblox Corporation","x":"NYSE","m":"US"},
    {"s":"DASH","n":"DoorDash Inc.","x":"NASDAQ","m":"US"},
    {"s":"LYFT","n":"Lyft Inc.","x":"NASDAQ","m":"US"},
    {"s":"MELI","n":"MercadoLibre Inc.","x":"NASDAQ","m":"US"},
    {"s":"GEV","n":"GE Vernova Inc.","x":"NYSE","m":"US"},
    {"s":"VST","n":"Vistra Corp.","x":"NYSE","m":"US"},
    {"s":"CEG","n":"Constellation Energy Corporation","x":"NASDAQ","m":"US"},
    {"s":"SO","n":"The Southern Company","x":"NYSE","m":"US"},
    {"s":"DUK","n":"Duke Energy Corporation","x":"NYSE","m":"US"},
    # ── ETF ──
    {"s":"SPY","n":"SPDR S&P 500 ETF Trust","x":"NYSE","m":"ETF"},
    {"s":"QQQ","n":"Invesco QQQ Trust (NASDAQ 100)","x":"NASDAQ","m":"ETF"},
    {"s":"IWM","n":"iShares Russell 2000 ETF","x":"NYSE","m":"ETF"},
    {"s":"DIA","n":"SPDR Dow Jones Industrial Average ETF","x":"NYSE","m":"ETF"},
    {"s":"VTI","n":"Vanguard Total Stock Market ETF","x":"NYSE","m":"ETF"},
    {"s":"VOO","n":"Vanguard S&P 500 ETF","x":"NYSE","m":"ETF"},
    {"s":"GLD","n":"SPDR Gold Trust","x":"NYSE","m":"ETF"},
    {"s":"SLV","n":"iShares Silver Trust","x":"NYSE","m":"ETF"},
    {"s":"TLT","n":"iShares 20+ Year Treasury Bond ETF","x":"NASDAQ","m":"ETF"},
    {"s":"HYG","n":"iShares iBoxx High Yield Corporate Bond ETF","x":"NYSE","m":"ETF"},
    {"s":"XLK","n":"Technology Select Sector SPDR Fund","x":"NYSE","m":"ETF"},
    {"s":"XLF","n":"Financial Select Sector SPDR Fund","x":"NYSE","m":"ETF"},
    {"s":"XLE","n":"Energy Select Sector SPDR Fund","x":"NYSE","m":"ETF"},
    {"s":"XLV","n":"Health Care Select Sector SPDR Fund","x":"NYSE","m":"ETF"},
    {"s":"XLI","n":"Industrial Select Sector SPDR Fund","x":"NYSE","m":"ETF"},
    {"s":"ARKK","n":"ARK Innovation ETF","x":"NYSE","m":"ETF"},
    {"s":"SOXX","n":"iShares Semiconductor ETF","x":"NASDAQ","m":"ETF"},
    {"s":"EEM","n":"iShares MSCI Emerging Markets ETF","x":"NYSE","m":"ETF"},
    {"s":"VNQ","n":"Vanguard Real Estate ETF","x":"NYSE","m":"ETF"},
    {"s":"TQQQ","n":"ProShares UltraPro QQQ","x":"NASDAQ","m":"ETF"},
    {"s":"SQQQ","n":"ProShares UltraPro Short QQQ","x":"NASDAQ","m":"ETF"},
    {"s":"UVXY","n":"ProShares Ultra VIX Short-Term Futures ETF","x":"CBOE","m":"ETF"},
    # ── 빠져 있던 ETF ──
    {"s":"SCHD","n":"Schwab U.S. Dividend Equity ETF","x":"NYSE ARCA","m":"ETF"},
    {"s":"JEPI","n":"JPMorgan Equity Premium Income ETF","x":"NYSE ARCA","m":"ETF"},
    {"s":"JEPQ","n":"JPMorgan Nasdaq Equity Premium Income ETF","x":"NASDAQ","m":"ETF"},
    {"s":"SMH","n":"VanEck Semiconductor ETF","x":"NASDAQ","m":"ETF"},
    {"s":"SOXL","n":"Direxion Daily Semiconductor Bull 3X","x":"NYSE ARCA","m":"ETF"},
    {"s":"IBIT","n":"iShares Bitcoin Trust ETF","x":"NASDAQ","m":"ETF"},
    {"s":"BND","n":"Vanguard Total Bond Market ETF","x":"NASDAQ","m":"ETF"},
    {"s":"IEF","n":"iShares 7-10 Year Treasury Bond ETF","x":"NYSE ARCA","m":"ETF"},
    {"s":"SHY","n":"iShares 1-3 Year Treasury Bond ETF","x":"NYSE ARCA","m":"ETF"},
    {"s":"VEA","n":"Vanguard FTSE Developed Markets ETF","x":"NYSE ARCA","m":"ETF"},
    {"s":"VWO","n":"Vanguard FTSE Emerging Markets ETF","x":"NYSE ARCA","m":"ETF"},
    {"s":"VIG","n":"Vanguard Dividend Appreciation ETF","x":"NYSE ARCA","m":"ETF"},
]

# ── 한국 종목 내장 DB (주요 종목 200개+) ────────────────────
KR_TICKERS_BUILTIN: list[dict] = [
    # ── KOSPI 대형주 ────────────────────────────────────────
    {"s":"005930.KS","n":"삼성전자","x":"KOSPI","m":"KR","c":"005930"},
    {"s":"000660.KS","n":"SK하이닉스","x":"KOSPI","m":"KR","c":"000660"},
    {"s":"035420.KS","n":"NAVER","x":"KOSPI","m":"KR","c":"035420"},
    {"s":"005380.KS","n":"현대차","x":"KOSPI","m":"KR","c":"005380"},
    {"s":"000270.KS","n":"기아","x":"KOSPI","m":"KR","c":"000270"},
    {"s":"051910.KS","n":"LG화학","x":"KOSPI","m":"KR","c":"051910"},
    {"s":"066570.KS","n":"LG전자","x":"KOSPI","m":"KR","c":"066570"},
    {"s":"055550.KS","n":"신한지주","x":"KOSPI","m":"KR","c":"055550"},
    {"s":"105560.KS","n":"KB금융","x":"KOSPI","m":"KR","c":"105560"},
    {"s":"096770.KS","n":"SK이노베이션","x":"KOSPI","m":"KR","c":"096770"},
    {"s":"034730.KS","n":"SK","x":"KOSPI","m":"KR","c":"034730"},
    {"s":"017670.KS","n":"SK텔레콤","x":"KOSPI","m":"KR","c":"017670"},
    {"s":"068270.KS","n":"셀트리온","x":"KOSPI","m":"KR","c":"068270"},
    {"s":"009150.KS","n":"삼성전기","x":"KOSPI","m":"KR","c":"009150"},
    {"s":"003550.KS","n":"LG","x":"KOSPI","m":"KR","c":"003550"},
    {"s":"028260.KS","n":"삼성물산","x":"KOSPI","m":"KR","c":"028260"},
    {"s":"018260.KS","n":"삼성SDS","x":"KOSPI","m":"KR","c":"018260"},
    {"s":"003490.KS","n":"대한항공","x":"KOSPI","m":"KR","c":"003490"},
    {"s":"015760.KS","n":"한국전력","x":"KOSPI","m":"KR","c":"015760"},
    {"s":"010130.KS","n":"고려아연","x":"KOSPI","m":"KR","c":"010130"},
    {"s":"012330.KS","n":"현대모비스","x":"KOSPI","m":"KR","c":"012330"},
    {"s":"032830.KS","n":"삼성생명","x":"KOSPI","m":"KR","c":"032830"},
    {"s":"004020.KS","n":"현대제철","x":"KOSPI","m":"KR","c":"004020"},
    {"s":"011200.KS","n":"HMM","x":"KOSPI","m":"KR","c":"011200"},
    {"s":"086790.KS","n":"하나금융지주","x":"KOSPI","m":"KR","c":"086790"},
    {"s":"033780.KS","n":"KT&G","x":"KOSPI","m":"KR","c":"033780"},
    {"s":"030200.KS","n":"KT","x":"KOSPI","m":"KR","c":"030200"},
    {"s":"009540.KS","n":"HD한국조선해양","x":"KOSPI","m":"KR","c":"009540"},
    {"s":"000720.KS","n":"현대건설","x":"KOSPI","m":"KR","c":"000720"},
    {"s":"010950.KS","n":"S-Oil","x":"KOSPI","m":"KR","c":"010950"},
    {"s":"005490.KS","n":"POSCO홀딩스","x":"KOSPI","m":"KR","c":"005490"},
    {"s":"003670.KS","n":"포스코퓨처엠","x":"KOSPI","m":"KR","c":"003670"},
    {"s":"207940.KS","n":"삼성바이오로직스","x":"KOSPI","m":"KR","c":"207940"},
    {"s":"006400.KS","n":"삼성SDI","x":"KOSPI","m":"KR","c":"006400"},
    {"s":"035720.KS","n":"카카오","x":"KOSPI","m":"KR","c":"035720"},
    {"s":"000100.KS","n":"유한양행","x":"KOSPI","m":"KR","c":"000100"},
    {"s":"090430.KS","n":"아모레퍼시픽","x":"KOSPI","m":"KR","c":"090430"},
    {"s":"004370.KS","n":"농심","x":"KOSPI","m":"KR","c":"004370"},
    {"s":"051900.KS","n":"LG생활건강","x":"KOSPI","m":"KR","c":"051900"},
    {"s":"000810.KS","n":"삼성화재","x":"KOSPI","m":"KR","c":"000810"},
    {"s":"032640.KS","n":"LG유플러스","x":"KOSPI","m":"KR","c":"032640"},
    {"s":"069960.KS","n":"현대백화점","x":"KOSPI","m":"KR","c":"069960"},
    {"s":"001040.KS","n":"CJ","x":"KOSPI","m":"KR","c":"001040"},
    {"s":"097950.KS","n":"CJ제일제당","x":"KOSPI","m":"KR","c":"097950"},
    {"s":"011170.KS","n":"롯데케미칼","x":"KOSPI","m":"KR","c":"011170"},
    {"s":"023530.KS","n":"롯데쇼핑","x":"KOSPI","m":"KR","c":"023530"},
    {"s":"010060.KS","n":"OCI홀딩스","x":"KOSPI","m":"KR","c":"010060"},
    {"s":"161390.KS","n":"한국타이어앤테크놀로지","x":"KOSPI","m":"KR","c":"161390"},
    {"s":"002380.KS","n":"KCC","x":"KOSPI","m":"KR","c":"002380"},
    {"s":"008770.KS","n":"호텔신라","x":"KOSPI","m":"KR","c":"008770"},
    {"s":"000150.KS","n":"두산","x":"KOSPI","m":"KR","c":"000150"},
    {"s":"042660.KS","n":"한화오션","x":"KOSPI","m":"KR","c":"042660"},
    {"s":"329180.KS","n":"현대중공업","x":"KOSPI","m":"KR","c":"329180"},
    {"s":"000020.KS","n":"동화약품","x":"KOSPI","m":"KR","c":"000020"},
    {"s":"139480.KS","n":"이마트","x":"KOSPI","m":"KR","c":"139480"},
    {"s":"004800.KS","n":"효성","x":"KOSPI","m":"KR","c":"004800"},
    {"s":"001300.KS","n":"이건산업","x":"KOSPI","m":"KR","c":"001300"},
    {"s":"316140.KS","n":"우리금융지주","x":"KOSPI","m":"KR","c":"316140"},
    {"s":"015020.KS","n":"이재명","x":"KOSPI","m":"KR","c":"015020"},
    {"s":"047050.KS","n":"포스코인터내셔널","x":"KOSPI","m":"KR","c":"047050"},
    {"s":"006800.KS","n":"미래에셋증권","x":"KOSPI","m":"KR","c":"006800"},
    {"s":"071050.KS","n":"한국금융지주","x":"KOSPI","m":"KR","c":"071050"},
    {"s":"003600.KS","n":"SK케미칼","x":"KOSPI","m":"KR","c":"003600"},
    {"s":"180640.KS","n":"한진칼","x":"KOSPI","m":"KR","c":"180640"},
    {"s":"001080.KS","n":"만호제강","x":"KOSPI","m":"KR","c":"001080"},
    {"s":"000080.KS","n":"하이트진로","x":"KOSPI","m":"KR","c":"000080"},
    {"s":"111770.KS","n":"영원무역","x":"KOSPI","m":"KR","c":"111770"},
    {"s":"026960.KS","n":"동서","x":"KOSPI","m":"KR","c":"026960"},
    {"s":"005830.KS","n":"DB손해보험","x":"KOSPI","m":"KR","c":"005830"},
    # ── KOSPI ETF ────────────────────────────────────────────
    {"s":"069500.KS","n":"KODEX 200","x":"KOSPI","m":"KR","c":"069500"},
    {"s":"114800.KS","n":"KODEX 인버스","x":"KOSPI","m":"KR","c":"114800"},
    {"s":"122630.KS","n":"KODEX 레버리지","x":"KOSPI","m":"KR","c":"122630"},
    {"s":"252670.KS","n":"KODEX 200선물인버스2X","x":"KOSPI","m":"KR","c":"252670"},
    {"s":"229200.KS","n":"KODEX 코스닥150","x":"KOSPI","m":"KR","c":"229200"},
    {"s":"233740.KS","n":"KODEX 코스닥150레버리지","x":"KOSPI","m":"KR","c":"233740"},
    {"s":"102110.KS","n":"TIGER 200","x":"KOSPI","m":"KR","c":"102110"},
    {"s":"148020.KS","n":"KOSEF 국고채10년","x":"KOSPI","m":"KR","c":"148020"},
    # ── KOSDAQ 주요 종목 ─────────────────────────────────────
    {"s":"035720.KQ","n":"카카오","x":"KOSDAQ","m":"KR","c":"035720"},
    {"s":"247540.KQ","n":"에코프로비엠","x":"KOSDAQ","m":"KR","c":"247540"},
    {"s":"086900.KQ","n":"메디톡스","x":"KOSDAQ","m":"KR","c":"086900"},
    {"s":"196170.KQ","n":"알테오젠","x":"KOSDAQ","m":"KR","c":"196170"},
    {"s":"112040.KQ","n":"위메이드","x":"KOSDAQ","m":"KR","c":"112040"},
    {"s":"041510.KQ","n":"에스엠","x":"KOSDAQ","m":"KR","c":"041510"},
    {"s":"293490.KQ","n":"카카오게임즈","x":"KOSDAQ","m":"KR","c":"293490"},
    {"s":"263750.KQ","n":"펄어비스","x":"KOSDAQ","m":"KR","c":"263750"},
    {"s":"058470.KQ","n":"리노공업","x":"KOSDAQ","m":"KR","c":"058470"},
    {"s":"036570.KQ","n":"NC소프트","x":"KOSDAQ","m":"KR","c":"036570"},
    {"s":"357780.KQ","n":"솔브레인","x":"KOSDAQ","m":"KR","c":"357780"},
    {"s":"039030.KQ","n":"이오테크닉스","x":"KOSDAQ","m":"KR","c":"039030"},
    {"s":"067160.KQ","n":"아프리카TV","x":"KOSDAQ","m":"KR","c":"067160"},
    {"s":"214150.KQ","n":"클래시스","x":"KOSDAQ","m":"KR","c":"214150"},
    {"s":"091990.KQ","n":"셀트리온헬스케어","x":"KOSDAQ","m":"KR","c":"091990"},
    {"s":"145020.KQ","n":"휴젤","x":"KOSDAQ","m":"KR","c":"145020"},
    {"s":"028300.KQ","n":"HLB","x":"KOSDAQ","m":"KR","c":"028300"},
    {"s":"054040.KQ","n":"한미반도체","x":"KOSDAQ","m":"KR","c":"054040"},
    {"s":"039200.KQ","n":"오스코텍","x":"KOSDAQ","m":"KR","c":"039200"},
    {"s":"000250.KQ","n":"삼천당제약","x":"KOSDAQ","m":"KR","c":"000250"},
    {"s":"078600.KQ","n":"대주전자재료","x":"KOSDAQ","m":"KR","c":"078600"},
    {"s":"064760.KQ","n":"티씨케이","x":"KOSDAQ","m":"KR","c":"064760"},
    {"s":"240810.KQ","n":"원익IPS","x":"KOSDAQ","m":"KR","c":"240810"},
    {"s":"131290.KQ","n":"티이엔에스","x":"KOSDAQ","m":"KR","c":"131290"},
    {"s":"041960.KQ","n":"코미팜","x":"KOSDAQ","m":"KR","c":"041960"},
    {"s":"060900.KQ","n":"인선이엔티","x":"KOSDAQ","m":"KR","c":"060900"},
    {"s":"950160.KQ","n":"코오롱티슈진","x":"KOSDAQ","m":"KR","c":"950160"},
    {"s":"218410.KQ","n":"RFHIC","x":"KOSDAQ","m":"KR","c":"218410"},
    {"s":"259960.KQ","n":"크래프톤","x":"KOSDAQ","m":"KR","c":"259960"},
    {"s":"122900.KQ","n":"와이지엔터테인먼트","x":"KOSDAQ","m":"KR","c":"122900"},
    {"s":"035900.KQ","n":"JYP Ent.","x":"KOSDAQ","m":"KR","c":"035900"},
    {"s":"016360.KQ","n":"삼성증권","x":"KOSDAQ","m":"KR","c":"016360"},
    {"s":"376300.KQ","n":"디어유","x":"KOSDAQ","m":"KR","c":"376300"},
    {"s":"039560.KQ","n":"다산네트웍스","x":"KOSDAQ","m":"KR","c":"039560"},
    {"s":"140410.KQ","n":"메지온","x":"KOSDAQ","m":"KR","c":"140410"},
    {"s":"357120.KQ","n":"코람코에너지리츠","x":"KOSDAQ","m":"KR","c":"357120"},
    {"s":"241560.KQ","n":"두산퓨얼셀","x":"KOSDAQ","m":"KR","c":"241560"},
    {"s":"069960.KQ","n":"현대백화점","x":"KOSDAQ","m":"KR","c":"069960"},
]

# ── 전체 DB ────────────────────────────────────────────────
_kr_db: list[dict] = []
_us_db: list[dict] = US_TICKERS.copy()
_kr_loaded = False
_lock = threading.Lock()

# FDR 가격 캐시 (종목코드 → 가격 정보)
_fdr_price_cache: dict = {}

# 종목 목록을 어디서 가져왔는가 — 관리자 화면에 그대로 보여준다.
# 예전에는 세 단계 폴백이 전부 조용히 실패해도 화면에는 '종목 목록'으로
# 똑같이 보였다. 실제로 프로덕션이 내장 115개로 돌고 있었는데, 관리자
# 화면에 건수가 찍히기 전까지 아무도 몰랐다.
_kr_source = "미로드"
_kr_loaded_at: float | None = None
# DB에 담긴 행의 가장 최근 갱신 시각 — 갱신이 필요한지 판단하는 데만 쓴다
_db_rows_at = None
# DB에 실제로 들어있는 행 수와 마지막 오류. 저장이 조용히 실패하면
# 재시작마다 다시 밖으로 나가게 되므로, 화면에서 바로 보여야 한다
_db_rows: int | None = None
_db_error: str | None = None

# DB에 담긴 목록이 이 시간보다 오래되면 외부에서 새로 받아 갱신한다
KR_TICKER_TTL_SEC = int(os.getenv("KR_TICKER_TTL_SEC", 12 * 3600))


def kr_status() -> dict:
    """지금 종목 목록이 어디서 온 것인지. 관리자 화면 전용."""
    with _lock:
        n = len(_kr_db)
        src, at = _kr_source, _kr_loaded_at
    return {
        "source": src,
        "count": n,
        "age_sec": None if at is None else round(time.time() - at),
        "builtin_count": len(KR_TICKERS_BUILTIN),
        # 내장 폴백으로 돌고 있다 = 115개 밖의 종목은 검색도 시세도 안 된다
        "degraded": src in ("내장", "미로드") or n <= len(KR_TICKERS_BUILTIN),
        "prices": len(_fdr_price_cache),
        "ttl_sec": KR_TICKER_TTL_SEC,
        # DB에 실제로 몇 건 들어갔는지. 프로덕션에서 목록은 2,873개로 받아왔는데
        # 관리자 화면의 테이블 목록에 kr_tickers 가 안 보여, 저장이 됐는지
        # 확인할 방법이 없었다. 이게 0이면 다음 재시작에도 또 밖으로 나간다
        "db_rows": _db_rows,
        "db_error": _db_error,
    }


def _is_stale() -> bool:
    """지금 들고 있는 목록이 갱신할 만큼 묵었는가.

    '언제 적용했는지'가 아니라 '데이터 자체가 언제 것인지'로 판단한다.
    서버가 방금 떴어도 DB 목록이 어제 것이면 묵은 것이다."""
    at = _db_rows_at
    if at is None:
        return True
    try:
        now = datetime.now(at.tzinfo) if at.tzinfo else datetime.now()
        return (now - at).total_seconds() > KR_TICKER_TTL_SEC
    except Exception:
        return True


def refresh_kr_tickers_if_stale() -> bool:
    """주기 작업이 부른다. 묵었을 때만 실제로 받아온다.

    예전에는 서버가 시작할 때 딱 한 번만 확인했다. 재시작이 잦은 환경에서는
    그래도 하루에 몇 번씩 갱신됐지만, 서버가 오래 떠 있으면 신규 상장이 안
    들어오고 상장폐지된 종목이 계속 남았다.

    확인 자체는 공짜다 — 시각만 비교하고 대부분 바로 돌아온다."""
    if not _kr_loaded:
        return False           # 첫 로드가 아직 안 끝났으면 건드리지 않는다
    if not _is_stale():
        return False
    log.info("종목 목록이 오래돼 주기 갱신을 시작합니다")
    return _load_kr_direct()


def _apply(rows: list[dict], prices: dict, source: str):
    """받아온 목록을 메모리에 반영하고 출처를 기록한다"""
    global _kr_db, _kr_loaded, _fdr_price_cache, _kr_source, _kr_loaded_at, _db_rows_at
    # 밖에서 새로 받아온 것이면 데이터 나이는 '지금'이다.
    # DB 에서 읽은 경우는 _load_kr_from_db 가 실제 행 시각으로 다시 덮는다
    _db_rows_at = datetime.now()
    with _lock:
        _kr_db = rows
        if prices:
            _fdr_price_cache = prices
        _kr_loaded = True
        _kr_source = source
        _kr_loaded_at = time.time()


# ── DB (PostgreSQL) ────────────────────────────────────────
def _load_kr_from_db() -> bool:
    """DB에 저장된 목록을 읽는다.

    이 경로에는 FinanceDataReader 도 pykrx 도 필요 없다. 평소 재시작은
    전부 여기서 끝나므로, 무거운 라이브러리를 아예 안 불러도 된다."""
    global _db_rows_at, _db_rows, _db_error
    try:
        from sqlalchemy import select
        from app.db.database import SessionLocal
        from app.models.stock import KrTicker

        with SessionLocal() as db:
            rows = db.execute(select(KrTicker)).scalars().all()
            _db_rows = len(rows)
            if not rows:
                return False
            listing, prices, newest = [], {}, None
            for r in rows:
                listing.append({"s": r.symbol, "n": r.name, "x": r.market, "m": "KR", "c": r.code})
                if r.price:
                    prices[r.symbol] = {
                        "symbol": r.symbol, "name": r.name, "price": r.price,
                        "change": r.change or 0, "change_rate": r.change_rate or 0,
                        "volume": int(r.volume or 0), "market_cap": int(r.market_cap or 0),
                        # 이게 빠져 있어서 재시작마다 시가총액 계산이 통째로
                        # 무너졌다 — 시총 = 현재가 × 상장주식수 다
                        "shares": int(r.shares or 0),
                        "currency": "KRW",
                        "high": r.high or 0, "low": r.low or 0, "open": r.open or 0,
                    }
                if r.updated_at and (newest is None or r.updated_at > newest):
                    newest = r.updated_at
        _apply(listing, prices, "DB")
        log.info(f"DB에서 국내 종목 {len(listing)}개 로드 (시세 {len(prices)}개)")
        health.record_ok("종목목록", detail=f"DB {len(listing)}개")
        _db_rows_at = newest
        _db_error = None
        return True
    except Exception as e:
        # 여기는 debug 로 두지 않는다 — 조용히 실패하던 게 문제의 근원이었다
        _db_error = f"읽기 실패: {type(e).__name__}: {e}"[:200]
        log.warning(f"DB 종목 목록 읽기 실패: {type(e).__name__}: {e}")
        return False


def _save_kr_to_db(rows: list[dict], prices: dict) -> bool:
    """받아온 목록을 DB에 써 둔다. 다음 재시작은 이걸 읽는다."""
    global _db_rows, _db_error
    if not rows:
        return False
    try:
        from app.db.database import SessionLocal
        from app.models.stock import KrTicker

        # 컬럼이 허용하는 글자 수에 맞춰 자른다.
        #
        # market 을 VARCHAR(10) 으로 잡았다가 'KOSDAQ GLOBAL'(13자) 하나 때문에
        # 2,873개 저장이 통째로 실패했다. 컬럼은 늘렸지만, 예상 못 한 값이 또
        # 와도 저장 전체가 무너지지는 않게 여기서 한 번 더 막는다. 길이는
        # 모델에서 읽으므로 컬럼을 바꾸면 자동으로 따라온다.
        _limit = {
            c.name: c.type.length
            for c in KrTicker.__table__.columns
            if getattr(c.type, "length", None)
        }

        def _fit(col: str, v):
            n = _limit.get(col)
            if n and isinstance(v, str) and len(v) > n:
                log.warning(f"kr_tickers.{col} 값이 {len(v)}자로 한도({n}자)를 넘어 잘랐습니다: {v!r}")
                return v[:n]
            return v

        with SessionLocal() as db:
            existing = {r.symbol: r for r in db.query(KrTicker).all()}
            seen = set()
            for it in rows:
                sym = it["s"]
                seen.add(sym)
                p = prices.get(sym) or {}
                vals = {
                    "code": _fit("code", it.get("c", "")),
                    "name": _fit("name", it["n"]),
                    "market": _fit("market", it.get("x", "KOSPI")),
                    "price": p.get("price"), "change": p.get("change"),
                    "change_rate": p.get("change_rate"), "volume": p.get("volume"),
                    "market_cap": p.get("market_cap"),
                    "shares": p.get("shares"),
                    "open": p.get("open"), "high": p.get("high"), "low": p.get("low"),
                }
                row = existing.get(sym)
                if row is None:
                    db.add(KrTicker(symbol=_fit("symbol", sym), **vals))
                else:
                    for k, v in vals.items():
                        setattr(row, k, v)
            # 상장폐지된 종목은 지운다
            for sym, row in existing.items():
                if sym not in seen:
                    db.delete(row)
            db.commit()
        _db_rows, _db_error = len(rows), None
        log.info(f"국내 종목 {len(rows)}개를 DB에 저장")
        return True
    except Exception as e:
        # 조용히 실패하면 재시작마다 다시 밖으로 나가고, 그때마다 실패할 수 있다
        _db_error = f"저장 실패: {type(e).__name__}: {e}"[:200]
        log.error(f"국내 종목 DB 저장 실패 — 다음 재시작에도 외부 조회가 필요합니다: "
                  f"{type(e).__name__}: {e}")
        return False


def _load_kr_from_fdr():
    """FinanceDataReader로 KRX 전체 상장 종목 로드 (가격 포함)"""
    global _kr_db, _kr_loaded, _fdr_price_cache
    try:
        import FinanceDataReader as fdr
        df = fdr.StockListing("KRX")
        if df is None or df.empty:
            return False
        results = []
        prices = {}
        for _, row in df.iterrows():
            code = str(row.get("Code", "")).zfill(6)
            name = str(row.get("Name", "")).strip()
            market = str(row.get("Market", "KOSPI")).strip()
            if not code or not name or len(code) != 6:
                continue
            suffix = ".KS" if market == "KOSPI" else ".KQ"
            sym = f"{code}{suffix}"
            results.append({"s": sym, "n": name, "x": market, "m": "KR", "c": code})
            # 가격 정보도 캐시
            close = row.get("Close", 0)
            if close and float(close) > 0:
                prices[sym] = {
                    "symbol": sym, "name": name, "price": float(close),
                    "change": float(row.get("Changes", 0) or 0),
                    "change_rate": float(row.get("ChagesRatio", 0) or 0),
                    "volume": int(row.get("Volume", 0) or 0),
                    "market_cap": int(row.get("Marcap", 0) or 0),
                    "currency": "KRW",
                    "high": float(row.get("High", 0) or 0),
                    "low":  float(row.get("Low", 0) or 0),
                    "open": float(row.get("Open", 0) or 0),
                }
        if results:
            _apply(results, prices, "FinanceDataReader")
            log.info(f"FDR 한국 종목 {len(results)}개 로드 완료 (가격 {len(prices)}개 캐시)")
            health.record_ok("종목목록", detail=f"FinanceDataReader {len(results)}개")
            _save_kr_to_db(results, prices)
            return True
        log.warning("FDR 응답에서 쓸 수 있는 종목이 0개")
    except ModuleNotFoundError:
        # 이게 프로덕션에서 실제로 벌어진 일이다. requirements.txt 에
        # finance-datareader 를 안 넣어서 1순위가 항상 여기서 죽었고,
        # log.debug 였던 탓에 로그에도 안 남았다
        log.warning("FinanceDataReader 가 설치되지 않았습니다 — requirements.txt 확인 필요")
        health.record_fail("종목목록", "FinanceDataReader 미설치")
    except Exception as e:
        log.warning(f"FDR 종목 목록 실패: {type(e).__name__}: {e}")
        health.record_fail("종목목록", f"FDR {type(e).__name__}")
    return False


def _load_kr_direct() -> bool:
    """KRX 에서 직접 받아온다 — 라이브러리 없이 httpx 요청 두 번.

    이게 1순위인 이유: 메모리를 0MB 쓴다. FinanceDataReader 는 같은 일을
    하면서 약 120MB를 영구히 점유했다(파이썬은 올린 모듈을 못 내려놓는다)."""
    try:
        from app.services.listings import krx_listing
        listing, prices, 출처 = krx_listing.fetch_listing()
        if listing:
            _apply(listing, prices, 출처)
            health.record_ok("종목목록", detail=f"{출처} {len(listing)}개")
            _save_kr_to_db(listing, prices)
            return True
    except Exception as e:
        log.warning(f"KRX 직접 조회 실패: {type(e).__name__}: {e}")
        health.record_fail("종목목록", f"KRX 직접 {type(e).__name__}")
    return False


def _refresh_kr_outside() -> bool:
    """밖에서 새 목록을 받아온다. 가벼운 순서대로 시도한다.

    KRX 직접(0MB) → pykrx(3.7MB) → FinanceDataReader(약 120MB).
    FDR 이 마지막인 이유는 무게 때문이다. 그래도 남겨둔 이유는, 앞의 둘이
    모두 막혔을 때 종목이 115개로 떨어지는 것보다는 낫기 때문이다.
    설치만 되어 있고 import 하지 않으면 메모리는 0MB 다."""
    if _load_kr_direct():
        return True
    log.warning("KRX 직접 조회가 안 돼 pykrx 로 넘어갑니다")
    if _load_kr_from_pykrx_only():
        return True
    log.warning("pykrx 도 안 돼 FinanceDataReader 로 넘어갑니다 (메모리 약 120MB 사용)")
    return _load_kr_from_fdr()


def _load_kr_from_pykrx():
    """DB → KRX 직접 → pykrx → FinanceDataReader → 내장 목록 순으로 시도한다.

    DB를 맨 앞에 둔 이유: 평소 재시작에서 외부 호출도, 무거운 라이브러리도
    필요 없게 만들려는 것이다. DB가 비었거나 오래됐을 때만 밖으로 나간다."""
    global _kr_db, _kr_loaded, _kr_source, _kr_loaded_at

    # 0순위: DB. 신선하면 여기서 끝 — 외부 호출도 라이브러리도 없다
    if _load_kr_from_db():
        if not _is_stale():
            return
        log.info("DB 종목 목록이 오래됐습니다 — 갱신 시도")
        # 갱신은 가벼운 경로만 쓴다. 지난 목록이 이미 있으므로, 굳이
        # 120MB를 써 가며 최신으로 맞출 이유가 없다
        if not _load_kr_direct():
            log.info("갱신 실패 — DB에서 읽은 지난 목록을 그대로 씁니다")
        return

    # 1순위부터: 밖에서 받아온다
    if _refresh_kr_outside():
        return

    # 마지막: 내장 목록. 여기까지 왔다는 것은 115개로 서비스한다는 뜻이다
    _fall_back_to_builtin()


def _load_kr_from_pykrx_only() -> bool:
    """pykrx 로 목록을 받는다. 종목당 이름 조회를 한 번씩 하므로 느리다.

    matplotlib 없이 불러온다 (pykrx_light 참고: 약 120MB 차이). 시세는 주지
    않으므로 목록만 채워진다."""
    try:
        from app.core import pykrx_light
        stock = pykrx_light.stock()
        ymd = (datetime.now() - timedelta(days=1)).strftime("%Y%m%d")
        results = []
        for market in ["KOSPI", "KOSDAQ"]:
            try:
                tickers = stock.get_market_ticker_list(ymd, market=market)
                for ticker in (tickers or []):
                    try:
                        name = stock.get_market_ticker_name(ticker)
                        if name:
                            suffix = ".KS" if market == "KOSPI" else ".KQ"
                            results.append({"s": f"{ticker}{suffix}", "n": name,
                                            "x": market, "m": "KR", "c": ticker})
                    except Exception:
                        continue
            except Exception as e:
                log.warning(f"pykrx {market} 종목 목록 실패: {type(e).__name__}: {e}")
        if results:
            _apply(results, {}, "pykrx")
            log.info(f"pykrx 한국 종목 {len(results)}개 로드 완료")
            health.record_ok("종목목록", detail=f"pykrx {len(results)}개")
            _save_kr_to_db(results, {})
            return True
        log.warning("pykrx 에서 받은 종목이 0개")
    except Exception as e:
        log.warning(f"pykrx 종목 목록 실패: {type(e).__name__}: {e}")
    return False


def _fall_back_to_builtin():
    """어디서도 목록을 못 받았을 때. 115개로 서비스한다는 뜻이고, 그 밖의
    종목은 검색도 시세 조회도 되지 않는다. 조용히 넘기면 안 된다."""
    log.error(
        f"국내 종목 목록을 어디서도 받지 못해 내장 {len(KR_TICKERS_BUILTIN)}개로 동작합니다 "
        "— 그 밖의 종목은 검색·시세 조회가 되지 않습니다"
    )
    health.record_fail("종목목록", f"내장 {len(KR_TICKERS_BUILTIN)}개로 축소 동작")
    _apply(KR_TICKERS_BUILTIN.copy(), {}, "내장")


def get_fdr_price(symbol: str) -> dict | None:
    """FDR 캐시에서 한국 종목 가격 조회"""
    return _fdr_price_cache.get(symbol)


def ensure_kr_loaded():
    global _kr_loaded
    if not _kr_loaded:
        _load_kr_from_pykrx()


def get_kr_db() -> list[dict]:
    ensure_kr_loaded()
    return _kr_db or KR_TICKERS_BUILTIN


def get_us_db() -> list[dict]:
    return _us_db


# ── 미국 종목 목록 ─────────────────────────────────────────
# 국내와 같은 순서다. DB → NASDAQ Trader → 내장 128개.
#
# 내장 128개로 도는 상태가 오래 갔다. 검색이 안 되는데 화면에는 아무 표시가
# 없어서, '미국 모든 종목이 조회 가능하면 좋겠어' 라는 말을 듣고서야 알았다.
# 그래서 국내와 마찬가지로 출처와 건수를 관리자 화면에 그대로 내보낸다.
_us_source = "내장"
_us_loaded_at: float | None = None
_us_db_rows: int | None = None
_us_error: str | None = None
_us_rows_at: datetime | None = None

US_TICKER_TTL_SEC = int(os.getenv("US_TICKER_TTL_SEC", 24 * 3600))


def us_status() -> dict:
    """지금 미국 종목 목록이 어디서 온 것인지. 관리자 화면 전용."""
    with _lock:
        n = len(_us_db)
    return {
        "source": _us_source,
        "count": n,
        "etf_count": sum(1 for t in _us_db if t.get("m") == "ETF"),
        "age_sec": None if _us_loaded_at is None else round(time.time() - _us_loaded_at),
        "builtin_count": len(US_TICKERS),
        # 내장 목록으로 돌고 있다 = 128개 밖의 미국 종목은 검색이 안 된다
        "degraded": _us_source == "내장" or n <= len(US_TICKERS),
        "db_rows": _us_db_rows,
        "db_error": _us_error,
        "ttl_sec": US_TICKER_TTL_SEC,
    }


def _us_is_stale() -> bool:
    at = _us_rows_at
    if at is None:
        return True
    try:
        now = datetime.now(at.tzinfo) if at.tzinfo else datetime.now()
        return (now - at).total_seconds() > US_TICKER_TTL_SEC
    except Exception:
        return True


def _apply_us(rows: list[dict], source: str) -> None:
    global _us_db, _us_source, _us_loaded_at, _us_rows_at
    # 내장 목록을 앞에 둔다. 한국어 별칭(KO_NAME_MAP)이 붙은 주요 종목이라
    # 검색에서 먼저 걸려야 하고, NASDAQ Trader 에 없는 것(SPCX 등)도 있다.
    본것 = {r["s"] for r in US_TICKERS}
    합친것 = US_TICKERS + [r for r in rows if r["s"] not in 본것]
    with _lock:
        _us_db = 합친것
        _us_source = source
        _us_loaded_at = time.time()
    _us_rows_at = datetime.now()


def _load_us_from_db() -> bool:
    """DB에 저장된 미국 목록을 읽는다. 평소 재시작은 여기서 끝난다."""
    global _us_db_rows, _us_error, _us_rows_at
    try:
        from sqlalchemy import select
        from app.db.database import SessionLocal
        from app.models.stock import UsTicker

        with SessionLocal() as db:
            rows = db.execute(select(UsTicker)).scalars().all()
            _us_db_rows = len(rows)
            if not rows:
                return False
            listing, newest = [], None
            for r in rows:
                listing.append({"s": r.symbol, "n": r.name, "x": r.exchange, "m": r.market})
                if r.updated_at and (newest is None or r.updated_at > newest):
                    newest = r.updated_at
        _apply_us(listing, f"DB {len(listing)}개")
        _us_rows_at = newest          # 데이터 자체가 언제 것인지로 묵음을 판단한다
        _us_error = None
        return True
    except Exception as e:
        _us_error = f"읽기 실패: {type(e).__name__}: {e}"[:200]
        log.warning(f"미국 종목 DB 읽기 실패: {type(e).__name__}: {e}")
        return False


def _save_us_to_db(rows: list[dict]) -> bool:
    """받아온 목록을 DB에 써 둔다. 다음 재시작은 이걸 읽는다."""
    global _us_db_rows, _us_error
    if not rows:
        return False
    try:
        from app.db.database import SessionLocal
        from app.models.stock import UsTicker

        # 국내에서 'KOSDAQ GLOBAL'(13자) 하나가 2,873개 저장을 통째로
        # 무너뜨린 적이 있다. 길이는 모델에서 읽으므로 컬럼을 바꾸면 따라온다.
        _limit = {c.name: c.type.length for c in UsTicker.__table__.columns
                  if getattr(c.type, "length", None)}

        def _fit(col: str, v):
            n = _limit.get(col)
            if n and isinstance(v, str) and len(v) > n:
                return v[:n]
            return v

        with SessionLocal() as db:
            existing = {r.symbol: r for r in db.query(UsTicker).all()}
            seen = set()
            for it in rows:
                sym = _fit("symbol", it["s"])
                seen.add(sym)
                vals = {"name": _fit("name", it["n"]),
                        "exchange": _fit("exchange", it.get("x", "")),
                        "market": _fit("market", it.get("m", "US"))}
                row = existing.get(sym)
                if row is None:
                    db.add(UsTicker(symbol=sym, **vals))
                else:
                    for k, v in vals.items():
                        setattr(row, k, v)
            # 상장폐지된 종목은 지운다
            for sym, row in existing.items():
                if sym not in seen:
                    db.delete(row)
            db.commit()
        _us_db_rows, _us_error = len(rows), None
        log.info(f"미국 종목 {len(rows)}개를 DB에 저장")
        return True
    except Exception as e:
        _us_error = f"저장 실패: {type(e).__name__}: {e}"[:200]
        log.error(f"미국 종목 DB 저장 실패 — 다음 재시작에도 외부 조회가 필요합니다: "
                  f"{type(e).__name__}: {e}")
        return False


def _refresh_us_outside() -> bool:
    """밖에서 새 목록을 받아온다.

    빈손으로 돌아오면 아무것도 하지 않는다 — 지난 목록이 그대로 남는 게
    128개로 떨어지는 것보다 낫다."""
    global _us_error
    try:
        from app.services.listings import us_listing
        rows, 출처 = us_listing.fetch_listing()
        if not rows:
            log.warning(f"미국 종목 목록을 받지 못했습니다 ({출처}) — 지난 목록을 유지합니다")
            health.record_fail("미국종목목록", 출처)
            return False
        _apply_us(rows, 출처)
        health.record_ok("미국종목목록", detail=f"{len(rows)}개")
        _save_us_to_db(rows)
        return True
    except Exception as e:
        log.warning(f"미국 종목 목록 갱신 실패: {type(e).__name__}: {e}")
        health.record_fail("미국종목목록", f"{type(e).__name__}")
        return False


def load_us_tickers() -> None:
    """서버 시작 때 한 번. DB가 신선하면 외부 호출 없이 끝난다."""
    if _load_us_from_db() and not _us_is_stale():
        return
    _refresh_us_outside()


def refresh_us_tickers_if_stale() -> bool:
    """주기 작업이 부른다. 묵었을 때만 실제로 받아온다.

    확인 자체는 공짜다 — 시각만 비교하고 대부분 바로 돌아온다."""
    if not _us_is_stale():
        return False
    log.info("미국 종목 목록이 오래돼 주기 갱신을 시작합니다")
    return _refresh_us_outside()


# ── 검색 함수 ──────────────────────────────────────────────
def search_stocks(query: str, market_filter: str = "ALL") -> list[dict]:  # noqa: C901
    """
    전체 종목 검색
    market_filter: ALL, KR, US, ETF
    """
    q_up  = query.strip().upper()
    q_low = query.strip().lower()

    seen, results = set(), []

    def add(item: dict):
        sym = item["s"]
        if sym not in seen:
            seen.add(sym)
            # 미국·ETF 는 한글 이름(별칭 → 네이버)을 이름으로, 영문은 name_en 으로 — 예전엔 한글로 찾아도 영문만 보였다
            한글 = item.get("ko_name") if item["m"] in ("US", "ETF") else None
            results.append({
                "symbol":   sym,
                "name":     한글 or item["n"],
                # 예비 목록(GitHub 거울)은 이름 자리에 티커만 있다 — 그건 영문 이름이 아니다
                "name_en":  item["n"] if 한글 and item["n"] not in (한글, sym) else None,
                "market":   item["m"],
                "exchange": item["x"],
                "type":     "ETF" if item["m"] == "ETF" else "EQUITY",
                "code":     item.get("c", ""),
            })

    # 한국 DB 검색
    if market_filter in ("ALL", "KR"):
        kr_db = get_kr_db()
        # 6자리 숫자 입력 → 코드 직접 매칭
        if q_up.isdigit() and len(q_up) == 6:
            for item in kr_db:
                if item.get("c") == q_up or item["s"].startswith(q_up):
                    add(item)
        # 심볼/이름 검색
        for item in kr_db:
            if q_up in item["s"].upper() or q_low in item["n"].lower():
                add(item)
            if len(results) >= 30:
                break

    # 미국/ETF DB 검색 (심볼, 영문명, 한국어명)
    if market_filter in ("ALL", "US", "ETF"):
        for item in _us_등수매기기(q_up, q_low, market_filter):
            add(item)

    return results[:20]


# '어딘가 들어 있기만 한' 매치는 이만큼만 담는다. 'A' 한 글자에 6천 건이
# 걸리는데, 그걸 다 모아서 정렬하는 비용이 훑는 비용보다 크다. 어차피
# 20개만 돌려주므로 이 정도면 남는다.
_US_느슨한매치_상한 = 60


def _us_등수매기기(q_up: str, q_low: str, market_filter: str) -> list[dict]:
    """미국 종목을 '얼마나 잘 맞았는지' 순으로 돌려준다.

    목록이 128개일 때는 순서가 상관없었다. 훑다가 걸리는 대로 담아도
    사람이 아는 종목뿐이었기 때문이다. 9천 개가 되면 얘기가 달라진다 —
    'A' 를 치면 알파벳 앞쪽 아무거나 스무 개가 나오고, 정작 애플은 없다.

    등수는 낮을수록 먼저다.
      0 심볼이 정확히 같음        AAPL → AAPL
      1 한국어 별칭이 앞부터 맞음  애플 → AAPL
      2 심볼이 앞부터 맞음        AAP → AAPL
      3 이름이 앞부터 맞음        Apple → AAPL
      4 그밖에 어딘가 들어 있음
    같은 등수 안에서는 내장 목록(한국어 별칭이 붙은 주요 종목)이 먼저,
    그다음은 심볼이 짧은 것이 먼저다. 'BRK' 를 치면 BRK-B 를 찾는
    것이지 BRKHU·BRKRP 를 찾는 게 아닌데, 담긴 순서만으로 줄을 세우면
    파일에 먼저 나온 잡다한 쪽이 위를 차지한다.

    잘 맞은 것(0~3등)은 도중에 끊지 않고 끝까지 훑는다. 매치 개수로 끊으면
    'AB' 같은 짧은 입력에서 느슨한 매치 수백 건에 밀려, 정작 심볼이 정확히
    'AB' 인 종목이 목록 뒤에 있다는 이유로 빠진다. 9천 개를 다 훑어도
    3~6ms 라 끊을 이유가 없다."""
    if not q_up:
        return []
    잘맞은것: list[tuple[tuple, dict]] = []
    느슨한것: list[tuple[tuple, dict]] = []
    내장수 = len(US_TICKERS)
    _ko_불러오기()
    한글표 = _ko_검색            # 별칭 + 네이버 이름(소문자·띄어쓰기 뺀 것) — '크래프트하인즈' 도 '크래프트 하인즈' 에 맞는다
    q_ko = q_low.replace(" ", "")
    for 순번, item in enumerate(_us_db):
        m = item["m"]
        if m == "ETF" and market_filter not in ("ALL", "ETF"):
            continue
        if m == "US" and market_filter == "ETF":
            continue
        sym = item["s"]
        이름 = item["n"].lower()
        ko_names = 한글표.get(sym, ())

        if sym == q_up:
            등수 = 0
        elif q_ko and any(ko.startswith(q_ko) for ko in ko_names):
            등수 = 1
        elif sym.startswith(q_up):
            등수 = 2
        elif 이름.startswith(q_low):
            등수 = 3
        elif q_up in sym or q_low in 이름 or (q_ko and any(q_ko in ko for ko in ko_names)):
            등수 = 4
        else:
            continue

        한글 = ko_name(sym)
        if 한글:
            item = {**item, "ko_name": 한글}
        줄세우기 = (등수, 0 if 순번 < 내장수 else 1, len(sym), 순번)
        if 등수 < 4:
            잘맞은것.append((줄세우기, item))
        elif len(느슨한것) < _US_느슨한매치_상한:
            느슨한것.append((줄세우기, item))

    잘맞은것.sort(key=lambda t: t[0])
    느슨한것.sort(key=lambda t: t[0])
    return [t[1] for t in 잘맞은것 + 느슨한것]


# 서버 시작 시 백그라운드로 종목 목록 로드
def init_ticker_db():
    def _둘다():
        _load_kr_from_pykrx()
        # 미국은 국내 뒤에 한다. 같이 하면 재시작 직후 CPU 0.15개를 둘이
        # 나눠 쓰면서 첫 요청이 다 느려진다. 미국 쪽은 대부분 DB 읽기 한 번이다.
        try:
            load_us_tickers()
        except Exception as e:
            log.warning(f"미국 종목 목록 로드 실패: {type(e).__name__}: {e}")

    t = threading.Thread(target=_둘다, daemon=True)
    t.start()
    log.info("종목 DB 백그라운드 로드 시작")


# ── 상장 목록에 있는 종목인가 ─────────────────────────────────
# 종목 라우트는 형식(_SYMBOL_PATTERN)만 맞으면 무엇이든 받는다. 그래서 '000001'·'ZZZZQ' 같은 가짜 종목을 줄줄이
# 물으면, 요청마다 바깥(DART·FMP·야후)에 나갔다 — 국내 재무 미스 한 번이 DART 최대 22번, 해외는 FMP 4번(무료 하루
# 250회)이다(점검). 실시간 시세 구독도 가짜 종목으로 '보고 있는 종목' 상위를 채울 수 있었다.
#
# 그래서 바깥에 묻기 전에 상장 목록을 본다. 다만 **모르면 막지 않는다** — 목록이 덜 찼거나(서버가 막 떠 내장
# 115·128개로 돈다) ETF(국내 ETF 는 종목 목록에 없고 스크리닝의 ETF 목록에 있다)면 None 을 돌려준다. 있는 종목을
# 막는 것이 가짜 종목을 한 번 더 묻는 것보다 나쁘다.

#: 상장 목록으로 걸러도 되나 — 시험은 가짜 종목(ZZZZ·QZB…)을 쓰므로 conftest 가 끈다(이 확인을 보는 시험만 켠다)
상장_확인 = True
#: 목록이 이만큼은 차 있어야 '없다' 를 믿는다. 국내 상장사는 2,800곳 남짓·미국은 6,700곳 남짓이고, 내장 목록은
#  115·128곳이다 — 그 사이 어딘가에 두면 '다 받았다' 와 '내장으로 돈다' 가 갈린다
국내_믿을수 = 1000
미국_믿을수 = 2000

_기호모음: dict[str, tuple[int, int, frozenset]] = {}


def _모음(이름: str, 목록: list, 꺼내기) -> frozenset:
    """목록을 집합으로 — 목록이 바뀌었을 때(갱신은 새 목록으로 갈아 끼운다)만 다시 짓는다"""
    있던 = _기호모음.get(이름)
    if 있던 and 있던[0] == id(목록) and 있던[1] == len(목록):
        return 있던[2]
    모음 = frozenset(k for k in (꺼내기(x) for x in 목록) if k)
    _기호모음[이름] = (id(목록), len(목록), 모음)
    return 모음


def _국내코드(item: dict) -> str:
    return str(item.get("c") or str(item.get("s") or "").split(".")[0]).strip().upper()


def 상장됐나(symbol: str, market: str) -> "bool | None":
    """그 종목이 상장 목록에 있나 — True(있다) · False(없다) · None(모른다: 확인을 껐거나 목록이 덜 찼거나 ETF).

    목록을 새로 받지 않는다(이미 들고 있는 것만 본다) — 요청 안에서 부르는 자리라 느려지면 안 된다."""
    if not 상장_확인:
        return None
    s = str(symbol or "").strip().upper()
    if not s:
        return False
    if market == "KR":
        목록 = _kr_db
        if len(목록) < 국내_믿을수:
            return None
        코드 = s.split(".")[0]
        if 코드 in _모음("KR", 목록, _국내코드):
            return True
        # 국내 ETF 는 종목 목록에 없다(스크리닝의 ETF 목록에 있다). KR 로 열어도 막지 않는다. 그 목록을 아직 못
        # 받았으면(막 뜬 서버) 모르는 것이다 — 예전엔 '없다' 고 해, 다시 뜬 직후 연 국내 ETF 는 실시간 시세를 못 받았다
        try:
            from app.core.cache import cache
            국내ETF = cache.get_stale("screen:kr_etf")
            if not 국내ETF or 코드 in 국내ETF:
                return None
        except Exception:
            return None
        return False
    if market == "US":
        목록 = _us_db
        if len(목록) < 미국_믿을수:
            return None
        모음 = _모음("US", 목록, lambda x: str(x.get("s") or "").strip().upper())
        # 클래스주는 BRK-B(야후 꼴·목록 꼴)와 BRK.B(거래소 꼴)로 둘 다 들어온다
        return s in 모음 or s.replace(".", "-") in 모음 or s.replace("-", ".") in 모음
    return None     # ETF 등 — 국내·미국 ETF 가 섞여 있어 이 목록으로는 가리지 않는다
