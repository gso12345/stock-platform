"""투자 대가 — 덜 된 것 마무리: 같은 회사의 다른 증권 · 증권 번호가 바뀐 종목 · 분기별 흐름 · 업종 비중 ·
공시 뒤 수익률 · 야후가 적은 분할 · 새 공시 알림(팔로우).

바깥(SEC·야후)에는 묻지 않는다 — 받는 함수를 가짜로 바꿔 끼운다."""
from datetime import date, datetime

import pandas as pd
import pytest
from helpers import 한몸

from app.services.market.gurus.split_evidence import (
    야후분할 as 진짜_야후분할,  # conftest 가 검사마다 가짜로 바꾼다 — 진짜는 여기서
)

g = 한몸("app.services.market.gurus")


def _미국(syms: dict, etf=()) -> dict:
    미국 = {"syms": dict(syms), "strip": {s.replace("-", ""): s for s in syms}, "full": True, "etf": set(etf),
           "names": {}}
    for s, n in 미국["syms"].items():
        미국["names"].setdefault(g.이름열쇠(n), []).append(s)
    return 미국


def _줄(cusip, 이름, 값, 주식, 종류="COM"):
    return {"cusip": cusip, "name": 이름, "cls": 종류, "value": float(값), "shares": float(주식)}


# ── 티커 ──────────────────────────────────────────────────
class Test다른증권:
    def test_같은_회사의_워런트는_보통주로_잇지_않고_다른_종류로_보인다(self, monkeypatch):
        미국 = _미국({"OXY": "Occidental Petroleum Corporation Common Stock"})
        표 = {"ftd": {"674599105": ["OXY", "OCCIDENTAL PETROLEUM CORP"]}, "miss": {}}
        워런트 = _줄("674599162", "OCCIDENTAL PETROLEUM CORP", 100, 10)     # 13F 에 'COM' 으로 잘못 적혔다
        보통주 = _줄("674599105", "OCCIDENTAL PETROLEUM CORP", 900, 20)
        assert g.티커풀기(워런트, 표, 미국) == "" and g.티커풀기(보통주, 표, 미국) == "OXY"
        assert g.다른종류의_본티커(워런트, 표, 미국) == "OXY" and g.다른종류의_본티커(보통주, 표, 미국) == ""
        monkeypatch.setattr(g, "_티커표", 표)
        줄 = g._붙이기(워런트, 미국)
        assert 줄["symbol"] is None and 줄["market"] is None and 줄["display"].endswith(" (다른 종류)")
        assert g._붙이기(보통주, 미국)["symbol"] == "OXY"

    def test_다른_회사_이름이_같아도_발행사_번호가_다르면_그대로_잇는다(self):
        미국 = _미국({"ABC": "Abc Corporation Common Stock"})
        표 = {"ftd": {"111111105": ["ABC", "ABC CORP"]}, "miss": {}}
        assert g.티커풀기(_줄("222222105", "ABC CORP", 1, 1), 표, 미국) == "ABC"

    @pytest.mark.parametrize("번호, 티커, 공시이름, 설명, 보일", [
        ("097023AA1", "BAPRA", "BOEING CO", "BOEING CO DEP SH REPSTG 1/20 PFD", "보잉 (다른 종류)"),
        ("26441CAB5", "DUKU", "DUKE ENERGY CORP", "DUKE ENERGY CORP CORP UNIT", "듀크에너지 (다른 종류)"),
        ("808513AA9", "", "SCHWAB CHARLES CORP", "", "찰스슈왑 (다른 종류)"),       # 이름을 다르게 적었다 — 발행사 번호로 찾는다
        ("G9460GAA1", "VALWS", "VALARIS LTD", "VALARIS LTD WT", "발라리스 (다른 종류)"),       # 상장이 끝난 회사의 워런트
        ("999999AA1", "ZZZPRA", "UNKNOWN CO", "UNKNOWN CO PFD", "Unknown Co"),
        ("464287AA1", "", "ISHARES TR", "", "iShares Tr"),                      # 한 신탁의 다른 ETF — IVV 가 아니다
        ("921946AA1", "BAZZ", "BAZZ CORP", "BAZZ CORP", "Bazz Corp"),           # 티커의 앞 글자만 같은 딴 회사
    ])
    def test_우선주와_워런트는_그_회사_이름으로(self, monkeypatch, 번호, 티커, 공시이름, 설명, 보일):
        """예전엔 'Boeing Co' · 'Duke Energy Corp' 처럼 영문으로 나왔다"""
        미국 = _미국({"BA": "Boeing Company (The) Common Stock", "DUK": "Duke Energy Corporation Common Stock",
                   "SCHW": "Charles Schwab Corporation (The) Common Stock", "IVV": "iShares Core S&P 500 ETF"}, etf={"IVV"})
        표 = {"ftd": {"097023105": ["BA", "BOEING CO"], "26441C204": ["DUK", "DUKE ENERGY CORP"],
                     "808513105": ["SCHW", "SCHWAB CHARLES CORP"], "G9460G101": ["VAL", "VALARIS LTD"],
                     "464287200": ["IVV", "ISHARES CORE S&P 500 ETF"], **({번호: [티커, 설명]} if 티커 else {})}, "miss": {}}
        monkeypatch.setattr(g, "_티커표", 표)
        줄 = g._붙이기(_줄(번호, 공시이름, 1, 1), 미국)
        assert (줄["symbol"], 줄["market"], 줄["display"]) == (티커 or None, None, 보일)

    def test_상장이_끝난_회사는_한글_이름으로_티커를_딴_회사가_쓰면_그_회사로(self, monkeypatch):
        미국 = _미국({"AAPL": "Apple Inc. Common Stock"})
        표 = {"ftd": {"934423104": ["WBD", "WARNER BROS DISCOVERY INC SER A"]}, "miss": {}}
        monkeypatch.setattr(g, "_티커표", 표)
        줄 = _줄("934423104", "WARNER BROS DISCOVERY INC", 1, 1)
        assert (g._붙이기(줄, 미국)["symbol"], g._붙이기(줄, 미국)["market"]) == ("WBD", None)
        assert g._붙이기(줄, 미국)["display"] == "워너 브라더스 디스커버리"
        assert g._보낼줄(g._붙이기(줄, 미국))["en"] == "warner bros discovery"          # 영문으로도 찾는다
        나중 = _미국({"WBD": "Wood Board Design Inc. Common Stock"})
        assert g._붙이기(줄, 나중)["display"] == "Wood Board Design Inc."

    def test_종류가_여럿인데_DB_이름에_종류가_없으면_기호_끝_글자로(self):
        미국 = _미국({"BRK-A": "Berkshire Hathaway Inc.", "BRK-B": "Berkshire Hathaway Inc."})
        표 = {"ftd": {}, "miss": {}}
        assert g.티커풀기(_줄("084670108", "BERKSHIRE HATHAWAY INC DEL", 1, 1, "CL A"), 표, 미국) == "BRK-A"
        assert g.티커풀기(_줄("084670702", "BERKSHIRE HATHAWAY INC DEL", 1, 1, "CL B NEW"), 표, 미국) == "BRK-B"
        assert g.티커풀기(_줄("084670108", "BERKSHIRE HATHAWAY INC DEL", 1, 1, "COM"), 표, 미국) == ""
        assert g.티커풀기(_줄("084670108", "BERKSHIRE HATHAWAY INC CL A", 1, 1, "COM"), 표, 미국) == "BRK-A"      # 이름에 적었다


