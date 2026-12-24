"""백테스트 종목 전략 — 조건대로 시뮬레이션이 도는가(점검, 2026-12).

사용자: "백테스트 종목전략 조건에 따라 시뮬레이션이 잘 돌아가는지 오류 검증".
조건을 하나씩 넣어 손으로 센 답과 엔진의 답을 견줬다. 틀린 것은 전부 **말없이** 틀렸다 — 화면은 멀쩡하고 숫자만
달랐다. 여기 있는 것은 그때 찾은 일곱 가지와, 그것이 다시 생기면 바로 깨지는 검사다.

  ① 오른쪽 이동평균에 기간을 못 줬다 — 'MA(5) ↑ 돌파 MA_20' 이 모르는 값이라 거래 0건, 'MA(50)' 도 0건
  ② 모르는 값('MA_6O' 오타)이 말없이 '안 맞음' — 돌리기 전에 알려 준다
  ③ 손절·익절한 날의 자산을 종가로 적어, 없던 낙폭이 생기거나 낙폭이 부풀었다
  ④ CCI 를 표준편차로 나눴다(표준은 평균절대편차)
  ⑤ 마지막 봉에서 사서 같은 값에 '만기청산' 되는 가짜 거래
  ⑥ 딱 1년(365일)이 연환산에서 빠졌다
  ⑦ 내린 날이 없으면 RSI 가 '모름' 이라 'RSI > 70' 이 안 맞았다
  ⑧ 거래정지 날 시가·저가 0 — 손절이 0원에 체결됐다
  ⑨ 유니버스 순위에서 못 잰 값(None)이 맨 앞에 섰다
"""
from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from helpers import 한몸

from app.services.backtest.backtest_engine import BacktestEngine, 조건문제, 지표열
from app.services.backtest.backtest_engine import backtest_engine as E


def 봉(닫는값들, 시=None, 고=None, 저=None, 시작=date(2024, 1, 2), 주말빼기=True):
    """하루치 봉들 — 안 주면 시가는 종가, 고가·저가는 종가 ±1%."""
    나온것, d = [], 시작
    for i, c in enumerate(닫는값들):
        while 주말빼기 and d.weekday() >= 5:
            d += timedelta(days=1)
        나온것.append({"date": d.isoformat(), "open": 시[i] if 시 else c,
                       "high": 고[i] if 고 else c * 1.01, "low": 저[i] if 저 else c * 0.99,
                       "close": c, "volume": 1000})
        d += timedelta(days=1)
    return 나온것


def 묶음(*조건, logic="AND"):
    return {"logic": logic, "conditions": list(조건)}


안팜 = 묶음()
늘삼 = 묶음({"indicator": "PRICE", "operator": ">", "value": 0})


# ── ① 이동평균 기간 ──────────────────────────────────────────────

class Test지표_이름을_읽는다:
    @pytest.mark.parametrize("이름,기간,열", [
        ("MA_60", 20, "ma_60"), ("ma60", 20, "ma_60"), ("EMA 20", 5, "ema_20"), (" ema_7 ", 5, "ema_7"),
        ("MA", 50, "ma_50"), ("EMA", None, "ema_20"), ("MA_2", 20, "ma_2"), ("MA_400", 20, "ma_400"),
        ("RSI", 20, "rsi"), ("rsi", 20, "rsi"), ("PRICE", 20, "close"), ("VOL_MA", 20, "vol_ma20"),
    ])
    def test_아는_이름(self, 이름, 기간, 열):
        assert 지표열(이름, 기간) == 열

    @pytest.mark.parametrize("이름,기간", [
        ("MA_6O", 20), ("MA_1", 20), ("MA_401", 20), ("MA_1000", 20), ("MA", 1), ("MA", 401), ("MA", "열"),
        ("모름", 20), ("", 20), (None, 20), ("MA60X", 20),
    ])
    def test_모르는_이름(self, 이름, 기간):
        assert 지표열(이름, 기간) is None


def _물결():
    """60봉 내리고 60봉 오른다 — 오르는 길에서 MA5 가 MA20 을 한 번 위로 뚫는다"""
    return [200 - i for i in range(60)] + [141 + 2 * i for i in range(60)]


