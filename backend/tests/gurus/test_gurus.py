"""투자 대가 포트폴리오(SEC 13F) — 읽기·모으기·견주기·고친 공시·티커 잇기·화면 값.

바깥(SEC)에는 묻지 않는다 — gurus._받기 를 주소 → 본문 표로 바꿔 끼운다."""
import io
import json
import time
import tracemalloc
import xml.etree.ElementTree as ET
import zipfile
from datetime import date, datetime, timezone

import httpx
import pytest
from helpers import 한몸

g = 한몸("app.services.market.gurus")



def _표(*줄들, ns='xmlns="http://www.sec.gov/edgar/document/thirteenf/informationtable"', 접두=""):
    """정보표 XML — 줄: (이름, 종류, cusip, 평가액, 주식 수, 'SH'|'PRN', putCall)"""
    p = f"{접두}:" if 접두 else ""
    본 = []
    for 이름, 종류, cusip, 값, 수, 꼴, 옵션 in 줄들:
        옵션칸 = f"<{p}putCall>{옵션}</{p}putCall>" if 옵션 else ""
        본.append(f"<{p}infoTable><{p}nameOfIssuer>{이름}</{p}nameOfIssuer><{p}titleOfClass>{종류}</{p}titleOfClass>"
                 f"<{p}cusip>{cusip}</{p}cusip><{p}value>{값}</{p}value><{p}shrsOrPrnAmt><{p}sshPrnamt>{수}</{p}sshPrnamt>"
                 f"<{p}sshPrnamtType>{꼴}</{p}sshPrnamtType></{p}shrsOrPrnAmt>{옵션칸}"
                 f"<{p}votingAuthority><{p}Sole>{수}</{p}Sole><{p}None>0</{p}None></{p}votingAuthority></{p}infoTable>")
    if 접두:
        ns = f'xmlns:{접두}="http://www.sec.gov/edgar/document/thirteenf/informationtable"'
    return f'<?xml version="1.0"?><{p}informationTable {ns}>{"".join(본)}</{p}informationTable>'.encode()


애플 = ("APPLE INC", "COM", "037833100", 2_000_000, 10_000, "SH", "")
코카 = ("COCA COLA CO", "COM", "191216100", 700_000, 10_000, "SH", "")


class Test읽기:
    def test_이름공간과_접두가_달라도_읽는다(self):
        for 본문 in (_표(애플), _표(애플, 접두="ns1")):
            assert g.정보표_읽기(본문) == ({"037833100": {
                "cusip": "037833100", "name": "APPLE INC", "cls": "COM", "value": 2_000_000.0, "shares": 10_000.0}}, {}, {})

    def test_2023년_전_공시는_천달러로_적었다(self):
        주식, 옵션, 채권 = g.정보표_읽기(_표(
            ("APPLE INC", "COM", "037833100", 2_000, 10_000, "SH", ""), ("APPLE INC", "PUT", "037833100", 9, 40, "SH", "Put"),
            ("TESLA INC", "NOTE 2%", "88160RAG6", 500, 400_000, "PRN", "")), 천단위=True)
        assert 주식["037833100"]["value"] == 2_000_000.0
        assert 옵션 == {"037833100:PUT": 9_000.0} and 채권 == {"88160RAG6": 500_000.0}

    def test_요즘_공시도_한주값이_1달러가_안되면_천달러로_본다(self):
        # 바우포스트·듀케인 — 평가액을 천 달러로 적어 합이 5백만 달러로 나왔다
        주식, _, _ = g.정보표_읽기(_표(("APPLE INC", "COM", "037833100", 2_000, 10_000, "SH", ""),
                                    ("COCA COLA CO", "COM", "191216100", 700, 10_000, "SH", "")))
        assert [h["value"] for h in 주식.values()] == [2_000_000.0, 700_000.0]
        # 달러로 적은 것은 그대로
        assert g.정보표_읽기(_표(애플))[0]["037833100"]["value"] == 2_000_000.0

    def test_DTD_가_든_XML_은_읽지_않는다(self):
        with pytest.raises(ValueError):
            g.정보표_읽기(b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]><informationTable/>')

    def test_깨진_XML_과_번호_없는_줄(self):
        with pytest.raises(ET.ParseError):
            g.정보표_읽기(_표(애플)[:-30])
        assert g.정보표_읽기(_표(("이름만", "COM", "", 1, 1, "SH", ""))) == ({}, {}, {})

    def test_큰_정보표도_조금만_쓰고_읽는다(self):
        """예전엔 통째로 읽어, 6MB 짜리 하나에 메모리를 59MB 썼다"""
        본문 = _표(*((f"COMPANY {i} INC", "COM", f"{i % 900:09d}", 1_000 + i, 10, "SH", "") for i in range(6_000)))
        tracemalloc.start()
        try:
            주식, _, _ = g.정보표_읽기(본문)
            최고 = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        assert len(주식) == 900 and sum(h["shares"] for h in 주식.values()) == 60_000
        assert 최고 < len(본문) * 1.5, f"{len(본문):,} 바이트를 읽는 데 {최고:,} 바이트"

    def test_고친_종류(self):
        본 = (b'<edgarSubmission xmlns="http://www.sec.gov/edgar/thirteenffiler"><formData><coverPage>'
             b'<isAmendment>true</isAmendment><amendmentInfo><amendmentType>NEW HOLDINGS</amendmentType>'
             b'</amendmentInfo></coverPage></formData></edgarSubmission>')
        assert g.고친종류(본) == "NEW HOLDINGS"
        assert g.고친종류(b"<broken") == ""


class Test모으기와견주기:
    def test_같은_종목_여러_줄은_더하고_옵션_채권은_뺀다(self):
        주식, 옵션, 채권 = g.정보표_읽기(_표(
            애플, ("APPLE INC", "COM", "037833100", 1_000_000, 5_000, "SH", ""),
            ("APPLE INC", "CALL", "037833100", 9_000_000, 40_000, "SH", "Call"),
            ("APPLE INC", "CALL", "037833100", 1_000_000, 5_000, "SH", "CALL"),
            ("TESLA INC", "NOTE 2%", "88160RAG6", 500_000, 400_000, "PRN", "")))
        assert list(주식) == ["037833100"]
        assert 주식["037833100"]["value"] == 3_000_000.0 and 주식["037833100"]["shares"] == 15_000.0
        assert 옵션 == {"037833100:CALL": 10_000_000.0} and 채권 == {"88160RAG6": 500_000.0}

    def test_변화_새로삼_늘림_줄임_그대로_다팜(self):
        def h(c, v, s):
            return {"cusip": c, "name": c, "cls": "COM", "value": v, "shares": s}
        지금 = {"A": h("A", 600, 100), "B": h("B", 300, 150), "C": h("C", 50, 50), "D": h("D", 50, 1000)}
        전 = {"B": h("B", 100, 100), "C": h("C", 80, 80), "D": h("D", 40, 1002), "E": h("E", 900, 10)}
        보유, 판것 = g.견주기(지금, 전)
        by = {x["cusip"]: x for x in 보유}
        assert [x["cusip"] for x in 보유] == ["A", "B", "C", "D"]
        assert by["A"]["change"] == "new" and by["A"]["change_pct"] is None
        assert by["B"]["change"] == "add" and by["B"]["change_pct"] == 50.0
        assert by["C"]["change"] == "reduce" and by["C"]["change_pct"] == -37.5
        assert by["D"]["change"] == "same"          # 0.2% 차이는 반올림 — 그대로
        assert by["A"]["weight"] == pytest.approx(60.0)
        assert [x["cusip"] for x in 판것] == ["E"] and 판것[0]["prev_weight"] == pytest.approx(900 / 1120 * 100)

    def test_앞_분기를_모르면_변화도_없다(self):
        보유, 판것 = g.견주기({"A": {"cusip": "A", "name": "A", "cls": "", "value": 1, "shares": 1}}, None)
        assert 보유[0]["change"] is None and 판것 == []


