"""증권 번호가 바뀐 종목 잇기 · 이제 거래되지 않는 종목 · 운용사가 바뀐 대가.

회사가 본사를 옮기거나 주식을 병합하면 증권 번호(CUSIP)가 바뀐다. 안 이으면 가진 그대로인 종목이 '신규' 와 '매도' 로 갈려
보이고, 잘못 이으면 딴 회사끼리 '+377%' 가 된다(코헨의 바이오테크네가 'Biote Corp 에서 이어짐' 으로 나왔다)."""
from datetime import date

import pytest
from helpers import 한몸

g = 한몸("app.services.market.gurus")


def _미국(syms: dict, etf=()) -> dict:
    미국 = {"syms": dict(syms), "strip": {s.replace("-", ""): s for s in syms}, "full": True, "etf": set(etf), "names": {}}
    for s, n in 미국["syms"].items():
        미국["names"].setdefault(g.이름열쇠(n), []).append(s)
    return 미국


def _줄(cusip, 이름, 값, 주식, 종류="COM", **더):
    return {"cusip": cusip, "name": 이름, "cls": 종류, "value": float(값), "shares": float(주식), **더}


def _대(보유, 판것=(), 앞합=1000.0):
    return {"period": "2026-09-30", "prev_period": "2026-06-30", "filed": "2026-11-14", "prev_total": 앞합,
            "holdings": list(보유), "sold": list(판것), "total": sum(h["value"] for h in 보유), "count": len(보유)}


def _신규(cusip, 이름, 값, 주식, 종류="COM"):
    return _줄(cusip, 이름, 값, 주식, 종류, weight=1.0, change="new", change_pct=None, prev_shares=None, prev_value=None)


# ── 이름 ──────────────────────────────────────────────────
@pytest.mark.parametrize("앞, 뒤, 맞나", [
    ("FERGUSON PLC", "FERGUSON ENTERPRISES INC", True),
    ("Exxon Mobil Corp", "EXXONMOBIL HOLDINGS ORD", True),          # 붙여 쓰고 주식 종류까지 적었다
    ("BIOTE CORP", "BIO-TECHNE CORP", False),                       # 글자로는 앞부분이지만 낱말로는 아니다
    ("META PLATFORMS INC", "METALLUS INC", False),
    ("BRC INC", "BRC INC", False),                                  # 세 글자는 이름만으로는 모른다(티커까지 같을 때만)
])
def test_이름이_이어지는지는_낱말로_본다(앞, 뒤, 맞나):
    assert g.이어진이름(앞, 뒤) is 맞나 and g.이어진이름(뒤, 앞) is 맞나


def test_티커까지_같으면_짧은_이름이나_첫_낱말만_같아도_된다():
    assert g.어울리는이름("BRC INC", "BRC INC")
    assert g.어울리는이름("THE REAL BROKERAGE INC", "REAL REMAX GROUP INC")
    assert not g.어울리는이름("SUPERNUS PHARMACEUTICALS INC", "INDIVIOR PHARMACEUTICALS INC")
    assert not g.어울리는이름("", "BRC INC")


@pytest.mark.parametrize("이름, 열쇠", [
    ("EXXONMOBIL HOLDINGS CORPORATIO", "EXXONMOBIL"),               # 서른 글자에서 잘렸다(피셔)
    ("SKY HARBOUR GROUP CORPORATIO", "SKYHARBOUR"),
    ("NORTHWESTERN ENERGY GROUP IN", "NORTHWESTERNENERGY"),         # 스물여덟 글자 — INC 가 잘렸다
    ("CRINETICS PHARMACEUTICALS IN", "CRINETICSPHARMACEUTICALS"),
    ("ROCKET COS INC", "ROCKET"), ("Rocket Companies, Inc. Class A Common Stock", "ROCKET"),
    ("CHECK IN", "CHECKIN"), ("INVESTORS IN", "INVESTORSIN"),       # 칸이 남았으면 잘린 것이 아니다
    ("HAYMAKER ACQUISITION CORP I", "HAYMAKERACQUISITIONI"),        # 스팩의 번호
    ("LIMITED", ""), ("HOLDIN", "HOLDIN"),                          # 한 낱말뿐이면 그대로 본다
])
def test_칸이_모자라_잘린_회사_이름도_알아본다(이름, 열쇠):
    assert g.이름열쇠(이름) == 열쇠


