"""
퀀트 점수 기준 — 사용자: "퀀트점수 기준 개선할 거 있는지 알아봐줘" → "다 고쳐줘".

운영에서 36종목을 재 보고 찾은 것을 고친 그대로 지킨다.
  ① 작을수록 좋은 지표의 0 이하 값(적자 PER·자본잠식 PBR·부채비율)이 백분위에서 100점이었다 → 최저점, 분포에서도 뺀다
  ② 자본잠식이면 ROE 부호가 뒤집힌다 → 뺀다. PBR·부채비율은 최저점
  ③ 견주는 무리가 '한 번이라도 조회된 종목'(미국 스무여 개)이었다 → 스크리닝 표의 전 종목
  ④ 부채비율 정의가 원천마다 달랐다(야후 '빌린 돈 ÷ 자본') → 부채총계 ÷ 자본총계 하나로
  ⑤ 업종 차이가 큰 품질·부채 지표도 업종 안에서(은행의 부채비율 1,000% 는 정상)
  ⑥ 등급이 점수 구간이라 S·A 가 거의 안 나왔다 → 시장 안 순위(상위 N%)로
  ⑦ 지표가 몇 개 없는 종목도 같은 무게였다 → 몇 개로 냈는지 알리고, 너무 적으면 등급을 안 매긴다
  ⑧ 모멘텀에 1개월 수익률(단기 반전)을 '오를수록 좋음' 으로 넣었다 → 최근 1개월을 뺀 12-1·6-1
  ⑨ 성장이 마지막 한 해의 전년 대비뿐이었다 → 3년 연평균을 더한다
"""
import asyncio
import math
import random
import time

import numpy as np
import pandas as pd
import pytest

from app.services.quant import quant_percentile_service as QP
from app.services.quant import quant_score as QS
from app.services.screening import service as S
from app.services.screening.table import 스크리닝표


# ── 가짜 스크리닝 표 ─────────────────────────────────────────────

def 가짜표(n: int = 2400, 씨: int = 7, 업종들=(("기술", 0.45), ("금융", 0.3), ("에너지", 0.245))) -> pd.DataFrame:
    """미국 표 흉내. 금융은 부채비율이 800~1,500%(은행), 나머지는 20~200%. 적자(음수 PER)도 섞는다.
    맨 끝 10줄은 '작은업종'(업종 표본이 모자라 시장 전체로 견준다)"""
    rng = random.Random(씨)
    줄들 = []
    for i in range(n):
        r = rng.random()
        업 = next((u for u, 몫 in _누적(업종들) if r <= 몫), 업종들[-1][0])
        if i >= n - 10:
            업 = "작은업종"
        금융 = 업 == "금융"
        줄들.append({
            "symbol": f"S{i:05d}", "name": f"회사{i}", "market": "US", "sector": 업,
            "market_cap": rng.uniform(1e8, 1e12),
            "per": rng.uniform(-30, 60) if rng.random() < 0.2 else rng.uniform(3, 80),
            "forward_per": rng.uniform(3, 60), "pbr": rng.uniform(0.3, 15), "ev_ebitda": rng.uniform(2, 40),
            "peg_ratio": rng.uniform(0.2, 4),
            "roe": rng.uniform(-20, 40), "roa": rng.uniform(0.2, 2) if 금융 else rng.uniform(-10, 25),
            "operating_margin": rng.uniform(-20, 50), "profit_margin": rng.uniform(-20, 40),
            "debt_ratio": rng.uniform(800, 1500) if 금융 else rng.uniform(20, 200),
            "_rev_yoy": rng.uniform(-20, 50), "_ni_yoy": rng.uniform(-60, 120), "_op_yoy": rng.uniform(-50, 100),
            "rev_cagr_3y": rng.uniform(-10, 30), "eps_cagr_3y": rng.uniform(-20, 40),
            "return_1y": rng.uniform(-50, 120), "return_1m": rng.uniform(-15, 15),
            "pct_from_52w_high": rng.uniform(-60, 0),
        })
    df = pd.DataFrame(줄들).set_index("symbol")
    return df


def _누적(업종들):
    합 = 0.0
    for u, 몫 in 업종들:
        합 += 몫
        yield u, 합