def _sub(*공시들, files=()):
    return {"name": "BERKSHIRE HATHAWAY INC", "filings": {"recent": {
        "form": [f[0] for f in 공시들], "accessionNumber": [f[1] for f in 공시들],
        "filingDate": [f[2] for f in 공시들], "reportDate": [f[3] for f in 공시들]}, "files": list(files)}}


def _폴더(cik, acc):
    return g.ARCHIVE_URL.format(cik=cik, acc=acc.replace("-", ""))


def _index(*이름):
    return {"directory": {"item": [{"name": n} for n in ("x-index.html", "primary_doc.xml", *이름)]}}


def _고친문서(종류):
    return (f'<edgarSubmission xmlns="http://www.sec.gov/edgar/thirteenffiler"><coverPage><amendmentInfo>'
            f'<amendmentType>{종류}</amendmentType></amendmentInfo></coverPage></edgarSubmission>').encode()


@pytest.fixture
def 가짜SEC(monkeypatch):
    """주소 → 본문(dict 는 JSON). 물은 주소를 차례로 남긴다"""
    표: dict = {}
    물음: list[str] = []

    def 받기(url, json으로=False):
        물음.append(url)
        if url not in 표:
            요청 = httpx.Request("GET", url)
            raise httpx.HTTPStatusError("404", request=요청, response=httpx.Response(404, request=요청))
        v = 표[url]
        return v if json으로 else (v if isinstance(v, bytes) else json.dumps(v).encode())
    monkeypatch.setattr(g, "_받기", 받기)
    return 표, 물음


class Test공시받기:
    def _두분기(self, 표, cik=1067983):
        표[g.SUBMISSIONS_URL.format(cik=cik)] = _sub(
            ("13F-HR/A", "0001-26-000003", "2026-11-20", "2026-09-30"),
            ("13F-HR", "0001-26-000002", "2026-11-14", "2026-09-30"),
            ("4", "0001-26-000009", "2026-10-01", ""),
            ("13F-HR", "0001-26-000001", "2026-08-14", "2026-06-30"))
        표[_폴더(cik, "0001-26-000002") + "index.json"] = _index("60471.xml")
        표[_폴더(cik, "0001-26-000002") + "60471.xml"] = _표(애플)
        표[_폴더(cik, "0001-26-000001") + "index.json"] = _index("infotable.xml")
        표[_폴더(cik, "0001-26-000001") + "infotable.xml"] = _표(("APPLE INC", "COM", "037833100", 1_500_000, 8_000,
                                                               "SH", ""), 코카)
        표[_폴더(cik, "0001-26-000003") + "index.json"] = _index("form13fInfoTable.xml")
        표[_폴더(cik, "0001-26-000003") + "form13fInfoTable.xml"] = _표(
            ("CHUBB LIMITED", "COM", "H1467J104", 1_000_000, 4_000, "SH", ""))

    def test_빠졌던_종목을_뒤에_밝힌_고친_공시는_더한다(self, 가짜SEC):
        표, _ = 가짜SEC
        self._두분기(표)
        표[_폴더(1067983, "0001-26-000003") + "primary_doc.xml"] = _고친문서("NEW HOLDINGS")
        v = g.한사람받기(g._대가["buffett"])
        assert (v["period"], v["prev_period"], v["filer"]) == ("2026-09-30", "2026-06-30", "BERKSHIRE HATHAWAY INC")
        assert v["amended"] is True
        by = {h["cusip"]: h for h in v["holdings"]}
        assert set(by) == {"037833100", "H1467J104"}
        assert by["037833100"]["change"] == "add" and by["H1467J104"]["change"] == "new"
        assert [h["cusip"] for h in v["sold"]] == ["191216100"]
        assert v["total"] == 3_000_000

    def test_통째로_고친_공시는_바꾼다(self, 가짜SEC):
        표, _ = 가짜SEC
        self._두분기(표)
        표[_폴더(1067983, "0001-26-000003") + "primary_doc.xml"] = _고친문서("RESTATEMENT")
        v = g.한사람받기(g._대가["buffett"])
        assert [h["cusip"] for h in v["holdings"]] == ["H1467J104"]

    def test_공시가_그대로면_다시_받지_않는다(self, 가짜SEC):
        표, 물음 = 가짜SEC
        self._두분기(표)
        표[_폴더(1067983, "0001-26-000003") + "primary_doc.xml"] = _고친문서("NEW HOLDINGS")
        v = g.한사람받기(g._대가["buffett"])
        물음.clear()
        v2 = g.한사람받기(g._대가["buffett"], v)
        assert 물음 == [g.SUBMISSIONS_URL.format(cik=1067983)]
        assert v2["holdings"] == v["holdings"] and v2["checked_at"] >= v["checked_at"]

    def test_13F_가_없으면_실패로_알린다(self, 가짜SEC):
        표, _ = 가짜SEC
        표[g.SUBMISSIONS_URL.format(cik=1067983)] = _sub(("13F-NT", "0001-26-000005", "2026-11-14", "2026-09-30"))
        with pytest.raises(ValueError):
            g.한사람받기(g._대가["buffett"])

    def test_최근_목록에_앞_분기가_없으면_다음_쪽을_본다(self, 가짜SEC):
        표, _ = 가짜SEC
        self._두분기(표)
        sub = 표[g.SUBMISSIONS_URL.format(cik=1067983)]
        r = sub["filings"]["recent"]
        앞 = {k: [r[k][-1]] for k in r}
        표[g.SUBMISSIONS_URL.format(cik=1067983)] = _sub(
            *[(r["form"][i], r["accessionNumber"][i], r["filingDate"][i], r["reportDate"][i]) for i in range(3)],
            files=[{"name": "CIK0001067983-submissions-001.json"}])
        표[g.SUBMISSIONS_MORE_URL.format(name="CIK0001067983-submissions-001.json")] = 앞
        표[_폴더(1067983, "0001-26-000003") + "primary_doc.xml"] = _고친문서("NEW HOLDINGS")
        assert g.한사람받기(g._대가["buffett"])["prev_period"] == "2026-06-30"


def _ftd(*줄):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("cnsfails.txt", "SETTLEMENT DATE|CUSIP|SYMBOL|QUANTITY (FAILS)|DESCRIPTION|PRICE\n"
                   + "".join(f"20261103|{c}|{s}|100|{d}|1.0\n" for c, s, d in 줄))
    return b.getvalue()


