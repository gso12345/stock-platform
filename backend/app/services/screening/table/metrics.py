"""원천(받은 날 기준)에서 지금 가격으로 다시 낸 칸들 — 시장마다 한 함수. 같은 칸을 여러 원천이 주면 어느 것을 먼저 쓰나가 여기 있다.

build.만들기 가 이것을 종목별 야후 줄(주요 종목)과 칸별로 합친다."""
from __future__ import annotations

from collections.abc import Callable

from app.core.lazy_modules import np, pd

from .cells import _글자, _나눔, _먼저, _수
from .columns import 물은보수, 물은예상, 물은재무, 물은정보, 받은정보, 시세만칸, 호가이익칸
from .corrections import _시세주_EPS, _최근EPS, _순이익_단위, _주당_주식수, _쪼갠예상, 배당_한도
from .history import 야후매출만

_둠 = Callable[..., None]


def 원천에서_낸값(시장: str, idx: pd.Index, 가격: pd.Series, 시총: pd.Series, 원천: dict) -> dict:
    """→ {칸: Series}. 값이 하나도 없는 칸은 넣지 않는다"""
    낸: dict[str, pd.Series] = {}

    def 둠(칸: str, *값들: "pd.Series | None") -> None:
        s = _먼저(idx, *값들)
        if s.notna().any():
            낸[칸] = s
    내기 = {"KR": _국내, "US": _미국, "ETF": _ETF}.get(시장)
    if 내기 is not None:
        내기(idx, 가격, 시총, 원천, 둠)
    return 낸


# ── 함께 쓰는 셈 ────────────────────────────────────────────
def _지금값(df: pd.DataFrame | None, idx: pd.Index) -> Callable[[str], "pd.Series | None"]:
    """재무 줄에서 최근 1년·최근 분기 값('…_now'), 없으면 마지막 회계연도의 것을 읽는 함수"""
    def 지금(칸: str) -> pd.Series | None:
        새, 지난해 = _수(df, f"{칸}_now", idx), _수(df, 칸, idx)
        return 지난해 if 새 is None else _먼저(idx, 새, 지난해)
    return 지금


def _야후재무칸(지금: Callable[[str], "pd.Series | None"], 시총: pd.Series) -> dict:
    """야후 재무에만 있는 칸들 — 잉여현금흐름·순부채·유동비율·EV/EBITDA. 미국과 국내가 같은 셈이다.

    EV/EBITDA 는 EBITDA 가 음수면 음수로 둔다(적자 — 화면은 '적자' 로 적고 퀀트는 0점을 준다). 빚을 갚고 남는 현금이 시가총액보다
    많은 회사(EV 가 0 이하)는 배수가 없다"""
    흐름, 현금흐름, 설비 = 지금("fcf"), 지금("ocf"), 지금("capex")
    if 현금흐름 is not None and 설비 is not None:
        셈 = 현금흐름 - 설비
        흐름 = 셈 if 흐름 is None else 흐름.where(흐름.notna(), 셈)
    빚, 현금, 이익 = 지금("debt"), 지금("cash"), 지금("ebitda")
    순부채 = None if 빚 is None or 현금 is None else 빚 - 현금
    ev = None if 순부채 is None else 시총 + 순부채
    return {"fcf": 흐름, "net_debt": 순부채, "current_ratio": _나눔(지금("cur_assets"), 지금("cur_liab")),
            "ev_ebitda": None if ev is None else _나눔(ev.where(ev > 0), 이익, 양수만=False), "_ebitda": 이익}


def _배당_없음(야후: pd.DataFrame | None, idx: pd.Index) -> pd.Series | None:
    """현금흐름표는 있는데 배당 줄이 없는 회사 → 배당수익률 0(야후는 0 인 줄을 빼고 준다), 그 밖은 모름"""
    지금 = _지금값(야후, idx)
    현금흐름, 배당 = 지금("ocf"), 지금("dividends")
    if 현금흐름 is None:
        return None
    없음 = 현금흐름.notna()
    if 배당 is not None:
        없음 &= 배당.isna()
    return pd.Series(np.where(없음, 0.0, np.nan), index=idx)


