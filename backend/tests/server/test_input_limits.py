"""들어오는 값의 한도 — 무한·없는 날짜, 한 사람이 쌓는 수, 남에게 보이는 칸, 바깥에서 받은 파일."""
import io
import logging
import zipfile

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.core import inputs as 입력
from app.core import untrusted_files as 받은파일
from app.core.cache import cache
from app.core.security import create_access_token, hash_password
from app.db.database import Base, SessionLocal, engine
from app.main import app
from app.models.community import UserFollow
from app.models.push import PushSubscription
from app.models.stock import Portfolio, PortfolioItem
from app.models.user import User
from app.services import push_service
from app.services.account_delete import 회원지우기

길 = "/api/v1"
이름들 = ("limsec_a", "limsec_b", "limsec_gone")


def _치우기():
    with SessionLocal() as s:
        for u in s.query(User).filter(User.username.in_(이름들)).all():
            회원지우기(s, u)
        s.commit()


@pytest.fixture
def 나():
    Base.metadata.create_all(bind=engine)
    _치우기()
    with SessionLocal() as s:
        사람 = [User(username=n, hashed_password=hash_password("Passw0rd!"), is_active=n != "limsec_gone") for n in 이름들]
        s.add_all(사람)
        s.commit()
        번호 = {u.username: u.id for u in 사람}
    c = TestClient(app)
    c.headers["Authorization"] = f"Bearer {create_access_token({'sub': str(번호['limsec_a'])})}"
    yield c, 번호
    _치우기()


def _날것(c, 방식: str, 주소: str, 몸: str):
    """JSON 글을 그대로 보낸다 — json= 으로는 1e999(무한)를 못 보낸다"""
    return c.request(방식, f"{길}{주소}", content=몸, headers={"Content-Type": "application/json"})


class Test무한과_없는_날짜:
    @pytest.mark.parametrize("방식, 주소, 몸", [
        ("POST", "/portfolio/items", '{"symbol":"AAPL","market":"US","shares":1e999,"avg_price":1}'),
        ("POST", "/portfolio/items", '{"symbol":"AAPL","market":"US","shares":1,"avg_price":1e999}'),
        ("POST", "/portfolio/items", '{"symbol":"AAPL","market":"US","shares":NaN,"avg_price":1}'),
        ("POST", "/portfolio/items", '{"symbol":"AAPL","market":"US","shares":1,"avg_price":1,"input_exchange_rate":1e999}'),
        ("POST", "/portfolio/items", '{"symbol":"AAPL","market":"US","shares":1,"avg_price":1,"purchase_date":"2026-02-30"}'),
        ("POST", "/portfolio/items", '{"symbol":"AAPL","market":"US","shares":1,"avg_price":1,"purchase_date":"어제"}'),
        ("POST", "/alerts", '{"symbol":"AAPL","market":"US","direction":"above","target":1e999}'),
        ("POST", "/screening/run", '{"market":"US","filters":{"per":{"max":1e999}}}'),
        ("POST", "/screening/run", '{"market":"US","filters":{"per":{"min":NaN}}}'),
    ])
    def test_받지_않는다(self, 나, 방식, 주소, 몸):
        assert _날것(나[0], 방식, 주소, 몸).status_code == 422

    def test_날짜를_비우면_없는_것으로(self, 나):
        c, _ = 나
        r = c.post(f"{길}/portfolio/items", json={"symbol": "AAPL", "market": "US", "shares": 1, "avg_price": 1,
                                                  "purchase_date": ""})
        assert r.status_code == 201 and r.json()["purchaseDate"] is None


class Test한_사람이_쌓는_수:
    def test_넘으면_400_으로_알려_준다(self):
        입력.자리있나(99, 100, "보기는")
        with pytest.raises(HTTPException) as e:
            입력.자리있나(100, 100, "보기는")
        assert e.value.status_code == 400 and "100개까지" in e.value.detail
        with pytest.raises(HTTPException):
            입력.자리있나(90, 100, "보기는", 더할수=11)

    @pytest.mark.parametrize("한도이름, 주소, 몸, 됨", [
        ("포트폴리오_최대", "/portfolio/portfolios", {"name": "가"}, 201),
        ("보유종목_최대", "/portfolio/items", {"symbol": "AAPL", "market": "US", "shares": 1, "avg_price": 1}, 201),
        ("관심폴더_최대", "/watchlist/folders", {"name": "가"}, 200),
        ("관심종목_최대", "/watchlist/items", {"symbol": "AAPL", "market": "US"}, 200),
        ("스크리닝보기_최대", "/screening/presets", {"name": "가", "market": "US", "sort_by": "per"}, 200),
    ])
    def test_저장하는_길마다(self, 나, monkeypatch, 한도이름, 주소, 몸, 됨):
        c, _ = 나
        monkeypatch.setattr(입력, 한도이름, 0)
        r = c.post(f"{길}{주소}", json=몸)
        assert r.status_code == 400 and "까지 저장할 수 있어요" in r.json()["detail"]
        monkeypatch.undo()
        assert c.post(f"{길}{주소}", json=몸).status_code == 됨

    def test_알림을_켠_기기는_오래된_것부터_뺀다(self, 나, monkeypatch):
        _, 번호 = 나
        monkeypatch.setattr(push_service, "알림기기_최대", 3)
        with SessionLocal() as s:
            for i in range(5):
                push_service.구독하기(s, 번호["limsec_a"], f"https://fcm.googleapis.com/fcm/send/limsec{i}", "p", "a")
            push_service.구독하기(s, 번호["limsec_b"], "https://fcm.googleapis.com/fcm/send/limsecb", "p", "a")
            남은것 = [p.endpoint[-1] for p in s.query(PushSubscription)
                    .filter(PushSubscription.user_id == 번호["limsec_a"]).order_by(PushSubscription.id)]
            assert 남은것 == ["2", "3", "4"]
            assert s.query(PushSubscription).filter(PushSubscription.user_id == 번호["limsec_b"]).count() == 1

    def test_내_전략_목록을_한꺼번에_다_달라고_할_수_없다(self, 나):
        assert 나[0].get(f"{길}/backtest/results", params={"limit": 100_000}).status_code == 422