@pytest.fixture(scope="module")
def 분포():
    return QP.표에서_분포("US", 가짜표())


def 점수표(결과: dict) -> dict:
    return {m["key"]: m for f in 결과["factors"] for m in f["metrics"]}


# ── ① 0 이하 값 ────────────────────────────────────────────────

class Test0이하는_최저점:
    @pytest.mark.parametrize("키, 값", [("per", -5.0), ("forward_per", -7.0), ("pbr", -1.0),
                                        ("ev_ebitda", -2.4), ("peg", -0.5), ("debt_ratio", -300.0),
                                        ("ev_ebitda", 0.0)])
    def test_분포가_있어도_없어도(self, 분포, 키, 값):
        """예전엔 백분위로 매기면서 음수를 '가장 싼 값' 으로 읽어 100점이었다(RIVN 가치 97점, MCD 안정성 91점)"""
        for d in (분포, {}):
            m = 점수표(QS.compute_quant_score({키: 값}, 분포=d, 시장="US"))[키]
            assert m["score"] == 0.0, (d and "분포", m)
            assert m["basis"]["type"] == "rule"

    def test_분포에는_0_이하를_안_넣는다(self, 분포):
        for 키 in ("per", "pbr", "debt_ratio"):
            assert 분포["market"][키]["q"][0] > 0, f"{키} 분포에 0 이하가 들었다"
        df = 가짜표()
        assert 분포["market"]["per"]["n"] == int((pd.to_numeric(df["per"]) > 0).sum())

    def test_클수록_좋은_지표의_음수는_그대로_견준다(self, 분포):
        """ROE -10% 는 '나쁜 값' 이지 '뜻이 없는 값' 이 아니다 — 백분위로 낮게 나온다"""
        m = 점수표(QS.compute_quant_score({"roe": -10.0, "_sector": "기술"}, 분포=분포, 시장="US"))["roe"]
        assert 0 < m["score"] < 40 and m["basis"]["type"] == "sector"


# ── ② 자본잠식 ─────────────────────────────────────────────────

class Test자본잠식:
    def test_ROE_는_빼고_PBR_부채비율은_최저점(self, 분포):
        결과 = QS.compute_quant_score({"_자본잠식": True, "roe": 50.0, "pbr": -12.0, "per": 20.0,
                                       "_sector": "기술"}, 분포=분포, 시장="US")
        m = 점수표(결과)
        assert m["roe"]["score"] is None and m["roe"]["basis"]["type"] == "excluded"
        assert m["pbr"]["score"] == 0.0 and "자본잠식" in m["pbr"]["basis"]["label"]
        assert m["debt_ratio"]["score"] == 0.0 and m["debt_ratio"]["value"] is None, "값이 없어도 최저점"
        assert 결과["flags"]["capital_impaired"] is True

    def _모으기(self, monkeypatch, 펀더, 해마다, 줄=None):
        from app.services.fundamentals import fundamentals_service as FS
        from app.services.market.yf_service import yf_service

        async def 펀더받기(symbol, market, 기다림=None):
            return dict(펀더)

        async def 재무받기(symbol, market, 기다림=None):
            return {"annual": [dict(r) for r in 해마다], "quarterly": []}
        monkeypatch.setattr(FS, "get_fundamentals", 펀더받기)
        monkeypatch.setattr(FS, "get_financials", 재무받기)
        monkeypatch.setattr(yf_service, "get_ohlcv", lambda *a, **k: [{"close": 100.0 + i} for i in range(300)])
        monkeypatch.setattr(S, "한종목", lambda 시장, 종목: 줄)
        return asyncio.run(QS.collect_quant_metrics("QZT", "US"))

    def test_야후_PBR_이_음수면_자본잠식(self, monkeypatch):
        m = self._모으기(monkeypatch, {"per": 23.0, "pbr": -573.0, "roe": -478.0, "debt_ratio": -3062.0},
                         [{"revenue": 100, "total_equity": None}])
        assert m["_자본잠식"] is True and "roe" not in m and "debt_ratio" not in m
        assert m["pbr"] == -573.0 and m["_v"] == QS.지표판

    def test_재무제표의_자본이_0_이하면_자본잠식(self, monkeypatch):
        m = self._모으기(monkeypatch, {"per": 15.0},
                         [{"revenue": 100, "net_income": -5, "total_equity": -40.0, "total_assets": 500.0,
                           "roe": 12.5}])
        assert m["_자본잠식"] is True and "roe" not in m, "마이너스 자본으로 나눈 ROE(부호가 뒤집힌 것)를 썼다"
        assert "debt_ratio" not in m

    def test_표가_자본이_양수라고_하면_표를_믿는다(self, monkeypatch):
        m = self._모으기(monkeypatch, {"per": 15.0, "pbr": -2.0},
                         [{"revenue": 100}], 줄={"pbr": 3.0, "debt_ratio": 120.0, "sector": "기술"})
        assert "_자본잠식" not in m and m["pbr"] == 3.0 and m["debt_ratio"] == 120.0