class Test티커:
    def test_결제불이행_자료에서_찾고_못찾은것은_적어둔다(self, 가짜SEC, monkeypatch):
        표, 물음 = 가짜SEC
        monkeypatch.setattr(g, "date", type("D", (), {"today": staticmethod(lambda: date(2026, 12, 17))}))
        # 12월 b·a 와 11월 b 는 아직 없다(404) — 건너뛴다
        표[g.FTD_URL.format(ym="202611a")] = _ftd(("084670702", "BRKB", "BERKSHIRE HATHAWAY INC"))
        표[g.FTD_URL.format(ym="202610b")] = _ftd(("037833100", "AAPL", "APPLE INC"))
        티커표 = {"ftd": {}, "miss": {}}
        assert g.티커채우기({"084670702", "037833100", "999999999"}, 티커표, 지금=1000.0) is True
        assert 티커표["ftd"] == {"084670702": ["BRKB", "BERKSHIRE HATHAWAY INC"], "037833100": ["AAPL", "APPLE INC"]}
        assert 티커표["miss"] == {"999999999": 1000.0}
        # 못 찾은 것은 이레 동안 다시 찾지 않는다
        물음.clear()
        assert g.티커채우기({"999999999"}, 티커표, 지금=2000.0) is False and 물음 == []

    def test_구분자_없는_티커를_DB_로_맞추고_이름으로도_잇는다(self):
        미국 = {"syms": {"BRK-B": "Berkshire Hathaway Inc. Class B", "BRK-A": "Berkshire Hathaway Inc. Class A",
                        "XOM": "Exxon Mobil Corporation Common Stock", "AMZN": "Amazon.com, Inc. - Common Stock"},
               "strip": {"BRKB": "BRK-B", "BRKA": "BRK-A", "XOM": "XOM", "AMZN": "AMZN"}, "full": True}
        미국["names"] = {}
        for s, n in 미국["syms"].items():
            미국["names"].setdefault(g.이름열쇠(n), []).append(s)
        표 = {"ftd": {"084670702": ["BRKB", ""], "000000001": ["ZZZZ", ""]}}
        assert g.티커풀기({"cusip": "084670702", "name": "BERKSHIRE HATHAWAY INC DEL", "cls": "CL B"}, 표, 미국) == "BRK-B"
        # DB 를 다 읽었는데 없는 티커는 잇지 않는다(없는 화면이 열린다)
        assert g.티커풀기({"cusip": "000000001", "name": "X", "cls": "COM"}, 표, 미국) == ""
        assert g.티커풀기({"cusip": "30231G102", "name": "EXXON MOBIL CORP", "cls": "COM"}, 표, 미국) == "XOM"
        assert g.티커풀기({"cusip": "023135106", "name": "AMAZON COM INC", "cls": "COM"}, 표, 미국) == "AMZN"
        # 이름이 같은 종류가 여럿이면 13F 의 종류(CL A)로 가린다 — 못 가리면 비운다
        assert g.티커풀기({"cusip": "084670108", "name": "BERKSHIRE HATHAWAY INC DEL", "cls": "CL A"}, 표, 미국) == "BRK-A"
        assert g.티커풀기({"cusip": "084670108", "name": "BERKSHIRE HATHAWAY INC", "cls": "COM"}, 표, 미국) == ""

    def test_반달_이름(self):
        assert g.ftd_이름들(date(2026, 1, 5), 4) == ["202601b", "202601a", "202512b", "202512a"]


def test_기준분기는_마감이_지난_최근_분기():
    assert g.기준분기(date(2026, 12, 17)) == "2026-09-30"
    assert g.기준분기(date(2027, 2, 10)) == "2026-09-30"      # 4분기 마감(2/14) 전
    assert g.기준분기(date(2027, 2, 25)) == "2026-12-31"


class Test화면:
    @pytest.fixture
    def 자료(self, monkeypatch):
        def 대(id_, 기간, 보유, 판=()):
            return {"id": id_, "cik": g._대가[id_]["cik"], "filer": "X", "period": 기간, "filed": "2026-11-14",
                    "accession": "0001-26-000001", "prev_period": "2026-06-30", "total": sum(h["value"] for h in 보유),
                    "count": len(보유), "holdings": list(보유), "sold": list(판),
                    "options": {"count": 0, "value": 0}, "bonds": {"count": 0, "value": 0},
                    "checked_at": "2999-01-01T00:00:00+00:00"}

        def h(c, 이름, w, 변화):
            return {"cusip": c, "name": 이름, "cls": "COM", "value": w * 10, "shares": 1, "weight": w,
                    "change": 변화, "change_pct": None, "prev_shares": None}
        d = {
            "buffett": 대("buffett", "2026-09-30", [h("037833100", "APPLE INC", 60, "same"),
                                                    h("191216100", "COCA COLA CO", 40, "new")]),
            "ackman": 대("ackman", "2026-09-30", [h("037833100", "APPLE INC", 100, "add")],
                         [h("191216100", "COCA COLA CO", 5, None)]),
            "burry": 대("burry", "2025-09-30", [h("037833100", "APPLE INC", 100, "new")]),
        }
        monkeypatch.setattr(g, "_자료", d)
        monkeypatch.setattr(g, "_티커표", {"ftd": {"037833100": ["AAPL", ""], "191216100": ["KO", ""]}, "miss": {}})

        def 깨우면_안됨():
            raise AssertionError("요청이 SEC 받기를 깨웠다 — 받기는 스케줄러가 맡긴다")
        monkeypatch.setattr(g, "_뒤에서_받기", 깨우면_안됨)
        monkeypatch.setattr(g, "_상태", {**g._상태, "failed": [], "needs_contact": False})
        monkeypatch.setattr(g, "_시도때", time.time())        # 방금 받으러 갔다 — '곧 받음' 이 아니다
        monkeypatch.setattr(g, "기준분기", lambda 오늘=None: "2026-09-30")
        g._화면캐시.clear()
        return d

    def test_목록과_모두의선택(self, 자료):
        v = g.목록()
        by = {x["id"]: x for x in v["gurus"]}
        assert [x["id"] for x in v["gurus"]] == [x["id"] for x in g.대가들]
        assert by["buffett"]["loaded"] and not by["buffett"]["stale"] and by["buffett"]["new"] == 1
        assert by["buffett"]["top"][0]["symbol"] == "AAPL" and by["buffett"]["top"][0]["market"] == "US"
        assert by["burry"]["stale"] is True
        assert by["nps"] == {**{k: by["nps"][k] for k in ("id", "name", "en", "firm", "style")}, "loaded": False}
        # 버리는 오래된 공시라 모두의 선택에 넣지 않는다 — 애플은 둘(버핏·애크먼)
        assert v["consensus"]["held"][0]["symbol"] == "AAPL" and v["consensus"]["held"][0]["count"] == 2
        assert v["consensus"]["held"][0]["who"] == ["buffett", "ackman"]
        # 버핏이 새로 사고 애크먼이 다 판 코카콜라 — 판 쪽에는 한 명뿐이라(2명 이상만) 안 나온다
        assert [x["symbol"] for x in v["consensus"]["sold"]] == []
        assert v["refreshing"] is False

    def test_상세와_모르는_대가(self, 자료):
        v = g.상세("ackman")
        assert v["loaded"] and v["holdings"][0]["symbol"] == "AAPL" and v["holdings"][0]["display"] == "애플"
        assert v["sold"][0]["symbol"] == "KO" and v["sold_count"] == 1
        assert v["rest"] == {"count": 0, "value": 0, "weight": 0}
        assert v["source_url"].startswith("https://www.sec.gov/Archives/edgar/data/2026053/")
        assert g.상세("nps")["loaded"] is False
        assert g.상세("nobody") is None

    def test_API(self, 자료):
        from fastapi.testclient import TestClient

        from app.main import app
        c = TestClient(app)
        r = c.get("/api/v1/gurus")
        assert r.status_code == 200 and r.json()["gurus"][0]["id"] == "buffett"
        assert c.get("/api/v1/gurus/buffett").json()["holdings"][0]["symbol"] == "AAPL"
        assert c.get("/api/v1/gurus/nobody").status_code == 404
        assert c.get("/api/v1/gurus/" + "x" * 60).status_code == 404

    def test_이_종목을_가진_대가와_다_판_대가(self, 자료):
        v = g.가진대가("aapl")
        assert v["symbol"] == "AAPL" and v["loaded"] is True
        # 비중 큰 순 — 공시를 멈춘 사람(버리)은 뒤로
        assert [x["id"] for x in v["holders"]] == ["ackman", "buffett", "burry"]
        assert v["holders"][0]["weight"] == 100 and v["holders"][2]["stale"] is True
        ko = g.가진대가("KO")
        assert [x["id"] for x in ko["holders"]] == ["buffett"] and [x["id"] for x in ko["sold"]] == ["ackman"]
        assert g.가진대가("ZZZZ")["holders"] == [] and g.가진대가("A$B") is None

    def test_API_가진대가와_길마다_분당_60번(self, 자료):
        from fastapi.testclient import TestClient

        from app.main import app
        c = TestClient(app)
        assert c.get("/api/v1/gurus/holders/AAPL").json()["holders"][0]["id"] == "ackman"
        assert c.get("/api/v1/gurus/holders/A$B").status_code == 404
        assert c.get("/api/v1/gurus/holders/" + "A" * 25).status_code == 404
        코드 = [c.get("/api/v1/gurus/buffett").status_code for _ in range(61)]
        assert 코드[:60] == [200] * 60 and 코드[60] == 429


