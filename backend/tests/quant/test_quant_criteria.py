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
import random
import time

import numpy as np
import pandas as pd
import pytest

from app.services.quant import quant_percentile_service as QP
from app.services.quant import quant_score as QS
from app.services.screening import service as S
from app.services.screening.table.table import 스크리닝표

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
    # PSR·6개월 수익률·200일선·변동성 — 따로 뽑는다(위 칸들의 값이 예전과 같게)
    rng2 = random.Random(씨 + 1)
    df["ps_ratio"] = [rng2.uniform(0.2, 20) for _ in range(n)]
    df["return_6m"] = [rng2.uniform(-40, 80) for _ in range(n)]
    df["ma200_dev"] = [rng2.uniform(-30, 40) for _ in range(n)]
    df["volatility"] = [rng2.uniform(10, 90) for _ in range(n)]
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
        from app.services.market.yf_service.screening_scan import yf_service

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

    def test_표의_PBR_이_음수면_자본잠식(self, monkeypatch):
        """투자지표는 표의 음수 PBR 을 빈칸으로 만들어 준다 — 그것만 보면 자본잠식인 줄 모르고 뒤집힌 ROE 를 썼다"""
        m = self._모으기(monkeypatch, {"per": 15.0, "roe": 80.0}, [{"revenue": 100}], 줄={"pbr": -4.0, "sector": "기술"})
        assert m["_자본잠식"] is True and "roe" not in m

    def test_표가_자본잠식이라고_가려_두면_PBR_이_비었어도_자본잠식(self, monkeypatch):
        """SEC·DART 로 낸 PBR 은 자본이 양수일 때만 있다 — 맥도날드의 표에는 PBR 이 빈칸이다"""
        m = self._모으기(monkeypatch, {"per": 15.0, "roe": 95.0}, [{"revenue": 100}], 줄={"_자본잠식": 1.0, "sector": "경기소비재"})
        assert m["_자본잠식"] is True and "roe" not in m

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
        assert {"per", "pbr", "psr", "roe", "debt_ratio", "mom_12_1"} <= set(분포["scores"]) and "factors" not in 분포
        assert len(QS.점수_풀기(분포["scores"]["per"])) == 2400

    def test_은행의_ROA_는_금융_업종_안에서(self, 분포):
        """시장 전체와 견주면 은행은 늘 바닥이었다 — ROA 1% 는 은행에선 보통이다"""
        m = 점수표(QS.compute_quant_score({"roa": 1.2, "_sector": "금융"}, 분포=분포, 시장="US"))
        assert m["roa"]["basis"]["type"] == "sector" and m["roa"]["basis"]["label"] == "금융"
        assert 40 < m["roa"]["score"] < 80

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

    def test_시세_지표도_전_종목_백분위로(self, 분포):
        """6-1 모멘텀·200일선·변동성은 예전엔 한 종목만 2년 시세로 내고 전 종목 자료가 없어 고정 기준이었다 —
        순위를 낼 때 내 종목만 지표가 더 많았다. 이제 표(1년 시세)에 있다"""
        m = 점수표(QS.compute_quant_score({"volatility": 30.0, "ma200_dev": 5.0, "mom_6_1": 10.0}, 분포=분포, 시장="US"))
        for k in ("volatility", "ma200_dev", "mom_6_1"):
            assert m[k]["basis"]["type"] == "market", k
        # 가짜표의 변동성은 10~90 고르게 — 30% 는 낮은 편이라 점수가 높다(작을수록 좋다)
        assert m["volatility"]["score"] == pytest.approx(75, abs=4)

    def test_분포가_없을_때는_고정_기준(self):
        없음 = 점수표(QS.compute_quant_score({"per": 20.0}, 분포={}, 시장="US"))["per"]
        assert 없음["basis"] == {"type": "fixed"} and 없음["score"] == pytest.approx((35 - 20) / 27 * 100, abs=0.1)

    def test_전_종목_점수와_한_종목_점수는_같은_규칙(self, 분포):
        """'상위 N%' 는 전 종목의 지표 점수(한꺼번에 셈)와 견준다 — 한 종목을 매기는 셈과 갈리면 순위가 틀린다.
        금융업 부채비율·자본잠식(야후는 음수 PBR 로 준다) 규칙까지 같아야 한다"""
        df = 가짜표()
        df.loc[df.index[::50], "pbr"] = -2.0
        줄들 = QP.우주("US", df)
        업종 = 줄들["sector"].to_numpy(dtype=object)
        날것 = QP.표지표_틀(줄들)
        잠식 = QP.자본잠식들(날것)
        한꺼번 = QP.지표별_점수(QP.규칙대로(날것, 업종, 잠식), 업종, 잠식, 분포)
        assert int(잠식.sum()) == 48
        고를줄 = sorted(set(range(0, len(줄들), 97)) | set(np.flatnonzero(잠식)[:6].tolist())
                     | set(np.flatnonzero(업종 == "금융")[:6].tolist()))
        본것 = 0
        for defs in QS.METRIC_DEFS.values():
            for mkey, _l, direction, lo, hi, _u in defs:
                if mkey not in 날것.columns:
                    continue
                for i in 고를줄:
                    v = 날것[mkey].iloc[i]
                    하나, _ = QS.지표점수(mkey, direction, lo, hi, None if pd.isna(v) else float(v), 분포,
                                       업종[i], bool(잠식[i]))
                    본것 += 1
                    if 하나 is None:
                        assert np.isnan(한꺼번[mkey][i]), (mkey, i)
                    else:
                        assert 한꺼번[mkey][i] == pytest.approx(하나, abs=0.051), (mkey, i, v)
        assert 본것 > 400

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
        # ETF 는 시가총액(순자산)이 아니라 시세로 거른다 — 숨긴 것(0번)과 국내 다섯(0~4번)이 빠진다
        assert len(QP.우주("ETF", df)) == 15, "국내 ETF 를 미국 ETF 무리에 넣었다"
        df["price"] = 10.0
        df.loc["S00005", "price"] = float("nan")
        assert len(QP.우주("ETF", df)) == 14, "시세가 없는 ETF 를 넣었다"

    def test_ETF_는_순자산을_몰라도_무리에_든다(self):
        """운영: 순자산(시가총액 칸)은 종목별 야후 줄이 있는 주요 ETF 80곳 남짓만 안다 — 시가총액으로 거르면 무리가
        최소(100)를 못 넘어 SPY·QQQ 의 순위가 영영 안 났다"""
        df = 가짜표(n=300)
        df["market"] = "ETF"
        df["price"] = 50.0
        df["market_cap"] = [1e9 if i < 80 else float("nan") for i in range(300)]
        assert len(QP.우주("ETF", df)) == 300
        assert len(QP.우주("US", df)) == 80, "주식은 그대로 시가총액이 있어야 한다"


