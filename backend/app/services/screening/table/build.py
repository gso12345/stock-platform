"""표 짓기 — 기초(시세·시가총액·이름) + 원천(재무) + 종목별 야후 줄을 칸별로 합친다."""
from __future__ import annotations

import time

from app.core.lazy_modules import np, pd
from app.services.market import foreign_cap
from app.services.market import share_classes as 형제주식
from app.services.market.yf_service.screening_row import _도메인
from app.services.screening.names_ko import 국내업종_어림, 나라_이름, 산업_이름

from .cells import _글자, _나눔, _먼저, _목록, _수, _틀
from .columns import (
    _ETF_원천먼저,
    _원천먼저,
    _재무칸,
    _최근먼저칸,
    _흐름돈,
    글자칸,
    목록칸,
    숫자칸,
    시세만칸,
    업종_한글,
    요약_묵음,
    장부돈칸,
    최근칸,
    흐름해수,
)
from .corrections import (
    _ETF_시총,
    _시세주_EPS,
    _형제_SEC,
    _국내원주로,
    _네이버배당,
    _순이익_단위,
    _시총_달러로,
    _재무_잇기,
    _주당_주식수,
    _주식수_맞추기,
    배당_한도,
)
from .history import _국내재무, _연평균, _원천_흐름_설명, _전년대비, _흐름_달러로, 원천_흐름
from .table import 스크리닝표


