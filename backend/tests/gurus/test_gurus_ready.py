"""투자 대가 — 미리 지어 눌러 둔 화면(지문·304) · 데우기 · DB 를 못 읽은 때 · 새 공시 알림 차례 · 다음 마감일."""
import gzip
import json
import time
from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from helpers import 한몸

g = 한몸("app.services.market.gurus")
기준 = "2026-09-30"


def _보유(cusip, 이름, 값, 변화="add", 퍼센트=5.0, **더):
    return {"cusip": cusip, "name": 이름, "cls": "COM", "value": 값, "shares": 1.0, "weight": 50.0, "change": 변화,
            "change_pct": 퍼센트, "prev_shares": 1.0, "prev_value": 값, **더}


def _대(기간=기준, **더):
    return {"id": "x", "cik": 1, "filer": "F", "period": 기간, "filed": "2026-11-14", "accession": "1-2-3",
            "prev_period": "2026-06-30", "total": 200, "count": 2, "v": g.자료판, "source": ["a"],
            "holdings": [_보유("037833100", "APPLE INC", 100), _보유("999999999", "MYSTERY CO", 100, "new", None)],
            "sold": [{"cusip": "191216100", "name": "COCA COLA CO", "cls": "COM", "value": 5, "shares": 1, "prev_weight": 1.0}],
            **더}


@pytest.fixture
def 다있음(monkeypatch):
    """대가를 다 받아 둔 때"""
    d = {x["id"]: _대() for x in g.대가들}
    미국 = {"syms": {"AAPL": "Apple Inc.", "KO": "Coca-Cola"}, "strip": {"AAPL": "AAPL", "KO": "KO"}, "names": {},
          "etf": set(), "full": True}
    monkeypatch.setattr(g, "_자료", d)
    monkeypatch.setattr(g, "_티커표", {"ftd": {"037833100": ["AAPL", ""], "191216100": ["KO", ""]}, "miss": {}})
    monkeypatch.setattr(g, "_미국표", lambda: 미국)
    monkeypatch.setattr(g, "기준분기", lambda 오늘=None: 기준)
    monkeypatch.setattr(g, "데우기쉼", 0.0)
    monkeypatch.setattr(g, "_흐름", {})
    g._화면캐시.clear()
    g._판[0] += 1
    yield d
    g._화면캐시.clear()
    g._판[0] += 1


# ── 눌러 둔 글 ─────────────────────────────────────────────
def test_누른_글은_같은_값이면_지문도_글도_같다():
    from app.core.ready_json import 누르기
    a, b = 누르기({"가": [1, None, "값"]}), 누르기({"가": [1, None, "값"]})
    assert a == b and a.값() == {"가": [1, None, "값"]}
    assert 누르기({"가": 2}).지문 != a.지문
    with pytest.raises(ValueError):
        누르기({"가": float("nan")})                       # JSON 이 아닌 NaN 을 내보내지 않는다


@pytest.mark.parametrize("길", ["/api/v1/gurus", "/api/v1/gurus/buffett"])
def test_눌러_둔_그대로_보내고_이미_가졌으면_304(다있음, 길):
    from app.main import app
    c = TestClient(app)
    r = c.get(길, headers={"Accept-Encoding": "gzip"})
    assert r.status_code == 200 and r.headers["content-encoding"] == "gzip" and r.headers["cache-control"] == "no-cache"
    assert r.headers["content-type"].startswith("application/json") and "accept-encoding" in r.headers["vary"].lower()
    지문 = r.headers["etag"]
    assert 지문.startswith('W/"')
    # gzip 을 못 받는 쪽에는 풀어서 — 같은 값, 같은 지문
    맨 = c.get(길, headers={"Accept-Encoding": "identity"})
    assert "content-encoding" not in 맨.headers and 맨.json() == r.json() and 맨.headers["etag"] == 지문
    같음 = c.get(길, headers={"If-None-Match": 지문})
    assert 같음.status_code == 304 and 같음.content == b"" and 같음.headers["etag"] == 지문
    assert c.get(길, headers={"If-None-Match": 'W/"other"'}).status_code == 200