def test_비슷한_이름의_딴_회사는_견줄_때_잇지_않는다():
    보유, 판것 = g.견주기({"09073M104": _줄("09073M104", "BIO-TECHNE CORP", 500, 100)},
                       {"090683103": _줄("090683103", "BIOTE CORP", 10, 21)})
    assert 보유[0]["change"] == "new" and "from_cusip" not in 보유[0] and len(판것) == 1


# ── 티커를 안 뒤에 다시 잇기 ────────────────────────────────
class Test다시잇기:
    미국 = _미국({"MQ": "Marqeta, Inc. Class A Common Stock", "SUPN": "Supernus Pharmaceuticals, Inc. Common Stock",
               "GOOGL": "Alphabet Inc. Class A Common Stock", "GOOG": "Alphabet Inc. Class C Capital Stock",
               "CCEP": "Coca-Cola Europacific Partners plc Ordinary Shares", "KO": "Coca-Cola Company (The) Common Stock"})

    def _표(self, **ftd):
        return {"ftd": {c: [t, 설명] for c, (t, 설명) in ftd.items()}, "miss": {}}

    def test_병합으로_번호가_바뀐_종목은_티커로_잇고_비율까지_맞춘다(self, monkeypatch):
        """4:1 병합 — 주식 수가 넷에 하나가 되고 한 주 값이 네 배가 됐다. 이름만으로는 이을 수 없었다(주식 수가 너무 다르다)"""
        표 = self._표(**{"57142B203": ("MQ", "MARQETA INC"), "57142B104": ("MQ", "MARQETA INC")})
        판 = _줄("57142B104", "MARQETA INC", 400, 100, prev_weight=40.0)
        d = {"cohen": _대([_신규("57142B203", "MARQETA INC", 510, 30)], [판])}
        옛것 = d["cohen"]
        assert g.번호_다시잇기(d, 표, self.미국) == ({"cohen"}, False)
        h = d["cohen"]["holdings"][0]
        assert (h["change"], h["from_cusip"], h["prev_shares"], h["prev_value"]) == ("reduce", "57142B104", 100.0, 400.0)
        assert d["cohen"]["sold"] == [] and 옛것["holdings"][0]["change"] == "new"      # 있던 줄은 그 자리에서 고치지 않는다
        # 병합 비율은 야후가 적은 것으로 — 25주가 30주가 됐다
        g.분할맞추기(d, {}, {"57142B203|2026-06-30|2026-09-30": 0.25})
        h = d["cohen"]["holdings"][0]
        assert (h["change"], h["change_pct"], h["split"]) == ("add", 20.0, 0.25)
        assert g.번호_다시잇기(d, 표, self.미국) == (set(), False)                       # 두 번 불러도 그대로

    def test_병합_비율을_모르면_늘렸는지_줄였는지_모르는_것으로(self):
        h = {**_신규("57142B203", "MARQETA INC", 510, 30), "change": "reduce", "change_pct": -70.0, "prev_shares": 100.0,
             "prev_value": 400.0, "from_cusip": "57142B104", "from_name": "MARQETA INC"}
        d = {"cohen": _대([h])}
        assert g.분할맞추기(d, {}, {}) == {"cohen"}
        assert (d["cohen"]["holdings"][0]["change"], d["cohen"]["holdings"][0]["change_pct"]) == (None, None)
        # 한 주 값이 그대로면(본사만 옮겼다) 적힌 대로 줄인 것이다
        옮김 = {**h, "shares": 78.7, "value": 340.0, "change_pct": -21.3}
        d = {"cohen": _대([옮김])}
        assert g.분할맞추기(d, {}, {}) == set() and d["cohen"]["holdings"][0]["change_pct"] == -21.3

    def test_티커는_같은데_이름이_딴_회사면_상장_목록과_안_맞는_쪽의_티커를_지운다(self, monkeypatch):
        """인디비어를 판 것이 '수퍼너스 매도' 로 나왔다 — 합치기로 한 두 회사라 결제 불이행 자료가 같은 티커를 적었다"""
        표 = self._표(**{"868459108": ("SUPN", "SUPERNUS PHARMACEUTICALS"), "45579U109": ("SUPN", "INDIVIOR")})
        d = {"cohen": _대([_신규("868459108", "SUPERNUS PHARMACEUTICALS INC", 500, 10)],
                         [_줄("45579U109", "INDIVIOR PHARMACEUTICALS INC", 300, 9, prev_weight=30.0)])}
        assert g.번호_다시잇기(d, 표, self.미국) == (set(), True)
        assert 표["ftd"]["45579U109"] == ["", "INDIVIOR"] and 표["ftd"]["868459108"][0] == "SUPN"
        assert d["cohen"]["holdings"][0]["change"] == "new" and len(d["cohen"]["sold"]) == 1
        monkeypatch.setattr(g, "_티커표", 표)
        줄 = g._붙이기(d["cohen"]["sold"][0], self.미국)
        assert 줄["symbol"] is None and 줄["display"] == "인디비어"       # 수퍼너스가 아니라 제 이름으로

    def test_한_곳이_이름을_이상하게_적어도_티커를_지우지_않고_잇는다(self):
        """같은 번호에 다른 대가들이 적은 이름까지 본다 — 엑슨모빌의 새 번호를 피셔만 잘린 이름으로 적어, 모두의 티커가 지워졌다"""
        미국 = _미국({"XOM": "Exxon Mobil Corporation Common Stock"})
        표 = self._표(**{"30233Q108": ("XOM", "EXXONMOBIL HOLDINGS CORP"), "30231G102": ("XOM", "EXXON MOBIL CORP")})
        옛 = _줄("30231G102", "EXXON MOBIL CORP", 90, 9.5, prev_weight=9.0)
        d = {"fisher": _대([_신규("30233Q108", "XOM HLDG TEXAS", 100, 10)], [옛]),
             "nps": _대([{**_신규("30233Q108", "EXXONMOBIL HOLDINGS CORP", 100, 10), "change": "same"}])}
        assert g.번호_다시잇기(d, 표, 미국) == ({"fisher"}, False)
        assert d["fisher"]["holdings"][0]["change"] == "add" and d["fisher"]["sold"] == []
        assert 표["ftd"]["30233Q108"][0] == "XOM"

    def test_이름으로_이었는데_둘_다_상장돼_있으면_도로_가른다(self):
        표 = self._표(**{"G25839104": ("CCEP", "COCA COLA EUROPACIFIC"), "191216100": ("KO", "COCA COLA CO")})
        표["alias"] = {"G25839104": "191216100"}
        h = {**_신규("G25839104", "COCA COLA EUROPACIFIC PARTNERS", 700, 10), "change": "add", "change_pct": 25.0,
             "prev_shares": 8.0, "prev_value": 500.0, "from_cusip": "191216100", "from_name": "COCA COLA CO"}
        d = {"gayner": _대([h], [_줄("X", "SMALL CO", 10, 1, prev_weight=1.0)])}
        assert g.번호_다시잇기(d, 표, self.미국) == ({"gayner"}, True)
        n, 판 = d["gayner"]["holdings"][0], d["gayner"]["sold"]
        assert n["change"] == "new" and n["change_pct"] is None and "from_cusip" not in n and n["prev_shares"] is None
        assert [(p["cusip"], p["value"], p["shares"], p.get("prev_weight")) for p in 판] == [
            ("191216100", 500.0, 8.0, 50.0), ("X", 10.0, 1.0, 1.0)]
        assert 표["alias"] == {}

    def test_한_종류를_팔고_다른_종류를_산_것은_티커가_달라_잇지_않는다(self):
        표 = self._표(**{"02079K107": ("GOOG", "ALPHABET INC CL C"), "02079K305": ("GOOGL", "ALPHABET INC CL A")})
        d = {"peltz": _대([_신규("02079K107", "ALPHABET INC", 500, 10, "CAP STK CL C")],
                         [_줄("02079K305", "ALPHABET INC", 300, 9, "CAP STK CL A", prev_weight=3.0)])}
        assert g.번호_다시잇기(d, 표, self.미국) == (set(), False)

    def test_바뀐_번호를_적어_두고_흐름은_옛_번호까지_찾는다(self, monkeypatch):
        표 = self._표(**{"57142B203": ("MQ", "MARQETA INC")})
        h = {**_신규("57142B203", "MARQETA INC", 510, 30), "change": "same", "change_pct": 0.0, "from_cusip": "57142B104"}
        d = {"cohen": _대([h])}
        assert g._번호_적어두기(d, 표) is True and 표["alias"] == {"57142B203": "57142B104"}
        assert g._번호_적어두기(d, 표) is False
        # 다음 분기에는 앞 분기도 새 번호라 줄에 옛 번호가 없다 — 적어 둔 것으로 잇는다
        다음 = {k: v for k, v in h.items() if k != "from_cusip"}
        monkeypatch.setattr(g, "_티커표", 표)
        monkeypatch.setattr(g, "_흐름", {"cohen": {"periods": {
            "2026-06-30": {"total": 1, "count": 1, "w": {"57142B104": 7.0}},
            "2026-09-30": {"total": 1, "count": 1, "w": {"57142B203": 8.0}}}}})
        assert g._흐름보기("cohen", [다음], [{"symbol": "MQ"}])["rows"][0]["weights"] == [7.0, 8.0]