def test_뒤에서_받기는_한번에_하나(monkeypatch):
    monkeypatch.setattr(g, "_갱신중", True)
    assert g._뒤에서_받기() is False


def test_처음_셋이_다_막히면_더_묻지_않는다(monkeypatch):
    물음 = []

    def 막힘(대가, 전값=None, 흐름=None):
        물음.append(대가["id"])
        요청 = httpx.Request("GET", "https://data.sec.gov/x")
        raise httpx.HTTPStatusError("403", request=요청, response=httpx.Response(403, request=요청, text="denied"))
    monkeypatch.setattr(g, "_자료", {})
    monkeypatch.setattr(g, "_티커표", {"ftd": {}, "miss": {}})
    monkeypatch.setattr(g, "한사람받기", 막힘)
    monkeypatch.setattr(g, "_db_쓰기", lambda *a: None)
    상태 = g.새로받기()
    assert len(물음) == 3 and 상태["failed"] == 물음 and 상태["reason"].startswith("HTTP 403")


def test_티커만_든_목록이면_13F_이름을_쓰고_같은_회사_종류는_하나로_센다(monkeypatch):
    ts = 한몸("app.services.listings.ticker_service")
    db = [{"s": f"Z{i:04d}", "n": f"Z{i:04d}", "m": "US"} for i in range(1000)]
    db += [{"s": "OXY", "n": "OXY", "m": "US"}, {"s": "GOOGL", "n": "GOOGL", "m": "US"},
           {"s": "GOOG", "n": "GOOG", "m": "US"}, {"s": "IVV", "n": "IVV", "m": "ETF"},
           {"s": "IWM", "n": "IWM", "m": "ETF"}]
    monkeypatch.setattr(ts, "get_us_db", lambda: db)
    미국 = g._미국표()
    assert 미국["full"] and 미국["names"] == {} and 미국["etf"] == {"IVV", "IWM"}
    assert g.보일이름("OXY", {"name": "OCCIDENTAL PETE CORP", "cusip": "674599105"}, 미국) == "Occidental Pete Corp"
    assert g.보일이름("", {"name": "KROGER CO", "cusip": "501044101"}, 미국) == "Kroger Co"

    def h(c, 이름):
        return {"cusip": c, "name": 이름, "cls": "COM", "value": 1, "shares": 1, "weight": 10.0, "change": "same"}
    d = {"buffett": {"period": "2026-09-30", "holdings": [h("02079K305", "ALPHABET INC"), h("464287200", "ISHARES TR")],
                     "sold": []},
         "ackman": {"period": "2026-09-30", "holdings": [h("02079K107", "ALPHABET INC"), h("464287655", "ISHARES TR")],
                    "sold": []}}
    monkeypatch.setattr(g, "_티커표", {"ftd": {"02079K305": ["GOOGL", ""], "02079K107": ["GOOG", ""],
                                              "464287200": ["IVV", ""], "464287655": ["IWM", ""]}, "miss": {}})
    담은 = g._모두의선택(d, "2026-09-30", 미국)["held"]
    # 구글 A·C 는 한 종목으로 두 명 — 아이셰어즈 두 펀드는 발행사 번호가 같아도 따로(한 명씩이라 빠진다)
    assert [(x["symbol"], x["count"]) for x in 담은] == [("GOOGL", 2)]


def test_막_뜬_서버도_목록을_읽고_나서_센다(monkeypatch):
    """켜진 뒤 1분쯤 내장 목록뿐이라, 그때 연 사람은 구글 순매도를 한 명 적게 보고 상장 폐지된 회사가 끼어 있었다"""
    ts = 한몸("app.services.listings.ticker_service")
    monkeypatch.setattr(ts, "_us_db", list(ts.US_TICKERS))
    for 이름, 값 in (("_us_loaded_at", None), ("_us_source", "내장"), ("_us_rows_at", None), ("_못읽은때", 0.0)):
        monkeypatch.setattr(ts, 이름, 값)
    읽은 = []

    def 읽기():
        읽은.append(1)
        ts._apply_us([{"s": f"Z{i:04d}", "n": f"Zeta {i} Corp", "x": "NYSE", "m": "US"} for i in range(1000)], "DB 1000개")
        return True
    monkeypatch.setattr(ts, "_load_us_from_db", 읽기)
    assert g._미국표()["full"] and g._미국표()["full"] and 읽은 == [1]


def test_못_받은_대가는_한_시간_뒤에_다시(monkeypatch):
    지금 = 1_900_000_000.0
    새것 = datetime.fromtimestamp(지금 - 60, tz=timezone.utc).isoformat()
    monkeypatch.setattr(g, "_자료", {x["id"]: {"checked_at": 새것, "v": g.자료판} for x in g.대가들 if x["id"] != "burry"})
    monkeypatch.setattr(g, "_시도한때", {"burry": 지금 - 600})
    monkeypatch.setattr(g, "_티커표", {"ftd": {}, "miss": {}, "mv": g.맞춤판})
    assert g._오래된가(지금) is False                    # 버리는 10분 전에 못 받았다 — 아직 기다린다
    assert g._오래된가(지금 + g.실패다시) is True
    monkeypatch.setattr(g, "_시도한때", {})
    assert g._오래된가(지금) is True                     # 서버가 막 떴다 — 없는 사람은 바로 받으러 간다


