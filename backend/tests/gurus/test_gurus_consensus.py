"""많이 고른 종목 — 순매수 인원(신규·추가한 사람 − 축소·매도한 사람), 스무 개까지, 목록과 종목 화면이 같은 셈.

사용자: "순매수기준으로 몇명샀는지 궁금해 / 그종목에서 신규추가-축소매도해서 몇명인지"
       "더보기하면 20위까지 나오도록 해줘"

한 회사는 하나로, 한 사람은 한 번만 센다 — 예전엔 구글 A 를 줄이고 C 를 늘린 사람이 산 쪽에도 판 쪽에도 있었다."""
import pytest
from helpers import 한몸

g = 한몸("app.services.market.gurus")

기준 = "2026-09-30"
사람들 = [x["id"] for x in g.대가들]

#: 티커 → 증권 번호(CUSIP). 앞 여섯 자리가 발행사 번호다
번호 = {"GOOGL": "02079K305", "GOOG": "02079K107", "NVDA": "67066G104", "INTC": "458140100", "IVV": "464287200"}


@pytest.fixture
def 미국(monkeypatch):
    표 = {"syms": {s: "" for s in 번호}, "strip": {s: s for s in 번호}, "names": {}, "etf": {"IVV"}, "full": True}
    monkeypatch.setattr(g, "_티커표", {"ftd": {c: [s, ""] for s, c in 번호.items()}, "miss": {}})
    monkeypatch.setattr(g, "_미국표", lambda: 표)
    monkeypatch.setattr(g, "기준분기", lambda 오늘=None: 기준)
    g._화면캐시.clear()
    yield 표
    g._화면캐시.clear()


def 줄(티커, 값=100, 변화="same", 퍼센트=None, 비중=1.0, 앞값=None, 번="", 이름=""):
    return {"cusip": 번 or 번호[티커], "name": 이름 or f"{티커} INC", "cls": "COM", "value": 값, "shares": 1, "weight": 비중,
            "change": 변화, "change_pct": 퍼센트, "prev_value": 앞값}


def 판줄(티커, 값=100, 비중=1.0, 번="", 이름=""):
    return {"cusip": 번 or 번호[티커], "name": 이름 or f"{티커} INC", "cls": "COM", "value": 값, "prev_weight": 비중}


def 대(보유=(), 판=(), 기간=기준):
    return {"period": 기간, "filed": "2026-11-14", "prev_period": "2026-06-30", "holdings": list(보유), "sold": list(판),
            "total": sum(h["value"] for h in 보유), "count": len(보유)}


def 자료넣기(monkeypatch, d):
    monkeypatch.setattr(g, "_자료", d)
    monkeypatch.setattr(g, "자료", lambda: d)
    g._판[0] += 1
    return d


def test_순매수_인원은_신규_추가에서_축소_매도를_뺀_사람_수(미국):
    d = {사람들[0]: 대([줄("NVDA", 변화="new")]), 사람들[1]: 대([줄("NVDA", 변화="add", 퍼센트=10.0)]),
         사람들[2]: 대([줄("NVDA", 변화="add", 퍼센트=5.0)]), 사람들[3]: 대([줄("NVDA", 변화="reduce", 퍼센트=-20.0)]),
         사람들[5]: 대([줄("NVDA")]),
         사람들[6]: 대([줄("INTC", 변화="reduce", 퍼센트=-5.0)]), 사람들[7]: 대([], [판줄("INTC")])}
    v = g._모두의선택(d, 기준, 미국)
    산, 판 = v["bought"], v["sold"]
    assert [(x["symbol"], x["net"]) for x in 산] == [("NVDA", 2)]                 # 셋 − 하나
    assert 산[0]["count"] == 3 and 산[0]["who"] == 사람들[:3] and 산[0]["holders"] == 5
    assert 산[0]["moves"] == {"new": [사람들[0]], "add": 사람들[1:3], "same": [사람들[5]], "reduce": [사람들[3]], "sold": []}
    assert [(x["symbol"], x["net"], x["count"], x["holders"]) for x in 판] == [("INTC", -2, 2, 1)]
    # 많이 담은 쪽에도 같은 순매수 인원이 붙는다
    assert [(x["symbol"], x["count"], x["net"]) for x in v["held"]] == [("NVDA", 5, 2)]


