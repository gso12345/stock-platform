"""팩터 전략 백테스트 — 사용자: "팩터전략백테스트 만들어줘".

조용히 틀리면 안 되는 것을 하나씩 못 박는다.
  · 같은 셈을 가장 단순하게(반복문·사전으로) 다시 짠 것과 곡선·성적·해마다·지금 고른 종목이 똑같다
    — 팩터 다섯 · 매달/분기 · 거래 비용 · 늦게 상장한 종목 · 시세가 끊긴 종목까지
  · 앞날을 보지 않는다 — 어느 달 뒤의 시세를 바꿔도 그 달까지의 곡선은 그대로다
  · 거래 비용은 바꾼 만큼만(처음엔 산 몫만), 다음 달 수익에 든다. 곡선은 100 에서 시작한다
  · 줄 세울 종목이 모자라거나 기간이 1년이 안 되면 까닭을 말한다
  · 길(API) — 묶음(국내 시총 상위 100 · 미국 대형주), 우선주·스팩·리츠 빼기, 몫은 10·20·30 만, 캐시, 진행, 이름
"""
import math
import time
from datetime import date, timedelta

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.core.cache import cache
from app.services.backtest import factor_backtest as FB
from helpers import 한몸

R = 한몸("app.api.routes.backtest")

API = "/api/v1/backtest/factor"


# ── 가짜 일봉 ────────────────────────────────────────────────
def _영업일(시작: str, 끝: str) -> list[str]:
    d, e, out = date.fromisoformat(시작), date.fromisoformat(끝), []
    while d <= e:
        if d.weekday() < 5:
            out.append(d.isoformat())
        d += timedelta(days=1)
    return out


def _일봉들(n=12, 시작="2019-01-01", 끝="2023-06-30", 씨=1) -> dict:
    """종목마다 다른 흐름의 주가 — 둘째는 늦게 상장, 셋째는 중간에 시세가 끊긴다"""
    rng = np.random.default_rng(씨)
    날들 = _영업일(시작, 끝)
    out = {}
    for i in range(n):
        r = rng.normal(0.0004 * (i - n / 2) / n, 0.012 + 0.002 * (i % 4), len(날들))
        C = 50 * np.exp(np.cumsum(r))
        줄 = list(zip(날들, C))
        if i == 1:
            줄 = 줄[400:]                     # 늦게 상장
        if i == 2:
            줄 = 줄[: len(줄) - 260]          # 1년쯤 전에 시세가 끊긴다
        out[f"S{i:02d}"] = [(d, float(c)) for d, c in 줄]
    return out


def _봉(줄: list) -> list[dict]:
    return [{"date": d, "close": c} for d, c in 줄]


def _표들(일봉들: dict) -> dict:
    return {s: FB.달표(_봉(줄)) for s, 줄 in 일봉들.items()}


# ── 같은 셈을 가장 단순하게 ──────────────────────────────────
def _다음달(m: str) -> str:
    y, mo = int(m[:4]), int(m[5:7])
    return f"{y + (mo == 12):04d}-{mo % 12 + 1:02d}"


