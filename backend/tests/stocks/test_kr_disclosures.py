"""국내 종목의 '최근 공시'(2026-12-23).

운영에 OpenDART 인증키가 없어, 삼성전자까지 모든 국내 종목이 '최근 공시가 없어요' 였다(0.15초 만에 빈 목록).
키가 없으면 네이버에서 받는다. 지키는 것:

 1  정말 없는 것([])과 못 받은 것(503)을 가른다 — 화면이 '없어요' 와 '못 불러왔어요 · 다시 시도' 로 다르게 적는다
 2  못 받으면 지난 목록이라도 보인다
 3  우선주는 보통주의 공시를 본다(공시는 회사 앞으로 나온다)
 4  같은 것을 두 번 받지 않는다 — 메모리 30분 · DB 한 시간 · 여럿이 함께 열면 한 번
"""
import asyncio
import time

import pytest
from fastapi.testclient import TestClient
from helpers import 한몸

from app.api.routes.stocks import news as R
from app.core import fetchcache as F
from app.core.cache import cache
from app.core.config import settings
from app.main import app
from app.services.fundamentals import dart_service as D
from app.services.fundamentals import naver_disclosures as N

T = 한몸("app.services.listings.ticker_service")

네이버줄 = [
    {"itemCode": "005930", "disclosureId": 218716522, "title": "삼성전자(주) 타법인주식및출자증권취득결정",
     "datetime": "2026-12-09T07:55:37", "author": "KOSCOM"},
    {"itemCode": "005930", "disclosureId": 150959916, "title": "삼성전자(주) 기업설명회(IR) 개최(안내공시)",
     "datetime": "2026-11-02T08:01:00", "author": "KOSCOM"},
]


@pytest.mark.parametrize("온것, 보일것", [
    ("삼성전자(주) 타법인주식및출자증권취득결정", "타법인주식및출자증권취득결정"),
    ("삼성전자(주) 조회공시 요구(풍문 또는 보도)에 대한 답변(미확정)", "조회공시 요구(풍문 또는 보도)에 대한 답변(미확정)"),
    ("(주)에코프로비엠 (정정)신규시설투자등", "(정정)신규시설투자등"),
    ("㈜LG 기업설명회(IR) 개최", "기업설명회(IR) 개최"),
    ("주식회사 카카오 현금ㆍ현물배당결정", "현금ㆍ현물배당결정"),
    ("이리츠코크렙기업구조조정부동산투자회사 (주) 임시주주총회결과", "임시주주총회결과"),
    ("삼성 KODEX 200증권상장지수투자신탁(주식) ETF기타시장안내", "ETF기타시장안내"),
    ("신한 SOL AI반도체TOP2플러스증권상장지수투자신탁[주식] ETF 괴리율 초과 발생", "ETF 괴리율 초과 발생"),
    # 이름의 꼴을 모르면 손대지 않는다 · 떼면 남는 것이 없으면 그대로
    ("기타시장안내(주권매매거래정지)", "기타시장안내(주권매매거래정지)"),
    ("KB금융 자회사의 주요경영사항", "KB금융 자회사의 주요경영사항"),
    ("삼성전자(주)", "삼성전자(주)"),
    ("주식회사", "주식회사"),
])
def test_제목에서_회사_이름을_뗀다(온것, 보일것):
    assert N.이름떼기(온것) == 보일것


class Test보통주:
    @pytest.fixture(autouse=True)
    def 목록(self, monkeypatch):
        monkeypatch.setattr(T, "get_kr_db", lambda: [
            {"s": "005930.KS", "c": "005930", "n": "삼성전자"}, {"s": "005935.KS", "c": "005935", "n": "삼성전자우"},
            {"s": "000880.KS", "c": "000880", "n": "한화"}, {"s": "00088K.KS", "c": "00088K", "n": "한화3우B"},
            {"s": "500010.KS", "c": "500010", "n": "신한 인버스 구리"}, {"s": "500019.KS", "c": "500019", "n": "신한 우라늄"},
            {"s": "123455.KQ", "c": "123455", "n": "짝없는우"}])

    @pytest.mark.parametrize("코드, 보통", [
        ("005935", "005930"), ("00088K", "000880"),
        ("005930", None),                 # 제 자신이 보통주다
        ("500019", None),                 # 끝자리만 다른 남의 종목
        ("123455", None), ("999999", None), ("0193W0", None), ("5935", None),
    ])
    def test_우선주만_보통주로(self, 코드, 보통):
        assert N.보통주코드(코드) == 보통