# ── ④ 부채비율 정의 ────────────────────────────────────────────

class Test부채비율은_부채총계_나누기_자본총계:
    def _모으기(self, monkeypatch, 펀더, 최근):
        return Test자본잠식._모으기(self, monkeypatch, 펀더, [dict(최근)])

    def test_야후의_빌린돈_나누기_자본은_안_쓴다(self, monkeypatch):
        m = self._모으기(monkeypatch, {"per": 10.0, "debt_ratio": 40.0},
                         {"total_liabilities": 300.0, "total_equity": 200.0})
        assert m["debt_ratio"] == 150.0

    def test_부채총계가_없으면_자산_빼기_자본(self, monkeypatch):
        m = self._모으기(monkeypatch, {"per": 10.0}, {"total_assets": 500.0, "total_equity": 200.0})
        assert m["debt_ratio"] == 150.0

    def test_재무제표가_없으면_비워_둔다(self, monkeypatch):
        m = self._모으기(monkeypatch, {"per": 10.0, "debt_ratio": 40.0}, {"revenue": 100})
        assert "debt_ratio" not in m, "정의가 다른 야후 값으로 채웠다"


# ── ③⑤ 전 종목 분포 · 업종 안 비교 · 기준 표시 ─────────────────────

class Test견주는_무리:
    def test_전_종목으로_짓는다(self, 분포):
        assert 분포["v"] == QP.분포판 and 분포["n"] == 2400 and 분포["label"] == "미국 상장 주식"
        assert len(분포["market"]["roe"]["q"]) == QP.분위수칸 + 1
        assert {"기술", "금융", "에너지"} <= set(분포["sector"]) and "작은업종" not in 분포["sector"]
        assert len(분포["factors"]["value"]) == 2400

    def test_은행의_부채비율은_금융_업종_안에서(self, 분포):
        """시장 전체와 견주면 은행은 늘 0점이었다(KB금융 1,212% → 0점)"""
        결과 = QS.compute_quant_score({"debt_ratio": 1100.0, "roa": 1.2, "_sector": "금융"}, 분포=분포, 시장="US")
        m = 점수표(결과)
        assert m["debt_ratio"]["basis"] == {"type": "sector", "label": "금융", "n": m["debt_ratio"]["basis"]["n"]}
        assert m["debt_ratio"]["basis"]["n"] >= QS.MIN_SECTOR_SAMPLES
        assert 30 < m["debt_ratio"]["score"] < 70, m["debt_ratio"]
        assert 40 < m["roa"]["score"] < 80, "은행의 ROA 1% 는 업종 안에서 보통이다"
        시장만 = 점수표(QS.compute_quant_score({"debt_ratio": 1100.0}, 분포=분포, 시장="US"))["debt_ratio"]
        assert 시장만["basis"]["type"] == "market" and 시장만["score"] < 25

    def test_업종_표본이_모자라면_시장_전체로(self, 분포):
        m = 점수표(QS.compute_quant_score({"per": 20.0, "_sector": "작은업종"}, 분포=분포, 시장="US"))["per"]
        assert m["basis"]["type"] == "market" and m["basis"]["label"] == "미국 상장 주식"
        assert m["basis"]["n"] > 1000

    def test_표본이_모자란_분포는_안_쓴다(self):
        """옛 기준으로 지어 DB 에 남은 작은 분포 — 업종 표본이 모자라면 시장, 시장 표본이 모자라면 고정 기준"""
        q = [float(i) for i in range(1, 202)]
        d = {"label": "미국 상장 주식",
             "market": {"per": {"q": q, "n": QS.MIN_PERCENTILE_SAMPLES - 1},
                        "pbr": {"q": q, "n": QS.MIN_PERCENTILE_SAMPLES}},
             "sector": {"기술": {"pbr": {"q": q, "n": QS.MIN_SECTOR_SAMPLES - 1}}}}
        m = 점수표(QS.compute_quant_score({"per": 20.0, "pbr": 2.0, "_sector": "기술"}, 분포=d, 시장="US"))
        assert m["per"]["basis"] == {"type": "fixed"}
        assert m["pbr"]["basis"]["type"] == "market"

    def test_업종_비교는_가치_품질_부채만(self, 분포):
        m = 점수표(QS.compute_quant_score({"revenue_growth": 20.0, "mom_12_1": 15.0, "_sector": "기술"},
                                          분포=분포, 시장="US"))
        assert m["revenue_growth"]["basis"]["type"] == "market"
        assert m["mom_12_1"]["basis"]["type"] == "market"

    def test_표에_없는_지표와_분포가_없을_때는_고정_기준(self, 분포):
        m = 점수표(QS.compute_quant_score({"volatility": 30.0, "ma200_dev": 5.0, "per": 20.0},
                                          분포=분포, 시장="US"))
        assert m["volatility"]["basis"] == {"type": "fixed"} and m["ma200_dev"]["basis"] == {"type": "fixed"}
        없음 = 점수표(QS.compute_quant_score({"per": 20.0}, 분포={}, 시장="US"))["per"]
        assert 없음["basis"] == {"type": "fixed"} and 없음["score"] == pytest.approx((35 - 20) / 27 * 100, abs=0.1)

    def test_전_종목_점수와_한_종목_점수는_같은_규칙(self, 분포):
        """'상위 N%' 는 전 종목의 팩터 점수(한꺼번에 셈)와 견준다 — 한 종목을 매기는 셈과 갈리면 순위가 틀린다"""
        df = 가짜표()
        지표 = QP.표지표_틀(QP.우주("US", df))
        업종 = df["sector"].to_numpy(dtype=object)
        for defs in QS.METRIC_DEFS.values():
            for mkey, _l, direction, lo, hi, _u in defs:
                if mkey not in 지표.columns:
                    continue
                한꺼번 = QP.점수들(mkey, direction, lo, hi, 지표[mkey].to_numpy(dtype=float), 업종, 분포)
                for i in range(0, len(df), 97):
                    v = 지표[mkey].iloc[i]
                    하나, _ = QS.지표점수(mkey, direction, lo, hi, None if pd.isna(v) else float(v), 분포,
                                       업종[i], False)
                    if 하나 is None:
                        assert np.isnan(한꺼번[i])
                    else:
                        assert 한꺼번[i] == pytest.approx(하나, abs=0.051), (mkey, i, v)

    def test_표_한_줄과_표_전체의_지표가_같다(self):
        df = 가짜표(n=50)
        틀 = QP.표지표_틀(df)
        for s in df.index[:20]:
            하나 = QS.표지표({**df.loc[s].to_dict()})
            for k, v in 하나.items():
                assert 틀.loc[s, k] == pytest.approx(v, abs=0.006), (s, k)

    def test_우주에서_빼는_줄(self):
        df = 가짜표(n=20)
        df.loc["S00000", "_숨김"] = True
        df.loc["S00001", "market_cap"] = float("nan")
        df.loc["S00002", "name"] = "미래에셋스팩5호"
        assert len(QP.우주("US", df)) == 18, "숨긴 종류·시가총액 없는 줄을 넣었다"
        assert len(QP.우주("KR", df)) == 17, "국내 스팩을 넣었다"
        df["market"] = ["KR"] * 5 + ["ETF"] * 15
        # 앞의 둘(숨김·시가총액 없음)은 이미 빠지고, 국내 셋(2~4번)이 더 빠진다 — 스팩 이름은 국내 주식만 본다
        assert len(QP.우주("ETF", df)) == 15, "국내 ETF 를 미국 ETF 무리에 넣었다"