def _이익성장(선행: pd.Series | None, eps: pd.Series | None) -> pd.Series | None:
    """다음 회계연도 예상 EPS ÷ 최근 1년 EPS − 1 (%). 최근이 적자면 성장률이 뜻이 없다"""
    if 선행 is None or eps is None:
        return None
    return ((선행 / eps.where(eps > 0) - 1) * 100).round(1)


def _시세칸(둠: _둠, idx: pd.Index, 가격: pd.Series, 시세: pd.DataFrame | None, 앞선: tuple = ()) -> None:
    """시세에서 나오는 칸 — 52주 고저·수익률·RSI·베타. 앞선 원천들(국내: KRX·GitHub·네이버)에 없는 것만 1년 시세로"""
    def 값들(칸: str) -> list:
        return [_수(df, 칸, idx) for df in (*앞선, 시세)]
    for 칸 in ("return_1m", "return_3m", "return_1y", "rsi", "beta", *시세만칸):
        둠(칸, *값들(칸))
    for 칸, 견준칸, 넘음 in (("high_52w", "pct_from_52w_high", 가격.gt), ("low_52w", "pct_from_52w_low", 가격.lt)):
        # 고저는 하루에 한 번 받는다 — 그사이 시세가 넘어섰으면 지금 시세가 새 고가·저가다
        끝값 = _먼저(idx, *값들(칸))
        끝값 = 끝값.where(~넘음(끝값), 가격)
        둠(칸, 끝값)
        둠(견준칸, ((가격 / 끝값.where(끝값 > 0) - 1) * 100).round(2))
    if 시세 is None or "days" not in 시세.columns:
        return
    # 빈 칸의 까닭 — 종가가 며칠·몇 달치인가. 물었는데 아무것도 안 온 종목은 0, 아직 안 물은 종목은 모름(blanks)
    날수, 달수, 고점 = (_수(시세, 칸, idx) for 칸 in ("days", "months", "high_52w"))
    물음 = pd.Series(idx.isin(시세.index), index=idx)
    둠("_종가수", 날수.where(날수.notna() | ~물음 | (False if 고점 is None else 고점.notna()), 0.0))
    둠("_달수", pd.Series(np.where(날수.notna(), 0.0, np.nan), index=idx) if 달수 is None
       else 달수.where(달수.notna() | 날수.isna(), 0.0))


# ── 국내 ────────────────────────────────────────────────────
def _국내재무(df: pd.DataFrame | None, idx: pd.Index, 시총: pd.Series) -> dict:
    """마지막 회계연도의 재무 한 벌(DART) → 칸들"""
    if df is None:
        return {}
    매출, 순이익, 자본 = _수(df, "revenue", idx), _수(df, "net_income", idx), _수(df, "equity", idx)
    return {
        "revenue": 매출, "earnings": 순이익,
        "operating_margin": _나눔(_수(df, "op_income", idx), 매출, 100),
        "profit_margin": _나눔(순이익, 매출, 100),
        "roe": _나눔(순이익, 자본, 100),
        "roa": _나눔(순이익, _수(df, "assets", idx), 100),
        "debt_ratio": _나눔(_수(df, "liabilities", idx), 자본, 100),
        "ps_ratio": _나눔(시총, 매출),
    }


