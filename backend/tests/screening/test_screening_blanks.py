"""스크리닝 — 빈 칸이 없게: 받은 것을 어느 칸에 어떻게 쓰나, 그래도 비는 칸에는 무슨 까닭을 적나.

사용자: "스크리닝에 안나오는 지표 없도록 해줘". 받을 수 있는 값은 다 채우고, 값이 없는 칸(적자 회사의 PER, 은행의 유동비율, 상장한 지
석 달 된 종목의 1년 수익률)에는 '—' 대신 까닭을 적는다. 서버가 아직 안 물어본 칸은 '받는 중' 이다.
"""
import re

import pytest
from helpers import 화면글

from app.services.screening import service as S
from app.services.screening.table import blanks as B
from app.services.screening.table import 배수_가림, 잠식칸, 최근칸
from app.services.screening.table.blanks import 까닭들
from app.services.screening.table.build import 만들기
from app.services.screening.table.history import 원천표

다물음 = 31.0


def _까닭(ETF: bool = False, **값) -> dict:
    """그 값만 아는 종목의 {빈 칸: 까닭} — 물어볼 것은 다 물어본 것으로"""
    r = {"_물음": 다물음, **값}
    return 까닭들(r, 배수_가림({k: v for k, v in r.items() if not k.startswith("_") and v is not None}), ETF)


class Test까닭:
    @pytest.mark.parametrize("칸, 값, 낱말", [
        ("per", {"eps": -1.2}, "적자"),
        ("per", {"earnings": -5e9}, "적자"),
        ("per", {"eps": 0.0, "earnings": -5e5}, "적자"),                    # EPS 0 은 반올림된 것 — 순이익으로 가른다
        ("per", {"eps": 0.0}, "해당 없음"),
        ("per", {}, "자료 없음"),
        ("forward_per", {"forward_eps": -0.5}, "적자 예상"),
        ("forward_per", {"forward_per": -12.0}, "적자 예상"),
        ("forward_per", {}, "추정 없음"),
        ("forward_eps_growth", {"forward_eps": 1.0, "eps": -1.0}, "흑자 예상"),
        ("forward_eps_growth", {"forward_eps": -1.0, "eps": -2.0}, "적자 예상"),
        ("forward_eps_growth", {}, "추정 없음"),
        ("peg_ratio", {"per": 12.0, "eps_cagr_3y": -5.0}, "역성장"),
        ("peg_ratio", {"per": 12.0}, "추정 없음"),
        ("peg_ratio", {"eps": -1.0, "eps_cagr_3y": 5.0}, "적자"),
        ("pbr", {"_자본": -3e9}, "자본잠식"),
        ("roe", {"_자본": -3e9, "earnings": 1e9}, "자본잠식"),
        ("debt_ratio", {"_자본": -3e9}, "자본잠식"),
        ("ev_ebitda", {"_ebitda": -1e9, "roa": -3.0}, "적자"),
        ("ev_ebitda", {"_ebitda": 1e9, "market_cap": 5e9, "net_debt": -7e9, "roa": 3.0}, "순현금"),
        ("ev_ebitda", {"roa": 0.8, "market_cap": 5e9, "net_debt": -7e9}, "해당 없음"),   # 증권사 — EBITDA 를 안 적는다
        ("current_ratio", {"roa": 0.8}, "해당 없음"),                          # 은행 — 유동자산을 따로 안 적는다
        ("net_debt", {"earnings": 1e9}, "자료 없음"),
        ("revenue", {"earnings": -5e7}, "매출 없음"),
        ("ps_ratio", {"earnings": -5e7}, "매출 없음"),
        ("operating_margin", {"revenue": 0.0}, "매출 없음"),
        ("profit_margin", {"earnings": -5e7}, "매출 없음"),
        ("rev_hist", {"_자본": 1e7}, "매출 없음"),
        ("rev_cagr_3y", {"_자본": 1e7}, "매출 없음"),
        ("rev_cagr_3y", {"revenue": 9.0, "rev_hist": [7.0, 8.0, 9.0]}, "3년 미만"),
        ("rev_cagr_3y", {"revenue": 9.0, "rev_hist": [None, 7.0, 8.0, 9.0]}, "자료 없음"),
        ("rev_cagr_3y", {"revenue": 9.0, "rev_hist": [0.0, 7.0, 8.0, 9.0]}, "매출 없음"),
        ("eps_cagr_3y", {"eps_hist": [-1.0, 0.5, 1.0, 2.0]}, "흑자 전환"),
        ("eps_cagr_3y", {"eps_hist": [1.0, 0.5, 1.0, -2.0]}, "적자 전환"),
        ("eps_cagr_3y", {"eps_hist": [-1.0, 0.5, 1.0, -2.0]}, "적자 지속"),
        ("eps_cagr_3y", {"eps_hist": [0.5, 1.0, 2.0]}, "3년 미만"),
        ("eps_cagr_3y", {"eps_hist": [0.5, 1.0, 2.0, None]}, "자료 없음"),
        ("eps_hist", {"eps_hist": [None, None]}, "자료 없음"),
        ("beta", {"_종가수": 250.0, "_달수": 7.0}, "1년 미만"),
        ("beta", {"_종가수": 60.0, "_달수": 0.0}, "1년 미만"),
        ("beta", {"_종가수": 250.0, "_달수": 0.0}, "자료 없음"),
        ("return_1y", {"_종가수": 100.0}, "1년 미만"),
        ("return_3m", {"_종가수": 40.0}, "3개월 미만"),
        ("return_1m", {"_종가수": 10.0}, "1개월 미만"),
        ("rsi", {"_종가수": 10.0}, "1개월 미만"),
        ("return_1y", {"_종가수": 0.0}, "자료 없음"),
        ("dividend_yield", {}, "자료 없음"),
        ("sector", {}, "자료 없음"),
    ])
    def test_칸마다_맞는_낱말(self, 칸, 값, 낱말):
        assert _까닭(**값)[칸] == 낱말

    def test_막_상장해_첫_공시_전인_회사(self):
        글 = _까닭(_종가수=60.0)
        assert {글[k] for k in ("eps", "per", "roa", "revenue", "ps_ratio", "fcf", "rev_hist", "pbr")} == {"첫 공시 전"}
        assert _까닭(_종가수=250.0)["eps"] == "자료 없음", "상장한 지 1년이 넘었는데 없으면 안 내는 회사다"

    def test_아직_안_물어본_칸은_받는_중(self):
        """까닭을 지어내지 않는다 — 서버가 받으면 값이나 까닭으로 바뀐다. 예전엔 '—' 라 안 나오는 지표로 보였다"""
        assert set(까닭들({}, {}).values()) == {"받는 중"} == set(까닭들({}, {}, ETF=True).values())
        글 = 까닭들({"_물음": 2.0}, {})
        assert {칸 for 칸, 낱말 in 글.items() if 낱말 != "받는 중"} == {"forward_per", "forward_eps_growth"} and 글["forward_per"] == "추정 없음"
        assert 까닭들({"_물음": 4.0}, {}, ETF=True)["expense_ratio"] == "받는 중", "배당·PER 은 물었는데 총보수는 아직이다"

    def test_아는_값에서_나오는_까닭은_안_물어봤어도_적는다(self):
        글 = 까닭들({"eps": -1.0, "_자본": -5.0}, {"eps": -1.0})
        assert (글["per"], 글["peg_ratio"], 글["pbr"], 글["roe"]) == ("적자", "적자", "자본잠식", "자본잠식")

    def test_값이_있는_칸에는_안_적는다(self):
        assert "per" not in _까닭(per=12.0, eps=3.0) and "eps" not in _까닭(per=12.0, eps=3.0)
        assert "rev_hist" not in _까닭(rev_hist=[None, 3.0], revenue=3.0)

    def test_ETF_에는_ETF_칸의_까닭만(self):
        글 = _까닭(ETF=True, _종가수=250.0, _달수=0.0)
        assert 글.pop("per") == "해당 없음" and set(글.values()) == {"자료 없음"}
        assert set(글) == {"beta", "market_cap", "dividend_yield", "expense_ratio", "rsi", "return_1m", "return_3m", "return_1y",
                          "pct_from_52w_high", "pct_from_52w_low"}, "매출·ROE 의 까닭을 적지 않는다"
        assert _까닭(ETF=True, _종가수=40.0)["per"] == "자료 없음", "막 상장한 ETF 는 아직 안 나온 것이다"
        assert 까닭들({"_물음": 4.0}, {}, ETF=True)["per"] == "자료 없음", "물은 데서 모르는 ETF 라면 PER 이 없는 ETF 인지도 모른다"

    @pytest.mark.parametrize("달수, 종가수, 낱말", [(5.0, 100.0, "1년 미만"), (0.0, 40.0, "1년 미만"), (0.0, 250.0, "자료 없음"),
                                            (60.0, 250.0, "자료 없음"), (None, 250.0, "받는 중")])
    def test_베타가_빈_까닭(self, 달수, 종가수, 낱말):
        """견줄 달이 넉넉한데 빈 것은 값이 틀려서 뺀 것이다 — '1년 미만' 이 아니다"""
        assert 까닭들({"_달수": 달수, "_종가수": 종가수}, {}).get("beta") == 낱말

    def test_화면이_풀이를_단_낱말은_서버가_쓰는_것이다(self):
        """화면(screeningDefs)은 낱말로 풀이(손가락을 올리면 나오는 글)를 찾는다 — 한쪽만 고치면 풀이가 조용히 사라진다"""
        풀이 = re.search(r"const 까닭풀이[^{]*\{(.*?)\n\};", 화면글("components/screening/screeningDefs.ts"), re.S).group(1)
        낱말들 = set(re.findall(r'^\s*"([^"]+)":', 풀이, re.M))
        assert len(낱말들) >= 8 and 낱말들 <= {v for v in vars(B).values() if isinstance(v, str)}