def _처음_뚫은_칸(짧은: pd.Series, 긴: pd.Series) -> int:
    for i in range(1, len(짧은)):
        if 짧은[i - 1] <= 긴[i - 1] and 짧은[i] > 긴[i]:
            return i
    raise AssertionError("자료에 엇갈림이 없다 — 검사 자료가 잘못됐다")


class Test골든크로스가_걸린다:
    """예전엔 오른쪽 'MA' 가 왼쪽 기간을 그대로 써서 'MA(5) ↑ 돌파 MA' 가 MA5 를 MA5 와 견줬다. 'MA_20' 이라고 적으면
    모르는 값이라 늘 '안 맞음' — 어떻게 적어도 골든크로스를 걸 수 없었다(거래 0건)."""

    def _답(self, 짧, 긴, 종류="MA"):
        c = pd.Series(_물결(), dtype=float)
        f = (lambda n: c.rolling(n).mean()) if 종류 == "MA" else (lambda n: c.ewm(span=n, adjust=False).mean())
        return 봉(_물결())[_처음_뚫은_칸(f(짧), f(긴))]["date"]

    @pytest.mark.parametrize("오른쪽", [
        {"value": "MA_20"}, {"value": "MA20"}, {"value": "ma_20"}, {"value": "MA", "value_period": 20},
    ])
    def test_MA5_가_MA20_을_뚫는_날_산다(self, 오른쪽):
        조건 = {"indicator": "MA", "period": 5, "operator": "crosses_above", **오른쪽}
        r = E.run(봉(_물결()), 묶음(조건), 안팜)
        assert len(r["trades"]) == 1, r["trades"]
        assert r["trades"][0]["entry_date"] == self._답(5, 20)

    def test_EMA_끼리도(self):
        조건 = {"indicator": "EMA", "period": 5, "operator": "crosses_above", "value": "EMA_20"}
        r = E.run(봉(_물결()), 묶음(조건), 안팜)
        assert [t["entry_date"] for t in r["trades"]] == [self._답(5, 20, "EMA")]

    def test_예전_모양_MA_와_EMA_는_그대로(self):
        """화면 기본값 'MA(20) ↑ 돌파 EMA' — 저장해 둔 전략이 같은 답을 내야 한다(MA20 과 EMA20). 곧은 추세에서는
        둘의 늦음이 같아 안 엇갈리므로 물결로 잰다"""
        값 = [100 + 10 * np.sin(i / 6) for i in range(150)]
        c = pd.Series(값, dtype=float)
        답 = 봉(값)[_처음_뚫은_칸(c.rolling(20).mean(), c.ewm(span=20, adjust=False).mean())]["date"]
        조건 = {"indicator": "MA", "period": 20, "operator": "crosses_above", "value": "EMA"}
        assert [t["entry_date"] for t in E.run(봉(값), 묶음(조건), 안팜)["trades"]] == [답]

    def test_자기와_견주면_안_맞는다(self):
        """'MA(5) ↑ 돌파 MA' — 오른쪽도 5. 화면이 노란 글로 알려 준다(ConditionBuilder 자기와견줌)"""
        조건 = {"indicator": "MA", "period": 5, "operator": "crosses_above", "value": "MA"}
        assert E.run(봉(_물결()), 묶음(조건), 안팜)["trades"] == []

    def test_데드크로스로_판다(self):
        값 = _물결() + [259 - 3 * i for i in range(50)]
        사기 = {"indicator": "MA", "period": 5, "operator": "crosses_above", "value": "MA_20"}
        팔기 = {"indicator": "MA", "period": 5, "operator": "crosses_below", "value": "MA_20"}
        r = E.run(봉(값), 묶음(사기), 묶음(팔기, logic="OR"))
        c = pd.Series(값, dtype=float)
        ma5, ma20 = c.rolling(5).mean(), c.rolling(20).mean()
        판칸 = _처음_뚫은_칸(-ma5, -ma20)
        assert [(t["type"], t["exit_date"]) for t in r["trades"]] == [("청산", 봉(값)[판칸]["date"])]