def _손셈(일봉들: dict, 팩터: str, 몫: float, 간격: int, 비용: float, 시작: str, 끝: str) -> dict:
    종목들 = sorted(일봉들)
    # 종목마다 달 끝 (날, 종가, 변동성, 고점) — 일봉을 처음부터 훑는다
    달끝: dict = {s: {} for s in 종목들}
    for s in 종목들:
        줄 = 일봉들[s]
        for i, (d, c) in enumerate(줄):
            변 = 고 = float("nan")
            if i >= 252:
                r = [math.log(줄[k][1] / 줄[k - 1][1]) for k in range(i - 251, i + 1)]
                평 = sum(r) / len(r)
                변 = math.sqrt(sum((x - 평) ** 2 for x in r) / len(r)) * math.sqrt(252)
            if i >= 251:
                고 = max(c2 for _, c2 in 줄[i - 251: i + 1])
            달끝[s][d[:7]] = (d, c, 변, 고)
    달들 = [min(min(x) for x in 달끝.values())]
    while 달들[-1] < max(max(x) for x in 달끝.values()):
        달들.append(_다음달(달들[-1]))
    # 앞으로 채운 표
    P, V, H, 날 = [], [], [], []
    for t, m in enumerate(달들):
        p, v, h = {}, {}, {}
        for s in 종목들:
            if m in 달끝[s]:
                _, p[s], v[s], h[s] = 달끝[s][m]
            elif t > 0 and s in P[-1]:
                p[s], v[s], h[s] = P[-1][s], V[-1][s], H[-1][s]
        날.append(max([달끝[s][m][0] for s in 종목들 if m in 달끝[s]] or [날[-1] if 날 else ""]))
        P.append(p), V.append(v), H.append(h)

    def 신호(t):
        out = {}
        for s in [s for s in P[t] if 달들[t] in 달끝[s]]:          # 그달에 실제로 거래된 종목만
            try:
                if 팩터 == "mom_12_1":
                    x = P[t - 1][s] / P[t - 12][s] - 1 if t >= 12 else None
                elif 팩터 == "mom_6_1":
                    x = P[t - 1][s] / P[t - 6][s] - 1 if t >= 6 else None
                elif 팩터 == "high_52w":
                    x = P[t][s] / H[t][s]
                elif 팩터 == "low_vol":
                    x = -V[t][s]
                else:
                    x = -(P[t][s] / P[t - 1][s] - 1) if t >= 1 else None
            except KeyError:
                x = None
            if x is not None and not math.isnan(x):
                out[s] = x
        return out

    def 고르기(t):
        sg = 신호(t)
        if len(sg) < 5:
            return None
        k = max(1, int(round(몫 * len(sg))))
        자리 = {s: j for j, s in enumerate(종목들)}
        차례 = sorted(sg, key=lambda s: (-sg[s], 자리[s]))
        뒤 = sorted(sg, key=lambda s: (sg[s], -자리[s]))
        return 차례[:k], 뒤[:k], sorted(sg, key=lambda s: 자리[s])

    쓸 = [t for t in range(len(달들)) if 시작 <= 날[t] <= 끝]
    t0 = next(t for t in 쓸 if 고르기(t))
    마지막 = 쓸[-1]
    값 = {g: [1.0] for g in ("top", "bottom", "all")}
    들고, 앞 = {}, {}
    바꾼, 비용들, 썼던 = [], [], set()
    for t in range(t0, 마지막 + 1):
        if t > t0:
            for g, (들, 산, 기준) in 들고.items():
                값[g].append(기준 * sum(P[t][s] / 산[s] for s in 들) / len(들))
        if (t - t0) % 간격 == 0 and t < 마지막:
            골라 = 고르기(t)
            if not 골라:
                continue
            썼던 |= set(골라[2])
            for g, 들 in zip(("top", "bottom", "all"), 골라):
                새 = set(들)
                바뀜 = 1.0 if g not in 앞 else len(앞[g] - 새) / len(앞[g]) + len(새 - 앞[g]) / len(새)
                if g == "top":
                    비용들.append(비용 * 바뀜)
                    if g in 앞:
                        바꾼.append(len(새 - 앞[g]) / len(새))
                앞[g] = 새
                들고[g] = (들, {s: P[t][s] for s in 들}, 값[g][-1] * (1 - 비용 * 바뀜))
    지금 = 고르기(마지막)
    sg = 신호(마지막)
    보일 = (lambda x: -x) if 팩터 in ("low_vol", "reversal_1m") else (lambda x: x)
    return {"dates": [날[t] for t in range(t0, 마지막 + 1)], "값": 값,
            "picks": [(s, 보일(sg[s])) for s in 지금[0]] if 지금 else [],
            "turnover": sum(바꾼) / len(바꾼) if 바꾼 else 0.0, "cost_drag": sum(비용들) / ((마지막 - t0) / 12),
            "used": len(썼던)}


# ── 셈 ──────────────────────────────────────────────────────
class Test달표:
    def test_달_끝_종가와_그날까지의_변동성_고점(self):
        일 = _일봉들(n=1)["S00"]
        x = FB.달표(_봉(일))
        # 달마다 마지막 거래일
        끝 = {}
        for i, (d, c) in enumerate(일):
            끝[d[:7]] = i
        assert x.달들 == sorted(끝) and x.날 == [일[끝[m]][0] for m in x.달들]
        assert np.allclose(x.종가, [일[끝[m]][1] for m in x.달들])
        for k, m in enumerate(x.달들):
            i = 끝[m]
            if i < 251:
                assert math.isnan(x.고점[k]) and math.isnan(x.변동성[k])
                continue
            assert x.고점[k] == pytest.approx(max(c for _, c in 일[i - 251: i + 1]))
            if i >= 252:
                r = np.diff(np.log([c for _, c in 일[i - 252: i + 1]]))
                assert x.변동성[k] == pytest.approx(r.std() * math.sqrt(252))
            else:
                assert math.isnan(x.변동성[k])

    def test_짧거나_비면_None(self):
        assert FB.달표(None) is None and FB.달표([]) is None
        assert FB.달표(_봉(_일봉들(n=1)["S00"][:29])) is None
        assert FB.달표(_봉(_일봉들(n=1)["S00"][:30])) is not None