class Test번호바뀜:
    def test_본사를_옮겨_번호가_바뀐_종목은_다_판_것과_신규로_가르지_않는다(self):
        전 = {"G3421J106": _줄("G3421J106", "FERGUSON PLC", 6_100, 100, "ORD SHS")}
        지금 = {"31488V107": _줄("31488V107", "FERGUSON ENTERPRISES INC", 7_300, 78.7)}
        보유, 판것 = g.견주기(지금, 전)
        assert 판것 == []
        h = 보유[0]
        assert (h["change"], h["change_pct"]) == ("reduce", -21.3)
        assert h["from_cusip"] == "G3421J106" and h["from_name"] == "FERGUSON PLC"
        assert h["prev_shares"] == 100 and h["prev_value"] == 6_100
        저장 = g._줄이기(h)
        assert 저장["from_cusip"] == "G3421J106" and 저장["from_name"] == "FERGUSON PLC"

    def test_같은_회사의_다른_종류나_너무_다른_수나_둘_이상_맞으면_잇지_않는다(self):
        # 구글 A주를 다 팔고 C주를 샀다 — 발행사 번호(앞 여섯 자리)가 같다
        보유, 판것 = g.견주기({"02079K107": _줄("02079K107", "ALPHABET INC", 1, 10, "CAP STK CL C")},
                           {"02079K305": _줄("02079K305", "ALPHABET INC", 1, 10, "CAP STK CL A")})
        assert 보유[0]["change"] == "new" and len(판것) == 1
        # 주식 수가 다섯 배 넘게 다르다
        보유, 판것 = g.견주기({"31488V107": _줄("31488V107", "FERGUSON ENTERPRISES INC", 1, 1000)},
                           {"G3421J106": _줄("G3421J106", "FERGUSON PLC", 1, 100)})
        assert 보유[0]["change"] == "new" and len(판것) == 1
        # 새로 산 것 둘이 같은 이름으로 맞는다 — 어느 것인지 모른다
        보유, 판것 = g.견주기({"31488V107": _줄("31488V107", "FERGUSON ENTERPRISES INC", 2, 100),
                            "31488V990": _줄("31488V990", "FERGUSON ENTERPRISES INC", 1, 100)},
                           {"G3421J106": _줄("G3421J106", "FERGUSON PLC", 1, 100)})
        assert {h["change"] for h in 보유} == {"new"} and len(판것) == 1

    def test_번호가_바뀐_줄은_분할을_맞춰_볼_때_같은_번호끼리에서_뺀다(self):
        h = {**_줄("31488V107", "FERGUSON ENTERPRISES INC", 7_300, 78.7), "weight": 100.0, "change": "reduce",
             "change_pct": -21.3, "prev_shares": 100.0, "prev_value": 6_100.0, "from_cusip": "G3421J106",
             "from_name": "FERGUSON PLC"}
        d = {"peltz": {"period": "2026-09-30", "prev_period": "2026-06-30", "holdings": [h], "sold": []}}
        assert g.분할맞추기(d, {}, {}) == set() and d["peltz"]["holdings"][0]["change_pct"] == -21.3


class Test가진대가_점꼴:
    def test_주소가_점_꼴이어도_DB_의_줄표_꼴로_찾는다(self, monkeypatch):
        v = {"id": "gayner", "period": "2026-09-30", "filed": "2026-11-14", "prev_period": "2026-06-30",
             "holdings": [{**_줄("084670702", "BERKSHIRE HATHAWAY INC DEL", 500, 1, "CL B NEW"), "weight": 5.0,
                           "change": "same", "change_pct": 0.0}], "sold": []}
        monkeypatch.setattr(g, "_자료", {"gayner": v})
        monkeypatch.setattr(g, "_티커표", {"ftd": {"084670702": ["BRKB", ""]}, "miss": {}})
        monkeypatch.setattr(g, "_미국표", lambda: _미국({"BRK-B": "Berkshire Hathaway Inc. Class B"}))
        monkeypatch.setattr(g, "기준분기", lambda 오늘=None: "2026-09-30")
        g._화면캐시.clear()
        for 주소 in ("BRK.B", "brk.b", "BRK-B"):
            x = g.가진대가(주소)
            assert x["symbol"] == "BRK-B" and [h["id"] for h in x["holders"]] == ["gayner"]


# ── 분기별 흐름 ────────────────────────────────────────────
_분기들 = ["2024-09-30", "2024-12-31", "2025-03-31", "2025-06-30", "2025-09-30", "2025-12-31",
          "2026-03-31", "2026-06-30", "2026-09-30"]


def _공시들(*더):
    return [{"form": "13F-HR", "acc": f"0001-{i:02d}", "period": p, "filed": p} for i, p in enumerate(_분기들)] + list(더)


def _분기자료(p, 값들: dict):
    return {"period": p, "filed": p, "accession": "x", "amended": False, "last_filed": p, "accessions": ["x"],
            "holdings": {c: {"cusip": c, "name": c, "cls": "COM", "value": float(v), "shares": 1.0}
                         for c, v in 값들.items()}, "options": {}, "bonds": {}}


