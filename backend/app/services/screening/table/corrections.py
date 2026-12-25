"""틀린 값 고치기 — 순이익 단위, 형제 티커의 재무, 국내 회사 ADR, 국내 시가총액, 주식 수, 시가총액의 돈."""
from __future__ import annotations

import math
import re

from app.core.lazy_modules import np, pd
from app.services.listings.us_listing import _버릴이름인가
from app.services.market import foreign_cap
from app.services.market import share_classes as 형제주식
from app.services.market import share_counts as 주식수
from app.services.market.foreign_cap import 국내_ADR

from .cells import _글자, _먼저, _목록, _수
from .columns import 틀린PER, 물은정보, 물음칸, 성장칸, 이익없음, 최근칸, 흐름해수

#: 1년 배당이 시세의 이만큼을 넘으면 안 쓴다 — 주식을 합치기 전의 값이거나 다른 돈이거나 특별 배당이다(GMEX 760%)
배당_한도 = 0.5
#: SEC 에 순이익을 천·백만 달러 단위로 적어 낸 것(또는 그 거꾸로)
_단위들 = (1e3, 1e6, 1e-3, 1e-6)


def _순이익_단위(순이익: pd.Series, eps: pd.Series, 매출: pd.Series | None, 가격: pd.Series, 시총: pd.Series,
             외국: pd.Series | None) -> pd.Series:
    """SEC 에 순이익을 틀린 단위로 적어 낸 회사가 있다 — 퍼미안 리소스는 1,098,936(천 달러)이라 PER 이 15,623배로, 메드라인은
    1조 1,570억 달러로 나왔다. 장부 EPS 는 제값이라 시가총액으로 낸 1주 몫과의 배가 천·백만 근처(세 배 안)면 그 단위로
    고친다. 손실이 시세의 다섯 배를 넘는 EPS 는 상장 전의 적은 주식 수로 낸 것이라 근거로 안 쓴다(퀀티넘 −640달러).
    못 고쳤는데 매출의 세 배 · 시가총액의 두 배를 다 넘는 순이익은 비운다"""
    배 = eps * 시총 / (가격 * 순이익.where(순이익 != 0))
    if 외국 is not None:
        배 = 배.where(~(외국 > 0))               # 해외 회사의 EPS 는 원주 1주의 것이다
    배 = 배.where(eps.abs() <= 5 * 가격)
    고친 = 순이익
    for 단위 in _단위들:
        고친 = 고친.where(~((배 > 단위 / 3) & (배 < 단위 * 3)), 순이익 * 단위)
    if 매출 is None:
        return 고친
    return 고친.where(~((고친.abs() > 3 * 매출.where(매출 > 0)) & (고친.abs() > 2 * 시총)))


#: 시세 ÷ 장부 EPS 가 시가총액 ÷ 순이익과 이만큼(배) 넘게 어긋나면 그 EPS 는 시세 1주의 것이 아니다
EPS_어긋남 = 3.0

# 회사 이름·형제 티커 — 대시보드 순위와 같은 규칙이라 한 곳(market/share_classes)에 둔다
_회사이름 = 형제주식.회사이름
_형제티커인가 = 형제주식.형제티커인가


def 재무있음(df: pd.DataFrame) -> pd.Index:
    """매출이나 순이익이 있는 종목"""
    return df.index[df.reindex(columns=["revenue", "earnings"]).notna().any(axis=1)]


def _재무_잇기(sec: pd.DataFrame | None, 야후: pd.DataFrame | None) -> pd.DataFrame | None:
    """미국 표의 연간 재무 — SEC 줄에, SEC 에 매출도 순이익도 없는 종목(국제회계기준으로 적는 해외 회사 …)의 야후 줄
    (sources.야후_연간재무 — 같은 꼴이고 이미 달러다)을 잇는다. 물어봤는데 재무제표가 없던 종목(펀드)은 받은 때만 있으니 뺀다.

    SEC 에 있는 회사에는 야후의 최근 값('…_now' — 최근 1년 실적, 최근 분기의 자본·주식 수)만 얹는다. SEC 묶음 자료는 지난
    회계연도 것이라 PER 이 상세 화면(최근 1년)과 달랐다 — 2,587곳의 EPS 를 야후와 견주면 10% 안으로 맞는 곳이 700 → 2,042곳"""
    if 야후 is None or not len(야후):
        return sec
    있는 = 재무있음(야후)
    if sec is not None:
        둘다 = 재무있음(sec).intersection(야후.index)
        if len(둘다) and (최근 := [c for c in 야후.columns if isinstance(c, str) and c.endswith("_now")]):
            sec = sec.join(야후.loc[둘다, 최근].apply(pd.to_numeric, errors="coerce"))
        있는 = 있는.difference(둘다)
    if not len(있는):
        return sec
    야후 = 야후.loc[있는].drop(columns=["at", "v", "sector", "industry"], errors="ignore")
    return 야후 if sec is None else pd.concat([sec.drop(index=있는, errors="ignore"), 야후])


