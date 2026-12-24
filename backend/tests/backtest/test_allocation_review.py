"""
자산배분 백테스트 점검 — 사용자: "백테스팅 자산배분 전체코드를 보고 개선할 점과 추가할 점,성능 및 보안점검을 해줘."

점검에서 찾은, **오류 없이 조용히 틀리던** 수를 고친 것들을 지킨다.

  ① 같은 종목을 두 번 담으면 둘째 줄이 첫째 줄의 주식 수를 덮어써 그 몫의 돈이 사라졌다
  ② 배당락일이 굴리는 날(모든 자산에 값이 있는 날)이 아니면 그 배당이 통째로 빠졌다(국내·미국 섞을 때)
     · 첫날(배당락일에 산 날)의 배당은 받으면 안 되는데 받았다
  ③ 배당을 최근 120건만 봐서, 긴 기간이면 앞쪽 배당이 빠졌다(월배당 10년 · 분기배당 30년)
  ④ 적립식의 해마다·달마다·최근 1·3·5년·올해 수익률이 늘 낮게 나왔다 — 그 기간에 넣은 돈을 기간 첫날에
     다 넣은 것으로 쳤다. 낙폭·롤링·연환산처럼 납입을 지운 곡선(순곡선)에서 잰다
  ⑤ 1년 표준편차가 열석 달로 재졌다
  ⑥ 'KODEX 200'(069500.KS)은 '확장' 을 켜도 지수로 안 이어졌다
  ⑦ 벤치마크가 내 조합보다 짧게 재져도 그 기간을 안 알려 줬다
  ⑧ 배당락일에 환율 시세가 없으면 그 배당을 버렸다
"""
import math
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app.services.backtest import portfolio_backtest as PB
from helpers import 한몸


def 장날(부터: date, 까지: date) -> list[date]:
    나온것, d = [], 부터
    while d <= 까지:
        if d.weekday() < 5:
            나온것.append(d)
        d += timedelta(days=1)
    return 나온것


def 오르는값(날: list[date], 하루: float = 1.0005, 시작: float = 100.0) -> dict[date, float]:
    return {d: 시작 * 하루 ** i for i, d in enumerate(날)}


# ── ① 같은 종목 두 번 ──────────────────────────────────────────

class Test같은_종목_두_번:
    def test_정규화가_비중을_합쳐_한_줄로(self):
        r = PB.정규화([{"symbol": "A", "weight": 30}, {"symbol": "B", "weight": 40},
                       {"symbol": "A", "weight": 30}])
        assert [x["symbol"] for x in r] == ["A", "B"]
        assert [x["weight"] for x in r] == pytest.approx([0.6, 0.4])

    def test_두_줄로_담아도_한_줄로_담은_것과_같다(self):
        """예전엔 둘째 줄이 첫째 줄의 주식 수를 덮어써서 초기 금액의 절반만 굴렀다"""
        날 = 장날(date(2020, 1, 1), date(2021, 6, 30))
        가격 = {"A": 오르는값(날)}
        한줄 = PB.돌리기(가격, [{"symbol": "A", "weight": 100}], 10_000_000)
        두줄 = PB.돌리기(가격, [{"symbol": "A", "weight": 50}, {"symbol": "A", "weight": 50}], 10_000_000)
        assert 두줄["final_value"] == pytest.approx(한줄["final_value"])
        assert 두줄["profit"] == pytest.approx(한줄["profit"])
        assert len(두줄["asset_stats"]) == 1


# ── ② 배당락일이 굴리는 날이 아닐 때 · 첫날 배당 ──────────────────────

