from __future__ import annotations

import logging
import math
import os
import threading
import time
import warnings
from urllib.parse import urlparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Optional
from app.core.cache import cache
from app.core.utils import safe_float as _safe
from app.core.느린모듈 import pd, yf
from app.core.cpu import 낮은_우선순위
from app.core.겹침 import 한번만_스레드
from app.services.market.야후열쇠 import 되는중인가 as 요약_되는중인가, 야후열쇠_걸기

log = logging.getLogger(__name__)


# ── 야후 요청마다 시한 ─────────────────────────────────────────
# yfinance 는 요청마다 timeout 을 넘기긴 하는데 기본이 30초다(재무제표·info 따위). 야후가 답을 미루면 스레드
# 하나가 그만큼 묶이고, 종목 상세가 야후에 대여섯 가지를 한꺼번에 묻는 화면이라 풀이 금방 찬다. 요청 하나가
# 이 시한을 못 넘게 세션에 건다(이미 더 짧게 부른 것은 그대로). 환경변수 YF_REQUEST_TIMEOUT(초)으로 바꾼다.
YF_요청시한 = float(os.getenv("YF_REQUEST_TIMEOUT", 10))


def _시한_줄이기(t):
    if t is None:
        return YF_요청시한
    if isinstance(t, (int, float)):
        return min(float(t), YF_요청시한)
    if isinstance(t, tuple):
        return tuple(_시한_줄이기(x) for x in t)
    return t


def _세션에_시한(세션) -> None:
    """세션의 요청마다 시한을 건다(한 세션에 한 번만). get·post 도 안에서 request 를 부른다"""
    if 세션 is None or getattr(세션, "_시한걸림", False):
        return
    원래 = 세션.request

    def 시한있는_요청(*a, **kw):
        kw["timeout"] = _시한_줄이기(kw.get("timeout"))
        return 원래(*a, **kw)

    세션.request = 시한있는_요청
    세션._시한걸림 = True


def 야후세션_시한_걸기() -> bool:
    """yfinance 가 같이 쓰는 세션(YfData — 하나뿐이다)의 요청마다 시한을 건다. 걸었으면 True.

    세션을 한 번 갈아 끼우는 것으로는 모자란다 — yf.download 는 부를 때마다 새 세션을 지어 YfData 에 끼운다
    (market_extras 가 부른다). 그러면 그때부터 시한 없는 세션으로 돌았다(전체 시험이 잡았다). 그래서 세션을
    정하는 자리(YfData._set_session)에 걸어, 나중에 끼우는 세션에도 시한이 붙게 한다."""
    try:
        from yfinance.data import YfData
        정하기 = YfData._set_session
        if not getattr(정하기, "_시한걸기", False):
            def 시한걸어_정하기(self, session):
                _세션에_시한(session)
                return 정하기(self, session)
            시한걸어_정하기._시한걸기 = True
            YfData._set_session = 시한걸어_정하기
        _세션에_시한(getattr(YfData(), "_session", None))    # 이미 지어 둔 세션에도
        return True
    except Exception as e:                     # yfinance 속이 바뀌면 시한 없이(예전처럼) 돈다
        log.warning("야후 요청 시한을 못 걸었다: %s", type(e).__name__)
        return False


def 야후저장소_준비() -> bool:
    """yfinance 가 시간대·쿠키를 담아 두는 작은 DB(~/.cache/py-yfinance)를 한 스레드에서 먼저 연다. 열었으면 True.

    yfinance 는 처음 쓰는 순간에 그 폴더를 만드는데 '없나 보고, 없으면 만든다' 가 두 걸음이다. 새로 뜬 서버(디스크가 비어
    있다)에서 여러 스레드가 한꺼번에 처음 쓰면, 늦은 쪽이 '이미 있다' 는 오류를 받고 그 저장소를 **꺼질 때까지** 안 쓴다 —
    뜰 때마다 제비뽑기였다(실측 12번 중 쿠키 8번, 시간대 11번 꺼짐). 쿠키 저장소가 꺼지면 야후 요청마다 쿠키를 새로 받고,
    그 일을 자물쇠를 쥔 채 해서 함께 보낸 요청이 한 줄로 선다. 시간대 저장소가 꺼지면 일봉을 받을 때마다 시간대를 한 번
    더 묻는다."""
    try:
        from yfinance import cache as 저장소
        for 이름 in ("_TzDBManager", "_CookieDBManager", "_ISINDBManager"):
            if 관리 := getattr(저장소, 이름, None):
                os.makedirs(관리.get_location(), exist_ok=True)
        저장소.get_tz_cache().initialise()
        저장소.get_cookie_cache().initialise()
        return True
    except Exception as e:                     # 못 열면 예전처럼 yfinance 가 알아서 한다
        log.warning("야후 저장소를 미리 못 열었다: %s", type(e).__name__)
        return False


def 야후세션():
    """yfinance 가 지금 쓰는 세션 — yf.download(session=…) 에 넘긴다. 못 얻으면 None(그러면 yfinance 가 새로 짓는다).

    yf.download 는 안 넘기면 부를 때마다 새 세션을 지어 모두가 같이 쓰는 자리에 끼운다. 새 세션에는 쿠키도, 열어 둔 연결도
    없어서 그다음 야후 요청들이 401 을 받고 쿠키와 열쇠(crumb)를 처음부터 다시 받았다 — 금리·환율을 갱신할 때마다."""
    try:
        return getattr(yf.data.YfData(), "_session", None)
    except Exception:
        return None


# yfinance 는 처음 쓸 때 읽는다(core/느린모듈) — 읽은 바로 뒤, 누가 쓰기 전에 시한을 걸고 저장소를 열고 열쇠를 아끼게 한다
yf.읽은뒤(야후세션_시한_걸기)
yf.읽은뒤(야후저장소_준비)
yf.읽은뒤(야후열쇠_걸기)

# 일봉은 history(raise_errors=True) 로 받는다(아래 _야후일봉). yfinance 는 이 인자 대신 전역 설정
# (yf.config.debug.hide_exceptions)을 끄라고 경고하지만, 전역을 끄면 앱의 다른 야후 호출이 모두 예외를 던지게 된다.
# 이 호출만 바꾸고 그 경고는 숨긴다. 인자가 없어지면 tests/test_기술적예측.py 가 알린다
warnings.filterwarnings("ignore", message="'raise_errors' deprecated", category=DeprecationWarning)


def _야후일봉(symbol: str, **받을것) -> "pd.DataFrame | None":
    """야후 일봉 표 — 없는 종목(야후가 '자료 없음' 이라 답했다)은 None, 받다가 실패(네트워크·야후 장애)는 예외 그대로.

    yfinance 는 기본으로 둘 다 빈 표를 주고 로그만 남긴다. 그러면 부른 쪽이 둘을 가르지 못한다 — 주가예측이 없는
    종목에 '잠시 뒤 다시 해 주세요' 라고 하거나, 거꾸로 잠깐의 실패를 '없는 종목' 이라며 다시 시도를 내밀지 않는다"""
    try:
        return yf.Ticker(symbol).history(**받을것, raise_errors=True)
    except yf.exceptions.YFTickerMissingError:            # 자료 없음(YFPricesMissingError) · 시간대 없음(YFTzMissingError)
        return None

PRICE_TTL  = 120     # 현재가 캐시 120초 (30→120: 외부 API 호출 빈도 75% 감소)
INDEX_TTL  = 60      # 지수 캐시 60초
OHLCV_TTL  = 21600   # OHLCV 캐시 6시간 (일봉 이상은 당일 변경 없음)
분봉_TTL   = 60      # 분봉은 장중에 1분마다 새 봉이 선다
FUND_TTL   = 86400   # 재무지표 캐시 24시간

# yfinance GICS 섹터 한국어 번역
_SECTOR_KO: dict[str, str] = {
    "Technology": "기술",
    "Healthcare": "헬스케어",
    "Financial Services": "금융서비스",
    "Financials": "금융",
    "Consumer Cyclical": "경기소비재",
    "Consumer Defensive": "필수소비재",
    "Industrials": "산업재",
    "Communication Services": "통신서비스",
    "Energy": "에너지",
    "Basic Materials": "소재",
    "Real Estate": "부동산",
    "Utilities": "유틸리티",
    "Services": "서비스",
    "Manufacturing": "제조",
}

_INDUSTRY_KO: dict[str, str] = {
    "Semiconductors": "반도체",
    "Consumer Electronics": "소비자 가전",
    "Electronic Components": "전자부품",
    "Specialty Chemicals": "특수화학",
    "Auto Manufacturers": "자동차 제조",
    "Auto Parts": "자동차 부품",
    "Banks—Regional": "지방은행",
    "Banks—Diversified": "종합은행",
    "Insurance—Life": "생명보험",
    "Insurance—Property & Casualty": "손해보험",
    "Software—Application": "소프트웨어",
    "Software—Infrastructure": "인프라 소프트웨어",
    "Internet Content & Information": "인터넷 컨텐츠",
    "Telecom Services": "통신서비스",
    "Steel": "철강",
    "Oil & Gas Refining & Marketing": "정유",
    "Biotechnology": "바이오테크",
    "Drug Manufacturers—General": "제약",
    "Aerospace & Defense": "항공우주·방산",
    "Industrial Conglomerates": "복합기업",
    "Shipping & Logistics": "물류·해운",
    "Department Stores": "백화점",
    "Discount Stores": "할인마트",
    "Entertainment": "엔터테인먼트",
    "Publishing": "출판·미디어",
    "Construction": "건설",
    "Real Estate—Diversified": "복합부동산",
    "Utilities—Regulated Electric": "전력",
    "Solar": "태양광",
    "Medical Devices": "의료기기",
    "Diagnostics & Research": "진단·연구",
}


def _clean(d: dict) -> dict:
    return {k: _safe(v) if isinstance(v, float) else v for k, v in d.items()}


#: 야후 기간 이름에 없어 시작 날짜로 받는 기간 — 이름 → 오늘부터 거슬러 갈 날수(get_ohlcv)
날짜로받는기간 = {"15y": 5479}

PERIOD_MAP = {
    "1d": "1d", "5d": "5d",
    "1m": "1mo", "1mo": "1mo", "3m": "3mo", "3mo": "3mo",
    "6m": "6mo", "6mo": "6mo",
    "1y": "1y", "2y": "2y", "3y": "3y", "5y": "5y", "10y": "10y", "max": "max",
}

#: 일봉을 잘라 쓸 수 있는 기간 — 이름 → 오늘부터 거슬러 갈 날수. 짧은 것부터(더 긴 것에서 자른다). 5d·1d 는
#  '마지막 거래일 몇 개' 라 날수가 아니라 봉 수로 자른다
_일봉기간_날수 = {"1mo": 31, "1m": 31, "3mo": 92, "3m": 92, "6mo": 183, "6m": 183, "1y": 366, "2y": 731,
                 "3y": 1096, "5y": 1827, "10y": 3653, "15y": 5479}
_일봉기간_봉수 = {"1d": 1, "5d": 5}
#: 잘라 낼 바탕으로 볼 더 긴 기간들(짧은 것부터 — 덜 큰 것을 꺼내야 압축 풀기가 싸다)
_긴기간들 = ("1y", "2y", "3y", "5y", "10y", "15y", "max")


def _긴_일봉에서(symbol: str, period: str) -> "list | None":
    """같은 종목의 더 긴 일봉이 신선하게 담겨 있으면 그것을 period 만큼 자른 것, 없으면 None"""
    if period in _일봉기간_날수:
        날수 = _일봉기간_날수[period]
        자르기 = None
    elif period in _일봉기간_봉수:
        날수 = 0
        자르기 = _일봉기간_봉수[period]
    else:
        return None
    for 긴것 in _긴기간들:
        if 긴것 == period:
            continue
        if 긴것 != "max" and _일봉기간_날수.get(긴것, 0) <= 날수:
            continue
        봉 = cache.get(f"ohlcv:{symbol}:{긴것}:1d")
        if not 봉:
            continue
        if 자르기:
            return list(봉[-자르기:])
        경계 = (pd.Timestamp.today().normalize() - pd.Timedelta(days=날수)).strftime("%Y-%m-%d")
        return [b for b in 봉 if str(b.get("date", ""))[:10] >= 경계]
    return None


INDEX_SYMBOLS = {
    # 국내
    "KOSPI":    "^KS11",
    "KOSDAQ":   "^KQ11",
    "KOSPI200": "^KS200",
    # 미국
    "SP500":    "^GSPC",
    "NASDAQ":   "^IXIC",
    "DOW":      "^DJI",
    "SOX":      "^SOX",       # 필라델피아 반도체
    "RUSSELL":  "^RUT",       # 러셀 2000
    # 환율/채권
    "USDKRW":  "USDKRW=X",
    "US10Y":   "^TNX",        # 미국 10년 국채 금리
    "US2Y":    "^IRX",        # 미국 단기 금리
}

INDEX_NAMES = {
    "KOSPI":    "코스피",
    "KOSDAQ":   "코스닥",
    "KOSPI200": "코스피 200",
    "SP500":    "S&P 500",
    "NASDAQ":   "나스닥 종합",
    "DOW":      "다우 산업",
    "SOX":      "필라델피아 반도체",
    "RUSSELL":  "러셀 2000",
    "USDKRW":  "원/달러",
    "US10Y":   "미국 10년 국채",
    "US2Y":    "미국 단기 금리",
}