def test_한_사람이_두_종류를_사고팔아도_한_번만_합친_방향으로_센다(미국):
    늘고줄고 = 대([줄("GOOGL", 900, "reduce", -50.0, 9.0, 앞값=1500), 줄("GOOG", 100, "add", 100.0, 1.0, 앞값=40)])
    d = {사람들[0]: 늘고줄고, 사람들[1]: 대([줄("GOOG", 변화="add", 퍼센트=2.0)]),
         사람들[2]: 대([줄("GOOGL", 변화="same", 퍼센트=0.0)])}
    모은, 티커 = g._모으기(d, 미국)
    assert 티커["GOOGL"] == 티커["GOOG"]
    사람 = g._맺기(모은[티커["GOOGL"]])["people"]
    assert 사람[사람들[0]]["change"] == "reduce"                                    # 1,850 어치 → 1,000 어치
    assert 사람[사람들[0]]["change_pct"] == pytest.approx(-45.95, abs=0.01)
    assert 사람[사람들[0]]["weight"] == 10.0 and 사람[사람들[0]]["value"] == 1000
    v = g._모두의선택(d, 기준, 미국)
    assert [(x["symbol"], x["count"], x["net"]) for x in v["held"]] == [("GOOGL", 3, 0)]     # 줄 넷이 아니라 세 사람
    assert v["held"][0]["moves"] == {"new": [], "add": [사람들[1]], "same": [사람들[2]], "reduce": [사람들[0]], "sold": []}


def test_다_판_종류의_앞_분기_값은_지금_값으로_옮겨_견준다(미국):
    # 그 분기에 주가가 두 배가 됐다 — 앞 분기 100 어치를 팔고 지금 200 어치를 산 것은 '그대로' 다
    두배 = 줄("GOOGL", 200, "same", 0.0, 앞값=100)
    d = {사람들[0]: 대([줄("GOOG", 200, "new")], [판줄("GOOGL", 100)]), 사람들[1]: 대([두배]), 사람들[2]: 대([두배])}
    모은, 티커 = g._모으기(d, 미국)
    assert g._맺기(모은[티커["GOOG"]])["people"][사람들[0]]["change"] == "same"


def test_증권_번호만_바뀐_종목은_샀다고도_팔았다고도_세지_않는다(미국, monkeypatch):
    # 주식 병합 뒤에는 같은 티커가 새 번호로 온다 — 신규이면서 매도로 적힌다
    monkeypatch.setitem(g._티커표["ftd"], "458140209", ["INTC", ""])
    바뀜 = 대([줄("INTC", 변화="new", 번="458140209")], [판줄("INTC")])
    v = g._모두의선택({사람들[0]: 바뀜, 사람들[1]: 바뀜}, 기준, 미국)
    assert v["bought"] == [] and v["sold"] == []
    assert [(x["symbol"], x["count"], x["net"]) for x in v["held"]] == [("INTC", 2, 0)]


def test_발행사_번호가_달라도_티커가_같으면_한_회사(미국, monkeypatch):
    # 본사를 옮기면 발행사 번호(앞 여섯 자리)까지 바뀐다
    monkeypatch.setitem(g._티커표["ftd"], "G4705A100", ["INTC", ""])
    d = {사람들[0]: 대([줄("INTC", 변화="add", 퍼센트=3.0)]), 사람들[1]: 대([줄("INTC", 변화="add", 퍼센트=3.0, 번="G4705A100")])}
    assert [(x["symbol"], x["net"]) for x in g._모두의선택(d, 기준, 미국)["bought"]] == [("INTC", 2)]