def _네이버재무(df: pd.DataFrame | None, idx: pd.Index, 시총: pd.Series, 지금자본: pd.Series) -> dict:
    """네이버 연간 실적 한 벌 → 칸들. ROE·부채비율은 네이버가 낸 것을 쓴다 — 자본이 마이너스를 지나온 회사만 빼고. 네이버의 ROE 는
    순이익 ÷ (지난해와 올해 자본의 평균)이라, 상장하며 우선주를 보통주로 바꾸거나 증자로 자본잠식을 벗어난 회사는 부호가 뒤집혀 온다
    (적자 313억 원인 글로벌테크놀로지가 ROE 953%). 그런 곳은 지금 자본(최근 분기 — BPS × 주식 수)으로 다시 내고, 그때의 음수
    부채비율은 지금 자본이 플러스면 버린다(지금도 마이너스면 둔다 — 자본잠식이라는 표시다)"""
    if df is None:
        return {}
    칸들 = _국내재무(df, idx, 시총)
    순이익, roe, 부채 = 칸들["earnings"], _수(df, "roe", idx), _수(df, "debt_ratio", idx)
    if roe is not None and 순이익 is not None:
        뒤집힘 = roe * 순이익 < 0
        if 부채 is not None:
            뒤집힘 |= 부채 < 0
        roe = roe.where(~뒤집힘, _나눔(순이익, 지금자본, 100))
    if 부채 is not None:
        부채 = 부채.where(~((부채 < 0) & (지금자본 > 0)))
    return {**칸들, "roe": roe, "debt_ratio": 부채}


def _국내야후(원천: dict, idx: pd.Index, 시총: pd.Series) -> tuple[dict, dict]:
    """야후 재무(원화) 한 벌 → (칸들, DART·네이버보다 먼저 쓸 줄만 남긴 칸들). 먼저 쓰는 곳은 최근 1년 실적이 있는 회사와, 매출 흐름을
    야후 것만 쓰는 회사(history.야후매출만 — 반년마다 결산하는 리츠, 네이버와 매출의 정의가 다른 증권사)"""
    야후 = 원천.get("kr_fin")
    if 야후 is None:
        return {}, {}
    지금 = _지금값(야후, idx)
    매출, 순이익, 자본 = 지금("revenue"), 지금("earnings"), 지금("equity")
    # 부채비율은 DART·네이버와 같은 정의로 — 부채총계 ÷ 자본총계(남의 몫까지)
    자본총계 = _먼저(idx, 지금("equity_all"), 자본)
    칸들 = {
        "revenue": 매출, "earnings": 순이익, "_자본": 자본,
        "operating_margin": _먼저(idx, _나눔(지금("op_income"), 매출, 100), _나눔(지금("pretax"), 매출, 100)),
        "profit_margin": _나눔(순이익, 매출, 100),
        "roe": _나눔(순이익, 자본, 100), "roa": _나눔(순이익, 지금("assets"), 100),
        "debt_ratio": _나눔(지금("liabilities"), 자본총계, 100), "ps_ratio": _나눔(시총, 매출),
        "pbr": _나눔(시총, 자본), "per": _나눔(시총, 순이익),
        "dividend_yield": _나눔(지금("dividends"), 시총, 100), **_야후재무칸(지금, 시총),
    }
    먼저 = pd.Series(야후매출만(원천, idx), index=idx)
    for 칸 in ("revenue_now", "earnings_now"):
        if (v := _수(야후, 칸, idx)) is not None:
            먼저 |= v.notna()
    return 칸들, {칸: v.where(먼저) for 칸, v in 칸들.items() if v is not None}