#: 2026-12 정리(사용자: "스크리닝에 안나오는 종목들 나오도록 해줘") — 상장폐지·인수(DFS·PXD·ANSS·SGEN·HOLX·K·IAS·
#: COUP·SMAR·SUMO·EVRI·AGS·CFLT·CCCS·WBD·WISH·IRONSRC), 티커가 바뀐 것(SQ→XYZ · GPS→GAP · FI→FISV · ZI→GTM ·
#: CTRIP→TCOM), 원래 없는 티커(L3H→LHX · HEICO · APPLOVIN · ASMX · GOTO), 장외 해외 주식(SSNLF·IFNNY·TOELY·ARMH),
#: 두 번 적힌 것(AMZN·NFLX·MRNA·VEEV·NICE)을 고쳤다. 팩터 백테스트(미국 대형주)가 311곳 가운데 29곳의 시세를 못
#: 받았고, 스크리닝에는 죽은 종목이 지난 값으로 남아 있었다
SP500_SYMBOLS = [
    # S&P 500 + NASDAQ 100 주요 종목 (약 300개, 시총 기준 상위)
    # 빅테크/성장주
    "AAPL","MSFT","NVDA","GOOGL","AMZN","META","TSLA","AVGO","NFLX","CRM",
    "ADBE","AMD","QCOM","TXN","ADI","AMAT","LRCX","KLAC","MU","MRVL",
    "PANW","CRWD","FTNT","ZS","SNPS","CDNS","NOW","INTU","TEAM",
    # 금융
    "JPM","BAC","WFC","C","GS","MS","BLK","SCHW","AXP","V","MA",
    "USB","PNC","TFC","COF","AIG","MET","PRU","AFL","SPGI",
    "MCO","ICE","CME","NDAQ","CBOE",
    # 헬스케어/바이오
    "UNH","JNJ","LLY","ABBV","MRK","PFE","ABT","TMO","DHR","BMY",
    "AMGN","GILD","REGN","VRTX","BIIB","MRNA","BSX","SYK","MDT","EW",
    "ISRG","IDXX","ILMN","DXCM","ZBH","BDX","BAX","VEEV","ALGN",
    # 소비재/유통
    "WMT","COST","TGT","HD","LOW","MCD","SBUX","CMG","YUM","DRI",
    "NKE","PG","KO","PEP","PM","MO","MDLZ","GIS","CPB",
    "CL","CHD","EL","ULTA","LULU","TJX","ROST","BURL","M","GAP",
    # 에너지
    "XOM","CVX","COP","OXY","SLB","HAL","EOG","DVN","MPC",
    "VLO","PSX","KMI","WMB","OKE","LNG","ET","EPD","PAA","TRGP",
    # 통신/미디어
    "T","VZ","TMUS","DIS","CMCSA","CHTR","PARA","FOXA",
    # 산업재
    "CAT","DE","EMR","ETN","HON","GE","MMM","ITW","PH","DOV",
    "BA","LMT","RTX","NOC","GD","TDG","HEI","LHX","TXT",
    "UPS","FDX","CSX","UNP","NSC","JBHT","CHRW","EXPD","XPO","ODFL",
    # 부동산
    "AMT","CCI","EQIX","DLR","PLD","PSA","EXR","SPG","O","WELL",
    # 유틸리티
    "NEE","DUK","SO","AEP","EXC","SRE","PCG","ED","XEL","WEC",
    # 기타 대형주
    "BRK-B","ORCL","IBM","ACN","CSCO","DELL","HPQ","HPE","NTAP","WDC",
    "PYPL","XYZ","FIS","FISV","GPN","COIN","HOOD","SOFI","AFRM","UPST",
    "UBER","LYFT","ABNB","BKNG","EXPE","TRIP","TCOM","EBAY","ETSY","W",
    "SHOP","CHWY","CPNG","SE","GRAB","BABA","JD",
    "NIO","XPEV","LI","RIVN","LCID","GM","F","STLA","TM","HMC",
    "PLTR","SNOW","DDOG","NET","MDB","OKTA","ZM","DOCU","BILL","HUBS",
    "TTD","PUBM","MGNI","DV","APPS","APP","IREN",
    "WDAY","PCTY","PAYC","ADP","PAYX","BSY","GWRE",
    "GTM","S","ESTC","PD","FIVN","NICE",
    "DKNG","CZR","MGM","WYNN","LVS","PENN","RSI",
    "BNTX","NVAX","ARCT","EXEL","INCY","NKTR","ALNY","SRPT",
    "TSM","ASML","STM","ARM","MCHP",
    # 2023 년 뒤로 시가총액 상위에 든 종목·빠져 있던 대형주(2026-12 목록 정리 때 — 야후에서 받아지는 것만)
    "GEV","CEG","VRT","ANET","KKR","BX","APO","SPOT","DASH","AXON",
    "MSTR","RBLX","FICO","TT","WM","RSG","MCK","COR","CAH","HCA",
    "ELV","CI","CVS","HUM","ZTS","CTAS","ORLY","AZO","ROP","MSI",
    "TEL","CARR","OTIS",
]

KOSPI_SYMBOLS = [
    "005930.KS", "000660.KS", "035420.KS", "005380.KS", "000270.KS",
    "068270.KS", "105560.KS", "055550.KS", "028260.KS", "012330.KS",
    "066570.KS", "003550.KS", "032830.KS", "018260.KS", "009150.KS",
    "051910.KS", "034730.KS", "015760.KS", "030200.KS", "096770.KS",
    "010130.KS", "011200.KS", "003490.KS", "086790.KS", "000720.KS",
    "017670.KS", "010950.KS", "004020.KS", "009540.KS", "033780.KS",
]

KOSDAQ_SYMBOLS = [
    "035720.KQ", "247540.KQ", "086900.KQ", "196170.KQ", "112040.KQ",
    "041510.KQ", "293490.KQ", "263750.KQ", "058470.KQ", "036570.KQ",
    "357780.KQ", "039030.KQ", "067160.KQ", "214150.KQ", "091990.KQ",
]

ETF_SYMBOLS = [
    "SPY", "QQQ", "IWM", "DIA", "VTI", "VOO", "GLD", "SLV", "TLT", "HYG",
    "XLF", "XLK", "XLE", "XLV", "XLI", "ARKK", "SOXX", "VNQ", "EEM",
    "069500.KS", "114800.KS", "122630.KS", "252670.KS",
]

SCREEN_ROW_TTL = 1800  # 스크리닝 종목 한 줄 30분 — 재무값은 하루에 한 번, 시세는 이 정도면 충분

#: 시장 전체를 **종목마다** 새로 받는(재무 + 1년 시세) 간격. 재무는 분기마다, RSI·수익률은 하루 단위로
#  변한다. 예전엔 30분마다 300곳을 다시 받았는데, 화면이 열자마자 표를 채우게 되자 그 일이 잦아져
#  0.15 CPU·512MB 서버의 메모리가 100% 를 찍고 종목상세 요청이 30초를 넘겨 끊겼다(관리자 화면 실측)
SCREEN_FULL_TTL = int(os.getenv("SCREEN_FULL_TTL_SEC", 6 * 3600))
#: 가격·등락·거래량·시가총액만 **묶음 시세**로 새로 받는 간격 — 요청 몇 번이면 시장 전체가 된다
SCREEN_PRICE_TTL = int(os.getenv("SCREEN_PRICE_TTL_SEC", 300))
#: 종목마다 받을 때 동시에 묻는 수. 늘리면 빨라지는 것보다 메모리가 한꺼번에 오르는 쪽이 크다 —
#  야후 응답을 풀어 담는 동안의 버퍼가 동시에 묻는 수만큼 쌓인다
SCREEN_SCAN_WORKERS = int(os.getenv("SCREEN_SCAN_WORKERS", 4))
#: 시장 전체 받기를 멈추는 메모리 비율 — 넘으면 정리해 보고, 그래도 넘으면 남은 종목은 지난 줄로 둔다
SCREEN_MEMORY_STOP = float(os.getenv("SCREEN_MEMORY_STOP", 0.9))


#: 뒤에서 도는 받기 스레드는 낮은 우선순위로(app.core.cpu.낮은_우선순위)
_뒤로_미루기 = 낮은_우선순위


def _메모리_빠듯함() -> bool:
    """시장 전체를 받다가 멈춰야 하나 — 넘으면 한 번 털어 보고 다시 본다. 잴 수 없으면(로컬) 안 멈춘다"""
    try:
        from app.core import memory
    except Exception:
        return False
    비율 = memory.usage_ratio()
    if 비율 is None or 비율 < SCREEN_MEMORY_STOP:
        return False
    memory.trim_if_tight()
    비율 = memory.usage_ratio()
    return 비율 is not None and 비율 >= SCREEN_MEMORY_STOP


#: ETF 탭에서 종목마다 야후에 물을(순자산·배당·베타·1년 시세) 주요 ETF 수 — 사용자: "스크리닝에 안나오는 종목들 나오도록
#  해줘". ETF 탭이 이 목록(손으로 적은 23곳)뿐이었다. 이제 전 ETF 가 기초 줄(시세)로 나오고(screening.service._ETF기초),
#  종목마다 묻는 것은 거래가 많은 미국 ETF·순자산이 큰 국내 ETF 몇십 곳만 — 종목마다 묻는 일은 무겁다(0.15 CPU)
ETF_주요_미국 = int(os.getenv("SCREEN_ETF_US_TOP", 60))
ETF_주요_국내 = int(os.getenv("SCREEN_ETF_KR_TOP", 20))


def _주요ETF() -> list[str]:
    """거래대금 큰 미국 ETF · 순자산 큰 국내 ETF(.KS). 순위표·국내 ETF 목록이 아직 없으면(서버가 막 떴다) 빈 것"""
    out: list[str] = []
    try:
        from app.services.listings.ticker_service import get_us_db
        from app.services.market.ranking_service import US_ROWS_CK
        from app.services.screening.service import _국내ETF_열쇠
    except Exception:
        return out
    ETF들 = {t["s"] for t in get_us_db() if t.get("s") and t.get("m") == "ETF"}
    줄들 = [r for r in (cache.get(US_ROWS_CK) or cache.get_stale(US_ROWS_CK) or [])
            if r.get("symbol") in ETF들 and (r.get("amount") or 0) > 0]
    줄들.sort(key=lambda r: -(r.get("amount") or 0))
    out += [r["symbol"] for r in 줄들[:ETF_주요_미국]]
    국내 = cache.get(_국내ETF_열쇠) or cache.get_stale(_국내ETF_열쇠) or {}
    out += [f"{c}.KS" for c, _ in sorted(국내.items(), key=lambda kv: -(kv[1].get("market_cap") or 0))[:ETF_주요_국내]]
    return out


def 스크리닝_종목들(market: str) -> list[str]:
    if market == "KR":
        return KOSPI_SYMBOLS + KOSDAQ_SYMBOLS
    if market == "ETF":
        return list(dict.fromkeys(ETF_SYMBOLS + _주요ETF()))
    return SP500_SYMBOLS


#: 스크리닝 화면이 거를 수 있는 값들. 여기 없는 키로 거르면
#  모든 종목이 '값 없음'으로 떨어져 결과가 조용히 0개가 된다 — 그래서
#  라우트가 이 목록으로 요청을 먼저 막는다.
스크리닝_숫자키 = frozenset({
    "price", "change_rate", "volume", "market_cap",
    "per", "forward_per", "pbr", "peg_ratio", "ev_ebitda", "ps_ratio", "dividend_yield",
    "rsi", "pct_from_52w_high", "pct_from_52w_low", "beta",
    "return_1m", "return_3m", "return_1y",
    # 퀀트 점수가 전 종목 분포로 쓴다(6-1 모멘텀·200일선·변동성) — 1년 시세로 낸다
    "return_6m", "ma200_dev", "volatility",
    "roe", "roa", "operating_margin", "profit_margin", "eps", "debt_ratio", "current_ratio",
    # 참고한 스크리너의 칸(사용자: "스크리닝 사이트 참고해줘") — 최근 1년 실적과 성장
    "revenue", "earnings", "fcf", "net_debt", "forward_eps_growth",
    # 연간 재무 흐름에서 낸다(연간흐름) — 받기 전인 종목은 값이 없다
    "rev_cagr_3y", "eps_cagr_3y",
})
#: 거래소(코스피·코스닥·코넥스, 나스닥·NYSE …)는 상장된 모든 종목을 담으면서 생긴 칸이다
스크리닝_글자키 = frozenset({"sector", "country", "industry", "exchange"})

#: 연간 재무 흐름(4년 매출·EPS 막대와 3년 성장률)이 줄에 붙는 칸. fin_at 은 받은 때
흐름_칸 = ("fin_years", "rev_hist", "eps_hist", "rev_cagr_3y", "eps_cagr_3y", "eps_basis", "fin_at", "fin_v")
#: 흐름을 셈하는 법의 판 — 예전 판으로 받아 둔 흐름은 흐름_수명을 기다리지 않고 다시 받는다. 2: 매출을 총매출로(되살린_총매출)
흐름_판 = 2
#: 연간 재무는 분기마다 바뀐다 — 시세처럼 30분마다 물을 일이 없어 이만큼 둔다(초)
흐름_수명 = 7 * 86400
#: 스크리닝을 뒤에서 새로 찍을 때 연간 흐름을 새로 받는 종목 수와 시간 상한(초).
#: 한꺼번에 수백 곳을 물으면 0.15 CPU 서버가 오래 붙잡힌다 — 찍을 때마다 조금씩 채운다
흐름_한번 = int(os.getenv("SCREEN_FIN_PER_REFRESH", 60))
흐름_시간 = float(os.getenv("SCREEN_FIN_BUDGET_SEC", 120))


def _도메인(누리집: object) -> Optional[str]:
    """회사 누리집 주소 → 'nvidia.com'. 화면이 그 주소의 아이콘을 로고로 쓴다"""
    if not isinstance(누리집, str) or not 누리집.strip():
        return None
    주소 = 누리집.strip()
    if "://" not in 주소:
        주소 = "http://" + 주소
    try:
        이름 = (urlparse(주소).hostname or "").lower()
    except ValueError:
        return None
    if 이름.startswith("www."):
        이름 = 이름[4:]
    return 이름 or None