def test_신규_추가와_축소_매도는_빼지_않고_센_사람_수(미국):
    """사용자: "신규추가 축소매도도 다시 추가해줘(순매수 순매도는 계속 놔둔채)" — 셋이 사고 셋이 판 종목은 순매수로는 0 이라 어느
    쪽에도 없지만, 산 사람도 판 사람도 많은 종목이다"""
    d = {사람들[0]: 대([줄("NVDA", 변화="new", 비중=0.5)]), 사람들[1]: 대([줄("NVDA", 변화="add", 퍼센트=10.0)]),
         사람들[2]: 대([줄("NVDA", 변화="add", 퍼센트=5.0)]), 사람들[3]: 대([줄("NVDA", 변화="reduce", 퍼센트=-20.0)]),
         사람들[5]: 대([줄("NVDA", 변화="reduce", 퍼센트=-1.0)]), 사람들[6]: 대([], [판줄("NVDA"), 판줄("INTC")]),
         사람들[7]: 대([줄("INTC", 변화="reduce", 퍼센트=-5.0)]), 사람들[8]: 대([줄("GOOG", 변화="add", 퍼센트=5.0)])}
    v = g._모두의선택(d, 기준, 미국)
    assert [(x["symbol"], x["count"], x["who"], x["net"]) for x in v["added"]] == [("NVDA", 3, 사람들[:3], 0)]
    assert [(x["symbol"], x["count"], x["net"]) for x in v["cut"]] == [("NVDA", 3, 0), ("INTC", 2, -2)]
    assert v["bought"] == [] and [x["symbol"] for x in v["sold"]] == ["INTC"]
    assert v["fresh"] == []                                                      # 신규지만 비중이 1% 가 안 된다


def test_새로_크게_산_것은_비중이_큰_것부터_한_사람이라도(미국):
    d = {사람들[0]: 대([줄("INTC", 변화="new", 비중=2.5), 줄("NVDA", 변화="new", 비중=0.9)]),
         사람들[1]: 대([줄("IVV", 변화="new", 비중=24.5), 줄("INTC", 변화="new", 비중=1.0)]),
         사람들[2]: 대([줄("NVDA", 변화="add", 퍼센트=900.0, 비중=30.0)])}
    v = g._모두의선택(d, 기준, 미국)["fresh"]
    assert [(x["symbol"], x["weight"], x["who"]) for x in v] == [
        ("IVV", 24.5, [사람들[1]]), ("INTC", 2.5, 사람들[:2])]                    # 늘린 것(NVDA 30%)은 새로 산 것이 아니다


def test_인수돼_없어진_회사는_순매도에_넣지_않는다(미국):
    # 우리 종목 DB 에 없고 이제 아무도 안 가졌다 — 판 것이 아니라 주식이 없어졌다(일렉트로닉 아츠)
    없어짐 = 대([], [판줄("", 번="285512109", 이름="ELECTRONIC ARTS INC")])
    d = {사람들[0]: 없어짐, 사람들[1]: 없어짐, 사람들[2]: 대([], [판줄("INTC")]), 사람들[3]: 대([], [판줄("INTC")])}
    v = g._모두의선택(d, 기준, 미국)
    assert [(x["symbol"], x["net"]) for x in v["sold"]] == [("INTC", -2)] and [x["symbol"] for x in v["cut"]] == ["INTC"]
    # 우리 DB 가 덜 찼으면 없어진 것인지 모른다 — 그대로 둔다
    덜참 = {**미국, "full": False}
    assert len(g._모두의선택(d, 기준, 덜참)["sold"]) == 2


def test_스무_개까지_순매수_인원이_많은_것부터(미국, monkeypatch):
    티커들 = [f"T{chr(65 + i // 26)}{chr(65 + i % 26)}" for i in range(30)]
    for i, s in enumerate(티커들):
        미국["syms"][s] = ""
        미국["strip"][s] = s
        monkeypatch.setitem(g._티커표["ftd"], f"{100000 + i}100", [s, ""])
    # i 번째 종목은 (2 + i % 7) 명이 새로 담았다
    d = {gid: 대([줄(s, 변화="new", 번=f"{100000 + i}100", 이름=f"CO {s}") for i, s in enumerate(티커들) if n < 2 + i % 7])
         for n, gid in enumerate(사람들[:9])}
    v = g._모두의선택(d, 기준, 미국)
    assert g.보낼수 == 20 and [len(v[k]) for k in ("held", "bought", "sold")] == [20, 20, 0]
    인원 = [x["net"] for x in v["bought"]]
    assert 인원 == sorted(인원, reverse=True) and 인원[0] == 8 and 인원[-1] == 4