def _형제_SEC(sec: pd.DataFrame, 기: pd.DataFrame, 풍: pd.DataFrame, idx: pd.Index) -> pd.DataFrame:
    """SEC 에 없는 주식 종류(버크셔 A·알파벳 C …)는 같은 회사의 다른 종류 줄을 쓴다 — 사용자: "스크리닝에 지표가
    안나오는 종목이 있어(알파벳C, … 버크셔해서웨이A …)". 회사 값(매출·순이익·자본)은 종류가 달라도 같고, 주당 값은
    _시세주_EPS 가 시세 1주로 맞춘다"""
    없는것 = [s for s in idx if s not in sec.index]
    if not 없는것:
        return sec
    이름들 = _먼저(idx, _글자(기, "name_en", idx), _글자(풍, "name", idx), 숫자=False).to_dict()
    회사별: dict[str, list[str]] = {}
    for s in idx:
        if s in sec.index and (열쇠 := _회사이름(이름들.get(s))):
            회사별.setdefault(열쇠, []).append(s)
    별칭 = {}
    for s in 없는것:
        이름 = 이름들.get(s)
        if isinstance(이름, str) and _버릴이름인가(이름):
            continue                        # 우선주·워런트 — 보통주의 재무(PER·EPS)가 그 종목의 값이 아니다
        for 형제 in 회사별.get(_회사이름(이름) or "", []):
            if _형제티커인가(s, 형제):
                별칭[s] = 형제
                break
    if not 별칭:
        return sec
    덧 = sec.loc[list(별칭.values())].copy()
    덧.index = list(별칭)
    return pd.concat([sec, 덧])


#: 이름이 이런 펀드는 이익이 없어 PER 도 없다 — 채권·대출·우선주, 선물로 원자재를 담는 펀드(Invesco DB·USCF·Teucrium), 금·은 실물과
#: 외화, 거꾸로 따라가는 펀드. 주식이나 지분이라는 말이 같이 있으면 주식 펀드다('Preferred Stock' 은 우선주)
_이익없는펀드 = re.compile(
    r"\bbonds?\b|treasur|municipal|\bmuni\b|tax[- ](exempt|free)|fixed income|(flexible|strategic|multi-?sector) income"
    r"|floating[- ]rate|high[- ]yield(?! (equity|dividend))|\b(loans?|ln|clos?)\b|\btips\b|inflation-(linked|l\b|protected)"
    r"|mortgage[- ]backed|\bmbs\b|securitized|core[- ]plus income|ultra[- ]short|preferred|commodit|currencyshares|crude oil"
    r"|vix (short|mid)-term|physical (gold|silver|platinum|palladium|copper|precious)"
    r"|\binverse\b|\bbear\b|\bultra(pro )?short\b|\b[123]x short\b"
    r"|^(invesco db|united states|teucrium|breakwave) ", re.IGNORECASE)
_주식펀드 = re.compile(r"(?<!preferred )\b(stocks?|equit(y|ies))\b", re.IGNORECASE)
#: 한 종목을 스와프로 두 배 따라가거나 그 옵션을 파는 펀드 — 야후의 PER 이 그 종목의 것도 아니다(TTMI 27배의 두 배짜리가 415배,
#: 소파이의 것이 6.5배). 종목 코드는 대문자라 대소문자를 가린다(Nvda 만 그렇게 적은 곳이 있다)
_한종목펀드 = re.compile(r"\b(Long|Short) (?!ET[FN]\b)[A-Z]{1,5}\b|\bDaily ([A-Z]{1,5}|Nvda) (Bull|Bear)\b"
                     r"|\bYieldMax [A-Z]{1,5} Option\b|\b2[xX] [A-Z]{1,5} (Long|Short)\b|\b[A-Z]{1,5} 2[xX] Daily\b")
#: 이보다 작은 PER 은 틀린 값이다. 야후는 몇 나라 회사의 이익을 그 나라 돈으로 적은 채 달러 시세를 나눈다 — 브라질(EWZ) 0.23배,
#: 필리핀(EPHE) 0.44배. 그 회사들이 조금 든 신흥국 전체(IEMG·VWO·EEM)는 4.2~4.5배로(브라질이 없는 EEMA 는 10.4배), 미국 밖 전체
#: (VXUS·VEU)는 9배로(IXUS 는 13.9배), 페루·필리핀 광산이 든 구리 광산(COPP)은 3.2배로(COPX 는 10.8배) 나온다. 메모리 반도체(KMEM)
#: 4.9배, 한국(EWY) 5.9배는 맞는 값이다
_낮은PER = 3
_넓은펀드_낮은PER = ((re.compile(r"emerging|\bem\b|latin america|frontier|\bminers?\b", re.IGNORECASE), 8),
              (re.compile(r"\bex[- ]u\.?s\b|total international|all[- ]world|country rotation", re.IGNORECASE), 10))
_높은PER = 200