class Test고르기:
    def test_몫만큼_위아래_같으면_앞자리가_먼저(self):
        값 = np.array([3.0, 1.0, np.nan, 3.0, 2.0, 0.5, 5.0, np.nan, 2.0, 1.5])
        위, 아래, 전부 = FB._고르기(값, 0.3)              # 8곳 × 0.3 = 2.4 → 2
        assert 위 == [6, 0] and 아래 == [5, 1] and 전부 == [0, 1, 3, 4, 5, 6, 8, 9]
        assert FB._고르기(값, 0.1)[0] == [6]             # 0.8 → 1 (적어도 하나)
        assert FB._고르기(np.array([1.0, 2.0, 3.0, 4.0, np.nan]), 0.2) is None   # 넷뿐
        # 같은 값이 많은 긴 줄 — 앞자리가 먼저(위쪽은 2 인 것들 앞에서부터, 아래쪽은 0 인 것들 뒤에서부터)
        긴 = np.array([float(i % 3) for i in range(60)])
        위, 아래, _ = FB._고르기(긴, 0.2)
        assert 위 == [i for i in range(60) if i % 3 == 2][:12]
        assert 아래 == [i for i in range(60) if i % 3 == 0][::-1][:12]

    def test_바꾼_몫은_판_것과_산_것(self):
        assert FB._바꾼몫(None, {1, 2}) == 1.0 and FB._바꾼몫(set(), {1}) == 1.0
        assert FB._바꾼몫({1, 2, 3, 4, 5}, {1, 2, 3, 4, 6}) == pytest.approx(0.4)
        assert FB._바꾼몫({1, 2}, {1, 2}) == 0.0
        assert FB._바꾼몫({1, 2, 3, 4}, {1, 2}) == pytest.approx(0.5)

    def test_신호(self):
        P = np.array([[float(10 + t + j) for j in range(3)] for t in range(13)])
        V = np.full((13, 3), 0.3)
        V[12] = [0.2, 0.5, np.nan]
        H = np.full((13, 3), 30.0)
        assert np.allclose(FB.신호("mom_12_1", P, V, H, 12), P[11] / P[0] - 1)
        assert np.allclose(FB.신호("mom_6_1", P, V, H, 12), P[11] / P[6] - 1)
        assert np.allclose(FB.신호("high_52w", P, V, H, 12), P[12] / 30)
        assert np.allclose(FB.신호("low_vol", P, V, H, 12), [-0.2, -0.5, np.nan], equal_nan=True)
        assert np.allclose(FB.신호("reversal_1m", P, V, H, 12), -(P[12] / P[11] - 1))
        assert np.isnan(FB.신호("mom_12_1", P, V, H, 11)).all() and np.isnan(FB.신호("mom_6_1", P, V, H, 5)).all()
        assert np.isnan(FB.신호("reversal_1m", P, V, H, 0)).all()
        with pytest.raises(ValueError):
            FB.신호("가치", P, V, H, 12)