class Test없던_기간은_만든다:
    """예전엔 5·10·20·60·120·200 만 있어 'MA(50)' · '종가 > MA_50' 은 늘 '안 맞음' 이었다"""

    def test_MA50_을_넘으면_산다(self):
        값 = [100 + i for i in range(80)]                  # 줄곧 오른다 — MA50 이 생기는 날(49번째)부터 종가가 위
        r = E.run(봉(값), 묶음({"indicator": "PRICE", "operator": ">", "value": "MA_50"}), 안팜)
        assert [t["entry_date"] for t in r["trades"]] == [봉(값)[49]["date"]]

    def test_왼쪽_기간도(self):
        값 = [100 + i for i in range(80)]
        r = E.run(봉(값), 묶음({"indicator": "MA", "period": 50, "operator": "<", "value": "PRICE"}), 안팜)
        assert [t["entry_date"] for t in r["trades"]] == [봉(값)[49]["date"]]

    def test_만든_값이_표준_식과_같다(self):
        c = pd.Series(np.linspace(100, 180, 120) + np.sin(np.arange(120)) * 5)
        df = pd.DataFrame({"close": c})
        BacktestEngine._쓰는이평(df, 묶음({"indicator": "MA", "period": 50, "operator": ">", "value": "EMA_33"}),
                               묶음({"indicator": "PRICE", "operator": ">", "value": "MA", "value_period": 7}))
        pd.testing.assert_series_equal(df["ma_50"], c.rolling(50).mean(), check_names=False)
        pd.testing.assert_series_equal(df["ema_33"], c.ewm(span=33, adjust=False).mean(), check_names=False)
        pd.testing.assert_series_equal(df["ma_7"], c.rolling(7).mean(), check_names=False)

    def test_있는_열은_안_건드린다(self):
        df = pd.DataFrame({"close": [1.0, 2.0, 3.0], "ma_2": [9.0, 9.0, 9.0]})
        BacktestEngine._쓰는이평(df, 묶음({"indicator": "MA", "period": 2, "operator": ">", "value": 0}))
        assert df["ma_2"].tolist() == [9.0, 9.0, 9.0]


# ── ② 모르는 값은 돌리기 전에 ─────────────────────────────────────

class Test조건_문제를_돌리기_전에_말한다:
    @pytest.mark.parametrize("c", [
        {"indicator": "RSI", "operator": "<", "value": 30},
        {"indicator": "RSI", "operator": "<", "value": "30"},
        {"indicator": "RSI", "operator": "<", "value": -1.5},
        {"indicator": "MA", "period": 5, "operator": "crosses_above", "value": "MA_20"},
        {"indicator": "MA", "period": 5, "operator": "crosses_above", "value": "MA", "value_period": 60},
        {"indicator": "MA", "operator": "crosses_above", "value": "EMA", "period": 20},
        {"indicator": "PRICE", "operator": ">", "value": "BB_UPPER"},
        {"indicator": "RSI"},                               # 연산·값이 없으면 엔진 기본값('>', 0)
    ])
    def test_셀_수_있으면_문제없다(self, c):
        assert 조건문제(c) is None

    @pytest.mark.parametrize("c,말", [
        ({"indicator": "MA", "operator": ">", "value": "MA_6O"}, "알 수 없는 값 'MA_6O'"),
        ({"indicator": "MA", "operator": ">", "value": "MA_1000"}, "알 수 없는 값 'MA_1000'"),
        ({"indicator": "MAA", "operator": ">", "value": 1}, "알 수 없는 지표 'MAA'"),
        ({"indicator": "MA", "period": 999, "operator": ">", "value": 1}, "알 수 없는 지표 'MA'"),
        ({"indicator": "RSI", "operator": "=>", "value": 1}, "알 수 없는 비교 '=>'"),
        ({"indicator": "RSI", "operator": ">", "value": ""}, "비교할 값을 적어 주세요"),
        ({"indicator": "RSI", "operator": ">", "value": "  "}, "비교할 값을 적어 주세요"),
        ({"indicator": "RSI", "operator": ">", "value": None}, "비교할 값을 적어 주세요"),
        ({"indicator": "RSI", "operator": ">", "value": True}, "비교할 값을 적어 주세요"),
        ({}, "알 수 없는 지표 ''"),
        ("RSI", "조건 모양이 맞지 않아요"),
    ])
    def test_문제를_말한다(self, c, 말):
        assert 말 in (조건문제(c) or "")

    def test_모르는_값에는_적는_법을_알려_준다(self):
        말 = 조건문제({"indicator": "MA", "operator": ">", "value": "MA_6OO"})
        assert "MA_60" in 말 and "2~400" in 말

    def test_숫자_0_자리의_영문_O_는_그렇다고(self):
        """'MA_6O' 는 고정폭 글꼴에서 'MA_60' 과 똑같이 보인다 — 무엇이 틀렸는지 짚어 준다"""
        말 = 조건문제({"indicator": "MA", "operator": ">", "value": "MA_6O"})
        assert "영문 O" in 말 and "'MA_60' 로 고쳐" in 말
        assert "영문 O" not in (조건문제({"indicator": "MA", "operator": ">", "value": "OPENX"}) or "")
        assert 조건문제({"indicator": "PRICE", "operator": ">", "value": "OBV"}) is None     # O 가 든 진짜 이름은 그대로