class Test흐름:
    def test_없는_분기만_받고_여덟_분기만_남기고_고친_공시가_붙으면_그_분기만_다시(self, monkeypatch):
        받은: list[str] = []

        def 분기자료(cik, p, 공시들):
            받은.append(p)
            return _분기자료(p, {"A": 30, "B": 70})
        monkeypatch.setattr(g, "분기자료", 분기자료)
        흐름: dict = {}
        g._흐름채우기(1, _공시들(), 흐름, {})
        assert sorted(흐름["periods"]) == _분기들[-8:] and sorted(받은) == _분기들[-8:]
        한분기 = 흐름["periods"]["2026-09-30"]
        assert 한분기["total"] == 100 and 한분기["count"] == 2 and 한분기["w"] == {"B": 70.0, "A": 30.0}
        받은.clear()
        g._흐름채우기(1, _공시들(), 흐름, {})
        assert 받은 == []                                   # 출처(공시 번호들)가 그대로면 다시 받지 않는다
        고친 = {"form": "13F-HR/A", "acc": "0001-99", "period": "2026-06-30", "filed": "2026-08-20"}
        g._흐름채우기(1, _공시들(고친), 흐름, {})
        assert 받은 == ["2026-06-30"]
        # 새 분기가 나오면 가장 오래된 분기를 버린다
        새 = {"form": "13F-HR", "acc": "0001-50", "period": "2026-12-31", "filed": "2027-02-10"}
        g._흐름채우기(1, _공시들(새), 흐름, {})
        assert sorted(흐름["periods"]) == [*_분기들[-7:], "2026-12-31"]

    def test_한_분기를_못_받아도_나머지는_채우고_받은_분기는_다시_받지_않는다(self, monkeypatch):
        받은: list[str] = []

        def 분기자료(cik, p, 공시들):
            받은.append(p)
            if p == "2025-03-31":
                raise OSError("끊김")
            return _분기자료(p, {"A": 1})
        monkeypatch.setattr(g, "분기자료", 분기자료)
        흐름: dict = {}
        g._흐름채우기(1, _공시들(), 흐름, {"2026-09-30": _분기자료("2026-09-30", {"A": 1, "B": 3})})
        assert "2025-03-31" not in 흐름["periods"] and len(흐름["periods"]) == 7
        assert "2026-09-30" not in 받은 and 흐름["periods"]["2026-09-30"]["w"] == {"B": 75.0, "A": 25.0}

    def test_공시가_그대로여도_흐름은_채운다(self, monkeypatch):
        monkeypatch.setattr(g, "_공시들_받기", lambda cik: ("X", _공시들()))
        monkeypatch.setattr(g, "분기자료", lambda cik, p, 공시들: _분기자료(p, {"A": 1}))
        전값 = {"source": sorted(f["acc"] for f in _공시들() if f["period"] in _분기들[-2:]), "v": g.자료판,
               "period": "2026-09-30"}
        흐름: dict = {}
        v = g.한사람받기(g._대가["buffett"], 전값, 흐름)
        assert v["period"] == "2026-09-30" and len(흐름["periods"]) == 8

    def test_상세의_흐름은_오래된_분기부터_지금_상위_종목의_분기별_비중(self, monkeypatch):
        h = [{**_줄("037833100", "APPLE INC", 60, 1), "weight": 60.0, "change": "add", "change_pct": 5.0},
             {**_줄("31488V107", "FERGUSON ENTERPRISES INC", 40, 1), "weight": 40.0, "change": "reduce",
              "change_pct": -21.3, "from_cusip": "G3421J106", "from_name": "FERGUSON PLC"}]
        v = {"id": "peltz", "cik": 1345471, "period": "2026-09-30", "filed": "2026-11-14",
             "prev_period": "2026-06-30", "total": 100, "count": 2, "holdings": h, "sold": []}
        monkeypatch.setattr(g, "_자료", {"peltz": v})
        monkeypatch.setattr(g, "_티커표", {"ftd": {"037833100": ["AAPL", ""]}, "miss": {}})
        monkeypatch.setattr(g, "_미국표", lambda: _미국({"AAPL": "Apple Inc. Common Stock"}))
        monkeypatch.setattr(g, "기준분기", lambda 오늘=None: "2026-09-30")
        monkeypatch.setattr(g, "_흐름", {"peltz": {"periods": {
            "2026-09-30": {"filed": "2026-11-14", "total": 100, "count": 2, "w": {"037833100": 60.0, "31488V107": 40.0}},
            "2026-03-31": {"filed": "2026-05-15", "total": 80, "count": 3, "w": {"G3421J106": 50.0}},
            "2026-06-30": {"filed": "2026-08-14", "total": 90, "count": 2, "w": {"037833100": 45.0, "G3421J106": 55.0}},
        }}})
        g._화면캐시.clear()
        f = g.상세("peltz")["flow"]
        assert f["periods"] == ["2026-03-31", "2026-06-30", "2026-09-30"]
        assert f["totals"] == [80, 90, 100] and f["counts"] == [3, 2, 2]
        assert f["rows"][0]["symbol"] == "AAPL" and f["rows"][0]["weights"] == [None, 45.0, 60.0]
        assert f["rows"][1]["weights"] == [50.0, 55.0, 40.0]         # 옛 번호(G3421J106)로도 찾는다
        # 한 분기뿐이면 흐름이 없다
        monkeypatch.setattr(g, "_흐름", {"peltz": {"periods": {"2026-09-30": {"w": {}}}}})
        g._화면캐시.clear()
        assert g.상세("peltz")["flow"] is None