def test_상세는_빈_칸과_증권_번호를_빼고_영문_이름은_한글로_보이는_줄에만(다있음, monkeypatch):
    ts = 한몸("app.services.listings.ticker_service")
    monkeypatch.setattr(ts, "_ko_names", {})
    v = g.상세("buffett")
    애플, 모름 = v["holdings"]
    assert 애플 == {"value": 100, "symbol": "AAPL", "market": "US", "display": "애플", "weight": 50.0, "change": "add",
                  "change_pct": 5.0, "en": "apple"}
    assert 모름["display"] == "Mystery Co" and not {"en", "symbol", "market", "change_pct", "cusip", "issuer"} & set(모름)
    assert v["sold"][0]["en"] == "coca cola" and v["refreshing"] is False


def test_자료가_그대로면_지어_둔_것을_내고_바뀐_사람만_새로_짓는다(다있음, monkeypatch):
    지은: list[str] = []
    진짜 = g._상세값
    monkeypatch.setattr(g, "_상세값", lambda 대가, *a: 지은.append(대가["id"]) or 진짜(대가, *a))
    첫 = g.보낼상세("buffett")
    assert g.보낼상세("buffett") is 첫 and 지은 == ["buffett"]
    g._판[0] += 1
    둘 = g.보낼상세("buffett")
    assert 둘.지문 == 첫.지문 and 지은 == ["buffett"] * 2          # 다시 지었어도 값이 같으면 지문이 같다


# ── 데우기 ─────────────────────────────────────────────────
def test_데우면_목록과_모두의_상세를_지어_두고_그_뒤로는_할_일이_없다(다있음, monkeypatch):
    assert g.화면_데우기() == 1 + len(g.대가들)
    assert {k for k in g._화면캐시 if k.startswith("detail:")} == {"detail:" + x["id"] for x in g.대가들}
    assert g.데우기_시작() is False                                # 다 지어져 있다
    # 우리 종목 DB 를 다 못 읽었으면(서버가 막 떴다) 짓지 않는다
    g._화면캐시.clear()
    반쪽 = {**g._미국표(), "full": False}
    monkeypatch.setattr(g, "_미국표", lambda: 반쪽)
    assert g.화면_데우기() == 0 and g.데우기_시작() is False and not g._화면캐시


def test_누가_목록만_먼저_새로_열었어도_상세를_마저_데운다(다있음, monkeypatch):
    시작: list = []
    monkeypatch.setattr(g, "화면_데우기", lambda: 시작.append(1))
    g.보낼목록()                                                    # 방문자가 목록을 먼저 열었다
    assert g.데우기_시작() is True
    for _ in range(100):
        if not g._데우는중[0]:
            break
        time.sleep(0.02)
    assert 시작 == [1]
    for x in g.대가들:
        g.보낼상세(x["id"])
    assert g.데우기_시작() is False and 시작 == [1]


def test_종목_DB_나_한글_이름이_바뀌면_뒤에서_다시_짓는다(다있음, monkeypatch):
    import threading
    끝 = threading.Event()
    진짜 = g.화면_데우기

    def 데우기():
        try:
            return 진짜()
        finally:
            끝.set()
    g.화면_데우기()
    판 = [g._한글판()]
    monkeypatch.setattr(g, "_한글판", lambda: 판[0] + 1)
    monkeypatch.setattr(g, "화면_데우기", 데우기)
    assert g.데우기_시작() is True and 끝.wait(10)
    for _ in range(100):
        if not g._데우는중[0]:
            break
        끝.wait(0.05)
    assert g._데우는중[0] is False and g.데우기_시작() is False


def test_모두_받아_둔_뒤에는_뒤에서_확인하는_동안에도_받는_중이라고_하지_않는다(다있음, monkeypatch):
    """예전엔 여섯 시간마다 공시를 확인하는 몇 분 동안, 열어 둔 화면이 몇 초마다 목록을 통째로 다시 받았다"""
    monkeypatch.setattr(g, "_받는중", lambda: True)
    assert g.목록()["refreshing"] is False and g.상세("buffett")["refreshing"] is False
    del 다있음["dalio"]
    assert g.목록()["refreshing"] is True and g.상세("dalio")["refreshing"] is True