@pytest.fixture
def client():
    from app.main import app
    R = 한몸("app.api.routes.backtest")
    for _ in range(2):
        try:
            R.limiter._storage.reset()
        except Exception:
            pass
    return TestClient(app)


def _몸(**더):
    오늘 = date.today()
    몸 = {"symbol": "AAPL", "market": "US", "start_date": (오늘 - timedelta(days=400)).isoformat(),
          "end_date": 오늘.isoformat(), "entry_conditions": 늘삼, "exit_conditions": 안팜}
    몸.update(더)
    return 몸


class Test라우트가_막는다:
    def test_모르는_값은_422_와_어느_묶음인지(self, client, monkeypatch):
        R = 한몸("app.api.routes.backtest")
        받음 = []
        monkeypatch.setattr(R.yf_service, "get_ohlcv", lambda *a, **k: 받음.append(a) or [])
        r = client.post("/api/v1/backtest/run", json=_몸(exit_conditions=묶음(
            {"indicator": "RSI", "operator": ">", "value": 70},
            {"indicator": "MA", "operator": "crosses_below", "value": "MA_6O"}, logic="OR")))
        assert r.status_code == 422
        말 = " ".join(x["msg"] for x in r.json()["detail"])
        assert "청산 조건 2번째" in 말 and "'MA_6O'" in 말, 말
        assert 받음 == [], "조건이 틀렸는데 시세부터 받았다"

    def test_진입_조건도(self, client):
        r = client.post("/api/v1/backtest/run", json=_몸(entry_conditions=묶음({"indicator": "XYZ", "value": 1})))
        assert r.status_code == 422 and "진입 조건 1번째" in r.text

    def test_유니버스와_전략_저장도_같은_검사(self, client):
        나쁨 = 묶음({"indicator": "RSI", "operator": ">", "value": "모름"})
        r = client.post("/api/v1/backtest/universe", json={
            "universe": "CUSTOM", "custom_symbols": ["AAPL"], "market": "US",
            "start_date": "2024-01-02", "end_date": "2025-01-02",
            "entry_conditions": 나쁨, "exit_conditions": 안팜})
        assert r.status_code == 422 and "진입 조건 1번째" in r.text
        from app.api.routes.backtest.schemas import StrategySaveRequest
        with pytest.raises(Exception) as 터짐:
            StrategySaveRequest(name="x", entry_conditions=안팜, exit_conditions=나쁨)
        assert "청산 조건 1번째" in str(터짐.value)

    def test_맞는_새_모양은_통과한다(self, client, monkeypatch):
        R = 한몸("app.api.routes.backtest")
        값 = _물결() * 3
        오늘 = date.today()
        시작 = 오늘 - timedelta(days=len(값) - 1)
        monkeypatch.setattr(R.yf_service, "get_ohlcv",
                            lambda *a, **k: 봉(값, 시작=시작, 주말빼기=False))
        r = client.post("/api/v1/backtest/run", json=_몸(
            start_date=(시작 + timedelta(days=30)).isoformat(),
            entry_conditions=묶음({"indicator": "MA", "period": 5, "operator": "crosses_above", "value": "MA_20"}),
            exit_conditions=묶음({"indicator": "MA", "period": 5, "operator": "crosses_below",
                                 "value": "MA", "value_period": 20}, logic="OR")))
        assert r.status_code == 200, r.text[:300]
        assert r.json()["total_trades"] >= 2, "골든·데드크로스가 오가는 자료인데 거래가 없다"


# ── ③ 손절·익절한 날의 자산 ──────────────────────────────────────

한번만삼 = 묶음({"indicator": "PRICE", "operator": "<", "value": 101})