def _연평균성장(값들: list) -> Optional[float]:
    """3년 전 → 마지막 해 연평균 성장률(%). 어느 한쪽이라도 없거나 0 이하면 모른다 —
    적자에서 흑자로 돌아선 것은 성장률로 말할 수 없다"""
    if len(값들) < 4:
        return None
    처음, 끝 = 값들[-4], 값들[-1]
    if 처음 is None or 끝 is None or 처음 <= 0 or 끝 <= 0:
        return None
    return round(((끝 / 처음) ** (1 / 3) - 1) * 100, 1)


def _옛판흐름(r: dict) -> bool:
    """예전 판(흐름_판)으로 받아 둔 흐름인가 — 흐름_수명(7일)을 기다리지 않고 다시 받는다. 받을 때 늘 판을 단다(빈
    흐름이어도) — 한 번 다시 받으면 끝난다"""
    return bool(r.get("fin_at")) and r.get("fin_v") != 흐름_판


def _어림주식수(r: dict) -> "float | None":
    """EPS 를 어림할 지금 주식 수 — 시가총액 ÷ 시세. 장부 돈이 달러가 아니면(TSMC·ADR) 안 낸다 — 장부 돈
    순이익을 시세 1주(ADR)로 나누면 돈도 주식도 어긋난다. 시세가 달러가 아니어도 안 낸다"""
    시총, 시세 = r.get("market_cap"), r.get("price")
    if r.get("fin_currency") not in (None, "USD") or r.get("currency") not in (None, "USD"):
        return None
    try:
        시총, 시세 = float(시총), float(시세)
    except (TypeError, ValueError):
        return None
    return 시총 / 시세 if 시총 > 0 and 시세 > 0 and math.isfinite(시총 / 시세) else None


#: 야후 손익계산서 줄 이름 — 앞의 것부터 찾는다. 2026-12 야후가 'Total Revenue'·EPS(Diluted·Basic)·'EBITDA'·(국내)
#: 'Gross Profit' 줄을 빼고 'Operating Revenue'·'Normalized EBITDA'·'Cost Of Revenue' 만 준다(확인: AAPL·NVDA·JPM·
#: 삼성전자·SK하이닉스·NAVER·KB금융). 재무제표(_yf_financials)와 지표 이력(metrics)이 'Total Revenue' 만 찾아
#: 모든 종목의 매출이 비었다 — 손익계산서 그래프·표에 매출이 안 나왔다(사용자: "손익계산서에 매출이 안나옴")
야후줄 = {
    "매출": ("Total Revenue", "Operating Revenue"),
    "매출원가": ("Cost Of Revenue", "Reconciled Cost Of Revenue"),
    "매출총이익": ("Gross Profit",),
    "영업이익": ("Operating Income", "Total Operating Income As Reported"),
    "순이익": ("Net Income", "Net Income Common Stockholders",
              "Net Income From Continuing Operation Net Minority Interest"),
    "EBIT": ("EBIT",),
    "EBITDA": ("EBITDA", "Normalized EBITDA"),
    "EPS": ("Diluted EPS", "Basic EPS"),
    "이자비용": ("Interest Expense", "Interest Expense Non Operating"),
}


def 야후값(표, 이름들, 칸) -> Optional[float]:
    """표(줄 = 항목, 칸 = 기간)에서 이름들 가운데 그 칸에 값이 있는 첫 줄의 값. NaN·무한·없음은 다음 이름으로,
    다 없으면 None — 앞 이름의 줄이 있어도 그 해만 비었으면 뒤 이름으로 메운다"""
    if 표 is None or getattr(표, "empty", True):
        return None
    for 이름 in 이름들:
        if 이름 not in 표.index:
            continue
        try:
            v = float(표.at[이름, 칸])
        except Exception:
            continue
        if math.isfinite(v):
            return v
    return None


#: 'Operating Revenue' 와 되살린 총매출이 이만큼은 달라야(비율) 다른 것으로 본다 — 그 안쪽은 반올림·작은 기타 수익이다
총매출_어긋남 = 0.02


def 되살린_총매출(영업수익: dict, 영업이익: dict, 총비용: dict) -> "tuple[dict, bool]":
    """야후의 세 줄({기간: 수}) → ({기간: 총매출}, 영업수익과 어긋난 기간이 있나).

    야후가 'Total Revenue' 를 빼서(2026-12) 'Operating Revenue' 를 매출로 읽는데, 둘이 다른 회사가 있다 — 세금·환급을 빼기
    전의 판매액이거나(필립모리스 2.3배·노보노디스크 2.4배·비자 1.3배) 매출의 한 갈래다(쿠팡 0.76배·델타항공 0.83배). 야후의
    영업이익은 총매출 − 총비용이라, 더하면 총매출이 되돌아온다. 1,400곳을 재 보니(2026-12-24) 연간이 어긋난 회사는 되살린 쪽이
    야후 상세의 매출과 같았고(연간·최근 1년), 분기만 어긋난 회사도 발표한 매출과 같았다(스냅 2025년 4분기 17.2억 달러 — 야후
    줄은 22.3억). 총비용을 안 주는 은행·보험은 되살릴 수 없다 — 빈 것"""
    합 = {날: v for 날 in 영업수익 if 날 in 영업이익 and 날 in 총비용 and (v := 영업이익[날] + 총비용[날]) > 0}
    어긋난 = {날 for 날, v in 합.items() if abs(영업수익[날] / v - 1) > 총매출_어긋남}
    return {날: v if 날 in 어긋난 else 영업수익[날] for 날, v in 합.items()}, bool(어긋난)


def 야후손익(표, 칸) -> dict:
    """한 기간의 손익 — 매출·영업이익·순이익·매출총이익·EBIT·EBITDA·EPS·이자비용(없으면 None).
    매출총이익 줄이 없으면 매출 − 매출원가(국내 종목은 이제 그 줄을 안 준다)"""
    값 = {k: 야후값(표, 이름들, 칸) for k, 이름들 in 야후줄.items()}
    if 값["매출총이익"] is None and 값["매출"] is not None and 값["매출원가"] is not None:
        값["매출총이익"] = 값["매출"] - 값["매출원가"]
    return 값


def 연간흐름(표, 주식수: "float | None" = None) -> dict:
    """야후 연간 손익계산서(줄 = 항목, 칸 = 회계연도 끝) → {fin_years, rev_hist, eps_hist,
    rev_cagr_3y, eps_cagr_3y, eps_basis}. 오래된 해부터, 값이 없는 해는 None(막대 자리를 비운다).

    참고한 스크리너는 10년 막대를 그리지만 야후는 연간 손익을 4년치쯤만 준다 — 있는 만큼 그린다.
    5년 성장률도 그래서 못 낸다.

    야후는 이제 연간 손익에 EPS 줄(Diluted·Basic EPS)을 안 준다(2026-12 확인: AAPL·MSFT·JPM 모두 매출은
    'Operating Revenue', 순이익은 'Net Income Common Stockholders' 뿐). 그래서 미국 EPS 3년 성장률이 전 종목
    비었다(점검). EPS 줄이 없으면 해마다 보통주 순이익 ÷ 지금 주식 수(주식수 — 시가총액 ÷ 시세)로 어림한다 —
    표가 알파벳 같은 회사에 쓰는 어림과 같고(table.원천에서_낸값), 성장률은 순이익의 성장률이 된다(자사주
    매입으로 주식 수가 준 몫은 빠진다). 어림했으면 eps_basis='implied'(화면이 '순이익 ÷ 지금 주식 수로 어림')"""
    if 표 is None or getattr(표, "empty", True):
        return {}
    해들 = sorted(표.columns, key=lambda c: pd.Timestamp(c))

    def 줄(이름들):
        for 이름 in 이름들:
            if 이름 in 표.index:
                return [_safe(표.at[이름, c]) for c in 해들]
        return [None] * len(해들)

    매출 = 줄(("Total Revenue", "Operating Revenue"))
    if "Total Revenue" not in 표.index:
        되살린, 어긋남 = 되살린_총매출(*({c: v for c, v in zip(해들, 줄((이름,))) if v is not None}
                                  for 이름 in ("Operating Revenue", "Operating Income", "Total Expenses")))
        if 어긋남:
            매출 = [되살린.get(c) for c in 해들]
    eps = 줄(("Diluted EPS", "Basic EPS"))
    어림 = False
    if all(v is None for v in eps) and 주식수 and 주식수 > 0:
        순익 = 줄(("Diluted NI Availto Com Stockholders", "Net Income Common Stockholders"))
        if any(v is not None for v in 순익):
            eps, 어림 = [None if v is None else v / 주식수 for v in 순익], True
    # 야후는 맨 앞(가장 오래된) 해를 비워 두기도 한다 — 앞쪽의 빈 해만 뺀다(가운데를 빼면
    # '3년 전' 이 4년 전이 된다)
    시작 = next((i for i in range(len(해들)) if 매출[i] is not None or eps[i] is not None), None)
    if 시작 is None:
        return {}
    해들, 매출, eps = 해들[시작:], 매출[시작:], eps[시작:]
    return {
        "fin_years": [pd.Timestamp(c).year for c in 해들],
        "rev_hist": [None if v is None else round(v) for v in 매출],
        "eps_hist": [None if v is None else round(v, 2) for v in eps],
        "rev_cagr_3y": _연평균성장(매출),
        "eps_cagr_3y": _연평균성장(eps),
        # 늘 싣는다 — 다음에 받은 흐름에 진짜 EPS 가 있으면 지난번 '어림' 표시를 지워야 한다(r.update)
        "eps_basis": "implied" if 어림 else None,
    }


def _퍼센트(v) -> Optional[float]:
    """야후의 비율(0.153)을 퍼센트(15.3)로. 0 도 값이다 — 영업이익률 0% 는 '모름'이 아니다."""
    v = _safe(v)
    return None if v is None else round(v * 100, 2)


def _rsi14(closes: pd.Series) -> Optional[float]:
    """와일더 방식 RSI(14). 백테스트 엔진과 같은 식이어야 두 화면의 숫자가 맞는다."""
    if len(closes) < 15:
        return None
    d = closes.diff()
    up = d.where(d > 0, 0.0).ewm(com=13, adjust=False).mean().iloc[-1]
    down = (-d.where(d < 0, 0.0)).ewm(com=13, adjust=False).mean().iloc[-1]
    if down == 0:
        return 100.0 if up > 0 else 50.0
    return round(100 - 100 / (1 + up / down), 2)


def _몇달전수익률(closes: pd.Series, 달: int) -> Optional[float]:
    """마지막 날에서 `달` 개월 전(그날 이전의 마지막 거래일) 대비 수익률.
    받은 기간이 그만큼 안 되면 모른다 — 상장 두 달 된 종목의 '1년 수익률'을
    두 달 수익률로 채우면 안 된다."""
    if closes.empty:
        return None
    기준날 = closes.index[-1] - pd.DateOffset(months=달)
    앞 = closes[closes.index <= 기준날]
    if 앞.empty or not 앞.iloc[-1]:
        return None
    return round((float(closes.iloc[-1]) / float(앞.iloc[-1]) - 1) * 100, 2)


def _시세셈(closes: pd.Series) -> dict:
    """1년 남짓의 종가 → 퀀트의 시세 지표(200일선 이격도·변동성 …). 모자라면 있는 만큼, 못 내면 빈 것"""
    if closes is None or len(closes) < 15:
        return {}
    from app.services.quant.quant_score import compute_momentum_volatility
    try:
        return compute_momentum_volatility([float(x) for x in closes.tolist()])
    except Exception:
        return {}


def _연배당금(info: dict, 시세: Optional[float]) -> Optional[float]:
    """1주에 한 해 배당 얼마. 안 주는 종목은 0, 모르면 None.
    ETF 는 비율(yield 0.0298)로 낸다 — 연 배당금 칸은 0(SCHD·JEPI)이나 모자란 값(SPY 0.78%, 맞는 값 1.03%)으로 온다."""
    if (비율 := _safe(info.get("yield"))) is not None:
        return 비율 * 시세 if 시세 else None
    v = _safe(info.get("dividendRate"))
    return v if v is not None else _safe(info.get("trailingAnnualDividendRate"))


def _배당수익률(info: dict, 시세: Optional[float]) -> Optional[float]:
    """연 배당금 ÷ 지금 시세(%).

    야후의 dividendYield 는 버전에 따라 0.02 로도 2.0 으로도 와서 믿기 어렵다 — 1 보다 작으면 비율로 보고 100을 곱하던
    때는 배당이 0.3% 아래인 종목이 100배로 나오고(0.25% → 25%), 애플(0.32%)은 32% 라 엉터리로 보고 버렸다.
    배당을 안 주는 종목은 0 이다 — '모름'으로 두면 '배당 1% 이하'를 찾을 때 무배당주가 빠진다."""
    연배당 = _연배당금(info, 시세)
    return round(연배당 / 시세 * 100, 2) if 연배당 is not None and 시세 else None


#: 야후의 PBR 이 자본으로 낸 것과 이만큼(배) 넘게 다르면 돈이나 주식의 단위가 어긋난 것일 수 있다 — 재무상태표에서 확인한다.
#: 어긋난 곳은 0.5배·2배(트랜스오션·인포시스)부터 52배(ASML)였다(2026-12-23, 시가총액 큰 930곳)
PBR_어긋남 = 1.5
#: 미국 회사는 다른 종류 주식의 주당 장부가로 나눈 것만 잡는다(버크셔 B — A 주의 53만 달러로 나눠 0.001배). 나머지는 야후 값이
#: 맞는데, 비지배 지분이 큰 회사는 아래의 어림이 몇 배씩 다르다
PBR_어긋남_미국 = 10


