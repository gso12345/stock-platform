"""투자 대가 — 3천 종목 넘게 굴리는 곳(시타델 · 르네상스 …)은 평가액이 큰 것만 남긴다 · 새로 넣은 사람은 한꺼번에 보인다.

사용자: "투자대가 유명하고 수익률이 좋으며 자산규모도 큰 사람이 더 많이 나왔으면 좋겠어"

큰 것만 남겨도 숫자는 어디서나 같아야 한다 — 카드와 상세 탭, 종목 화면의 보유 인원과 추이의 끝 막대."""
import json
import random
import re

import pytest
from helpers import 한몸

g = 한몸("app.services.market.gurus")
기준 = "2026-09-30"
분기들 = ["2024-09-30", "2024-12-31", "2025-03-31", "2025-06-30", "2025-09-30", "2025-12-31", "2026-03-31", "2026-06-30", 기준]


def _주식(값들: dict, 주식수=None) -> dict:
    return {c: {"cusip": c, "name": f"{c} 회사", "cls": "COM", "value": float(v), "shares": float((주식수 or {}).get(c, v))}
            for c, v in 값들.items()}


def test_대가_목록은_겹치지_않고_칸이_다_있다():
    ids = [x["id"] for x in g.대가들]
    assert len(ids) == len(set(ids)) == 43 and all(re.fullmatch(r"[a-z]+", x) for x in ids)
    번호 = [x["cik"] for x in g.대가들] + [x["before"][0] for x in g.대가들 if x.get("before")]
    assert len(번호) == len(set(번호))
    assert len({x["name"] for x in g.대가들}) == len({x["en"] for x in g.대가들}) == len(ids)
    assert all(x["name"] and x["en"] and x["firm"] and x["style"] for x in g.대가들)
    assert {x["id"] for x in g.대가들 if x.get("keep")} == {"griffin", "simons", "shaw", "englander"}


# ── 견주기 ─────────────────────────────────────────────────
class Test큰것만:
    전 = _주식({"BIG": 500, "CUT": 300, "GONE": 200, "MID": 60, "TINY": 5, "DUST": 1})
    지금 = _주식({"BIG": 600, "NEW": 250, "UP": 200, "MID": 90, "CUT": 3, "TINY": 6, "SEED": 1})

    def test_두_분기_가운데_한_번이라도_컸던_종목만_남긴다(self):
        보유, 판것 = g.견주기(self.지금, self.전, 3)
        by = {h["cusip"]: h for h in 보유}
        # 지금 큰 셋 + 앞 분기에 컸고 아직 조금 든 CUT. 늘 작았던 MID·TINY·SEED 는 없다
        assert [h["cusip"] for h in 보유] == ["BIG", "NEW", "UP", "CUT"]
        assert by["CUT"]["change"] == "reduce" and by["CUT"]["change_pct"] == -99.0
        assert [p["cusip"] for p in 판것] == ["GONE"]                    # 작았던 DUST 를 판 것은 세지 않는다
        # 비중은 공시 전부로 센 것 — 남긴 것만으로 나누지 않는다
        assert by["BIG"]["weight"] == pytest.approx(600 / 1150 * 100)
        assert 판것[0]["prev_weight"] == pytest.approx(200 / 1066 * 100)

    def test_남긴_줄은_다_남겼을_때와_똑같다(self):
        다, 다판 = g.견주기(self.지금, self.전)
        보유, 판것 = g.견주기(self.지금, self.전, 3)
        assert len(다) == 7 and [h for h in 다 if h["cusip"] in {x["cusip"] for x in 보유}] == 보유
        assert [p for p in 다판 if p["cusip"] == "GONE"] == 판것
        assert g.견주기(self.지금, self.전, 100) == (다, 다판)

    def test_번호가_바뀐_뒤_크게_줄인_것도_남는다(self):
        전 = {**_주식({"BIG": 500}), "G3421J106": {"cusip": "G3421J106", "name": "FERGUSON PLC", "cls": "ORD", "value": 400.0, "shares": 100.0}}
        지금 = {**_주식({"BIG": 500, "NEW": 300}),
              "31488V107": {"cusip": "31488V107", "name": "FERGUSON ENTERPRISES INC", "cls": "COM", "value": 90.0, "shares": 25.0}}
        보유, 판것 = g.견주기(지금, 전, 2)
        assert [h["cusip"] for h in 보유] == ["BIG", "NEW", "31488V107"] and 판것 == []
        assert 보유[2]["change"] == "reduce" and 보유[2]["from_cusip"] == "G3421J106"

    def test_앞_분기를_모르면_지금_큰_것만(self):
        보유, 판것 = g.견주기(self.지금, None, 2)
        assert [h["cusip"] for h in 보유] == ["BIG", "NEW"] and 판것 == []