# ── ⑥ 순위와 등급 ─────────────────────────────────────────────

def 고른_우주(n: int = 1000) -> dict:
    """팩터 점수가 0~99.9 로 고르게 퍼진 무리 — 종목 i 는 다섯 팩터가 다 i/10"""
    점수 = [round(i / 10, 1) for i in range(n)]
    return {"v": 2, "built_at": time.time() + random.random(), "label": "미국 상장 주식", "n": n,
            "market": {}, "sector": {}, "factors": {f: list(점수) for f in QS.METRIC_DEFS}}


class Test순위와_등급:
    @pytest.mark.parametrize("점수, 등급", [(99.5, "S"), (85.0, "A"), (75.0, "B"), (60.0, "B"), (35.0, "C"),
                                          (10.0, "D"), (2.0, "F")])
    def test_시장_안_순위로(self, 점수, 등급):
        상위, _수 = QS.상위비율(고른_우주(), {f: 점수 for f in QS.METRIC_DEFS}, QS.DEFAULT_WEIGHTS, 3)
        assert 상위 == pytest.approx(100 - 점수, abs=0.2)
        assert QS.grade_for_rank(상위) == 등급

    def test_팩터를_몇_개_못_잰_종목은_견줄_무리에서_뺀다(self):
        """가치 하나만 잰 종목(그 하나가 100점)이 '상위' 를 차지하면 다 잰 종목의 순위가 밀린다"""
        d = 고른_우주()
        for f in ("quality", "momentum", "growth", "risk"):
            d["factors"][f] = d["factors"][f][:500] + [None] * 500
        d["factors"]["value"] = d["factors"]["value"][:500] + [100.0] * 500
        상위, _수 = QS.상위비율(d, {f: 49.9 for f in QS.METRIC_DEFS}, QS.DEFAULT_WEIGHTS, 3)
        assert 상위 == pytest.approx(0.1, abs=0.05), "가치 하나만 잰 500종목과 견줬다"

    def test_견준_수는_표의_줄_수가_아니라_실제로_견준_무리(self):
        """운영의 미국 표는 2,350줄인데 팩터를 셋 이상 잰 종목은 250곳이었다 — '2,350곳 중' 은 부풀린 말이다"""
        d = 고른_우주()
        for f in ("quality", "growth", "risk"):
            d["factors"][f] = d["factors"][f][:400] + [None] * 600
        결과 = QS.compute_quant_score({"per": 12.0, "pbr": 2.0, "roe": 20.0, "roa": 8.0, "mom_12_1": 10.0,
                                       "high_52w": -5.0, "revenue_growth": 10.0, "debt_ratio": 50.0}, 분포=d, 시장="US")
        assert 결과["universe"] == {"label": "미국 상장 주식", "n": 400}
        assert QS.상위비율(d, {f: 50.0 for f in QS.METRIC_DEFS}, QS.DEFAULT_WEIGHTS, 3)[1] == 400

    def test_무리의_누구보다_낮아도_100_을_안_넘는다(self):
        """운영에서 '상위 100.2' 가 나왔다 — 견준 무리의 모든 종목보다 낮으면 (n + 0.5)/n 이었다.
        무리가 작을수록 크게 넘는다(200곳이면 100.25)"""
        상위, 수 = QS.상위비율(고른_우주(200), {f: -1.0 for f in QS.METRIC_DEFS}, QS.DEFAULT_WEIGHTS, 3)
        assert 상위 == 100.0 and 수 == 200
        assert QS.grade_for_rank(상위) == "F"

    def test_무리가_모자라면_순위_없이_견준_수만(self):
        assert QS.상위비율(고른_우주(QS.MIN_PERCENTILE_SAMPLES - 1), {f: 50.0 for f in QS.METRIC_DEFS},
                           QS.DEFAULT_WEIGHTS, 3) == (None, QS.MIN_PERCENTILE_SAMPLES - 1)

    def test_등급을_안_매기면_무리도_안_싣는다(self):
        """'국내 상장 주식 2,811곳 중' 은 순위가 있을 때만 맞는 말이다 — 지표가 적어 등급을 미루면 무리도 없다"""
        결과 = QS.compute_quant_score({"per": 12.0}, 분포=고른_우주(), 시장="US")
        assert 결과["grade_note"] and 결과["rank_pct"] is None
        assert 결과["universe"] is None

    def test_같은_가중치로_견준다(self):
        """모멘텀만 100 이면 무리도 모멘텀으로만 줄 세운다 — 다른 팩터가 0 인 종목이 '상위' 가 된다"""
        d = 고른_우주()
        d["factors"]["value"] = [0.0] * 1000
        가중 = {"value": 0, "quality": 0, "momentum": 100, "growth": 0, "risk": 0}
        상위, _수 = QS.상위비율(d, {"value": 0.0, "momentum": 90.0}, 가중, 1)
        assert 상위 == pytest.approx(10, abs=0.2)

    def test_결과에_상위_비율과_무리를_싣는다(self, 분포):
        m = {"per": 12.0, "pbr": 1.5, "roe": 25.0, "roa": 12.0, "op_margin": 30.0, "net_margin": 20.0,
             "revenue_growth": 30.0, "mom_12_1": 40.0, "high_52w": -2.0, "debt_ratio": 40.0, "_sector": "기술"}
        결과 = QS.compute_quant_score(m, 분포=분포, 시장="US")
        assert 결과["rank_pct"] is not None and 결과["rank_pct"] < 20
        assert 결과["grade"] == QS.grade_for_rank(결과["rank_pct"])
        assert 결과["universe"] == {"label": "미국 상장 주식", "n": 2400}

    def test_분포가_없으면_점수_구간으로(self):
        결과 = QS.compute_quant_score({"per": 5.0, "pbr": 0.5, "forward_per": 6.0, "roe": 30.0, "roa": 15.0,
                                       "mom_12_1": 50.0, "high_52w": -1.0, "revenue_growth": 40.0,
                                       "debt_ratio": 40.0}, 분포={}, 시장="US")
        assert 결과["rank_pct"] is None and 결과["universe"] is None
        assert 결과["grade"] == QS.grade_for_score(결과["total_score"])