class Test배당을_굴리는_날로:
    def test_빠진_날의_배당은_다음_굴리는_날로_첫날과_그_앞과_끝_뒤는_버린다(self):
        월, 화, 목, 금 = date(2024, 1, 1), date(2024, 1, 2), date(2024, 1, 4), date(2024, 1, 5)
        수 = date(2024, 1, 3)
        r = PB.배당_거래일로({"A": {월: 9.0, 수: 1.0, 목: 0.5, date(2023, 12, 29): 7.0,
                                    date(2024, 1, 8): 3.0}}, [월, 화, 목, 금])
        assert r == {"A": {목: pytest.approx(1.5)}}

    def test_한쪽만_연_날의_배당도_받는다(self):
        """국내·미국을 섞으면 굴리는 날은 두 시장이 다 연 날뿐이다. 미국 배당락일이 한국 휴장일이면
        예전엔 그 배당이 사라졌다"""
        날 = 장날(date(2020, 1, 1), date(2020, 12, 31))
        휴장 = date(2020, 6, 10)
        가격 = {"US": {d: 100.0 for d in 날}, "KR": {d: 100.0 for d in 날 if d != 휴장}}
        자산 = [{"symbol": "US", "weight": 50}, {"symbol": "KR", "weight": 50}]
        r = PB.돌리기(가격, 자산, 10_000_000, 배당={"US": {휴장: 2.0}})
        # 5,000,000 / 100 = 50,000 주 × 2 = 100,000
        assert r["dividends"] == pytest.approx(100_000)
        그다음날 = PB.돌리기(가격, 자산, 10_000_000, 배당={"US": {date(2020, 6, 11): 2.0}})
        assert r["final_value"] == pytest.approx(그다음날["final_value"])

    def test_첫날_배당은_받지_않는다(self):
        """첫날 종가로 샀다 — 그날이 배당락일이면 이미 배당만큼 떨어진 값에 산 것이다"""
        날 = 장날(date(2020, 1, 1), date(2020, 12, 31))
        가격 = {"A": {d: 100.0 for d in 날}}
        r = PB.돌리기(가격, [{"symbol": "A", "weight": 1}], 1_000_000,
                      배당={"A": {날[0]: 5.0, 날[0] - timedelta(days=3): 5.0}})
        assert r["dividends"] == 0
        assert r["final_value"] == pytest.approx(1_000_000)


# ── ④ 적립식의 해마다·달마다·최근 구간 ────────────────────────────

@pytest.fixture(scope="module")
def 판():
    """해마다 +20% 오르는 값에 매달 100만원씩"""
    날 = 장날(date(2018, 1, 1), date(2022, 12, 30))
    하루 = 1.2 ** (1 / 261)
    가격 = {"A": 오르는값(날, 하루)}
    r = PB.돌리기(가격, [{"symbol": "A", "weight": 1}], 10_000_000,
                  적립주기="monthly", 적립금액=1_000_000)
    return 날, 가격["A"], r