# ── 업종 비중 ──────────────────────────────────────────────
def test_업종_비중은_나스닥_분류로_묶고_ETF_와_모르는_것은_따로(monkeypatch):
    h = [{**_줄("037833100", "APPLE INC", 50, 1), "weight": 50.0},
         {**_줄("594918104", "MICROSOFT CORP", 20, 1), "weight": 20.0},
         {**_줄("191216100", "COCA COLA CO", 15, 1), "weight": 15.0},
         {**_줄("464287200", "ISHARES TR", 10, 1, "CORE S&P500 ETF"), "weight": 10.0},
         {**_줄("999999999", "MYSTERY CO", 5, 1), "weight": 5.0}]
    v = {"id": "buffett", "cik": 1067983, "period": "2026-09-30", "filed": "2026-11-14", "prev_period": None,
         "total": 100, "count": 5, "holdings": h, "sold": []}
    monkeypatch.setattr(g, "_자료", {"buffett": v})
    monkeypatch.setattr(g, "_티커표", {"ftd": {"037833100": ["AAPL", ""], "594918104": ["MSFT", ""],
                                              "191216100": ["KO", ""], "464287200": ["IVV", ""]}, "miss": {}})
    monkeypatch.setattr(g, "_미국표", lambda: _미국({"AAPL": "Apple", "MSFT": "Microsoft", "KO": "Coca-Cola",
                                                   "IVV": "iShares Core S&P 500 ETF"}, etf={"IVV"}))
    monkeypatch.setattr(g, "_나스닥분류", lambda: {"AAPL": ["Technology", "Computer Manufacturing", "United States"],
                                                 "MSFT": ["Technology", "Software", "United States"],
                                                 "KO": ["Consumer Staples", "Beverages", "United States"]})
    monkeypatch.setattr(g, "기준분기", lambda 오늘=None: "2026-09-30")
    g._화면캐시.clear()
    assert g.상세("buffett")["sectors"] == [{"name": "기술", "weight": 70.0}, {"name": "필수소비재", "weight": 15.0},
                                           {"name": "ETF", "weight": 10.0}, {"name": "기타", "weight": 5.0}]
    # 분류를 아직 못 받았으면 다 '기타' 로 보이지 않게 비운다
    monkeypatch.setattr(g, "_나스닥분류", lambda: {})
    g._화면캐시.clear()
    assert g.상세("buffett")["sectors"] == []


def test_나스닥이_비워_둔_업종은_같은_회사의_다른_종목과_보충표로(monkeypatch):
    """사용자: "기타라고 표시되는 부분의 비중이 너무 많은 거 같아" — 나스닥 목록은 해외 회사(CNI)·우리 종목 DB 에 없는
    우선주(BRKRP)·꼴이 다른 기호(BRK.B)의 업종을 모른다. 운영에서 버리의 19%(BRKRP)가 '기타' 였다"""
    h = [{**_줄("136375102", "CANADIAN NATL RY CO", 40, 1), "weight": 40.0},           # 나스닥 업종이 빈 해외 회사
         {**_줄("116794207", "BRUKER CORP", 30, 1, "PFD CONV SER A"), "weight": 30.0},  # DB 에 없는 우선주
         {**_줄("084670702", "BERKSHIRE HATHAWAY INC DEL", 20, 1, "CL B NEW"), "weight": 20.0},
         {**_줄("999999999", "MYSTERY CO", 10, 1), "weight": 10.0}]
    v = {"id": "gates", "cik": 1166559, "period": "2026-09-30", "filed": "2026-11-14", "prev_period": None,
         "total": 100, "count": 4, "holdings": h, "sold": []}
    monkeypatch.setattr(g, "_자료", {"gates": v})
    monkeypatch.setattr(g, "_티커표", {"ftd": {"136375102": ["CNI", ""], "116794207": ["BRKRP", ""],
                                              "084670702": ["BRK-B", ""]}, "miss": {}})
    monkeypatch.setattr(g, "_미국표", lambda: _미국({"CNI": "Canadian National Railway Company Common Stock",
                                                   "BRKR": "Bruker Corporation Common Stock",
                                                   "BRK-B": "Berkshire Hathaway Inc. Class B"}))
    monkeypatch.setattr(g, "_나스닥분류", lambda: {"CNI": ("", "", "Canada"),              # 업종이 비었다
                                                 "BRKR": ("Industrials", "Industrial Machinery", "United States"),
                                                 "BRK.B": ("Finance", "Property-Casualty Insurers", "United States")})
    monkeypatch.setattr(g, "기준분기", lambda 오늘=None: "2026-09-30")
    g._화면캐시.clear()
    assert g.상세("gates")["sectors"] == [{"name": "산업재", "weight": 70.0}, {"name": "금융", "weight": 20.0},
                                         {"name": "기타", "weight": 10.0}]


def test_나스닥_목록에_없는_버크셔와_에너지_트랜스퍼도_업종으로(monkeypatch):
    """운영(2026-12-19): 나스닥 목록에 버크셔 A·B 가 없어 게이츠 재단의 21%·리루의 15%·게이너의 12% 가, 에너지
    트랜스퍼(ET)가 없어 쿠퍼먼의 8% 가 '기타' 였다. 결제 불이행 자료의 티커는 구분자가 없다(BRKB)"""
    h = [{**_줄("084670702", "BERKSHIRE HATHAWAY INC DEL", 50, 1, "CL B NEW"), "weight": 50.0},
         {**_줄("084670108", "BERKSHIRE HATHAWAY INC DEL", 20, 1, "CL A"), "weight": 20.0},
         {**_줄("29273V100", "ENERGY TRANSFER L P", 30, 1, "COM UT LTD PTN"), "weight": 30.0}]
    v = {"id": "lilu", "cik": 1709323, "period": "2026-09-30", "filed": "2026-11-14", "prev_period": None,
         "total": 100, "count": 3, "holdings": h, "sold": []}
    monkeypatch.setattr(g, "_자료", {"lilu": v})
    monkeypatch.setattr(g, "_티커표", {"ftd": {"084670702": ["BRKB", ""], "084670108": ["BRKA", ""],
                                              "29273V100": ["ET", ""]}, "miss": {}})
    monkeypatch.setattr(g, "_미국표", lambda: _미국({"BRK-A": "Berkshire Hathaway Inc.", "BRK-B": "Berkshire Hathaway Inc.",
                                                   "ET": "Energy Transfer LP Common Units"}))
    monkeypatch.setattr(g, "_나스닥분류", lambda: {"EPD": ("Utilities", "Natural Gas Distribution", "United States")})
    monkeypatch.setattr(g, "기준분기", lambda 오늘=None: "2026-09-30")
    g._화면캐시.clear()
    상세 = g.상세("lilu")
    assert [x["symbol"] for x in 상세["holdings"]] == ["BRK-B", "BRK-A", "ET"]
    assert 상세["sectors"] == [{"name": "금융", "weight": 70.0}, {"name": "유틸리티", "weight": 30.0}]