class _가짜통로:
    """네이버라고 치는 것 — 답을 주거나, 예외를 던지거나, 늦게 준다"""
    def __init__(self):
        self.답, self.상태, self.늦게, self.물은것 = 네이버줄, 200, 0.0, []

    def get(self, 주소, params=None, headers=None, timeout=None):
        self.물은것.append(주소.split("/stock/")[1].split("/")[0])
        time.sleep(self.늦게)
        if isinstance(self.답, Exception):
            raise self.답
        본 = self
        return type("응답", (), {"status_code": 본.상태, "json": lambda _s: 본.답})()


@pytest.fixture
def 통로(monkeypatch):
    길 = _가짜통로()
    monkeypatch.setattr(N, "공용_동기", lambda *a, **k: 길)
    return 길


@pytest.fixture
def 저장소(monkeypatch):
    """DB — {코드: (목록, 몇 시간 전)}"""
    칸: dict = {}
    monkeypatch.setattr(D, "_db_get_disclosures",
                        lambda 코드, max_age_h: 칸[코드][0] if 코드 in 칸 and 칸[코드][1] <= max_age_h else None)
    monkeypatch.setattr(D, "_db_set_disclosures", lambda 코드, 목록: 칸.__setitem__(코드, (목록, 0)))
    monkeypatch.setattr(settings, "DART_API_KEY", "")
    monkeypatch.setattr(T, "get_kr_db", lambda: [
        {"s": "005930.KS", "c": "005930", "n": "삼성전자"}, {"s": "005935.KS", "c": "005935", "n": "삼성전자우"}])

    def 비우기():
        for 코드 in ("005930", "005935", "069500", "999999"):
            ck = D.dart_service.공시열쇠(코드)
            cache.delete(ck)
            F.잊기(ck)
    비우기()
    yield 칸
    비우기()


class Test네이버_목록:
    def test_화면이_쓰는_꼴로(self, 통로):
        assert N.목록("005930") == [
            {"title": "타법인주식및출자증권취득결정", "date": "20261209", "reporter": "",
             "url": "https://m.stock.naver.com/domestic/stock/005930/notice/218716522"},
            {"title": "기업설명회(IR) 개최(안내공시)", "date": "20261102", "reporter": "",
             "url": "https://m.stock.naver.com/domestic/stock/005930/notice/150959916"},
        ], "보낸 곳(KOSCOM)을 공시를 낸 회사로 적거나, 주소·날짜가 화면이 읽는 꼴이 아니다"

    def test_읽을_수_없는_줄은_건너뛴다(self, 통로):
        통로.답 = [None, "글", {"title": "번호가 없다"}, {"disclosureId": 1}, {"title": "a", "disclosureId": "../x"},
                 {"title": "S&amp;P 편입", "disclosureId": 7}]
        assert N.목록("005930") == [{"title": "S&P 편입", "date": "", "reporter": "",
                                     "url": "https://m.stock.naver.com/domestic/stock/005930/notice/7"}]

    def test_없는_것과_못_받은_것(self, 통로):
        통로.답 = []
        assert N.목록("005930") == []
        for 답, 상태 in ((네이버줄, 500), ({"error": "막힘"}, 200), (RuntimeError("시한"), 200)):
            통로.답, 통로.상태 = 답, 상태
            assert N.목록("005930") is None, f"못 받은 것을 '공시가 없다' 로 봤다: {답} {상태}"