# ── 이제 거래되지 않는 종목 ─────────────────────────────────
class Test없어진종목:
    미국 = _미국({"AAPL": "Apple Inc. Common Stock", "XYZ": "Block, Inc. Class A Common Stock"})

    def _받기(self, monkeypatch, 자료: dict):
        물은: list[str] = []

        def 받기(url, json으로=False):
            물은.append(url)
            for ym, 줄들 in 자료.items():
                if url == g.FTD_URL.format(ym=ym):
                    return 줄들
            import httpx
            요청 = httpx.Request("GET", url)
            raise httpx.HTTPStatusError("404", request=요청, response=httpx.Response(404, request=요청))
        monkeypatch.setattr(g, "_받기", 받기)
        monkeypatch.setattr(g, "ftd_읽기", lambda 본문, 찾을: {c: v for c, v in 본문.items() if c in 찾을})
        monkeypatch.setattr(g, "date", type("D", (), {"today": staticmethod(lambda: date(2026, 12, 26))}))
        return 물은

    def test_가장_새_두_반달에_없으면_거래가_끊긴_것이고_티커가_바뀐_것은_고친다(self, monkeypatch):
        물은 = self._받기(monkeypatch, {"202611b": {"852234103": ["XYZ", "BLOCK INC"], "037833100": ["AAPL", "APPLE"]},
                                   "202611a": {"OTC000001": ["OTCCO", "OTC CO"]}, "202610b": {"285512109": ["EA", "EA"]}})
        표 = {"ftd": {"037833100": ["AAPL", ""], "852234103": ["SQ", "SQUARE"], "285512109": ["EA", "ELECTRONIC ARTS"],
                     "OTC000001": ["OTCCO", "OTC CO"]}, "miss": {}}
        assert g.티커_다시보기(set(표["ftd"]), 표, self.미국, 지금=1e9) is True
        assert 표["ftd"]["852234103"] == ["XYZ", "BLOCK INC"]
        assert 표["live"]["off"] == {"285512109": 1} and 표["live"]["on"] == ["852234103", "OTC000001"]
        assert 표["live"]["yms"] == ["202611b", "202611a"]                    # 두 반달이면 된다 — 더 옛것은 받지 않는다
        assert g.FTD_URL.format(ym="202610b") not in 물은
        물은.clear()
        # 새로 볼 것이 없으면 이레 동안 다시 받지 않고, 생기면 하루 뒤에
        assert g.티커_다시보기(set(표["ftd"]), 표, self.미국, 지금=1e9 + 2 * 86400) is False and 물은 == []
        표["ftd"]["NEW000001"] = ["GONE", "GONE CO"]
        assert g.티커_다시보기(set(표["ftd"]), 표, self.미국, 지금=1e9 + 3600) is False
        assert g.티커_다시보기(set(표["ftd"]), 표, self.미국, 지금=1e9 + 2 * 86400) is True
        assert set(표["live"]["off"]) == {"285512109", "NEW000001"}

    def test_상장_목록을_다_못_읽었으면_보지_않는다(self, monkeypatch):
        물은 = self._받기(monkeypatch, {})
        assert g.티커_다시보기({"A"}, {"ftd": {"A": ["ZZZ", ""]}, "miss": {}}, {**self.미국, "full": False}, 지금=1e9) is False
        assert 물은 == []

    @pytest.mark.parametrize("티커, 이름, 종류, 설명, 없나", [
        ("EA", "ELECTRONIC ARTS INC", "COM", "ELECTRONIC ARTS INC", True),
        ("AAPL", "APPLE INC", "COM", "APPLE INC", False),                       # 상장 목록에 있다
        ("APPLX", "APPLE INC", "COM", "APPLE INC", False),                      # 같은 이름의 회사가 있다 — 번호만 바뀌었다
        ("CORZW", "CORE SCIENTIFIC INC", "COM", "CORE SCIENTIFIC", False),      # 다섯째 글자 W — 워런트
        ("GMEWS", "GAMESTOP CORP", "COM", "GAMESTOP", False),
        ("BRKPRA", "BRUKER CORP", "COM", "BRUKER", False),
        ("SMCI1", "SUPER MICRO", "PFD CONV", "SUPER MICRO", False),             # 종류가 우선주
        ("ABCD", "ABC ACQ", "COM", "ABC ACQ CORP UNIT 1 COM", False),           # 설명이 유닛
        ("", "MYSTERY CO", "COM", "", False),                                   # 티커를 모른다
    ])
    def test_보통주만_없어졌다고_한다(self, monkeypatch, 티커, 이름, 종류, 설명, 없나):
        표 = {"ftd": {"C": [티커, 설명]}, "miss": {}, "live": {"at": 1, "yms": [], "on": [], "off": {"C": 1}}}
        monkeypatch.setattr(g, "_티커표", 표)
        줄 = g._붙이기(_줄("C", 이름, 1, 1, 종류), self.미국)
        assert 줄.get("gone", False) is 없나
        표["live"]["off"] = {}
        assert "gone" not in g._붙이기(_줄("C", 이름, 1, 1, 종류), self.미국)      # 아직 안 봤으면 모른다

    def test_이름이_그대로면_어디서_이어졌는지_적지_않는다(self, monkeypatch):
        monkeypatch.setattr(g, "_티커표", {"ftd": {}, "miss": {}})
        assert "from_name" not in g._붙이기(_줄("C", "MARQETA INC", 1, 1, from_name="Marqeta Inc"), self.미국)
        assert "from_name" in g._붙이기(_줄("C", "FERGUSON ENTERPRISES INC", 1, 1, from_name="FERGUSON PLC"), self.미국)