def 바로잡은_비율(info: dict, 시세: Optional[float], 환율: Optional[float], 자본찾기=None) -> dict:
    """야후의 PBR·주당 장부가·PSR·기업가치가 서로 다른 돈이나 주식을 섞어 나눈 회사 — 달러로 다시 낸다 → {칸: 값(모르면
    None)}. 손댈 것이 없으면 {}. 환율 — 장부 돈 1 = 몇 달러(장부도 달러면 안 본다). 자본찾기 — 부르면 재무상태표의 자본(달러,
    못 받으면 None)을 주는 함수. 야후의 PBR 을 못 믿을 때만 부른다(열에 하나도 안 된다).

    미국에 상장한 해외 회사는 야후가 달러 시가총액을 제 나라 돈 장부로 그냥 나누고, 주당 장부가는 시세 1주(ADR)가 아니라
    원주의 것을 쓴다. 운영에서 TSMC 의 PBR 이 67배(맞는 값 8.5배)·PSR 이 0.36배(12배), ASML 의 PBR 이 1,159배(22배)였고,
    달러로 장부를 쓰는 HSBC 도 PBR 이 6.1배(1.3배)였다. 시가총액·PER·EPS 는 달러로 맞게 온다.

    먼저 야후가 같이 준 수로 자본을 어림한다 — 빚 ÷ 부채비율, 순이익 ÷ ROE. 야후 PBR 이 둘 중 하나와 맞으면 맞는 값이다.
    안 맞을 때 어림을 그대로 쓰면 안 된다 — 비지배 지분이 큰 회사(브룩필드·NIO)는 야후가 맞고 어림이 틀린다. 그래서 진짜
    자본으로 가린다. 자본이 마이너스인 회사의 음수 PBR 은 그대로 둔다(퀀트가 자본잠식을 그것으로 안다).
    이익(EBITDA)이 없는 곳(은행)의 기업가치는 뜻이 없어 비운다."""
    from app.services.market.foreign_cap import 고르기
    장부돈, 나라 = info.get("financialCurrency"), info.get("country")
    다른돈 = bool(장부돈) and 장부돈 != "USD"
    미국 = not 다른돈 and (not 나라 or 나라 == "United States")
    pbr = _safe(info.get("priceToBook"))
    if info.get("currency") != "USD" or (미국 and (pbr is None or pbr <= 0)):
        return {}
    배 = _safe(환율) if 다른돈 else 1.0
    수 = {k: _safe(info.get(k)) for k in ("marketCap", "totalRevenue", "ebitda", "totalDebt", "totalCash", "debtToEquity",
                                         "netIncomeToCommon", "returnOnEquity")}
    주식수 = _safe(info.get("impliedSharesOutstanding")) or _safe(info.get("sharesOutstanding"))
    시총 = 고르기(수["marketCap"], 배, 시세 * 주식수 if 시세 and 주식수 else None)
    자본들 = []
    if 수["totalDebt"] and (수["debtToEquity"] or 0) > 0:
        자본들.append(수["totalDebt"] / (수["debtToEquity"] / 100))
    if 수["netIncomeToCommon"] and abs(수["returnOnEquity"] or 0) >= 0.01:
        자본들.append(수["netIncomeToCommon"] / 수["returnOnEquity"])
    어림들 = [시총 / (자본 * 배) for 자본 in 자본들 if 자본 > 0] if 시총 and 배 else []
    허용 = PBR_어긋남_미국 if 미국 else PBR_어긋남

    def 맞나(다른값: float) -> bool:
        return bool(pbr) and bool(다른값) and 1 / 허용 <= pbr / 다른값 <= 허용
    맞음 = any(맞나(v) for v in 어림들)
    if not 맞음 and 시총 and (어림들 or not 미국):
        if 진짜자본 := 자본찾기() if 자본찾기 else None:
            if not (맞음 := 맞나(시총 / 진짜자본)):
                pbr = 시총 / 진짜자본
        elif 어림들 and max(어림들) <= min(어림들) * PBR_어긋남 and (pbr or 0) >= 0:
            pbr = 어림들[0]                 # 못 물었다 — 두 어림이 서로 맞으면 그것으로
        elif 다른돈:
            pbr = pbr if (pbr or 0) < 0 else None
        else:
            맞음 = True                     # 가릴 길이 없다 — 야후 값 그대로
    if not 다른돈 and (맞음 or not 시총 or (미국 and not 어림들)):
        return {}

    def 나눔(위: Optional[float], 아래: Optional[float]) -> Optional[float]:
        return round(위 / 아래, 2) if 위 is not None and 아래 else None
    달러 = {k: 수[k] * 배 if 수[k] is not None and 배 else None
          for k in ("totalRevenue", "ebitda", "totalDebt", "totalCash")}
    기업가치 = (시총 + (달러["totalDebt"] or 0) - (달러["totalCash"] or 0)
              if 시총 and 달러["ebitda"] and (달러["totalDebt"], 달러["totalCash"]) != (None, None) else None)
    return {"pbr": 나눔(pbr, 1), "bps": 나눔(시세, pbr), "psr": 나눔(시총, 달러["totalRevenue"]),
            "enterprise_value": 기업가치, "ev_ebitda": 나눔(기업가치, 달러["ebitda"]),
            "ev_revenue": 나눔(기업가치, 달러["totalRevenue"])}


def 스크리닝줄(symbol: str, market: str, info: dict, hist: pd.DataFrame,
              연간: Optional[dict] = None, 환율: Optional[float] = None, 자본찾기=None) -> Optional[dict]:
    """야후의 info + 1년 시세 → 스크리닝 표 한 줄. 네트워크 없이 부를 수 있게 떼어 둔다.
    연간 — 연간흐름() 의 결과(있으면 4년 매출·EPS 와 3년 성장률이 붙는다).
    환율 — 장부 돈(financialCurrency)이 시세 돈(currency)과 다른 회사만: 장부 돈 1 = 시세 돈 얼마.
    자본찾기 — 야후 PBR 을 못 믿을 때 재무상태표의 자본을 물어 주는 함수(바로잡은_비율)."""
    closes = hist["Close"].dropna() if hist is not None and "Close" in hist else pd.Series(dtype=float)
    if len(closes):
        curr = float(closes.iloc[-1])
    else:
        curr = _safe(info.get("currentPrice") or info.get("regularMarketPrice"))
    if not curr:
        return None  # 값 하나 없는 줄은 표에 올려 봐야 '-' 뿐이다

    if len(closes) >= 2 and closes.iloc[-2]:
        change_rate = (curr / float(closes.iloc[-2]) - 1) * 100
    else:
        change_rate = _safe(info.get("regularMarketChangePercent"))

    volume = None
    if hist is not None and "Volume" in hist and len(hist["Volume"].dropna()):
        volume = int(hist["Volume"].dropna().iloc[-1])
    elif info.get("volume") is not None:
        volume = int(info["volume"])

    # 52주 고저는 마지막 날에서 1년 안쪽만 본다 — 받은 시세는 1년보다 길다
    일년 = closes[closes.index > closes.index[-1] - pd.DateOffset(years=1)] if len(closes) else closes
    고점 = float(일년.max()) if len(일년) else _safe(info.get("fiftyTwoWeekHigh"))
    저점 = float(일년.min()) if len(일년) else _safe(info.get("fiftyTwoWeekLow"))

    연배당, 배당 = _연배당금(info, curr), _배당수익률(info, curr)

    빚, 현금 = _safe(info.get("totalDebt")), _safe(info.get("totalCash"))
    다음eps, 지난eps = _safe(info.get("forwardEps")), _safe(info.get("trailingEps"))

    # 한국 종목은 표·상세·관심목록 모두 '005930' 처럼 접미사 없이 쓴다
    보일이름 = symbol
    보일시장 = market
    if symbol.endswith((".KS", ".KQ")):
        보일이름 = symbol.rsplit(".", 1)[0]
        보일시장 = "KR"

    시세돈 = info.get("currency") or ("KRW" if 보일시장 == "KR" else "USD")
    #: 장부 돈은 야후가 알려 준 때만 — 상세(info)가 막혀 모르는데 시세 돈('USD')으로 적으면, 받아 둔 'JPY'·'TWD' 를
    #  막힌 회차가 'USD' 로 덮고(_줄_잇기 는 빈 칸만 남긴다) 해외 회사가 달러 장부로 보인다(table._시총_달러로)
    장부돈 = info.get("financialCurrency")
    #: 최근 1년 실적(매출·순이익·FCF·순부채)은 시세 돈으로 바꿔 둔다 — 세우고 거르는 값이라
    #  회사마다 돈이 다르면 토요타(엔)·TSMC(대만 달러)가 '매출 1등' 이 된다.
    #  환율을 모르면 비운다 — 틀린 순서보다 '모름' 이 낫다
    비율 = 1.0 if 장부돈 in (None, 시세돈) else _safe(환율)

    def 시세돈으로(v: Optional[float]) -> Optional[float]:
        return None if v is None or not 비율 else v * 비율

    고침 = 바로잡은_비율(info, curr, 환율, 자본찾기)
    return _clean({
        "symbol": 보일이름,
        "name": info.get("longName") or info.get("shortName") or 보일이름,
        "market": 보일시장,
        "sector": info.get("sector"),
        "price": round(curr, 2),
        "change_rate": round(change_rate, 2) if change_rate is not None else None,
        "volume": volume,
        #: ETF 는 야후가 시가총액 대신 순자산(totalAssets)을 준다 — 크기 순으로 세울 수 있게 그걸 쓴다
        "market_cap": info.get("marketCap") or (info.get("totalAssets") if market == "ETF" else None),
        "per": _safe(info.get("trailingPE")),
        "forward_per": _safe(info.get("forwardPE")),
        "pbr": 고침["pbr"] if 고침 else _safe(info.get("priceToBook")),
        "peg_ratio": _safe(info.get("trailingPegRatio") or info.get("pegRatio")),
        "ev_ebitda": 고침["ev_ebitda"] if 고침 else _safe(info.get("enterpriseToEbitda")),
        "ps_ratio": 고침["psr"] if 고침 else _safe(info.get("priceToSalesTrailing12Months")),
        "dividend_yield": 배당,
        "rsi": _rsi14(closes),
        "pct_from_52w_high": round((curr / 고점 - 1) * 100, 2) if 고점 else None,
        "pct_from_52w_low": round((curr / 저점 - 1) * 100, 2) if 저점 else None,
        #: 묶음 시세로 가격만 새로 받을 때 다시 나누려고 남긴다 — 52주 고저·연 배당금·다음 해 예상 EPS
        "high_52w": round(고점, 4) if 고점 else None,
        "low_52w": round(저점, 4) if 저점 else None,
        "dividend_rate": 연배당,
        "forward_eps": 다음eps,
        # ETF 는 3년 베타(beta3Year)만 준다
        "beta": _safe(info.get("beta") if info.get("beta") is not None else info.get("beta3Year")),
        "return_1m": _몇달전수익률(closes, 1),
        "return_3m": _몇달전수익률(closes, 3),
        "return_6m": _몇달전수익률(closes, 6),
        "return_1y": _몇달전수익률(closes, 12),
        # 200일선 이격도·변동성 — 퀀트가 한 종목을 매길 때와 같은 셈(1년 시세 줄도 같다: sources.시세흐름_지표)
        **{k: v for k, v in _시세셈(closes).items() if k in ("ma200_dev", "volatility")},
        "roe": _퍼센트(info.get("returnOnEquity")),
        "roa": _퍼센트(info.get("returnOnAssets")),
        "operating_margin": _퍼센트(info.get("operatingMargins")),
        "profit_margin": _퍼센트(info.get("profitMargins")),
        "eps": _safe(info.get("trailingEps")),
        "debt_ratio": _safe(info.get("debtToEquity")),
        "current_ratio": _safe(info.get("currentRatio")),
        "currency": 시세돈,
        #: 회사가 장부를 쓰는 돈 — 미국 상장이라도 TSMC 처럼 대만 달러로 적는 회사가 있다.
        #  4년 흐름(rev_hist·eps_hist)은 이 돈 그대로다
        "fin_currency": 장부돈,
        "revenue": 시세돈으로(_safe(info.get("totalRevenue"))),
        "earnings": 시세돈으로(_safe(info.get("netIncomeToCommon"))),
        "fcf": 시세돈으로(_safe(info.get("freeCashflow"))),
        #: 순부채 = 빚 − 현금. 마이너스면 빚보다 현금이 많다
        "net_debt": 시세돈으로(빚 - 현금 if 빚 is not None and 현금 is not None else None),
        #: 다음 회계연도 예상 EPS ÷ 최근 1년 EPS − 1. 최근이 적자(0 이하)면 성장률이 뜻이 없다
        "forward_eps_growth": (round((다음eps / 지난eps - 1) * 100, 1)
                               if 다음eps is not None and 지난eps and 지난eps > 0 else None),
        "country": info.get("country"),
        "industry": info.get("industry"),
        "domain": _도메인(info.get("website")),
        **(연간 or {}),
    })