class Test0_이하인_배수:
    """적자 회사의 EV/EBITDA −3배는 '싸다' 가 아니라 '셀 수 없다' 다 — 예전엔 'EV/EBITDA 10 이하' 의 첫 줄이 적자 회사였다"""

    def _표(self):
        return 만들기("US", [{"symbol": s, "price": 10.0, "market_cap": 1e9} for s in ("GOOD", "LOSS", "NONE")],
                    [{"symbol": "GOOD", "ev_ebitda": 8.0, "per": 12.0, "eps": 1.0}, {"symbol": "LOSS", "ev_ebitda": -3.0, "eps": -2.0}], {})

    def test_거르기와_세우기에서_없는_값으로(self):
        표 = self._표()
        줄들, 수 = 표.결과({"ev_ebitda": {"max": 10}}, "", "ev_ebitda", False, 0, 10)
        assert 수 == 1 and [r["symbol"] for r in 줄들] == ["GOOD"]
        줄들, _ = 표.결과({}, "", "ev_ebitda", False, 0, 10)
        assert 줄들[0]["symbol"] == "GOOD", "낮은 순의 맨 앞에 적자 회사가 서지 않는다"

    def test_화면에는_값_대신_까닭_퀀트에는_값_그대로(self):
        표 = self._표()
        줄 = 표.보일줄("LOSS")
        assert "ev_ebitda" not in 줄 and (줄["why"]["ev_ebitda"], 줄["why"]["per"]) == ("적자", "적자")
        assert 표.한줄("LOSS")["ev_ebitda"] == -3.0 and "why" not in 표.한줄("LOSS")
        결과 = {r["symbol"]: r for r in 표.결과({}, "", "market_cap", True, 0, 10)[0]}
        assert 결과["LOSS"] == 줄 and 표.보일줄("없음") is None
        assert 배수_가림({"per": -1.0, "pbr": 0, "forward_per": 5.0, "roe": -4.0}) == {"forward_per": 5.0, "roe": -4.0}

    def test_종목_상세와_투자지표도_적자의_배수를_안_채운다(self, monkeypatch):
        from app.api.routes.stocks.price import 표로_채운_상세
        from app.services.fundamentals.fundamentals_service import 표로_채운_지표
        줄 = {"per": -7.0, "ev_ebitda": -3.0, "roe": -20.0, "beta": 0.9, "market_cap": 1000}
        monkeypatch.setattr(S, "한종목", lambda 시장, 종목: 줄 if 시장 == "KR" else None)
        상세 = 표로_채운_상세("KR", "005930", {"price": 10.0, "beta": 0.3, "peg": 625.82, "market_cap": 1000})
        assert 상세.get("per") is None and 상세.get("ev_ebitda") is None and 상세["roe"] == -20.0
        assert (상세["beta"], 상세["peg"]) == (0.9, None), "국내 종목의 베타(코스피)와 PEG 는 표의 것 — 스크리닝과 같은 값이 나온다"
        국내, 해외 = (표로_채운_지표({"beta": 0.3, "peg": 625.82}, 줄, m) for m in ("KR", "US"))
        assert (국내["beta"], 국내["peg"]) == (0.9, None) and (해외["beta"], 해외["peg"]) == (0.9, 625.82)
        assert 표로_채운_지표({"beta": 0.3}, {"peg_ratio": 1.2}, "KR") == {"beta": 0.3, "peg": 1.2}, "표에 베타가 아직 없으면 있던 것"
        assert "per" not in 국내