class Test적립식_수익률은_시장이_준_만큼:
    """매달 넣어도 해마다 수익률은 그해 시장이 준 만큼이어야 한다 — 값이 해마다 +20% 오르면 +20%"""

    def test_해마다(self, 판):
        날, 값, r = 판
        해끝 = {}
        for d in 날:
            해끝[d.year] = 값[d]
        for 줄 in r["yearly"]:
            앞 = 해끝.get(줄["year"] - 1, 값[날[0]])
            assert 줄["return"] == pytest.approx((해끝[줄["year"]] / 앞 - 1) * 100, abs=0.01), 줄
        # 예전 셈법이면 매달 넣은 돈을 1년 내내 굴린 것으로 쳐서 +14% 남짓이었다
        assert all(19.5 < 줄["return"] < 20.6 for 줄 in r["yearly"][1:])

    def test_달마다(self, 판):
        날, 값, r = 판
        달끝 = {}
        for d in 날:
            달끝[f"{d.year:04d}-{d.month:02d}"] = 값[d]
        달들 = sorted(달끝)
        for 줄 in r["monthly"]:
            앞 = 달끝[달들[달들.index(줄["month"]) - 1]]
            assert 줄["return"] == pytest.approx((달끝[줄["month"]] / 앞 - 1) * 100, abs=0.01), 줄

    def test_최근_1년과_올해(self, 판):
        날, 값, r = 판
        끝 = 날[-1]
        한해전 = next(i for i, d in enumerate(날) if d >= date(끝.year - 1, 끝.month, 끝.day))
        assert r["return_1y"] == pytest.approx((값[끝] / 값[날[한해전 - 1]] - 1) * 100, abs=0.01)
        올해첫 = next(i for i, d in enumerate(날) if d >= date(끝.year, 1, 1))
        assert r["ytd"] == pytest.approx((값[끝] / 값[날[올해첫 - 1]] - 1) * 100, abs=0.01)

    def test_거치식은_첫해에_첫날_수수료까지_든다(self):
        """첫해의 밑은 사기 전의 돈이다 — 첫날 사고 난 뒤의 값을 밑으로 쓰면 첫해만 수수료를 안 낸 셈"""
        날 = 장날(date(2020, 1, 1), date(2021, 12, 31))
        r = PB.돌리기({"A": {d: 100.0 for d in 날}}, [{"symbol": "A", "weight": 1}], 1_000_000,
                      거래비용=0.01)
        assert r["yearly"][0] == {"year": 2020, "return": pytest.approx(-1.0)}
        assert r["yearly"][1] == {"year": 2021, "return": pytest.approx(0.0)}


# ── ⑤ 1년 표준편차는 열두 달 ─────────────────────────────────────

class Test구간_표준편차:
    def test_그날이_든_달은_뺀다(self):
        """2020년 12월에 크게 오르고 2021년은 내내 그대로 — 2021년 열두 달의 표준편차는 0 이다.
        예전엔 2020년 12월까지 열석 달로 재서 0 이 아니었다"""
        날 = 장날(date(2020, 1, 1), date(2021, 12, 31))
        값 = {d: (100.0 if d < date(2020, 12, 1) else 130.0) for d in 날}
        r = PB.돌리기({"A": 값}, [{"symbol": "A", "weight": 1}], 1_000_000)
        assert r["std_1y"] == 0.0


# ═══════════════════════════════════════════════════════════
#  라우트 — 가짜 시세·배당·환율
# ═══════════════════════════════════════════════════════════

시작일, 끝일 = date(2008, 1, 2), date(2023, 12, 29)


@pytest.fixture
def client():
    from app.main import app
    R = 한몸("app.api.routes.backtest")
    try:
        R.limiter._storage.reset()
    except Exception:
        pass
    return TestClient(app)


def _봉(심볼: str, 날: list[date], 값) -> list[dict]:
    return [{"date": d.isoformat(), "open": 값(i), "high": 값(i), "low": 값(i), "close": 값(i), "volume": 1}
            for i, d in enumerate(날)]


@pytest.fixture
def 가짜(monkeypatch):
    """심볼마다 시세·배당을 정해 두면 그대로 준다."""
    R = 한몸("app.api.routes.backtest")
    from app.services.portfolio import dividend_service as DV
    판 = {"시세": {}, "배당": {}}

    def 시세(symbol, period, interval, market):
        return 판["시세"].get(symbol, [])

    def 배당(symbol, market, 받아도되나=True):
        return 판["배당"].get(symbol, {})

    monkeypatch.setattr(R.yf_service, "get_ohlcv", 시세)
    monkeypatch.setattr(DV, "한종목", 배당)
    return 판


def 몸(**더) -> dict:
    기본 = {"assets": [{"symbol": "AAA", "market": "US", "weight": 100}], "currency": "USD",
            "initial_amount": 10_000_000, "start_date": 시작일.isoformat(), "end_date": 끝일.isoformat(),
            "total_return": True, "benchmark": "none"}
    기본.update(더)
    return 기본


def 돌려(client, **더) -> dict:
    r = client.post("/api/v1/backtest/portfolio", json=몸(**더))
    assert r.status_code == 200, r.text[:300]
    return r.json()


