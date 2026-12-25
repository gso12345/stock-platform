"""표 짓기 — 기초(시세·시가총액·이름) + 원천(재무) + 종목별 야후 줄을 칸별로 합친다."""
from __future__ import annotations

import time

from app.core.lazy_modules import np, pd
from app.services.listings.us_listing import _버릴이름인가
from app.services.market import foreign_cap
from app.services.market import share_classes as 형제주식
from app.services.market.yf_service.screening_row import _도메인
from app.services.screening.names_ko import 국내업종_어림, 나라_이름, 산업_이름

from .cells import _글자, _나눔, _먼저, _목록, _수, _틀
from .columns import (
    _야후줄_안씀,
    _원천먼저,
    _재무칸,
    _주당이익칸,
    _최근먼저칸,
    _한뜻칸,
    _흐름돈,
    글자칸,
    목록칸,
    물음칸,
    베타_한도,
    속칸,
    숫자칸,
    업종_한글,
    요약_묵음,
    잠식칸,
    장부돈칸,
    최근칸,
    호가이익칸,
    흐름성장칸,
    흐름해수,
)
from .corrections import (
    _ETF_PER_고르기,
    _ETF_시총,
    _형제_SEC,
    _국내_시총,
    _국내원주로,
    _나라,
    _네이버배당,
    _시총_달러로,
    _우선주_채움,
    _재무_잇기,
    _주식수_맞추기,
)
from .history import _연평균, _원천_흐름_설명, _전년대비, _흐름_달러로, 원천_흐름
from .metrics import ETF_아는곳, PEG, _이익성장, 물은것, 원천에서_낸값
from .table import 스크리닝표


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


def _글자칸_값(칸: str, 시장: str, idx: pd.Index, 기: pd.DataFrame, 풍: pd.DataFrame, 원천: dict) -> pd.Series:
    """이름·업종·나라 같은 글자 칸 — 기초(국내 KRX 한글 이름, 미국 나스닥 분류) → 종목별 야후 줄 → 원천. 영문은 한국어로"""
    국내 = 시장 == "KR"
    깃헙 = 원천.get("kr_git") if 국내 else None
    if 칸 == "sector":
        # 국내는 KRX 업종('전기·전자') 갈래만 — 야후 업종('기술')과 갈래가 달라 섞으면 고르기 목록에 같은 업종이 두 이름으로
        # 나뉜다. KRX 가 막히면(로그인) 표준산업분류로 어림한 같은 이름의 업종. 둘 다 없을 때만 야후 것
        값 = _먼저(idx, _글자(원천.get("kr_krx"), 칸, idx) if 국내 else None,
                 _글자(깃헙, "industry", idx, 국내업종_어림), 숫자=False)
        if 값.notna().any():
            return 값
        return _먼저(idx, _글자(기, 칸, idx, 업종_한글), _글자(풍, 칸, idx, 업종_한글),
                   _글자(원천.get("us_fin"), 칸, idx, 업종_한글), 숫자=False)
    if 칸 == "industry":
        # 국내는 표준산업분류(한국어), 미국은 나스닥 분류 → 야후
        return _먼저(idx, _글자(깃헙, 칸, idx), _글자(기, 칸, idx, 산업_이름), _글자(풍, 칸, idx, 산업_이름),
                   _글자(원천.get("us_fin"), 칸, idx, 산업_이름), 숫자=False)
    if 칸 == "country":
        # 나스닥 목록에 나라가 없는 종목은 핀허브의 본사 나라
        return _먼저(idx, _글자(기, 칸, idx, 나라_이름), _글자(풍, 칸, idx, 나라_이름),
                   _글자(원천.get("us_fh"), 칸, idx, 나라_이름), 숫자=False)
    if 칸 == "domain":
        # 로고 — 국내는 KRX 기업 상세의 누리집(GitHub)으로 전 종목에
        return _먼저(idx, _글자(기, 칸, idx), _글자(풍, 칸, idx), _글자(깃헙, "homepage", idx, _도메인), 숫자=False)
    if 칸 == "name_en":
        # 영문 이름은 찾기에만 쓴다 — 야후 줄의 이름은 영문이다('samsung' 으로도 찾게). 야후 상세가 막히면 이름 자리에 종목
        # 코드가 오는데, 그건 영문 이름이 아니다
        야후이름 = _글자(풍, "name", idx)
        if 야후이름 is not None:
            야후이름 = 야후이름.where(야후이름 != idx.to_series(index=idx))
        return _먼저(idx, _글자(기, 칸, idx), _글자(풍, 칸, idx), 야후이름, 숫자=False)
    if 칸 == "name" and 시장 in ("US", "ETF"):
        # 기초 줄이 없는 해외 종목(종목별 야후 줄만 — 배포 직후 시세표가 다 차기 전)도 한글 이름. 야후 이름은 영문이다
        from app.services.listings.ticker_service import ko_name
        한글 = pd.Series([ko_name(s) for s in idx], index=idx, dtype=object)
        return _먼저(idx, _글자(기, 칸, idx), 한글, _글자(풍, 칸, idx), 숫자=False)
    return _먼저(idx, _글자(기, 칸, idx), _글자(풍, 칸, idx), 숫자=False)