# ── ⑦ 데이터 충분도 ────────────────────────────────────────────

class Test데이터가_적으면:
    def test_팩터_셋이_안_되면_등급을_안_매긴다(self, 분포):
        결과 = QS.compute_quant_score({"per": 12.0, "mom_12_1": 10.0}, 분포=분포, 시장="US")
        assert 결과["total_score"] is not None and 결과["grade"] is None and 결과["rank_pct"] is None
        assert "적어" in 결과["grade_note"]
        assert 결과["coverage"] == {"used": 2, "total": 20}

    def test_지표가_열에_넷이_안_되면_등급을_안_매긴다(self, 분포):
        결과 = QS.compute_quant_score({"per": 12.0, "roe": 10.0, "mom_12_1": 10.0, "revenue_growth": 5.0,
                                       "debt_ratio": 50.0}, 분포=분포, 시장="US")
        assert 결과["coverage"]["used"] == 5 and 결과["grade"] is None

    def test_팩터마다_몇_개로_냈나(self, 분포):
        f = {x["key"]: x for x in QS.compute_quant_score({"per": 12.0, "pbr": 2.0}, 분포=분포)["factors"]}
        assert (f["value"]["used"], f["value"]["total"]) == (2, 5)
        assert (f["quality"]["used"], f["quality"]["score"]) == (0, None)

    def test_ETF_는_모멘텀_안정성만_본다(self):
        결과 = QS.compute_quant_score({"mom_12_1": 20.0, "mom_6_1": 10.0, "high_52w": -5.0, "ma200_dev": 4.0,
                                       "volatility": 18.0}, 분포={}, 시장="ETF")
        assert 결과["grade"] is not None and 결과["coverage"] == {"used": 5, "total": 6}

    def test_사용자가_꺼_둔_팩터는_안_센다(self, 분포):
        가중 = {"value": 50, "quality": 50, "momentum": 0, "growth": 0, "risk": 0}
        결과 = QS.compute_quant_score({"per": 12.0, "pbr": 2.0, "roe": 20.0, "roa": 8.0}, weights=가중,
                                      분포=분포, 시장="US")
        assert 결과["grade"] is not None and 결과["coverage"] == {"used": 4, "total": 9}