def 원천에서_낸값(시장: str, idx: pd.Index, 가격: pd.Series, 시총: pd.Series, 원천: dict) -> dict:
    """원천(받은 날 기준)에서 지금 가격으로 다시 낸 칸들 → {칸: Series}"""
    낸: dict[str, pd.Series] = {}

    def 둠(칸, *값들):
        s = _먼저(idx, *값들)
        if s.notna().any():
            낸[칸] = s

    if 시장 == "KR":
        krx, 네이버, dart = 원천.get("kr_krx"), 원천.get("kr_naver"), 원천.get("kr_dart")
        깃헙 = 원천.get("kr_git")
        eps = _먼저(idx, _수(krx, "eps", idx), _수(네이버, "eps", idx))
        bps = _먼저(idx, _수(krx, "bps", idx), _수(네이버, "bps", idx))
        dps = _수(krx, "dps", idx)
        선행eps = _수(네이버, "forward_eps", idx)
        # DART 의 순이익·자본으로 낸 PER·PBR 은 마지막 갈래 — 비지배지분까지 든 값이라 어림이다
        순이익d, 자본d = _수(dart, "net_income", idx), _수(dart, "equity", idx)
        둠("eps", eps)
        둠("per", _나눔(가격, eps), _수(krx, "per", idx), _수(네이버, "per", idx), _나눔(시총, 순이익d))
        둠("pbr", _나눔(가격, bps), _수(krx, "pbr", idx), _수(네이버, "pbr", idx), _나눔(시총, 자본d))
        둠("dividend_rate", dps)
        둠("dividend_yield", _나눔(dps, 가격, 100, 양수만=False) if dps is not None else None,
           _수(krx, "dividend_yield", idx), _수(네이버, "dividend_yield", idx))
        둠("forward_eps", 선행eps)
        둠("forward_per", _나눔(가격, 선행eps), _수(네이버, "forward_per", idx))
        if 선행eps is not None:
            둠("forward_eps_growth", ((선행eps / eps.where(eps > 0) - 1) * 100).round(1))
        # 1년 시세(야후 .KS·.KQ) — 주요 종목 밖의 1년 수익률·RSI, 네이버가 아직 안 준 52주 고저
        시세 = 원천.get("kr_px")
        for 칸 in ("return_1m", "return_3m", "return_1y"):
            둠(칸, _수(krx, 칸, idx), _수(깃헙, 칸, idx), _수(시세, 칸, idx))
        for 칸 in ("rsi",) + 시세만칸:
            둠(칸, _수(시세, 칸, idx))
        고점 = _먼저(idx, _수(네이버, "high_52w", idx), _수(시세, "high_52w", idx))
        저점 = _먼저(idx, _수(네이버, "low_52w", idx), _수(시세, "low_52w", idx))
        둠("high_52w", 고점)
        둠("low_52w", 저점)
        둠("pct_from_52w_high", ((가격 / 고점.where(고점 > 0) - 1) * 100).round(2))
        둠("pct_from_52w_low", ((가격 / 저점.where(저점 > 0) - 1) * 100).round(2))
        # 재무 — DART(연결 재무제표) → 네이버 연간 실적(DART 키가 없을 때 국내 재무는 여기서만 온다). 칸마다 한
        # 원천의 값끼리 낸다(DART 매출 ÷ 네이버 영업이익 처럼 섞지 않는다)
        재무들 = [_국내재무(dart, idx, 시총), _국내재무(네이버, idx, 시총, 비율칸=True)]
        for 칸 in ("revenue", "earnings", "operating_margin", "profit_margin", "roe", "roa", "debt_ratio", "ps_ratio"):
            둠(칸, *(재무.get(칸) for 재무 in 재무들))
    elif 시장 in ("US", "ETF"):
        sec = 원천.get("us_sec") if 시장 == "US" else None
        if sec is not None:
            def 지금(칸: str) -> pd.Series | None:
                """최근 1년·최근 분기 값(야후 재무로 채운 줄에만 있다 — sources.연간재무_줄), 없으면 마지막 회계연도"""
                새, 지난해 = _수(sec, f"{칸}_now", idx), _수(sec, 칸, idx)
                return 지난해 if 새 is None else _먼저(idx, 새, 지난해)
            매출, 순이익, 자본 = 지금("revenue"), _수(sec, "earnings", idx), 지금("equity")
            eps = _수(sec, "eps", idx)
            dps = _먼저(idx, *(v if v is None else v.where(v <= 가격 * 배당_한도)
                             for v in (원천.get("us_dps"), _수(sec, "dps", idx))))
            if 순이익 is not None and eps is not None:
                순이익 = _순이익_단위(순이익, eps, _수(sec, "revenue", idx), 가격, 시총, _수(sec, "foreign", idx))
            시세eps, 배율 = _시세주_EPS(sec, idx, 가격, 시총, 순이익, eps)
            주식수 = _주당_주식수(sec, idx, 가격, 시총)
            if (최근순이익 := _수(sec, "earnings_now", idx)) is not None:
                # 배율(해마다의 EPS 를 시세 1주로)은 위에서 회계연도끼리 냈다 — EPS 만 최근 1년으로
                순이익 = _먼저(idx, 최근순이익, 순이익)
                시세eps = _먼저(idx, (최근순이익 / 주식수).round(4), 시세eps)
            둠("revenue", 매출)
            둠("earnings", 순이익)
            둠("eps", 시세eps)
            둠("per", _나눔(가격, 시세eps))
            if 배율.notna().any():
                낸["_eps배율"] = 배율
            둠("pbr", _나눔(주식수 * 가격, 자본))
            둠("ps_ratio", _나눔(시총, 매출))
            둠("roe", _나눔(순이익, 자본, 100))
            둠("roa", _나눔(순이익, 지금("assets"), 100))
            둠("operating_margin", _나눔(지금("op_income"), 매출, 100))
            둠("profit_margin", _나눔(순이익, 매출, 100))
            둠("debt_ratio", _나눔(지금("liabilities"), 자본, 100))
            # 주당 배당을 모르면(야후 연간 재무 줄) 보통주에 나눠 준 돈 전부 × 시세 ÷ 시가총액 — EPS 처럼 시세 1주의 몫이 된다
            if (배당총액 := 지금("dividends")) is not None:
                dps = _먼저(idx, dps, (배당총액 * 가격 / 시총.where(시총 > 0)).round(4))
            둠("dividend_rate", dps)
            둠("dividend_yield", _나눔(dps, 가격, 100, 양수만=False))
            현금, 설비 = 지금("ocf"), 지금("capex")
            if 현금 is not None and 설비 is not None:
                둠("fcf", 현금 - 설비)
        elif 시장 == "ETF" and (dps := _수(원천.get("us_nv"), "dps", idx)) is not None:
            둠("dividend_rate", dps)
            둠("dividend_yield", _나눔(dps, 가격, 100, 양수만=False))
        # 1년 시세(야후 spark) — 주요 종목 밖의 52주 고저·수익률·RSI. ETF 는 미국·국내 ETF 를 함께 돈다(etf_px)
        시세 = 원천.get("us_px" if 시장 == "US" else "etf_px")
        if 시세 is not None:
            고점, 저점 = _수(시세, "high_52w", idx), _수(시세, "low_52w", idx)
            둠("high_52w", 고점)
            둠("low_52w", 저점)
            if 고점 is not None:
                둠("pct_from_52w_high", ((가격 / 고점.where(고점 > 0) - 1) * 100).round(2))
            if 저점 is not None:
                둠("pct_from_52w_low", ((가격 / 저점.where(저점 > 0) - 1) * 100).round(2))
            for 칸 in ("return_1m", "return_3m", "return_1y", "rsi") + 시세만칸:
                둠(칸, _수(시세, 칸, idx))
    return 낸