class Test받는_차례:
    def test_키가_없으면_네이버에서_그리고_다시_안_묻는다(self, 통로, 저장소):
        첫 = D.dart_service.get_disclosures("005930")
        assert [x["title"] for x in 첫] == ["타법인주식및출자증권취득결정", "기업설명회(IR) 개최(안내공시)"]
        assert D.dart_service.get_disclosures("005930.KS") == 첫 and 통로.물은것 == ["005930"], "담아 두고 또 물었다"
        cache.delete(D.dart_service.공시열쇠("005930"))
        assert D.dart_service.get_disclosures("005930") == 첫 and 통로.물은것 == ["005930"], "DB 에 있는데 또 물었다"

    def test_공시가_정말_없는_종목도_담아_둔다(self, 통로, 저장소):
        통로.답 = []
        assert D.dart_service.get_disclosures("005930") == [] == D.dart_service.get_disclosures("005930")
        assert 통로.물은것 == ["005930"]

    def test_우선주는_보통주의_공시를(self, 통로, 저장소):
        assert len(D.dart_service.get_disclosures("005935")) == 2
        assert 통로.물은것 == ["005930"], "우선주 코드로 물으면 늘 비어 있다"

    def test_못_받으면_지난_목록_그것도_없으면_모른다(self, 통로, 저장소):
        통로.답 = RuntimeError("막힘")
        assert D.dart_service.get_disclosures("005930") is None
        저장소["005930"] = ([{"title": "지난 공시"}], 30)
        assert D.dart_service.get_disclosures("005930") == [{"title": "지난 공시"}]
        # 막혀 있는 동안 열 때마다 시한(8초)까지 기다리지 않는다. 그렇다고 새것처럼 30분을 두지도 않는다
        assert D.dart_service.get_disclosures("005930") == [{"title": "지난 공시"}] and len(통로.물은것) == 2
        assert 0 < cache._store[D.dart_service.공시열쇠("005930")][1] - time.time() <= 60

    def test_키가_있으면_DART_가_먼저(self, 통로, 저장소, monkeypatch):
        monkeypatch.setattr(settings, "DART_API_KEY", "열쇠")
        monkeypatch.setattr(D.DARTService, "get_corp_code", lambda self, 코드: "00126380")
        답 = {"status": "000", "list": [{"report_nm": "주요사항보고서", "rcept_dt": "20261201", "flr_nm": "삼성전자",
                                        "rcept_no": "20261201000001"}]}
        monkeypatch.setattr(D.DARTService, "_get", lambda self, 길, 값: 답)
        assert D.dart_service.get_disclosures("005930") == [{
            "title": "주요사항보고서", "date": "20261201", "reporter": "삼성전자",
            "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261201000001"}]
        assert 통로.물은것 == []

    @pytest.mark.parametrize("답", [{}, {"status": "020"}, {"status": "013"}])
    def test_DART_가_막히거나_비면_네이버로(self, 통로, 저장소, monkeypatch, 답):
        monkeypatch.setattr(settings, "DART_API_KEY", "열쇠")
        monkeypatch.setattr(D.DARTService, "get_corp_code", lambda self, 코드: "00126380")
        monkeypatch.setattr(D.DARTService, "_get", lambda self, 길, 값: 답)
        assert len(D.dart_service.get_disclosures("005930")) == 2

    def test_DART_가_없다고_했고_네이버는_막혔으면_없는_것이다(self, 통로, 저장소, monkeypatch):
        monkeypatch.setattr(settings, "DART_API_KEY", "열쇠")
        monkeypatch.setattr(D.DARTService, "get_corp_code", lambda self, 코드: "00126380")
        monkeypatch.setattr(D.DARTService, "_get", lambda self, 길, 값: {"status": "013"})
        통로.답 = RuntimeError("막힘")
        assert D.dart_service.get_disclosures("005930") == []