# ── 이름 찾기 ──────────────────────────────────────────────
def test_이름_찾기는_하나하나_견준_것과_같다():
    """신규 7백 × 다 판 것 7백 번을 견주면 2초가 걸렸다"""
    말 = "A AB ABC ALPHA BIO TECHNE BIO-TECHNE FERGUSON ENTERPRISES REAL REMAX GROUP INC CORP CO THE NEW CL HLDGS 1 N".split()
    주사위 = random.Random(5)
    이름들 = [" ".join(주사위.choice(말) for _ in range(주사위.randint(0, 4))) for _ in range(260)] + ["", None, "INC", "ABCD", "AB CD"]
    찾기 = g.이어진이름_찾기(이름들)
    맞음 = 0
    for p in 이름들[:120] + 이름들[-5:]:
        하나하나 = {i for i, n in enumerate(이름들) if g.이어진이름(n, p)}
        assert 찾기(p) == 하나하나, p
        맞음 += len(하나하나)
    assert 맞음 > 500


# ── 한 사람 받기 ───────────────────────────────────────────
@pytest.fixture
def 큰곳(monkeypatch):
    """아홉 분기 동안 서른 종목을 멋대로 사고판 곳 — 분기마다 평가액 큰 다섯만 남긴다"""
    주사위 = random.Random(11)
    표 = {}
    for p in 분기들:
        값들 = {f"C{i:02d}": 주사위.randint(1, 1000) * 1000 for i in range(30) if 주사위.random() < 0.8}
        표[p] = _주식(값들)
    받은: list[str] = []

    def 분기자료(cik, p, 공시들):
        받은.append(p)
        return {"period": p, "filed": p, "accession": "x-" + p, "amended": False, "last_filed": p, "accessions": ["x-" + p],
                "holdings": 표[p], "options": {"count": 0, "value": 0}, "bonds": {"count": 0, "value": 0}}
    monkeypatch.setattr(g, "_공시들_받기", lambda cik: ("CITADEL ADVISORS LLC", [
        {"form": "13F-HR", "acc": "x-" + p, "period": p, "filed": p} for p in 분기들]))
    monkeypatch.setattr(g, "분기자료", 분기자료)
    대가 = {**g._대가["griffin"], "keep": 5}
    monkeypatch.setitem(g._대가, "griffin", 대가)
    monkeypatch.setattr(g, "대가들", (대가,))
    return 대가, 표, 받은


def _큰다섯(주식: dict) -> set:
    return set(sorted(주식, key=lambda c: -주식[c]["value"])[:5])


def test_합계와_종목_수는_공시_전부로_센다(큰곳):
    대가, 표, _ = 큰곳
    v = g.한사람받기(대가, None, {})
    assert v["keep"] == 5 and v["count"] == len(표[기준]) > len(v["holdings"])
    assert v["total"] == sum(h["value"] for h in 표[기준].values())
    assert v["prev_total"] == sum(h["value"] for h in 표["2026-06-30"].values())
    앞 = 표["2026-06-30"]
    assert {h["cusip"] for h in v["holdings"]} == _큰다섯(표[기준]) | (_큰다섯(앞) & set(표[기준]))
    assert {h["cusip"] for h in v["sold"]} == _큰다섯(앞) - set(표[기준])


def test_분기별_흐름도_같은_규칙으로_남겨_추이의_끝이_보유_인원과_같다(큰곳, monkeypatch):
    대가, 표, _ = 큰곳
    monkeypatch.setattr(g, "흐름종목수", 3)                              # 나머지("more")에 적히는 것까지 본다
    흐름: dict = {}
    v = g.한사람받기(대가, None, 흐름)
    남은 = {p: set(x["w"]) | set(x["more"].split()) for p, x in 흐름["periods"].items()}
    assert sorted(남은) == 분기들[1:] and all(len(x["w"]) == 3 for x in 흐름["periods"].values())
    for 앞, p in zip(분기들[1:], 분기들[2:]):
        assert 남은[p] == _큰다섯(표[p]) | (_큰다섯(표[앞]) & set(표[p])), p
        assert 흐름["periods"][p]["count"] == len(표[p])
        assert 흐름["periods"][p]["total"] == sum(h["value"] for h in 표[p].values())
    assert all(g.흐름_다있나(x) for x in 흐름["periods"].values())

    # 종목 화면 — 가진 대가 수와 추이의 끝 막대
    미국 = {"syms": {}, "strip": {}, "names": {}, "etf": set(), "full": True}
    monkeypatch.setattr(g, "_미국표", lambda: 미국)
    monkeypatch.setattr(g, "_티커표", {"ftd": {c: [c, ""] for c in 표[기준]}, "miss": {}})
    monkeypatch.setattr(g, "_자료", {"griffin": json.loads(json.dumps(v))})
    monkeypatch.setattr(g, "_흐름", {"griffin": json.loads(json.dumps(흐름))})
    monkeypatch.setattr(g, "기준분기", lambda 오늘=None: 기준)
    g._화면캐시.clear()
    본 = 0
    for c in {h["cusip"] for h in v["holdings"]} | {h["cusip"] for h in v["sold"]}:
        x = g.가진대가(c)
        if x.get("trend"):
            본 += 1
            assert x["trend"]["counts"][-1] == len(x["holders"]), c
    assert 본 >= 5
    g._화면캐시.clear()