def test_종목_DB_에_없는_ETF_는_이름으로_ETF(monkeypatch):
    """우드의 'ARK 21Shares Bitcoin ETF'(현물 비트코인 ETF — 우리 ETF 목록에 없다)가 업종 원에서 '기타' 였다.
    이름에 ETF 가 들었어도 업종을 아는 회사는 그 업종이다(이름이 아니라 업종을 먼저 본다)"""
    h = [{**_줄("00215H100", "ARK 21Shares Bitcoin ETF", 30, 1, "SHS"), "weight": 30.0},
         {**_줄("000000001", "ETF MANAGERS GROUP COMMODITY", 10, 1), "weight": 10.0},     # 설명으로도 안다
         {**_줄("037833100", "APPLE INC", 60, 1), "weight": 60.0}]
    v = {"id": "wood", "cik": 1697748, "period": "2026-09-30", "filed": "2026-11-14", "prev_period": None,
         "total": 100, "count": 3, "holdings": h, "sold": []}
    monkeypatch.setattr(g, "_자료", {"wood": v})
    monkeypatch.setattr(g, "_티커표", {"ftd": {"00215H100": ["ARKB", "ARK 21SHARES BITCOIN ETF"],
                                              "000000001": ["ZZZQ", "SOME COMMODITY ETP"],
                                              "037833100": ["AAPL", "APPLE INC"]}, "miss": {}})
    monkeypatch.setattr(g, "_미국표", lambda: _미국({"AAPL": "Apple Inc. Common Stock"}))
    monkeypatch.setattr(g, "_나스닥분류", lambda: {"AAPL": ("Technology", "Computer Manufacturing", "United States")})
    monkeypatch.setattr(g, "기준분기", lambda 오늘=None: "2026-09-30")
    g._화면캐시.clear()
    assert g.상세("wood")["sectors"] == [{"name": "기술", "weight": 60.0}, {"name": "ETF", "weight": 40.0}]


def test_업종_분류를_새로_받아도_내용이_같으면_지어_둔_상세를_쓴다(monkeypatch):
    """나스닥 목록은 자주 새로 받는다 — 받을 때마다 판을 올리면 모두의 상세를 다 다시 짓는다"""
    R = 한몸("app.services.market.ranking_service")
    monkeypatch.setattr(R, "나스닥_분류", lambda: {"AAPL": ("Technology", "", "")})     # 부를 때마다 새 dict
    판 = g._분류판(g._나스닥분류())
    assert g._분류판(g._나스닥분류()) == 판
    monkeypatch.setattr(R, "나스닥_분류", lambda: {"AAPL": ("Finance", "", "")})
    assert g._분류판(g._나스닥분류()) == 판 + 1

    def 터짐():
        raise RuntimeError("분류 못 읽음")
    monkeypatch.setattr(R, "나스닥_분류", 터짐)
    assert g._나스닥분류() == {} and g._분류판({}) == g._분류판({})


# ── 공시 뒤 수익률 ─────────────────────────────────────────
def _초(날: str) -> int:
    return int(datetime.fromisoformat(날 + "T14:30:00+00:00").timestamp())


_종가 = {"AAPL": [(_초("2026-11-13"), 100.0), (_초("2026-11-16"), 110.0), (_초("2026-12-18"), 121.0)],
        "KO": [(_초("2026-11-16"), 50.0), (_초("2026-12-18"), 45.0)],
        "NEWCO": [(_초("2026-12-01"), 10.0), (_초("2026-12-18"), 20.0)],       # 공시 뒤에 상장했다 — 못 잰다
        "SPY": [(_초("2026-11-13"), 490.0), (_초("2026-11-16"), 500.0), (_초("2026-12-18"), 525.0)]}


