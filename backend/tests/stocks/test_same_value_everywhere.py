"""같은 회사의 같은 지표는 어느 메뉴에서나 같은 값 — 종목 화면(/detail · /fundamentals)과 스크리닝.

사용자: "메뉴마다 연동좀해줘 같은회사 같은지표 데이터여도 어떤 메뉴에는 나오는데 어떤 메뉴에는 아예 안나와". 빈 칸은 채웠는데, 둘 다 있는
값이 원천마다 달랐다 — 인텔의 예상 PER 이 종목 화면은 36.9배, 스크리닝은 31.8배였다(원천마다 내다보는 해가 다르다). 여기서 못 박는 것:
 1  원천마다 뜻이 갈리는 지표는 종목 화면도 스크리닝 표의 것을 먼저 쓴다(fundamentals_service.표의_지표)
 2  표가 지난 회계연도로 낸 줄이면 PER·ROE 는 종목별 원천의 것이 먼저다 — 그쪽이 더 새것이다. EPS 가 야후 호가의 것이면 EPS·PER 은 표
 3  배수는 지금 시세로 맞춘다. 0 이하면(적자·자본잠식) 어느 화면에서나 빈칸이다
"""
import pytest
from fastapi.testclient import TestClient

from app.api.routes.stocks import price as P
from app.main import app
from app.services.fundamentals import fundamentals_service as FS
from app.services.screening import service as S
from app.services.screening.table import 최근칸
from app.services.screening.table.build import 만들기
from app.services.screening.table.history import 원천표

#: 종목 화면의 칸 → 스크리닝 표의 칸
_칸 = {"per": "per", "forward_per": "forward_per", "pbr": "pbr", "psr": "ps_ratio", "peg": "peg_ratio", "ev_ebitda": "ev_ebitda",
      "roe": "roe", "roa": "roa", "net_margin": "profit_margin", "eps": "eps", "forward_eps": "forward_eps",
      "dividend_yield": "dividend_yield", "debt_ratio": "debt_ratio", "current_ratio": "current_ratio", "beta": "beta"}
#: 종목별 원천(핀허브·야후)이 준 것 — 표와 하나도 안 맞는다. 부채비율은 뜻이 달라 원천에서 아예 안 받는다
_딴값 = {k: 77.7 for k in _칸 if k != "debt_ratio"}


@pytest.fixture
def 화면(monkeypatch):
    """(시장, 종목, 지금 시세, 원천의 값) → 종목 화면이 받는 (상세, 투자지표). 스크리닝 표는 시험이 S._표 에 놓는다"""
    S.비우기()
    S._원천_읽음[0] = True

    def 열기(시장: str, 종목: str, 가격: float, 원천값: dict) -> tuple[dict, dict]:
        async def 상세(market, symbol):
            return {"symbol": symbol, "price": 가격, **원천값}

        async def 지표(symbol, market, 기다림=None, 바깥허락=None):
            return dict(원천값)
        monkeypatch.setattr(P, "_상세", 상세)
        monkeypatch.setattr(P, "_상세_바깥필요", lambda *a: False)
        monkeypatch.setattr(FS, "_투자지표", 지표)
        c = TestClient(app)
        둘 = [c.get(f"/api/v1/stocks/{시장}/{종목}/{길}") for 길 in ("detail", "fundamentals")]
        assert [r.status_code for r in 둘] == [200, 200], [r.text for r in 둘]
        return 둘[0].json(), 둘[1].json()
    yield 열기
    S.비우기()


def _해외표(재무: dict, 풍부: list | None = None, 나라: str | None = None, eps: float = 2.0) -> None:
    S._표["US"] = 만들기("US", [{"symbol": "QZQ", "price": 40.0, "market_cap": 400.0, "name_en": "Qzq Corp", "country": 나라}], 풍부 or [], {
        "us_fin": 원천표("us_fin", {"QZQ": 재무}),
        "us_q": 원천표("us_q", {"QZQ": {"forward_eps": 2.5, "eps": eps, "dividend_yield": 1.5}}),
        "us_px": 원천표("us_px", {"QZQ": {"beta": 1.3, "months": 60, "days": 251}})})