# ── 2026-12 점검 뒤 고친 것 ───────────────────────────────
class Test분할:
    def test_액면분할_병합은_주식_수를_맞춰_견주고_정말_늘린_것과_가른다(self):
        def h(c, v, s):
            return {"cusip": c, "name": c, "cls": "COM", "value": v, "shares": s}
        지금 = {"A": h("A", 2000, 200), "B": h("B", 1020, 1020), "C": h("C", 4000, 200), "D": h("D", 1000, 10)}
        전 = {"A": h("A", 1900, 100), "B": h("B", 1000, 100), "C": h("C", 1900, 100), "D": h("D", 900, 100)}
        by = {x["cusip"]: x for x in g.견주기(지금, 전)[0]}
        # 2:1 분할(한 주 값 19 → 10) — 예전엔 '추가 +100%'
        assert (by["A"]["change"], by["A"]["split"], by["A"]["change_pct"]) == ("same", 2.0, 0.0)
        # 10:1 분할 뒤 2% 더 삼
        assert (by["B"]["change"], by["B"]["split"]) == ("add", 10.0) and by["B"]["change_pct"] == pytest.approx(2.0)
        # 주식을 정말 두 배로(한 주 값 그대로) — 분할이 아니다
        assert by["C"]["change"] == "add" and by["C"]["change_pct"] == 100.0 and "split" not in by["C"]
        # 1:10 병합
        assert by["D"]["change"] == "same" and by["D"]["split"] == pytest.approx(0.1)
        assert g._줄이기(by["A"])["split"] == 2.0 and "split" not in g._줄이기(by["C"])
        assert g._줄이기(by["A"])["prev_value"] == 1900       # 대가들끼리 맞춰 볼 때 쓴다

    # 2026-09 실제 13F — (앞 주식 수, 앞 평가액, 지금 주식 수, 지금 평가액). SEC 주식 수로 확인: 암페놀·몬스터는
    # 2026-09 분기에 2:1 분할(발행 주식 12.3억 → 24.7억, 9.8억 → 19.6억), 아틀라시안은 병합 없음(2.6억 그대로)
    암페놀 = {"nps": (3378080, 595623066, 6785952, 572055754), "dalio": (697612, 123002948, 281348, 23717636)}
    몬스터 = {"nps": (1293440, 124325453, 2595339, 108018009), "dalio": (605394, 58190471, 1064680, 44311982)}
    아틀 = {"soros": (459150, 35717279, 154627, 27723075), "nps": (49650, 3862274, 43066, 7721303)}

    @staticmethod
    def _저장꼴(종목들: dict, 기간=("2026-06-30", "2026-09-30")) -> dict:
        """{cusip: {대가: (앞 주식, 앞 평가액, 지금 주식, 지금 평가액)}} → 한사람받기 가 저장하는 꼴의 대가별 값"""
        지금: dict = {}
        전: dict = {}
        for c, 누구들 in 종목들.items():
            for 누구, (ps, pv, s, v) in 누구들.items():
                지금.setdefault(누구, {})[c] = {"cusip": c, "name": c, "cls": "COM", "value": v, "shares": s}
                전.setdefault(누구, {})[c] = {"cusip": c, "name": c, "cls": "COM", "value": pv, "shares": ps}
        return {누구: {"period": 기간[1], "prev_period": 기간[0],
                     "holdings": [g._줄이기(h) for h in g.견주기(지금[누구], 전[누구])[0]], "sold": []}
                for 누구 in 지금}

    def test_한_사람만_보면_우연히_1_3만_남긴_것을_병합으로_보지_않는다(self):
        ps, pv, s, v = self.아틀["soros"]
        줄 = g.견주기({"T": {"cusip": "T", "name": "T", "cls": "COM", "value": v, "shares": s}},
                     {"T": {"cusip": "T", "name": "T", "cls": "COM", "value": pv, "shares": ps}})[0][0]
        # 주식 수는 1/3(±1%)이지만 한 주 값이 3배가 아니라 2.3배 — 병합은 큰 회사엔 드물어 좁게 본다
        assert "split" not in 줄 and 줄["change"] == "reduce" and 줄["change_pct"] == pytest.approx(-66.32)

    def test_같은_종목을_가진_대가들을_함께_보고_분할을_정한다(self):
        d = self._저장꼴({"032095101": self.암페놀, "61174X109": self.몬스터, "049468101": self.아틀})
        by = {누구: {h["cusip"]: h for h in v["holdings"]} for 누구, v in d.items()}
        # 한 사람씩 보면 — 국민연금은 그대로 들고 있어 2:1 이 보이고, 그 분기에 사고판 달리오는 놓친다
        assert by["nps"]["032095101"]["split"] == 2.0 and "split" not in by["dalio"]["032095101"]
        assert by["dalio"]["032095101"]["change_pct"] == pytest.approx(-59.67)
        assert by["dalio"]["61174X109"]["change"] == "add"
        옛달리오 = d["dalio"]
        assert g.분할맞추기(d) == {"dalio"}
        by = {누구: {h["cusip"]: h for h in v["holdings"]} for 누구, v in d.items()}
        암, 몬 = by["dalio"]["032095101"], by["dalio"]["61174X109"]
        assert (암["split"], 암["change"]) == (2.0, "reduce") and 암["change_pct"] == pytest.approx(-79.83)
        assert (몬["split"], 몬["change"]) == (2.0, "reduce") and 몬["change_pct"] == pytest.approx(-12.07)
        assert by["nps"]["032095101"]["change"] == "same" and by["nps"]["61174X109"]["change"] == "same"
        # 아틀라시안은 그대로 — 둘 다 분할 없이 줄였다
        assert "split" not in by["soros"]["049468101"] and "split" not in by["nps"]["049468101"]
        assert by["nps"]["049468101"]["change_pct"] == pytest.approx(-13.26)
        # 고친 대가는 줄을 새로 만들어 갈아 끼운다(읽던 쪽이 보던 것은 그대로) — 두 번 하면 바뀔 것이 없다
        assert d["dalio"] is not 옛달리오 and "split" not in 옛달리오["holdings"][0]
        assert g.분할맞추기(d) == set()

    def test_정말_두_배로_산_사람과_그대로인_사람이_갈리면_분할로_보지_않는다(self):
        # 한 주 값이 반 토막 난 분기 — 한 사람은 정말 두 배로 샀고(분할처럼 보인다) 한 사람은 그대로 들고 있었다
        d = self._저장꼴({"X": {"a": (100, 10000, 200, 10000), "b": (300, 30000, 300, 15000)}})
        assert d["a"]["holdings"][0]["split"] == 2.0           # 한 사람만 보면 분할로 보인다
        assert g.분할맞추기(d) == {"a"}
        h = d["a"]["holdings"][0]
        assert "split" not in h and (h["change"], h["change_pct"]) == ("add", 100.0)

    def test_여럿이_그대로_넘긴_분할은_그_분기에_크게_올라도_알아본다(self):
        # 엔비디아 10:1(2024-06) — 한 주 값 903.56 → 123.54(분할을 빼고 +37%)
        d = self._저장꼴({"N": {"a": (1000, 903560, 10000, 1235400), "b": (500, 451780, 5000, 617700),
                               "c": (200, 180712, 2100, 259434)}})
        assert all("split" not in v["holdings"][0] for v in d.values())     # 한 사람씩은 못 알아본다
        assert g.분할맞추기(d) == {"a", "b", "c"}
        assert [v["holdings"][0]["split"] for v in d.values()] == [10.0, 10.0, 10.0]
        assert d["c"]["holdings"][0]["change"] == "add" and d["c"]["holdings"][0]["change_pct"] == pytest.approx(5.0)
        assert d["a"]["holdings"][0]["change"] == "same"

    def test_다른_두_분기를_견준_대가와는_섞지_않는다(self):
        d = self._저장꼴({"032095101": self.암페놀})
        # 버리처럼 공시가 늦은 대가 — 같은 종목을 앞선 두 분기 동안 그대로 들고 있었다(1배)
        d.update(self._저장꼴({"032095101": {"burry": (1000, 126350, 1000, 176320)}}, ("2026-03-31", "2026-06-30")))
        g.분할맞추기(d)
        assert d["dalio"]["holdings"][0]["split"] == 2.0 and "split" not in d["burry"]["holdings"][0]

    def test_불러올_때도_맞춰_보고_받은_뒤에도_맞춰_본다(self, monkeypatch):
        d = self._저장꼴({"032095101": self.암페놀})
        monkeypatch.setattr(g, "_자료", None)
        monkeypatch.setattr(g, "_db_읽기", lambda: (d, {"ftd": {}, "miss": {}}))
        assert g.자료()["dalio"]["holdings"][0]["split"] == 2.0
        # 받기 — 국민연금·달리오만 새로 받고(달리오는 한 사람만 본 값) 나머지는 못 받았다
        새것 = self._저장꼴({"032095101": self.암페놀})
        받은 = []

        def 받기(대가, 전값=None, 흐름=None):
            if 대가["id"] not in 새것:
                raise ValueError("13F 공시 없음")
            받은.append(대가["id"])
            return 새것[대가["id"]]
        쓴: list = []
        monkeypatch.setattr(g, "_자료", {})
        monkeypatch.setattr(g, "_티커표", {"ftd": {}, "miss": {}, "mv": g.맞춤판})
        monkeypatch.setattr(g, "_분할증거", {})
        monkeypatch.setattr(g, "_미국표", lambda: {"syms": {}, "strip": {}, "full": True, "names": {}, "etf": set()})
        monkeypatch.setattr(g, "분할증거_받기", lambda d, 미국: {})
        monkeypatch.setattr(g, "한사람받기", 받기)
        monkeypatch.setattr(g, "_db_쓰기", lambda 열쇠, 값: 쓴.append((열쇠, 값)))
        monkeypatch.setattr(g, "티커채우기", lambda *a: False)
        monkeypatch.setattr(g, "대가들", [g._대가["nps"], g._대가["dalio"], g._대가["buffett"]])
        g.새로받기()
        assert 받은 == ["nps", "dalio"]
        assert g._자료["dalio"]["holdings"][0]["split"] == 2.0
        # 맞춰 본 달리오를 다시 적는다(마지막에 적은 것이 맞춘 값). 분할 증거도 남긴다
        assert [열쇠 for 열쇠, _ in 쓴] == ["guru:nps", "guru:dalio", "splits", "guru:dalio"]
        assert 쓴[-1][1]["holdings"][0]["split"] == 2.0

    # ── SEC 발행 주식 수 ──
    # 달리오 혼자 가졌고 그 분기에 사고판 2:1 분할 — 뮬러 인더스트리(63,177주 → 173,239주), IES(10,114 → 8,160)
    뮬러 = (173239, 63177, 10500016, 7766349)
    아이이에스 = (8160, 10114, 2620013, 7430351)

    def test_혼자_가진_대가가_사고판_분할은_SEC_발행_주식_수로_알아본다(self):
        assert g.분할정하기([self.뮬러])[0] is None                  # 13F 만으로는 '추가 +174%'
        r, 배수 = g.분할정하기([self.뮬러], [1.9711, True])            # 발행 주식 1.106억 → 2.18억
        assert r == 2.0 and g._변화(173239, 63177, 배수[0]) == ("add", 37.11)
        r, 배수 = g.분할정하기([self.아이이에스], [2.005, True])
        assert r == 2.0 and g._변화(8160, 10114, 배수[0]) == ("reduce", -59.66)

    def test_SEC_가_그대로라고_하면_우연히_딱_두_배로_산_것을_분할로_보지_않는다(self):
        두배 = (200, 100, 10000, 10000)          # 한 주 값 100 → 50, 주식 두 배 — 13F 만 보면 2:1 분할
        assert g.분할정하기([두배])[0] == 2.0
        assert g.분할정하기([두배], [0.993, True]) == (None, [1.0])
        # 다 덮지 못한 '그대로' 는 모른다(그 뒤에 나눴을 수 있다) — 대가들로 본다. 크게 새로 낸 것(+16%)도
        assert g.분할정하기([두배], [1.0, False])[0] == 2.0
        assert g.분할정하기([두배], [1.16, True])[0] == 2.0
        # 나눈 것은 맞지만 13F 두 분기 말 사이가 아니다 — 한 주 값이 그대로(앞 분기 말에 이미 나눈 값)
        assert g.분할정하기([(100, 100, 9500, 10000)], [2.0, True])[0] is None
        # 1:3 병합(한 주 값 77.79 → 179.29) — SEC 가 1/3 이라 하면 믿는다
        assert g.분할정하기([self.아틀["soros"][2:3] + self.아틀["soros"][0:1] + self.아틀["soros"][3:4]
                          + self.아틀["soros"][1:2]], [0.3333, True])[0] == pytest.approx(1 / 3)

    def test_앞_분기를_분할_뒤_주식_수로_적은_대가는_바탕을_맞춘다(self):
        # 크라우드스트라이크 4:1(2026-09) — 아크는 6월 분을 분할 뒤에 내며 이미 나눈 주식 수로 적었다(한 주 값이 1/4)
        짝들 = [(2095192, 519230, 554702082, 396245182),    # 국민연금
               (281295, 94500, 74472851, 18029183),         # 아크
               (180240, 24845, 47718540, 18960213)]         # 달리오
        for sec in (None, [4.048, True]):
            r, 배수 = g.분할정하기(짝들, sec)
            assert r == 4.0 and 배수 == [4.0, 1.0, 4.0]
            assert [g._변화(s, ps, m) for (s, ps, _, _), m in zip(짝들, 배수)] == [
                ("add", 0.88), ("add", 197.67), ("add", 81.36)]

    def test_발행_주식_수는_13F_앞_분기_말_전과_지금_분기_말_뒤를_견준다(self):
        뮬러 = [("2026-04-17", 110.6e6), ("2026-07-17", 221.2e6), ("2026-10-16", 218.0e6)]
        assert g.발행주식배(뮬러, "2026-06-30", "2026-09-30") == (pytest.approx(218.0 / 110.6), True)
        # 지금 분기 말 뒤 보고서가 아직 없다 — 그 사이 마지막 값과(다 덮지 못함)
        assert g.발행주식배(뮬러[:2], "2026-06-30", "2026-09-30") == (pytest.approx(2.0), False)
        assert g.발행주식배(뮬러[1:], "2026-06-30", "2026-09-30") is None        # 앞 분기 말 전 값이 없다
        assert g.발행주식배(뮬러[:1], "2026-06-30", "2026-09-30") is None
        assert [g._분기틀("2026-06-30", -1), g._분기틀("2026-09-30", 1), g._분기틀("2026-12-31", 1),
                g._분기틀("2026-01-15", -1)] == ["CY2026Q1I", "CY2026Q4I", "CY2027Q1I", "CY2025Q4I"]
        assert g.발행주식_읽기({"data": [{"cik": 1, "end": "2026-04-17", "val": 5}, {"cik": "x", "end": "2026-01-01"},
                                       {"cik": 2, "end": "bad", "val": 1}, {"cik": 3, "end": "2026-01-01", "val": 0}]}
                            ) == {1: [("2026-04-17", 5.0)]}
        assert g.발행주식_읽기(None) == {} and g.발행주식_읽기({"data": "x"}) == {}

    def test_분할일_수_있는_종목만_SEC_에_발행_주식_수를_묻는다(self, 가짜SEC, monkeypatch):
        from app.services.fundamentals.sec_frames import TICKERS_URL
        표, 물음 = 가짜SEC
        d = self._저장꼴({"624756102": {"dalio": (63177, 7766349, 173239, 10500016)},
                          "037833100": {"dalio": (100, 20000, 100, 21000)}})        # 애플 — 그대로
        monkeypatch.setattr(g, "_티커표", {"ftd": {"624756102": ["MLI", "MUELLER"], "037833100": ["AAPL", "APPLE"]},
                                          "miss": {}})
        미국 = {"syms": {"MLI": "Mueller", "AAPL": "Apple"}, "strip": {}, "full": True, "names": {}, "etf": set()}
        표[TICKERS_URL] = {"0": {"cik_str": 89439, "ticker": "MLI", "title": "MUELLER"},
                          "1": {"cik_str": 320193, "ticker": "AAPL", "title": "APPLE"}}
        틀 = g.SHARES_URL.format
        표[틀(기간="CY2026Q1I")] = {"data": [{"cik": 89439, "end": "2026-04-17", "val": 110.6e6},
                                             {"cik": 320193, "end": "2026-04-20", "val": 14.8e9}]}
        표[틀(기간="CY2026Q2I")] = {"data": [{"cik": 89439, "end": "2026-07-17", "val": 221.2e6}]}
        표[틀(기간="CY2026Q3I")] = {"data": [{"cik": 89439, "end": "2026-10-16", "val": 218.0e6}]}
        # CY2026Q4I 는 아직 없다(404) — 건너뛴다
        assert g.분할증거_받기(d, 미국) == {"624756102|2026-06-30|2026-09-30": [1.9711, True]}
        assert set(물음) == {TICKERS_URL, *(틀(기간=f"CY2026Q{n}I") for n in (1, 2, 3, 4))}
        # 한 주 값이 크게 움직인 종목이 없으면 묻지 않는다
        물음.clear()
        assert g.분할증거_받기(self._저장꼴({"037833100": {"dalio": (100, 20000, 100, 21000)}}), 미국) == {}
        assert 물음 == []
        # 받은 증거로 맞춘다 — 달리오 뮬러 '추가 +37%'
        g.분할맞추기(d, {"624756102|2026-06-30|2026-09-30": [1.9711, True]})
        h = next(h for h in d["dalio"]["holdings"] if h["cusip"] == "624756102")
        assert (h["split"], h["change"], h["change_pct"]) == (2.0, "add", 37.11)

    def test_분할_증거는_공시가_바뀌었거나_사흘이_지났을_때만_다시_받는다(self, monkeypatch):
        d = self._저장꼴({"032095101": self.암페놀})
        받음: list = []
        쓴: list = []

        def 받기(d, 미국):
            받음.append(1)
            if len(받음) == 3:
                raise httpx.ConnectError("막힘")
            return {"032095101|2026-06-30|2026-09-30": [2.007, True]}
        monkeypatch.setattr(g, "_분할증거", {})
        monkeypatch.setattr(g, "_미국표", lambda: {})
        monkeypatch.setattr(g, "분할증거_받기", 받기)
        monkeypatch.setattr(g, "_db_쓰기", lambda 열쇠, 값: 쓴.append((열쇠, 값)))
        g._분할증거_새로(d)
        g._분할증거_새로(d)
        assert len(받음) == 1 and [k for k, _ in 쓴] == ["splits"]
        assert g._분할증거["sec"] == {"032095101|2026-06-30|2026-09-30": [2.007, True]}
        d["nps"] = {**d["nps"], "accession": "새 공시"}
        g._분할증거_새로(d)
        assert len(받음) == 2
        # 못 받으면 받아 둔 것을 그대로 쓴다
        g._분할증거["at"] -= g.증거간격 + 1
        g._분할증거_새로(d)
        assert len(받음) == 3 and g._분할증거["sec"] == {"032095101|2026-06-30|2026-09-30": [2.007, True]}

    def test_분할_증거는_DB_에_남겨_다시_읽는다(self, monkeypatch):
        monkeypatch.setattr(g, "_분할증거", {})
        증거 = {"key": [["nps", "a", 3]], "at": 1.0, "sec": {"X|2026-06-30|2026-09-30": [2.0, True]}}
        g._db_쓰기("splits", 증거)
        try:
            g._db_읽기()
            assert g._분할증거 == 증거
        finally:
            from app.db.database import SessionLocal
            from app.models.stock import GuruSnapshot
            db = SessionLocal()
            db.query(GuruSnapshot).filter(GuruSnapshot.key == "splits").delete()
            db.commit()
            db.close()