def _봉목록(hist: pd.DataFrame, rp, 날짜들: list) -> list:
    """가격표(DataFrame) → [{date, open, high, low, close, volume}, …]

    iterrows 를 쓰지 않는다. iterrows 는 줄마다 pandas Series 를 새로 만들어,
    일봉 전체(1만 줄 남짓)면 0.4초가 걸렸다 — 0.15 CPU 로는 2.7초, 지수 상세가
    기본으로 여는 S&P500 전체(2만 5천 줄)는 5.7초다. 열을 통째로 파이썬 목록으로
    꺼내 짝지으면 같은 결과가 20배 넘게 빨리 나온다.

    값 다루는 법(rp, int)은 예전과 똑같이 둔다 — 반올림 하나 달라져도 차트의
    마지막 값이 시세와 어긋난다.

    시가·고가·저가·거래량이 빈(NaN) 줄은 종가·0 으로 채운다 — 종가는 앞에서 dropna 로 늘 있다. 예전엔 국내 종목의
    빈 시가 하나가 int(NaN) 으로 터져 시세 **전체**를 못 받았고(백테스트가 '종목 코드를 확인해 주세요'),
    미국은 NaN 이 그대로 나가 JSON 으로 못 바꿨다(점검). NaN 은 자기와 같지 않다(x == x 가 거짓)."""
    거래량 = hist["Volume"].tolist() if "Volume" in hist.columns else [0] * len(hist)
    return [
        {"date": d, "open": rp(o if o == o else c), "high": rp(h if h == h else c),
         "low": rp(l if l == l else c), "close": rp(c), "volume": int(v) if v == v else 0}
        for d, o, h, l, c, v in zip(
            날짜들, hist["Open"].tolist(), hist["High"].tolist(),
            hist["Low"].tolist(), hist["Close"].tolist(), 거래량,
        )
    ]


def _일자들(index) -> list:
    """일봉 이상의 날짜 — 예전 str(idx.date()) 와 같은 'YYYY-MM-DD'."""
    return index.strftime("%Y-%m-%d").tolist()


# ── 스크리닝 사진 (YFinanceService.스크리닝_전체 참고) ──────────
#: 시장 → (줄들, 찍은 시각)
_스크리닝_사진: dict[str, tuple[list, float]] = {}
_스크리닝_잠금들: dict[str, threading.Lock] = {}
_스크리닝_새로찍는중: set[str] = set()
_스크리닝_시작잠금 = threading.Lock()
#: 사진이 아예 없어 처음 짓는 중인 시장 → {"줄들": 받은 줄, "받은": 물어본 수, "전체": 종목 수, "끝": Event}.
#: 시장 전체를 받는 데 0.15 CPU 로 1~3분 걸린다 — 그동안 받은 줄부터 화면에 보여 준다
_스크리닝_짓기: dict[str, dict] = {}
#: 처음 짓다가 한 줄도 못 받은 때(야후가 막혔다). 잠깐 다시 짓지 않는다 — 막힌 곳을 두드리지 않게
_스크리닝_실패: dict[str, float] = {}
SCREEN_FAIL_COOLDOWN = 120
#: 사진이 없을 때 짓기 시작한 요청이 기다려 주는 시간(초). 그 안에 다 못 지으면 받은 줄부터 돌려준다 —
#  시총 큰 종목부터 묻으므로 5초면 위쪽 수십 곳은 받는다
SCREEN_FIRST_WAIT = float(os.getenv("SCREEN_FIRST_WAIT_SEC", 5))
#: 이보다 오래된 DB 사진은 안 쓴다 — 재무는 분기마다, 가격은 매일 바뀐다
SCREEN_SNAPSHOT_MAX_AGE = 7 * 86400


def _스크리닝_잠금(market: str) -> threading.Lock:
    return _스크리닝_잠금들.setdefault(market, threading.Lock())


#: 종목마다 통째로 받는 일은 시장을 가리지 않고 한 번에 하나만 — 미국·국내·ETF 를 겹쳐 받으면
#  동시에 묻는 수가 세 배가 된다
_스크리닝_한시장씩 = threading.Semaphore(1)


def _요약이_왔나(줄: dict) -> bool:
    """야후 상세(info)가 온 줄인가 — 막히면 이름 자리에 종목 코드가 오고 시가총액이 없다"""
    return 줄.get("name") not in (None, "", 줄.get("symbol")) or 줄.get("market_cap") is not None


def _줄_잇기(옛: dict, 새: dict) -> dict:
    """야후 상세(info)가 막혀 가격만 온 줄이면, 비어 온 칸(None)은 지난 줄의 값을 남긴다.

    운영 서버에서 야후 상세가 막히면 새 줄에는 1년 시세로 낸 값(가격·RSI·수익률 …)만 있고 나머지
    칸은 None 으로 온다. 예전엔 그 줄로 통째로 덮어서, 6시간마다 멀쩡하던 시가총액·PER·배당·회사명이
    지워졌다(사용자: "시가총액이 안나옴", "국내주식은 회사명이아닌 코드가 나와").
    상세가 온 줄(이름이 종목 코드가 아니거나 시가총액이 있다)은 그대로 쓴다 — 적자로 돌아서 PER 이
    사라진 것까지 지난 값으로 덮으면 안 된다."""
    if _요약이_왔나(새):
        return 새
    합친 = dict(옛)
    합친.update({k: v for k, v in 새.items() if v is not None and k != "name"})
    합친["name"] = 옛.get("name") or 새.get("name")
    # 요약이 온 때(_screen_one 이 적는다)를 모르는 줄은 이제부터 센다 — 오래 막히면 표가 다른 원천을 먼저 쓴다(table.요약_묵음)
    합친.setdefault("info_at", time.time())
    return 합친


#: 스크리닝 한 줄을 내는 셈의 판 — 셈을 고치면 올린다. **야후 요약(info)이 온 줄에만** 찍는다. 옛 판 줄이 많은 사진은 요약이
#: 되는 대로 새로 찍는다(그동안은 그 사진으로 답한다). 2(2026-12-24): 해외 회사의 PBR·PSR·기업가치 배수(TSMC PBR 66배),
#: 배당수익률(ETF 0% · 0.3% 아래). 3: 2 는 요약이 막혀 시세만 온 줄에도 찍혀, 옛 셈의 값이 새 판 행세를 했다
스크리닝줄_판 = 3
#: 통째로 찍어 봤는데 한 줄도 못 받아(야후가 막혔다) 사진이 여전히 옛것이면 이만큼 쉬고 다시 — 안 쉬면 물을 때마다 시장 전체를
#: 다시 묻는다
SCREEN_FULL_RETRY = 1800
_통째_해본때: "dict[str, float]" = {}
#: 새 목록에서 빠진 종목(어제 거래대금 60위 안이던 ETF)의 줄도 받은 지 이만큼은 둔다. 서버가 막 떠 미국 시세표가 앞쪽
#: 몇백 곳뿐일 때 목록을 고르면 SCHD·JEPI 처럼 그 표에 아직 없는 ETF 의 줄이 통째로 사라졌다(운영, 2026-12-24)
SCREEN_ROW_KEEP = 86400


def _마지막_통째(줄들: list) -> float:
    """사진을 마지막으로 종목마다 통째로 받은 때 — 줄이 받은 때(scanned_at) 중 가장 늦은 것.
    가장 이른 것으로 하면 계속 못 받는 종목 하나 때문에 5분마다 시장 전체를 다시 받는다."""
    return max((float(r.get("scanned_at") or 0) for r in 줄들), default=0.0)


def _요약이_밀렸나(줄들: list) -> bool:
    """재무·배수가 옛 셈인 줄이 절반을 넘는데 이제 야후 요약이 되나 — 되면 6시간을 기다리지 않고 새로 찍는다. 막혀 있으면
    아니다: 다시 찍어도 1년 시세만 되풀이해 받는다"""
    if not 요약_되는중인가():
        return False
    return sum(r.get("v") != 스크리닝줄_판 for r in 줄들) * 2 > len(줄들)


def _시세_덮기(줄: dict, q: dict) -> None:
    """묶음 시세로 가격에 딸린 칸을 고친다. 재무(EPS·배당금·매출)는 그대로 두고 새 가격으로 다시 나눈다."""
    값 = _safe(q.get("price"))
    if not 값 or 값 <= 0:
        return
    옛값 = _safe(줄.get("price"))
    줄["price"] = round(값, 2)
    if (등락 := _safe(q.get("change_rate"))) is not None:
        줄["change_rate"] = round(등락, 2)
    if q.get("volume"):
        줄["volume"] = int(q["volume"])
    시총 = _safe(q.get("market_cap"))
    if 시총 and 시총 > 0:
        줄["market_cap"] = 시총
    elif 옛값 and 줄.get("market_cap"):
        줄["market_cap"] = round(줄["market_cap"] * 값 / 옛값)       # 주식 수는 그대로다
    if (고점 := _safe(줄.get("high_52w"))):
        고점 = max(고점, 값)
        줄["high_52w"], 줄["pct_from_52w_high"] = 고점, round((값 / 고점 - 1) * 100, 2)
    if (저점 := _safe(줄.get("low_52w"))):
        저점 = min(저점, 값)
        줄["low_52w"], 줄["pct_from_52w_low"] = 저점, round((값 / 저점 - 1) * 100, 2)
    if (연배당 := _safe(줄.get("dividend_rate"))) is not None:
        줄["dividend_yield"] = round(연배당 / 값 * 100, 2)
    if (매출 := _safe(줄.get("revenue"))) and 매출 > 0 and 줄.get("market_cap"):
        줄["ps_ratio"] = round(줄["market_cap"] / 매출, 2)
    # PER 은 EPS 가 시세와 같은 돈일 때만 다시 나눈다 — 해외 상장사의 EPS 는 장부 돈일 수 있다
    if 줄.get("currency") == 줄.get("fin_currency"):
        if (eps := _safe(줄.get("eps"))) and eps > 0:
            줄["per"] = round(값 / eps, 2)
        if (다음 := _safe(줄.get("forward_eps"))) and 다음 > 0:
            줄["forward_per"] = round(값 / 다음, 2)


def _다_쓴_메모리_돌려주기(까닭: str) -> None:
    """야후 응답을 풀어 담던 버퍼는 놓아도 OS 로 바로 안 돌아간다 — 큰 일을 끝내면 곧바로 돌려준다"""
    try:
        from app.core import memory
        memory.trim_native(label=까닭)
    except Exception:
        pass


def _사진_읽기(market: str) -> "tuple[list, float] | None":
    """DB 에 남겨 둔 사진. 없거나 너무 오래됐거나 못 읽으면 None."""
    try:
        from datetime import datetime
        from app.db.database import SessionLocal
        from app.models.stock import ScreeningSnapshot
        db = SessionLocal()
        try:
            줄 = db.query(ScreeningSnapshot).filter_by(market=market).first()
        finally:
            db.close()
        if not 줄 or not 줄.data or not 줄.fetched_at:
            return None
        지난초 = (datetime.utcnow() - 줄.fetched_at).total_seconds()
        if 지난초 > SCREEN_SNAPSHOT_MAX_AGE:
            return None
        return list(줄.data), time.time() - 지난초
    except Exception:
        return None


def _사진_남기기(market: str, 줄들: list) -> None:
    """사진을 DB 에 남긴다. 실패해도 조용히 — 메모리에는 이미 있다."""
    if not 줄들:
        return
    try:
        from datetime import datetime
        from app.db.database import SessionLocal
        from app.models.stock import ScreeningSnapshot
        깨끗 = [{k: (None if isinstance(v, float) and not math.isfinite(v) else v) for k, v in r.items()}
                for r in 줄들]
        db = SessionLocal()
        try:
            줄 = db.query(ScreeningSnapshot).filter_by(market=market).first()
            if 줄:
                줄.data, 줄.fetched_at = 깨끗, datetime.utcnow()
            else:
                db.add(ScreeningSnapshot(market=market, data=깨끗, fetched_at=datetime.utcnow()))
            db.commit()
        except Exception:
            db.rollback()
        finally:
            db.close()
    except Exception:
        pass


def _흐름_잇기(market: str, 줄들: list) -> None:
    """지난 사진의 줄에 붙여 둔 연간 흐름을 새 줄로 옮긴다. 시세는 30분마다 새로 받지만
    연간 재무는 분기마다 바뀌어 흐름_수명 동안 다시 물을 일이 없다 — 사진(DB 에도 남는다)이
    그 사이 보관함 노릇을 한다."""
    지난 = (_스크리닝_사진.get(market) or ([], 0.0))[0]
    있던 = {r.get("symbol"): r for r in 지난 if r.get("fin_at")}
    for r in 줄들:
        p = 있던.get(r.get("symbol"))
        if p and not r.get("fin_at"):
            for k in 흐름_칸:
                if k in p:
                    r[k] = p[k]


def 스크리닝_사진_비우기() -> None:
    """메모리와 DB 의 사진을 모두 버린다 (검사용). 뒤에서 찍던 것이 있으면 끝나기를 잠깐 기다린다 —
    안 그러면 앞 검사가 시작한 일이 다음 검사의 사진을 덮는다."""
    끝 = time.time() + 10
    while _스크리닝_새로찍는중 and time.time() < 끝:
        time.sleep(0.02)
    _스크리닝_사진.clear()
    _스크리닝_실패.clear()
    _통째_해본때.clear()
    try:
        from app.db.database import SessionLocal
        from app.models.stock import ScreeningSnapshot
        db = SessionLocal()
        try:
            db.query(ScreeningSnapshot).delete()
            db.commit()
        finally:
            db.close()
    except Exception:
        pass


#: 국내 코드 → 야후 꼬리 표. 종목 목록(ticker_service)이 바뀌면(DB·pykrx 로 새로 읽으면) 다시 만든다
_국내꼬리표: dict = {"목록": None, "표": {}}