class Test자본잠식:
    """자본이 마이너스면 ROE 는 부호가 뒤집히고(적자 ÷ 마이너스 = 플러스) PBR·부채비율은 뜻이 없다"""

    def _해외(self, **원천):
        기초 = [{"symbol": s, "price": 10.0, "market_cap": 1000.0} for s in ("DEBT", "THIN", "GOOD")]
        풍부 = [{"symbol": "DEBT", "roe": 207.0, "pbr": -64.0}, {"symbol": "THIN", "roe": 2679.0, "pbr": 55.5}]
        재무 = {"revenue": 400.0, "earnings": 90.0, "assets": 900.0, "liabilities": 1000.0, "equity": -100.0}
        return 만들기("US", 기초, 풍부, {"us_fin": 원천표("us_fin", {"DEBT": 재무, "THIN": 재무, "GOOD": {**재무, "equity": 300.0, "liabilities": 600.0}})})

    def test_ROE_를_비우고_까닭을_적는다(self):
        """라스베이거스샌즈 ROE 207% · 로블록스 −540% 가 수익성 순위에 섰다(운영)"""
        표 = self._해외()
        줄 = 표.보일줄("DEBT")
        assert not {"roe", "pbr", "debt_ratio"} & set(줄) and {줄["why"][k] for k in ("roe", "pbr", "debt_ratio")} == {"자본잠식"}
        assert 표.한줄("DEBT")[잠식칸] == 1.0 and 표.한줄("DEBT")["pbr"] == -64.0, "퀀트가 최저점을 주게 음수 PBR 은 표에 둔다"
        assert 잠식칸 not in 표.한줄("GOOD") and 표.보일줄("GOOD")["roe"] == 30.0

    def test_최근_분기의_PBR_이_양수면_자본잠식이_아니다(self):
        """HP — 지난 회계연도의 자본은 마이너스인데 지금은 조금 플러스다. 부채비율만 셀 수 없다"""
        줄 = self._해외().보일줄("THIN")
        assert (줄["roe"], 줄["pbr"]) == (2679.0, 55.5) and 줄["why"]["debt_ratio"] == "자본잠식"

    def _국내(self, **줄):
        return 만들기("KR", [{"symbol": s, "price": 100.0, "market_cap": 1000.0} for s in ("950000", "005930")], [], {
            "kr_naver": 원천표("kr_naver", {"950000": 줄, "005930": {"eps": 5.0, "bps": 50.0, "net_income": 50.0, "roe": 10.0, "debt_ratio": 0.0}})})

    def test_상장하며_자본이_플러스가_된_회사의_ROE_는_지금_자본으로(self):
        """글로벌테크놀로지 — 적자가 313억 원인데 ROE 953%, 부채비율 −355%. 네이버는 지난해와 올해 자본의 평균으로 나누는데, 상장 전에는
        우선주가 빚으로 잡혀 자본이 마이너스였다"""
        표 = self._국내(bps=30.0, eps=-9.0, net_income=-90.0, roe=953.5, debt_ratio=-355.0)
        줄 = 표.보일줄("950000")
        assert 줄["roe"] == -30.0 and "debt_ratio" not in 줄 and 줄["pbr"] == 3.33
        assert "roe" not in 줄["why"] and 줄["why"].get("debt_ratio") != "자본잠식", "지금은 자본이 플러스다"
        assert "debt_ratio" not in 표.한줄("950000"), "지난해의 음수가 표에 남으면 퀀트가 자본잠식으로 보고 최저점을 준다"

    def test_지금도_마이너스면_비우고_부채비율로도_안_걸린다(self):
        """부채비율 낮은 순의 맨 앞에 −1,328% 인 회사가 섰다(운영)"""
        표 = self._국내(bps=-30.0, eps=-9.0, net_income=-90.0, roe=407.0, debt_ratio=-1328.0)
        줄 = 표.보일줄("950000")
        assert not {"roe", "pbr", "debt_ratio"} & set(줄) and {줄["why"][k] for k in ("roe", "pbr", "debt_ratio")} == {"자본잠식"}
        assert [r["symbol"] for r in 표.결과({"debt_ratio": {"max": 100}}, "", "debt_ratio", False, 0, 9)[0]] == ["005930"], "빚이 0 인 회사는 걸린다"
        assert [r["symbol"] for r in 표.결과({}, "", "debt_ratio", False, 0, 9)[0]] == ["005930", "950000"]
        assert 표.한줄("950000")["debt_ratio"] == -1328.0

    def test_주당_순자산을_모르면_부채비율로_안다(self):
        줄 = self._국내(eps=-9.0, net_income=-90.0, roe=407.0, debt_ratio=-1328.0).보일줄("950000")
        assert "roe" not in 줄 and 줄["why"]["roe"] == "자본잠식"