# ── DB 를 못 읽은 때 ───────────────────────────────────────
def test_DB_를_못_읽으면_빈_것으로_알지_않고_쉬었다_다시_읽는다(monkeypatch):
    """예전엔 서버가 뜨는 순간 DB 가 한 번 비틀하면 '아무것도 없다' 로 알고, 다 있는 자료를 SEC 에서 처음부터 다시 받았다"""
    답 = [None, ({"nps": _대()}, {"ftd": {"A": ["AAA", ""]}, "miss": {}, "alias": {"B": "A"}})]
    monkeypatch.setattr(g, "_자료", None)
    monkeypatch.setattr(g, "_db_읽기", lambda: 답.pop(0))
    monkeypatch.setattr(g, "_못읽은때", [float("-inf")])
    monkeypatch.setattr(g, "_시도때", 0.0)
    monkeypatch.setattr(g, "_시도한때", {})
    받음: list = []
    monkeypatch.setattr(g, "한사람받기", lambda *a, **k: 받음.append(a) or {})
    assert g.자료() == {} and g.읽었나() is False
    assert len(답) == 1                                             # 쉬는 동안은 다시 두드리지 않는다
    assert g._받는중() is True and g._오래된가(1e12) is False and g._뒤에서_받기() is False
    g.새로받기()
    assert g.주기_확인() is False and 받음 == []                      # 못 읽은 채로 받아 덮어쓰지 않는다
    assert g.목록()["refreshing"] is True
    판 = g._판[0]
    monkeypatch.setattr(g, "_못읽은때", [float("-inf")])
    assert list(g.자료()) == ["nps"] and g._판[0] > 판               # 빈 화면을 지어 둔 채로 두지 않는다
    assert g.목록()["gurus"][[x["id"] for x in g.대가들].index("nps")]["loaded"] is True


def test_맞추는_법이_바뀌면_공시를_다시_받지_않고_바로_다시_맞춘다(monkeypatch):
    """피셔의 엑슨모빌은 이름이 잘려 있어 '신규' 와 '매도' 로 갈렸고, 그 티커까지 지워져 있었다. 고친 서버가 다음 확인(6시간)을
    기다리지 않고 바로 잇는다 — 지워 둔 티커도 다시 찾는다"""
    def 줄(cusip, 이름, 변화, **더):
        return {"cusip": cusip, "name": 이름, "cls": "COM", "value": 100, "shares": 10.0, "weight": 100.0, "change": 변화,
                "change_pct": None, "prev_shares": None, "prev_value": None, **더}
    v = {"period": 기준, "prev_period": "2026-06-30", "prev_total": 90, "total": 100, "count": 1, "v": g.자료판, "source": ["a"],
         "holdings": [줄("30233Q108", "EXXONMOBIL HOLDINGS CORPORATIO", "new")],
         "sold": [{"cusip": "30231G102", "name": "EXXON MOBIL CORP", "cls": "COM", "value": 90, "shares": 9.5, "prev_weight": 100.0}],
         "checked_at": "2999-01-01T00:00:00+00:00"}
    표 = {"ftd": {"30231G102": ["XOM", "EXXON MOBIL CORP"], "30233Q108": ["", "EXXONMOBIL HOLDINGS CORP"]}, "miss": {}, "v": g.티커판}
    d = {"buffett": v}
    monkeypatch.setattr(g, "_자료", d)
    monkeypatch.setattr(g, "_티커표", 표)
    monkeypatch.setattr(g, "_흐름", {})
    monkeypatch.setattr(g, "대가들", (g._대가["buffett"],))
    monkeypatch.setattr(g, "_시도한때", {})
    monkeypatch.setattr(g, "_미국표", lambda: {"syms": {"XOM": "ExxonMobil Holdings Corporation Common Stock"}, "strip": {"XOM": "XOM"},
                                            "full": True, "names": {"EXXONMOBIL": ["XOM"]}, "etf": set()})
    monkeypatch.setattr(g, "한사람받기", lambda 대가, 전값, 흐름=None: {**전값, "checked_at": "2999-01-02T00:00:00+00:00"})
    monkeypatch.setattr(g, "티커_다시보기", lambda *a, **k: False)
    monkeypatch.setattr(g, "_분할증거_새로", lambda d: None)
    찾은: list = []

    def 채우기(cusip들, 표, *a):
        찾은.append(sorted(c for c in cusip들 if c not in 표["ftd"]))
        표["ftd"]["30233Q108"] = ["XOM", "EXXONMOBIL HOLDINGS CORP"]
        return True
    monkeypatch.setattr(g, "티커채우기", 채우기)
    monkeypatch.setattr(g, "_db_쓰기", lambda k, v: None)
    assert g._오래된가(1e9) is True                                  # 확인한 지 얼마 안 됐어도
    g.새로받기()
    assert 찾은 == [["30233Q108"]] and 표["mv"] == g.맞춤판
    h = d["buffett"]["holdings"][0]
    assert (h["change"], h["change_pct"], h["from_cusip"], d["buffett"]["sold"]) == ("add", 5.26, "30231G102", [])
    assert 표["ftd"]["30233Q108"][0] == "XOM" and 표["alias"] == {"30233Q108": "30231G102"}
    assert g._오래된가(1e9) is False                                 # 한 번이면 된다