class Test판_날의_자산은_판_값으로:
    def test_익절한_날_종가로_부풀리지_않는다(self):
        """익절 10% 로 110 에 판 날 종가가 150 이면, 예전엔 그날 자산을 150 으로 적고 다음 날 110 으로 '떨어져'
        없던 낙폭 25.8% 가 생겼다"""
        값 = [100, 150] + [150] * 10
        시 = [100, 100] + [150] * 10
        r = E.run(봉(값, 시=시, 고=[100, 150] + [151] * 10), 한번만삼, 안팜, take_profit=10)
        assert [(t["type"], t["exit_price"]) for t in r["trades"]] == [("익절", 110.0)]
        곡선 = [p["value"] for p in r["equity_curve"]]
        assert 곡선[1] == 곡선[-1] == 10_000_000 + 95_000 * 10, 곡선[:3]
        assert r["mdd"] == 0, f"판 값으로 적으면 낙폭이 없다 — {r['mdd']}"

    def test_손절한_날_낙폭을_부풀리지_않는다(self):
        """손절 10% 로 90 에 판 날 종가가 120 이면, 예전엔 그날 120 으로 적고 다음 날 90 — 낙폭 24.1%. 실제는
        넣은 돈 1,000만 원에서 905만 원, 9.5%"""
        값 = [100, 120] + [120] * 10
        r = E.run(봉(값, 시=[100, 100] + [120] * 10, 저=[99, 80] + [119] * 10), 한번만삼, 안팜, stop_loss=10)
        assert [(t["type"], t["exit_price"]) for t in r["trades"]] == [("손절", 90.0)]
        assert r["mdd"] == pytest.approx(9.5, abs=0.01)

    def test_판_날_수수료가_그날_곡선에_든다(self):
        값 = [100, 150] + [150] * 10
        r = E.run(봉(값, 시=[100, 100] + [150] * 10, 고=[100, 150] + [151] * 10), 한번만삼, 안팜,
                  take_profit=10, 거래비용=0.001)
        곡선 = [p["value"] for p in r["equity_curve"]]
        assert 곡선[1] == 곡선[-1], "판 날과 그 뒤가 다르다 — 수수료가 다음 날에야 빠졌다"

    def test_수익률은_넣은_돈부터(self):
        """첫날 사면 첫 칸에 그 수수료가 이미 빠져 있다 — 첫 칸에서 재면 산 수수료가 수익률에서 빠진다"""
        r = E.run(봉([100] * 30), 늘삼, 안팜, 거래비용=0.001)
        주식 = int(10_000_000 * 0.95 / (100 * 1.001))        # 수수료까지 낼 수 있는 만큼
        살때 = 팔때 = 주식 * 100 * 0.001
        # 엔진은 소수 둘째 자리로 낸다 — 넣은 돈부터 재면 -0.19, 첫 칸(산 뒤)부터 재면 -0.1
        assert r["total_return"] == round(-(살때 + 팔때) / 10_000_000 * 100, 2) == -0.19
        assert r["mdd"] > 0, "산 수수료만큼은 넣은 돈보다 줄었다"


# ── ④ CCI ────────────────────────────────────────────────────────

class TestCCI_는_평균절대편차로:
    def test_표준_식과_같다(self):
        rng = np.random.default_rng(7)
        c = 100 + np.cumsum(rng.normal(0, 1.5, 200))
        h, l = c + rng.uniform(0.1, 2, 200), c - rng.uniform(0.1, 2, 200)
        df = E._add_all_indicators(pd.DataFrame({"date": pd.date_range("2024-01-01", periods=200),
                                                 "open": c, "high": h, "low": l, "close": c,
                                                 "volume": 1000.0}))
        tp = (h + l + c) / 3
        for i in range(19, 200):
            창 = tp[i - 19:i + 1]
            답 = (tp[i] - 창.mean()) / (0.015 * np.abs(창 - 창.mean()).mean())
            assert df["cci"].iloc[i] == pytest.approx(답, rel=1e-9), i
        assert df["cci"].iloc[:19].isna().all()

    def test_값이_그대로면_모름(self):
        df = E._add_all_indicators(pd.DataFrame({"date": pd.date_range("2024-01-01", periods=40),
                                                 "open": 50.0, "high": 50.0, "low": 50.0, "close": 50.0,
                                                 "volume": 1000.0}))
        assert df["cci"].isna().all(), "0 으로 나눠 무한대가 나왔다"