class Test국내_표:
    def _표(self, 기초=None, 풍부=(), **원천):
        기초 = 기초 or [{"symbol": "005930", "price": 100.0, "market_cap": 1000.0, "exchange": "KOSPI"}]
        return 만들기("KR", 기초, list(풍부), {k: 원천표(k, v) for k, v in 원천.items()})

    def test_주당_값과_베타는_주요_종목도_나머지와_같은_곳의_것(self):
        """야후 줄(주요 종목)의 국내 EPS 는 지난 회계연도 것이라 삼성전자가 PER 27.8배, 삼성전자우는 4.9배였다. 베타는 미국 지수에 견준
        값이었다"""
        표 = self._표(풍부=[{"symbol": "005930", "per": 27.8, "eps": 3.6, "pbr": 9.0, "beta": 0.2, "dividend_yield": 10.0, "roe": 11.0}],
                   kr_naver={"005930": {"eps": 20.0, "bps": 50.0, "forward_eps": 25.0, "dividend_yield": 0.9}},
                   kr_px={"005930": {"beta": 1.1, "months": 60, "days": 244, "high_52w": 120.0}})
        줄 = 표.보일줄("005930")
        assert (줄["per"], 줄["pbr"], 줄["forward_per"], 줄["forward_eps_growth"]) == (5.0, 2.0, 4.0, 25.0)
        assert (줄["beta"], 줄["dividend_yield"], 줄["roe"]) == (1.1, 0.9, 11.0)

    def test_야후의_국내_PEG_와_예상_성장률은_안_쓴다(self):
        """둘 다 지난 회계연도 EPS 로 센 것이다 — 삼성에스디에스가 PEG 625.82배, S-Oil 의 예상 성장률이 1,886% 였다. 표의 PER·EPS 로 낸다"""
        야후 = {"symbol": "005930", "per": 31.1, "eps": 3.0, "peg_ratio": 625.82, "forward_eps": 25.0, "forward_eps_growth": 733.0}
        줄 = self._표(풍부=[야후], kr_naver={"005930": {"eps": 20.0}}).보일줄("005930")
        assert (줄["per"], 줄["forward_per"], 줄["forward_eps_growth"], 줄["peg_ratio"]) == (5.0, 4.0, 25.0, 0.2)
        줄 = self._표(풍부=[{**야후, "forward_eps": 18.0}], kr_naver={"005930": {"eps": 20.0}}).보일줄("005930")
        assert 줄["forward_eps_growth"] == -10.0 and "peg_ratio" not in 줄 and 줄["why"]["peg_ratio"] == "역성장"

    def test_야후_재무로_네이버에_없는_칸과_최근_1년_실적(self):
        줄 = self._표(kr_naver={"005930": {"revenue": 400.0, "net_income": 40.0, "op_income": 60.0, "roe": 9.0, "debt_ratio": 50.0}},
                    kr_fin={"005930": {"revenue": 400.0, "revenue_now": 500.0, "earnings": 40.0, "earnings_now": 60.0,
                                       "op_income_now": 80.0, "equity_now": 600.0, "liabilities_now": 300.0, "assets_now": 1000.0,
                                       "ocf_now": 90.0, "capex_now": 30.0, "debt_now": 150.0, "cash_now": 50.0, "ebitda_now": 110.0,
                                       "cur_assets_now": 400.0, "cur_liab_now": 200.0, "dividends_now": 20.0}}).보일줄("005930")
        assert (줄["revenue"], 줄["earnings"], 줄["operating_margin"], 줄["profit_margin"]) == (500.0, 60.0, 16.0, 12.0)
        assert (줄["roe"], 줄["roa"], 줄["debt_ratio"], 줄["ps_ratio"]) == (10.0, 6.0, 50.0, 2.0)
        assert (줄["fcf"], 줄["net_debt"], 줄["current_ratio"], 줄["ev_ebitda"]) == (60.0, 100.0, 2.0, 10.0)
        assert 줄["dividend_yield"] == 2.0 and 줄["per"] == pytest.approx(16.67)

    def test_네이버의_세_해_매출을_야후의_네_해로_잇는다(self):
        """3년 성장률은 네 해가 있어야 나온다 — 네이버는 지난 세 해뿐이라 국내는 거의 다 비어 있었다"""
        줄 = self._표(kr_naver={"005930": {"rev_years": [2023, 2024, 2025], "rev_hist": [1100.0, 1200.0, 1728.0], "revenue": 1728.0,
                                            "eps_years": [2023, 2024, 2025], "eps_hist": [1.1, 1.5, 2.0]}},
                    kr_fin={"005930": {"fin_years": [2022, 2023, 2024, 2025], "rev_hist": [1000.0, 1105.0, 1190.0, 1720.0],
                                       "ni_hist": [100.0, 110.0, 150.0, 200.0], "revenue": 1720.0, "earnings": 200.0}}).보일줄("005930")
        assert 줄["fin_years"] == [2022, 2023, 2024, 2025]
        assert 줄["rev_hist"] == [1000.0, 1100.0, 1200.0, 1728.0], "겹치는 해는 네이버 것 그대로, 없는 해만"
        assert 줄["eps_hist"] == [1.0, 1.1, 1.5, 2.0], "EPS 는 가까운 해의 주식 수(순이익 ÷ EPS)로"
        assert 줄["rev_cagr_3y"] == 20.0 and 줄["eps_cagr_3y"] == 26.0

    def test_매출의_정의가_다른_회사는_막대도_매출도_PSR_도_한_곳의_것(self):
        """LS증권 — 네이버의 매출 2조 2,953억은 판 돈 전부, 야후의 1,969억은 번 돈이다. 섞으면 막대와 매출 칸이 열 배 다르다"""
        줄 = self._표(kr_naver={"005930": {"rev_years": [2023, 2024, 2025], "rev_hist": [2000.0, 2100.0, 2300.0], "revenue": 2300.0,
                                            "net_income": 20.0, "op_income": 30.0}},
                    kr_fin={"005930": {"fin_years": [2022, 2023, 2024, 2025], "rev_hist": [170.0, 180.0, 190.0, 200.0],
                                       "ni_hist": [10.0, 12.0, 15.0, 20.0], "revenue": 200.0, "earnings": 20.0,
                                       "pretax": 25.0, "assets": 5000.0}}).보일줄("005930")
        assert (줄["rev_hist"][-1], 줄["revenue"], 줄["ps_ratio"]) == (200.0, 200.0, 5.0)
        assert (줄["profit_margin"], 줄["operating_margin"]) == (10.0, 12.5), "영업이익 줄이 없으면 야후 요약처럼 세전이익으로"
        assert 줄["why"]["ev_ebitda"] == 줄["why"]["current_ratio"] == "해당 없음"

    def test_반년마다_결산하는_리츠는_야후의_한_해치로(self):
        """네이버는 반년치를 한 해라고 준다"""
        줄 = self._표(kr_naver={"005930": {"rev_years": [2024, 2025], "rev_hist": [10.0, 11.0], "revenue": 11.0, "eps_years": [2025],
                                            "eps_hist": [0.5]}},
                    kr_fin={"005930": {"fin_years": [2024, 2025], "rev_hist": [21.0, 23.0], "ni_hist": [6.0, 8.0], "revenue": 23.0,
                                       "earnings": 8.0, "half": 1.0}}).보일줄("005930")
        assert (줄["rev_hist"], 줄["revenue"]) == ([21.0, 23.0], 23.0)
        assert 줄["eps_hist"] == [0.6, 0.8] and 줄["eps_basis"] == "implied", "네이버의 반년 EPS 를 안 쓰고 순이익 ÷ 지금 주식 수"
        assert 줄["why"]["rev_cagr_3y"] == "3년 미만"

    def test_우선주는_회사_값을_보통주에서_주당_값은_제_것(self):
        """현대차우가 PSR 0.02배(보통주 0.47배)로 '가장 싼 종목' 앞자리에 섰다"""
        기초 = [{"symbol": "005380", "price": 200.0, "market_cap": 1000.0, "exchange": "KOSPI"},
              {"symbol": "005385", "price": 100.0, "market_cap": 50.0, "exchange": "KOSPI"}]
        재무 = {"revenue": 2000.0, "earnings": 100.0, "equity": 500.0, "assets": 900.0, "liabilities": 400.0,
              "cur_assets": 30.0, "cur_liab": 20.0, "fin_years": [2024, 2025], "rev_hist": [1900.0, 2000.0], "ni_hist": [90.0, 100.0],
              "revenue_now": 2000.0, "earnings_now": 100.0, "equity_now": 500.0, "ebitda_now": 200.0, "debt_now": 0.0, "cash_now": 0.0}
        표 = self._표(기초, kr_naver={"005380": {"eps": 20.0, "bps": 100.0}, "005385": {"eps": 20.0, "bps": 100.0}},
                   kr_fin={"005380": 재무})
        보, 우 = 표.보일줄("005380"), 표.보일줄("005385")
        assert (보["per"], 우["per"], 보["pbr"], 우["pbr"]) == (10.0, 5.0, 2.0, 1.0)
        for 칸 in ("ps_ratio", "revenue", "roe", "roa", "current_ratio", "debt_ratio", "rev_hist", "fin_years"):
            assert 우[칸] == 보[칸], 칸
        assert 보["ps_ratio"] == 0.5
        # 최근 1년 실적으로 냈다는 표시도 — 없으면 우선주의 종목 화면만 야후의 EV/EBITDA 를 쓴다(삼성전자우 2.58, 스크리닝 3.12)
        assert 표.한줄("005385")[최근칸] == 1.0 == 표.한줄("005380")[최근칸] and 우["ev_ebitda"] == 보["ev_ebitda"] == 5.0

    def test_회사가_적자면_까닭도_적자(self):
        줄 = self._표(kr_naver={"005930": {"eps": -20.0, "bps": 50.0}},
                    kr_fin={"005930": {"revenue_now": 500.0, "earnings_now": -60.0, "ebitda_now": -30.0, "assets_now": 900.0,
                                       "debt_now": 10.0, "cash_now": 5.0}}).보일줄("005930")
        assert (줄["why"]["per"], 줄["why"]["ev_ebitda"], 줄["why"]["peg_ratio"]) == ("적자",) * 3
        assert 줄["why"]["forward_per"] == "추정 없음" and "per" not in 줄