def test_공시를_멈춘_사람은_세지_않는다(미국):
    d = {사람들[0]: 대([줄("NVDA", 변화="new")]), 사람들[1]: 대([줄("NVDA", 변화="new")], 기간="2025-09-30")}
    v = g._모두의선택(d, 기준, 미국)
    # 새로 크게 산 것은 한 사람이라도 — 그것도 공시를 멈춘 사람은 빼고 센다
    assert {k: [x["who"] for x in 줄들] for k, 줄들 in v.items()} == {
        "held": [], "bought": [], "sold": [], "added": [], "cut": [], "fresh": [[사람들[0]]]}


def test_종목_화면과_목록이_같은_수를_말하고_어느_종류로_열어도_같다(미국, monkeypatch):
    자료넣기(monkeypatch, {
        사람들[0]: 대([줄("GOOGL", 변화="add", 퍼센트=5.0, 비중=3.0), 줄("GOOG", 변화="add", 퍼센트=5.0, 비중=2.0)]),
        사람들[1]: 대([줄("GOOG", 변화="new", 비중=9.0)]), 사람들[2]: 대([], [판줄("GOOGL", 비중=4.0)]),
        사람들[4]: 대([줄("GOOGL", 변화="new", 비중=50.0)], 기간="2025-09-30"),
        사람들[6]: 대([줄("GOOGL", 변화="add", 퍼센트=1.0, 비중=1.0)])})
    목록 = g.목록()["consensus"]["held"]
    assert [(x["symbol"], x["count"], x["net"]) for x in 목록] == [("GOOGL", 3, 2)]
    a, c = g.가진대가("GOOGL"), g.가진대가("GOOG")
    assert a["symbol"] == "GOOGL" and c["symbol"] == "GOOG"
    assert {k: v for k, v in a.items() if k != "symbol"} == {k: v for k, v in c.items() if k != "symbol"}
    # 비중 큰 순, 공시를 멈춘 사람은 뒤로 · 두 종류를 가진 사람은 비중을 더한다
    assert [(x["id"], x["weight"], x["stale"]) for x in a["holders"]] == [
        (사람들[1], 9.0, False), (사람들[0], 5.0, False), (사람들[6], 1.0, False), (사람들[4], 50.0, True)]
    assert [(x["id"], x["prev_weight"]) for x in a["sold"]] == [(사람들[2], 4.0)]
    assert a["net"] == 목록[0]["net"] and a["moves"] == {"new": 1, "add": 2, "same": 0, "reduce": 0, "sold": 1}
    assert a["symbols"] == ["GOOGL", "GOOG"]
    assert "symbols" not in g.가진대가("NVDA")


def test_지어_둔_셈은_자료가_바뀌면_새로_짓는다(미국, monkeypatch):
    자료넣기(monkeypatch, {사람들[0]: 대([줄("NVDA")]), 사람들[1]: 대([줄("NVDA")])})
    assert len(g.가진대가("NVDA")["holders"]) == 2
    지은것 = g._색인()
    assert g._색인() is 지은것
    자료넣기(monkeypatch, {사람들[0]: 대([줄("NVDA")])})
    assert len(g.가진대가("NVDA")["holders"]) == 1


# ── 내 종목 ────────────────────────────────────────────────
class Test내종목:
    @pytest.fixture
    def 자료(self, 미국, monkeypatch):
        return 자료넣기(monkeypatch, {
            사람들[0]: 대([줄("GOOGL", 변화="add", 퍼센트=5.0, 비중=3.0), 줄("NVDA", 비중=1.0)]),
            사람들[1]: 대([줄("GOOG", 변화="new", 비중=9.0)], [판줄("INTC", 비중=2.0)]),
            사람들[2]: 대([줄("NVDA", 비중=30.0)], 기간="2025-09-30")})

    def test_내_종목을_가진_대가를_많은_순으로_같은_회사는_한_줄로(self, 자료):
        v = g.종목들의_대가(["nvda", "GOOG", "GOOGL", "AAPL", "INTC", "005930", "<b>", ""])
        assert [(x["symbol"], x["count"], x["asked"]) for x in v["rows"]] == [
            ("GOOGL", 2, ["GOOG", "GOOGL"]), ("NVDA", 1, ["nvda"]), ("INTC", 0, ["INTC"])]
        assert v["rows"][0]["who"] == 사람들[:2] and v["rows"][0]["net"] == 2
        assert v["rows"][1]["who"] == [사람들[0]]                                 # 공시를 멈춘 사람은 세지 않는다
        assert v["rows"][2]["moves"]["sold"] == [사람들[1]]                       # 다 팔았어도 이번 분기 일이면 보인다
        assert v["basis_period"] == 기준 and v["loaded"] is True

    def test_로그인_없이_묻고_너무_많거나_긴_것은_받지_않는다(self, 자료):
        from fastapi.testclient import TestClient

        from app.main import app
        c = TestClient(app)
        r = c.post("/api/v1/gurus/stocks", json={"symbols": ["NVDA"]})
        assert r.status_code == 200 and [x["symbol"] for x in r.json()["rows"]] == ["NVDA"]
        assert c.post("/api/v1/gurus/stocks", json={"symbols": []}).json()["rows"] == []
        assert c.post("/api/v1/gurus/stocks", json={"symbols": ["A"] * (g.종목최대 + 1)}).status_code == 422
        assert c.post("/api/v1/gurus/stocks", json={"symbols": ["A" * 21]}).status_code == 422