# ── ⑧ 모멘텀 · ⑨ 성장 ──────────────────────────────────────────

class Test모멘텀은_최근_한_달을_뺀다:
    def test_12_1_과_6_1(self):
        """마지막 한 달에 50% 뛰어도 12-1·6-1 에는 안 들어간다(단기 반전)"""
        종가 = [100.0 * (1.001 ** i) for i in range(280)]
        뛴것 = 종가[:-21] + [종가[-22] * 1.5] * 21
        r = QS.compute_momentum_volatility(뛴것)
        assert r["mom_12_1"] == pytest.approx((종가[-22] / 종가[-253] - 1) * 100, abs=0.01)
        assert r["mom_6_1"] == pytest.approx((종가[-22] / 종가[-127] - 1) * 100, abs=0.01)
        assert r["high_52w"] == 0.0 and r["ma200_dev"] > 0 and r["volatility"] > 0
        assert not any(k in r for k in ("mom_1m", "mom_3m", "mom_12m", "ma60_dev"))

    def test_짧으면_있는_만큼(self):
        r = QS.compute_momentum_volatility([100.0 + i for i in range(150)])
        assert "mom_12_1" not in r and "ma200_dev" not in r
        assert "mom_6_1" in r and "high_52w" in r

    def test_표의_1년_1개월_수익률로_12_1(self):
        assert QS.표지표({"return_1y": 50.0, "return_1m": 10.0})["mom_12_1"] == pytest.approx(36.36, abs=0.01)
        assert "mom_12_1" not in QS.표지표({"return_1y": 50.0})