# ── ⑥ 순위와 등급 ─────────────────────────────────────────────

def 고른_우주(n: int = 1000, 팩터들: dict | None = None, 지표들: dict | None = None) -> dict:
    """지표 점수가 0~99.9 로 고르게 퍼진 무리 — 종목 i 는 모든 지표가 i/10.
    팩터들 — {팩터: 종목마다 점수(None 은 없음)} 로 그 팩터의 지표를 다 바꾼다. 지표들 — {지표: …} 로 그 지표만"""
    기본 = [round(i / 10, 1) for i in range(n)]
    점수 = {}
    for f, defs in QS.METRIC_DEFS.items():
        for (k, *_r) in defs:
            값 = (지표들 or {}).get(k, (팩터들 or {}).get(f, 기본))
            점수[k] = QS.점수_싸기(np.array([np.nan if v is None else v for v in 값], dtype=float))
    return {"v": QP.분포판, "built_at": time.time() + random.random(), "label": "미국 상장 주식", "n": n,
            "market": {}, "sector": {}, "scores": 점수}


def 옛_우주(n: int = 1000) -> dict:
    """판 2 — 팩터 점수만 담았다. 새 판을 지을 때까지는 이것으로 견준다"""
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
        기본 = [round(i / 10, 1) for i in range(1000)]
        d = 고른_우주(팩터들={**{f: 기본[:500] + [None] * 500 for f in ("quality", "momentum", "growth", "risk")},
                            "value": 기본[:500] + [100.0] * 500})
        상위, _수 = QS.상위비율(d, {f: 49.9 for f in QS.METRIC_DEFS}, QS.DEFAULT_WEIGHTS, 3)
        assert 상위 == pytest.approx(0.1, abs=0.05), "가치 하나만 잰 500종목과 견줬다"

    def test_견준_수는_표의_줄_수가_아니라_실제로_견준_무리(self):
        """운영의 미국 표는 2,350줄인데 팩터를 셋 이상 잰 종목은 250곳이었다 — '2,350곳 중' 은 부풀린 말이다"""
        기본 = [round(i / 10, 1) for i in range(1000)]
        d = 고른_우주(팩터들={f: 기본[:400] + [None] * 600 for f in ("quality", "growth", "risk")})
        결과 = QS.compute_quant_score({"per": 12.0, "pbr": 2.0, "psr": 2.0, "roe": 20.0, "roa": 8.0, "mom_12_1": 10.0,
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
        d = 고른_우주(팩터들={"value": [0.0] * 1000})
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
        assert 결과["coverage"] == {"used": 2, "total": 21}

    def test_지표가_열에_넷이_안_되면_등급을_안_매긴다(self, 분포):
        결과 = QS.compute_quant_score({"per": 12.0, "roe": 10.0, "mom_12_1": 10.0, "revenue_growth": 5.0,
                                       "debt_ratio": 50.0}, 분포=분포, 시장="US")
        assert 결과["coverage"]["used"] == 5 and 결과["grade"] is None

    def test_팩터마다_몇_개로_냈나(self, 분포):
        f = {x["key"]: x for x in QS.compute_quant_score({"per": 12.0, "pbr": 2.0}, 분포=분포)["factors"]}
        assert (f["value"]["used"], f["value"]["total"]) == (2, 6)
        assert (f["quality"]["used"], f["quality"]["score"]) == (0, None)

    def test_ETF_는_모멘텀_안정성만_본다(self):
        결과 = QS.compute_quant_score({"mom_12_1": 20.0, "mom_6_1": 10.0, "high_52w": -5.0, "ma200_dev": 4.0,
                                       "volatility": 18.0}, 분포={}, 시장="ETF")
        assert 결과["grade"] is not None and 결과["coverage"] == {"used": 5, "total": 6}

    def test_사용자가_꺼_둔_팩터는_안_센다(self, 분포):
        가중 = {"value": 50, "quality": 50, "momentum": 0, "growth": 0, "risk": 0}
        결과 = QS.compute_quant_score({"per": 12.0, "pbr": 2.0, "roe": 20.0, "roa": 8.0}, weights=가중,
                                      분포=분포, 시장="US")
        assert 결과["grade"] is not None and 결과["coverage"] == {"used": 4, "total": 10}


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
    import app.models.user  # noqa: F401 — 관심종목 표가 회원 표를 가리킨다(이 파일만 돌려도 되게)
    from app.core.cache import cache
    from app.db.database import Base, SessionLocal, engine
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

    def test_한_시간이면_새로_짓는다(self):
        """배포 뒤 다시 받는 1년 시세(국내 1년 수익률·변동성 …)가 표에 차도, 6시간마다 지으면 분포에는 반나절 가까이
        안 들어갔다(운영 확인) — 짓는 데는 몇십 ms 다"""
        assert QP.새로짓는주기 <= 3600

    def test_묵었으면_뒤에서_새로(self, 빈_분포, monkeypatch):
        from app.core.cache import cache
        부름 = []
        monkeypatch.setattr(QP, "_뒤에서_짓기", lambda 시장: 부름.append(시장))
        cache.set(QP._ck("US"), {"v": QP.분포판, "built_at": time.time() - QP.새로짓는주기 - 5, "n": 5}, 60)
        assert QP.분포("US")["n"] == 5 and 부름 == ["US"]
        cache.set(QP._ck("US"), {"v": QP.분포판, "built_at": time.time(), "n": 5}, 60)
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

        from app.api.routes.stocks import _common as C
        from app.core.cache import cache
        from app.main import app

        async def 모으기(symbol, market, fetch_ohlcv=True):
            return {"_v": QS.지표판, "_sector": "기술", "per": 12.0, "pbr": 1.5, "roe": 25.0, "roa": 10.0,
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
        assert d["universe"]["n"] == 2400 and d["coverage"] == {"used": 14, "total": 21}
        per = next(m for f in d["factors"] for m in f["metrics"] if m["key"] == "per")
        assert per["basis"]["type"] == "sector" and per["basis"]["label"] == "기술"


# ══ 2차 점검 — 사용자: "퀀트점수를 산출하는 기준에 부족한 건 없는지 개선할 건 없는지 찾아보고 개선해줘" ══════
#  ⑩ 순위의 무리가 내 종목과 다른 지표로 매겨졌다(고른 지표·시세 지표) → 지표마다 전 종목 점수를 담아 같은 지표로
#  ⑪ 은행·보험의 부채비율 → 금융업은 안 본다  ⑫ 적자 회사의 가치가 PBR 하나뿐 → PSR
#  ⑬ 국내 1년 수익률이 거의 비었다(1년 거래일 244 < 245)  ⑭ 6-1·200일선·변동성이 고정 기준 → 표에서 백분위로
#  ⑮ 배포 직후 반쪽 지표가 좋은 값을 덮었다  ⑯ ETF 는 순위가 없었다  ⑰ SEC 가 막아도 까닭을 몰랐다

class Test전_종목_점수를_지표마다:
    def test_싸고_풀면_0_1점까지_같고_없는_것은_없다(self):
        원래 = np.array([0.0, 12.34, 99.96, 100.0, np.nan, 55.55, -3.0, 140.0])
        풀린 = QS.점수_풀기(QS.점수_싸기(원래))
        assert np.isnan(풀린[4])
        assert list(풀린[[0, 1, 2, 3, 5, 6, 7]]) == [0.0, 12.3, 100.0, 100.0, 55.6, 0.0, 100.0]

    def test_사용자가_고른_지표로_무리도_견준다(self):
        """가치는 PER 만 쓰기로 했으면 무리의 가치도 PER 로만 — 예전엔 무리는 모든 지표의 평균이라 퍼짐이 달라
        내 종목(한 지표)의 순위가 끝으로 쏠렸다"""
        d = 고른_우주(지표들={k: [50.0] * 1000 for k in ("forward_per", "pbr", "psr", "ev_ebitda", "peg")})
        가중 = {"value": 100, "quality": 0, "momentum": 0, "growth": 0, "risk": 0}
        assert QS.상위비율(d, {"value": 90.0}, 가중, 1, {"value": ["per"]})[0] == pytest.approx(10, abs=0.2)
        assert QS.상위비율(d, {"value": 90.0}, 가중, 1)[0] == pytest.approx(0.1, abs=0.05), \
            "여섯 지표의 평균(42~58)과 견주면 맨 위다"

    def test_고른_지표가_종합_점수의_순위까지_간다(self):
        d = 고른_우주(지표들={k: [50.0] * 1000 for k in ("forward_per", "pbr", "psr", "ev_ebitda", "peg")})
        가중 = {"value": 100, "quality": 0, "momentum": 0, "growth": 0, "risk": 0}
        고름 = QS.compute_quant_score({"per": 12.0}, weights=가중, 분포=d, enabled_metrics={"value": ["per"]}, 시장="US")
        # PER 12 는 고정 기준으로 (35-12)/27 → 85.2점 — PER 로만 줄 세운 무리에서 상위 14.8%
        assert 고름["total_score"] == pytest.approx(85.2, abs=0.1)
        assert 고름["rank_pct"] == pytest.approx(14.8, abs=0.2) and 고름["grade"] == "A"

    def test_옛_판_분포는_팩터_점수로_견준다(self):
        상위, 수 = QS.상위비율(옛_우주(), {f: 85.0 for f in QS.METRIC_DEFS}, QS.DEFAULT_WEIGHTS, 3)
        assert 상위 == pytest.approx(15, abs=0.2) and 수 == 1000

    def test_옛_판은_쓰면서_새로_짓게_맡긴다(self, 빈_분포, monkeypatch):
        """서버가 막 떠 표가 덜 찼으면 새 판을 못 짓는다 — 그동안 순위가 통째로 비지 않게 옛것으로 견준다"""
        부름 = []
        monkeypatch.setattr(QP, "_뒤에서_짓기", lambda 시장: 부름.append(시장))
        QP._db_set("US", 옛_우주())
        d = QP.분포("US")
        assert d["v"] == 2 and "factors" in d and 부름 == ["US"]

    def test_한_종목도_값이_없는_지표는_안_담는다(self):
        df = 가짜표(n=300)
        df["forward_per"] = np.nan
        assert "forward_per" not in QP.표에서_분포("US", df)["scores"]


class Test금융업은_부채비율을_안_본다:
    @pytest.mark.parametrize("업종, 맞나", [("금융", True), ("금융서비스", True), ("기타금융", True),
                                          ("Financial Services", True), ("Finance", True), ("기술", False),
                                          (None, False), ("", False)])
    def test_금융업_가리기(self, 업종, 맞나):
        assert QS.금융업인가(업종) is 맞나

    def test_한_종목(self, 분포):
        m = 점수표(QS.compute_quant_score({"debt_ratio": 1100.0, "roa": 1.2, "_sector": "금융"}, 분포=분포, 시장="US"))
        assert m["debt_ratio"]["score"] is None and m["debt_ratio"]["basis"]["type"] == "excluded"
        assert "금융업" in m["debt_ratio"]["basis"]["label"] and m["debt_ratio"]["value"] == 1100.0
        assert m["roa"]["score"] is not None
        남 = 점수표(QS.compute_quant_score({"debt_ratio": 150.0, "_sector": "기술"}, 분포=분포, 시장="US"))
        assert 남["debt_ratio"]["basis"]["type"] == "sector"

    def test_자본잠식이어도_금융업이면_부채비율은_뺀다(self, 분포):
        m = 점수표(QS.compute_quant_score({"_자본잠식": True, "_sector": "금융", "pbr": -1.0}, 분포=분포, 시장="US"))
        assert m["debt_ratio"]["basis"]["type"] == "excluded" and m["pbr"]["score"] == 0.0

    def test_분포에서도_뺀다(self, 분포):
        """은행의 부채비율(800~1,500%)이 시장 분포에 섞이면 다른 업종의 150% 가 '빚이 적은 편' 이 된다"""
        df = 가짜표()
        assert 분포["market"]["debt_ratio"]["q"][-1] < 800
        assert "debt_ratio" not in 분포["sector"]["금융"] and "roa" in 분포["sector"]["금융"]
        assert 분포["market"]["debt_ratio"]["n"] == int((df["sector"] != "금융").sum())
        은행 = np.flatnonzero(df["sector"].to_numpy() == "금융")
        assert np.isnan(QS.점수_풀기(분포["scores"]["debt_ratio"])[은행]).all()


class Test자본잠식은_무리에서도_같은_규칙:
    def test_ROE_는_분포에서_빼고_PBR_부채는_최저점(self):
        df = 가짜표()
        잠식 = df.index[:30]
        df.loc[잠식, "pbr"] = -3.0
        df.loc[잠식, "roe"] = 900.0          # 마이너스 자본으로 나눈 '높은' ROE
        d = QP.표에서_분포("US", df)
        assert d["market"]["roe"]["q"][-1] < 900, "부호가 뒤집힌 ROE 가 분포에 들었다"
        점수 = {k: QS.점수_풀기(v) for k, v in d["scores"].items()}
        i = [df.index.get_loc(s) for s in 잠식]
        assert np.isnan(점수["roe"][i]).all() and (점수["pbr"][i] == 0).all()
        은행아닌 = [j for j in i if df["sector"].iloc[j] != "금융"]
        assert 은행아닌 and (점수["debt_ratio"][은행아닌] == 0).all()

    def test_PBR_이_비었어도_표가_가려_둔_곳은_최저점(self):
        df = 가짜표()
        잠식 = df.index[:30]
        df.loc[잠식, ["pbr", "roe", "debt_ratio"]] = np.nan
        df["_자본잠식"] = pd.Series(1.0, index=잠식).reindex(df.index)
        점수 = QS.점수_풀기(QP.표에서_분포("US", df)["scores"]["pbr"])
        assert (점수[[df.index.get_loc(s) for s in 잠식]] == 0).all() and np.nanmax(점수) > 50


class TestPSR:
    def test_가치에_PSR_업종_안에서(self, 분포):
        assert "psr" in QS.FACTOR_METRIC_KEYS["value"] and "psr" in QS.SECTOR_RELATIVE_METRICS
        m = 점수표(QS.compute_quant_score({"psr": 2.0, "_sector": "기술"}, 분포=분포, 시장="US"))["psr"]
        assert m["basis"]["type"] == "sector" and 80 < m["score"] < 100      # 가짜표의 PSR 0.2~20 — 2배는 싼 편
        assert QS.표지표({"ps_ratio": 3.5})["psr"] == 3.5

    def test_적자라_PER_이_뜻을_잃어도_가치가_PSR_로_난다(self, 분포):
        결과 = QS.compute_quant_score({"per": -12.0, "psr": 1.0, "_sector": "기술"}, 분포=분포, 시장="US")
        가치 = next(f for f in 결과["factors"] if f["key"] == "value")
        assert 가치["used"] == 2 and 가치["score"] > 40

    def test_펀더멘털의_PSR_도_모은다(self, monkeypatch):
        m = Test자본잠식._모으기(self, monkeypatch, {"per": 10.0, "psr": 2.5}, [{"revenue": 100}])
        assert m["psr"] == 2.5 and m["_v"] == QS.지표판 == 2


class Test시세_지표는_표에서:
    def test_표_한_줄로_6_1_200일선_변동성(self):
        m = QS.표지표({"return_6m": 32.0, "return_1m": 10.0, "ma200_dev": -4.5, "volatility": 33.3})
        assert m["mom_6_1"] == pytest.approx(20.0, abs=0.01) and m["ma200_dev"] == -4.5 and m["volatility"] == 33.3
        assert "mom_6_1" not in QS.표지표({"return_6m": 32.0})
        틀 = QP.표지표_틀(pd.DataFrame([{"return_6m": 32.0, "return_1m": 10.0}], index=["A"]))
        assert 틀.loc["A", "mom_6_1"] == pytest.approx(20.0, abs=0.01)

    def test_한_종목도_표의_값을_먼저(self, monkeypatch):
        줄 = {"return_6m": 32.0, "return_1m": 10.0, "ma200_dev": -4.5, "volatility": 33.3, "sector": "기술"}
        m = Test자본잠식._모으기(self, monkeypatch, {"per": 10.0}, [{"revenue": 100}], 줄=줄)
        assert (m["mom_6_1"], m["ma200_dev"], m["volatility"]) == (20.0, -4.5, 33.3), "2년 시세 값이 표를 이겼다"

    def test_국내_1년_거래일_244일이면_1년_수익률이_난다(self):
        """국내 증시는 휴장일이 많아 1년 거래일이 244일 안팎이다 — 예전엔 245 를 넘어야 해서 국내 주식은 거의 다
        1년 수익률이 비었고, 12-1 모멘텀을 주요 종목 281곳끼리만 견줬다"""
        from app.services.screening import sources
        종가 = [100.0 + i for i in range(244)]
        assert sources.시세흐름_지표(종가)["return_1y"] == round((343 / 100 - 1) * 100, 2)
        assert "return_1y" not in sources.시세흐름_지표(종가[:sources.일년_최소거래일 - 1]), "상장 1년이 안 된 종목"
        assert "return_1y" in sources.시세흐름_지표(종가[:sources.일년_최소거래일])

    def test_1년_시세_줄의_200일선_변동성은_한_종목의_셈과_같다(self):
        from app.services.screening import sources
        종가 = [100.0 * (1.001 ** i) * (1.02 if i % 7 == 0 else 1.0) for i in range(250)]
        r = sources.시세흐름_지표(종가)
        한종목 = QS.compute_momentum_volatility(종가)
        assert r["ma200_dev"] == 한종목["ma200_dev"] and r["volatility"] == 한종목["volatility"]
        assert r["return_6m"] == round((종가[-1] / 종가[-127] - 1) * 100, 2)
        assert QS.표지표(r)["mom_6_1"] == pytest.approx(한종목["mom_6_1"], abs=0.02), "표로 낸 6-1 이 한 종목과 다르다"
        짧은 = sources.시세흐름_지표(종가[:150])
        assert "ma200_dev" not in 짧은 and "volatility" in 짧은 and "return_6m" in 짧은

    def test_야후_줄에도_같은_칸(self):
        from app.services.market.yf_service.screening_row import 스크리닝줄
        값 = 100.0 * (1.001 ** np.arange(300)) * np.where(np.arange(300) % 7 == 0, 1.02, 1.0)
        hist = pd.DataFrame({"Close": 값, "Volume": np.arange(300) + 1000},
                            index=pd.bdate_range(end=pd.Timestamp("2026-09-25"), periods=300))
        줄 = 스크리닝줄("TEST", "US", {"longName": "T", "marketCap": 1e9, "currency": "USD"}, hist)
        한종목 = QS.compute_momentum_volatility(list(값))
        assert 줄["ma200_dev"] == 한종목["ma200_dev"] and 줄["volatility"] == 한종목["volatility"]
        종가 = hist["Close"]
        여섯달전 = 종가[종가.index <= 종가.index[-1] - pd.DateOffset(months=6)].iloc[-1]
        assert 줄["return_6m"] == round((종가.iloc[-1] / 여섯달전 - 1) * 100, 2)

    def test_표가_1년_시세_줄의_새_칸을_싣는다(self):
        from app.services.screening.table.build import 만들기
        from app.services.screening.table.history import 원천표
        시세 = 원천표("us_px", {"AAA": {"return_6m": 12.0, "ma200_dev": 3.5, "volatility": 28.0, "at": 1.0}})
        r = 만들기("US", [{"symbol": "AAA", "price": 90.0, "market_cap": 2.0}], [], {"us_px": 시세}).한줄("AAA")
        assert (r["return_6m"], r["ma200_dev"], r["volatility"]) == (12.0, 3.5, 28.0)
        국내 = 원천표("kr_px", {"005930": {"return_6m": -5.0, "ma200_dev": -2.0, "volatility": 31.0, "at": 1.0}})
        k = 만들기("KR", [{"symbol": "005930", "price": 1.0, "market_cap": 1.0, "exchange": "KOSPI"}], [],
                  {"kr_px": 국내}).한줄("005930")
        assert (k["return_6m"], k["ma200_dev"], k["volatility"]) == (-5.0, -2.0, 31.0)

    def test_옛_판_1년_시세_줄은_먼저_다시_받는다(self, monkeypatch):
        """새 칸이 없는 줄 — 받은 지 20시간이 안 됐어도 먼저 다시 받는다(안 그러면 배포 뒤 하루 가까이 국내 1년 수익률이 빈다)"""
        from app.services.screening import sources
        from app.services.screening.table.build import 만들기
        물음 = []
        monkeypatch.setattr(sources, "미국_시세흐름", lambda 심볼들: 물음.append(list(심볼들)) or {
            s: {"rsi": 50.0, "at": time.time()} for s in 심볼들})
        방금 = time.time()
        S._넣기("us_px", {"at": 방금, "rows": {"AAA": {"rsi": 40.0, "at": 방금},
                                               "BBB": {"rsi": 41.0, "at": 방금, "v": sources.시세_판}}}, 방금)
        S._표["US"] = 만들기("US", [{"symbol": "AAA", "price": 1.0, "market_cap": 2.0},
                                   {"symbol": "BBB", "price": 1.0, "market_cap": 1.0}], [])
        try:
            S._돌아가며_받기("us_px")
            assert 물음 == [["AAA"]]
        finally:
            S.비우기()


class TestETF_순위:
    def test_표가_없으면_짓게_맡긴다(self, 빈_분포, monkeypatch):
        부름 = []
        monkeypatch.setattr(S, "표_짓게", lambda 시장: 부름.append(시장))
        assert QP.새로짓기("ETF") is False and 부름 == ["ETF"]

    def test_표_짓게는_있거나_검사_때나_메모리가_빠듯하면_안_짓는다(self, monkeypatch):
        from app.core import memory
        부름 = []
        monkeypatch.setattr(S, "_뒤에서_새로", lambda 시장: 부름.append(시장))
        monkeypatch.setattr(S, "원천_받기", True)
        monkeypatch.setattr(memory, "has_headroom", lambda *a, **k: True)
        S.표_짓게("ETF")
        assert 부름 == ["ETF"]
        monkeypatch.setattr(memory, "has_headroom", lambda *a, **k: False)
        S.표_짓게("ETF")
        assert 부름 == ["ETF"], "메모리가 빠듯한데 지었다"
        monkeypatch.setattr(memory, "has_headroom", lambda *a, **k: True)
        S._표["ETF"] = 스크리닝표(가짜표(n=5), 기초수=0)
        try:
            S.표_짓게("ETF")
            assert 부름 == ["ETF"], "있는 표를 또 지었다"
        finally:
            S.비우기()
        monkeypatch.setattr(S, "원천_받기", False)
        S.표_짓게("ETF")
        assert 부름 == ["ETF"], "검사(바깥 원천을 끈 때)인데 지었다"


class Test배포_직후_반쪽:
    """서버가 막 다시 뜨면 스크리닝 표가 아직 없어 가치 지표가 통째로 빈다 — AAPL 이 가치 없이 매겨져 B 가 S 로
    나왔다(운영 확인). 먼저 있던 값(DB)으로 빈칸을 채운다"""
    다_모은것 = {"_v": 2, "_sector": "기술", "per": 30.0, "pbr": 40.0, "psr": 8.0, "roe": 150.0, "roa": 28.0,
               "op_margin": 31.0, "net_margin": 26.0, "revenue_growth": 6.0, "mom_12_1": 20.0, "mom_6_1": 8.0,
               "high_52w": -5.0, "ma200_dev": 4.0, "debt_ratio": 400.0, "volatility": 24.0}
    반쪽 = {"_v": 2, "_sector": "기술", "roe": 150.0, "roa": 28.0, "op_margin": 31.0, "net_margin": 26.0,
          "revenue_growth": 6.0, "mom_6_1": 9.0, "ma200_dev": 5.0, "volatility": 25.0}

    def _준비(self, monkeypatch, 새것, 남긴것):
        from app.api.routes.stocks import _common as C
        from app.core.cache import cache
        from app.services.quant import quant_store
        남김 = []

        async def 모으기(symbol, market, fetch_ohlcv=True):
            return dict(새것)
        monkeypatch.setattr(QS, "collect_quant_metrics", 모으기)
        monkeypatch.setattr(quant_store, "여럿읽기", lambda 짝들: {k: (dict(남긴것), 99999.0) for k in 짝들} if 남긴것 else {})
        monkeypatch.setattr(quant_store, "저장", lambda s, m, 지표: 남김.append((s, m, dict(지표))))
        cache.delete("qmetrics:US:QZB")
        C.limiter._storage.reset()
        return 남김

    def _가치(self, 응답):
        return next(f for f in 응답["factors"] if f["key"] == "value")

    def test_한_종목_DB_의_묵은_값으로_곧바로_답하고_뒤에서_새로(self, monkeypatch):
        """종목 상세도 비교 화면처럼 캐시부터 본다 — 예전엔 부를 때마다 처음부터 모았다. DB 에 묵은 값이 있으면
        그것으로 곧바로 답하고(가치가 빈 반쪽으로 매기지 않는다), 새 값은 뒤에서 받는다. 메모리에도 지난 값으로
        두어, 뒤에서 받은 것이 반쪽이면 그것으로 빈칸을 채운다(비교 시험과 같다)"""
        from fastapi.testclient import TestClient

        from app.api.routes.stocks import quant as R
        from app.api.routes.stocks._common import 퀀트지표_담기
        from app.core.cache import cache
        from app.main import app
        남김 = self._준비(monkeypatch, self.반쪽, self.다_모은것)
        미룸 = []
        monkeypatch.setattr(R, "_퀀트지표_뒤로미루기", lambda s, m, ck: 미룸.append(ck))
        d = TestClient(app).get("/api/v1/stocks/US/QZB/quant-score").json()
        assert self._가치(d)["used"] == 3, "DB 의 지난 값으로 답하지 않았다"
        assert d["pending"] is False
        assert 미룸 == ["qmetrics:US:QZB"], "묵은 값인데 뒤에서 새로 받지 않는다"
        assert 남김 == [], "새로 모은 것이 없는데 DB 에 썼다"
        assert cache.get_stale("qmetrics:US:QZB")["per"] == 30.0, "묵은 값을 메모리에 안 뒀다"
        담은 = 퀀트지표_담기("qmetrics:US:QZB", dict(self.반쪽), "US")
        assert 담은["per"] == 30.0 and 담은["mom_6_1"] == 9.0, "뒤에서 받은 반쪽이 지난 값으로 빈칸을 못 채운다"

    def test_한_종목_다_모은_것은_남기고_메모리에_둔다(self, monkeypatch):
        from fastapi.testclient import TestClient

        from app.core.cache import cache
        from app.main import app
        남김 = self._준비(monkeypatch, self.다_모은것, None)
        d = TestClient(app).get("/api/v1/stocks/US/QZB/quant-score").json()
        assert self._가치(d)["used"] == 3
        assert [(s, m) for s, m, _ in 남김] == [("QZB", "US")]
        assert cache.get("qmetrics:US:QZB")["per"] == 30.0

    def test_한_종목_남긴_것도_없으면_반쪽_그대로(self, monkeypatch):
        from fastapi.testclient import TestClient

        from app.main import app
        self._준비(monkeypatch, self.반쪽, None)
        d = TestClient(app).get("/api/v1/stocks/US/QZB/quant-score").json()
        assert self._가치(d)["used"] == 0

    def test_비교_DB_의_묵은_값은_메모리에도_두어_뒤에서_받은_반쪽이_채운다(self, monkeypatch):
        from fastapi.testclient import TestClient

        from app.api.routes.stocks import quant as R
        from app.api.routes.stocks._common import 퀀트지표_담기
        from app.core.cache import cache
        from app.main import app
        self._준비(monkeypatch, self.반쪽, self.다_모은것)
        미룸 = []
        monkeypatch.setattr(R, "_퀀트지표_뒤로미루기", lambda s, m, ck: 미룸.append(ck))
        from app.core.security import create_access_token
        from app.db.database import Base, SessionLocal, engine
        from app.models.user import User
        Base.metadata.create_all(engine)
        db = SessionLocal()
        me = db.query(User).filter(User.email == "퀀트기준2@test").first()
        if not me:
            me = User(email="퀀트기준2@test", username="퀀트기준2", hashed_password="x")
            db.add(me); db.commit(); db.refresh(me)
        토큰 = create_access_token({"sub": str(me.id)})
        db.close()
        r = TestClient(app).get("/api/v1/stocks/quant-score/compare?symbols=QZB&markets=US",
                                headers={"Authorization": f"Bearer {토큰}"})
        assert r.status_code == 200, r.text
        assert 미룸 == ["qmetrics:US:QZB"]
        assert cache.get_stale("qmetrics:US:QZB")["per"] == 30.0, "묵은 값을 메모리에 안 뒀다"
        # 뒤에서 받은 것이 반쪽이면 그 값으로 빈칸을 채운다
        담은 = 퀀트지표_담기("qmetrics:US:QZB", dict(self.반쪽), "US")
        assert 담은["per"] == 30.0 and 담은["mom_6_1"] == 9.0


class TestSEC_연락처:
    def test_환경변수가_있으면_그_머리(self, monkeypatch):
        from app.core.config import settings
        from app.services.fundamentals import sec_frames as F
        monkeypatch.setattr(settings, "SEC_USER_AGENT", "  MyService ops@example.com ")
        assert F._머리()["User-Agent"] == "MyService ops@example.com" and F._머리()["Accept"] == "application/json"
        monkeypatch.setattr(settings, "SEC_USER_AGENT", "")
        assert F._머리()["User-Agent"] == F._HEADERS["User-Agent"]

    @staticmethod
    def _막힘(글: str, 상태: int = 403):
        import httpx
        return httpx.HTTPStatusError("x", request=httpx.Request("GET", "https://data.sec.gov/x"),
                                     response=httpx.Response(상태, text=글))

    def test_막힌_까닭을_가린다(self):
        from app.services.fundamentals import sec_frames as F
        까닭 = F.실패_까닭(self._막힘("<title>SEC.gov | Your Request Originates from an Undeclared Automated Tool</title>"))
        assert 까닭.startswith("HTTP 403") and "신고 안 된 자동화 도구" in 까닭 and "SEC_USER_AGENT" in 까닭
        assert "요청이 너무 많다" in F.실패_까닭(self._막힘("SEC.gov | Request Rate Threshold Exceeded"))
        assert F.실패_까닭(self._막힘("", 500)) == "HTTP 500"
        assert F.실패_까닭(TimeoutError()) == "TimeoutError"

    def test_티커표가_막히면_까닭을_남기고_관리자_화면에_적는다(self, monkeypatch):
        from app.core import health
        from app.core.config import settings
        from app.services.fundamentals import sec_frames as F
        from app.services.screening import sources
        물은머리 = []
        막힘 = self._막힘

        class 막힌웹:
            def __init__(self, **kw):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def get(self, url, headers=None, **kw):
                물은머리.append(dict(headers or {}))

                class 답:
                    status_code = 403

                    def raise_for_status(self):
                        raise 막힘("Your Request Originates from an Undeclared Automated Tool")
                return 답()
        monkeypatch.setattr(F.httpx, "Client", 막힌웹)
        monkeypatch.setattr(settings, "SEC_USER_AGENT", "MyService ops@example.com")
        assert F.fetch_fundamentals(2025) == ({}, 0)
        assert "신고 안 된 자동화 도구" in F.마지막_실패[0]
        assert 물은머리[0]["User-Agent"] == "MyService ops@example.com", "넣은 연락처로 묻지 않았다"
        적힘 = []
        monkeypatch.setattr(sources, "환율들", lambda *a, **k: None)
        monkeypatch.setattr(health, "record_fail", lambda 이름, 글: 적힘.append((이름, 글)))
        assert sources.미국_SEC() is None
        assert 적힘 and 적힘[-1][0] == sources.이름_SEC and "신고 안 된 자동화 도구" in 적힘[-1][1]

    def test_티커표는_받았는데_틀이_다_막히면_그_까닭(self, monkeypatch):
        from app.services.fundamentals import sec_frames as F
        막힘 = self._막힘
        monkeypatch.setattr(F, "_간격", 0)
        monkeypatch.setattr(F, "최소티커수", 1)

        class 반만웹:
            def __init__(self, **kw):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def get(self, url, headers=None, **kw):
                class 답:
                    status_code = 200 if "company_tickers" in url else 403

                    def raise_for_status(self):
                        if self.status_code != 200:
                            raise 막힘("SEC.gov | Request Rate Threshold Exceeded")

                    def json(self):
                        return {"0": {"cik_str": 1, "ticker": "AAA"}}
                return 답()
        monkeypatch.setattr(F.httpx, "Client", 반만웹)
        F.마지막_실패[0] = "예전 까닭"
        assert F.fetch_fundamentals(2025) == ({}, 0)
        assert "요청이 너무 많다" in F.마지막_실패[0], "틀이 막힌 까닭을 남기지 않았다(또는 예전 까닭이 남았다)"


class Test빚이_없는_0_은_가장_좋은_값:
    """'작을수록 좋은 지표의 0 이하는 최저점' 이 부채비율 0(빚 없는 회사 — 야후의 '빌린 돈 ÷ 자본')까지 최저점으로
    매겼다. 부채비율은 0 보다 작을 때(자본잠식)만 뜻을 잃는다"""

    def test_한_종목(self, 분포):
        for d in (분포, {}):
            m = 점수표(QS.compute_quant_score({"debt_ratio": 0.0, "_sector": "기술"}, 분포=d, 시장="US"))["debt_ratio"]
            assert m["score"] == 100.0 and m["basis"]["type"] != "rule", (bool(d), m)
        assert 점수표(QS.compute_quant_score({"debt_ratio": -1.0}, 분포=분포, 시장="US"))["debt_ratio"]["score"] == 0.0
        assert 점수표(QS.compute_quant_score({"per": 0.0}, 분포=분포, 시장="US"))["per"]["basis"]["type"] == "rule", \
            "가치 지표의 0 은 여전히 뜻이 없다"

    def test_무리에서도_자본잠식이_아니고_분포에_든다(self):
        df = 가짜표()
        빚없음 = df.index[df["sector"] != "금융"][:40]
        df.loc[빚없음, "debt_ratio"] = 0.0
        d = QP.표에서_분포("US", df)
        assert d["market"]["debt_ratio"]["q"][0] == 0.0, "빚 없는 회사를 분포에서 뺐다"
        점수 = {k: QS.점수_풀기(v) for k, v in d["scores"].items()}
        i = [df.index.get_loc(s) for s in 빚없음]
        assert (점수["debt_ratio"][i] == 100.0).all()
        assert not np.isnan(점수["roe"][i]).any(), "빚이 0 인 회사를 자본잠식으로 봤다"

    def test_PBR_이_없어도_부채비율이_음수면_자본잠식이라_PBR_최저점(self):
        """한 종목을 매길 때처럼 — 자본잠식이면 PBR 값이 없어도 최저점(SEC·DART 로 낸 PBR 은 자본이 양수일 때만 있다)"""
        df = 가짜표()
        잠식 = df.index[df["sector"] != "금융"][:20]
        df.loc[잠식, "pbr"] = np.nan
        df.loc[잠식, "debt_ratio"] = -250.0
        점수 = {k: QS.점수_풀기(v) for k, v in QP.표에서_분포("US", df)["scores"].items()}
        i = [df.index.get_loc(s) for s in 잠식]
        assert (점수["pbr"][i] == 0.0).all() and (점수["debt_ratio"][i] == 0.0).all() and np.isnan(점수["roe"][i]).all()