def _ETF_PER_고르기(칸들: dict, idx: pd.Index) -> None:
    """PER 이 뜻이 없는 펀드(미국 단기국채 SHY 가 3,688배였다)와 틀린 값의 PER 을 비운다. 둘은 까닭이 달라 따로 적어 둔다(이익없음·
    틀린PER). 앞의 것은 이름으로 아니 야후에 묻기 전에도 적는다 — 야후가 열쇠를 안 주는 동안 5백 곳이 며칠씩 까닭 없이 비어 있었다"""
    물음 = 칸들[물음칸]
    per = 칸들["per"] if "per" in 칸들 else pd.Series(np.nan, index=idx)
    이름들 = 칸들["name_en"].tolist() if "name_en" in 칸들 else [None] * len(idx)
    없음, 바닥 = np.zeros(len(idx), dtype=bool), np.full(len(idx), float(_낮은PER))
    for i in np.flatnonzero(per.notna().to_numpy() | (물음.to_numpy().astype(int) & 물은정보 == 0)):
        if not isinstance(이름 := 이름들[i], str):
            continue
        없음[i] = bool(_한종목펀드.search(이름) or (_이익없는펀드.search(이름) and not _주식펀드.search(이름)))
        바닥[i] = next((수 for 말, 수 in _넓은펀드_낮은PER if 말.search(이름)), _낮은PER)
    틀림 = ((per < 바닥) | (per > _높은PER)) & ~없음
    칸들["per"] = per.where(~(없음 | 틀림))
    칸들[물음칸] = 물음 + 틀림 * float(틀린PER) + 없음 * float(이익없음)


#: 국내 회사 ADR 목록(국내_ADR — SK하이닉스 SKHY → 000660)은 foreign_cap 에 있다(대시보드 해외 순위도 쓴다)
#: 원주 줄에서 그대로 가져오는 칸 — 회사의 비율이라 돈 단위·주식 수·시세와 상관없다
_원주_비율칸 = ("roe", "roa", "operating_margin", "profit_margin", "debt_ratio", "current_ratio", "rev_cagr_3y", "eps_cagr_3y",
            "forward_eps_growth", "_rev_yoy", "_ni_yoy", "_op_yoy", 최근칸)
#: 시세로 나눈 배수 — ADR 이 원주보다 비싸게 팔리는 만큼 곱한다(배당수익률은 나눈다)
_원주_배수칸 = ("per", "forward_per", "pbr", "ps_ratio", "peg_ratio")
_원주_돈칸 = ("revenue", "earnings", "fcf", "net_debt")
_원주_주당칸 = ("eps", "forward_eps")
#: ADR 시세가 원주의 이만큼(배)을 벗어나면 시세나 환율이 묵은 것으로 보고 안 맞춘다
_원주_배한도 = 3.0


def _원주보다_몇배(가격, 원주가격, 원화: float | None, 비율: float) -> float:
    """ADR 시세 ÷ (원주 시세를 달러로 바꾼 ADR 1주의 몫). 모르면 1"""
    if 원화 is None or not 원주가격 or 가격 is None or not 가격 > 0:
        return 1.0
    배 = float(가격) / (원주가격 * 원화 * 비율)
    return 배 if 1 / _원주_배한도 < 배 < _원주_배한도 else 1.0


def _국내원주로(칸들: dict, idx: pd.Index, 원주줄들: dict, 환율표: pd.DataFrame | None) -> None:
    """국내 회사 ADR(SEC 공시가 아직 없다)의 빈 칸을 국내 원주 줄로 — 사용자: "스크리닝 지표가 아예 안나오는 종목이
    있어(… SK하이닉스 ADR …)". ROE 같은 회사의 비율은 그대로, 원화 금액은 지금 환율로 달러로, 주당 값은 ADR 1주로.
    PER·PBR 처럼 시세로 나눈 배수는 ADR 이 원주보다 비싼 만큼 곱한다 — SK하이닉스 ADR 은 서울보다 41% 비싸게 팔려, 원주의 PBR 2.71 을
    그대로 적으면 종목 화면(야후 3.81)과 달랐다. 원화 환율을 모르면 비율과 배수만 그대로"""
    원화 = None
    if 환율표 is not None and "usd" in 환율표.columns and "KRW" in 환율표.index:
        v = pd.to_numeric(환율표["usd"], errors="coerce").get("KRW")
        원화 = float(v) if v is not None and v == v and v > 0 else None

    def 칸(이름: str, 글: bool = False) -> pd.Series:
        if 이름 not in 칸들:
            칸들[이름] = pd.Series(None if 글 else np.nan, index=idx, dtype=object if 글 else float)
        elif 글:
            칸들[이름] = 칸들[이름].astype(object)
        return 칸들[이름]

    def 넣기(이름: str, 값, 글: bool = False, 덮기: bool = False) -> None:
        if 값 is None or (isinstance(값, float) and not math.isfinite(값)):
            return
        s = 칸(이름, 글)
        if 덮기 or pd.isna(s.get(adr)):
            s.at[adr] = 값

    for adr, 줄 in 원주줄들.items():
        if adr not in idx or adr not in 국내_ADR or not 줄:
            continue
        비율 = 국내_ADR[adr][1]
        배 = _원주보다_몇배(칸들["price"].get(adr) if "price" in 칸들 else None, 줄.get("price"), 원화, 비율)
        for 이름 in _원주_비율칸:
            넣기(이름, 줄.get(이름))
        for 이름 in _원주_배수칸:
            v = 줄.get(이름)
            넣기(이름, None if v is None else round(v * 배, 2))
        # EV = 시가총액 + 순부채 — 비싼 만큼 커지는 것은 시가총액뿐이다
        배수, 시총, 순부채 = (줄.get(k) for k in ("ev_ebitda", "market_cap", "net_debt"))
        if 배수 is not None:
            회사값 = (시총 or 0) + (순부채 or 0)
            넣기("ev_ebitda", round(배수 * ((시총 * 배 + (순부채 or 0)) / 회사값 if 시총 and 회사값 > 0 else 배), 2))
        for 이름 in ("sector", "industry"):
            넣기(이름, 줄.get(이름), 글=True)
        # 배당 — 야후는 이 ADR 의 배당을 원화로 적어 수익률이 0.02% 로 온다. 원주의 것으로 덮는다
        배당률 = 줄.get("dividend_yield")
        넣기("dividend_yield", None if 배당률 is None else round(배당률 / 배, 2), 덮기=원화 is not None)
        if 원화 is None:
            continue
        넣기("dividend_rate", None if (v := 줄.get("dividend_rate")) is None else round(v * 원화 * 비율, 4), 덮기=True)
        for 이름 in _원주_돈칸:
            v = 줄.get(이름)
            넣기(이름, None if v is None else round(v * 원화, 2))
        for 이름 in _원주_주당칸:
            v = 줄.get(이름)
            넣기(이름, None if v is None else round(v * 원화 * 비율, 4))
        # 흐름 — 야후·SEC 흐름이 없을 때만
        if _목록(줄.get("fin_years")) and not _목록(칸("fin_years", 글=True).get(adr)) \
                and not (isinstance(칸들.get("_흐름끝"), pd.Series) and pd.notna(칸들["_흐름끝"].get(adr))):
            칸("fin_years", 글=True).at[adr] = list(줄["fin_years"])
            칸("rev_hist", 글=True).at[adr] = [None if x is None else int(round(x * 원화)) for x in 줄.get("rev_hist") or []]
            칸("eps_hist", 글=True).at[adr] = [None if x is None else round(x * 원화 * 비율, 2)
                                             for x in 줄.get("eps_hist") or []]
            칸("fin_currency", 글=True).at[adr] = "USD"
            칸("fin_fx", 글=True).at[adr] = "KRW"