class Test굴리기:
    @pytest.mark.parametrize("팩터", list(FB.팩터들))
    @pytest.mark.parametrize("간격,주기", [(1, "monthly"), (3, "quarterly")])
    @pytest.mark.parametrize("시작,끝", [("2020-01-01", "2023-06-30"), ("2019-01-01", "2022-12-31")])
    def test_단순한_셈과_같다(self, 팩터, 간격, 주기, 시작, 끝):
        """자료 첫날부터 시작하면 신호를 셀 수 있는 첫 달부터, 끝을 앞당기면 그날까지만"""
        일봉들 = _일봉들()
        손 = _손셈(일봉들, 팩터, 0.3, 간격, 0.002, 시작, 끝)
        r = FB.굴리기(_표들(일봉들), 팩터, 0.3, 주기, 0.002, 시작, 끝)
        assert r["versus"]["turnover"] == pytest.approx(손["turnover"], abs=1e-4)
        assert r["versus"]["cost_drag"] == pytest.approx(손["cost_drag"], abs=1e-4)
        assert r["symbols_used"] == 손["used"]
        assert [c["date"] for c in r["curve"]] == 손["dates"]
        for g in ("top", "bottom", "all"):
            assert [c[g] for c in r["curve"]] == pytest.approx([round(v * 100, 2) for v in 손["값"][g]], abs=0.011)
            v = np.array(손["값"][g])
            assert r["stats"][g]["total"] == pytest.approx(v[-1] - 1, abs=1e-4)
            assert r["stats"][g]["cagr"] == pytest.approx(v[-1] ** (12 / (len(v) - 1)) - 1, abs=1e-4)
        assert r["picks"]["date"] == 손["dates"][-1]
        assert [(x["symbol"], x["value"]) for x in r["picks"]["items"]] == [(s, round(v, 4)) for s, v in 손["picks"]]
        assert r["curve"][0] == {"date": 손["dates"][0], "top": 100.0, "bottom": 100.0, "all": 100.0}

    def test_앞날을_보지_않는다(self):
        """어느 날 뒤의 시세를 바꿔도 그날까지의 곡선은 그대로 — 고르기도 그날까지의 것만 썼다"""
        일봉들 = _일봉들()
        앞 = FB.굴리기(_표들(일봉들), "mom_12_1", 0.3, "monthly", 0.001, "2020-01-01", "2023-06-30")
        자른날 = 앞["curve"][20]["date"]
        for s in 일봉들:
            일봉들[s] = [(d, c * (3.0 if d > 자른날 and s in ("S05", "S09") else 1.0)) for d, c in 일봉들[s]]
        뒤 = FB.굴리기(_표들(일봉들), "mom_12_1", 0.3, "monthly", 0.001, "2020-01-01", "2023-06-30")
        assert 뒤["curve"][:21] == 앞["curve"][:21]
        assert 뒤["curve"][21:] != 앞["curve"][21:]

    def test_비용은_바꾼_만큼만_다음_달_수익에(self):
        """신호 차례가 늘 같은 세상(종목마다 고른 하루 수익) — 처음 산 몫만 비용이 들고, 그 뒤로는 안 바뀐다"""
        날들 = _영업일("2019-01-01", "2022-12-31")
        일봉들 = {f"S{i:02d}": [(d, 100 * math.exp(0.0003 * i * k)) for k, d in enumerate(날들)] for i in range(10)}
        없음 = FB.굴리기(_표들(일봉들), "mom_12_1", 0.2, "monthly", 0.0, "2020-01-01", "2022-12-31")
        있음 = FB.굴리기(_표들(일봉들), "mom_12_1", 0.2, "monthly", 0.01, "2020-01-01", "2022-12-31")
        for 곡 in (없음, 있음):
            assert 곡["curve"][0]["top"] == 100.0
        # 첫 달만 1% 덜 — 그 뒤 달 수익은 같다
        assert 있음["curve"][1]["top"] == pytest.approx(없음["curve"][1]["top"] * 0.99, abs=0.011)
        a = np.array([c["top"] for c in 없음["curve"]])
        b = np.array([c["top"] for c in 있음["curve"]])
        assert np.allclose(b[2:] / b[1:-1], a[2:] / a[1:-1], atol=2e-4)
        assert 있음["versus"]["turnover"] == 0.0
        assert 있음["versus"]["cost_drag"] == pytest.approx(0.01 / 있음["months"] * 12, abs=1e-4)
        # 고르는 차례가 늘 같다 — 위쪽은 가장 가파른 둘(S09·S08)의 평균
        assert {x["symbol"] for x in 없음["picks"]["items"]} == {"S09", "S08"}
        assert 없음["avg_picked"] == 2.0 and 없음["avg_eligible"] == 10.0 and 없음["symbols_used"] == 10

    def test_성적_재기(self):
        s = FB._성적(np.array([1.0, 1.1, 0.99, 1.2]), 3)
        r = np.array([0.1, 0.99 / 1.1 - 1, 1.2 / 0.99 - 1])
        assert s["total"] == pytest.approx(0.2) and s["cagr"] == pytest.approx(round(1.2 ** 4 - 1, 4))
        assert s["mdd"] == pytest.approx(round(0.99 / 1.1 - 1, 4))
        assert s["vol"] == pytest.approx(round(r.std() * math.sqrt(12), 4))
        assert s["sharpe"] == pytest.approx(round(r.mean() * 12 / (r.std() * math.sqrt(12)), 2))
        assert FB._성적(np.array([1.0, 1.0, 1.0]), 2)["sharpe"] is None

    def test_견줌_해마다_반반(self):
        일봉들 = _일봉들(씨=4)
        r = FB.굴리기(_표들(일봉들), "mom_6_1", 0.3, "monthly", 0.0, "2020-01-01", "2023-06-30")
        c = r["curve"]
        top = np.array([x["top"] for x in c]) / 100
        al = np.array([x["all"] for x in c]) / 100
        위r, 전r = top[1:] / top[:-1] - 1, al[1:] / al[:-1] - 1
        v = r["versus"]
        assert v["months_won"] == pytest.approx(round(float(np.mean(위r > 전r)), 4), abs=1e-3)
        assert v["excess"] == pytest.approx(r["stats"]["top"]["cagr"] - r["stats"]["all"]["cagr"], abs=1e-4)
        assert v["excess_bottom"] == pytest.approx(r["stats"]["bottom"]["cagr"] - r["stats"]["all"]["cagr"], abs=1e-4)
        반 = len(위r) // 2
        연 = lambda x: np.prod(1 + x) ** (12 / len(x)) - 1  # noqa: E731
        assert v["first_half"] == pytest.approx(연(위r[:반]) - 연(전r[:반]), abs=2e-3)
        assert v["second_half"] == pytest.approx(연(위r[반:]) - 연(전r[반:]), abs=2e-3)
        # 해마다 — 달 끝이 든 해로 묶어 곱한다. 이긴 해는 위쪽이 기준보다 나은 해
        해 = {}
        for i in range(1, len(c)):
            해.setdefault(c[i]["date"][:4], []).append(i)
        assert [x["year"] for x in r["years"]] == [int(y) for y in sorted(해)]
        for x in r["years"]:
            idx = 해[str(x["year"])]
            assert x["months"] == len(idx)
            assert x["top"] == pytest.approx(np.prod([top[i] / top[i - 1] for i in idx]) - 1, abs=2e-4)
        assert v["years_won"] == sum(1 for x in r["years"] if x["top"] > x["all"]) and v["years"] == len(r["years"])

    def test_못_셀_때는_까닭을(self):
        일봉들 = _일봉들()
        표들 = _표들(일봉들)
        with pytest.raises(ValueError, match="모르는 팩터"):
            FB.굴리기(표들, "가치", 0.2)
        with pytest.raises(ValueError, match="시세를 받은 종목이 없어요"):
            FB.굴리기({"A": None}, "mom_12_1", 0.2)
        with pytest.raises(ValueError, match="1년이 안 돼요"):
            FB.굴리기(표들, "mom_12_1", 0.2, 시작="2023-01-01", 끝="2023-06-30")
        with pytest.raises(ValueError, match="모자라요"):
            FB.굴리기({s: 표들[s] for s in list(표들)[:4]}, "mom_12_1", 0.2)
        with pytest.raises(ValueError, match="시세가 없어요"):
            FB.굴리기(표들, "mom_12_1", 0.2, 시작="2030-01-01", 끝="2030-12-31")

    def test_딱_1년이면_되고_하루라도_모자라면_안_된다(self):
        표들 = _표들(_일봉들())
        r = FB.굴리기(표들, "low_vol", 0.3, 시작="2021-06-01", 끝="2022-06-30")
        assert r["months"] == 12 and r["curve"][0]["date"][:7] == "2021-06" and r["curve"][-1]["date"][:7] == "2022-06"
        with pytest.raises(ValueError, match="1년이 안 돼요"):
            FB.굴리기(표들, "low_vol", 0.3, 시작="2021-06-01", 끝="2022-05-31")

    def test_시세가_끊긴_종목은_끊긴_뒤로_고르지_않는다(self):
        """S02 는 끝나기 1년쯤 전에 시세가 끊긴다 — 그 뒤로는 어느 묶음에도 새로 들지 않는다(지금 고른 것에도)"""
        일봉들 = _일봉들()
        마지막날 = 일봉들["S02"][-1][0]
        for 팩터 in FB.팩터들:
            r = FB.굴리기(_표들(일봉들), 팩터, 0.3, "monthly", 0.0, "2020-01-01", "2023-06-30")
            assert "S02" not in [x["symbol"] for x in r["picks"]["items"]]
        # 끊기기 전에는 줄 세운다 — 쓴 종목에 든다
        r = FB.굴리기(_표들(일봉들), "low_vol", 0.3, "monthly", 0.0, "2020-01-01", 마지막날)
        assert r["symbols_used"] == 12

    def test_분기면_석_달마다만_갈아탄다(self):
        일봉들 = _일봉들()
        월 = FB.굴리기(_표들(일봉들), "reversal_1m", 0.3, "monthly", 0.0, "2020-01-01", "2023-06-30")
        분 = FB.굴리기(_표들(일봉들), "reversal_1m", 0.3, "quarterly", 0.0, "2020-01-01", "2023-06-30")
        assert 월["rebalances"] == 월["months"] and 분["rebalances"] == math.ceil(분["months"] / 3)


