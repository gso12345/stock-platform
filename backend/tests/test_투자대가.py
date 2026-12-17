"""투자 대가 포트폴리오(SEC 13F) — 읽기·모으기·견주기·고친 공시·티커 잇기·화면 값.

바깥(SEC)에는 묻지 않는다 — gurus._받기 를 주소 → 본문 표로 바꿔 끼운다."""
import io
import json
import zipfile
from datetime import date, datetime, timezone

import httpx
import pytest

from app.services.market import gurus as g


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
            줄 = g.정보표_읽기(본문)
            assert 줄 == [{"cusip": "037833100", "name": "APPLE INC", "cls": "COM", "value": 2_000_000.0,
                          "shares": 10_000.0, "kind": "SH", "put_call": ""}]

    def test_2023년_전_공시는_천달러로_적었다(self):
        assert g.정보표_읽기(_표(("APPLE INC", "COM", "037833100", 2_000, 10_000, "SH", "")),
                          천단위=True)[0]["value"] == 2_000_000.0

    def test_요즘_공시도_한주값이_1달러가_안되면_천달러로_본다(self):
        # 바우포스트·듀케인 — 평가액을 천 달러로 적어 합이 5백만 달러로 나왔다
        줄 = g.정보표_읽기(_표(("APPLE INC", "COM", "037833100", 2_000, 10_000, "SH", ""),
                              ("COCA COLA CO", "COM", "191216100", 700, 10_000, "SH", "")))
        assert [r["value"] for r in 줄] == [2_000_000.0, 700_000.0]
        # 달러로 적은 것은 그대로
        assert g.정보표_읽기(_표(애플))[0]["value"] == 2_000_000.0

    def test_DTD_가_든_XML_은_읽지_않는다(self):
        with pytest.raises(ValueError):
            g.정보표_읽기(b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]><informationTable/>')

    def test_고친_종류(self):
        본 = (b'<edgarSubmission xmlns="http://www.sec.gov/edgar/thirteenffiler"><formData><coverPage>'
             b'<isAmendment>true</isAmendment><amendmentInfo><amendmentType>NEW HOLDINGS</amendmentType>'
             b'</amendmentInfo></coverPage></formData></edgarSubmission>')
        assert g.고친종류(본) == "NEW HOLDINGS"
        assert g.고친종류(b"<broken") == ""


class Test모으기와견주기:
    def test_같은_종목_여러_줄은_더하고_옵션_채권은_뺀다(self):
        줄 = g.정보표_읽기(_표(애플, ("APPLE INC", "COM", "037833100", 1_000_000, 5_000, "SH", ""),
                              ("APPLE INC", "CALL", "037833100", 9_000_000, 40_000, "SH", "Call"),
                              ("TESLA INC", "NOTE 2%", "88160RAG6", 500_000, 400_000, "PRN", "")))
        주식, 옵션, 채권 = g.모으기(줄)
        assert list(주식) == ["037833100"]
        assert 주식["037833100"]["value"] == 3_000_000.0 and 주식["037833100"]["shares"] == 15_000.0
        assert 옵션 == {"count": 1, "value": 9_000_000.0}
        assert 채권 == {"count": 1, "value": 500_000.0}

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
        monkeypatch.setattr(g, "_뒤에서_받기", lambda: False)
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


def test_뒤에서_받기는_한번에_하나(monkeypatch):
    monkeypatch.setattr(g, "_갱신중", True)
    assert g._뒤에서_받기() is False


def test_처음_셋이_다_막히면_더_묻지_않는다(monkeypatch):
    물음 = []

    def 막힘(대가, 전값=None):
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
    from app.services.listings import ticker_service as ts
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


def test_못_받은_대가는_한_시간_뒤에_다시(monkeypatch):
    지금 = 1_900_000_000.0
    새것 = datetime.fromtimestamp(지금 - 60, tz=timezone.utc).isoformat()
    monkeypatch.setattr(g, "_자료", {x["id"]: {"checked_at": 새것} for x in g.대가들 if x["id"] != "burry"})
    monkeypatch.setattr(g, "_시도한때", {"burry": 지금 - 600})
    assert g._오래된가(지금) is False                    # 버리는 10분 전에 못 받았다 — 아직 기다린다
    assert g._오래된가(지금 + g.실패다시) is True
    monkeypatch.setattr(g, "_시도한때", {})
    assert g._오래된가(지금) is True                     # 서버가 막 떴다 — 없는 사람은 바로 받으러 간다