class Test상세_전부:
    @pytest.fixture
    def 큰곳(self, monkeypatch):
        보유 = [{"cusip": f"{i:09d}", "name": f"CO {i}", "cls": "COM", "value": 1000 - i, "shares": 1, "weight": 0.2,
                 "change": ("new", "add", "reduce")[i % 3], "change_pct": None, "prev_shares": None}
                for i in range(450)]
        v = {"id": "nps", "cik": 1608046, "filer": "X", "period": "2026-09-30", "filed": "2026-11-14",
             "accession": "0001-26-000001", "prev_period": "2026-06-30", "total": 1, "count": 450,
             "holdings": 보유, "sold": [], "options": {"count": 0, "value": 0}, "bonds": {"count": 0, "value": 0},
             "checked_at": "2999-01-01T00:00:00+00:00", "v": g.자료판}
        monkeypatch.setattr(g, "_자료", {"nps": v})
        monkeypatch.setattr(g, "_티커표", {"ftd": {}, "miss": {}})
        monkeypatch.setattr(g, "_판", [0])
        monkeypatch.setattr(g, "_갱신중", False)
        monkeypatch.setattr(g, "_시도때", time.time())
        monkeypatch.setattr(g, "기준분기", lambda 오늘=None: "2026-09-30")
        g._화면캐시.clear()
        return v

    def test_삼백_종목_넘게도_다_보내고_탭_수는_카드와_같다(self, 큰곳):
        d = g.상세("nps")
        assert len(d["holdings"]) == 450 and d["rest"]["count"] == 0
        assert d["counts"] == {"all": 450, "new": 150, "add": 150, "reduce": 150, "same": 0, "sold": 0}
        카드 = {x["id"]: x for x in g.목록()["gurus"]}["nps"]
        assert (카드["new"], 카드["add"], 카드["reduce"]) == (150, 150, 150)
        # 화면이 쓰지 않는 칸(주식 수·13F 종류)은 보내지 않는다 — 천 종목 가까운 곳도 다 보내니까
        assert not {"shares", "prev_shares", "cls", "name"} & set(d["holdings"][0])

    def test_지어_둔_상세는_자료가_바뀌면_새로_짓는다(self, 큰곳):
        assert g.상세("nps")["counts"]["new"] == 150
        큰곳["holdings"][0]["change"] = "same"
        assert g.상세("nps")["counts"]["new"] == 150         # 같은 판 — 지어 둔 것
        g._판[0] += 1
        assert g.상세("nps")["counts"]["new"] == 149