def _종류_묶기(df: pd.DataFrame, 상장이름: pd.Series | None) -> dict[str, list[str]]:
    """한 회사의 여러 종류 주식(알파벳 A·C …)을 한 줄로 — 사용자: "알파벳 A와 C같은 거는 합쳐야되는 거 아닌가?".
    대표(거래대금이 가장 큰 종류) 줄에 함께 상장된 종류(share_classes)를 적고 이름에서 종류를 뗀다('알파벳 Class A'
    → '알파벳'). 나머지 줄은 지우지 않고 _숨김 — 목록(결과)에만 안 나오고 관심종목·종목 상세(한줄)는 그대로 찾는다.
    → {대표: [대표, 나머지 …]}"""
    영문 = df["name_en"] if "name_en" in df.columns else pd.Series(None, index=df.index, dtype=object)
    가격 = df["price"] if "price" in df.columns else pd.Series(np.nan, index=df.index)
    양 = df["volume"] if "volume" in df.columns else pd.Series(np.nan, index=df.index)
    줄들 = [{"symbol": s, "name": n, "price": p, "volume": v}
            for s, n, p, v in zip(df.index, 영문.tolist(), 가격.tolist(), 양.tolist()) if isinstance(n, str)]
    상장 = 상장이름.dropna().to_dict() if 상장이름 is not None else {}
    묶음들 = 형제주식.묶기(줄들, 상장)
    if not 묶음들:
        return {}
    숨김 = 형제주식.숨길것(묶음들)
    df["_숨김"] = df.index.isin(list(숨김))
    df["share_classes"] = pd.Series([묶음들.get(s) for s in df.index], index=df.index, dtype=object)
    if "name" in df.columns:
        대표 = df.index.isin(list(묶음들))
        df.loc[대표, "name"] = df.loc[대표, "name"].map(형제주식.보일이름)
    return {대표: [s for s in 무리 if s != 대표] for 대표, 무리 in 묶음들.items()}


