"""종목·지수 목록과 이름 — 스크리닝·백테스트가 쓰는 대표 종목, 업종 한글 이름, 국내 코드의 야후 꼬리(.KS·.KQ)."""
from __future__ import annotations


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