# ── 길(API) ─────────────────────────────────────────────────
@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture(autouse=True)
def _비우기():
    def 지우기():
        try:
            R.limiter._storage.reset()
        except Exception:
            pass
        for 항목 in cache.keys_with_ttl():
            열쇠 = 항목.get("key") if isinstance(항목, dict) else 항목
            if isinstance(열쇠, str) and 열쇠.startswith(("factor_bt:", "universe_bt:", "진행:")):
                cache.delete(열쇠)
    지우기()
    yield
    지우기()


@pytest.fixture
def 원천(monkeypatch):
    """묶음과 시세를 흉내 낸다 — 부른 것을 적어 둔다"""
    Y = 한몸("app.services.market.yf_service")
    부름: list = []
    일봉들 = _일봉들(n=12, 시작="2014-01-01", 끝="2026-11-10", 씨=7)
    종목들 = [f"T{i}" for i in range(12)]
    상자 = {"없음": set()}

    def 시세(symbol, period, interval, market):
        부름.append((symbol, period, interval, market))
        if symbol in 상자["없음"]:
            raise RuntimeError("야후가 막혔다")
        return _봉(일봉들[f"S{int(symbol[1:]):02d}"])

    monkeypatch.setattr(R.yf_service, "get_ohlcv", 시세)
    monkeypatch.setattr(Y, "SP500_SYMBOLS", 종목들 + ["T0"])          # 겹친 것은 한 번만
    monkeypatch.setattr(R, "_국내상위", lambda n=100: [f"T{i}" for i in range(2, 12)])     # 국내는 열 곳
    monkeypatch.setattr(R, "_종목이름들", lambda 심볼들, 시장: {s: f"{s} 회사" for s in 심볼들})
    return 부름, 상자


def _몸(**k):
    return {"universe": "SP500", "factor": "mom_12_1", "pick_pct": 20, "rebalance": "monthly",
            "start_date": "2016-11-10", "end_date": "2026-11-10", "cost_rate": 0.1, **k}