class Test라우트:
    def test_배당은_최근_120건이_아니라_전부를_쓴다(self, client, 가짜):
        """월배당 16년이면 190건이다 — 최근 120건만 쓰면 앞의 여섯 해 배당이 빠진다"""
        날 = 장날(시작일, 끝일)
        가짜["시세"]["AAA"] = _봉("AAA", 날, lambda i: 50.0)
        달첫날 = sorted({date(d.year, d.month, 15) for d in 날})
        전부 = [{"date": d.isoformat(), "amount": 0.1} for d in 달첫날]
        assert len(전부) > 120
        가짜["배당"]["AAA"] = {"recent": 전부[-120:], "history": 전부}
        나눠준것 = 돌려(client)
        가짜["배당"]["AAA"] = {"recent": 전부}
        다준것 = 돌려(client)
        assert 나눠준것["dividends"] == pytest.approx(다준것["dividends"])
        # 지난 캐시 값(전부가 없음)이면 recent 로 대신한다
        가짜["배당"]["AAA"] = {"recent": 전부[-120:]}
        assert 돌려(client)["dividends"] < 다준것["dividends"]

    def test_배당락일에_환율이_없으면_앞날_환율로(self, client, 가짜):
        날 = 장날(시작일, date(2009, 12, 31))
        가짜["시세"]["AAA"] = _봉("AAA", 날, lambda i: 50.0)
        빈날 = date(2009, 3, 16)
        가짜["시세"]["USDKRW=X"] = [x for x in _봉("USDKRW=X", 날, lambda i: 1200.0) if x["date"] != 빈날.isoformat()]
        가짜["배당"]["AAA"] = {"history": [{"date": 빈날.isoformat(), "amount": 1.0}]}
        r = 돌려(client, currency="KRW", end_date="2009-12-31")
        # 10,000,000원 / (50 × 1200) 주 × 1달러 × 1200 = 200,000원
        assert r["dividends"] == pytest.approx(200_000, rel=1e-6)

    def test_같은_종목_두_줄은_한_줄로(self, client, 가짜):
        """응답의 assets 도 엔진이 굴린 줄과 하나씩 맞아야 한다 — AAA·AAA·BBB 를 그대로 두면 둘째 AAA 줄에
        BBB 의 비중이 붙고 BBB 는 빠졌다"""
        날 = 장날(시작일, date(2010, 12, 31))
        가짜["시세"]["AAA"] = _봉("AAA", 날, lambda i: 100.0 * 1.0003 ** i)
        가짜["시세"]["BBB"] = _봉("BBB", 날, lambda i: 100.0 * (1 + 0.2 * math.sin(i / 50)))
        한줄 = 돌려(client, end_date="2010-12-31", total_return=False,
                   assets=[{"symbol": "AAA", "market": "US", "weight": 60},
                           {"symbol": "BBB", "market": "US", "weight": 40}])
        두줄 = 돌려(client, end_date="2010-12-31", total_return=False,
                   assets=[{"symbol": "AAA", "market": "US", "weight": 30},
                           {"symbol": "AAA", "market": "US", "weight": 30},
                           {"symbol": "BBB", "market": "US", "weight": 40}])
        assert 두줄["final_value"] == pytest.approx(한줄["final_value"])
        assert [(a["symbol"], a["weight"]) for a in 두줄["assets"]] == [
            ("AAA", pytest.approx(0.6)), ("BBB", pytest.approx(0.4))]

    def test_꼬리_붙은_국내_ETF_도_지수로_잇는다(self, client, 가짜):
        """화면의 'KODEX 200' 은 069500.KS 로 온다 — 표의 069500 과 맞춰 찾는다"""
        날 = 장날(시작일, date(2012, 12, 31))
        상장 = date(2010, 1, 4)
        가짜["시세"]["069500.KS"] = [x for x in _봉("069500.KS", 날, lambda i: 100.0 + i * 0.01)
                                    if x["date"] >= 상장.isoformat()]
        가짜["시세"]["^KS11"] = _봉("^KS11", 날, lambda i: 1000.0 + i)
        r = 돌려(client, currency="KRW", end_date="2012-12-31", extended=True, total_return=False,
                 assets=[{"symbol": "069500.KS", "market": "KR", "weight": 100}])
        assert r["extended_from"] == {"069500.KS": 시작일.isoformat()}
        assert r["start_date"] == 시작일.isoformat()

    def test_벤치마크가_실제로_잰_기간을_싣는다(self, client, 가짜):
        """6040 의 AGG 가 늦게 생겼으면 벤치마크만 짧게 재진다 — 화면이 그걸 말할 수 있어야 한다"""
        날 = 장날(시작일, date(2012, 12, 31))
        가짜["시세"]["AAA"] = _봉("AAA", 날, lambda i: 100.0 + i * 0.01)
        가짜["시세"]["SPY"] = _봉("SPY", 날, lambda i: 100.0 + i * 0.02)
        가짜["시세"]["AGG"] = [x for x in _봉("AGG", 날, lambda i: 100.0) if x["date"] >= "2010-01-04"]
        r = 돌려(client, end_date="2012-12-31", benchmark="6040", total_return=False)
        b = r["benchmark"]
        assert r["start_date"] == 시작일.isoformat()
        assert b["start_date"] == "2010-01-04"
        assert b["end_date"] == r["end_date"]
        assert b["years"] < r["years"]