def _전년(시장: str, idx: pd.Index, 원천: dict) -> dict[str, np.ndarray | None]:
    """전년 대비 순이익·영업이익 성장률(퀀트) — 그해와 지난해를 한 원천에서(원천끼리 섞으면 해가 어긋난다). 국내는 DART 에 없는
    종목을 네이버 연간 실적으로, 거기도 없으면 야후로"""
    순이익들, 영칸 = _재무칸.get(시장, ((), None))
    값들: dict[str, np.ndarray | None] = {"_ni_yoy": None, "_op_yoy": None}
    for 원, 순칸 in 순이익들:
        for 이름, 칸 in (("_ni_yoy", 순칸), ("_op_yoy", 영칸)):
            v = _전년대비(_수(원천.get(원), 칸, idx), _수(원천.get(원), f"{칸}_prev", idx))
            if v is not None:
                값들[이름] = v if 값들[이름] is None else np.where(np.isnan(값들[이름]), v, 값들[이름])
    return 값들


def _야후흐름_찬수(풍: pd.DataFrame, idx: pd.Index) -> np.ndarray:
    """종목별 야후 줄의 4년 흐름(매출·EPS)에 값이 몇 개 들었나 — 흐름이 없으면 0"""
    if "fin_years" not in 풍.columns:
        return np.zeros(len(idx), dtype=int)
    있음 = 풍["fin_years"].reindex(idx).map(lambda v: _목록(v) is not None).to_numpy(dtype=bool)
    수 = sum(풍[칸].reindex(idx).map(lambda v: sum(x is not None and x == x for x in _목록(v) or ())).to_numpy(dtype=int)
            for 칸 in ("rev_hist", "eps_hist") if 칸 in 풍.columns)
    return np.where(있음, 수, 0)


def _뒤에안묻는(시장: str, idx: pd.Index, 기: pd.DataFrame) -> np.ndarray | None:
    """야후가 못 준 값을 대신 묻는 원천에 묻지 않는 종목인가(metrics.물은것) — 해외 표의 우선주·워런트, ETF 표의 국내 ETF"""
    if 시장 == "US" and "name_en" in 기.columns:
        return 기["name_en"].reindex(idx).map(lambda v: isinstance(v, str) and _버릴이름인가(v)).to_numpy(dtype=bool)
    if 시장 == "ETF" and "market" in 기.columns:
        return (기["market"].reindex(idx) == "KR").to_numpy(dtype=bool)
    return None


def _자본잠식_가리기(칸들: dict, idx: pd.Index) -> None:
    """지금 자본이 0 이하인 회사를 적고(잠식칸) ROE 를 비운다 — 적자를 마이너스 자본으로 나누면 플러스가 된다(라스베이거스샌즈 207%).
    PBR 이 있으면 그것으로 가린다(야후·네이버의 최근 분기). 없으면 자본, 그것도 모르면 네이버의 부채비율(지난 회계연도 말)"""
    pbr, 자본, 부채 = (칸들.get(칸, pd.Series(np.nan, index=idx)) for 칸 in ("pbr", "_자본", "debt_ratio"))
    잠식 = (pbr < 0) | (pbr.isna() & ((자본 <= 0) | (자본.isna() & (부채 < 0))))
    if 잠식.any():
        칸들[잠식칸] = 잠식.astype(float).where(잠식)
        if "roe" in 칸들:
            칸들["roe"] = 칸들["roe"].where(~잠식)


