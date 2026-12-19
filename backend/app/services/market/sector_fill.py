"""종목의 업종(나스닥 영문 이름) 찾기 — 투자 대가의 업종별 비중과 미국 ETF 상위 종목의 섹터 묶음이 같이 쓴다.

사용자: "기타라고 표시되는 부분의 비중이 너무 많은 거 같아". 앱의 업종 분류(나스닥 종목 목록 — 스크리닝이 쓰는 것)는
해외 회사(캐나다·중국·유럽 ADR …)와 새로 상장한 회사의 업종을 비워 둔다. 2026-12-19 운영 서버에서 게이츠 재단의
23%(커네디언 내셔널 레일웨이 CNI 20.6%), 클라먼·펠츠의 7%(퍼거슨 FERG), 파브라이의 5%(카스피 KSPI), 버리의
19%(브루커 우선주 BRKRP — 우리 종목 DB 에 없는 우선주)가 그래서 '기타(분류 없음)' 였다.

차례대로 본다.
  1) 분류표에서 그 기호 — 꼴만 다른 것(BRK-B · BRK.B · BRK/B, 거래소 꼬리가 남은 NVDA.O)까지
  2) 나스닥이 업종을 비워 둔 잘 알려진 해외 회사·새로 상장한 회사 — 아래 보충표(바뀔 일이 드문 큰 회사만)
'Miscellaneous'(나스닥의 '기타')는 모르는 것으로 친다 — 보충표에 있으면 그것을 쓴다.
"""
from __future__ import annotations

#: 나스닥이 업종을 비워 둔 회사 — 나스닥 업종 이름으로 적는다(업종_한글 이 한글로 바꾼다). 분류표에 업종이 있으면
#: 그것이 먼저다(여기는 빈칸을 채울 뿐). 새 대가 보유에서 '기타' 가 크게 보이면 여기에 더한다
보충표: dict[str, str] = {
    # 캐나다
    "CNI": "Industrials", "CP": "Industrials", "WCN": "Industrials", "GFL": "Industrials", "TFII": "Industrials",
    "RBA": "Industrials", "TD": "Finance", "RY": "Finance", "BMO": "Finance", "BNS": "Finance", "CM": "Finance",
    "MFC": "Finance", "SLF": "Finance", "BN": "Finance", "BAM": "Finance", "BIP": "Utilities", "BEP": "Utilities",
    "BIPC": "Utilities", "BEPC": "Utilities", "ENB": "Energy", "TRP": "Energy", "CNQ": "Energy", "SU": "Energy",
    "CVE": "Energy", "IMO": "Energy", "CCJ": "Energy", "NTR": "Basic Materials", "FNV": "Basic Materials",
    "WPM": "Basic Materials", "AEM": "Basic Materials", "TECK": "Basic Materials", "SHOP": "Technology",
    "OTEX": "Technology", "CLS": "Technology", "QSR": "Consumer Discretionary", "MGA": "Consumer Discretionary",
    # 중남미
    "KOF": "Consumer Staples", "FMX": "Consumer Staples", "ABEV": "Consumer Staples", "AMX": "Telecommunications",
    "PBR": "Energy", "YPF": "Energy", "EC": "Energy", "VALE": "Basic Materials", "SQM": "Basic Materials",
    "CX": "Basic Materials", "ITUB": "Finance", "BBD": "Finance", "NU": "Finance", "BAP": "Finance", "GGAL": "Finance",
    "MELI": "Consumer Discretionary", "AERO": "Industrials", "PAC": "Industrials", "ASR": "Industrials",
    "OMAB": "Industrials",
    # 유럽
    "BUD": "Consumer Staples", "DEO": "Consumer Staples", "UL": "Consumer Staples", "BTI": "Consumer Staples",
    "RTO": "Industrials", "FERG": "Industrials", "CRH": "Basic Materials", "AMRZ": "Basic Materials",
    "ASML": "Technology", "SAP": "Technology", "ARM": "Technology", "ERIC": "Technology", "NOK": "Technology",
    "NVO": "Health Care", "AZN": "Health Care", "NVS": "Health Care", "SNY": "Health Care", "GSK": "Health Care",
    "SHEL": "Energy", "BP": "Energy", "TTE": "Energy", "EQNR": "Energy", "E": "Energy",
    "HSBC": "Finance", "UBS": "Finance", "BCS": "Finance", "LYG": "Finance", "ING": "Finance", "SAN": "Finance",
    "BBVA": "Finance", "DB": "Finance", "STLA": "Consumer Discretionary", "RACE": "Consumer Discretionary",
    "SPOT": "Telecommunications",
    # 아시아·그 밖
    "TSM": "Technology", "UMC": "Technology", "ASX": "Technology", "INFY": "Technology", "WIT": "Technology",
    "BIDU": "Technology", "NTES": "Technology", "BILI": "Technology", "LPL": "Technology",
    "BABA": "Consumer Discretionary", "PDD": "Consumer Discretionary", "JD": "Consumer Discretionary",
    "TCOM": "Consumer Discretionary", "YUMC": "Consumer Discretionary", "LI": "Consumer Discretionary",
    "NIO": "Consumer Discretionary", "XPEV": "Consumer Discretionary", "VIPS": "Consumer Discretionary",
    "HTHT": "Consumer Discretionary", "TAL": "Consumer Discretionary", "EDU": "Consumer Discretionary",
    "SE": "Consumer Discretionary", "CPNG": "Consumer Discretionary", "SONY": "Consumer Discretionary",
    "TM": "Consumer Discretionary", "HMC": "Consumer Discretionary", "TME": "Telecommunications",
    "CHT": "Telecommunications", "SKM": "Telecommunications", "KT": "Telecommunications", "BEKE": "Real Estate",
    "ZTO": "Industrials", "GRAB": "Industrials", "FUTU": "Finance", "MUFG": "Finance", "SMFG": "Finance",
    "MFG": "Finance", "HDB": "Finance", "IBN": "Finance", "KB": "Finance", "SHG": "Finance", "KSPI": "Finance",
    "PKX": "Basic Materials", "BHP": "Basic Materials", "RIO": "Basic Materials",
}

#: 업종이 아닌 이름 — 모르는 것으로 친다
_모름 = frozenset({"", "Miscellaneous"})


def 기호꼴들(sym: str) -> list[str]:
    """같은 종목의 여러 꼴 — BRK-B · BRK.B · BRK/B, 거래소 꼬리가 남은 NVDA.O → NVDA"""
    s = str(sym or "").strip().upper()
    if not s:
        return []
    return list(dict.fromkeys((s, s.replace(".", "-"), s.replace("-", "."), s.replace("/", "-"), s.replace("-", "/"),
                               s.replace(".", "/"), s.split(".")[0])))


def 분류업종(sym: str, 분류: dict) -> str | None:
    """분류표({기호: (업종, 산업, 나라)})에서 그 기호의 업종 — 꼴만 다른 것까지. 비었거나 'Miscellaneous' 면 None"""
    for k in 기호꼴들(sym):
        업종 = (분류.get(k) or ("",))[0]
        if 업종 not in _모름:
            return 업종
    return None


def 보충업종(sym: str) -> str | None:
    """나스닥이 업종을 비워 둔 회사의 업종(보충표) — 꼴만 다른 것까지"""
    for k in 기호꼴들(sym):
        if k in 보충표:
            return 보충표[k]
    return None


def 업종찾기(sym: str, 분류: dict) -> str | None:
    """분류표 → 보충표 차례로. 둘 다 모르면 None"""
    return 분류업종(sym, 분류) or 보충업종(sym)