# ── ③ 배당 서비스는 전부를 들고, 화면으로는 안 보낸다 ─────────────────

class _가짜티커:
    def __init__(self, 내역):
        self._내역 = 내역
        self.calendar = {}

    @property
    def dividends(self):
        import pandas as pd
        return pd.Series([v for _, v in self._내역], index=pd.to_datetime([d for d, _ in self._내역]))


class Test배당_서비스:
    @pytest.fixture
    def 월배당(self, monkeypatch):
        import yfinance as yf
        from app.core.cache import cache
        from app.services.portfolio import dividend_service as DV
        오늘 = date.today()
        내역 = [(date(오늘.year - 20 + i // 12, i % 12 + 1, 10), 0.1) for i in range(240)]
        내역 = [x for x in 내역 if x[0] < 오늘]
        monkeypatch.setattr(yf, "Ticker", lambda *a, **k: _가짜티커(내역))
        for 열쇠 in ("div:US:MNTH",):
            cache.delete(열쇠)
        DV.쉼.잊기()
        yield 내역
        cache.delete("div:US:MNTH")
        DV.쉼.잊기()

    def test_전부를_들고_recent_는_최근_120건(self, 월배당):
        from app.services.portfolio import dividend_service as DV
        r = DV.한종목("MNTH", "US")
        assert len(r["history"]) == len(월배당) > DV.최근_건수
        assert r["history"][0]["date"] == 월배당[0][0].isoformat()
        assert r["recent"] == r["history"][-DV.최근_건수:]

    def test_달력과_종목_상세에는_전부를_안_싣는다(self, 월배당):
        import asyncio
        from starlette.requests import Request
        from app.api.routes.stocks import analyst as A
        from app.services.portfolio import dividend_service as DV
        DV.한종목("MNTH", "US")
        줄 = DV.달력([{"symbol": "MNTH", "market": "US", "name": "MNTH", "shares": 1}])["items"][0]
        assert "history" not in 줄 and "recent" not in 줄
        요청 = Request({"type": "http", "method": "GET", "path": "/", "headers": [], "query_string": b"",
                        "client": ("127.0.0.1", 1), "app": None, "server": ("test", 80), "scheme": "http"})
        답 = asyncio.new_event_loop().run_until_complete(
            A.get_stock_dividends(request=요청, market="US", symbol="MNTH"))
        assert "history" not in 답 and 답["recent"]