def test_받기는_받으면서_크기를_재고_막힌_까닭을_읽는다(monkeypatch):
    from app.core import http as H
    from app.services.fundamentals.sec_frames import 연락처로_막힘

    def 처리(req):
        p = req.url.path
        if p == "/big":
            return httpx.Response(200, content=b"x" * 2000)                     # 길이 머리가 한도를 넘는다
        if p == "/stream":
            return httpx.Response(200, content=iter([b"x" * 600, b"x" * 600]))  # 길이 머리 없이 흘러온다
        if p == "/blocked":
            return httpx.Response(403, text="Undeclared Automated Tool — please declare your traffic")
        return httpx.Response(200, json={"ok": True})
    monkeypatch.setattr(H, "공용_동기", lambda 이름, **설정: httpx.Client(transport=httpx.MockTransport(처리), **설정))
    monkeypatch.setattr(g, "_최대크기", 1000)
    monkeypatch.setattr(g, "_간격", 0.0)
    assert g._받기("https://www.sec.gov/ok", json으로=True) == {"ok": True}
    for 주소 in ("https://www.sec.gov/big", "https://data.sec.gov/stream"):
        with pytest.raises(ValueError):
            g._받기(주소)
    with pytest.raises(httpx.HTTPStatusError) as e:
        g._받기("https://www.sec.gov/blocked")
    assert 연락처로_막힘(e.value)


