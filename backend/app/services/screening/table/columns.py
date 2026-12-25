"""스크리닝 표의 칸 이름과 규칙, 업종을 한글로."""
from __future__ import annotations

from app.services.market.yf_service.screening_row import 스크리닝_숫자키
from app.services.market.yf_service.symbols import _SECTOR_KO

#: 거르고 세울 수 있는 숫자 칸 + 묶음 시세로 다시 나눌 때 쓰는 칸
숫자칸 = tuple(sorted(스크리닝_숫자키)) + (
    "high_52w", "low_52w", "dividend_rate", "forward_eps", "scanned_at", "fin_at")
글자칸 = ("name", "name_en", "market", "exchange", "sector", "industry", "country",
         "currency", "fin_currency", "domain")
목록칸 = ("fin_years", "rev_hist", "eps_hist")
#: 화면에 정수로 보내는 칸(예전 줄과 같게)
_정수칸 = frozenset({"volume", "market_cap", "ipo_year"})
#: 종목별 야후 줄에서 안 쓰는 칸 — 야후의 부채비율은 '빌린 돈 ÷ 자본', 원천의 것은 부채총계 ÷ 자본총계라 한 칸에 섞이지 않게(요즘
#: 줄에는 없지만 담아 둔 옛 줄에 있다)
_야후줄_안씀 = frozenset({"debt_ratio"})
#: 시장마다, 원천을 종목별 야후 줄보다 먼저 쓰는 칸
#:   국내       주당 값과 배당은 네이버 것 — 종목 상세도 네이버를 먼저 쓴다. 야후의 국내 EPS 는 지난 회계연도 것이라 섞으면 삼성전자가
#:              PER 27.8배인데 삼성전자우는 4.9배였고, 배당수익률은 10.01%(네이버 0.9%)였다. 베타는 야후가 국내 종목을 미국 지수에
#:              견준 값이라 코스피에 견준 것을. 52주 고저도 네이버 것(장중 고가·저가) — 야후 줄의 것은 배당만큼 낮춘 종가라
#:              삼성전자 최고가가 종목 상세는 380,000원, 스크리닝은 355,930원이었다
#:   ETF        야후 요약의 배당수익률·PER 은 묵은 곳이 많고(naver_world 머리말), 베타는 세 해짜리라 정의가 다르다
_원천먼저 = {"US": frozenset(),
         "KR": frozenset({"eps", "per", "pbr", "beta", "forward_eps", "forward_per", "forward_eps_growth",
                          "dividend_rate", "dividend_yield", "high_52w", "low_52w", "pct_from_52w_high",
                          "pct_from_52w_low"}),
         "ETF": frozenset({"dividend_rate", "dividend_yield", "beta", "per"})}
#: 0 이하면 '싸다' 가 아니라 '셀 수 없다'(적자·자본잠식)인 배수 — 표에는 그대로 두고(퀀트가 0점으로 매긴다), 거르고 세우고 화면에
#: 보낼 때는 없는 값으로 본다. 예전엔 'EV/EBITDA 10 이하' 에 적자 회사가 먼저 걸렸다
배수칸 = frozenset({"per", "forward_per", "pbr", "peg_ratio", "ev_ebitda"})
#: 음수면 '셀 수 없다'(자본잠식)인 칸 — 배수처럼 다룬다. 0 은 빚이 없다는 뜻이라 그대로 보인다. 예전엔 '부채비율 100% 이하' 에
#: 자본이 마이너스인 회사(−1,328%)가 맨 앞에 섰다
음수없는칸 = frozenset({"debt_ratio"})
#: 빈 칸의 까닭(blanks)을 고를 때만 보는 안쪽 칸 — 자본, EBITDA, 1년 시세의 종가 수, 베타를 잰 달 수, 무엇을 물어봤나(아래)
달수칸 = "_달수"
속칸 = ("_자본", "_ebitda", "_종가수", 달수칸)
#: 베타는 견줄 달이 이만큼 있어야 낸다(prices.베타_최소달 과 같은 수)
베타달수 = 12
#: 지금 자본이 0 이하인가(1.0) — ROE·PBR·부채비율이 뜻이 없다. 종목 화면과 퀀트도 이것을 본다
잠식칸 = "_자본잠식"
물음칸 = "_물음"
#: 받은정보 — 물은 데서 그 ETF 를 알고 답했다(PER 이 비었으면 정말 없는 것이다). 틀린PER — 주기는 했는데 말이 안 되는 값이라 뺐다.
#: 이익없음 — 채권·원자재·거꾸로 펀드라 묻기 전에도 PER 이 없는 줄 안다
물은재무, 물은예상, 물은정보, 물은보수, 받은정보, 틀린PER, 이익없음 = 1, 2, 4, 8, 16, 32, 64
#: 베타의 크기가 이보다 크면 틀린 값이다 — 가장 크게 움직이는 세 배짜리 ETF 도 6 안팎이다. 야후 요약은 변동성 ETF 에 −133 을, 우리 셈은
#: 거래가 멈췄던 종목에 −115 를 냈다(prices.국내_튄달)
베타_한도 = 15
#: 4년 흐름 — 해 수와, 원천에서 낸 흐름의 돈(SEC 는 달러로 적은 값만 받고, DART·KRX 는 원이다)
흐름해수 = 4
_흐름돈 = {"US": "USD", "KR": "KRW"}
#: 퀀트(성장 점수)가 쓰는 전년 대비 성장률 — 화면에는 안 보내는 안쪽 칸
성장칸 = ("_rev_yoy", "_ni_yoy", "_op_yoy")
#: 최근 1년 실적으로 낸 줄인가(1.0) — 종목 화면이 PER·ROE·이익률까지 이 표의 것을 쓴다(fundamentals_service.표의_지표)
최근칸 = "_최근재무"
#: 야후 호가가 적은 최근 1년 EPS 를 쓴 해외 줄인가(1.0) — 재무는 아직 지난해 것이어도 EPS·PER 은 새것이다
호가이익칸 = "_호가이익"
#: 회사가 장부를 쓰는 돈('USD'·'TWD' …) — 야후 재무를 받은 줄만 안다. 화면에는 안 보낸다: 예상치·옛 기록이 어느 돈인지 가릴 때
#: 본다(fundamentals_service.시세돈_장부인가)
장부돈칸 = "_장부돈"
#: 종목별 야후 줄(주요 종목)의 요약이 이보다 묵었으면(초) 최근 1년 실적으로 낸 이 칸들을 먼저 쓴다. 요약은 여섯 시간마다 오지만
#: 야후가 서버를 막으면 몇 주도 묵는다. 그보다 짧으면 요약이 낫다 — 이쪽 재무는 발표보다 몇 주 늦게 온다(마이크론은 발표 한 주
#: 뒤에도 앞 분기 것이었다: 1년 매출 1,332억 달러 — 요약은 1,832억)
요약_묵음 = 14 * 86400
_최근먼저칸 = frozenset({"eps", "per", "pbr", "ps_ratio", "revenue", "earnings", "roe", "roa", "operating_margin",
                   "profit_margin", "fcf", "net_debt", "current_ratio", "ev_ebitda", "dividend_rate", "dividend_yield",
                   "forward_eps", "forward_per", "forward_eps_growth"})