def 보통주(코드: str) -> str | None:
    """국내 우선주(005935 · 00088K)의 보통주 코드(005930 · 000880), 우선주가 아니면 None — 국내 보통주의 코드는 0 으로 끝난다"""
    return 코드[:-1] + "0" if len(코드) == 6 and 코드[-1] != "0" else None


#: 기초 줄과 야후 줄의 시세가 이보다 크게(배) 어긋나면 한쪽이 주식을 나누거나 합치기 전의 것이다 — 시가총액을 새 시세로 맞추지 않는다
_시세_어긋남 = 2.0


def _국내_시총(idx: pd.Index, 가격: pd.Series, 시총: pd.Series, 기: pd.DataFrame, 풍: pd.DataFrame) -> tuple[pd.Series, pd.DataFrame]:
    """국내 시가총액은 그 종목만의 것(상장주식수 × 시세 — 기초 줄) → (시가총액, PSR 을 거기 맞춘 종목별 야후 줄).

    야후는 우선주까지 더한 회사 전체의 값을 준다 — 현대차 85.7조(보통주만은 66조), 삼성전자 1,197조(1,075조). 섞어 쓰면 주요 종목만
    뜻이 다른 시가총액으로 서고, 종목 상세·대시보드 순위와도 어긋난다"""
    제것 = _수(기, "market_cap", idx)
    if 제것 is None:
        return 시총, 풍
    제것 = 제것.where(제것 > 0)
    if (제가격 := _수(기, "price", idx)) is not None:
        배 = 가격 / 제가격.where(제가격 > 0)
        제것 = 제것 * 배.where((배 < _시세_어긋남) & (배 > 1 / _시세_어긋남), 1.0)
    새 = _먼저(idx, 제것, 시총)
    if "ps_ratio" in 풍.columns and "market_cap" in 풍.columns:
        배수, 옛 = (pd.to_numeric(풍[칸], errors="coerce") for 칸 in ("ps_ratio", "market_cap"))
        고침 = (배수 * 새.reindex(풍.index) / 옛.where(옛 > 0)).round(2)
        풍 = 풍.assign(ps_ratio=고침.where(고침.notna(), 배수))
    return 새, 풍


#: 회사 전체의 값이라 우선주도 보통주 줄의 것을 쓰는 칸(주당 값·시세에서 나오는 칸은 우선주 제 것)
_회사칸 = ("revenue", "earnings", "fcf", "net_debt", "ps_ratio", "ev_ebitda", "roe", "roa", "operating_margin", "profit_margin",
        "debt_ratio", "current_ratio", "rev_cagr_3y", "eps_cagr_3y", *성장칸, "_자본", "_ebitda", 물음칸, 최근칸, "fin_years", "rev_hist",
        "eps_hist", "fin_currency", "fin_fx", "eps_basis", "_흐름끝",
        *(f"_{머리}{i}" for 머리 in ("rev", "eps") for i in range(흐름해수)))