def _국내꼬리(code6: str) -> str:
    """6자리 국내 코드의 야후 꼬리 — 코스닥이면 '.KQ', 그 밖(코스피·목록에 없는 종목)은 '.KS'.

    종목 목록은 'XXXXXX.KQ' 처럼 꼬리째 들고 있는데, 화면 몇 곳(스크리닝 표의 관심종목 담기 등)은
    꼬리 없이 6자리만 보낸다. 예전엔 그때 늘 '.KS' 를 붙여서, 코스닥 종목은 야후가 빈손을 줬다 —
    2년 시세·재무제표가 비어 퀀트의 모멘텀·성장 점수가 '—' 였다(사용자: "가치 모멘텀 ... 안나오는
    회사가 있어"). 목록을 읽는 것뿐이다 — 목록을 새로 받으러 가지 않는다."""
    try:
        from app.services.listings import ticker_service as T
        목록 = T._kr_db or T.KR_TICKERS_BUILTIN
    except Exception:
        목록 = None
    if 목록 is not _국내꼬리표["목록"]:
        표: dict = {}
        for r in 목록 or []:
            이름 = str(r.get("s") or "")
            코드 = str(r.get("c") or 이름.split(".")[0])
            if 이름.endswith(".KQ") or str(r.get("x") or "").upper() == "KOSDAQ":
                표[코드] = ".KQ"
            elif 이름.endswith(".KS"):
                표[코드] = ".KS"
        # 스크리닝 국내 목록 — 종목 목록을 못 읽었을 때도 이것만큼은 맞힌다
        for 이름 in KOSPI_SYMBOLS + KOSDAQ_SYMBOLS:
            코드, _, 꼬리 = 이름.partition(".")
            표.setdefault(코드, f".{꼬리}")
        _국내꼬리표.update(목록=목록, 표=표)
    return _국내꼬리표["표"].get(code6, ".KS")


def _resolve_kr_symbol(symbol: str, market: str) -> str:
    """한국 종목코드에 야후파이낸스 접미사 자동 부여 — 꼬리가 없으면 종목 목록에서 코스피·코스닥을 찾는다"""
    if "." in symbol:
        return symbol
    #: **지수에는 붙이지 않는다.** 지수 티커는 ^ 로 시작하고 그 자체가
    #  완성된 이름이다 — ^KS11(코스피), ^KQ11(코스닥). 여기에 .KS 를
    #  붙이면 '^KS11.KS' 라는 없는 종목이 되어 야후가 빈손을 준다.
    #  그러면 벤치마크 '코스피' 와 한국 ETF 의 '확장' 이 오류 하나 없이
    #  조용히 사라진다 — 화면에는 고를 수 있게 떠 있는데 고르면 안 나온다.
    if symbol.startswith("^"):
        return symbol
    if market == "KQ":
        return f"{symbol}.KQ"
    return f"{symbol}{_국내꼬리(symbol)}"