class Test성장은_3년_연평균도:
    def test_재무제표_네_해로(self, monkeypatch):
        해마다 = [{"revenue": 100.0, "eps": 1.0}, {"revenue": 110.0, "eps": 1.2},
                  {"revenue": 121.0, "eps": 1.44}, {"revenue": 133.1, "eps": 1.728}]
        m = Test자본잠식._모으기(self, monkeypatch, {"per": 10.0}, 해마다)
        assert m["revenue_cagr_3y"] == pytest.approx(10.0, abs=0.01)
        assert m["eps_cagr_3y"] == pytest.approx(20.0, abs=0.01)
        assert m["revenue_growth"] == pytest.approx(10.0, abs=0.01)

    @pytest.mark.parametrize("처음, 끝", [(-1.0, 2.0), (1.0, -2.0)])
    def test_적자가_끼면_연평균이_없고_다른_지표는_그대로(self, monkeypatch, 처음, 끝):
        """음수의 세제곱근은 복소수다 — 그걸 셈하다 터지면 그 뒤의 부채비율·마진까지 통째로 비었다"""
        해마다 = [{"revenue": 100.0, "eps": 처음}, {"revenue": 110.0, "eps": 0.5},
                  {"revenue": 121.0, "eps": 1.0},
                  {"revenue": 133.1, "eps": 끝, "total_liabilities": 80.0, "total_equity": 100.0, "op_margin": 9.0}]
        m = Test자본잠식._모으기(self, monkeypatch, {"per": 10.0}, 해마다)
        assert "eps_cagr_3y" not in m and m["revenue_cagr_3y"] == pytest.approx(10.0, abs=0.01)
        assert m["debt_ratio"] == 80.0 and m["op_margin"] == 9.0


# ── 짓는 때 ───────────────────────────────────────────────────

@pytest.fixture
def 빈_분포():
    from app.core.cache import cache
    from app.db.database import SessionLocal, Base, engine
    from app.models.stock import QuantPercentileCache
    Base.metadata.create_all(engine)

    def 비우기():
        cache.delete(QP._ck("US"))
        db = SessionLocal()
        db.query(QuantPercentileCache).filter(QuantPercentileCache.market == "US").delete()
        db.commit(); db.close()
    비우기()
    S.비우기()
    yield
    비우기()
    S.비우기()