# ── ⑤ 마지막 봉 ──────────────────────────────────────────────────

class Test마지막_봉에서는_안_산다:
    def test_마지막_날에만_맞으면_거래가_없다(self):
        값 = [100] * 29 + [90]
        r = E.run(봉(값), 묶음({"indicator": "PRICE", "operator": "<", "value": 95}), 안팜, 거래비용=0.001)
        assert r["trades"] == [] and r["total_return"] == 0

    def test_그_전날이면_산다(self):
        값 = [100] * 28 + [90, 91]
        r = E.run(봉(값), 묶음({"indicator": "PRICE", "operator": "<", "value": 95}), 안팜)
        assert [(t["type"], t["entry_date"]) for t in r["trades"]] == [("만기청산", 봉(값)[28]["date"])]


# ── ⑥ 딱 1년 ─────────────────────────────────────────────────────

class Test딱_1년이면_연환산한다:
    def _돌림(self, 일수):
        시작 = date(2023, 1, 2)
        값 = [100 * (1 + 0.1 * i / 일수) for i in range(일수 + 1)]
        return E.run(봉(값, 시작=시작, 주말빼기=False), 늘삼, 안팜)

    def test_365일(self):
        r = self._돌림(365)
        assert r["annual_return"] is not None
        assert r["annual_return"] == pytest.approx(r["total_return"], rel=0.01), "딱 1년이면 연환산 ≈ 총수익률"

    def test_364일은_아직(self):
        assert self._돌림(364)["annual_return"] is None


# ── ⑦ RSI ────────────────────────────────────────────────────────

class TestRSI_는_내린_날이_없으면_100:
    def test_줄곧_오르면_100(self):
        df = E._add_all_indicators(pd.DataFrame({"date": pd.date_range("2024-01-01", periods=40),
                                                 "open": 1.0, "high": 1.0, "low": 1.0,
                                                 "close": np.arange(100.0, 140.0), "volume": 1000.0}))
        assert (df["rsi"].iloc[1:] == 100).all()

    def test_줄곧_오르면_RSI_70_넘어_판다(self):
        값 = [100] * 5 + [100 + i for i in range(1, 30)]
        r = E.run(봉(값), 늘삼, 묶음({"indicator": "RSI", "operator": ">", "value": 70}, logic="OR"))
        assert any(t["type"] == "청산" for t in r["trades"]), "줄곧 올라 RSI 가 100 인데 'RSI > 70' 이 안 맞았다"

    def test_그대로면_가운데(self):
        df = E._add_all_indicators(pd.DataFrame({"date": pd.date_range("2024-01-01", periods=30),
                                                 "open": 5.0, "high": 5.0, "low": 5.0, "close": 5.0,
                                                 "volume": 1000.0}))
        assert (df["rsi"].iloc[1:] == 50).all()

    def test_내린_날이_있으면_예전과_같다(self):
        c = pd.Series([100, 101, 99, 102, 98, 103, 97, 104, 96, 105] * 4, dtype=float)
        df = E._add_all_indicators(pd.DataFrame({"date": pd.date_range("2024-01-01", periods=40),
                                                 "open": c, "high": c, "low": c, "close": c, "volume": 1.0}))
        d = c.diff()
        g = d.where(d > 0, 0.0).ewm(com=13, adjust=False).mean()
        ls = (-d.where(d < 0, 0.0)).ewm(com=13, adjust=False).mean()
        답 = 100 - 100 / (1 + g / ls)
        pd.testing.assert_series_equal(df["rsi"].iloc[2:], 답.iloc[2:], check_names=False)


# ── ⑧ 거래정지 날 ────────────────────────────────────────────────