#: 최근 1년 실적과 최근 분기의 장부. 지난 회계연도의 것은 여기에 함께 온다(_지난해)
_최근재무 = {"revenue_now": 200.0, "earnings_now": 20.0, "equity_now": 100.0, "assets_now": 250.0, "liabilities_now": 150.0, "debt_now": 30.0,
         "cash_now": 10.0, "ebitda_now": 40.0, "cur_assets_now": 90.0, "cur_liab_now": 60.0}
_지난해 = {"revenue": 180.0, "earnings": 18.0}


class Test종목_화면과_스크리닝:
    def test_최근_1년_실적으로_낸_줄이면_모두_같다(self, 화면):
        _해외표({**_지난해, **_최근재무})
        줄 = S.한종목("US", "QZQ")
        assert 줄[최근칸] == 1.0 and 줄["forward_per"] == 16.0 and 줄["per"] == 20.0
        상세, 지표 = 화면("US", "QZQ", 40.0, _딴값)
        다름 = {k: (상세.get(k), 지표.get(k), 줄.get(표칸)) for k, 표칸 in _칸.items()
              if 줄.get(표칸) is not None and not 상세.get(k) == 지표.get(k) == 줄[표칸]}
        assert 다름 == {}, "종목 화면 · 투자지표 · 스크리닝이 다르다"
        assert {k for k, 표칸 in _칸.items() if 줄.get(표칸) is None} == set(), "표가 비운 칸이 있어 견주지 못했다"

    def test_배수는_지금_시세로_맞추고_회사의_비율은_그대로(self, 화면):
        _해외표({**_지난해, **_최근재무})
        상세, _ = 화면("US", "QZQ", 44.0, _딴값)
        assert (상세["per"], 상세["forward_per"], 상세["pbr"], 상세["psr"]) == (22.0, 17.6, 4.4, 2.2)
        assert (상세["dividend_yield"], 상세["roe"], 상세["eps"]) == (1.36, 20.0, 2.0)

    def test_시세가_두_배_넘게_벌어지면_주식을_나눈_것이라_안_맞춘다(self, 화면):
        _해외표({**_지난해, **_최근재무})
        assert 화면("US", "QZQ", 4.0, {})[0]["per"] == 20.0, "10대 1로 나눈 날 PER 이 2배로 나온다"

    def test_지난_회계연도로_낸_줄이면_PER_ROE_는_종목별_원천이_먼저(self, 화면):
        _해외표({k.removesuffix("_now"): v for k, v in _최근재무.items()})
        assert not S.한종목("US", "QZQ").get(최근칸)
        상세, 지표 = 화면("US", "QZQ", 40.0, _딴값)
        assert (상세["per"], 상세["roe"], 상세["psr"]) == (77.7,) * 3 == (지표["per"], 지표["roe"], 지표["psr"])
        assert (상세["forward_per"], 상세["beta"], 상세["pbr"]) == (16.0, 1.3, 4.0), "뜻이 갈리는 것은 그래도 표의 것"

    def test_야후_호가의_EPS_를_쓴_줄이면_EPS_PER_은_표의_것(self, 화면):
        """크로거 — 재무는 아직 지난해 것이어도 호가의 최근 1년 EPS 는 발표 다음 날 온다. ROE 는 여전히 종목별 원천이 새것이다"""
        지난해만 = {k.removesuffix("_now"): v for k, v in _최근재무.items()}
        _해외표(지난해만, 나라="United States", eps=3.2)
        assert S.한종목("US", "QZQ")["eps"] == 3.2
        상세, 지표 = 화면("US", "QZQ", 40.0, _딴값)
        assert (상세["eps"], 상세["per"], 상세["roe"]) == (3.2, 12.5, 77.7) == (지표["eps"], 지표["per"], 지표["roe"])
        _해외표(지난해만, 나라="United States", eps=-0.5)
        상세, 지표 = 화면("US", "QZQ", 40.0, _딴값)
        assert (상세["eps"], 상세["per"]) == (-0.5, None) == (지표["eps"], 지표["per"]), "적자로 돌아섰는데 지난 PER 이 남는다"

    def test_적자_회사의_배수는_어디서나_빈칸(self, 화면):
        """네이버·야후는 예상이 적자인 회사의 예상 PER 을 −799배로 준다 — 에코프로비엠의 종목 화면에 그대로 나왔다(운영)"""
        S._표["KR"] = 만들기("KR", [{"symbol": "247540", "name": "에코프로비엠", "price": 100000.0, "market_cap": 1e13}], [], {
            "kr_naver": 원천표("kr_naver", {"247540": {"forward_eps": -125.0, "forward_per": -800.0, "eps": -300.0, "bps": 15000.0}})})
        상세, 지표 = 화면("KR", "247540", 100000.0, {"forward_per": -799.15, "per": -333.0, "ev_ebitda": -12.0, "roe": -2.0})
        for d in (상세, 지표):
            assert (d["forward_per"], d["per"], d["ev_ebitda"]) == (None, None, None) and d["roe"] == -2.0
        줄 = S._표["KR"].보일줄("247540")
        assert "forward_per" not in 줄 and (줄["why"]["forward_per"], 줄["why"]["per"]) == ("적자 예상", "적자")

    def test_우선주도_회사의_값은_스크리닝과_같다(self, 화면):
        """재무는 보통주만 묻는다 — 우선주 줄에 '최근 1년 실적' 표시가 없어 삼성전자우의 종목 화면만 야후의 EV/EBITDA 를 썼다(운영)"""
        S._표["KR"] = 만들기("KR", [{"symbol": "005930", "price": 200.0, "market_cap": 1000.0}, {"symbol": "005935", "price": 100.0, "market_cap": 50.0}],
                          [], {"kr_naver": 원천표("kr_naver", {s: {"eps": 20.0, "bps": 100.0} for s in ("005930", "005935")}),
                               "kr_fin": 원천표("kr_fin", {"005930": {**_지난해, **_최근재무}})})
        상세, 지표 = 화면("KR", "005935", 100.0, _딴값)
        줄 = S.한종목("KR", "005935")
        assert (줄["per"], 줄["pbr"], 줄["ps_ratio"], 줄["roe"]) == (5.0, 1.0, 5.0, 20.0), "주당 값은 제 것, 회사 값은 보통주의 것"
        for d in (상세, 지표):
            assert (d["ev_ebitda"], d["psr"], d["roe"]) == (줄["ev_ebitda"], 줄["ps_ratio"], 줄["roe"]) and 줄["ev_ebitda"] == 25.5

    def test_표에_없는_종목도_음수_배수는_안_보낸다(self, 화면):
        S._표["US"] = 만들기("US", [{"symbol": "OTH", "price": 1.0}], [], {})
        상세, 지표 = 화면("US", "QZQ", 10.0, {"forward_per": -68.5, "pbr": -3.0, "psr": 2.0, "roe": 95.0})
        assert (상세["forward_per"], 상세["pbr"], 상세["psr"]) == (None, None, 2.0) == (지표["forward_per"], 지표["pbr"], 지표["psr"])
        assert (상세["roe"], 지표["roe"]) == (None, None), "자본이 마이너스면 ROE 도 뜻이 없다"

    def test_자본잠식인_회사는_ROE_PBR_부채비율이_어디서나_빈칸(self, 화면):
        """맥도날드 — 스크리닝은 '자본잠식' 인데 종목 화면은 ROE 95.13% 였다(운영)"""
        _해외표({**_지난해, **_최근재무, "equity_now": -100.0, "liabilities_now": 350.0})
        줄 = S._표["US"].보일줄("QZQ")
        상세, 지표 = 화면("US", "QZQ", 40.0, {**_딴값, "debt_ratio": 350.0})
        for 칸, 표칸 in (("roe", "roe"), ("pbr", "pbr"), ("debt_ratio", "debt_ratio")):
            assert (상세[칸], 지표[칸]) == (None, None) and 표칸 not in 줄 and 줄["why"][표칸] == "자본잠식", 칸
        assert 상세["per"] == 지표["per"] == 줄["per"] == 20.0, "이익은 나니 PER 은 있다"

    def test_채권_ETF_의_PER_은_어디서나_빈칸(self, 화면):
        S._표["ETF"] = 만들기("ETF", [{"symbol": "AGG", "price": 100.0, "market": "ETF"}], [],
                           {"etf_info": 원천표("etf_info", {"AGG": {"expense_ratio": 0.03, "dividend_yield": 3.9}})})
        상세, 지표 = 화면("ETF", "AGG", 100.0, {"per": 121.66, "dividend_yield": 1.0})
        assert (상세["per"], 지표["per"]) == (None, None) and S._표["ETF"].보일줄("AGG")["why"]["per"] == "해당 없음"
        assert 상세["dividend_yield"] == 지표["dividend_yield"] == 3.9
        # 야후에 묻기 전에도 이름으로 안다
        S._표["ETF"] = 만들기("ETF", [{"symbol": "AGG", "price": 100.0, "market": "ETF", "name_en": "iShares Core U.S. Aggregate Bond ETF"}], [], {})
        상세, 지표 = 화면("ETF", "AGG", 100.0, {"per": 121.66, "dividend_yield": 1.0})
        assert (상세["per"], 지표["per"]) == (None, None) and S._표["ETF"].보일줄("AGG")["why"]["per"] == "해당 없음"

    def test_신흥국_ETF_의_틀린_PER_도_어디서나_빈칸(self, 화면):
        """야후의 신흥국 전체 ETF PER 은 4배대다 — 스크리닝에서만 비우면 종목 화면에는 그대로 남는다"""
        S._표["ETF"] = 만들기("ETF", [{"symbol": "EEM", "price": 50.0, "market": "ETF", "name_en": "iShares MSCI Emerging Markets ETF"}], [],
                           {"etf_info": 원천표("etf_info", {"EEM": {"expense_ratio": 0.72, "per": 4.19}})})
        상세, 지표 = 화면("ETF", "EEM", 50.0, {"per": 4.19, "beta": 0.7})
        assert (상세["per"], 지표["per"]) == (None, None) and S._표["ETF"].보일줄("EEM")["why"]["per"] == "자료 없음"
        assert 상세["beta"] == 0.7

    def test_상장한_지_1년이_안_된_종목의_베타는_어디서나_빈칸(self, 화면):
        """SK하이닉스 ADR — 야후는 다섯 달 치로 2.48 이라 적고, 스크리닝은 '1년 미만' 이라 비웠다"""
        S._표["US"] = 만들기("US", [{"symbol": "QZQ", "price": 40.0, "market_cap": 400.0}], [],
                          {"us_px": 원천표("us_px", {"QZQ": {"months": 5, "days": 110}})})
        상세, 지표 = 화면("US", "QZQ", 40.0, {"beta": 2.48})
        assert (상세["beta"], 지표["beta"]) == (None, None) and S._표["US"].보일줄("QZQ")["why"]["beta"] == "1년 미만"