def test_팩터_백테스트를_돌린다(client, 원천):
    부름, _ = 원천
    r = client.post(API, json=_몸(pick_pct=30, progress_key="abcdefgh12"))
    assert r.status_code == 200, r.text
    d = r.json()
    assert len(부름) == 12 and {x[1:] for x in 부름} == {("15y", "1d", "US")}   # 10년 + 400일 → 15년(예전엔 max)
    assert d["universe_label"] == "미국 대형주 (오늘 기준)" and d["market"] == "US"
    assert d["factor_label"] == "모멘텀(12-1)" and d["factor_desc"].startswith("지난 12개월")
    assert d["symbols_total"] == 12 and d["pick_pct"] == 30 and d["cost_rate"] == 0.1
    assert d["curve"][0]["date"] >= "2016-11-10" and d["curve"][-1]["date"] <= "2026-11-10"
    assert set(d["stats"]) == {"top", "bottom", "all"} and d["versus"]["years"] == len(d["years"])
    assert all(x["name"] == f"{x['symbol']} 회사" for x in d["picks"]["items"]) and d["picks"]["items"]
    assert "오늘 기준 목록" in d["생존편향"]
    진행 = cache.get("진행:abcdefgh12")
    assert 진행["단계"] == "종목" and 진행["done"] == 진행["total"] == 12
    # 같은 조건(진행 열쇠만 다름)은 다시 받지 않는다
    assert client.post(API, json=_몸(pick_pct=30, progress_key="zzzzzzzz99")).json() == d and len(부름) == 12
    # 셈은 엔진 그대로 — 같은 표로 돌린 것과 같다(비용은 퍼센트를 한 번만 나눈다)
    일봉들 = _일봉들(n=12, 시작="2014-01-01", 끝="2026-11-10", 씨=7)
    표들 = {f"T{i}": FB.달표([b for b in _봉(일봉들[f"S{i:02d}"]) if "2015-11-06" <= b["date"] <= "2026-11-10"])
            for i in range(12)}                           # 시작 400일 앞부터(워밍업)
    엔진 = FB.굴리기(표들, "mom_12_1", 0.3, "monthly", 0.001, "2016-11-10", "2026-11-10")
    assert d["curve"] == 엔진["curve"] and d["stats"] == 엔진["stats"]


def test_국내_묶음은_국내_시세로(client, 원천):
    부름, _ = 원천
    d = client.post(API, json=_몸(universe="KR_TOP", start_date="2023-11-10")).json()
    assert d["market"] == "KR" and d["universe_label"].startswith("국내 시가총액 상위 100")
    assert sorted(x[0] for x in 부름) == sorted(f"T{i}" for i in range(2, 12)) and d["symbols_total"] == 10
    # 3년 + 앞의 400일(1,500일쯤) — 단일 종목·유니버스와 같은 기간 이름 규칙(_기간이름). 5y 가 1,826일을 덮는다
    assert {x[3] for x in 부름} == {"KR"} and {x[1] for x in 부름} == {"5y"}


@pytest.mark.parametrize("바꿀", [
    {"pick_pct": 15}, {"universe": "KOSPI"}, {"factor": "value"}, {"rebalance": "weekly"},
    {"cost_rate": -1}, {"start_date": "2020-13-01"}, {"progress_key": "짧"},
])
def test_잘못된_요청은_422(client, 원천, 바꿀):
    부름, _ = 원천
    assert client.post(API, json=_몸(**바꿀)).status_code == 422 and 부름 == []


def test_기간이_거꾸로면_400_짧으면_422(client, 원천):
    r = client.post(API, json=_몸(start_date="2026-01-01", end_date="2025-01-01"))
    assert r.status_code == 400 and "이후" in r.json()["detail"]
    r = client.post(API, json=_몸(start_date="2026-03-01"))
    assert r.status_code == 422 and "1년이 안 돼요" in r.json()["detail"]


def test_시세를_하나도_못_받으면_503(client, 원천):
    _, 상자 = 원천
    상자["없음"] = {f"T{i}" for i in range(12)}
    r = client.post(API, json=_몸())
    assert r.status_code == 503 and "잠시 뒤" in r.json()["detail"]
    assert not [k for k in cache.keys_with_ttl() if str(k.get("key") if isinstance(k, dict) else k).startswith("factor_bt:")]


def test_몇_종목_못_받아도_나머지로(client, 원천):
    _, 상자 = 원천
    상자["없음"] = {"T3", "T4"}
    d = client.post(API, json=_몸()).json()
    assert d["symbols_total"] == 12 and d["symbols_used"] == 10


def test_요청_제한은_분당_5번(client, 원천):
    for i in range(5):
        assert client.post(API, json=_몸(cost_rate=0.1 + i / 100)).status_code == 200
    assert client.post(API, json=_몸()).status_code == 429