# ── 운용사가 바뀐 대가 ──────────────────────────────────────
def test_운용사가_바뀐_대가는_그_앞_분기를_예전_운용사의_공시로(monkeypatch):
    """애크먼의 새 회사는 그 전부터 한 종목짜리 공시를 냈다 — 분기별 흐름이 네 분기 동안 '1종목' 이었다"""
    def 공시(acc, p, form="13F-HR"):
        return {"form": form, "acc": acc, "filed": p, "period": p}
    새것 = [공시("n1", "2025-12-31"), 공시("n2", "2026-03-31"), 공시("n3", "2026-06-30"), 공시("n4", "2026-09-30")]
    옛것 = [공시("o1", "2025-12-31"), 공시("o2", "2026-03-31"), 공시("o2a", "2026-03-31", "13F-HR/A"),
          공시("o3", "2026-06-30", "13F-HR/A")]
    monkeypatch.setattr(g, "_공시들_받기", lambda cik: ("새 회사", 새것) if cik == 1 else ("옛 회사", 옛것))
    대가 = {"id": "x", "cik": 1, "before": (2, "2026-03-31")}
    회사, 공시들 = g.대가의_공시들(대가)
    assert 회사 == "새 회사"
    assert sorted((f["acc"], f.get("cik")) for f in 공시들) == [("n3", None), ("n4", None), ("o1", 2), ("o2", 2), ("o2a", 2)]

    # 받는 폴더는 낸 회사의 번호로
    물은: list[str] = []

    def 받기(url, json으로=False):
        물은.append(url)
        raise OSError("끊김")
    monkeypatch.setattr(g, "_받기", 받기)
    for f in (공시들[0], 다른 := next(f for f in 공시들 if f.get("cik"))):
        with pytest.raises(OSError):
            g._한공시(1, f, False)
    assert "/data/1/" in 물은[0] and "/data/2/" in 물은[-1] and 다른["cik"] == 2

    # 예전 것을 못 받으면 지금 회사의 것만
    def 옛것만_실패(cik):
        if cik == 2:
            raise OSError("끊김")
        return "새 회사", 새것
    monkeypatch.setattr(g, "_공시들_받기", 옛것만_실패)
    assert g.대가의_공시들(대가)[1] == 새것
    애크먼 = g._대가["ackman"]
    assert 애크먼["before"][0] != 애크먼["cik"] and "before" not in g._메타(애크먼)