def _국내(idx: pd.Index, 가격: pd.Series, 시총: pd.Series, 원천: dict, 둠: _둠) -> None:
    krx, 네이버, dart, 깃헙, 야후 = (원천.get(k) for k in ("kr_krx", "kr_naver", "kr_dart", "kr_git", "kr_fin"))
    야후칸, 야후먼저 = _국내야후(원천, idx, 시총)
    # 주당 값은 네이버(최근 1년 이익 · 최근 분기 자본 · 지난 1년 배당 — 종목 상세가 쓰는 값)가 먼저다. KRX 것은 지난 회계연도의
    # 것이라 이익이 크게 바뀐 해에는 딴 회사처럼 보인다: 삼성전자 PER 27.84배(네이버 5.78배), 배당 0.91%(3.27%)
    eps, bps = (_먼저(idx, _수(네이버, 칸, idx), _수(krx, 칸, idx)) for 칸 in ("eps", "bps"))
    네이버률 = _먼저(idx, _나눔(_수(네이버, "dps", idx), 가격, 100, 양수만=False), _수(네이버, "dividend_yield", idx))
    dps = _먼저(idx, _수(네이버, "dps", idx), (네이버률 * 가격 / 100).round(0), _수(krx, "dps", idx))
    선행eps = _수(네이버, "forward_eps", idx)
    # DART 의 순이익·자본으로 낸 PER·PBR 은 뒤쪽 갈래 — 비지배지분까지 든 값이라 어림이다. 야후 것은 네이버가 주당 값을 안 주는
    # 종목(코넥스 · 막 상장한 곳 · 해외 회사)
    순이익d, 자본d = _수(dart, "net_income", idx), _수(dart, "equity", idx)
    주식수 = (시총 / 가격.where(가격 > 0)).where(시총 > 0)
    야후순익 = 야후칸.get("earnings")
    둠("eps", eps, None if 야후순익 is None else (야후순익 / 주식수).round(0))

    def 모르면(배수: pd.Series | None, 주당: pd.Series) -> pd.Series | None:
        """남이 낸 배수는 주당 값을 모르는 종목에만 — 아는데 0 이하(적자·자본잠식)면 배수가 없는 것이다"""
        return None if 배수 is None else 배수.where(주당.isna())
    둠("per", _나눔(가격, eps), *(모르면(v, eps) for v in (_수(네이버, "per", idx), _수(krx, "per", idx), _나눔(시총, 순이익d),
                                                야후칸.get("per"))))
    둠("pbr", _나눔(가격, bps), *(모르면(v, bps) for v in (_수(네이버, "pbr", idx), _수(krx, "pbr", idx), _나눔(시총, 자본d),
                                                야후칸.get("pbr"))))
    둠("dividend_rate", dps)
    둠("dividend_yield", 네이버률, _나눔(_수(krx, "dps", idx), 가격, 100, 양수만=False), _수(krx, "dividend_yield", idx),
       야후칸.get("dividend_yield"), _배당_없음(야후, idx))
    둠("forward_eps", 선행eps)
    둠("forward_per", _나눔(가격, 선행eps), _수(네이버, "forward_per", idx))
    둠("forward_eps_growth", _이익성장(선행eps, eps))
    _시세칸(둠, idx, 가격, 원천.get("kr_px"), (krx, 깃헙, 네이버))
    # 재무 — 최근 1년 실적(야후) → 마지막 회계연도: DART(연결 재무제표) → 네이버 연간 실적 → 야후. 칸 제목이 '매출(1년)' 이고 PER 도
    # 최근 네 분기의 것이다. 칸마다 한 원천의 값끼리 낸다(DART 매출 ÷ 네이버 영업이익 처럼 섞지 않는다)
    재무들 = [야후먼저, _국내재무(dart, idx, 시총), _네이버재무(네이버, idx, 시총, bps * 주식수), 야후칸]
    for 칸 in ("revenue", "earnings", "operating_margin", "profit_margin", "roe", "roa", "debt_ratio", "ps_ratio",
              "fcf", "net_debt", "current_ratio", "ev_ebitda", "_ebitda"):
        둠(칸, *(재무.get(칸) for 재무 in 재무들))
    둠("_자본", bps, 자본d, 야후칸.get("_자본"))