#: 야후 호가의 EPS 를 쓴 줄(호가이익칸)에서 그 EPS 와 한 벌인 칸 — 요약보다 먼저 쓴다(build._요약보다_먼저)
_주당이익칸 = frozenset({"eps", "per", "forward_eps", "forward_per", "forward_eps_growth"})
#: 최근 1년 실적이 있으면 요약이 새것이어도 그것으로 내는 칸 — 야후 요약의 ROA 는 순이익이 아니라 영업이익으로 낸 것이고(코카콜라 13.8%,
#: 순이익으로는 9.6%), 영업이익률은 최근 한 분기의 것이라 한 칸에 두 뜻이 섞인다
_한뜻칸 = frozenset({"roa", "operating_margin"})
#: 3년 성장률 — 화면에 보이는 네 해 흐름의 것(원천의 흐름을 쓰는 줄은 원천의 성장률)
흐름성장칸 = frozenset({"rev_cagr_3y", "eps_cagr_3y"})
#: 1년 시세(야후 spark)에서만 오는 칸 — 퀀트가 6-1 모멘텀·200일선·변동성을 전 종목 분포로 매긴다(예전엔 한 종목만
#: 2년 시세로 내고 전 종목 자료가 없어 고정 기준이었다 — 순위를 낼 때 내 종목만 지표가 더 많았다)
시세만칸 = ("return_6m", "ma200_dev", "volatility")
#: 전년 대비를 낼 원천들과 저마다의 순이익 칸 이름, 영업이익 칸 이름(지난해 값은 끝에 _prev)
_재무칸 = {"US": ((("us_sec", "earnings"), ), "op_income"),
       "KR": ((("kr_dart", "net_income"), ("kr_naver", "net_income"), ("kr_fin", "earnings")), "op_income")}

#: 나스닥 업종(영문) → 한글. 야후 업종은 yf_service._SECTOR_KO — 두 갈래가 한 표에 섞여도
#: 같은 업종은 같은 이름이 되게 맞춘다(안 그러면 고르기 목록에 '금융' 과 '금융서비스' 가 따로 선다)
나스닥업종_한글 = {
    "Technology": "기술", "Telecommunications": "통신서비스", "Health Care": "헬스케어",
    "Finance": "금융", "Real Estate": "부동산", "Consumer Discretionary": "경기소비재",
    "Consumer Staples": "필수소비재", "Industrials": "산업재", "Basic Materials": "소재",
    "Energy": "에너지", "Utilities": "유틸리티", "Miscellaneous": "기타",
}
#: 야후 업종 중 나스닥 이름에 맞춰 부르는 것(종목 상세는 yf_service._SECTOR_KO 그대로)
_야후업종_맞춤 = {"Financial Services": "금융", "Financials": "금융"}


def 업종_한글(업종: object) -> str | None:
    if not isinstance(업종, str) or not 업종.strip():
        return None
    return 나스닥업종_한글.get(업종) or _야후업종_맞춤.get(업종) or _SECTOR_KO.get(업종) or 업종