class Test라우트:
    길 = "/api/v1/stocks/KR/005930/disclosures"

    @pytest.fixture
    def client(self):
        return TestClient(app)

    def test_국내_종목의_공시가_나온다(self, client, 통로, 저장소):
        r = client.get(self.길)
        assert r.status_code == 200 and r.json()[0]["title"] == "타법인주식및출자증권취득결정"

    def test_정말_없으면_빈_목록(self, client, 통로, 저장소):
        통로.답 = []
        r = client.get(self.길)
        assert (r.status_code, r.json()) == (200, [])

    def test_못_받으면_없다고_하지_않는다(self, client, 통로, 저장소):
        통로.답 = RuntimeError("막힘")
        assert client.get(self.길).status_code == 503, "못 받았는데 '최근 공시가 없어요' 로 보인다"
        assert client.get(self.길).status_code == 503 and len(통로.물은것) == 1, "화면이 저절로 다시 묻는 것마다 나갔다"
        # 사람이 '다시 시도' 를 누를 때쯤엔 다시 받는다
        assert 0 < cache._store[f"{D.dart_service.공시열쇠('005930')}:miss"][1] - time.time() <= R.공시_못받음_초
        F.잊기(D.dart_service.공시열쇠("005930"))
        통로.답 = 네이버줄
        assert len(client.get(self.길).json()) == 2

    def test_해외_종목은_바깥에_안_묻는다(self, client, 통로, 저장소):
        assert client.get("/api/v1/stocks/US/AAPL/disclosures").json() == []
        assert client.get("/api/v1/stocks/ETF/SPY/disclosures").json() == [] and 통로.물은것 == []

    def test_목록에_없는_종목은_안_묻고_국내_ETF_는_묻는다(self, client, 통로, 저장소, monkeypatch):
        monkeypatch.setattr(T, "상장_확인", True)
        monkeypatch.setattr(T, "_kr_db", [{"s": f"{i:06d}.KS", "c": f"{i:06d}"} for i in range(1, 1201)])
        T._기호모음.clear()
        있던 = cache.get_stale("screen:kr_etf")
        cache.set("screen:kr_etf", {"069500": {}}, 60)
        try:
            assert client.get("/api/v1/stocks/KR/999999/disclosures").json() == [] and 통로.물은것 == []
            assert len(client.get("/api/v1/stocks/KR/069500/disclosures").json()) == 2
        finally:
            T._기호모음.clear()
            cache.delete("screen:kr_etf")
            if 있던:
                cache.set("screen:kr_etf", 있던, 60)

    def test_예산을_다_쓰면_지난_것_없으면_429(self, client, 통로, 저장소, monkeypatch):
        from app.core import external_budget as 외부예산
        monkeypatch.setattr(외부예산, "쓰기", lambda 요청, 이름: False)
        assert client.get(self.길).status_code == 429 and 통로.물은것 == []
        저장소["005930"] = ([{"title": "지난 공시"}], 30)
        assert client.get(self.길).json() == [{"title": "지난 공시"}]

    def test_담아_둔_것은_예산을_안_쓴다(self, client, 통로, 저장소, monkeypatch):
        from app.core import external_budget as 외부예산
        쓴것 = []
        monkeypatch.setattr(외부예산, "쓰기", lambda 요청, 이름: 쓴것.append(이름) or True)
        for _ in range(3):
            assert client.get(self.길).status_code == 200
        assert 쓴것 == ["disclosures"]

    def test_여럿이_함께_열어도_한_번만_받는다(self, 통로, 저장소):
        통로.늦게 = 0.3
        from httpx import ASGITransport, AsyncClient

        async def 함께():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as c:
                return await asyncio.gather(*(c.get(self.길) for _ in range(5)))
        답들 = asyncio.run(함께())
        assert [r.status_code for r in 답들] == [200] * 5 and all(len(r.json()) == 2 for r in 답들)
        assert 통로.물은것 == ["005930"], "같은 종목을 다섯 번 받았다"