class Test수익률:
    def test_날짜와_종가를_함께_읽는다_두_모양(self):
        pf = 한몸("app.services.market.price_fetcher")
        v8 = {"AAPL": {"symbol": "AAPL", "timestamp": [1, 2, 3], "close": [10, None, 12]}}
        assert pf.날짜종가들_읽기(v8) == {"AAPL": [(1, 10.0), (3, 12.0)]}
        v7 = {"spark": {"result": [{"symbol": "SPY", "response": [{
            "meta": {"symbol": "SPY"}, "timestamp": [1, 2], "indicators": {"quote": [{"close": [100, 110]}]}}]}]}}
        assert pf.날짜종가들_읽기(v7) == {"SPY": [(1, 100.0), (2, 110.0)]}
        assert pf.날짜종가들_읽기("x") == {} and pf.날짜종가들_읽기({"A": {"timestamp": [1], "close": [0]}}) == {}

    def test_공시한_날_종가에_그_비중대로_샀다면(self):
        d = {"buffett": {"period": "2026-09-30", "filed": "2026-11-16"}}
        r = g.수익률_계산({"buffett": [("AAPL", 60.0), ("KO", 30.0), ("NEWCO", 10.0)]}, _종가, d)["buffett"]
        # 애플 +10% · 코카콜라 -10% → (60×10 − 30×10) ÷ 90 = 3.33% · 덮은 비중 90% · SPY +5%
        assert r == {"period": "2026-09-30", "since": "2026-11-16", "asof": "2026-12-18", "ret": 3.33,
                     "cover": 90.0, "spy": 5.0}
        # 주말에 낸 공시는 그 전 마지막 종가로
        d["buffett"]["filed"] = "2026-11-15"
        assert g.수익률_계산({"buffett": [("AAPL", 1.0)]}, _종가, d)["buffett"]["ret"] == 21.0
        # 덮은 종목이 없으면 빼고
        assert g.수익률_계산({"buffett": [("NEWCO", 1.0)]}, _종가, d) == {}

    def test_대상은_비중_큰_것부터_팔십_퍼센트까지_티커를_아는_것만(self, monkeypatch):
        h = [{**_줄(f"00000000{i}", f"CO{i}", 1, 1), "weight": w} for i, w in enumerate((50.0, 25.0, 10.0, 15.0))]
        표 = {"ftd": {"000000000": ["AAA", ""], "000000002": ["CCC", ""], "000000003": ["DDD", ""]}, "miss": {}}
        monkeypatch.setattr(g, "_티커표", 표)
        미국 = _미국({"AAA": "A", "CCC": "C", "DDD": "D"})
        d = {"buffett": {"filed": "2026-11-16", "holdings": h},
             "burry": {"filed": "2025-05-15", "holdings": h}}           # 한 해 넘게 공시를 멈췄다 — 안 잰다
        대상 = g._수익률_대상(d, 미국, date(2026, 12, 19))
        assert 대상 == {"buffett": [("AAA", 50.0), ("CCC", 10.0)]}    # 50+25 → 75%, +10 → 85% 에서 멈춘다

    def test_재면_남기고_목록과_상세에_지금_공시의_것만_보인다(self, monkeypatch):
        h = [{**_줄("037833100", "APPLE INC", 60, 1), "weight": 60.0}, {**_줄("191216100", "COCA COLA CO", 40, 1),
                                                                      "weight": 40.0}]
        d = {"buffett": {"id": "buffett", "cik": 1067983, "period": "2026-09-30", "filed": "2026-11-16",
                         "prev_period": None, "total": 100, "count": 2, "holdings": h, "sold": []}}
        monkeypatch.setattr(g, "_자료", d)
        monkeypatch.setattr(g, "_티커표", {"ftd": {"037833100": ["AAPL", ""], "191216100": ["KO", ""]}, "miss": {}})
        monkeypatch.setattr(g, "_미국표", lambda: _미국({"AAPL": "Apple", "KO": "Coca-Cola"}))
        monkeypatch.setattr(g, "기준분기", lambda 오늘=None: "2026-09-30")
        monkeypatch.setattr(g, "_수익률", {})
        monkeypatch.setattr(g, "_상태", {**g._상태, "failed": [], "needs_contact": False})
        쓴: list = []
        monkeypatch.setattr(g, "_db_쓰기", lambda 열쇠, 값: 쓴.append((열쇠, 값)))
        물은: list = []

        async def 가짜종가(종목들, 기간="1y", 읽기=None):
            물은.append((list(종목들), 기간))
            return {k: v for k, v in _종가.items() if k in 종목들}
        pf = 한몸("app.services.market.price_fetcher")
        monkeypatch.setattr(pf, "fetch_yf_closes", 가짜종가)
        assert g.수익률_재기() is True
        assert 물은 == [(["AAPL", "KO", "SPY"], "3mo")]
        assert 쓴[0][0] == "returns" and g._수익률["seen"] == {"buffett": "2026-11-16"}
        g._화면캐시.clear()
        기대 = {"since": "2026-11-16", "asof": "2026-12-18", "ret": 2.0, "cover": 100.0, "spy": 5.0}
        assert g.상세("buffett")["returns"] == 기대
        assert next(x for x in g.목록()["gurus"] if x["id"] == "buffett")["returns"] == 기대
        # 새 분기 공시가 들어오면 옛 공시로 잰 값은 안 보인다
        d["buffett"] = {**d["buffett"], "period": "2026-12-31", "filed": "2027-02-14"}
        g._판[0] += 1
        assert g.상세("buffett")["returns"] is None

    def test_잴_때가_됐을_때만_뒤에서_잰다(self, monkeypatch):
        import threading as 진짜
        잰: list = []
        monkeypatch.setattr(g, "수익률_재기", lambda: 잰.append(1) or True)
        # 진짜 메모리를 보면 CI 에서 시험 프로세스가 커졌을 때(387/512MB, 76%) 재기가 막혀 흔들렸다
        from app.core import memory
        monkeypatch.setattr(memory, "has_headroom", lambda *a, **k: True)

        class 바로:
            def __init__(self, target, **k):
                self.target = target

            def start(self):
                self.target()
        monkeypatch.setattr(g, "threading", type("T", (), {"Thread": 바로, "Lock": 진짜.Lock}))
        monkeypatch.setattr(g, "_자료", {"buffett": {"filed": "2026-11-16", "holdings": [{}]}})
        monkeypatch.setattr(g, "_수익률시도", [0.0])
        monkeypatch.setattr(g, "_수익률중", [False])
        지금 = __import__("time").time()
        monkeypatch.setattr(g, "_수익률", {"at": 지금, "seen": {"buffett": "2026-11-16"}, "gurus": {}})
        assert g.수익률_확인() is False and 잰 == []                 # 방금 쟀고 공시도 그대로
        monkeypatch.setattr(g, "_수익률", {"at": 지금, "seen": {"buffett": "2026-08-14"}, "gurus": {}})
        assert g.수익률_확인() is True and 잰 == [1]                 # 새 공시
        assert g.수익률_확인() is False                              # 방금 재러 갔다 — 한 시간은 쉰다
        monkeypatch.setattr(g, "_수익률시도", [0.0])
        monkeypatch.setattr(g, "_수익률", {"at": 지금 - g.수익률간격 - 1, "seen": {"buffett": "2026-11-16"}})
        assert g.수익률_확인() is True and 잰 == [1, 1]              # 열두 시간이 지났다
        # 메모리가 모자라면 시작하지 않고 시도로도 치지 않는다 — 다음 5분에 다시 본다
        monkeypatch.setattr(memory, "has_headroom", lambda *a, **k: False)
        monkeypatch.setattr(g, "_수익률시도", [0.0])
        monkeypatch.setattr(g, "_수익률", {"at": 0.0, "seen": {}})
        assert g.수익률_확인() is False and 잰 == [1, 1] and g._수익률시도[0] == 0.0