# ── 미국 ────────────────────────────────────────────────────
def _미국(idx: pd.Index, 가격: pd.Series, 시총: pd.Series, 원천: dict, 둠: _둠) -> None:
    sec, 호가 = 원천.get("us_sec"), 원천.get("us_q")
    호가eps, 호가배당 = _수(호가, "eps", idx), _수(호가, "dividend_yield", idx)
    시세eps, 배당률, 매출 = None, None, None
    if sec is not None:
        # 최근 1년·최근 분기 값은 야후 재무로 채운 줄에만 있다(statements.연간재무_줄)
        지금 = _지금값(sec, idx)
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
        둠("_eps배율", 배율)
        둠("revenue", 매출)
        둠("earnings", 순이익)
        둠("pbr", _나눔(주식수 * 가격, 자본))
        둠("ps_ratio", _나눔(시총, 매출))
        둠("roe", _나눔(순이익, 자본, 100))
        둠("roa", _나눔(순이익, 지금("assets"), 100))
        # 은행·보험은 영업이익 줄이 없다 — 야후 요약처럼 세전이익으로
        둠("operating_margin", _나눔(지금("op_income"), 매출, 100), _나눔(지금("pretax"), 매출, 100))
        둠("profit_margin", _나눔(순이익, 매출, 100))
        둠("debt_ratio", _나눔(지금("liabilities"), 자본, 100))
        둠("_자본", 자본)
        for 칸, 값 in _야후재무칸(지금, 시총).items():
            둠(칸, 값)
        # 주당 배당을 모르면(야후 연간 재무 줄) 보통주에 나눠 준 돈 전부 × 시세 ÷ 시가총액 — EPS 처럼 시세 1주의 몫이 된다
        if (배당총액 := 지금("dividends")) is not None:
            dps = _먼저(idx, dps, (배당총액 * 가격 / 시총.where(시총 > 0)).round(4))
        둠("dividend_rate", dps)
        배당률 = _나눔(dps, 가격, 100, 양수만=False)
    둠("dividend_yield", 배당률, 호가배당, _배당_없음(원천.get("us_fin"), idx))
    # 내년 예상 — 야후 호가 → 핀허브(야후가 못 준 종목). 예상이 적자면 배수도 음수로 둔다(종목별 야후 줄도 그렇다)
    호가예상, 핀예상 = _수(호가, "forward_eps", idx), _수(원천.get("us_fh"), "forward_eps", idx)
    미국 = 원천.get("us_home", pd.Series(False, index=idx))
    if (원래돈 := _글자(sec, "fin_fx", idx)) is not None:
        미국 &= 원래돈.isna()                           # 나스닥 목록이 나라를 미국으로 적은 ADR(렌토킬 — 장부는 파운드)
    eps, 호가의것 = _최근EPS(idx, 호가eps, 시세eps, _먼저(idx, 호가예상, 핀예상), 미국)
    둠("eps", eps)
    둠(호가이익칸, 호가의것.astype(float).where(호가의것))
    둠("per", _나눔(가격, eps))
    if 호가예상 is not None:
        호가예상 = 호가예상.where(~_쪼갠예상(호가예상, eps, 매출, 가격, 시총))
    선행eps = _먼저(idx, 호가예상, 핀예상)
    둠("forward_eps", 선행eps)
    둠("forward_per", _나눔(가격, 선행eps, 양수만=False))
    둠("forward_eps_growth", _이익성장(선행eps, eps))
    _시세칸(둠, idx, 가격, 원천.get("us_px"))


# ── ETF ─────────────────────────────────────────────────────
def _ETF(idx: pd.Index, 가격: pd.Series, 시총: pd.Series, 원천: dict, 둠: _둠) -> None:
    """ETF 표는 미국·국내가 함께다. 분배금은 네이버 해외 목록의 1년 주당 배당 → 야후 호가·네이버 종합의 분배율. 네이버의 0 은 막
    상장해 아직 못 센 것이기도 해서 뒤의 것이 있으면 그것을 쓴다"""
    정보 = 원천.get("etf_info")
    dps, 분배율 = _수(원천.get("us_nv"), "dps", idx), _수(정보, "dividend_yield", idx)
    둠("dividend_rate", dps)
    낸것 = None if dps is None else _나눔(dps, 가격, 100, 양수만=False)
    둠("dividend_yield", None if 낸것 is None else 낸것.where(낸것 > 0), 분배율, 낸것)
    둠("per", _수(정보, "per", idx))
    둠("expense_ratio", _수(정보, "expense_ratio", idx), _수(원천.get("etf_fee"), "expense_ratio", idx))
    _시세칸(둠, idx, 가격, 원천.get("etf_px"))


# ── 표를 다 합친 뒤 ─────────────────────────────────────────
def PEG(칸들: dict, idx: pd.Index) -> pd.Series:
    """PER ÷ 이익 성장률 — 야후가 준 것 → 지난 3년 EPS 성장률로 → 내년 예상 EPS 성장률로. 이익이 줄거나 적자면 없다"""
    per = 칸들.get("per")
    return _먼저(idx, 칸들.get("peg_ratio"), *(
        _나눔(per.where(per > 0), 칸들.get(칸)) if per is not None else None for 칸 in ("eps_cagr_3y", "forward_eps_growth")))