#: 우선주 줄에 없으면 보통주 줄의 것 — 내년 예상 EPS 는 거의 같다(우선주가 배당을 조금 더 받을 뿐이다)
_회사주당칸 = ("forward_eps",)


def _우선주_채움(칸들: dict, idx: pd.Index) -> None:
    """국내 우선주 줄의 회사 값을 보통주 줄에서 — 우선주의 시가총액으로 회사 매출을 나누면 현대차우가 PSR 0.02배(보통주 0.47배)로
    '가장 싼 종목' 앞자리에 섰다. 재무를 우선주마다 따로 묻지도 않는다"""
    짝 = {s: 본 for s in idx if (본 := 보통주(s)) is not None and 본 in idx}
    if not 짝:
        return
    우선, 보통 = list(짝), list(짝.values())
    for 칸 in (*_회사칸, *_회사주당칸):
        if (값 := 칸들.get(칸)) is None:
            continue
        새 = pd.Series(값.reindex(보통).to_numpy(), index=우선, dtype=값.dtype)
        if 칸 in _회사주당칸:
            제것 = 값.reindex(우선)
            새 = 제것.where(제것.notna(), 새)
        칸들[칸] = 값 = 값.copy()
        값.loc[우선] = 새


def _주당_주식수(sec: pd.DataFrame, idx: pd.Index, 가격: pd.Series, 시총: pd.Series) -> pd.Series:
    """주당 값(EPS·PBR)을 낼 주식 수 — 거의 다 시가총액 ÷ 시세(지금 주식 수)다.

    지금 주식 수가 마지막 공시 때보다 훌쩍 많은 회사는 공시 때의 수를 쓴다. 순이익·자본이 그 주식의 것이라서다:
      · 창업자가 상장사 밖에 지분을 든 회사 — 시가총액은 모든 지분인데 순이익·자본은 상장사 몫만이다. 인터랙티브브로커스가
        이 때문에 PBR 26배·PER 118배였다(맞는 값 5.96·30.7배)
      · 공시 뒤에 주식을 주고 회사를 산 곳 — 킴벌리클라크 PBR 41배(11.5배), 스카이웍스 3.2배(2.0배)
    공시 뒤에 주식을 쪼갰거나 한 주가 여러 주를 뜻하는 ADR 은 지금 주식 수가 맞다 — 배가 1.5·2·3·5 처럼 떨어지거나(그리고
    남의 몫이 없거나) 2.5배를 넘으면 그런 곳으로 본다. 버크셔는 공시의 주식 수가 A 주로 센 것이다(1,474배)"""
    지금 = (시총 / 가격.where(가격 > 0)).where(시총 > 0)
    공시, 자본, 전체 = (_수(sec, f"{칸}_now", idx) for 칸 in ("shares", "equity", "equity_all"))
    if 공시 is None:
        return 지금
    배 = 지금 / 공시.where(공시 > 0)
    남의몫 = pd.Series(False, index=idx) if 자본 is None or 전체 is None else (전체 - 자본) > 0.2 * 자본.abs()
    떨어짐 = (배 * 2 / (배 * 2).round() - 1).abs() < 0.015
    외국 = _수(sec, "foreign", idx)
    씀 = (배 > 1.25) & (배 < 100) & (남의몫 | (~떨어짐 & (배 < 2.5)))
    if 외국 is not None:
        씀 &= ~(외국 > 0)                              # 원주로 센 수다
    return 지금.where(~씀, 공시)


def _시세주_EPS(sec: pd.DataFrame, idx: pd.Index, 가격: pd.Series, 시총: pd.Series,
               순이익: pd.Series | None, eps: pd.Series | None) -> tuple[pd.Series, pd.Series]:
    """시세 1주의 EPS 와, 장부 EPS(흐름)를 거기에 맞출 배율 → (EPS, 배율 — 맞출 필요 없으면 NaN).

    장부 EPS 가 시세 1주의 것이 아닌 회사가 있다 — 사용자: "스크리닝 지표가 아예 안나오는 종목이 있어(알파벳, 버크셔 …)"
      · 알파벳: A·B·C 주마다 따로 적어(SEC frames 에 없다) EPS·PER 이 비었다
      · 버크셔 B: SEC 의 EPS 는 A 주 1주의 값이라 시세(B 주) ÷ EPS 가 0.01 이 된다
      · 해외 상장사(TSMC): 장부 EPS 는 원주 1주의 값인데 시세는 ADR(원주 5주) 1주다
    이런 회사는 순이익 × 시세 ÷ 시가총액(= 시세 1주의 몫)을 쓴다 — PER 은 시가총액 ÷ 순이익과 같아진다.
    시가총액이 회사 전체의 값이라 주식 종류·ADR 비율과 상관없다"""
    n = pd.Series(np.nan, index=idx)
    if 순이익 is None:
        return (eps if eps is not None else n), n
    몫 = (가격 * 순이익 / 시총.where(시총 > 0)).round(4)
    if eps is None:
        return 몫, n
    외국 = _수(sec, "foreign", idx)
    외국 = 외국.fillna(0) > 0 if 외국 is not None else pd.Series(False, index=idx)
    with np.errstate(divide="ignore", invalid="ignore"):
        견줌 = eps / 몫
    # 부호가 다르면(우선주 배당을 떼고 보통주 몫이 적자가 된 회사) 장부 EPS 가 맞다 — 크기만 견준다
    어긋남 = (견줌 > EPS_어긋남) | ((견줌 > 0) & (견줌 < 1 / EPS_어긋남))
    믿음 = eps.notna() & ~외국 & ~어긋남.fillna(False)
    쓸것 = eps.where(믿음, 몫)
    # 십만 배는 종류나 ADR 의 차이(버크셔 1,500배)가 아니라 단위를 틀리게 적은 것이다 — 그 해만 바로잡는다(history._단위_바로잡기)
    배율 = (몫 / eps).where(~믿음 & 몫.notna() & eps.notna() & (eps != 0) & (np.sign(몫) == np.sign(eps)) & (견줌 < 1e5))
    return 쓸것, 배율