class Test해외_표:
    def _표(self, 풍부=(), 시총=1000.0, 가격=10.0, **원천):
        return 만들기("US", [{"symbol": "QZQ", "price": 가격, "market_cap": 시총, "name_en": "Qzq Corp"}], list(풍부),
                    {k: 원천표(k, v) for k, v in 원천.items()})

    def test_주요_종목_밖도_예상_PER_PEG_베타_순부채가_나온다(self):
        줄 = self._표(us_sec={"QZQ": {"revenue": 400.0, "earnings": 90.0, "eps": 0.9, "equity": 500.0, "assets": 900.0,
                                       "liabilities": 400.0}},
                    us_fin={"QZQ": {"revenue_now": 500.0, "earnings_now": 100.0, "equity_now": 500.0, "debt_now": 200.0, "cash_now": 100.0,
                                    "ebitda_now": 220.0, "cur_assets_now": 90.0, "cur_liab_now": 60.0, "fcf_now": 70.0,
                                    "sector": "Technology", "industry": "Semiconductors"}},
                    us_q={"QZQ": {"forward_eps": 1.25, "eps": 1.0, "dividend_yield": 1.5}},
                    us_px={"QZQ": {"beta": 1.3, "months": 60, "days": 251}}).보일줄("QZQ")
        assert (줄["per"], 줄["forward_per"], 줄["forward_eps_growth"], 줄["peg_ratio"]) == (10.0, 8.0, 25.0, 0.4)
        assert (줄["ev_ebitda"], 줄["net_debt"], 줄["current_ratio"], 줄["fcf"]) == (5.0, 100.0, 1.5, 70.0)
        assert (줄["beta"], 줄["dividend_yield"], 줄["sector"], 줄["industry"]) == (1.3, 1.5, "기술", "반도체")

    def test_야후가_못_준_예상_EPS_는_핀허브_것으로(self):
        """운영에서 야후 열쇠가 막힌 동안 인텔·쉘·노바티스의 예상 PER 이 비어 있었다 — 종목 상세에는 핀허브 것이 나왔다"""
        재무 = {"QZQ": {"revenue": 400.0, "earnings": 90.0, "revenue_now": 500.0, "earnings_now": 100.0}}
        줄 = self._표(us_fin=재무, us_fh={"QZQ": {"forward_eps": 1.25}}).보일줄("QZQ")
        assert (줄["forward_per"], 줄["forward_eps_growth"], 줄["peg_ratio"]) == (8.0, 25.0, 0.4), "성장률은 최근 1년 EPS 에 견준다"
        둘다 = self._표(us_fin=재무, us_fh={"QZQ": {"forward_eps": 1.25}}, us_q={"QZQ": {"forward_eps": 2.0, "eps": 1.0}}).보일줄("QZQ")
        assert 둘다["forward_per"] == 5.0, "야후 것이 있으면 그것이 먼저다"
        assert self._표(us_fh={"QZQ": {"at": 1.0}}).보일줄("QZQ")["why"]["forward_per"] == "추정 없음"

    def test_예상_PER_이_없다고_적는_것은_핀허브에까지_물어본_뒤(self):
        """야후 묶음 호가가 못 준 종목은 핀허브에 스무 곳씩 묻는다 — 차례가 안 온 종목 몇천 곳에 '추정 없음' 이라 적혀 있었다"""
        야후만 = {"us_q": {"QZQ": {"eps": 1.0}}}
        assert self._표(**야후만).보일줄("QZQ")["why"]["forward_per"] == "받는 중"
        assert self._표(**야후만, us_fh={"QZQ": {"at": 1.0}}).보일줄("QZQ")["why"]["forward_per"] == "추정 없음"
        원천 = {"us_q": 원천표("us_q", 야후만["us_q"])}
        기초 = [{"symbol": "QZQ", "price": 10.0, "market_cap": 1000.0, "name_en": "Qzq Corp"}]
        assert 만들기("US", 기초, [], {**원천, "끈것": ("us_fh",)}).보일줄("QZQ")["why"]["forward_per"] == "추정 없음", \
            "핀허브 열쇠가 없는 서버에서는 물을 곳이 더 없다"
        우선주 = [{**기초[0], "name_en": "Qzq Corp 6.5% Preferred Stock"}]
        assert 만들기("US", 우선주, [], 원천).보일줄("QZQ")["why"]["forward_per"] == "추정 없음", "우선주는 핀허브에 안 묻는다"

    def test_핀허브_열쇠가_없으면_끈_원천으로_넘긴다(self, monkeypatch):
        from app.core.config import settings
        monkeypatch.setattr(settings, "FINNHUB_API_KEY", "")
        assert S._원천_모음()["끈것"] == ("us_fh",)
        monkeypatch.setattr(settings, "FINNHUB_API_KEY", "시험키")
        assert S._원천_모음()["끈것"] == ()

    def test_옛_받는_법으로_받은_줄은_아직_안_물은_것(self):
        """새 칸(순부채 · 유동비율)을 받기 시작한 날, 다시 물을 때까지 해외 100~1,000위의 셋 중 둘이 '자료 없음' 이었다(운영)"""
        기초 = [{"symbol": s, "price": 10.0, "market_cap": 1000.0, "name_en": s} for s in ("OLD", "NEW")]
        줄 = {"revenue": 400.0, "earnings": 90.0}
        표 = 만들기("US", 기초, [], {"줄판": {"us_fin": 3}, "us_fin": 원천표("us_fin", {"OLD": {**줄, "v": 2}, "NEW": {**줄, "v": 3}})})
        assert 표.보일줄("NEW")["why"]["current_ratio"] == "자료 없음"
        assert 표.보일줄("OLD")["why"]["current_ratio"] == "받는 중" and 표.보일줄("OLD")["revenue"] == 400

    def test_현금이_시가총액보다_많으면_배수가_없다(self):
        줄 = self._표(us_fin={"QZQ": {"revenue": 500.0, "earnings": 100.0, "assets": 3000.0, "debt": 0.0, "cash": 1500.0,
                                       "ebitda": 90.0}}).보일줄("QZQ")
        assert "ev_ebitda" not in 줄 and 줄["why"]["ev_ebitda"] == "순현금" and 줄["net_debt"] == -1500.0

    def test_EPS_가_0_으로_반올림된_회사는_순이익으로(self):
        줄 = self._표([{"symbol": "QZQ", "eps": 0.0, "per": 400.0, "earnings": 2.5}]).보일줄("QZQ")
        assert 줄["per"] == 400.0, "이익이 나는 회사의 PER 을 EPS 0 이라고 지우지 않는다"
        줄 = self._표([{"symbol": "QZQ", "eps": 0.0, "per": 400.0, "earnings": -2.5}]).보일줄("QZQ")
        assert "per" not in 줄 and 줄["why"]["per"] == "적자"

    def test_배당을_안_주는_회사는_0(self):
        """현금흐름표는 있는데 배당 줄이 없다 — 모르는 것이 아니라 안 주는 것이다"""
        assert self._표(us_fin={"QZQ": {"revenue": 5.0, "earnings": 1.0, "ocf": 3.0}}).보일줄("QZQ")["dividend_yield"] == 0.0
        줄 = self._표(us_fin={"QZQ": {"revenue": 5.0, "earnings": 1.0}}).보일줄("QZQ")
        assert "dividend_yield" not in 줄 and 줄["why"]["dividend_yield"] == "자료 없음"

    def test_아직_안_물어본_종목의_칸은_모두_받는_중(self):
        assert set(self._표().보일줄("QZQ")["why"].values()) == {"받는 중"}