def test_DB_를_읽다가_실패하면_None(monkeypatch):
    import app.db.database as D

    def 터짐():
        raise RuntimeError("DB")
    monkeypatch.setattr(D, "SessionLocal", 터짐)
    assert g._db_읽기() is None


# ── 새 공시 알림 ───────────────────────────────────────────
class Test알림차례:
    def _받기(self, monkeypatch, d, 새것):
        monkeypatch.setattr(g, "_자료", d)
        monkeypatch.setattr(g, "대가들", [g._대가["buffett"]])
        monkeypatch.setattr(g, "_흐름", {})
        monkeypatch.setattr(g, "_티커표", {"ftd": {}, "miss": {}, "mv": g.맞춤판})
        monkeypatch.setattr(g, "_시도한때", {})
        monkeypatch.setattr(g, "한사람받기", lambda 대가, 전값, 흐름=None: 새것)
        monkeypatch.setattr(g, "티커채우기", lambda *a, **k: False)
        monkeypatch.setattr(g, "티커_다시보기", lambda *a, **k: False)
        monkeypatch.setattr(g, "_분할증거_새로", lambda d: None)
        쓴것: list = []
        monkeypatch.setattr(g, "_db_쓰기", lambda k, v: 쓴것.append((k, json.loads(json.dumps(v)))))
        return 쓴것

    def test_분할까지_맞춘_뒤에_알리고_못_알리면_다음에_다시(self, monkeypatch):
        d = {"buffett": _대("2026-06-30")}
        쓴것 = self._받기(monkeypatch, d, _대())

        def 맞추기(d, *a):
            v = d["buffett"]
            d["buffett"] = {**v, "holdings": [{**h, "change": "same"} for h in v["holdings"]]}
            return {"buffett"}
        monkeypatch.setattr(g, "분할맞추기", 맞추기)
        알림: list = []

        def 알리기(대가, v):
            알림.append([h["change"] for h in v["holdings"]])
            if len(알림) == 1:
                raise RuntimeError("DB 끊김")
            return 1
        monkeypatch.setattr(g, "새공시_알리기", 알리기)
        g.새로받기()
        assert 알림 == [["same", "same"]]                            # 화면에 보일 것과 같은 수로
        # 못 알렸다 — 표시가 자료와 함께 DB 에 남아, 서버가 꺼졌다 켜져도 다음에 보낸다
        assert d["buffett"]["announce"] == 기준 and 쓴것[-1][1]["announce"] == 기준
        monkeypatch.setattr(g, "_뒤에서_받기", lambda: False)
        g.주기_확인()
        assert len(알림) == 2 and "announce" not in d["buffett"] and "announce" not in 쓴것[-1][1]
        g.주기_확인()
        assert len(알림) == 2

    def test_못_알린_표시는_고친_공시로_새로_견줘도_이어_간다(self, monkeypatch):
        d = {"buffett": {**_대(), "announce": 기준}}                 # 지난번에 알리지 못했다
        self._받기(monkeypatch, d, {**_대(), "amended": True})        # 같은 분기를 고친 공시로 새로 견준 값 — 표시가 없다
        monkeypatch.setattr(g, "분할맞추기", lambda d, *a: set())
        알림: list = []
        monkeypatch.setattr(g, "새공시_알리기", lambda 대가, v: 알림.append((v["period"], v["amended"])) or 1)
        g.새로받기()
        assert 알림 == [(기준, True)] and "announce" not in d["buffett"]
        monkeypatch.setattr(g, "한사람받기", lambda 대가, 전값, 흐름=None: {**전값, "checked_at": "나중"})
        g.새로받기()
        assert len(알림) == 1

    def test_못_받은_분기만_달라져도_적어_둔다(self, monkeypatch):
        """안 적으면 보유 인원 추이가 그 분기를 적게 센다"""
        v = _대()
        쓴것 = self._받기(monkeypatch, {"buffett": v}, v)
        monkeypatch.setattr(g, "분할맞추기", lambda d, *a: set())
        monkeypatch.setattr(g, "_흐름", {"buffett": {"periods": {기준: {"w": {}}}}})

        def 받기(대가, 전값, 흐름):
            흐름["holes"] = ["2025-03-31"]
            return {**전값, "checked_at": "나중"}
        monkeypatch.setattr(g, "한사람받기", 받기)
        g.새로받기()
        assert g._흐름["buffett"]["holes"] == ["2025-03-31"]
        assert [x["holes"] for k, x in 쓴것 if k == "flow:buffett"] == [["2025-03-31"]]
        쓴것.clear()
        g.새로받기()                                                  # 그대로면 다시 쓰지 않는다
        monkeypatch.setattr(g, "한사람받기", lambda *a: 1 / 0)         # 공시 목록도 못 받은 때 — 적어 둔 것을 지우지 않는다
        g.새로받기()
        assert not [k for k, _ in 쓴것 if k.startswith("flow:")] and g._흐름["buffett"]["holes"] == ["2025-03-31"]

    def test_다_맞출_때까지_화면은_지난_값을_그대로_보인다(self, monkeypatch):
        """예전엔 받는 대로 끼워, 몇 분 동안 번호가 바뀐 종목이 '신규' 와 '매도' 로 갈려 보이고 지어 둔 화면도 버려졌다"""
        옛 = _대("2026-06-30")
        d = {"buffett": 옛}
        쓴것 = self._받기(monkeypatch, d, None)
        monkeypatch.setattr(g, "_흐름", {"buffett": {"periods": {"2026-06-30": {"w": {}}}, "holes": []}})

        def 받기(대가, 전값, 흐름):
            흐름["periods"][기준] = {"w": {}}
            return _대()
        monkeypatch.setattr(g, "한사람받기", 받기)
        monkeypatch.setattr(g, "티커채우기", lambda *a, **k: True)       # 티커 표가 바뀌어도 아직이다
        monkeypatch.setattr(g, "새공시_알리기", lambda *a: 0)
        판 = g._판[0]
        본: list = []

        def 맞추기(새것, *a):
            본.append((새것["buffett"]["period"], g.자료()["buffett"] is 옛, list(g._흐름["buffett"]["periods"]), g._판[0] == 판,
                      [k for k, _ in 쓴것 if k != "tickers"]))
            새것["buffett"] = {**새것["buffett"], "맞춤": True}
            return {"buffett"}
        monkeypatch.setattr(g, "분할맞추기", 맞추기)
        g.새로받기()
        assert 본 == [(기준, True, ["2026-06-30"], True, [])]
        assert d["buffett"]["period"] == 기준 and d["buffett"]["맞춤"] and list(g._흐름["buffett"]["periods"]) == ["2026-06-30", 기준]
        assert g._판[0] == 판 + 1                                      # 지어 둔 화면은 한 번만 버린다
        assert [k for k, _ in 쓴것] == ["tickers", "flow:buffett", "guru:buffett", "guru:buffett"]     # 끝은 알린 표시를 지운 것

    def test_처음_받는_사람은_바로_보인다(self, monkeypatch):
        d: dict = {}
        self._받기(monkeypatch, d, _대())
        본: list = []
        monkeypatch.setattr(g, "분할맞추기", lambda 새것, *a: 본.append(list(g.자료())) or set())
        판 = g._판[0]
        g.새로받기()
        assert 본 == [["buffett"]] and g._판[0] == 판 + 1

    def test_맞추다_넘어져도_받은_것은_보인다(self, monkeypatch):
        d = {"buffett": _대("2026-06-30")}
        쓴것 = self._받기(monkeypatch, d, _대())
        monkeypatch.setattr(g, "분할맞추기", lambda *a: 1 / 0)
        monkeypatch.setattr(g, "새공시_알리기", lambda *a: 0)
        g.새로받기()
        assert d["buffett"]["period"] == 기준 and 쓴것[-1][0] == "guru:buffett"

    def test_티커_표만_바뀌어도_화면을_새로_짓는다(self, monkeypatch):
        v = _대()
        self._받기(monkeypatch, {"buffett": v}, {**v, "checked_at": "나중"})
        monkeypatch.setattr(g, "분할맞추기", lambda d, *a: set())
        monkeypatch.setattr(g, "티커채우기", lambda *a, **k: True)
        판 = g._판[0]
        g.새로받기()
        assert g._판[0] == 판 + 1

    def test_공시가_그대로면_지어_둔_화면도_그대로(self, monkeypatch):
        v = _대()
        self._받기(monkeypatch, {"buffett": v}, {**v, "checked_at": "나중"})
        monkeypatch.setattr(g, "분할맞추기", lambda d, *a: set())
        판 = g._판[0]
        g.새로받기()
        assert g._판[0] == 판