class Test짓는_때:
    def test_표가_없거나_덜_찼으면_안_짓는다(self, 빈_분포, monkeypatch):
        monkeypatch.setattr(QP, "최소표", {"US": 1000})
        assert QP.새로짓기("US") is False
        S._표["US"] = 스크리닝표(가짜표(n=1200), 기초수=0)          # 기초 줄 없이 지은 반쪽
        assert QP.새로짓기("US") is False
        S._표["US"] = 스크리닝표(가짜표(n=500), 기초수=500)          # 최소보다 적다
        assert QP.새로짓기("US") is False
        assert QP.분포("US") == {}

    def test_다_찼으면_짓고_줄면_앞_것을_쓴다(self, 빈_분포, monkeypatch):
        from app.core.cache import cache
        monkeypatch.setattr(QP, "최소표", {"US": 1000})
        monkeypatch.setattr(QP, "_뒤에서_짓기", lambda 시장: None)
        S._표["US"] = 스크리닝표(가짜표(n=2000), 기초수=2000)
        assert QP.새로짓기("US") is True
        assert QP.분포("US")["n"] == 2000
        cache.delete(QP._ck("US"))
        assert QP.분포("US")["n"] == 2000, "DB 에 안 남겼다(서버가 다시 뜨면 잃는다)"
        # 서버가 다시 떠 표가 몇백 줄로 시작했다 — 반쪽으로 덮지 않는다
        S._표["US"] = 스크리닝표(가짜표(n=1500), 기초수=1500)
        assert QP.새로짓기("US") is False
        assert QP.분포("US")["n"] == 2000

    def test_옛_꼴은_안_쓴다(self, 빈_분포):
        QP._db_set("US", {"market": {"per": [1.0, 2.0, 3.0]}, "sector": {}})
        assert QP.분포("US") == {}

    def test_묵었으면_뒤에서_새로(self, 빈_분포, monkeypatch):
        from app.core.cache import cache
        부름 = []
        monkeypatch.setattr(QP, "_뒤에서_짓기", lambda 시장: 부름.append(시장))
        cache.set(QP._ck("US"), {"v": 2, "built_at": time.time() - QP.새로짓는주기 - 5, "n": 5}, 60)
        assert QP.분포("US")["n"] == 5 and 부름 == ["US"]
        cache.set(QP._ck("US"), {"v": 2, "built_at": time.time(), "n": 5}, 60)
        부름.clear()
        QP.분포("US")
        assert 부름 == []


# ── 저장해 둔 고름 · 라우트 ─────────────────────────────────────

class Test라우트:
    def test_옛_지표_키는_새_키로(self):
        from app.api.routes.stocks.quant import _clean_enabled_metrics
        assert _clean_enabled_metrics({"momentum": ["mom_12m", "mom_1m", "ma200_dev", "mom_6m", "mom_12m"]}) == \
            {"momentum": ["mom_12_1", "ma200_dev", "mom_6_1"]}
        assert _clean_enabled_metrics({"momentum": ["mom_1m", "mom_3m"]}) == {}, "없어진 것만이면 전체 지표"

    def test_종목_퀀트_점수가_순위_기준_충분도를_낸다(self, 분포, monkeypatch):
        from fastapi.testclient import TestClient
        from app.main import app
        from app.core.cache import cache
        from app.api.routes.stocks import _공용 as C

        async def 모으기(symbol, market, fetch_ohlcv=True):
            return {"_v": 2, "_sector": "기술", "per": 12.0, "pbr": 1.5, "roe": 25.0, "roa": 10.0,
                    "op_margin": 25.0, "net_margin": 18.0, "revenue_growth": 20.0, "revenue_cagr_3y": 15.0,
                    "mom_12_1": 30.0, "mom_6_1": 10.0, "high_52w": -3.0, "ma200_dev": 8.0,
                    "debt_ratio": 60.0, "volatility": 25.0}
        monkeypatch.setattr(QS, "collect_quant_metrics", 모으기)
        cache.set(QP._ck("US"), 분포, 600)
        C.limiter._storage.reset()
        try:
            r = TestClient(app).get("/api/v1/stocks/US/QZY/quant-score")
        finally:
            cache.delete(QP._ck("US"))
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["rank_pct"] is not None and d["grade"] == QS.grade_for_rank(d["rank_pct"])
        assert d["universe"]["n"] == 2400 and d["coverage"] == {"used": 14, "total": 20}
        per = next(m for f in d["factors"] for m in f["metrics"] if m["key"] == "per")
        assert per["basis"]["type"] == "sector" and per["basis"]["label"] == "기술"