def test_SEC_주소로만_묻고_다른_곳으로_옮겨_가라는_답은_따라가지_않는다(monkeypatch):
    from app.core import http as H
    간곳: list[str] = []

    def 처리(req):
        간곳.append(req.url.host)
        옮김 = {"/moved": "https://data.sec.gov/ok", "/away": "https://example.com/ok", "/plain": "http://www.sec.gov/ok"}
        if req.url.path in 옮김:
            return httpx.Response(302, headers={"Location": 옮김[req.url.path]})
        return httpx.Response(200, json={"ok": True})
    monkeypatch.setattr(H, "공용_동기", lambda 이름, **설정: httpx.Client(transport=httpx.MockTransport(처리), **설정))
    monkeypatch.setattr(g, "_간격", 0.0)
    assert g._받기("https://www.sec.gov/moved", json으로=True) == {"ok": True}      # SEC 안에서 옮겨 가는 것은 따라간다
    for 주소 in ("https://www.sec.gov/away", "https://www.sec.gov/plain", "https://www.sec.gov.example.com/ok"):
        with pytest.raises(httpx.RequestError):
            g._받기(주소)
    assert set(간곳) == {"www.sec.gov", "data.sec.gov"}


def test_결제불이행_자료가_너무_크게_풀리면_읽지_않는다(monkeypatch):
    monkeypatch.setattr(g, "_FTD풀림최대", 100)
    with pytest.raises(ValueError):
        g.ftd_읽기(_ftd(*[(f"{i:09d}", "AAA", "X" * 20) for i in range(10)]), {"000000001"})


def test_다_훑은_반달은_못_찾았던_것을_다시_찾을_때_받지_않는다(가짜SEC, monkeypatch):
    표, 물음 = 가짜SEC
    monkeypatch.setattr(g, "date", type("D", (), {"today": staticmethod(lambda: date(2026, 12, 17))}))
    표[g.FTD_URL.format(ym="202611a")] = _ftd(("037833100", "AAPL", "APPLE INC"))
    티커표 = {"ftd": {}, "miss": {"OLD": 1.0}}                      # 옛 판의 '못 찾음' — 넓힌 범위로 바로 다시 찾는다
    assert g.티커채우기({"037833100", "999999999"}, 티커표, 지금=1000.0) is True
    assert "202611a" in 티커표["seen"] and 티커표["miss"] == {"999999999": 1000.0} and 티커표["v"] == g.티커판
    # 이레 뒤 — 그사이 12월 a 가 올라왔다. 못 찾았던 것은 그 뒤에 올라온 반달만 본다
    표[g.FTD_URL.format(ym="202612a")] = _ftd(("999999999", "NEWCO", "NEW CO"))
    물음.clear()
    assert g.티커채우기({"037833100", "999999999"}, 티커표, 지금=1000.0 + g.티커재시도) is True
    assert 티커표["ftd"]["999999999"] == ["NEWCO", "NEW CO"]
    assert g.FTD_URL.format(ym="202611a") not in 물음


def test_펀드는_결제불이행_설명으로_법인_꼬리는_떼고_한글_이름이_먼저(monkeypatch):
    ts = 한몸("app.services.listings.ticker_service")
    미국 = {"syms": {}, "strip": {}, "names": {}, "etf": set(), "full": True}
    assert g.보일이름("", {"name": "ISHARES TR", "cusip": "x"}, 미국, "ISHARES CORE S&P 500 ETF") == "iShares Core S&P 500 ETF"
    assert g.보일이름("", {"name": "INVESCO EXCH TRADED FD TR II", "cusip": "x"}, 미국,
                     "INVESCO S&P 500 EQUAL WEIGHT ETF") == "Invesco S&P 500 Equal Weight ETF"
    assert g.보일이름("", {"name": "ONEOK INC NEW", "cusip": "x"}, 미국, "ONEOK INC") == "Oneok Inc"
    assert g.보일이름("", {"name": "KKR & CO INC", "cusip": "x"}, 미국) == "KKR & Co Inc"
    monkeypatch.setattr(ts, "_ko_names", {"KHC": "크래프트 하인즈"})
    monkeypatch.setattr(ts, "_ko_읽음", [True])
    assert g.보일이름("KHC", {"name": "KRAFT HEINZ CO", "cusip": "x"}, 미국) == "크래프트 하인즈"


def test_DB_에_없는_티커는_글로만_ETF_는_ETF_로_잇는다(monkeypatch):
    미국 = {"syms": {"IVV": "iShares Core S&P 500 ETF", "AAPL": "Apple Inc. - Common Stock"},
           "strip": {"IVV": "IVV", "AAPL": "AAPL"}, "names": {}, "etf": {"IVV"}, "full": True}
    monkeypatch.setattr(g, "_티커표", {"ftd": {"464287200": ["IVV", "ISHARES CORE S&P 500 ETF"],
                                              "49177J102": ["ZKVE", "KENVUE INC"]}, "miss": {}})
    ivv = g._붙이기({"cusip": "464287200", "name": "ISHARES TR", "cls": "CORE S&P500 ETF", "value": 5, "shares": 1,
                    "weight": 1.0, "change": "same"}, 미국)
    assert (ivv["symbol"], ivv["market"], ivv["change"]) == ("IVV", "ETF", "same")
    kv = g._붙이기({"cusip": "49177J102", "name": "KENVUE INC", "cls": "COM", "value": 5, "shares": 1, "weight": 1.0}, 미국)
    assert (kv["symbol"], kv["market"], kv["display"]) == ("ZKVE", None, "Kenvue Inc")


def test_받는중은_없는_사람이_있고_쉬는_중이_아닐_때(monkeypatch):
    monkeypatch.setattr(g, "_갱신중", False)
    monkeypatch.setattr(g, "_자료", {})
    monkeypatch.setattr(g, "_상태", {**g._상태, "failed": []})
    monkeypatch.setattr(g, "_시도때", 0.0)
    assert g._받는중() is True                          # 서버가 막 떴다 — 스케줄러가 곧 받는다(화면은 몇 초마다 다시 묻는다)
    monkeypatch.setattr(g, "_상태", {**g._상태, "failed": ["buffett"]})
    assert g._받는중() is False                         # 실패해 쉬는 중
    monkeypatch.setattr(g, "_갱신중", True)
    assert g._받는중() is True