def test_같은_분기를_이미_알린_사람은_건너뛴다():
    from app.db.database import SessionLocal
    from app.models.community import Notification
    from app.models.stock import GuruFollow
    from app.models.user import User
    ids = (876601, 876602)
    db = SessionLocal()

    def 치우기():
        for 표, 칸 in ((Notification, Notification.user_id), (GuruFollow, GuruFollow.user_id), (User, User.id)):
            db.query(표).filter(칸.in_(ids)).delete(synchronize_session=False)
        db.commit()
    치우기()
    try:
        for i in ids:
            db.add(User(id=i, username=f"guru{i}", email=f"g{i}@example.com", hashed_password="x"))
        db.commit()
        db.add_all([GuruFollow(user_id=i, guru_id="buffett") for i in ids])
        db.add(Notification(user_id=ids[0], actor_id=None, kind="guru_filing", symbol="buffett", market="GURU",
                            preview="워런 버핏 · 2026년 3분기 13F — 신규 1"))
        db.add(Notification(user_id=ids[1], actor_id=None, kind="guru_filing", symbol="buffett", market="GURU",
                            preview="워런 버핏 · 2026년 2분기 13F — 신규 1"))
        db.commit()
        assert g.새공시_알리기(g._대가["buffett"], _대()) == 1
        assert g.새공시_알리기(g._대가["buffett"], _대()) == 0
        받은 = {i: db.query(Notification).filter(Notification.user_id == i).count() for i in ids}
        assert 받은 == {ids[0]: 1, ids[1]: 2}
    finally:
        치우기()
        db.close()