def test_남기는_수가_그대로면_다시_받지_않고_바뀌면_다시_받는다(큰곳):
    대가, _, 받은 = 큰곳
    흐름: dict = {}
    v = g.한사람받기(대가, None, 흐름)
    전흐름 = json.dumps(흐름)
    받은.clear()
    v2 = g.한사람받기(대가, v, 흐름)
    assert 받은 == [] and v2["holdings"] is v["holdings"] and json.dumps(흐름) == 전흐름
    v3 = g.한사람받기({**대가, "keep": 8}, v2, 흐름)
    assert sorted(set(받은)) == 분기들[1:] and v3["keep"] == 8 and len(v3["holdings"]) >= 8
    받은.clear()
    v4 = g.한사람받기({k: x for k, x in 대가.items() if k != "keep"}, v3, 흐름)       # 다 남기기로 바꿨다
    assert sorted(set(받은)) == 분기들[1:] and "keep" not in v4 and len(v4["holdings"]) == v4["count"]
    assert not any("keep" in x for x in 흐름["periods"].values())


def test_카드와_상세의_수가_같고_남기지_않은_몫은_나머지로(큰곳, monkeypatch):
    """예전에 카드는 전체로, 상세 탭은 보낸 것으로 세어 숫자가 달랐다(국민연금)"""
    대가, 표, _ = 큰곳
    v = json.loads(json.dumps(g.한사람받기(대가, None, {})))
    monkeypatch.setattr(g, "_자료", {"griffin": v})
    monkeypatch.setattr(g, "_티커표", {"ftd": {}, "miss": {}})
    monkeypatch.setattr(g, "_미국표", lambda: {"syms": {}, "strip": {}, "names": {}, "etf": set(), "full": True})
    monkeypatch.setattr(g, "_나스닥분류", lambda: {"AAPL": ("Technology", "", "")})
    monkeypatch.setattr(g, "_흐름", {})
    monkeypatch.setattr(g, "기준분기", lambda 오늘=None: 기준)
    g._화면캐시.clear()
    카드, 상세 = g.목록()["gurus"][0], g.상세("griffin")
    수 = 상세["counts"]
    assert {k: 카드[k] for k in ("new", "add", "reduce", "sold")} == {k: 수[k] for k in ("new", "add", "reduce", "sold")}
    assert 카드["count"] == 상세["count"] == len(표[기준]) and 카드["keep"] == 상세["keep"] == 5
    assert 수["all"] == len(상세["holdings"]) == 수["new"] + 수["add"] + 수["reduce"] + 수["same"]
    assert 수["sold"] == len(상세["sold"]) == 상세["sold_count"]
    남 = 상세["rest"]
    assert 남["count"] == 상세["count"] - 수["all"] > 0
    assert 남["value"] + sum(h["value"] for h in 상세["holdings"]) == 상세["total"]
    assert 남["weight"] + sum(h["weight"] for h in 상세["holdings"]) == pytest.approx(100, abs=0.01)
    assert sum(s["weight"] for s in 상세["sectors"]) + 남["weight"] == pytest.approx(100, abs=0.05)
    # 종목이 적어 다 남았으면 '큰 것만' 이라고 하지 않는다
    v.update(count=len(v["holdings"]), total=sum(h["value"] for h in v["holdings"]))
    g._화면캐시.clear()
    assert "keep" not in g.목록()["gurus"][0] and "keep" not in g.상세("griffin")
    assert g.상세("griffin")["rest"] == {"count": 0, "value": 0, "weight": 0}
    g._화면캐시.clear()