def _요약보다_먼저(시장: str, idx: pd.Index, 풍: pd.DataFrame, 낸: dict, 재무: pd.DataFrame | None) -> dict[str, pd.Series]:
    """{칸: 종목별 야후 줄(요약)이 있어도 원천에서 낸 값을 먼저 쓸 종목들}. 요약은 여섯 시간마다 오지만 야후가 막으면 몇 주도 묵는다.

      _한뜻칸      최근 1년 실적(…_now)이 있으면 늘 — 요약은 뜻이 다르다
      _최근먼저칸   해외는 요약이 묵었을 때(요약_묵음). 국내는 요약이 더 새 분기의 것이 아니면 늘 — 요약의 국내 실적은 틀린 곳이 있다
                  (리노공업 1년 순이익 438억, 분기 넷을 더하면 1,685억이고 네이버의 EPS 도 그렇다)
      _주당이익칸   해외에서 야후 호가의 EPS 를 쓴 줄은 늘 — 요약의 것과 같은 값인데 날마다 새로 온다"""
    먼저: dict[str, pd.Series] = {}
    있음 = _수(재무, "earnings_now", idx)
    if 있음 is not None:
        있음 = 있음.notna()
        먼저.update(dict.fromkeys(_한뜻칸, 있음))
        묵음 = _먼저(idx, _수(풍, "info_at", idx)) < time.time() - 요약_묵음
        if 시장 == "KR":
            분기, 끝 = _먼저(idx, _수(풍, "quarter_end", idx)), _먼저(idx, _수(재무, "fin_end", idx))
            묵음 |= ~(분기 > 끝)
        먼저.update({칸: 있음 & 묵음 for 칸 in _최근먼저칸 - _한뜻칸})
    if (호가이익 := 낸.get(호가이익칸)) is not None:
        먼저.update({칸: 호가이익.notna() | 먼저.get(칸, False) for 칸 in _주당이익칸})
    return 먼저