class Test남에게_보이는_것:
    def test_공개_포트폴리오에_메모와_산_날은_없다(self, 나):
        c, 번호 = 나
        with SessionLocal() as s:
            pf = Portfolio(name="공개", user_id=번호["limsec_b"], is_public=True)
            s.add(pf)
            s.flush()
            s.add(PortfolioItem(user_id=번호["limsec_b"], portfolio_id=pf.id, symbol="AAPL", market="US", name="애플",
                                shares=3, avg_price=100, note="비밀 메모", purchase_date="2026-01-02"))
            s.commit()
        답 = c.get(f"{길}/portfolio/public/{번호['limsec_b']}")
        assert 답.status_code == 200 and "비밀 메모" not in 답.text and "2026-01-02" not in 답.text
        줄 = 답.json()[0]["items"][0]
        assert 줄["shares"] == 3 and 줄["avgPrice"] == 100

    def test_없는_사람은_팔로우할_수_없다(self, 나):
        c, 번호 = 나
        assert c.post(f"{길}/community/users/999999999/follow").status_code == 404
        assert c.post(f"{길}/community/users/{번호['limsec_gone']}/follow").status_code == 404
        assert c.post(f"{길}/community/users/{번호['limsec_b']}/follow").json() == {"followed": True}
        assert c.post(f"{길}/community/users/{번호['limsec_b']}/follow").json() == {"followed": False}
        with SessionLocal() as s:
            assert s.query(UserFollow).filter(UserFollow.follower_id == 번호["limsec_a"]).count() == 0

    def test_모르는_시장을_보내도_캐시_칸이_늘지_않는다(self, 나, monkeypatch):
        쓴이름 = []
        원래 = cache.set
        monkeypatch.setattr(cache, "set", lambda k, *a, **kw: (쓴이름.append(k), 원래(k, *a, **kw))[1])
        for i in range(3):
            cache.delete_pattern("feed:")
            assert 나[0].get(f"{길}/community/feed", params={"market": f"zz{i}"}).status_code == 200
        피드 = {k for k in 쓴이름 if k.startswith("feed:")}
        assert 피드 == {"feed:latest:ALL:1:20:"}


class Test바깥에서_받은_파일:
    def _압축(self, 크기: int) -> bytes:
        통 = io.BytesIO()
        with zipfile.ZipFile(통, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("a.xml", b"0" * 크기)
        return 통.getvalue()

    def test_작게_와서_크게_풀리는_압축은_안_푼다(self):
        assert len(받은파일.압축에서(self._압축(1000), "a.xml", 1000)) == 1000
        with pytest.raises(ValueError):
            받은파일.압축에서(self._압축(1001), "a.xml", 1000)

    def test_엔티티를_부풀리는_XML_은_안_읽는다(self):
        with pytest.raises(ValueError):
            받은파일.xml_읽기(b'<!DOCTYPE x [<!ENTITY a "aaaa">]><x>&a;</x>')
        assert 받은파일.xml_읽기("<x><list>가</list></x>".encode()).findtext("list") == "가"


class Test기록에_남기지_않는_것:
    def test_바깥에_보낸_요청의_주소(self):
        """주소에 인증키가 들어 있는 곳이 있다(DART·한국은행·Finnhub)"""
        for 이름 in ("httpx", "httpcore"):
            assert not logging.getLogger(이름).isEnabledFor(logging.INFO)

    def test_DB_오류_글에_넣으려던_값(self):
        assert engine.hide_parameters is True


def test_캘린더_글에_줄을_끼워_넣을_수_없다():
    from app.services.ipo_calendar import _글
    assert _글("가\r나\r\n다\n라\x00") == "가\\n나\\n다\\n라"
    assert "\r" not in _글("SUMMARY\rBEGIN:VEVENT") and "\n" not in _글("a\rb")