class Test표의_지표:
    """먼저 쓰는 칸과 빈 칸만 채우는 칸을 가른다 — 줄은 스크리닝 표의 한 줄(service.한종목)"""

    def test_이익이_줄어든_회사의_PEG_는_원천의_것도_지운다(self):
        """야후의 국내 PEG 는 지난 회계연도 EPS 로 낸 것이라 삼성에스디에스가 626배였다"""
        먼저, _ = FS.표의_지표({"per": 20.0, "price": 10.0}, "KR")
        assert 먼저["peg"] is None and "peg" not in FS.표의_지표({"per": 20.0}, "US")[0], "해외는 표가 최근 실적일 때만"
        assert FS.표로_채운_지표({"peg": 626.0}, {"per": 20.0}, "KR")["peg"] is None

    def test_예상_이익이_적자면_원천의_예상_PER_도_지운다(self):
        먼저, _ = FS.표의_지표({"forward_eps": -1.0, "price": 10.0}, "US")
        assert 먼저 == {"forward_eps": -1.0, "forward_per": None}

    def test_ETF_는_PER_베타_분배율만_먼저(self):
        줄 = {"per": 27.0, "beta": 1.0, "dividend_yield": 1.2, "market_cap": 5e11, "price": 600.0}
        먼저, 나머지 = FS.표의_지표(줄, "ETF")
        assert 먼저 == {"per": 27.0, "beta": 1.0, "dividend_yield": 1.2} and 나머지 == {"market_cap": 5e11}

    def test_표에_줄이_없으면_받은_그대로(self):
        지표 = {"per": 9.0}
        assert FS.표로_채운_지표(지표, None, "US") is 지표 and FS.배수_화면용(지표) is 지표