# ── 다음 공시 ──────────────────────────────────────────────
@pytest.mark.parametrize("기준, 분기, 마감", [
    ("2026-09-30", "2026-12-31", "2027-02-16"),       # 2/14 일요일 · 2/15 대통령의 날
    ("2025-09-30", "2025-12-31", "2026-02-17"),       # 2/14 토요일 · 2/16 대통령의 날
    ("2027-09-30", "2027-12-31", "2028-02-14"),       # 2/14 월요일이지만 둘째 주다
    ("2026-06-30", "2026-09-30", "2026-11-16"),       # 11/14 토요일
    ("2025-12-31", "2026-03-31", "2026-05-15"),
])
def test_다음_분기의_공시_마감일(기준, 분기, 마감):
    assert g.다음마감(기준) == {"period": 분기, "due": 마감}


def test_목록에_다음_마감일과_벌써_낸_사람_수(다있음):
    assert g.목록()["next"] == {"period": "2026-12-31", "due": "2027-02-16", "filed": 0}
    다있음["nps"], 다있음["buffett"] = _대("2026-12-31"), _대("2026-12-31")
    g._판[0] += 1
    assert g.목록()["next"]["filed"] == 2
    assert datetime.fromisoformat(g.목록()["next"]["due"]).weekday() < 5


def test_상세_한_장의_크기(다있음):
    """천 종목이어도 눌러 두면 작다 — 화면이 쓰지 않는 칸이 다시 끼어들면 여기서 안다"""
    다있음["cohen"] = _대(holdings=[_보유(f"{i:09d}", f"COMPANY {i} HOLDINGS INC", 1000 - i % 7) for i in range(1000)])
    g._판[0] += 1
    글 = g.보낼상세("cohen")
    assert len(글.눌린) < 25_000 and set(json.loads(gzip.decompress(글.눌린))["holdings"][5]) == {
        "value", "display", "weight", "change", "change_pct"}