# ── 새로 넣은 사람 ─────────────────────────────────────────
class Test새로넣은사람:
    """목록에 사람을 더하고 배포한 날 — 받는 몇 분 동안 화면의 숫자가 오락가락하지 않게"""

    def _대(self, 이름="APPLE INC", **더):
        h = {"cusip": "037833100", "name": 이름, "cls": "COM", "value": 100, "shares": 1.0, "weight": 100.0, "change": "add",
             "change_pct": 5.0, "prev_shares": 1.0, "prev_value": 100}
        return {"period": 기준, "filed": "2026-11-14", "prev_period": "2026-06-30", "total": 100, "count": 1, "v": g.자료판,
                "source": ["a"], "holdings": [h], "sold": [], "checked_at": "2999-01-01T00:00:00+00:00", **더}

    @pytest.fixture
    def 받기(self, monkeypatch):
        monkeypatch.setattr(g, "대가들", tuple(g._대가[x] for x in ("buffett", "griffin", "son")))
        monkeypatch.setattr(g, "_흐름", {})
        monkeypatch.setattr(g, "_티커표", {"ftd": {}, "miss": {}, "mv": g.맞춤판})
        monkeypatch.setattr(g, "_시도한때", {})
        for 이름 in ("티커채우기", "티커_다시보기"):
            monkeypatch.setattr(g, 이름, lambda *a, **k: False)
        monkeypatch.setattr(g, "_분할증거_새로", lambda d: None)

        def 한사람(대가, 전값, 흐름):
            if 전값:
                return 전값
            흐름["periods"][기준] = {"w": {}}
            return self._대()
        monkeypatch.setattr(g, "한사람받기", 한사람)
        쓴것: list = []
        monkeypatch.setattr(g, "_db_쓰기", lambda k, v: 쓴것.append((k, json.loads(json.dumps(v)))))
        return 쓴것

    def test_다_맞춘_뒤_한꺼번에_보인다(self, 받기, monkeypatch):
        d = {"buffett": self._대()}
        monkeypatch.setattr(g, "_자료", d)
        판, 본 = g._판[0], []

        def 맞추기(새것, *a):
            본.append((sorted(새것), sorted(g.자료()), sorted(g._흐름), g._판[0] == 판))
            새것["son"] = {**새것["son"], "맞춤": True}
            return {"son"}
        monkeypatch.setattr(g, "분할맞추기", 맞추기)
        g.새로받기()
        assert 본 == [(["buffett", "griffin", "son"], ["buffett"], [], True)]
        assert sorted(d) == ["buffett", "griffin", "son"] == sorted({*g._흐름, "buffett"}) and d["son"]["맞춤"]
        assert g._판[0] == 판 + 1                                      # 지어 둔 화면은 한 번만 버린다
        assert not any(v.get("announce") for v in d.values())          # 처음 넣은 사람은 '새 공시' 가 아니다

    def test_다_맞추기_전에_꺼져도_받은_것은_남고_다시_켜지면_마저_맞춘다(self, 받기, monkeypatch):
        d = {"buffett": self._대()}
        monkeypatch.setattr(g, "_자료", d)

        class 꺼짐(BaseException):
            pass

        def 맞추기(새것, *a):
            raise 꺼짐
        monkeypatch.setattr(g, "분할맞추기", 맞추기)
        with pytest.raises(꺼짐):
            g.새로받기()
        assert [k for k, _ in 받기 if not k.endswith("buffett")] == ["flow:griffin", "guru:griffin", "flow:son", "guru:son"]
        # 다시 켜졌다 — DB 에서 읽은 것은 확인한 때가 비어 있어, 있는 사람인데도 바로 받으러 간다
        남은 = dict(받기)
        monkeypatch.setattr(g, "_자료", {**d, "griffin": 남은["guru:griffin"], "son": 남은["guru:son"]})
        monkeypatch.setattr(g, "_시도한때", {})
        assert g._오래된가(4_000_000_000.0 - 1e9) is True
        다맞춤 = {gid: {**v, "checked_at": "2999-01-01T00:00:00+00:00"} for gid, v in g.자료().items()}
        monkeypatch.setattr(g, "_자료", 다맞춤)
        assert g._오래된가(4_000_000_000.0 - 1e9) is False

    def test_아무도_없던_때는_받는_대로_보인다(self, 받기, monkeypatch):
        d: dict = {}
        monkeypatch.setattr(g, "_자료", d)
        본 = []
        monkeypatch.setattr(g, "분할맞추기", lambda 새것, *a: 본.append(sorted(g.자료())) or set())
        g.새로받기()
        assert 본 == [["buffett", "griffin", "son"]]