def 만들기(시장: str, 기초: list[dict], 풍부: list[dict], 원천: dict | None = None) -> 스크리닝표:
    """기초 줄(전 종목) ∪ 종목별 야후 줄 → 한 시장의 표. 원천은 service 가 들고 있는 것
    ({"kr_krx": DataFrame, "kr_naver": …, "kr_dart": …, "us_sec": …, "us_fin": …})"""
    원천 = 원천 or {}
    기, 풍 = _틀(기초), _틀(풍부)
    idx = 기.index.union(풍.index, sort=False)
    if not len(idx):
        return 스크리닝표(pd.DataFrame(columns=["symbol"]), 0)
    칸들: dict[str, pd.Series] = {}
    if 시장 == "US" and (재무 := _재무_잇기(원천.get("us_sec"), 원천.get("us_fin"))) is not None:
        원천 = {**원천, "us_sec": _형제_SEC(재무, 기, 풍, idx)}

    for 칸 in ("price", "change_rate", "volume", "market_cap"):
        칸들[칸] = _먼저(idx, _수(풍, 칸, idx), _수(기, 칸, idx))
    가격, 시총 = 칸들["price"], 칸들["market_cap"]
    시총바꿈: dict[str, str] = {}
    if 시장 == "US":
        시총, 시총바꿈, 고른수 = _주식수_맞추기(idx, 가격, 시총, 풍, 기, 원천)
        원천 = {**원천, "us_shares": {**(원천.get("us_shares") or {}), **고른수},
              "us_dps": _네이버배당(idx, 풍, 기, 원천)}
        시총, 달러로 = _시총_달러로(idx, 가격, 시총, 풍, 기, 원천)
        시총바꿈 |= 달러로
        칸들["market_cap"] = 시총
    elif 시장 == "ETF":
        칸들["market_cap"] = 시총 = _ETF_시총(idx, 가격, 시총, 칸들["volume"], 원천)
    # 상장한 해(나스닥) — 화면이 새로 상장한 종목에 '첫 연간 공시 전' 을 알린다(재무 칸이 비는 까닭)
    if (상장해 := _수(기, "ipo_year", idx)) is not None and 상장해.notna().any():
        칸들["ipo_year"] = 상장해
    낸 = 원천에서_낸값(시장, idx, 가격, 시총, 원천)
    # 4년 흐름 — 야후 줄에 흐름이 있으면 그 한 벌, 없으면 원천의 한 벌. 원천의 것은 해마다 숫자 칸으로
    # 들고, 화면에 보낼 줄에서만 목록으로 엮는다(_줄)
    끝해, 흐름매출, 흐름eps, 흐름순익 = 원천_흐름(시장, idx, 원천)
    # 장부 EPS 가 시세 1주의 것이 아닌 회사(ADR·다른 종류 주식)는 흐름도 시세 1주로 맞춘다(성장률은 그대로다)
    배율 = 낸.pop("_eps배율", None)
    if 배율 is not None:
        흐름eps = 흐름eps * np.where(np.isfinite(배율.to_numpy(dtype=float)), 배율.to_numpy(dtype=float), 1.0)[:, None]
    # EPS 를 주식 종류별로만 적는 회사(알파벳 A·B·C — SEC frames 에 EPS 가 없다)는 해마다 순이익 ÷ 지금 주식 수
    # (시가총액 ÷ 시세)로 어림한다 — 마지막 해는 표의 EPS(순이익 × 시세 ÷ 시가총액)와 같다
    어림eps = np.zeros(len(idx), dtype=bool)
    if 시장 == "US":
        with np.errstate(divide="ignore", invalid="ignore"):
            주식수 = (시총 / 가격.where(가격 > 0)).where(시총 > 0).to_numpy(dtype=float)
        어림eps = np.isnan(흐름eps).all(axis=1) & ~np.isnan(흐름순익).all(axis=1) & np.isfinite(주식수)
        if 어림eps.any():
            흐름eps = np.where(어림eps[:, None], 흐름순익 / np.where(어림eps, 주식수, 1.0)[:, None], 흐름eps)
    야후흐름 = (풍["fin_years"].reindex(idx).map(lambda v: _목록(v) is not None).to_numpy(dtype=bool)
              if "fin_years" in 풍.columns else np.zeros(len(idx), dtype=bool))
    if 시장 == "US" and "fin_currency" in 풍.columns:
        # 장부 돈이 달러가 아닌 회사(TSMC)는 원천(SEC — 달러로 바꾸고 ADR 1주로 맞춘 것)의 흐름이 있으면 그것을 쓴다
        해외야후 = 풍["fin_currency"].reindex(idx).map(lambda v: isinstance(v, str) and v != "USD")
        야후흐름 &= ~(해외야후.to_numpy(dtype=bool) & ~np.isnan(끝해))
    원천씀 = ~np.isnan(끝해) & ~야후흐름
    if 원천씀.any():
        낸["rev_cagr_3y"] = pd.Series(np.where(원천씀, _연평균(흐름매출), np.nan), index=idx)
        낸["eps_cagr_3y"] = pd.Series(np.where(원천씀, _연평균(흐름eps), np.nan), index=idx)
    최근재무 = _수(원천.get("us_sec"), "earnings_now", idx) if 시장 == "US" else None
    요약때 = _수(풍, "info_at", idx)
    묵음 = None if 최근재무 is None or 요약때 is None else 최근재무.notna() & (요약때 < time.time() - 요약_묵음)
    for 칸 in 숫자칸:
        if 칸 in 칸들:
            continue
        풍값 = _수(풍, 칸, idx)
        먼저 = 칸 in (_ETF_원천먼저 if 시장 == "ETF" else _원천먼저)
        값 = _먼저(idx, 낸.get(칸), 풍값) if 먼저 else _먼저(idx, 풍값, 낸.get(칸))
        if 묵음 is not None and 칸 in _최근먼저칸 and 칸 in 낸:
            값 = 값.where(~묵음, _먼저(idx, 낸[칸], 풍값))
        # 기초 줄이 준 값은 마지막 갈래 — 국내 ETF 목록(네이버)의 3개월 수익률. 주식의 기초 줄에는 이런 칸이 없다
        if (기값 := _수(기, 칸, idx)) is not None:
            값 = _먼저(idx, 값, 기값)
        if 값.notna().any():
            칸들[칸] = 값
    if 시장 == "US" and (재무 := 원천.get("us_sec")) is not None:
        # 해외 회사 — 야후가 달러 시가총액을 제 나라 돈 장부로 나눈 줄(TSMC PBR 67배·ASML 1,159배)이나 원주의 주당 장부가로
        # 나눈 줄(HSBC 6배), 다른 종류 주식의 주당 장부가로 나눈 줄(버크셔 B 0.001배)은 매출·자본으로 낸 값을 쓴다. 새로 받는
        # 줄은 야후 쪽에서 맞춰 온다(yf_service.바로잡은_비율) — 여기는 그 전에 담아 둔 줄과 그쪽에서 못 낸 줄이다. 음수
        # (자본잠식)는 그대로 둔다 — 배수가 아니라 상태다. 미국 회사는 최근 값으로 낸 때만 — 지난 회계연도의 것은 상장 전
        # 자본이거나(퀀티넘) 은행 매출의 한 갈래이기도 하다
        외국 = _수(재무, "foreign", idx)
        for 칸, 아래칸 in (("pbr", "equity_now"), ("ps_ratio", "revenue_now")):
            받은, 셈 = 칸들.get(칸), 낸.get(칸)
            if 받은 is None or 셈 is None:
                continue
            최근 = _수(재무, 아래칸, idx)
            믿음 = pd.Series(False, index=idx) if 외국 is None else 외국 > 0
            if 최근 is not None:
                믿음 |= 최근.notna()
            견줌 = 받은 / 셈.where(셈 > 0)
            어긋남 = 믿음 & (받은 > 0) & ((견줌 > foreign_cap.닻_배) | (견줌 < 1 / foreign_cap.닻_배))
            칸들[칸] = 받은.where(~어긋남.fillna(False), 셈)
        if 최근재무 is not None:
            칸들[최근칸] = 최근재무.notna().astype(float).where(최근재무.notna())
        if (야후 := 원천.get("us_fin")) is not None and len(야후):
            있음 = 야후.drop(columns=["at", "v", "fin_fx"], errors="ignore").notna().any(axis=1)
            돈 = 야후["fin_fx"] if "fin_fx" in 야후.columns else pd.Series(None, index=야후.index, dtype=object)
            칸들[장부돈칸] = 돈.where(돈.notna(), "USD").where(있음).reindex(idx)
        if "per" in 칸들 and "eps" in 칸들:
            칸들["per"] = 칸들["per"].where(~(칸들["eps"] <= 0))     # 적자인데 지난 이익으로 낸 PER 이 남은 줄(쿠팡 166배)
    if 시총바꿈 and "revenue" in 칸들:
        # 야후 줄의 P/S 는 그 나라 돈 시가총액을 달러 매출로 나눈 것이다(묶음 시세로 다시 나눌 때) — 고친 줄은 다시.
        # 매출을 모르면 그대로(그때는 묶음 시세가 다시 나누지 않았다 — 야후가 낸 P/S 다)
        다시 = _나눔(시총, 칸들["revenue"])
        그대로 = ~idx.isin(list(시총바꿈)) | 다시.isna().to_numpy()
        칸들["ps_ratio"] = 칸들.get("ps_ratio", pd.Series(np.nan, index=idx)).where(그대로, 다시)

    국내 = 시장 == "KR"
    for 칸 in 글자칸:
        if 칸 == "sector":
            # 국내는 KRX 업종('전기·전자') 갈래만 — 야후 업종('기술')과 갈래가 달라 섞으면 고르기 목록에 같은
            # 업종이 두 이름으로 나뉜다. KRX 가 막히면(로그인) 표준산업분류로 어림한 같은 이름의 업종.
            # 둘 다 없을 때만 야후 것
            값 = _먼저(idx, _글자(원천.get("kr_krx"), "sector", idx) if 국내 else None,
                     _글자(원천.get("kr_git"), "industry", idx, 국내업종_어림) if 국내 else None, 숫자=False)
            if not 값.notna().any():
                값 = _먼저(idx, _글자(기, 칸, idx, 업종_한글), _글자(풍, 칸, idx, 업종_한글), 숫자=False)
        elif 칸 == "industry":
            # 국내는 표준산업분류(한국어), 미국은 나스닥 분류 → 야후 — 영문은 모두 한국어로
            값 = _먼저(idx, _글자(원천.get("kr_git"), "industry", idx) if 국내 else None,
                     _글자(기, 칸, idx, 산업_이름), _글자(풍, 칸, idx, 산업_이름), 숫자=False)
        elif 칸 == "country":
            값 = _먼저(idx, _글자(기, 칸, idx, 나라_이름), _글자(풍, 칸, idx, 나라_이름), 숫자=False)
        elif 칸 == "domain":
            # 로고 — 국내는 KRX 기업 상세의 누리집(GitHub)으로 전 종목에
            값 = _먼저(idx, _글자(기, 칸, idx), _글자(풍, 칸, idx),
                     _글자(원천.get("kr_git"), "homepage", idx, _도메인) if 국내 else None, 숫자=False)
        elif 칸 == "name_en":
            # 영문 이름은 찾기에만 쓴다 — 야후 줄의 이름은 영문이다('samsung' 으로도 찾게). 야후 상세가
            # 막히면 이름 자리에 종목 코드가 오는데, 그건 영문 이름이 아니다
            야후이름 = _글자(풍, "name", idx)
            if 야후이름 is not None:
                야후이름 = 야후이름.where(야후이름 != idx.to_series(index=idx))
            값 = _먼저(idx, _글자(기, 칸, idx), _글자(풍, 칸, idx), 야후이름, 숫자=False)
        elif 칸 == "name" and 시장 in ("US", "ETF"):
            # 기초 줄이 없는 해외 종목(종목별 야후 줄만 — 배포 직후 시세표가 다 차기 전)도 한글 이름. 야후 이름은 영문이다
            from app.services.listings.ticker_service import ko_name
            한글 = pd.Series([ko_name(s) for s in idx], index=idx, dtype=object)
            값 = _먼저(idx, _글자(기, 칸, idx), 한글, _글자(풍, 칸, idx), 숫자=False)
        else:
            값 = _먼저(idx, _글자(기, 칸, idx), _글자(풍, 칸, idx), 숫자=False)
        if 값.notna().any():
            칸들[칸] = 값
    칸들.setdefault("market", pd.Series(시장, index=idx, dtype=object))
    if 시장 == "ETF":
        # 나라 — 기초 줄이 없는 ETF(종목별 야후 줄만)도 '해외·국내 ETF' 칩(국가 칸)으로 거른다. 배포·재시작 직후엔
        # 미국 시세표가 순위 사진(수백 곳)부터 다시 차서 SPY·QQQ 가 기초 줄에 없었다 — 나라가 비어 해외 ETF 가 4곳만 나왔다
        나라 = 칸들.get("country", pd.Series(None, index=idx, dtype=object))
        칸들["country"] = 나라.where(나라.notna(), 칸들["market"].map(lambda m: "대한민국" if m == "KR" else "미국"))
    for 칸 in 목록칸:
        if 칸 in 풍.columns:
            # 원천의 흐름을 쓰는 줄에는 야후 흐름을 두지 않는다(_줄 이 원천 흐름 위에 덮어쓴다)
            칸들[칸] = 풍[칸].reindex(idx).where(~pd.Series(원천씀, index=idx), None)
    if 시장 == "US":
        _흐름_달러로(칸들, idx, 원천.get("us_fx"))
    if "eps_basis" in 풍.columns:
        # 야후 흐름의 EPS 를 순이익 ÷ 지금 주식 수로 어림한 줄(yf_service.연간흐름 — 야후가 EPS 줄을 안 준다).
        # 원천(SEC) 흐름을 쓰는 줄은 그쪽 설명(_원천_흐름_설명)이 맞다. 이미 적힌 설명(달러로 바꿈)이 먼저다
        야후설명 = 풍["eps_basis"].reindex(idx).astype(object).where(~pd.Series(원천씀, index=idx), None)
        있던 = 칸들.get("eps_basis", pd.Series(None, index=idx, dtype=object)).astype(object)
        칸들["eps_basis"] = 있던.where(있던.notna(), 야후설명)
    # 전년 대비 성장률(퀀트) — 매출은 원천의 흐름(마지막 두 해), 순이익·영업이익은 원천의 지난해 값. 국내는 DART 에
    # 없는 종목을 네이버 연간 실적으로(그해·지난해를 한 원천에서 — 원천끼리 섞으면 해가 어긋난다)
    재무원들, 순칸, 영칸 = _재무칸.get(시장, ((), None, None))

    def 전년(칸: str) -> np.ndarray | None:
        값 = None
        for 원 in 재무원들:
            재무 = 원천.get(원)
            if 재무 is None:
                continue
            v = _전년대비(_수(재무, 칸, idx), _수(재무, f"{칸}_prev", idx))
            if v is not None:
                값 = v if 값 is None else np.where(np.isnan(값), v, 값)
        return 값
    for 칸, 값 in (("_rev_yoy", _전년대비(흐름매출[:, -1], 흐름매출[:, -2])),
                  ("_ni_yoy", 전년(순칸) if 순칸 else None), ("_op_yoy", 전년(영칸) if 영칸 else None)):
        if 값 is not None and np.isfinite(값).any():
            칸들[칸] = pd.Series(값, index=idx)
    if 원천씀.any():
        칸들["_흐름끝"] = pd.Series(np.where(원천씀, 끝해, np.nan), index=idx)
        for i in range(흐름해수):
            칸들[f"_rev{i}"] = pd.Series(np.where(원천씀, 흐름매출[:, i], np.nan), index=idx)
            칸들[f"_eps{i}"] = pd.Series(np.where(원천씀, 흐름eps[:, i], np.nan), index=idx)
        # 흐름의 돈은 그 흐름을 낸 곳의 돈이다(화면이 막대 설명에 쓴다)
        원천줄 = pd.Series(원천씀, index=idx)
        장부돈 = 칸들.get("fin_currency", pd.Series(None, index=idx, dtype=object))
        칸들["fin_currency"] = 장부돈.where(~원천줄, _흐름돈.get(시장))
        if 시장 == "US":
            _원천_흐름_설명(칸들, idx, 원천줄, 원천.get("us_sec"), 배율, 어림eps)
    if 시장 == "US" and 원천.get("kr_adr"):
        _국내원주로(칸들, idx, 원천["kr_adr"], 원천.get("us_fx"))

    df = pd.DataFrame(칸들, index=idx)
    df.index.name = "symbol"
    형제 = _종류_묶기(df, _글자(기, "_상장이름", idx)) if 시장 == "US" else {}
    # 찾기 — 티커·이름(한글)·영문 이름. 띄어쓰기·대소문자는 가리지 않는다('bank of' → Bank of America)
    찾기 = df.index.to_series().astype(str)
    for 칸 in ("name", "name_en"):
        if 칸 in df.columns:
            찾기 = 찾기 + "|" + df[칸].fillna("").astype(str)
    if 형제:
        # 묶은 줄은 함께 상장된 종류의 티커로도 찾는다('BRK-A' 를 치면 버크셔 줄)
        찾기 = 찾기 + df.index.to_series().map(lambda s: "|" + "|".join(형제[s]) if s in 형제 else "")
    df["_찾기"] = 찾기.str.replace(r"\s+", "", regex=True).str.lower()
    # 같은 글자가 수천 번 되풀이되는 칸은 범주형으로 — 글자를 한 벌만 든다(1만 줄에서 몇 MB)
    for 칸 in ("market", "exchange", "sector", "industry", "country", "currency", "fin_currency"):
        if 칸 in df.columns:
            df[칸] = df[칸].astype("category")
    # 기본 차례 — 시가총액 큰 것부터(같은 값끼리 세울 때 이 차례를 지킨다)
    if "market_cap" in df.columns:
        df = df.iloc[np.argsort(-df["market_cap"].fillna(-np.inf).to_numpy(), kind="stable")]
    return 스크리닝표(df, 기초수=len(기), 시총바꿈=시총바꿈)