class TestETF_표:
    def _하나(self, 종목="VGT", 풍부=(), 시장="ETF", **정보):
        return 만들기("ETF", [{"symbol": 종목, "price": 100.0, "market": 시장}], list(풍부),
                    {"etf_info": 원천표("etf_info", {종목: {"at": 1.0, **정보}})}).보일줄(종목)

    def test_PER_이_없다고_적는_것은_야후가_그_ETF_를_알고도_안_준_때만(self):
        """막혀서 못 받은 것까지 '해당 없음' 이라 적어, 주식 ETF 인 VGT·VYM·JEPI 가 PER 이 없는 ETF 로 보였다(운영)"""
        assert self._하나("BND", expense_ratio=0.03)["why"]["per"] == "해당 없음"
        assert self._하나("VGT")["why"]["per"] == "자료 없음", "물었는데 아무것도 안 온 종목"
        assert self._하나("069500", 시장="KR", expense_ratio=0.15)["why"]["per"] == "자료 없음", "국내 ETF 의 PER 은 주는 곳이 없다"
        assert 만들기("ETF", [{"symbol": "VGT", "price": 100.0, "market": "ETF"}], [], {}).보일줄("VGT")["why"]["per"] == "받는 중"

    @pytest.mark.parametrize("이름, 까닭", [
        ("JHancock Global Senior Loan ETF", "해당 없음"), ("Sprott Physical Copper Trust", "해당 없음"), ("Nomura Tax-Free USA ETF", "해당 없음"),
        ("Direxion Daily Semiconductor Bear 3X Shares", "해당 없음"), ("ProShares UltraShort Anthropic", "해당 없음"),
        ("Corgi TER 2x Daily ETF", "해당 없음"), ("Defiance 2X ANT Short Daily ETF", "해당 없음"),
        ("Causeway International Equity ETF", "받는 중"), ("Nuveen Short-Term REIT ETF", "받는 중"),
        ("First Trust Long/Short Equity ETF", "받는 중"), ("ProShares UltraPro QQQ", "받는 중")])
    def test_이익이_없는_펀드는_야후에_묻기_전에도_안다(self, 이름, 까닭):
        """야후가 열쇠를 안 주는 동안 분류별 목록에 없는 ETF 5백 곳이 까닭 없이 비어 있었다(운영)"""
        줄 = 만들기("ETF", [{"symbol": "QZE", "price": 50.0, "market": "ETF", "name_en": 이름}], [], {}).보일줄("QZE")
        assert (줄["why"]["per"], 줄["why"]["market_cap"]) == (까닭, "받는 중")

    def test_야후_호가가_답했으면_종목별_요약의_묵은_PER_을_안_쓴다(self):
        """채권 ETF 인 AGG 가 PER 121.66배로 나왔다(운영) — 요약에만 남은 값이다"""
        요약 = [{"symbol": "AGG", "per": 121.66, "beta": 0.3, "info_at": 1.0}]
        assert self._하나("AGG", 요약, expense_ratio=0.03)["why"]["per"] == "해당 없음"
        assert self._하나("AGG", 요약, expense_ratio=0.03, per=20.0)["per"] == 20.0
        assert self._하나("AGG", 요약)["per"] == 121.66, "호가가 그 ETF 를 모르면 요약의 것이라도"

    @pytest.mark.parametrize("이름, per, 까닭", [
        ("iShares 1-3 Year Treasury Bond ETF", 3687.73, "해당 없음"),
        ("iShares iBoxx $ High Yield Corporate Bond ETF", 10.5, "해당 없음"),
        ("iShares Preferred and Income Securities ETF", 3.43, "해당 없음"), ("Virtus InfraCap U.S. Preferred Stock ETF", 12.0, "해당 없음"),
        ("Invesco DB Commodity Index Tracking Fund", 6.84, "해당 없음"), ("United States Oil Fund, LP", 9.0, "해당 없음"),
        ("Tradr 2X Long TTMI Daily ETF", 414.84, "해당 없음"), ("Direxion Daily MSFT Bull 2X Shares", 21.51, "해당 없음"),
        ("Direxion Daily Nvda Bull 2X Shares", 13.58, "해당 없음"), ("State Street SPDR S&P Leveraged Ln ETF", 19.0, "해당 없음"),
        ("MicroSectors Gold Miners -3X Inverse Leveraged ETNs", 11.19, "해당 없음"),
        ("iShares MSCI Brazil ETF", 0.23, "자료 없음"), ("iShares MSCI Emerging Markets ETF", 4.19, "자료 없음"),
        ("Vanguard Total International Stock Index Fund ETF Shares", 9.12, "자료 없음"), ("Some Theme ETF", 260.0, "자료 없음"),
        ("Sprott Copper Miners ETF", 3.15, "자료 없음"), ("Global X Copper Miners ETF", 10.83, None), ("VanEck Gold Miners ETF", 12.07, None),
        # 맞는 값 — 메모리 반도체와 한국은 정말 낮다(SK하이닉스 4.5배)
        ("Kurv Memory Select ETF", 4.9, None), ("iShares MSCI South Korea ETF", 5.9, None), ("iShares MSCI Emerging Markets Asia ETF", 10.37, None),
        ("iShares Core MSCI Total International Stock ETF", 13.92, None), ("Vanguard High Dividend Yield Index Fund ETF Shares", 18.77, None),
        ("VanEck Mortgage REIT Income ETF", 15.6, None), ("First Trust Enhanced Stocks, Bonds & Gold ETF", 20.81, None),
        ("Direxion Daily S&P 500 Bull 3X Shares", 22.4, None), ("First Trust Long/Short Equity ETF", 19.0, None),
        ("Even Herd Long Short ETF", 15.74, None), ("State Street SPDR S&P 500 ETF Trust", 22.46, None)])
    def test_PER_이_뜻이_없는_펀드와_틀린_값은_비운다(self, 이름, per, 까닭):
        """운영에서 미국 단기국채가 3,688배, 신흥국 ETF 가 모두 4배대였다 — 야후가 몇 나라 회사의 이익을 그 나라 돈으로 적은 채 나눈다"""
        줄 = 만들기("ETF", [{"symbol": "QZE", "price": 50.0, "market": "ETF", "name_en": 이름}], [],
                 {"etf_info": 원천표("etf_info", {"QZE": {"at": 1.0, "per": per, "expense_ratio": 0.1}})}).보일줄("QZE")
        assert (줄.get("per"), 줄.get("why", {}).get("per")) == ((None, 까닭) if 까닭 else (per, None))

    def test_터무니없는_베타는_비운다(self):
        """변동성 ETF UVXY — 야후 요약의 세 해 베타가 −133 이다(운영)"""
        줄 = self._하나("UVXY", [{"symbol": "UVXY", "beta": -133.0}], expense_ratio=0.95)
        assert "beta" not in 줄 and self._하나("SOXL", [{"symbol": "SOXL", "beta": 6.15}])["beta"] == 6.15

    def test_PER_총보수_분배율_베타(self):
        표 = 만들기("ETF", [{"symbol": "SPY", "price": 600.0, "market": "ETF", "country": "미국"},
                         {"symbol": "GLD", "price": 300.0, "market": "ETF", "country": "미국"},
                         {"symbol": "069500", "price": 40000.0, "market": "KR", "country": "대한민국"}], [],
                 {"etf_info": 원천표("etf_info", {"SPY": {"per": 27.1, "expense_ratio": 0.0945, "dividend_yield": 1.12},
                                                "GLD": {"expense_ratio": 0.4, "dividend_yield": 0.0},
                                                "069500": {"expense_ratio": 0.15, "dividend_yield": 1.8}}),
                  "etf_px": 원천표("etf_px", {"SPY": {"beta": 1.0, "months": 60, "days": 251, "high_52w": 610.0},
                                            "GLD": {"beta": 0.1, "months": 60, "days": 251}})})
        스파이 = 표.보일줄("SPY")
        assert (스파이["per"], 스파이["expense_ratio"], 스파이["dividend_yield"], 스파이["beta"]) == (27.1, 0.0945, 1.12, 1.0)
        금 = 표.보일줄("GLD")
        assert 금["why"]["per"] == "해당 없음" and 금["dividend_yield"] == 0.0
        assert 표.보일줄("069500")["expense_ratio"] == 0.15
        줄들, 수 = 표.결과({"expense_ratio": {"max": 0.2}}, "", "expense_ratio", False, 0, 10)
        assert 수 == 2 and [r["symbol"] for r in 줄들] == ["SPY", "069500"]

    def test_야후가_못_준_총보수는_네이버_것으로(self):
        """야후 줄의 요약이 왔어도 총보수를 물은 것은 아니다 — SPY·QQQ 가 묻기도 전에 '자료 없음' 이었다(운영)"""
        기초 = [{"symbol": s, "price": 50.0, "market": "ETF"} for s in ("SPY", "BKLC", "NEWD")]
        표 = 만들기("ETF", 기초, [{"symbol": s, "price": 50.0, "market": "ETF", "info_at": 1.0} for s in ("SPY", "NEWD")],
                 {"etf_info": 원천표("etf_info", {"SPY": {"expense_ratio": 0.0945}}),
                  "etf_fee": 원천표("etf_fee", {"SPY": {"expense_ratio": 0.09}, "BKLC": {"at": 1.0}})})
        assert 표.보일줄("SPY")["expense_ratio"] == 0.0945, "야후 것이 먼저다(실제로 내는 보수)"
        assert 표.보일줄("BKLC")["why"]["expense_ratio"] == "자료 없음"
        assert 표.보일줄("NEWD")["why"]["expense_ratio"] == "받는 중"

    def test_총보수가_없다고_적는_것은_해외는_네이버에까지_국내는_한_번_물어본_뒤(self):
        기초 = [{"symbol": "NEWD", "price": 50.0, "market": "ETF"}, {"symbol": "069500", "price": 4e4, "market": "KR"}]
        표 = 만들기("ETF", 기초, [], {"etf_info": 원천표("etf_info", {s: {"dividend_yield": 1.0} for s in ("NEWD", "069500")})})
        assert 표.보일줄("NEWD")["why"]["expense_ratio"] == "받는 중", "야후가 안 줬을 뿐이다 — 네이버 차례가 남았다"
        assert 표.보일줄("069500")["why"]["expense_ratio"] == "자료 없음"

    def test_네이버의_분배금_0_은_아직_못_센_것이기도_하다(self):
        표 = 만들기("ETF", [{"symbol": s, "price": 50.0, "market": "ETF"} for s in ("NEWD", "NODV")], [],
                 {"us_nv": 원천표("us_nv", {"NEWD": {"dps": 0.0}, "NODV": {"dps": 0.0}}),
                  "etf_info": 원천표("etf_info", {"NEWD": {"dividend_yield": 7.5}})})
        assert (표.보일줄("NEWD")["dividend_yield"], 표.보일줄("NODV")["dividend_yield"]) == (7.5, 0.0)