class Test빈_값과_0_은_종가로:
    def test_거래정지_날_0원에_안_판다(self):
        """야후는 국내 종목의 거래정지 날 시가·고가·저가를 0 으로 준다 — 저가 0 이 손절선 아래라 0원에 팔았다"""
        봉들 = 봉([100] * 20)
        봉들[5].update(open=0, high=0, low=0)
        r = E.run(봉들, 늘삼, 안팜, stop_loss=10)
        assert [t["type"] for t in r["trades"]] == ["만기청산"], r["trades"]
        assert min(p["value"] for p in r["equity_curve"]) > 9_000_000

    def test_빈_시가도(self):
        봉들 = 봉([100] * 20)
        봉들[5]["open"] = None
        봉들[6]["low"] = float("nan")
        r = E.run(봉들, 늘삼, 안팜, stop_loss=10)
        assert all(np.isfinite(p["value"]) for p in r["equity_curve"])

    def test_종가가_없는_줄은_뺀다(self):
        봉들 = 봉([100] * 20)
        봉들[3]["close"] = None
        봉들[4]["close"] = 0
        r = E.run(봉들, 늘삼, 안팜)
        날들 = [p["date"] for p in r["equity_curve"]]
        assert 봉들[3]["date"] not in 날들 and 봉들[4]["date"] not in 날들 and len(날들) == 18

    def test_같은_날이_둘이면_하나(self):
        봉들 = 봉([100] * 20)
        봉들.insert(10, dict(봉들[10], close=101))
        r = E.run(봉들, 늘삼, 안팜)
        날들 = [p["date"] for p in r["equity_curve"]]
        assert len(날들) == len(set(날들)) == 20

    def test_고가_저가가_시가_종가를_감싼다(self):
        df = BacktestEngine._봉정리(pd.DataFrame([
            {"date": "2024-01-02", "open": 10, "high": 9, "low": 11, "close": 12, "volume": None}]))
        assert df.iloc[0][["open", "high", "low", "close", "volume"]].tolist() == [10, 12, 10, 12, 0]


# ── ⑨ 유니버스 순위 ──────────────────────────────────────────────

class Test못_잰_값의_순위:
    """연환산·샤프·승률·낙폭의 None 은 '잴 수 없음'(1년이 안 됨 · 거래가 적음)이라 맨 뒤, 손익비 None 은 '한 번도
    안 짐'(무한대)이라 맨 앞. 예전엔 모두 무한대라 1년이 안 된 종목이 '연환산 높은 순' 맨 위에 섰다."""

    값들 = {"RKAA": {"annual_return": 12.0, "profit_factor": 2.0, "mdd": 10.0, "sharpe_ratio": 1.1, "win_rate": 50.0},
           "RKBB": {"annual_return": None, "profit_factor": None, "mdd": None, "sharpe_ratio": None, "win_rate": None},
           "RKCC": {"annual_return": 5.0, "profit_factor": 0.5, "mdd": 3.0, "sharpe_ratio": 0.2, "win_rate": 40.0}}

    @pytest.mark.parametrize("기준,차례", [
        ("annual_return", ["RKAA", "RKCC", "RKBB"]),
        ("sharpe_ratio", ["RKAA", "RKCC", "RKBB"]),
        ("win_rate", ["RKAA", "RKCC", "RKBB"]),
        ("profit_factor", ["RKBB", "RKAA", "RKCC"]),
        ("mdd", ["RKCC", "RKAA", "RKBB"]),
    ])
    def test_차례(self, client, monkeypatch, 기준, 차례):
        R = 한몸("app.api.routes.backtest")
        from app.core.cache import cache
        오늘 = date.today()
        종목들 = list(self.값들)
        monkeypatch.setattr(R.yf_service, "get_ohlcv", lambda s, *a, **k: [
            {"date": (오늘 - timedelta(days=60 - i)).isoformat(), "open": 1, "high": 1, "low": 1,
             "close": 1 + 종목들.index(s), "volume": 1} for i in range(60)])

        def 가짜엔진(ohlcv, **k):
            s = 종목들[int(ohlcv[-1]["close"]) - 1]
            return {"total_return": 1.0, "total_trades": 3, "equity_curve": [{"date": "x", "value": 1}],
                    **self.값들[s]}
        monkeypatch.setattr(R.backtest_engine, "run", 가짜엔진)
        monkeypatch.setattr(cache, "get", lambda *a, **k: None)
        r = client.post("/api/v1/backtest/universe", json={
            "universe": "CUSTOM", "custom_symbols": 종목들, "market": "US", "rank_by": 기준,
            "start_date": (오늘 - timedelta(days=50)).isoformat(), "end_date": 오늘.isoformat(),
            "entry_conditions": 늘삼, "exit_conditions": 안팜})
        assert r.status_code == 200, r.text[:300]
        assert [x["symbol"] for x in r.json()["results"]] == 차례


# ── ⑧-2 시세 받는 곳 ─────────────────────────────────────────────