class YFinanceService:
    def get_stock_price(self, symbol: str, market: str = "US") -> dict:
        if market == "KR":
            symbol = _resolve_kr_symbol(symbol, "KS")

        ck = f"price:{symbol}"
        cached = cache.get(ck)
        if cached:
            return cached

        ticker = yf.Ticker(symbol)
        currency = "KRW" if market == "KR" else "USD"

        # 1차: fast_info (가장 빠르고 IP 차단에 강함)
        curr = prev = high = low = open_ = volume = market_cap = None
        name = symbol
        try:
            fi = ticker.fast_info
            curr     = _safe(getattr(fi, "last_price",       None))
            prev     = _safe(getattr(fi, "previous_close",   None))
            high     = _safe(getattr(fi, "day_high",         None))
            low      = _safe(getattr(fi, "day_low",          None))
            open_    = _safe(getattr(fi, "open",             None))
            # 일일 거래량 우선, 없으면 3개월 평균으로 폴백
            volume   = int(
                getattr(fi, "last_volume", None) or
                getattr(fi, "three_month_average_volume", 0) or 0
            )
            market_cap = int(getattr(fi, "market_cap",       0) or 0)
            w52h     = _safe(getattr(fi, "year_high",        None))
            w52l     = _safe(getattr(fi, "year_low",         None))
            currency = getattr(fi, "currency", currency) or currency
        except Exception:
            w52h = w52l = None

        # 2차: history (fast_info 실패 또는 curr=None 시)
        if not curr:
            try:
                hist = ticker.history(period="5d")
                closes = hist["Close"].dropna() if len(hist) > 0 else pd.Series(dtype=float)
                if len(closes) >= 2:
                    prev = float(closes.iloc[-2])
                    curr = float(closes.iloc[-1])
                elif len(closes) == 1:
                    curr = float(closes.iloc[-1])
                if len(hist) > 0:
                    last = hist.iloc[-1]
                    open_  = open_  or _safe(last.get("Open"))
                    high   = high   or _safe(last.get("High"))
                    low    = low    or _safe(last.get("Low"))
                    volume = volume or int(last.get("Volume", 0) or 0)
            except Exception:
                pass

        # 3차: info — price 없을 때만 (속도 최적화: fast_info/history로 price 확보 시 스킵)
        info: dict = {}
        if not curr:
            try:
                info = ticker.info or {}
                curr     = _safe(info.get("regularMarketPrice") or info.get("currentPrice"))
                prev     = prev     or _safe(info.get("regularMarketPreviousClose") or info.get("previousClose"))
                high     = high     or _safe(info.get("regularMarketDayHigh"))
                low      = low      or _safe(info.get("regularMarketDayLow"))
                open_    = open_    or _safe(info.get("regularMarketOpen"))
                daily_vol = int(info.get("regularMarketVolume") or info.get("volume") or 0)
                volume   = daily_vol if daily_vol > 0 else volume
                market_cap = market_cap or int(info.get("marketCap") or 0)
                w52h     = w52h     or _safe(info.get("fiftyTwoWeekHigh"))
                w52l     = w52l     or _safe(info.get("fiftyTwoWeekLow"))
                currency = info.get("currency", currency) or currency
            except Exception:
                pass
        # name: .info 결과 또는 stale 캐시에서 보완
        name = info.get("longName") or info.get("shortName") or (cache.get_stale(ck) or {}).get("name") or symbol

        if not curr:
            stale = cache.get_stale(ck)
            return stale if stale else {"symbol": symbol, "price": None, "change": 0, "change_rate": 0, "currency": currency}

        curr = round(curr, 2)
        change      = round(curr - prev, 2) if prev else 0
        change_rate = round(change / prev * 100, 2) if prev else 0

        result = _clean({
            "symbol":      symbol,
            "name":        name,
            "price":       curr,
            "prev_close":  round(prev, 2) if prev else None,
            "change":      change,
            "change_rate": change_rate,
            "open":        round(open_, 2) if open_ else None,
            "high":        round(high,  2) if high  else None,
            "low":         round(low,   2) if low   else None,
            "volume":      volume,
            "amount":      int(curr * volume) if curr and volume else 0,
            "market_cap":  market_cap,
            "currency":    currency,
            "week52_high": round(w52h, 2) if w52h else None,
            "week52_low":  round(w52l, 2) if w52l else None,
            "dividend_yield": _배당수익률(info, curr),
            "per":         _safe(info.get("trailingPE")),
            "pbr":         _safe(info.get("priceToBook")),
            "eps":         _safe(info.get("trailingEps")),
            "beta":        _safe(info.get("beta")),
        })
        cache.set(ck, result, PRICE_TTL)
        return result

    def _resample_nday(self, hist, n: int, is_kr: bool = False) -> list:
        """1일봉 DataFrame을 N일봉으로 리샘플링"""
        rule = f"{n}B"  # N 영업일 단위 (Business Day)
        rs = hist.resample(rule).agg({
            "Open":   "first",
            "High":   "max",
            "Low":    "min",
            "Close":  "last",
            "Volume": "sum",
        }).dropna(subset=["Close"])
        def _rp(v): return int(round(float(v))) if is_kr else round(float(v), 2)
        return _봉목록(rs, _rp, _일자들(rs.index))

    def get_ohlcv(self, symbol: str, period: str = "1y", interval: str = "1d", market: str = "US") -> list:
        if market == "KR":
            symbol = _resolve_kr_symbol(symbol, "KS")
        ck = f"ohlcv:{symbol}:{period}:{interval}"
        cached = cache.get(ck)
        if cached:
            return cached
        # 같은 종목의 더 긴 일봉이 담겨 있으면 잘라 쓴다 — 차트(전체)·가치 위치(5년)·퀀트(2년)가 같은 종목의 일봉을
        # 기간만 다르게 따로 받았다(점검). 일봉은 기간이 달라도 같은 날은 같은 값이다
        if interval == "1d" and (잘린것 := _긴_일봉에서(symbol, period)) is not None:
            return 잘린것
        # 같은 것을 동시에 두 번 받지 않는다 — 탭 여럿·사람 여럿이 같은 차트를 한꺼번에 연다. 뒷사람은 앞사람이
        # 받은 것을 쓴다(core/겹침)
        return 한번만_스레드(ck, lambda: self._ohlcv_받기(symbol, period, interval, market, ck))

    def _ohlcv_받기(self, symbol: str, period: str, interval: str, market: str, ck: str) -> list:
        if cached := cache.get(ck):             # 기다리는 사이 앞사람이 담았다
            return cached

        # N일봉 (3d/10d/30d/60d) — 1d 데이터 fetch 후 리샘플링
        NDAY_MAP = {"3d": 3, "10d": 10, "30d": 30, "60d": 60}
        is_kr = market == "KR"
        if interval in NDAY_MAP:
            n = NDAY_MAP[interval]
            hist = _야후일봉(symbol, period="max", interval="1d", auto_adjust=False)
            if hist is None:
                return []
            hist = hist.dropna(subset=["Close"])
            if hist.empty:
                return []
            if hist.index.tz is not None:
                hist.index = hist.index.tz_convert("Asia/Seoul").tz_localize(None) if is_kr else hist.index.tz_localize(None)
            result = self._resample_nday(hist, n, is_kr=is_kr)
            cache.set(ck, result, OHLCV_TTL)
            return result

        is_intraday = interval in ("1m","2m","5m","15m","30m","60m","90m","1h")
        yf_period = PERIOD_MAP.get(period, "5d" if is_intraday else "1y")
        # 실제 종가(auto_adjust=False) 사용 — 배당 조정 종가와의 불일치 방지
        # (yfinance 기본값 auto_adjust=True는 배당을 반영해 과거 종가를 깎아내려
        #  실제 거래된 가격과 달라짐 — 오래된 데이터일수록 오차가 커짐)
        if period in 날짜로받는기간 and not is_intraday:
            #: 야후의 기간 이름은 10y 다음이 max(상장 이후 전부)뿐이다. 10년 백테스트는 앞의 400일 워밍업 때문에
            #  10y 를 넘어 max 를 받았다 — 미국 대형주는 수십 년치(코카콜라 1962년부터)라 쓸 몫의 몇 배였다.
            #  시작 날짜로 그만큼만 받는다(max 도 시작 날짜도 야후에 시간대를 한 번 묻는 것은 같다)
            시작 = (pd.Timestamp.today().normalize() - pd.Timedelta(days=날짜로받는기간[period])).strftime("%Y-%m-%d")
            hist = _야후일봉(symbol, start=시작, interval=interval, auto_adjust=False)
        else:
            hist = _야후일봉(symbol, period=yf_period, interval=interval, auto_adjust=False)
        # 없는 종목은 빈 목록 — 예전에는 빈 표의 시간대(tz)를 읽다 터져, 부른 쪽이 이를 '받다가 실패' 로 읽었다
        # (주가예측이 없는 종목에 '잠시 뒤 다시 해 주세요' 503 을 냈다). 받다가 실패는 지금도 예외다
        if hist is None:
            return []
        hist = hist.dropna(subset=["Close"])
        if hist.empty:
            return []
        # 타임존 제거
        if hist.index.tz is not None:
            hist.index = hist.index.tz_convert("Asia/Seoul").tz_localize(None) if is_kr else hist.index.tz_localize(None)
        def _rp(v): return int(round(float(v))) if is_kr else round(float(v), 2)
        # 분봉은 datetime, 일봉 이상은 date만
        날짜들 = [str(t)[:19] for t in hist.index] if is_intraday else _일자들(hist.index)
        result = _봉목록(hist, _rp, 날짜들)
        # 분봉은 1분만 — 예전엔 일봉과 같이 6시간을 들고 있어, 장중 분봉 차트가 몇 시간 전에서 멈춰 있었다(점검).
        # 라우트(/ohlcv)가 응답을 따로 짧게 담아 두므로 여기서 길게 들 이유도 없다
        cache.set(ck, result, 분봉_TTL if is_intraday else OHLCV_TTL)
        return result

    def get_fundamentals(self, symbol: str, market: str = "US") -> dict:
        if market == "KR":
            symbol = _resolve_kr_symbol(symbol, "KS")
        # 자기 전용 키를 쓴다.
        #
        # 예전에는 `fund:{symbol}` 에 썼는데, 그건 fundamentals_service 가
        # "네이버로 보완까지 끝낸 값" 을 담는 공유 키다. 여기서 야후 단독
        # 결과를 그 키에 박으면, /fundamentals 가 그걸 먼저 읽고 그대로
        # 돌려준다(fundamentals_service 의 `if fresh := cache.get(ck)`).
        # 네이버 보완 경로(_fetch_fund)는 영영 안 돈다.
        #
        # 국내 종목은 야후에 trailingEps 가 없는 경우가 많아, 그 상태로
        # 기본정보 EPS 가 끝까지 빈다. 게다가 stale 도 '있음' 으로 치므로
        # 한 번 오염되면 스스로 유지된다.
        #
        # 얄궂게도 _fetch_fund 자신이 이 함수를 부른다 — 즉 정식 경로조차
        # 자기가 곧 병합해 덮을 키를 먼저 야후 단독값으로 쓰고 있었다.
        ck = f"fund_yf:{symbol}"
        cached = cache.get(ck)
        if cached:
            return cached
        try:
            info = yf.Ticker(symbol).info
        except Exception:
            stale = cache.get_stale(ck)
            return stale if stale else {}
        # 국내 종목의 PER·PBR·EPS·BPS 는 여기서 채우지 않는다 — fundamentals_service._fetch_fund 가 네이버 값으로 덮는다.
        #
        # 예전엔 야후에 PER 이 없으면 KRX 에 오늘부터 열흘을 거슬러 하루씩 물었다. 그런데 KRX 는 이제 로그인을
        # 요구해 언제나 403 이다(실측 12/23: 날마다 0.3~0.8초, 한 번도 값을 못 받음). 코스닥 종목을 처음 열 때
        # 가치위치·퀀트점수·투자의견이 이 헛걸음 열 번을 기다렸다(서버의 느린 CPU 로 13~16초).
        def _pct(key, max_abs=None):
            v = info.get(key)
            if not v:
                return None
            val = round(float(v) * 100, 2)
            # 비현실적인 값 제거
            if max_abs and abs(val) > max_abs:
                return None
            return val

        시세 = _safe(info.get("currentPrice") or info.get("regularMarketPrice"))

        # yfinance가 EV/PEG 계열을 직접 제공하지 않는 경우(국내 종목 등)
        # 시가총액·부채·현금·EBITDA·매출·EPS성장률로 자체 계산해 보완
        per_val = _safe(info.get("trailingPE"))
        ev = _safe(info.get("enterpriseValue"))
        if ev is None:
            mc = _safe(info.get("marketCap"))
            debt = _safe(info.get("totalDebt"))
            cash = _safe(info.get("totalCash"))
            if mc is not None and (debt is not None or cash is not None):
                ev = mc + (debt or 0) - (cash or 0)

        ev_ebitda = _safe(info.get("enterpriseToEbitda"))
        if ev_ebitda is None:
            ebitda = _safe(info.get("ebitda"))
            if ev and ebitda:
                ev_ebitda = round(ev / ebitda, 2)

        ev_revenue = _safe(info.get("enterpriseToRevenue"))
        if ev_revenue is None:
            total_revenue = _safe(info.get("totalRevenue"))
            if ev and total_revenue:
                ev_revenue = round(ev / total_revenue, 2)

        # 야후 제공값(5년 기준 EPS 성장률 기반)만 사용 — 1년 성장률(earningsGrowth) 기반
        # 자체 추정은 기준 연수가 달라 일관성이 깨지므로 제거. 야후 값이 없으면
        # quant_score.collect_quant_metrics가 재무제표 다년치 EPS로 5년 기준으로 보완한다.
        peg = _safe(info.get("trailingPegRatio")) or _safe(info.get("pegRatio"))

        result = _clean({
            "per":          per_val,
            "forward_per":  _safe(info.get("forwardPE")),
            "peg":          peg,
            "pbr":          _safe(info.get("priceToBook")),
            "psr":          _safe(info.get("priceToSalesTrailing12Months")),
            "pcr":          _safe(info.get("priceToFreeCashflows")) or _safe(info.get("priceToOperatingCashflows")),
            "ev_ebitda":    ev_ebitda,
            "ev_revenue":   ev_revenue,
            "roe":          _pct("returnOnEquity", max_abs=200),  # 200% 초과는 이상치
            "roa":          _pct("returnOnAssets", max_abs=100),
            "gross_margin": _pct("grossMargins", max_abs=100),
            "op_margin":    _pct("operatingMargins", max_abs=100),
            "net_margin":   _pct("profitMargins", max_abs=100),
            "eps":          _safe(info.get("trailingEps")),
            "forward_eps":  _safe(info.get("forwardEps")),
            "bps":          _safe(info.get("bookValue")),
            "dividend_yield": _배당수익률(info, 시세),
            "payout_ratio": _pct("payoutRatio", max_abs=500),
            "debt_ratio":   _safe(info.get("debtToEquity")),
            "current_ratio":_safe(info.get("currentRatio")),
            "quick_ratio":  _safe(info.get("quickRatio")),
            "beta":         round(float(info.get("beta")), 2) if info.get("beta") else None,
            "week52_high":  _safe(info.get("fiftyTwoWeekHigh")),
            "week52_low":   _safe(info.get("fiftyTwoWeekLow")),
            "ma50":         _safe(info.get("fiftyDayAverage")),
            "ma200":        _safe(info.get("twoHundredDayAverage")),
            "market_cap":        info.get("marketCap"),
            "enterprise_value":  ev,
            "shares_outstanding":info.get("sharesOutstanding"),
            "float_shares":      info.get("floatShares"),
            "sector":      _SECTOR_KO.get(info.get("sector",""), info.get("sector")),
            "industry":    _INDUSTRY_KO.get(info.get("industry",""), info.get("industry")),
            "description": info.get("longBusinessSummary") or info.get("description") or "",
            # 컨센서스
            "target_price_mean": _safe(info.get("targetMeanPrice")),
            "target_price_high": _safe(info.get("targetHighPrice")),
            "target_price_low":  _safe(info.get("targetLowPrice")),
            "recommendation":    info.get("recommendationKey") or info.get("recommendation"),
            "analyst_count":     info.get("numberOfAnalystOpinions"),
            #: 장부 돈이 달러가 아니어서 비율을 바꿔 낸 회사의 장부 돈('TWD'). 이 칸이 없는 기록은 고치기 전에 담은 것이다
            "fin_fx": 장부돈 if (장부돈 := info.get("financialCurrency")) and 장부돈 != (info.get("currency") or 장부돈) else None,
            **바로잡은_비율(info, 시세, self._장부환율(info), self._자본찾기(symbol)),
        })
        cache.set(ck, result, FUND_TTL)
        return result

    def get_market_index(self, index_name: str) -> dict:
        ck = f"idx:{index_name}"
        cached = cache.get(ck)
        if cached:
            return cached
        symbol = INDEX_SYMBOLS.get(index_name, index_name)
        display_name = INDEX_NAMES.get(index_name, index_name)
        try:
            hist = yf.Ticker(symbol).history(period="5d")
            closes = hist["Close"].dropna()
        except Exception:
            stale = cache.get_stale(ck)
            return stale if stale else {"index": index_name, "name": display_name, "value": 0, "change": 0, "change_rate": 0}

        if len(closes) >= 2:
            prev = float(closes.iloc[-2])
            curr = float(closes.iloc[-1])
            change = curr - prev
            change_rate = (change / prev) * 100 if prev else 0
        elif len(closes) == 1:
            curr = float(closes.iloc[-1])
            change = change_rate = 0.0
        else:
            stale = cache.get_stale(ck)
            return stale if stale else {"index": index_name, "name": display_name, "value": 0, "change": 0, "change_rate": 0}

        result = _clean({
            "index": index_name,
            "name": display_name,
            "value": round(curr, 2),
            "change": round(change, 2),
            "change_rate": round(change_rate, 2),
        })
        cache.set(ck, result, INDEX_TTL)
        return result

    def get_index_ohlcv(self, index_name: str, period: str = "1y", interval: str = "1d") -> list:
        """지수 OHLCV 데이터 (연봉은 월봉 데이터를 리샘플링)"""
        yf_sym = INDEX_SYMBOLS.get(index_name, index_name)
        ck = f"idx_ohlcv:{index_name}:{period}:{interval}"
        if cached := cache.get(ck):
            return cached
        try:
            # 연봉은 yfinance 미지원 → 월봉으로 받아서 연간 리샘플링
            actual_interval = "1mo" if interval == "1y" else interval
            yf_period = "max" if interval == "1y" else PERIOD_MAP.get(period, "1y")
            hist = yf.Ticker(yf_sym).history(period=yf_period, interval=actual_interval)
            # 시가·고가·저가가 빈 봉이 섞이면 JSON 이 깨지고, 거래량이 빈 봉은 int(NaN) 으로 줄 전체를 잃었다(점검)
            hist = hist.dropna(subset=[c for c in ("Open", "High", "Low", "Close") if c in hist.columns])
            if "Volume" in hist.columns:
                hist["Volume"] = hist["Volume"].fillna(0)
            hist.index = hist.index.tz_localize(None)

            if interval == "1y":
                hist = hist.resample("YE").agg({
                    "Open": "first", "High": "max", "Low": "min",
                    "Close": "last", "Volume": "sum"
                }).dropna()

            result = _봉목록(hist, lambda v: round(float(v), 2), _일자들(hist.index))
            cache.set(ck, result, OHLCV_TTL)
            return result
        except Exception:
            return cache.get_stale(ck) or []

    def _screen_one(self, symbol: str, market: str) -> dict | None:
        #: 종목 한 줄은 조건과 상관없이 똑같다. 그래서 **조건이 아니라 종목에**
        #  캐시를 건다. 스크리닝은 조건을 조금씩 바꿔 가며 여러 번 누르는
        #  화면인데, 조건마다 400종목을 야후에 다시 물으면 매번 수십 초다.
        ck = f"screen_row:{symbol}"
        if cached := cache.get(ck):
            return cached
        try:
            ticker = yf.Ticker(symbol)
            try:
                info = ticker.info or {}
            except Exception:
                # 요약이 막혔다(야후열쇠) — 시세로 내는 값은 낸다. 재무·배수는 지난 줄의 것을 잇는다(_줄_잇기)
                info = {}
            #: 1년 조금 넘게 받는다. 예전엔 2일치만 받아서 등락률밖에 못 냈고,
            #  화면의 RSI·52주 고저·1/3/12개월 수익률 필터는 값이 없어
            #  **걸기만 하면 결과가 0개**였다. 요청 수는 그대로 한 번이다.
            #  딱 1y 로 받으면 첫날이 '1년 전 오늘'보다 하루 늦게 잡혀
            #  1년 수익률이 늘 '모름'이 된다 — 그래서 여유를 둔다.
            hist = ticker.history(start=(pd.Timestamp.today() - pd.Timedelta(days=400)).strftime("%Y-%m-%d"))
            row = 스크리닝줄(symbol, market, info, hist, 환율=self._장부환율(info), 자본찾기=self._자본찾기(symbol))
        except Exception:
            return None
        if row:
            # 종목마다 받은 때 — 시장 전체를 언제 마지막으로 통째로 받았는지 여기서 안다(DB 사진에도 남는다)
            row["scanned_at"] = time.time()
            if _요약이_왔나(row):
                #: 요약이 온 때 — 막혀서 며칠 묵으면 스크리닝 표가 최근 재무로 낸 배수를 먼저 쓴다(table.요약_묵음)
                row["v"], row["info_at"] = 스크리닝줄_판, row["scanned_at"]
            cache.set(ck, row, SCREEN_ROW_TTL)
        return row

    def _장부환율(self, info: dict) -> Optional[float]:
        """장부 돈이 시세 돈과 다른 회사(TSMC·토요타…)만 '장부 돈 1 = 시세 돈 얼마'. 같으면 묻지 않는다"""
        장부, 시세 = info.get("financialCurrency"), info.get("currency")
        if not 장부 or not 시세 or 장부 == 시세:
            return None
        return self._환율(장부, 시세)

    def _자본찾기(self, 기호: str):
        """재무상태표의 자본을 달러로 물어 주는 함수(바로잡은_비율 의 자본찾기) — 부를 때만 묻는다. 못 받으면 None"""
        def 찾기() -> Optional[float]:
            from app.services.market import 야후재무
            try:
                금액, 돈 = 야후재무.지금자본(기호) or (None, None)
            except Exception:
                return None
            배 = 1.0 if 돈 == "USD" else self._환율(돈, "USD") if 돈 else None
            return 금액 * 배 if 금액 and 배 else None
        return 찾기

    def _환율(self, 원래: str, 바꿀: str) -> Optional[float]:
        """1 원래 = 바꿀 얼마. 하루 한 번만 묻는다 — 같은 돈을 쓰는 종목이 여럿이다"""
        ck = f"fx:{원래}{바꿀}"
        if (v := cache.get(ck)) is not None:
            return v
        try:
            종가 = yf.Ticker(f"{원래}{바꿀}=X").history(period="5d")["Close"].dropna()
            v = _safe(종가.iloc[-1]) if len(종가) else None
        except Exception:
            v = None
        if v is None or v <= 0:
            # 못 받았으면 지난 환율, 그것도 없으면 스크리닝이 들고 있는 환율(담지는 않는다 — 다음에 다시 묻는다)
            from app.services.screening.service import 달러환율
            return cache.get_stale(ck) or (달러환율(원래) if 바꿀 == "USD" else None)
        cache.set(ck, v, 86400)
        return v

    def screen_stocks(self, market: str, filters: dict) -> list:
        return [r for r in self.스크리닝_전체(market) if self._apply_filters(r, filters)]

    def _스크리닝_전체_새로(self, market: str, 흐름채우기: bool = False) -> list:
        """시장 전체를 새로 훑는다. 잠금을 잡은 쪽만 부른다.

        흐름채우기 — 연간 흐름이 없거나 오래된 종목을 조금(흐름_한번) 새로 받아 붙인다.
        뒤에서 새로 찍을 때만 한다 — 사진이 아예 없어 사람이 기다리는 때는 시세만 받는다."""
        _통째_해본때[market] = time.time()
        # 목록에 같은 종목이 두 번 적힌 곳이 있다(AMZN·NFLX·MRNA…).
        # 그대로 두면 결과에도 두 줄로 나온다.
        symbols = list(dict.fromkeys(스크리닝_종목들(market)))
        #: 처음 짓는 중이면 받는 대로 여기 쌓는다 — 화면이 다 받기 전에도 받은 줄부터 보여 준다
        짓기 = _스크리닝_짓기.get(market)
        if 짓기 is not None:
            짓기["전체"] = len(symbols)

        # 종목마다 묻는다(네트워크를 기다리는 일이라 몇 개씩 겹쳐서). 다만 겹치는 수만큼 야후 응답을
        # 풀어 담는 버퍼가 한꺼번에 쌓인다 — 0.15 CPU·512MB 서버라 넷만 겹치고, 한 번에 한 시장만,
        # 낮은 우선순위로 돈다(화면 요청이 먼저 CPU 를 쓰게). 메모리가 빠듯하면 남은 종목은 지난 줄로 둔다
        멈춤 = threading.Event()

        def 한종목(s: str):
            if 멈춤.is_set():
                return None
            if _메모리_빠듯함():
                if not 멈춤.is_set():
                    log.warning("메모리가 빠듯해 스크리닝 %s 받기를 멈춤 — 남은 종목은 지난 줄로", market)
                멈춤.set()
                return None
            return self._screen_one(s, market)

        받은것: dict = {}
        with _스크리닝_한시장씩:
            with ThreadPoolExecutor(max_workers=SCREEN_SCAN_WORKERS, initializer=_뒤로_미루기) as pool:
                일감 = {pool.submit(한종목, s): s for s in symbols}
                for 끝난 in as_completed(일감):
                    try:
                        r = 끝난.result()
                    except Exception:
                        r = None
                    받은것[일감[끝난]] = r
                    if 짓기 is not None:
                        if r:
                            짓기["줄들"].append(dict(r))
                        짓기["받은"] += 1

        def 보일이름(s: str) -> str:
            return s.rsplit(".", 1)[0] if s.endswith((".KS", ".KQ")) else s
        원래이름 = {보일이름(s): s for s in symbols}
        #: 야후가 잠깐 답을 못 한 종목은 지난 사진의 줄을 쓴다. 빼 버리면 다음에 찍을 때(30분)까지
        #  표에서 사라지고, 야후가 통째로 멈춘 때는 사진이 빈 목록이 되어 화면이 '맞는 종목이 없어요' 가 된다
        지난 = {r.get("symbol"): r for r in (_스크리닝_사진.get(market) or ([], 0.0))[0]}
        줄들 = []
        for s in symbols:
            새, 옛 = 받은것.get(s), 지난.get(보일이름(s))
            r = _줄_잇기(옛, 새) if 새 and 옛 else (새 or 옛)
            if r:
                # 줄은 종목마다 캐시된 것일 수 있다 — 흐름을 붙이기 전에 떼어 낸다(캐시를 건드리지 않게)
                줄들.append(dict(r))
        있는 = {보일이름(s) for s in symbols}
        줄들 += [dict(r) for 이름, r in 지난.items()
               if 이름 not in 있는 and time.time() - float(r.get("scanned_at") or 0) < SCREEN_ROW_KEEP]
        if not 줄들:
            # 한 줄도 못 받았다(야후가 막혔다). 빈 사진을 30분 동안 '맞는 종목이 없어요' 로 내놓지 않는다
            _스크리닝_실패[market] = time.time()
            return 줄들
        _흐름_잇기(market, 줄들)
        if 흐름채우기 and market != "ETF":
            self._흐름_채우기(줄들, 원래이름)
        _스크리닝_사진[market] = (줄들, time.time())
        _사진_남기기(market, 줄들)
        _다_쓴_메모리_돌려주기("스크리닝 시장 전체를 받은 뒤")
        return 줄들

    def _연간흐름_받기(self, symbol: str, 주식수: "float | None" = None) -> "dict | None":
        """한 종목의 연간 흐름. 못 물었으면 None(다음 차례에 다시), 받았는데 비었으면 {}"""
        try:
            return 연간흐름(yf.Ticker(symbol).income_stmt, 주식수)
        except Exception:
            return None

    def _흐름_채우기(self, 줄들: list, 원래이름: dict) -> int:
        """연간 흐름이 없거나 흐름_수명보다 오래된 종목을 시가총액이 큰 것부터 흐름_한번 곳까지,
        흐름_시간 안에서 받아 붙인다. 붙인 곳 수를 돌려준다."""
        지금 = time.time()
        고른 = sorted((r for r in 줄들 if 지금 - float(r.get("fin_at") or 0) > 흐름_수명 or _옛판흐름(r)),
                     key=lambda r: -(r.get("market_cap") or 0))[:흐름_한번]
        if not 고른:
            return 0

        def 하나(r):
            if time.time() - 지금 > 흐름_시간 or _메모리_빠듯함():
                return None                        # 시간이 다 됐거나 메모리가 빠듯하다 — 다음 차례에
            return self._연간흐름_받기(원래이름.get(r["symbol"], r["symbol"]), _어림주식수(r))

        with ThreadPoolExecutor(max_workers=2, initializer=_뒤로_미루기) as pool:
            받은것 = list(pool.map(하나, 고른))
        붙임 = 0
        for r, 흐름 in zip(고른, 받은것):
            if 흐름 is None:
                continue
            # 받았는데 비었어도(재무가 없는 종목) 받은 때는 남긴다 — 찍을 때마다 다시 묻지 않게
            r.update(흐름)
            r.setdefault("eps_basis", None)
            r["fin_at"], r["fin_v"] = 지금, 흐름_판      # 이 판으로 받았다는 표시 — 빈 흐름이어도(_옛판흐름)
            붙임 += 1
        return 붙임

    def 스크리닝_전체(self, market: str, 새로: bool = True) -> list:
        """시장 전체의 스크리닝 줄. **조건과 상관없이** 같다 — 조건은 그 뒤에 거른다.
        새로=False — 지난 사진만 돌려주고 새로 찍지 않는다(아무도 안 쓰는 동안 표만 다시 짓는 screening.원천_돌리기).

        예전에는 누를 때마다 300종목 넘게 줄을 다시 모았다. 종목마다 30분
        캐시가 있었지만, 30분이 지나거나 서버가 깨어나면(메모리가 빈다)
        다시 전부 야후에 물어 0.15 CPU 에서 수십 초를 기다렸다. 게다가
        여럿이 동시에 누르면 그 일을 각자 했다.

        · 마지막 결과(사진)를 들고 있다 — 서버가 깨도 쓸 수 있게 DB 에도.
        · 지났으면 그 사진으로 곧바로 답하고 새로 찍는 것은 뒤에서. 두 갈래다 —
          종목마다 통째로(재무·1년 시세)는 SCREEN_FULL_TTL(6시간)마다, 가격·등락·거래량·시가총액은
          묶음 시세로 SCREEN_PRICE_TTL(5분)마다. 예전엔 30분마다 통째로 받아 서버가 그 일에 붙잡혔다.
        · 사진이 아예 없으면(배포 직후·처음 여는 시장) 뒤에서 짓고 SCREEN_FIRST_WAIT 만 기다린다.
          그 안에 다 못 지었으면 받은 줄부터 돌려준다 — 화면은 '받는 중' 이라고 알리고 다시 묻는다.
          예전엔 다 지을 때까지(0.15 CPU 로 1~3분) 요청이 붙잡혀 표가 빈 채로 기다렸다.
          여럿이 동시에 눌러도 한 번만 짓는다."""
        있음 = _스크리닝_사진.get(market)
        if 있음 is None:
            있음 = _사진_읽기(market)
            if 있음 is not None:
                _스크리닝_사진[market] = 있음
        if not 새로:
            return 있음[0] if 있음 is not None else []
        if 있음 is not None:
            줄들, 찍은때 = 있음
            지금 = time.time()
            if ((지금 - _마지막_통째(줄들) > SCREEN_FULL_TTL or _요약이_밀렸나(줄들))
                    and 지금 - _통째_해본때.get(market, 0.0) > SCREEN_FULL_RETRY):
                self._스크리닝_뒤에서_새로(market)
            elif 지금 - 찍은때 > SCREEN_PRICE_TTL:
                self._스크리닝_뒤에서_새로(market, 시세만=True)
            return 줄들
        if self.스크리닝_못받음(market):
            return []
        # 사람이 기다리는 첫 사진에서는 연간 흐름을 받지 않는다 — 시세만 받아도 1~3분이다.
        # 짓기 시작한 요청만 잠깐 기다린다 — 짓는 동안 다시 묻는 요청(화면이 3초마다, 정렬을 바꿀 때)까지
        # 기다리게 하면 받는 동안 표가 굼떠진다
        if self._스크리닝_뒤에서_새로(market, 흐름채우기=False, 처음=True):
            if (짓기 := _스크리닝_짓기.get(market)) is not None:
                짓기["끝"].wait(SCREEN_FIRST_WAIT)
        if (다 := _스크리닝_사진.get(market)) is not None:
            return 다[0]
        짓기 = _스크리닝_짓기.get(market)
        return list(짓기["줄들"]) if 짓기 is not None else []

    def 스크리닝_짓는중(self, market: str) -> Optional[dict]:
        """사진이 없어 처음 짓는 중이면 {"done": 물어본 종목 수, "total": 전체 종목 수}, 아니면 None"""
        짓기 = _스크리닝_짓기.get(market)
        if 짓기 is None or _스크리닝_사진.get(market) is not None:
            return None
        return {"done": 짓기["받은"], "total": 짓기["전체"]}

    def 스크리닝_찍는중(self, market: str) -> bool:
        """뒤에서 사진을 새로 찍는 중인가(시세만이든 통째로든) — 다 찍으면 표의 가격이 바뀐다"""
        return market in _스크리닝_새로찍는중

    def 스크리닝_찍은때(self, market: str) -> Optional[float]:
        """지금 사진의 시세가 언제 것인가(유닉스 초) — 화면이 'N분 전 시세' 로 적는다"""
        있음 = _스크리닝_사진.get(market)
        return 있음[1] if 있음 is not None else None

    def 스크리닝_못받음(self, market: str) -> bool:
        """사진도 없는데 방금 지어 보니 한 줄도 못 받았다(야후가 막혔다) — 잠깐은 다시 짓지 않는다"""
        return (_스크리닝_사진.get(market) is None
                and time.time() - _스크리닝_실패.get(market, 0.0) < SCREEN_FAIL_COOLDOWN)

    def _스크리닝_뒤에서_새로(self, market: str, 흐름채우기: bool = True, 처음: bool = False,
                         시세만: bool = False) -> bool:
        """뒤에서 새로 찍기 시작했으면 True. 처음 — 사진이 없어서 짓는 것(그새 남이 다 지었으면 또 짓지 않는다).
        시세만 — 종목마다 받지 않고 묶음 시세로 가격에 딸린 칸만 고친다"""
        with _스크리닝_시작잠금:          # 보고-넣기 사이에 남이 끼면 시장 전체를 두 번 받는다
            if market in _스크리닝_새로찍는중 or (처음 and _스크리닝_사진.get(market) is not None):
                return False
            _스크리닝_새로찍는중.add(market)
            if _스크리닝_사진.get(market) is None:
                _스크리닝_짓기[market] = {"줄들": [], "받은": 0, "전체": 0, "끝": threading.Event()}

        def 끝내기():
            _스크리닝_새로찍는중.discard(market)
            if (짓기 := _스크리닝_짓기.pop(market, None)) is not None:
                짓기["끝"].set()

        def 일():
            try:
                with _스크리닝_잠금(market):
                    if 시세만:
                        self._스크리닝_시세_새로(market)
                    else:
                        self._스크리닝_전체_새로(market, 흐름채우기=흐름채우기)
            except Exception:
                pass                      # 못 찍었으면 지난 사진을 계속 쓴다
            finally:
                끝내기()

        try:
            from app.core.executor import background_executor
            background_executor.submit(일)
        except Exception:
            끝내기()
            return False
        return True

    def _스크리닝_시세_새로(self, market: str) -> list:
        """가격·등락·거래량·시가총액만 묶음 시세로 받아 사진에 덮는다 — 요청 몇 번이면 시장 전체다.
        재무·RSI·수익률은 종목마다 받는 쪽(SCREEN_FULL_TTL)에 맡긴다."""
        있음 = _스크리닝_사진.get(market)
        if 있음 is None:
            return []
        줄들 = [dict(r) for r in 있음[0]]
        시세 = self._묶음시세(줄들)
        for r in 줄들:
            if (q := 시세.get(r.get("symbol"))):
                _시세_덮기(r, q)
        _스크리닝_사진[market] = (줄들, time.time())
        _사진_남기기(market, 줄들)
        return 줄들

    def _묶음시세(self, 줄들: list) -> dict:
        """{표의 symbol: 시세}. 해외는 야후 묶음 시세(100곳씩), 국내는 네이버 가격만.
        막 받아 둔 시세(price:심볼 — 시세 갱신·관심종목 화면이 2분 단위로 채운다)는 다시 묻지 않는다."""
        import asyncio
        from app.services.market.price_fetcher import fetch_yf_quotes, fetch_naver_prices_light
        out: dict = {}
        해외: list = []
        국내: list = []
        for r in 줄들:
            s = r.get("symbol")
            if not s:
                continue
            q = cache.get(f"price:{s}")
            if q and q.get("price"):
                out[s] = q
            elif r.get("market") == "KR":
                국내.append(s)
            else:
                해외.append(s)

        async def 받기():
            for i in range(0, len(해외), 100):
                try:
                    out.update(await asyncio.wait_for(fetch_yf_quotes(해외[i:i + 100]), timeout=25))
                except Exception:
                    pass
            if 국내:
                try:
                    out.update(await asyncio.wait_for(fetch_naver_prices_light(국내, concurrency=8), timeout=30))
                except Exception:
                    pass

        try:
            asyncio.run(받기())
        except Exception:
            pass
        return out

    def _apply_filters(self, stock: dict, filters: dict) -> bool:
        for key, condition in filters.items():
            value = stock.get(key)
            #: 값이 없는 종목은 조건을 **통과시키지 않는다.** PER 10 이하를
            #  찾는데 PER 모르는 종목이 끼면 조건이 거짓말이 된다.
            if value is None:
                return False
            if "eq" in condition and value != condition["eq"]:
                return False
            if "min" in condition and value < condition["min"]:
                return False
            if "max" in condition and value > condition["max"]:
                return False
        return True


yf_service = YFinanceService()