# ── 보유 인원 추이 ─────────────────────────────────────────
class Test인원추이:
    분기 = ["2025-12-31", "2026-03-31", "2026-06-30", "2026-09-30"]

    def _흐름(self, 나온것: dict, 더=(), 종목수=1, 빠진=()):
        return {"periods": {p: {"count": 종목수, "w": {c: 5.0 for c in cs}, "src": [], **dict(더)} for p, cs in 나온것.items()},
                "holes": list(빠진)}

    @pytest.fixture
    def 자료(self, 미국, monkeypatch):
        자료넣기(monkeypatch, {사람들[0]: 대([줄("NVDA")]), 사람들[1]: 대([줄("NVDA"), 줄("INTC")])})
        흐름: dict = {}
        monkeypatch.setattr(g, "_흐름", 흐름)
        return 흐름

    def test_분기마다_가졌던_사람_수를_처음_가진_분기부터(self, 자료):
        n = 번호["NVDA"]
        자료[사람들[0]] = self._흐름({p: [n] for p in self.분기[1:]})
        자료[사람들[1]] = self._흐름({self.분기[0]: ["X"], self.분기[2]: [n], self.분기[3]: [n], "2026-12-31": [n]})
        # 아직 몇 명만 낸 다음 분기(2026-12-31)는 넣지 않는다
        assert g.가진대가("NVDA")["trend"] == {"periods": self.분기[1:], "counts": [1, 2, 2]}
        assert "trend" not in g.가진대가("INTC")                                   # 흐름에 없으면 칸도 없다
        assert "trend" not in g.가진대가("IVV")

    def test_비중이_작아_번호만_남긴_종목도_세고_번호를_모르는_분기_뒤부터만_보인다(self, 자료):
        n = 번호["NVDA"]
        자료[사람들[0]] = self._흐름({p: [n] for p in self.분기})
        자료[사람들[1]] = self._흐름({p: ["X"] for p in self.분기}, 더={"more": f"111111111 {n}"}, 종목수=500)
        assert g.가진대가("NVDA")["trend"]["counts"] == [2, 2, 2, 2]
        del 자료[사람들[1]]["periods"][self.분기[1]]["more"]                        # 이 분기는 나머지 번호를 아직 모른다
        assert g.가진대가("NVDA")["trend"] == {"periods": self.분기[2:], "counts": [2, 2]}
        자료[사람들[0]]["holes"] = [self.분기[2]]                                   # 못 받은 분기도 적게 센다
        assert "trend" not in g.가진대가("NVDA")

    def test_증권_번호가_몇_번_바뀌었어도_이어서_센다(self, 자료, monkeypatch):
        monkeypatch.setitem(g._티커표, "alias", {번호["NVDA"]: "OLD000001", "OLD000001": "OLD000000"})
        자료[사람들[0]] = self._흐름({self.분기[0]: ["OLD000000"], self.분기[1]: ["OLD000001"], self.분기[2]: [번호["NVDA"]],
                              self.분기[3]: [번호["NVDA"]]})
        assert g.가진대가("NVDA")["trend"]["counts"] == [1, 1, 1, 1]