#: 야후 호가의 EPS 와 우리가 낸 것이 이 배 넘게 다르면 해외 회사는 내년 예상에 가까운 쪽을 쓴다
_EPS_갈림 = 1.25
#: 예상 이익이 최근 1년의 이 배 · 매출의 이 배를 넘고 예상 PER 이 이보다 낮으면, 주식을 쪼갠 뒤에 안 고친 예상 EPS 다
_예상_안쪼갬 = (3, 2, 5)


def _최근EPS(idx: pd.Index, 호가: pd.Series | None, 셈: pd.Series | None, 예상: pd.Series,
           미국: pd.Series) -> tuple[pd.Series, pd.Series]:
    """최근 1년 EPS — 야후 호가가 적은 것(호가)과 우리가 낸 것(셈 — 최근 1년 순이익 × 시세 ÷ 시가총액) 가운데 → (EPS, 호가의 것인가).

      미국 회사   호가의 것이 먼저다. 실적을 발표하면 하루 안에 바뀐다(재무 자료는 몇 주 늦다 — 크로거 PER 이 37배였다, 맞는 값 14배). 그
                 동안의 주식 수로 나눈 값이고(킴벌리클라크: 합병으로 주식이 두 배 가까이 늘어 10배였다, 20배), 회사를 판 이익은
                 빠져 있다(비스탄스 0.1배, 92배). 주요 종목이 쓰는 야후 요약의 것과도 같은 값이다
      해외 회사   우리가 낸 것이 먼저다 — 호가는 원주 1주나 제 나라 돈의 것이 섞여 있다. 둘이 크게 다르면(_EPS_갈림) 내년 예상에 가까운 쪽
                 (펨사 5.3 · 15.5, 예상 5.0 / 소니 −0.1 · 1.3, 예상 1.2)"""
    if 호가 is None:
        return _먼저(idx, 셈), pd.Series(False, index=idx)
    if 셈 is None:
        return 호가, 호가.notna()
    큰, 작은 = np.fmax(호가.abs(), 셈.abs()), np.fmin(호가.abs(), 셈.abs())
    갈림 = (큰 > _EPS_갈림 * 작은) | (호가 * 셈 < 0)
    호가로 = 호가.notna() & (셈.isna() | 미국 | (갈림 & ((호가 - 예상).abs() < (셈 - 예상).abs())))
    return 셈.where(~호가로, 호가), 호가로


def _쪼갠예상(예상: pd.Series, eps: pd.Series, 매출: pd.Series | None, 가격: pd.Series, 시총: pd.Series) -> pd.Series:
    """주식을 쪼갠 뒤에 안 고친 예상 EPS 인가 — 텍사스 퍼시픽 랜드(3대 1로 두 번)의 73달러는 예상 PER 3.8배로 '예상 PER 낮은 순' 맨 앞에
    섰다(맞는 값 34배). 이익이 난데없이 몇 배가 되고 매출보다 커야 하는 예상이다"""
    이익배, 매출배, 배수 = _예상_안쪼갬
    if 매출 is None:
        return pd.Series(False, index=예상.index)
    return ((eps > 0) & (예상 >= 이익배 * eps) & (예상 * 시총 / 가격 > 매출배 * 매출.where(매출 > 0)) & (예상 * 배수 > 가격)).fillna(False)


#: 시가총액을 고친 까닭(스크리닝표.시총바꿈) — 나스닥의 주식 수가 틀려 네이버 것으로 / 나스닥이 안 적어 네이버 것으로
주식수_고침, 주식수_채움 = "주식 수", "채움"


def _나라(기: pd.DataFrame, 풍: pd.DataFrame, idx: pd.Index) -> pd.Series:
    return _먼저(idx, _글자(기, "country", idx), _글자(풍, "country", idx), 숫자=False)