# ── 야후가 적은 분할 ───────────────────────────────────────
class Test야후분할:
    짝 = [(520.0, 100.0, 54_600.0, 40_000.0)]      # 4:1 로 나눈 뒤 520주 — 실은 30% 늘렸다(한 주 400 → 105달러)

    def test_SEC_가_모르면_야후가_적은_분할로_알아본다(self):
        assert g.분할정하기(self.짝)[0] is None                       # 혼자 가졌고 그 분기에 사고팔아 못 알아본다
        r, 배수 = g.분할정하기(self.짝, None, 4.0)
        assert r == 4.0 and 배수 == [4.0] and g._변화(520, 100, 배수[0]) == ("add", 30.0)
        assert g.분할정하기(self.짝, None, 1.0)[0] is None           # 야후가 그 사이에 나누지 않았다고 했다
        # SEC 가 정하면 SEC 를 믿는다
        assert g.분할정하기(self.짝, [1.0, True], 4.0)[0] is None
        # 3:2 같은 비율도 — 한 주 값이 그쪽으로 움직였을 때만
        assert g.분할정하기([(150.0, 100.0, 15_750.0, 15_000.0)], None, 1.5)[0] == 1.5
        assert g.분할정하기([(150.0, 100.0, 15_750.0, 10_500.0)], None, 1.5)[0] is None

    def test_분사_조정_비율은_분할로_보지_않는다(self):
        # 미들비 — 회사를 쪼개 내보내 한 주 값이 40% 빠졌고 야후는 분할 칸에 1.243 을 적었다. 달리오는 실은 두 배 넘게 샀다
        짝 = [(50_768.0, 24_211.0, 5_258_549.0, 4_164_534.0)]
        assert g.분할정하기(짝, [0.9232, True], 1.243)[0] is None
        assert g._변화(50_768, 24_211, g.분할정하기(짝, [0.9232, True], 1.243)[1][0]) == ("add", 109.69)
        assert g._야후로(1.243, 0.6) is g._없음 and g._야후로(1.2501, 0.75) == 1.25

    def test_분할_없음은_가진_사람이_하나일_때만_믿는다(self):
        # 둘이 같이 딱 4배로 넘겼다 — 야후가 '분할 없음' 이라 해도(다른 종목을 물었을 수 있다) 둘의 주식 수를 믿는다
        둘 = [(400.0, 100.0, 10_500.0, 10_000.0), (800.0, 200.0, 21_000.0, 20_000.0)]
        assert g.분할정하기(둘, None, 1.0)[0] == 4.0
        # 혼자 딱 두 배로 샀는데 한 주 값이 반 토막 — 예전엔 2:1 분할로 봤다. 야후가 분할 없다고 하면 그대로 '추가'
        혼자 = [(200.0, 100.0, 10_000.0, 10_000.0)]
        assert g.분할정하기(혼자)[0] == 2.0 and g.분할정하기(혼자, None, 1.0)[0] is None

    def test_분할맞추기는_받아_둔_야후_증거를_쓴다(self, monkeypatch):
        h = {**_줄("ABC123456", "ABC CO", 54_600, 520), "weight": 100.0, "change": "add", "change_pct": 420.0,
             "prev_shares": 100.0, "prev_value": 40_000.0}
        d = {"dalio": {"period": "2026-09-30", "prev_period": "2026-06-30", "holdings": [h], "sold": []}}
        monkeypatch.setattr(g, "_분할증거", {"yahoo": {"ABC123456|2026-06-30|2026-09-30": 4.0}})
        assert g.분할맞추기(d, {}) == {"dalio"}
        x = d["dalio"]["holdings"][0]
        assert (x["change"], x["change_pct"], x["split"]) == ("add", 30.0, 4.0)

    def test_SEC_로_못_정한_후보만_한_번씩_묻고_막히면_그만(self, monkeypatch):
        def 대(cusip, 앞값, 지금값):
            return {"period": "2026-09-30", "prev_period": "2026-06-30", "holdings": [
                {**_줄(cusip, cusip, 지금값, 100), "prev_shares": 100.0, "prev_value": float(앞값)}]}
        d = {"a": 대("AAA000001", 1000, 250), "b": 대("BBB000001", 1000, 990), "c": 대("CCC000001", 1000, 100),
             "e": 대("EEE000001", 1000, 260)}
        표 = {"ftd": {"AAA000001": ["AAA", ""], "BBB000001": ["BBB", ""], "CCC000001": ["CCC", ""],
                     "EEE000001": ["EEE", ""]}, "miss": {}}
        monkeypatch.setattr(g, "_티커표", 표)
        미국 = _미국({"AAA": "A", "BBB": "B", "CCC": "C", "EEE": "E"})
        물음: list = []

        def 가짜(sym, 앞, 지금):
            물음.append(sym)
            return 4.0
        monkeypatch.setattr(g, "야후분할", 가짜)
        sec = {"EEE000001|2026-06-30|2026-09-30": [4.0, True]}        # SEC 가 정했다
        out = g.야후증거_받기(d, 미국, sec, {})
        # 한 주 값이 크게 움직인 것만(BBB 는 1% — 아니다), 크게 움직인 것부터
        assert 물음 == ["CCC", "AAA"] and out == {"CCC000001|2026-06-30|2026-09-30": 4.0,
                                                 "AAA000001|2026-06-30|2026-09-30": 4.0}
        물음.clear()
        assert g.야후증거_받기(d, 미국, sec, out) == out and 물음 == []      # 지난 일 — 다시 묻지 않는다

        def 막힘(sym, 앞, 지금):
            물음.append(sym)
            raise OSError("막힘")
        monkeypatch.setattr(g, "야후분할", 막힘)
        d.update({f"z{i}": 대(f"ZZZ00000{i}", 1000, 100 + i) for i in range(5)})
        표["ftd"].update({f"ZZZ00000{i}": [f"Z{i}", ""] for i in range(5)})
        미국 = _미국({"AAA": "A", "BBB": "B", "CCC": "C", "EEE": "E", **{f"Z{i}": "Z" for i in range(5)}})
        assert g.야후증거_받기(d, 미국, sec, out) == out and len(물음) == 3      # 내리 세 번 막히면 그만

    def test_야후분할은_두_분기_말_사이_분할의_곱(self, monkeypatch):
        yf_service = 한몸("app.services.market.yf_service")
        받은: list = []

        def 일봉(sym, **k):
            받은.append((sym, k))
            if sym == "NONE":
                return None
            return pd.DataFrame({"Close": [1.0, 2.0, 3.0], "Stock Splits": [0.0, 2.0, 1.5]})
        monkeypatch.setattr(yf_service, "_야후일봉", 일봉)
        assert 진짜_야후분할("ABC", "2026-06-30", "2026-09-30") == 3.0
        assert 받은[0] == ("ABC", {"start": "2026-07-01", "end": "2026-10-01", "interval": "1d", "actions": True,
                                   "auto_adjust": False})
        assert 진짜_야후분할("NONE", "2026-06-30", "2026-09-30") is None
        monkeypatch.setattr(yf_service, "_야후일봉", lambda sym, **k: pd.DataFrame({"Close": [1.0]}))
        assert 진짜_야후분할("ABC", "2026-06-30", "2026-09-30") == 1.0