class Test화면에_보내는_것:
    @pytest.fixture
    def 부르기(self, monkeypatch):
        from fastapi.testclient import TestClient

        from app.main import app
        monkeypatch.setattr(S, "_뒤에서_새로", lambda *a: None)
        S.비우기()
        S._표["US"] = 만들기("US", [{"symbol": "LOSS", "price": 10.0, "market_cap": 1e9}], [], {
            "us_fin": 원천표("us_fin", {"LOSS": {"revenue": 5e8, "earnings": -1e8, "assets": 9e8}})})
        yield TestClient(app).post
        S.비우기()

    def test_스크리닝_줄에_까닭이_실린다(self, 부르기):
        r = 부르기("/api/v1/screening/run", json={"market": "US", "filters": {}, "sort_by": "market_cap", "sort_order": "desc",
                                                "limit": 10, "offset": 0, "q": ""})
        assert r.status_code == 200, r.text
        줄 = r.json()["results"][0]
        assert 줄["symbol"] == "LOSS" and 줄["why"]["per"] == "적자" and "per" not in 줄

    def test_관심종목_표에는_그_화면이_쓰는_칸의_까닭만(self, 부르기):
        r = 부르기("/api/v1/screening/rows", json={"items": [{"symbol": "LOSS", "market": "US"}]}).json()
        줄 = r["rows"]["US:LOSS"]
        assert 줄["why"]["per"] == "적자"
        assert not {"ev_ebitda", "current_ratio", "beta", "net_debt"} & set(줄["why"]), "안 보이는 칸의 까닭까지 보내지 않는다"

    def test_총보수로_세우고_거를_수_있다(self, 부르기):
        S._표["ETF"] = 만들기("ETF", [{"symbol": "SPY", "price": 600.0, "market": "ETF"}], [],
                            {"etf_info": 원천표("etf_info", {"SPY": {"expense_ratio": 0.0945}})})
        r = 부르기("/api/v1/screening/run", json={"market": "ETF", "filters": {"expense_ratio": {"max": 0.1}}, "sort_by": "expense_ratio",
                                                "sort_order": "asc", "limit": 10, "offset": 0, "q": ""})
        assert r.status_code == 200 and [x["expense_ratio"] for x in r.json()["results"]] == [0.0945], r.text