def _주식수_맞추기(idx: pd.Index, 가격: pd.Series, 시총: pd.Series, 풍: pd.DataFrame, 기: pd.DataFrame,
              원천: dict) -> tuple[pd.Series, dict[str, str], dict[str, float]]:
    """미국 표 — 기초 줄의 시가총액(나스닥 목록의 주식 수 × 시세)을 네이버 목록의 주식 수와 맞대어 고친다(까닭과 규칙은
    market/share_counts). 종목별 야후 줄이 시가총액을 준 종목은 그대로 둔다. → (시가총액, {고친 종목: 까닭}, {고친 종목: 주식 수})"""
    네이버 = _수(원천.get("us_nv"), "shares", idx)
    if 네이버 is None:
        return 시총, {}, {}
    볼것 = 가격 > 0
    if (야후시총 := _수(풍, "market_cap", idx)) is not None:
        볼것 &= 야후시총.isna()
    나스닥 = (시총 / 가격).where(볼것 & (시총 > 0))
    미국 = (_나라(기, 풍, idx) == "United States").to_numpy(dtype=bool)
    # 장부의 주식 수 — SEC 의 순이익 ÷ EPS. 해외 회사는 원주 1주의 EPS 라 못 견준다
    sec = 원천.get("us_sec")
    순이익, eps, 외국 = (_수(sec, 칸, idx) for 칸 in ("earnings", "eps", "foreign"))
    장부 = pd.Series(np.nan, index=idx) if 순이익 is None or eps is None else 순이익 / eps.where(eps != 0)
    if 외국 is not None:
        장부 = 장부.where(~(외국 > 0))
    이름들 = {**(원천.get("us_names") or {}),
           **_먼저(idx, _글자(기, "_상장이름", idx), _글자(기, "name_en", idx), 숫자=False).dropna().to_dict()}
    고른 = pd.Series(주식수.고르기(
        나스닥.to_numpy(dtype=float), 네이버.where(볼것).to_numpy(dtype=float), 미국=미국,
        형제=idx.isin(list(주식수.여러종류(이름들))), 장부=장부.where(장부 > 0).to_numpy(dtype=float),
        더센곳=idx.isin(list(주식수.나스닥이_더_센_곳))), index=idx)
    새것 = (고른 * 가격).round()
    바뀜 = 고른.notna() & (고른 != 나스닥)
    if (상한값 := foreign_cap.상한(시총[미국].tolist())) is not None:
        바뀜 &= 새것 <= 상한값                 # 이런 회사는 없다 — 네이버가 다른 돈으로 준 것이다
    고친 = idx[바뀜]
    까닭 = {s: 주식수_채움 if n != n else 주식수_고침 for s, n in zip(고친, 나스닥[바뀜].tolist())}
    return 시총.where(~바뀜, 새것), 까닭, dict(zip(고친, 고른[바뀜].tolist()))


#: 네이버 ETF 목록은 막 상장한 곳의 주식 수를 첫날 것(2만 주 안팎)으로 들고 있기도 하다 — 순자산 9억 달러인 HWO 가 50만
#: 달러였다. 시가총액이 이보다 작은데 하루 거래대금이 그 3할을 넘으면 그런 곳으로 보고 비운다(순자산 1억 달러 넘는 2,753곳 중
#: 5분의 1도 안 되게 적힌 곳은 27곳이다)
ETF_작은시총, _ETF_회전 = 2e7, 0.3


def _ETF_시총(idx: pd.Index, 가격: pd.Series, 시총: pd.Series, 거래량: pd.Series, 원천: dict) -> pd.Series:
    """해외 ETF 의 시가총액 = 네이버 목록의 주식 수 × 시세. 예전엔 종목별 야후 줄이 있는 몇십 곳만 채워졌고, 그 값(순자산)은
    ETF 밖의 펀드까지 든 것이었다(VOO 1.7조 — ETF 는 1.05조 달러). 야후 것이 열 배를 넘으면 네이버의 주식 수가 틀린 것이다.
    둘 다 모르면 야후 묶음 호가의 순자산"""
    순자산 = _수(원천.get("etf_info"), "net_assets", idx)
    주식수 = _수(원천.get("us_nv"), "shares", idx)
    if 주식수 is None:
        return _먼저(idx, 시총, 순자산)
    낸 = (주식수 * 가격.where(가격 > 0)).round()
    틀림 = (시총 > 낸 * 10) | ((낸 < ETF_작은시총) & (가격 * 거래량 > 낸 * _ETF_회전))
    return _먼저(idx, 낸.where(~틀림), 시총, 순자산)


def _네이버배당(idx: pd.Index, 풍: pd.DataFrame, 기: pd.DataFrame, 원천: dict) -> pd.Series | None:
    """네이버 목록의 1년 주당 배당(달러) — SEC 것보다 먼저 쓴다. SEC 의 주당 배당은 지난 회계연도 값이라 그만둔 회사에도
    남고(월풀 24.7%), 안 적은 회사가 절반이다. 배당을 주는 1,987종목을 야후와 견주면 10% 안으로 맞는 곳이 570 → 1,761곳,
    빈 곳이 915 → 28곳이다. 네이버의 0 은 미국 회사면 배당이 없는 것이고, 해외 회사면 모르는 것이다(아스트라제네카)"""
    배당 = _수(원천.get("us_nv"), "dps", idx)
    return None if 배당 is None else 배당.where((배당 > 0) | (_나라(기, 풍, idx) == "United States"))