#: 시장 → (무엇을 물었나, 어느 원천에 차례로, 종목별 야후 줄의 요약(info)도 첫 원천에 물은 것으로 치나). 요약이 왔어도 총보수는 안
#: 들었을 수 있다. 원천이 둘이면 앞의 것이 못 준 종목만 뒤의 것에 묻는다 — 뒤의 것까지 물어야 '없다' 고 적는다
_물은곳 = {"KR": ((물은재무, ("kr_fin",), True), (물은예상, ("kr_naver",), True)),
        "US": ((물은재무, ("us_fin",), True), (물은예상, ("us_q", "us_fh"), True)),
        "ETF": ((물은정보, ("etf_info",), True), (물은보수, ("etf_info", "etf_fee"), False))}


def 물은것(시장: str, idx: pd.Index, 풍: pd.DataFrame, 원천: dict, 뒤에안묻는: np.ndarray | None = None) -> pd.Series:
    """종목마다 무엇을 물어봤나(물은재무·물은예상·물은정보·물은보수를 더한 수) — 빈 칸이 '자료 없음' 인지 '아직 안 물음' 인지 가른다
    (blanks). 종목별 야후 줄은 요약(info)이 온 것만 물은 것으로 친다. 옛 받는 법(판)으로 받은 줄도 안 물은 것이다 — 새 칸을 받기
    시작한 날 다시 물을 때까지 몇천 곳의 순부채·유동비율이 '자료 없음' 이었다(운영).

    뒤에안묻는 — 두 번째 원천(핀허브 예상 PER · 네이버 해외 ETF 총보수)에는 묻지 않는 종목인가: 우선주·워런트, 국내 ETF. 그 원천을 아예 안
    쓰는 때(열쇠가 없다 — 원천의 '끈것')와 함께, 첫 원천에 물은 것으로 끝이다. ETF 는 야후가 그 종목을 알고 답했는지(받은정보)도 —
    물었는데 모르는 종목의 빈 PER 을 '해당 없음' 이라 적지 않게"""
    판들, 끈것 = 원천.get("줄판") or {}, 원천.get("끈것") or ()
    요약 = _수(풍, "info_at", idx)
    안물음 = np.zeros(len(idx), dtype=bool)
    요약 = 안물음 if 요약 is None else 요약.notna().to_numpy()

    def 물었나(원: str) -> np.ndarray:
        if (df := 원천.get(원)) is None:
            return 안물음
        return idx.isin(df.index[df["v"] == 판들[원]] if 원 in 판들 and "v" in df.columns else df.index)
    합 = np.zeros(len(idx))
    for 무엇, (첫, *뒤), 요약도 in _물은곳.get(시장, ()):
        물음 = 물었나(첫) | (요약 if 요약도 else 안물음)
        for 원 in 뒤:
            물음 = 물었나(원) | (물음 & (np.ones(len(idx), dtype=bool) if 원 in 끈것 else 안물음 if 뒤에안묻는 is None else 뒤에안묻는))
        합 = 합 + np.where(물음, float(무엇), 0.0)
    if 시장 == "ETF":
        앎 = 요약 | idx.isin(ETF_아는곳(원천.get("etf_info")))
        합 = 합 + np.where(앎 if 뒤에안묻는 is None else 앎 & ~뒤에안묻는, float(받은정보), 0.0)
    return pd.Series(합, index=idx)


def ETF_아는곳(정보: pd.DataFrame | None) -> list:
    """야후 호가가 답한 ETF 들 — 총보수·순자산·PER 가운데 하나라도 왔다(물었는데 모르는 종목은 빈 줄로 남는다)"""
    칸들 = [] if 정보 is None else [k for k in ("expense_ratio", "net_assets", "per") if k in 정보.columns]
    return list(정보.index[정보[칸들].notna().any(axis=1)]) if 칸들 else []