# ── 새 공시 알림(팔로우) ────────────────────────────────────
@pytest.fixture
def 로그인(monkeypatch):
    from fastapi.testclient import TestClient

    from app.core.deps import get_current_user, require_user
    from app.db.database import SessionLocal, engine
    from app.main import app
    from app.models.community import Notification
    from app.models.stock import GuruFollow
    GuruFollow.__table__.create(bind=engine, checkfirst=True)
    Notification.__table__.create(bind=engine, checkfirst=True)
    누구 = {"id": 876501}

    class 사람:
        @property
        def id(self):
            return 누구["id"]
        email = "guru@test.local"
        is_community_banned = False

    def 치우기():
        s = SessionLocal()
        try:
            s.query(GuruFollow).filter(GuruFollow.user_id.in_([876501, 876502])).delete(synchronize_session=False)
            s.query(Notification).filter(Notification.user_id.in_([876501, 876502])).delete(
                synchronize_session=False)
            s.commit()
        finally:
            s.close()
    치우기()
    app.dependency_overrides[require_user] = lambda: 사람()
    app.dependency_overrides[get_current_user] = lambda: 사람()
    yield TestClient(app), 누구
    app.dependency_overrides.pop(require_user, None)
    app.dependency_overrides.pop(get_current_user, None)
    치우기()


class Test팔로우:
    def test_로그인_안_하면_401(self):
        from fastapi.testclient import TestClient

        from app.main import app
        c = TestClient(app)
        assert c.get("/api/v1/gurus/follows").status_code == 401
        assert c.put("/api/v1/gurus/buffett/follow").status_code == 401
        assert c.delete("/api/v1/gurus/buffett/follow").status_code == 401

    def test_팔로우하고_끊고_모르는_대가는_404(self, 로그인):
        c, _ = 로그인
        assert c.get("/api/v1/gurus/follows").json() == {"follows": []}
        assert c.put("/api/v1/gurus/buffett/follow").json() == {"follows": ["buffett"]}
        assert c.put("/api/v1/gurus/buffett/follow").json() == {"follows": ["buffett"]}      # 두 번 눌러도 하나
        assert c.put("/api/v1/gurus/ackman/follow").json() == {"follows": ["buffett", "ackman"]}
        assert c.put("/api/v1/gurus/nobody/follow").status_code == 404
        assert c.delete("/api/v1/gurus/buffett/follow").json() == {"follows": ["ackman"]}
        assert c.delete("/api/v1/gurus/buffett/follow").json() == {"follows": ["ackman"]}
        assert c.get("/api/v1/gurus/follows").json() == {"follows": ["ackman"]}

    def test_새_분기_공시가_들어오면_팔로우한_사람에게만_알린다(self, 로그인, monkeypatch):
        from app.db.database import SessionLocal
        from app.models.community import Notification
        from app.services import push_service
        c, 누구 = 로그인
        c.put("/api/v1/gurus/buffett/follow")
        누구["id"] = 876502
        c.put("/api/v1/gurus/ackman/follow")
        보낸: list = []
        monkeypatch.setattr(push_service, "알림_보내기", lambda ids: 보낸.extend(ids))
        새값 = {"period": "2026-09-30", "holdings": [{"change": "new"}, {"change": "add"}, {"change": "add"},
                                                   {"change": "reduce"}], "sold": [{}, {}, {}]}
        assert g.새공시_알리기(g._대가["buffett"], 새값) == 1 and len(보낸) == 1
        s = SessionLocal()
        try:
            n = s.query(Notification).filter(Notification.id == 보낸[0]).one()
            assert (n.user_id, n.kind, n.symbol, n.market) == (876501, "guru_filing", "buffett", "GURU")
            assert n.preview == "워런 버핏 · 2026년 3분기 13F — 신규 1 · 추가 2 · 축소 1 · 매도 3"
            내용 = push_service.알림_내용(s, n)
        finally:
            s.close()
        assert 내용["title"] == "투자 대가 새 공시" and 내용["url"] == "/gurus/buffett"
        assert g.새공시_알리기(g._대가["nps"], 새값) == 0

    def test_받기에서_분기가_바뀐_대가만_알린다(self, monkeypatch):
        알림: list = []
        monkeypatch.setattr(g, "새공시_알리기", lambda 대가, v: 알림.append((대가["id"], v["period"])))
        전 = {"buffett": {"period": "2026-06-30"}, "ackman": {"period": "2026-09-30"}}
        monkeypatch.setattr(g, "_자료", dict(전))
        monkeypatch.setattr(g, "_티커표", {"ftd": {}, "miss": {}})
        monkeypatch.setattr(g, "_흐름", {})
        monkeypatch.setattr(g, "_db_쓰기", lambda *a: None)
        monkeypatch.setattr(g, "티커채우기", lambda *a: False)
        monkeypatch.setattr(g, "_분할증거_새로", lambda d: None)
        monkeypatch.setattr(g, "분할맞추기", lambda d: set())
        monkeypatch.setattr(g, "대가들", [g._대가["buffett"], g._대가["ackman"], g._대가["nps"]])

        def 받기(대가, 전값=None, 흐름=None):
            흐름["periods"]["2026-09-30"] = {"w": {}}
            return {"period": "2026-09-30", "holdings": [], "sold": []}
        monkeypatch.setattr(g, "한사람받기", 받기)
        g.새로받기()
        assert 알림 == [("buffett", "2026-09-30")]          # 애크먼은 같은 분기, 국민연금은 처음 받았다
        assert set(g._흐름) == {"buffett", "ackman", "nps"}


def test_회원_탈퇴는_대가_팔로우도_지운다():
    from app.services.account_delete import 개인표
    assert "guru_follows" in 개인표