def 만들기(시장: str, 기초: list[dict], 풍부: list[dict], 원천: dict | None = None) -> 스크리닝표:
    """기초 줄(전 종목) ∪ 종목별 야후 줄 → 한 시장의 표. 원천은 service 가 들고 있는 것
    ({"kr_krx": DataFrame, "kr_naver": …, "kr_dart": …, "us_sec": …, "us_fin": …})"""
    원천 = 원천 or {}
    기, 풍 = _틀(기초), _틀(풍부)
    idx = 기.index.union(풍.index, sort=False)
    if not len(idx):
        return 스크리닝표(pd.DataFrame(columns=["symbol"]), 0, 시장=시장)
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
              "us_dps": _네이버배당(idx, 풍, 기, 원천), "us_home": _나라(기, 풍, idx) == "United States"}
        시총, 달러로 = _시총_달러로(idx, 가격, 시총, 풍, 기, 원천)
        시총바꿈 |= 달러로
        칸들["market_cap"] = 시총
    elif 시장 == "KR":
        시총, 풍 = _국내_시총(idx, 가격, 시총, 기, 풍)
        칸들["market_cap"] = 시총
    elif 시장 == "ETF":
        칸들["market_cap"] = 시총 = _ETF_시총(idx, 가격, 시총, 칸들["volume"], 원천)
        if "per" in 풍.columns:
            # 야후 호가가 답한 ETF 는 거기 PER 이 없으면 없는 것이다 — 종목별 요약의 것은 묵은 곳이 있다(채권 ETF 인 AGG 가 121배)
            풍 = 풍.assign(per=풍["per"].where(~풍.index.isin(ETF_아는곳(원천.get("etf_info")))))
    # 상장한 해(나스닥) — 화면이 새로 상장한 종목에 '첫 연간 공시 전' 을 알린다(재무 칸이 비는 까닭)
    if (상장해 := _수(기, "ipo_year", idx)) is not None and 상장해.notna().any():
        칸들["ipo_year"] = 상장해
    낸 = 원천에서_낸값(시장, idx, 가격, 시총, 원천)
    # 4년 흐름 — 야후 줄의 한 벌과 원천의 한 벌 가운데 더 찬 것(같으면 야후 줄). 야후의 국내 줄에는 EPS 흐름이 없다. 원천의 것은
    # 해마다 숫자 칸으로 들고, 화면에 보낼 줄에서만 목록으로 엮는다(_줄)
    with np.errstate(divide="ignore", invalid="ignore"):
        주식수 = (시총 / 가격.where(가격 > 0)).where(시총 > 0).to_numpy(dtype=float)
    끝해, 흐름매출, 흐름eps, 어림eps = 원천_흐름(시장, idx, 원천, 주식수, 가격.to_numpy(dtype=float))
    # 장부 EPS 가 시세 1주의 것이 아닌 회사(ADR·다른 종류 주식)는 흐름도 시세 1주로 맞춘다(성장률은 그대로다)
    배율 = 낸.pop("_eps배율", None)
    if 배율 is not None:
        곱 = 배율.to_numpy(dtype=float)
        흐름eps = 흐름eps * np.where(np.isfinite(곱) & ~어림eps, 곱, 1.0)[:, None]
    야후수 = _야후흐름_찬수(풍, idx)
    야후흐름 = (야후수 > 0) & (야후수 >= (~np.isnan(흐름매출)).sum(axis=1) + (~np.isnan(흐름eps)).sum(axis=1))
    if 시장 == "US" and "fin_currency" in 풍.columns:
        # 장부 돈이 달러가 아닌 회사(TSMC)는 원천(SEC — 달러로 바꾸고 ADR 1주로 맞춘 것)의 흐름이 있으면 그것을 쓴다
        해외야후 = 풍["fin_currency"].reindex(idx).map(lambda v: isinstance(v, str) and v != "USD")
        야후흐름 &= ~(해외야후.to_numpy(dtype=bool) & ~np.isnan(끝해))
    원천씀 = ~np.isnan(끝해) & ~야후흐름
    if 원천씀.any():
        낸["rev_cagr_3y"] = pd.Series(np.where(원천씀, _연평균(흐름매출), np.nan), index=idx)
        낸["eps_cagr_3y"] = pd.Series(np.where(원천씀, _연평균(흐름eps), np.nan), index=idx)
    재무 = {"US": 원천.get("us_sec"), "KR": 원천.get("kr_fin")}.get(시장)
    원천먼저, 요약보다먼저 = _원천먼저[시장] | 흐름성장칸, _요약보다_먼저(시장, idx, 풍, 낸, 재무)
    for 칸 in 숫자칸:
        if 칸 in 칸들:
            continue
        풍값 = None if 칸 in _야후줄_안씀 else _수(풍, 칸, idx)
        값 = _먼저(idx, 낸.get(칸), 풍값) if 칸 in 원천먼저 else _먼저(idx, 풍값, 낸.get(칸))
        if 칸 in 요약보다먼저 and 칸 in 낸:
            값 = 값.where(~요약보다먼저[칸], _먼저(idx, 낸[칸], 풍값))
        # 기초 줄이 준 값은 마지막 갈래 — 국내 ETF 목록(네이버)의 3개월 수익률. 주식의 기초 줄에는 이런 칸이 없다
        if (기값 := _수(기, 칸, idx)) is not None:
            값 = _먼저(idx, 값, 기값)
        if 값.notna().any():
            칸들[칸] = 값
    칸들.update({칸: 낸[칸] for 칸 in (*속칸, 호가이익칸) if 칸 in 낸})
    칸들[물음칸] = 물은것(시장, idx, 풍, 원천, _뒤에안묻는(시장, idx, 기))
    if 시장 != "ETF":
        최근 = _먼저(idx, _수(재무, "earnings_now", idx)).notna()
        if (요약때 := _수(풍, "info_at", idx)) is not None:
            최근 |= 요약때 >= time.time() - 요약_묵음
        if 최근.any():
            칸들[최근칸] = 최근.astype(float).where(최근)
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
        if (야후 := 원천.get("us_fin")) is not None and len(야후):
            있음 = 야후.drop(columns=["at", "v", "fin_fx", "sector", "industry"], errors="ignore").notna().any(axis=1)
            돈 = 야후["fin_fx"] if "fin_fx" in 야후.columns else pd.Series(None, index=야후.index, dtype=object)
            칸들[장부돈칸] = 돈.where(돈.notna(), "USD").where(있음).reindex(idx)
    if 시총바꿈 and "revenue" in 칸들:
        # 야후 줄의 P/S 는 그 나라 돈 시가총액을 달러 매출로 나눈 것이다(묶음 시세로 다시 나눌 때) — 고친 줄은 다시.
        # 매출을 모르면 그대로(그때는 묶음 시세가 다시 나누지 않았다 — 야후가 낸 P/S 다)
        다시 = _나눔(시총, 칸들["revenue"])
        그대로 = ~idx.isin(list(시총바꿈)) | 다시.isna().to_numpy()
        칸들["ps_ratio"] = 칸들.get("ps_ratio", pd.Series(np.nan, index=idx)).where(그대로, 다시)
    if "per" in 칸들 and "eps" in 칸들:
        # 적자인데 지난 이익으로 낸 PER 이 남은 줄(쿠팡 166배). EPS 0 은 소수 둘째 자리에서 반올림된 것일 수 있다 — 순이익으로 가른다
        이익 = 칸들["eps"].where(칸들["eps"] != 0, 칸들.get("earnings", 0))
        칸들["per"] = 칸들["per"].where(~(이익 <= 0))
    if "ev_ebitda" in 칸들 and "net_debt" in 칸들:
        # 현금이 시가총액과 빚보다 많은 회사 — 야후는 음수 배수를 준다. 적자의 음수와 달리 나쁜 것이 아니라 셀 수 없는 것이다.
        # EBITDA 가 있기는 하다는 것은 남긴다(빈 칸의 까닭을 고를 때 — EBITDA 가 아예 없는 은행과 가른다)
        회사값, 배수 = 시총 + 칸들["net_debt"], 칸들["ev_ebitda"]
        칸들["_ebitda"] = _먼저(idx, 칸들.get("_ebitda"), 회사값 / 배수.where(배수 != 0))
        칸들["ev_ebitda"] = 배수.where(~(회사값 <= 0))

    for 칸 in 글자칸:
        값 = _글자칸_값(칸, 시장, idx, 기, 풍, 원천)
        if 값.notna().any():
            칸들[칸] = 값
    칸들.setdefault("market", pd.Series(시장, index=idx, dtype=object))
    if 시장 == "ETF":
        # 나라 — 기초 줄이 없는 ETF(종목별 야후 줄만)도 '해외·국내 ETF' 칩(국가 칸)으로 거른다. 배포·재시작 직후엔
        # 미국 시세표가 순위 사진(수백 곳)부터 다시 차서 SPY·QQQ 가 기초 줄에 없었다 — 나라가 비어 해외 ETF 가 4곳만 나왔다
        나라 = 칸들.get("country", pd.Series(None, index=idx, dtype=object))
        칸들["country"] = 나라.where(나라.notna(), 칸들["market"].map(lambda m: "대한민국" if m == "KR" else "미국"))
        _ETF_PER_고르기(칸들, idx)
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
    # 전년 대비 성장률(퀀트) — 매출은 원천의 흐름(마지막 두 해), 순이익·영업이익은 원천의 지난해 값
    for 칸, 값 in {"_rev_yoy": _전년대비(흐름매출[:, -1], 흐름매출[:, -2]), **_전년(시장, idx, 원천)}.items():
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
        _원천_흐름_설명(칸들, idx, 원천줄, 원천.get("us_sec") if 시장 == "US" else None, 배율, 어림eps)
    if 시장 == "US" and 원천.get("kr_adr"):
        _국내원주로(칸들, idx, 원천["kr_adr"], 원천.get("us_fx"))
    if 시장 == "KR":
        _우선주_채움(칸들, idx)
        # 종목별 야후 줄(주요 종목)의 국내 PEG·예상 성장률은 지난 회계연도 EPS 로 센 것이다(삼성에스디에스 PEG 626배) — 표의 것으로
        칸들.pop("peg_ratio", None)
        if "forward_eps" in 칸들:
            칸들["forward_per"] = _먼저(idx, 칸들.get("forward_per"), _나눔(가격, 칸들["forward_eps"], 양수만=False))
            if (성장 := _이익성장(칸들["forward_eps"], 칸들.get("eps"))) is not None:
                칸들["forward_eps_growth"] = 성장
    if 시장 != "ETF":
        if (peg := PEG(칸들, idx)).notna().any():
            칸들["peg_ratio"] = peg
        _자본잠식_가리기(칸들, idx)
    if "beta" in 칸들:
        칸들["beta"] = 칸들["beta"].where(칸들["beta"].abs() <= 베타_한도)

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
    return 스크리닝표(df, 기초수=len(기), 시총바꿈=시총바꿈, 시장=시장)