# ── 국내 시가총액 상위 ────────────────────────────────────────
def test_국내_상위는_보통주만_시총_순으로(monkeypatch):
    ranking_service = 한몸("app.services.market.ranking_service")
    줄들 = [{"symbol": f"{i:05d}0.KS", "name": f"회사{i}", "market_cap": 1000 - i} for i in range(40)]
    줄들 += [{"symbol": "005935.KS", "name": "삼성전자우", "market_cap": 99999},
            {"symbol": "123450.KQ", "name": "하나스팩10호", "market_cap": 99998},
            {"symbol": "234560.KS", "name": "신한알파리츠", "market_cap": 99997},
            {"symbol": "345670.KS", "name": "시총모름", "market_cap": 0}]
    monkeypatch.setattr(ranking_service, "_build_all_kr_rows", lambda: 줄들)
    고른 = R._국내상위(35)
    assert len(고른) == 35 and 고른[0] == "000000.KS" and 고른[-1] == "000340.KS"
    assert not {"005935.KS", "123450.KQ", "234560.KS", "345670.KS"} & set(고른)
    assert len(R._국내상위(100)) == 40, "시가총액을 모르는 종목을 넣었다"
    # 서른 곳이 안 되면 유니버스의 국내 목록으로
    monkeypatch.setattr(ranking_service, "_build_all_kr_rows", lambda: 줄들[:20])
    from app.services.market.yf_service.symbols import KOSPI_SYMBOLS, KOSDAQ_SYMBOLS
    assert R._국내상위() == list(dict.fromkeys(KOSPI_SYMBOLS + KOSDAQ_SYMBOLS))
    monkeypatch.setattr(ranking_service, "_build_all_kr_rows", lambda: (_ for _ in ()).throw(RuntimeError("x")))
    assert R._국내상위() == list(dict.fromkeys(KOSPI_SYMBOLS + KOSDAQ_SYMBOLS))


# ── 유니버스에도 국내 시가총액 상위 100 ─────────────────────────
#  사용자: "단일종목 유니버스 팩터 합칠 수 있으면 합쳐주고 … 전체적으로 점검하고 업데이트해줘" — 셋을 '종목 전략' 한
#  탭으로 묶으면서, 유니버스의 국내 목록(KOSPI 30 · KOSDAQ 15)도 팩터와 같은 '시가총액 상위 100' 을 고를 수 있게 했다

@pytest.fixture
def 봉원천(원천, monkeypatch):
    """원천의 종가에 시가·고가·저가·거래량을 붙인다 — 매매 신호 엔진(유니버스)은 봉 전부를 읽는다"""
    부름, 상자 = 원천
    종가만 = R.yf_service.get_ohlcv

    def 온봉(*a, **k):
        return [{**b, "open": b["close"], "high": b["close"] * 1.01, "low": b["close"] * 0.99, "volume": 1000}
                for b in 종가만(*a, **k)]
    monkeypatch.setattr(R.yf_service, "get_ohlcv", 온봉)
    return 부름, 상자


class Test유니버스_국내상위:
    늘삼 = {"logic": "AND", "conditions": [{"indicator": "PRICE", "operator": ">", "value": 0}]}
    팔기 = {"logic": "OR", "conditions": [{"indicator": "RSI", "operator": ">", "value": 60}]}

    def _몸(self, **k):
        return {"universe": "KR_TOP", "market": "KR", "start_date": "2024-01-02", "end_date": "2026-11-10",
                "entry_conditions": self.늘삼, "exit_conditions": self.팔기, "top_n": 5, **k}

    def test_국내_상위_목록을_국내_시장으로_돌린다(self, client, 봉원천):
        부름, _ = 봉원천
        r = client.post("/api/v1/backtest/universe", json=self._몸(progress_key="krtopkey0001"))
        assert r.status_code == 200, r.text[:300]
        d = r.json()
        assert sorted(x[0] for x in 부름) == sorted(f"T{i}" for i in range(2, 12)), "국내 상위 목록이 아닌 것을 돌렸다"
        assert {x[3] for x in 부름} == {"KR"}
        assert d["universe"] == "KR_TOP" and d["total_symbols"] == 10 and len(d["results"]) == 5
        assert all(x["market"] == "KR" for x in d["results"])
        assert "종목 10개는 오늘 기준 목록" in d["생존편향"]
        assert cache.get("진행:krtopkey0001")["done"] == 10

    def test_시장을_US_로_보내도_국내로_받는다(self, client, 봉원천):
        부름, _ = 봉원천
        r = client.post("/api/v1/backtest/universe", json=self._몸(market="US"))
        assert r.status_code == 200, r.text[:300]
        assert {x[3] for x in 부름} == {"KR"}, "국내 코드를 미국 시장에서 찾았다(다 빈다)"
        assert all(x["market"] == "KR" for x in r.json()["results"])

    def test_다른_목록은_그대로(self, client, 봉원천):
        부름, _ = 봉원천
        r = client.post("/api/v1/backtest/universe", json=self._몸(universe="SP500", market="US"))
        assert r.status_code == 200
        # 미국 목록은 원화로 잰다 — 종목 열둘 + 원/달러 한 번
        종목 = [x for x in 부름 if x[0] != "USDKRW=X"]
        assert len(종목) == 12 and {x[3] for x in 종목} == {"US"}
        assert [x[0] for x in 부름].count("USDKRW=X") == 1

    def test_모르는_목록은_막는다(self, client, 봉원천):
        assert client.post("/api/v1/backtest/universe", json=self._몸(universe="KR_ALL")).status_code == 422

    def test_국내_상위는_이벤트_루프_밖에서_고른다(self, client, 봉원천, monkeypatch):
        """2,800여 종목을 훑어 줄 세운다 — 루프 안에서 하면 그동안 다른 요청이 멈춘다"""
        import threading
        스레드 = []

        def 고르기(n=100):
            스레드.append(threading.current_thread() is threading.main_thread())
            return [f"T{i}" for i in range(2, 12)]
        monkeypatch.setattr(R, "_국내상위", 고르기)
        루프 = []
        진짜 = R.run_in_threadpool

        async def 세기(f, *a, **k):
            루프.append(getattr(f, "__name__", ""))
            return await 진짜(f, *a, **k)
        monkeypatch.setattr(R, "run_in_threadpool", 세기)
        assert client.post("/api/v1/backtest/universe", json=self._몸()).status_code == 200
        assert client.post(API, json=_몸(universe="KR_TOP", start_date="2023-11-10")).status_code == 200
        assert 루프.count("고르기") == 2, "국내 상위를 이벤트 루프에서 바로 불렀다"