class Test시세_줄을_만들_때_빈_값:
    """국내 종목의 빈 시가 하나가 int(NaN) 으로 터져 시세 **전체**를 못 받았다 — 백테스트는 '종목 코드를 확인해
    주세요' 라고 했다. 미국은 NaN 이 그대로 나가 JSON 으로 못 바꿨다"""

    def _표(self):
        idx = pd.to_datetime(["2024-01-02", "2024-01-03", "2024-01-04"])
        return pd.DataFrame({"Open": [100.0, np.nan, 102.0], "High": [101.0, 103.0, np.nan],
                             "Low": [99.0, np.nan, 100.0], "Close": [100.5, 102.0, 101.0],
                             "Volume": [1000.0, np.nan, 900.0]}, index=idx)

    def test_국내_정수꼴(self):
        Y = 한몸("app.services.market.yf_service")
        줄들 = Y._봉목록(self._표(), lambda v: int(round(float(v))), Y._일자들(self._표().index))
        assert 줄들[1] == {"date": "2024-01-03", "open": 102, "high": 103, "low": 102, "close": 102, "volume": 0}
        assert 줄들[2]["high"] == 101 and 줄들[0] == {"date": "2024-01-02", "open": 100, "high": 101, "low": 99,
                                                     "close": 100, "volume": 1000}

    def test_미국_소수꼴은_NaN_이_안_나간다(self):
        import json
        Y = 한몸("app.services.market.yf_service")
        줄들 = Y._봉목록(self._표(), lambda v: round(float(v), 2), Y._일자들(self._표().index))
        json.dumps(줄들, allow_nan=False)
        assert 줄들[1]["open"] == 102.0 and 줄들[1]["low"] == 102.0


# ── 변이 시험이 찾은 빈틈(2026-12) ──────────────────────────────

class Test판_봉에서는_다시_안_산다:
    """손절·익절로 판 봉에서 곧바로 다시 사면 같은 봉에서 사고팔기를 되풀이한다 — 다음 봉에서 산다"""

    @pytest.mark.parametrize("종류,덧", [("손절", {"stop_loss": 10}), ("익절", {"take_profit": 10})])
    def test_다음_봉에서(self, 종류, 덧):
        값 = [100.0] * 12
        저 = [99.0] * 12
        고 = [101.0] * 12
        if 종류 == "손절":
            저[3] = 80.0                         # 3번째 봉 장중 -20% — 손절선(90)에서 판다
        else:
            고[3] = 125.0                        # 3번째 봉 장중 +25% — 익절선(110)에서 판다
        봉들 = 봉(값, 고=고, 저=저)
        r = E.run(봉들, 늘삼, 안팜, **덧)
        판 = [t for t in r["trades"] if t["type"] == 종류]
        assert len(판) == 1 and 판[0]["exit_date"] == 봉들[3]["date"]
        다음 = [t for t in r["trades"] if t["entry_date"] > 판[0]["entry_date"]]
        assert 다음 and 다음[0]["entry_date"] == 봉들[4]["date"], "판 봉에서 곧바로 다시 샀다"


class Test낙폭은_넣은_돈부터:
    def test_첫날_산_수수료도_낙폭이다(self):
        """줄곧 오르는데도 첫날 낸 수수료만큼은 넣은 돈보다 줄었다 — 곡선의 첫 칸(산 뒤)부터 재면 0 이 된다"""
        값 = [100.0 * 1.01 ** i for i in range(30)]
        r = E.run(봉(값), 늘삼, 안팜, 거래비용=0.001)
        주식 = int(10_000_000 * 0.95 / (100 * 1.001))
        assert r["mdd"] == pytest.approx(주식 * 100 * 0.001 / 10_000_000 * 100, abs=0.01)
        assert r["mdd"] > 0


class Test같은_날은_뒤엣것:
    def test_뒤에_받은_줄을_쓴다(self):
        df = BacktestEngine._봉정리(pd.DataFrame(
            [{"date": f"2024-01-{d:02d}", "open": 10, "high": 10, "low": 10, "close": 10, "volume": 1} for d in range(2, 30)]
            + [{"date": "2024-01-15", "open": 11, "high": 11, "low": 11, "close": 11, "volume": 2}]))
        줄 = df[df["date"] == pd.Timestamp("2024-01-15")]
        assert len(df) == 28 and len(줄) == 1 and 줄.iloc[0]["close"] == 11