def _시총_달러로(idx: pd.Index, 가격: pd.Series, 시총: pd.Series, 풍: pd.DataFrame, 기: pd.DataFrame,
              원천: dict) -> tuple[pd.Series, dict[str, str]]:
    """미국 표 — 해외 회사의 시가총액이 그 나라 돈으로 온 것을 달러로(foreign_cap.고르기). 사용자: "대시보드 순위표에
    SK하이닉스 TSMC 해외 시총이 달러랑 안맞아" — 스크리닝도 같은 값을 써서 TSMC 가 8경 원, SK하이닉스 ADR 이 123경
    원으로 1·2위에 섰다. PER·PBR·PSR 을 내기 전에 고친다(그 값들이 시가총액으로 나뉜다). → (시가총액, {고친 종목:
    까닭 — 바꾼 돈('TWD'), '닻'(주식 수 × 시세를 썼다), '모름'(비웠다)})

    보는 줄    장부 돈이 달러가 아닌 곳 + 미국 회사가 아닌데(나스닥 분류) 상한을 넘거나 닻과 크게 다른 곳. 앞의 것은 장부
               돈을 모르는 장외 ADR(야후 상세가 막힌 도쿄일렉트론 따위 — 바꿀 길이 없으면 비운다), 뒤의 것은 장부는
               달러로 적는데 시가총액만 제 나라 돈으로 오는 회사다(운영에서 인포시스가 4.5조 '달러'(루피)로 애플 다음
               2위, 발레가 2,450억 '달러'(헤알)였다). 미국 회사는 보지 않는다 — 엔비디아가 커져도 비우지 않게
    장부 돈    SEC(20-F 의 원래 돈) → 국내 ADR(원) → 야후 줄(financialCurrency — 야후가 알려 준 때만)
    닻         나스닥 목록의 주식 수 × 시세 → 국내 ADR 은 원주 주식 수 ÷ ADR 비율 × 시세
    매출·순이익  SEC(달러로 바꾼 값) → 야후 줄(시세 돈으로 바꾼 값)
    상한       미국 회사(나스닥 분류 — 모르면 장부 돈이 달러인 곳) 중 세 번째로 큰 시가총액의 두 배"""
    sec = 원천.get("us_sec")
    장부돈 = _먼저(idx, _글자(sec, "fin_fx", idx), pd.Series({s: "KRW" for s in 국내_ADR}, dtype=object),
                 _글자(풍, "fin_currency", idx), 숫자=False)
    외국돈 = 장부돈.map(lambda v: isinstance(v, str) and v != "USD").to_numpy(dtype=bool)
    나라 = _나라(기, 풍, idx)
    미국 = (나라 == "United States").to_numpy(dtype=bool)
    상한값 = foreign_cap.상한(시총[미국 if 미국.any() else ~외국돈].tolist())
    # 크기로 가리는 것은 나라를 알 때만 — 나스닥 분류를 못 받아 나라가 다 비면 엔비디아·알파벳도 '미국 회사가 아닌
    # 곳' 이 되어 비워진다
    큼 = (시총 > 상한값).to_numpy(dtype=bool) if 상한값 and 미국.any() else np.zeros(len(idx), dtype=bool)
    주식수, 원주 = 원천.get("us_shares") or {}, 원천.get("kr_adr") or {}
    닻들 = 가격 * pd.Series(주식수, dtype=float).reindex(idx)
    견줌 = 시총 / 닻들.where(닻들 > 0)
    어긋남 = ((견줌 > foreign_cap.닻_배) | (견줌 < 1 / foreign_cap.닻_배)).to_numpy(dtype=bool)
    볼것 = 외국돈 | (큼 & ~미국) | (어긋남 & 나라.notna().to_numpy(dtype=bool) & ~미국)
    if not 볼것.any():
        return 시총, {}
    환율표 = 원천.get("us_fx")
    달러 = (pd.to_numeric(환율표["usd"], errors="coerce").to_dict()
            if 환율표 is not None and "usd" in 환율표.columns else {})
    매출 = _먼저(idx, _수(sec, "revenue", idx), _수(풍, "revenue", idx))
    순이익 = _먼저(idx, _수(sec, "earnings", idx), _수(풍, "earnings", idx))
    고친, 까닭 = 시총.copy(), {}
    for s in idx[볼것]:
        받은, p, 돈 = 시총.at[s], 가격.at[s], 장부돈.at[s]
        닻 = 닻들.at[s] if 닻들.at[s] > 0 else None
        if 닻 is None and p > 0 and s in 국내_ADR and (줄 := 원주.get(s)) and 줄.get("price") and 줄.get("market_cap"):
            닻 = 줄["market_cap"] / 줄["price"] / 국내_ADR[s][1] * p
        값 = foreign_cap.고르기(받은, 달러.get(돈), 닻, 매출.at[s], 순이익.at[s], 상한값)
        새값 = np.nan if 값 is None else 값
        if not (새값 == 받은 or (새값 != 새값 and 받은 != 받은)):
            고친.at[s] = 새값
            # 모름 — 상한을 넘는데 바꿀 환율·닻이 없다(빈칸으로 둔다)
            까닭[s] = "모름" if 값 is None else "닻" if 닻 is not None and 새값 == 닻 else 돈
    return 고친, 까닭