# ── 받는 기간 — 쓸 몫만큼만(성능 점검) ──────────────────────────
#  예전엔 두 배씩 넉넉히 잡아(365일이면 2y, 730일이면 5y, 넘으면 10y·max), 기본인 5년 백테스트(워밍업 400일까지
#  2,200일쯤)가 max — 미국 대형주는 상장 이후 수십 년치 — 를 받았다. 10년(팩터 기본)도 max 였다

@pytest.mark.parametrize("지난날, 이름", [
    (500, "2y"), (720, "2y"), (721, "5y"), (1815, "5y"), (1816, "10y"),
    (2226, "10y"),           # 기본 5년 + 워밍업 400일
    (3640, "10y"), (3641, "15y"),
    (4053, "15y"),           # 팩터 기본 10년 + 워밍업 400일
    (5465, "15y"), (5466, "max"), (9000, "max"),
])
def test_기간_이름은_덮는_날수_안에서_가장_짧게(지난날, 이름):
    시작 = (date.today() - timedelta(days=지난날)).isoformat()
    assert R._기간이름(시작, date.today().isoformat()) == 이름


@pytest.mark.parametrize("이름, 덮는날", [("2y", 730), ("5y", 1826), ("10y", 3652), ("15y", 5479)])
def test_고른_기간은_시작일을_덮는다(이름, 덮는날):
    """가장 긴 날수(경계)에서도 받은 시세가 시작일보다 앞에서 시작해야 한다 — 열흘쯤 여유"""
    from app.services.market.yf_service.history import 날짜로받는기간
    한계 = {"2y": 720, "5y": 1815, "10y": 3640, "15y": 5465}[이름]
    assert R._기간이름((date.today() - timedelta(days=한계)).isoformat(), date.today().isoformat()) == 이름
    assert 덮는날 - 한계 >= 10
    if 이름 in 날짜로받는기간:
        assert 날짜로받는기간[이름] == 덮는날


def test_15년은_시작_날짜로_받는다(monkeypatch):
    """야후 기간 이름에 15y 는 없다 — period 로 보내면 막히거나 1y 로 떨어진다. 시작 날짜로 받는다"""
    import pandas as pd
    Y = 한몸("app.services.market.yf_service")
    받은 = []

    def 야후(symbol, **k):
        받은.append((symbol, k))
        날 = pd.date_range(end=pd.Timestamp.today().normalize(), periods=3, freq="D")
        return pd.DataFrame({"Open": [1.0, 2, 3], "High": [1.0, 2, 3], "Low": [1.0, 2, 3], "Close": [1.0, 2, 3],
                             "Volume": [10, 20, 30]}, index=날)
    monkeypatch.setattr(Y, "_야후일봉", 야후)
    이름 = f"ZZ{time.time_ns()}"                    # 캐시에 남은 것과 겹치지 않게
    봉 = Y.yf_service.get_ohlcv(이름, "15y", "1d", "US")
    assert len(봉) == 3 and 봉[-1]["close"] == 3
    (심볼, k), = 받은
    assert 심볼 == 이름 and "period" not in k and k["interval"] == "1d" and k["auto_adjust"] is False
    assert k["start"] == (date.today() - timedelta(days=5479)).isoformat()
    # 다른 기간은 예전처럼 기간 이름으로 — 더 긴 일봉을 받아 둔 적이 없는 종목으로 본다(받아 둔 종목은 아래처럼 잘라 쓴다)
    이름2 = 이름 + "B"
    Y.yf_service.get_ohlcv(이름2, "10y", "1d", "US")
    assert 받은[-1][0] == 이름2 and 받은[-1][1]["period"] == "10y" and "start" not in 받은[-1][1]
    # 같은 것은 캐시에서(다시 안 받는다). 15년을 받아 둔 종목의 10년은 그것을 잘라 쓴다 — 다시 안 받는다
    Y.yf_service.get_ohlcv(이름, "15y", "1d", "US")
    assert Y.yf_service.get_ohlcv(이름, "10y", "1d", "US")[-1]["close"] == 3
    assert len(받은) == 2
    # 분봉은 시작 날짜로 받지 않는다(야후가 60일까지만 준다)
    Y.yf_service.get_ohlcv(이름, "15y", "5m", "US")
    assert "period" in 받은[-1][1] and "start" not in 받은[-1][1]
