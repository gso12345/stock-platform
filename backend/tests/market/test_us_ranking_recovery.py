"""
사용자 보고(2026-10-09): "해외종목 순위도 나오도록해줘"

해외 순위 카드가 통째로 비어 있었다. 순위표를 채우는 두 경로(인기·S&P500
갱신, 전종목 훑기)가 야후 일괄 시세(v7/quote) 하나에만 기대는데, 그 길은
crumb(인증 토큰)가 있어야 해서 서버가 crumb 을 못 받으면 아무것도 안 왔다.
그리고 표는 메모리에만 있어 서버가 다시 뜨면 처음부터 다시 쌓아야 했다.
왜 비었는지 볼 곳도 없었다.

  · 일괄 시세가 빈손이면 spark(crumb 없이 되는 길)로 받는다
  · spark 는 시가총액을 안 주므로 알던 시가총액을 지킨다
  · 마지막으로 제대로 만든 순위를 DB 에 남기고, 다시 뜨면 그것부터 깐다
  · 관리자 화면 '해외 순위표' 줄에 몇 종목을 어느 길로 받았는지 남긴다
"""
import asyncio
import time
from datetime import date

import pytest

from app.core import health
from app.core.cache import cache
from app.services.market import price_fetcher as pf
from helpers import 한몸

rs = 한몸("app.services.market.ranking_service")

#: conftest 가 검사마다 '사진 남기기' 를 끈다 — 끄기 전의 진짜를 잡아 둔다
_진짜_사진_남기기 = rs._순위사진_남기기
_진짜_전종목_남기기 = rs._전종목_남기기
_진짜_시세받기 = pf.fetch_yf_quotes

T0 = 1_759_953_600        # 2025-10-08 16:00 뉴욕 무렵 — 지난 장
T1 = 1_760_040_000        # 그다음 장


# ── 가짜 야후 ────────────────────────────────────────────────
class _응답:
    def __init__(self, status: int, j=None):
        self.status_code = status
        self._j = j

    def json(self):
        if self._j is None:
            raise ValueError("JSON 아님")
        return self._j


class _가짜야후:
    """httpx.AsyncClient 자리에 놓는다. 답(판, 심볼들) → (상태, JSON)."""

    def __init__(self, 답):
        self.답 = 답
        self.물음: list = []

    def __call__(self, *a, **k):
        return self

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def get(self, url, params=None, **k):
        판 = "v8" if "/v8/" in url else "v7"
        심볼들 = [s for s in (params or {}).get("symbols", "").split(",") if s]
        self.물음.append((판, 심볼들))
        상태, j = self.답(판, 심볼들)
        return _응답(상태, j)


def _v7(값: dict, t: int = T1, 거래량: int = 1234) -> dict:
    return {"spark": {"result": [
        {"symbol": s, "response": [{"meta": {
            "symbol": s, "regularMarketPrice": p, "chartPreviousClose": p - 2,
            "regularMarketTime": t, "regularMarketVolume": 거래량,
            "longName": f"{s} Inc.", "currency": "USD"}}]}
        for s, p in 값.items()], "error": None}}


def _v8(값: dict, t: int = T1) -> dict:
    return {s: {"symbol": s, "timestamp": [t - 60, t], "close": [p - 1, p],
                "chartPreviousClose": p - 2, "previousClose": None, "dataGranularity": 300}
            for s, p in 값.items()}


def _일괄시세_막기(monkeypatch):
    monkeypatch.setattr(pf, "_fetch_yf_quotes_authed_sync", lambda syms: None)

    async def 없음(syms):
        return None
    monkeypatch.setattr(pf, "_fetch_yf_quotes_raw", 없음)


# ── spark 읽기 ───────────────────────────────────────────────
class Test_spark_를_읽는다:
    def test_v7_모양(self):
        q = pf._parse_yf_spark(_v7({"AAPL": 230.0}))["AAPL"]
        assert q["price"] == 230.0 and q["prev_close"] == 228.0
        assert q["change"] == pytest.approx(2.0)
        assert q["change_rate"] == pytest.approx(2 / 228 * 100, abs=1e-3)
        assert q["regular_time"] == T1 and q["volume"] == 1234
        assert q["name"] == "AAPL Inc." and q["currency"] == "USD"

    def test_시가총액은_싣지_않는다(self):
        """0 으로 실으면 다른 데서 알던 시가총액을 덮는다"""
        for j in (_v7({"AAPL": 230.0}), _v8({"AAPL": 230.0})):
            assert "market_cap" not in pf._parse_yf_spark(j)["AAPL"]

    def test_v7_에_현재가가_없으면_마지막_종가(self):
        j = {"spark": {"result": [{"symbol": "MSFT", "response": [{
            "meta": {"symbol": "MSFT", "chartPreviousClose": 400.0, "regularMarketTime": T1},
            "indicators": {"quote": [{"close": [405.0, None, 410.0, None]}]}}]}]}}
        q = pf._parse_yf_spark(j)["MSFT"]
        assert q["price"] == 410.0 and q["change"] == pytest.approx(10.0)

    def test_v8_모양(self):
        q = pf._parse_yf_spark(_v8({"NVDA": 190.0}))["NVDA"]
        assert q["price"] == 190.0 and q["prev_close"] == 188.0
        assert q["regular_time"] == T1
        assert "volume" not in q, "모르는 거래량을 0 으로 실으면 거래량 순위에 0 이 앉는다"

    def test_값이_없는_줄과_엉뚱한_응답은_건너뛴다(self):
        j = {"spark": {"result": [
            {"symbol": "XXXX", "response": None},
            "엉뚱한 줄",
            {"symbol": "AAPL", "response": [{"meta": {"symbol": "AAPL", "regularMarketPrice": 1.0}}]},
        ]}}
        assert list(pf._parse_yf_spark(j)) == ["AAPL"]
        assert pf._parse_yf_spark(None) == {} and pf._parse_yf_spark([1, 2]) == {}
        assert pf._parse_yf_spark({"finance": {"result": None, "error": {"code": "x"}}}) == {}


# ── 야후 시세를 받는 차례 ────────────────────────────────────
class Test일괄시세가_빈손이면_spark:
    def test_일괄시세가_되면_spark_는_안_묻는다(self, monkeypatch):
        monkeypatch.setattr(pf, "_fetch_yf_quotes_authed_sync",
                            lambda syms: [{"symbol": "AAPL", "regularMarketPrice": 230.0,
                                           "marketCap": 3 * 10**12}])
        가짜 = _가짜야후(lambda 판, 심볼들: (200, _v7({"AAPL": 1.0})))
        monkeypatch.setattr(pf.httpx, "AsyncClient", 가짜)
        out = asyncio.run(pf.fetch_yf_quotes(["AAPL"]))
        assert out["AAPL"]["market_cap"] == 3 * 10**12
        assert 가짜.물음 == [] and pf.마지막_야후경로 == "인증 배치"

    def test_일괄시세가_막히면_spark_로_받는다(self, monkeypatch):
        _일괄시세_막기(monkeypatch)
        monkeypatch.setattr(pf.httpx, "AsyncClient",
                            _가짜야후(lambda 판, 심볼들: (200, _v7({s: 100.0 for s in 심볼들}))))
        out = asyncio.run(pf.fetch_yf_quotes(["AAPL", "MSFT"]))
        assert set(out) == {"AAPL", "MSFT"} and out["AAPL"]["price"] == 100.0
        assert pf.마지막_야후경로 == "spark(v7)"

    def test_다_막히면_없음으로_남긴다(self, monkeypatch):
        _일괄시세_막기(monkeypatch)
        monkeypatch.setattr(pf.httpx, "AsyncClient", _가짜야후(lambda 판, 심볼들: (429, None)))
        assert asyncio.run(pf.fetch_yf_quotes(["AAPL"])) == {}
        assert pf.마지막_야후경로 == "없음"


class Test막힌_길은_한동안_쉰다:
    def test_인증_배치가_오류면_한동안_건너뛴다(self, monkeypatch):
        """막힌 길을 묶음마다 다시 두드리면 묶음 시한(25초)을 거기서 다 써
        spark 까지 못 간다"""
        불림: list = []

        def 인증(syms):
            불림.append(1)
            raise RuntimeError("429")
        monkeypatch.setattr(pf, "_fetch_yf_quotes_authed_sync", 인증)

        async def 없음(syms):
            return None
        monkeypatch.setattr(pf, "_fetch_yf_quotes_raw", 없음)
        monkeypatch.setattr(pf, "_fetch_yf_spark", lambda syms: asyncio.sleep(0, {}))
        asyncio.run(pf.fetch_yf_quotes(["AAPL"]))
        asyncio.run(pf.fetch_yf_quotes(["AAPL"]))
        assert len(불림) == 1, "쉬어야 할 길을 또 두드렸다"
        # 쉬는 시간이 지나면 다시 묻는다
        monkeypatch.setattr(pf, "_인증_막힌때", pf._인증_막힌때 - pf.YF_AUTH_REST_SEC - 1)
        asyncio.run(pf.fetch_yf_quotes(["AAPL"]))
        assert len(불림) == 2

    def test_없는_종목이라_빈_것은_막힌_게_아니다(self, monkeypatch):
        불림: list = []
        monkeypatch.setattr(pf, "_fetch_yf_quotes_authed_sync",
                            lambda syms: 불림.append(1) or [])
        monkeypatch.setattr(pf, "_fetch_yf_quotes_raw", lambda syms: asyncio.sleep(0, None))
        monkeypatch.setattr(pf, "_fetch_yf_spark", lambda syms: asyncio.sleep(0, {}))
        asyncio.run(pf.fetch_yf_quotes(["ZZZZ"]))
        asyncio.run(pf.fetch_yf_quotes(["AAPL"]))
        assert len(불림) == 2

    def test_spark_가_막히면_한동안_안_묻는다(self, monkeypatch):
        가짜 = _가짜야후(lambda 판, 심볼들: (429, None))
        monkeypatch.setattr(pf.httpx, "AsyncClient", 가짜)
        assert asyncio.run(pf._fetch_yf_spark(["AAPL"])) == {}
        n = len(가짜.물음)
        assert n == 2, "v7 이 막히면 v8 을 한 번 찔러 본다"
        assert asyncio.run(pf._fetch_yf_spark(["AAPL"] * 30)) == {}
        assert len(가짜.물음) == n, "쉬는 동안 또 물었다"

    def test_여러_종목을_물었는데_하나도_안_오면_쉰다(self, monkeypatch):
        가짜 = _가짜야후(lambda 판, 심볼들: (200, {"spark": {"result": []}}))
        monkeypatch.setattr(pf.httpx, "AsyncClient", 가짜)
        asyncio.run(pf._fetch_yf_spark([f"S{i}" for i in range(40)]))
        assert len(가짜.물음) == 2, "첫 묶음이 빈손인데 나머지 묶음까지 물었다"
        asyncio.run(pf._fetch_yf_spark(["AAPL"]))
        assert len(가짜.물음) == 2

    def test_없는_종목_하나로는_쉬지_않는다(self, monkeypatch):
        """사람이 없는 종목을 찾아본 것 하나로 spark 가 10분씩 꺼지면 안 된다"""
        가짜 = _가짜야후(lambda 판, 심볼들: (404, None) if 심볼들 == ["ZZZZ"]
                         else (200, _v7({s: 1.0 for s in 심볼들})))
        monkeypatch.setattr(pf.httpx, "AsyncClient", 가짜)
        assert asyncio.run(pf._fetch_yf_spark(["ZZZZ"])) == {}
        assert asyncio.run(pf._fetch_yf_spark(["AAPL"]))["AAPL"]["price"] == 1.0


class Test_spark_묶음과_주소:
    def test_묶음으로_나눠_묻는다(self, monkeypatch):
        가짜 = _가짜야후(lambda 판, 심볼들: (200, _v7({s: 1.0 for s in 심볼들})))
        monkeypatch.setattr(pf.httpx, "AsyncClient", 가짜)
        심볼 = [f"S{i}" for i in range(45)]
        out = asyncio.run(pf._fetch_yf_spark(심볼))
        assert len(out) == 45
        assert [len(s) for _, s in 가짜.물음] == [pf.SPARK_BATCH, pf.SPARK_BATCH, 45 - 2 * pf.SPARK_BATCH]

    def test_v7_이_안_되면_v8_로_가고_기억한다(self, monkeypatch):
        가짜 = _가짜야후(lambda 판, 심볼들: (404, None) if 판 == "v7"
                         else (200, _v8({s: 5.0 for s in 심볼들})))
        monkeypatch.setattr(pf.httpx, "AsyncClient", 가짜)
        out = asyncio.run(pf._fetch_yf_spark([f"S{i}" for i in range(30)]))
        assert len(out) == 30
        assert [판 for 판, _ in 가짜.물음] == ["v7", "v8", "v8"], "된 쪽을 나머지 묶음에 안 썼다"
        asyncio.run(pf._fetch_yf_spark(["AAPL"]))
        assert 가짜.물음[-1][0] == "v8", "된 쪽을 기억하지 않는다"


# ── 시가총액을 지킨다 ───────────────────────────────────────
class Test알던_시가총액을_지킨다:
    def test_새_시세에_시가총액이_없으면_알던_것을_남긴다(self):
        cache.set("price:ZZTEST", {"symbol": "ZZTEST", "price": 10.0, "market_cap": 777}, 60)
        rs._시세_담기("ZZTEST", {"symbol": "ZZTEST", "price": 11.0}, 60)
        q = cache.get("price:ZZTEST")
        assert q["price"] == 11.0 and q["market_cap"] == 777
        rs._시세_담기("ZZTEST", {"symbol": "ZZTEST", "price": 12.0, "market_cap": 999}, 60)
        assert cache.get("price:ZZTEST")["market_cap"] == 999, "새 값이 이겨야 한다"
        cache.delete("price:ZZTEST")

    def test_인기_SP500_갱신도_지킨다(self, monkeypatch):
        from app.services import scheduler as S
        from app.core.config import settings
        monkeypatch.setattr(settings, "FINNHUB_API_KEY", "", raising=False)
        cache.set("price:AAPL", {"symbol": "AAPL", "price": 200.0, "market_cap": 3 * 10**12}, 60)

        async def spark뿐(심볼들):         # 시가총액 없이 온다
            return {s: {"symbol": s, "name": s, "price": 210.0, "change_rate": 1.0}
                    for s in 심볼들}
        monkeypatch.setattr(S, "fetch_yf_quotes", spark뿐)

        async def 안기다림(*a, **k):
            return None
        monkeypatch.setattr(S.asyncio, "sleep", 안기다림)
        asyncio.run(S.refresh_us_stocks())
        q = cache.get("price:AAPL")
        assert q["price"] == 210.0 and q["market_cap"] == 3 * 10**12


# ── 관리자 화면에 남긴다 ─────────────────────────────────────
def _해외순위표줄() -> dict:
    return {x["name"]: x for x in health.snapshot()}.get("해외 순위표") or {}


class Test관리자_화면에_남긴다:
    def test_받으면_몇_종목을_어느_길로(self):
        health.reset()
        rs._순위표_상태_남기기(1500, 1500, 6884, {"인증 배치": 10, "spark(v7)": 5})
        줄 = _해외순위표줄()
        assert 줄["streak"] == 0
        assert "순위표 6,884종목" in 줄["detail"] and "1500/1500종목" in 줄["detail"]
        assert "인증 배치 10묶음" in 줄["detail"] and "spark(v7) 5묶음" in 줄["detail"]

    def test_못_받으면_실패로(self):
        health.reset()
        rs._순위표_상태_남기기(0, 1500, 0)
        줄 = _해외순위표줄()
        assert 줄["streak"] == 1 and "0/1500종목" in 줄["last_error"]

    def test_훑기가_끝나면_남긴다(self, monkeypatch):
        health.reset()
        monkeypatch.setattr(pf, "마지막_야후경로", pf.마지막_야후경로)
        monkeypatch.setattr(rs, "us_universe", lambda: ["AAPL", "MSFT"])
        monkeypatch.setattr(rs.memory, "has_headroom", lambda *a, **k: True)
        monkeypatch.setattr(rs, "_us_cursor", 0)

        async def 받기(심볼들):
            pf.마지막_야후경로 = "spark(v8)"
            return {s: {"symbol": s, "price": 1.0} for s in 심볼들}
        monkeypatch.setattr(pf, "fetch_yf_quotes", 받기)
        asyncio.run(rs.refresh_us_rows())
        assert "spark(v8) 1묶음" in _해외순위표줄()["detail"]

    def test_메모리가_모자라_건너뛰면_그것도_남긴다(self, monkeypatch):
        """여유가 늘 모자라면 해외 순위가 영영 안 서는데, 로그에만 남았다"""
        from app.services import scheduler as S
        health.reset()
        불림: list = []

        async def 훑기(*a, **k):
            불림.append(1)
            return 0
        monkeypatch.setattr(rs, "refresh_us_rows", 훑기)
        monkeypatch.setattr(S.memory, "has_headroom", lambda *a, **k: False)
        asyncio.run(S._미국순위표_돌리기())
        assert not 불림
        assert "메모리 여유가 없어 건너뜀" in _해외순위표줄()["last_error"]
        monkeypatch.setattr(S.memory, "has_headroom", lambda *a, **k: True)
        asyncio.run(S._미국순위표_돌리기())
        assert 불림 == [1]


# ── 거래량을 모르는 줄 ───────────────────────────────────────
class Test거래량을_모르면_거래_순위에서_뺀다:
    def test_거래량_0_은_모르는_것이다(self):
        줄들 = ([{"symbol": f"K{i}", "price": 10.0, "volume": 100 + i, "amount": 1000.0 + i,
                 "regular_time": T1} for i in range(rs.US_SESSION_MIN_ROWS)]
              + [{"symbol": "Z", "price": 10.0, "volume": 0, "amount": 0, "regular_time": T1}])
        for 분류 in ("거래량", "거래대금"):
            assert "Z" not in [r["symbol"] for r in rs._sort_us(줄들, 분류)], 분류


# ── 마지막 순위를 DB 에 남긴다 ───────────────────────────────
@pytest.fixture
def 사진DB(tmp_path, monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app.db import database
    from app.models.stock import RankingSnapshot
    엔진 = create_engine(f"sqlite:///{tmp_path}/사진.db")
    RankingSnapshot.__table__.create(엔진)
    monkeypatch.setattr(database, "SessionLocal", sessionmaker(bind=엔진))
    monkeypatch.setattr(rs, "_사진_불러옴", False)
    monkeypatch.setattr(rs, "_사진_남긴때", 0.0)
    monkeypatch.setattr(rs, "_순위사진_남기기", _진짜_사진_남기기)
    # 다른 검사가 캐시에 남긴 시세로 표가 서지 않게 대상을 좁힌다
    monkeypatch.setattr(rs, "us_universe", lambda: ["NVDA", "AAPL", "MSFT", "TSLA"])
    _다시_뜬_서버(monkeypatch)
    yield 엔진
    _다시_뜬_서버(monkeypatch)
    엔진.dispose()


def _다시_뜬_서버(monkeypatch) -> None:
    """서버가 새로 뜬 것과 같게 — 메모리에 든 순위·시세를 비운다(DB 는 그대로)."""
    cache.delete(rs.US_ROWS_CK)
    for c in rs.ALLOWED_CATEGORIES:
        cache.delete(f"rank:us:{c}")
    for s in ("NVDA", "AAPL", "MSFT", "TSLA"):
        cache.delete(f"price:{s}")
    monkeypatch.setattr(rs, "_사진_불러옴", False)


def _줄(sym, price, cap, rank, t=T0, **더):
    return {"symbol": sym, "name": f"{sym} Inc.", "price": price, "change": 1.0,
            "change_rate": 1.0, "volume": 1000, "amount": price * 1000,
            "market_cap": cap, "regular_time": t, "rank": rank, "as_of": t, **더}


def _지난순위() -> dict:
    return {
        "시가총액": [_줄("NVDA", 180.0, 4_400 * 10**9, 1), _줄("AAPL", 230.0, 3_500 * 10**9, 2),
                  _줄("MSFT", 450.0, 3_400 * 10**9, 3)],
        "상승률": [_줄("TSLA", 300.0, 900 * 10**9, 1)],
    }


def _읽기(엔진) -> dict:
    from sqlalchemy.orm import Session
    from app.models.stock import RankingSnapshot
    with Session(엔진) as db:
        줄 = db.get(RankingSnapshot, "US")
        return dict(줄.data) if 줄 else {}


class Test마지막_순위를_남긴다:
    def test_다시_뜨면_남긴_순위를_곧바로_보여_준다(self, 사진DB):
        rs._순위사진_쓰기("US", _지난순위())
        순위 = rs.get_us_rankings("시가총액")
        assert [r["symbol"] for r in 순위] == ["NVDA", "AAPL", "MSFT"]
        assert 순위[0]["as_of"] == T0, "언제 값인지가 빠졌다"

    def test_표도_그_종목들로_채운다(self, 사진DB):
        rs._순위사진_쓰기("US", _지난순위())
        assert rs.해외순위_사진_불러오기()
        표 = {r["symbol"]: r for r in cache.get(rs.US_ROWS_CK)}
        assert set(표) == {"NVDA", "AAPL", "MSFT", "TSLA"}
        assert 표["NVDA"]["market_cap"] == 4_400 * 10**9
        assert "rank" not in 표["NVDA"] and "as_of" not in 표["NVDA"]

    def test_한_번만_읽는다(self, 사진DB):
        rs._순위사진_쓰기("US", _지난순위())
        assert rs.해외순위_사진_불러오기() is True
        assert rs.해외순위_사진_불러오기() is False

    def test_새로_만든_순위를_덮지_않는다(self, 사진DB):
        rs._순위사진_쓰기("US", _지난순위())
        cache.set("rank:us:시가총액", [_줄("NEW", 1.0, 1, 1)], 300)
        rs.해외순위_사진_불러오기()
        assert cache.get("rank:us:시가총액")[0]["symbol"] == "NEW"

    def test_재시작_뒤_야후_일괄시세가_막혀도_시가총액_순위가_선다(self, 사진DB, monkeypatch):
        """이번 일의 한가운데 — 새 서버 + crumb 없음(spark 만 됨, 시가총액 없음)"""
        rs._순위사진_쓰기("US", _지난순위())
        _일괄시세_막기(monkeypatch)
        새값 = {"NVDA": 190.0, "AAPL": 220.0, "MSFT": 460.0}
        monkeypatch.setattr(pf.httpx, "AsyncClient", _가짜야후(
            lambda 판, 심볼들: (200, _v7({s: 새값[s] for s in 심볼들 if s in 새값}))))
        monkeypatch.setattr(rs, "us_universe", lambda: list(새값))
        monkeypatch.setattr(rs.memory, "has_headroom", lambda *a, **k: True)
        monkeypatch.setattr(rs, "_us_cursor", 0)
        health.reset()
        asyncio.run(rs.refresh_us_rows())

        순위 = rs.get_us_rankings("시가총액")
        # TSLA 는 남긴 상승률 순위에서 온 줄이다 — 시가총액을 알아서 함께 선다
        assert [r["symbol"] for r in 순위] == ["NVDA", "AAPL", "MSFT", "TSLA"]
        assert 순위[0]["price"] == 190.0, "새로 받은 가격이 아니다"
        assert 순위[0]["market_cap"] == 4_400 * 10**9, "알던 시가총액을 잃었다"
        assert 순위[0]["as_of"] == T1
        assert "spark(v7)" in _해외순위표줄()["detail"]

    def test_장중_재시작이면_인기_SP500_갱신도_남긴_순위부터_깐다(self, 사진DB, monkeypatch):
        """장중에 다시 뜨면 시작 갱신은 인기·S&P500 쪽이다(refresh_us_stocks).
        그쪽도 표를 쌓기 전에 남긴 순위를 깔아야 시가총액이 지켜진다"""
        from app.services import scheduler as S
        from app.core.config import settings
        rs._순위사진_쓰기("US", _지난순위())
        새값 = {"NVDA": 190.0, "AAPL": 220.0, "MSFT": 460.0,
               **{f"ZF{i}": 1.0 for i in range(rs.US_MIN_ROWS)}}
        monkeypatch.setattr(rs, "us_universe", lambda: list(새값))
        monkeypatch.setattr(S, "POPULAR_US", list(새값))
        monkeypatch.setattr("app.services.market.yf_service.symbols.SP500_SYMBOLS", [])
        monkeypatch.setattr(settings, "FINNHUB_API_KEY", "", raising=False)

        async def spark뿐(심볼들):         # 시가총액 없이 온다
            return {s: {"symbol": s, "name": s, "price": 새값[s], "change_rate": 1.0,
                        "regular_time": T1} for s in 심볼들 if s in 새값}
        monkeypatch.setattr(S, "fetch_yf_quotes", spark뿐)

        async def 안기다림(*a, **k):
            return None
        monkeypatch.setattr(S.asyncio, "sleep", 안기다림)
        try:
            asyncio.run(S.refresh_us_stocks())
            순위 = rs.get_us_rankings("시가총액")
            assert 순위[0]["symbol"] == "NVDA" and 순위[0]["price"] == 190.0
            assert 순위[0]["market_cap"] == 4_400 * 10**9
        finally:
            for s in 새값:
                cache.delete(f"price:{s}")

    def test_못_만든_분류는_남긴_것을_지우지_않는다(self, 사진DB):
        """spark 로만 받는 동안은 시가총액 순위가 안 선다 — 그걸로 덮으면
        남겨 둔 시가총액 순위가 사라진다"""
        rs._순위사진_쓰기("US", _지난순위())
        rs._순위사진_쓰기("US", {"시가총액": [], "상승률": [_줄("AAPL", 1.0, 1, 1)]})
        남은 = _읽기(사진DB)
        assert [r["symbol"] for r in 남은["시가총액"]] == ["NVDA", "AAPL", "MSFT"]
        assert 남은["상승률"][0]["symbol"] == "AAPL"

    def test_NaN_은_비운다(self, 사진DB):
        """Postgres JSON 은 NaN 을 못 받는다 — 한 줄 때문에 통째로 못 남긴다"""
        rs._순위사진_쓰기("US", {"상승률": [_줄("AAPL", 1.0, 1, 1, change_rate=float("nan"))]})
        assert _읽기(사진DB)["상승률"][0]["change_rate"] is None


class Test언제_남기나:
    def _기다려(self, 받음: list, n: int) -> None:
        import time
        끝 = time.time() + 3
        while len(받음) < n and time.time() < 끝:
            time.sleep(0.01)

    def test_읽기_전에는_안_쓰고_읽은_뒤에는_간격을_둔다(self, 사진DB, monkeypatch):
        받음: list = []
        monkeypatch.setattr(rs, "_순위사진_쓰기", lambda 시장, 모두: 받음.append(시장))
        rs._순위사진_남기기({"시가총액": [1]})
        self._기다려(받음, 1)
        assert 받음 == [], "DB 에 있던 것을 읽기도 전에 덮었다"
        rs.해외순위_사진_불러오기()
        rs._순위사진_남기기({"시가총액": [1]})
        self._기다려(받음, 1)
        rs._순위사진_남기기({"시가총액": [1]})          # 바로 또 — 간격 안
        self._기다려(받음, 2)
        assert 받음 == ["US"]

    def test_얇은_표로_만든_순위는_안_남긴다(self, monkeypatch):
        받음: list = []
        monkeypatch.setattr(rs, "_순위사진_남기기", lambda 모두: 받음.append(len(모두)))
        얇은표 = [{"symbol": f"S{i}", "price": 1.0, "market_cap": i + 1, "volume": 1, "amount": 1.0}
                for i in range(rs.US_SNAPSHOT_MIN_ROWS - 1)]
        rs._미국순위_모두_담기(얇은표)
        assert 받음 == []
        rs._미국순위_모두_담기(얇은표 + [{"symbol": "X", "price": 1.0, "market_cap": 1}])
        assert len(받음) == 1


# ── 전종목 — 나스닥 종목 목록 ─────────────────────────────────
# 사용자: "해외순위표 전종목을 기준으로 해야지" — 관리자 화면에 '279/300종목 · 표 352줄'
# 로 찍혀 있었다. 서버가 뜨면 300종목만 훑고 나머지는 30분마다 1,500개씩이라 전종목이
# 차기까지 두 시간이 넘었다. 나스닥 종목 목록 한 번으로 전종목을 표에 넣고, 같은 응답의
# 주식 수로 spark(시가총액 없음) 가격의 시가총액을 낸다.
def _나스닥(n=600, 더: "dict | None" = None, 모양="rows") -> dict:
    줄들 = [{"symbol": f"S{i}", "name": f"S{i} Inc. Common Stock", "lastsale": f"${10 + i % 50}.00",
             "netchange": "0.50", "pctchange": f"{(i % 21) - 10:.3f}%", "volume": f"{1000 + i}",
             "marketCap": f"{(10 + i % 50) * 1_000_000 * (i + 1):,}.00"} for i in range(n)]
    for sym, (가격, 시총) in (더 or {}).items():
        줄들.append({"symbol": sym, "name": f"{sym} Corp. Common Stock", "lastsale": f"${가격:,.2f}",
                     "netchange": "1.00", "pctchange": "1.000%", "volume": "5000000",
                     "marketCap": f"{시총:,.2f}"})
    return {"data": {"rows": 줄들}} if 모양 == "rows" else {"data": {"table": {"rows": 줄들}}}


class _나스닥응답:
    def __init__(self, status=200, j=None):
        self.status_code, self._j = status, j

    def json(self):
        return self._j


#: spark 값(T1)보다 한 장 앞 — 장중에 받은 나스닥 목록은 '마지막으로 끝난 장' 으로 넣는다
지난장 = (date(2025, 10, 8), T0)


class Test나스닥_목록:
    def test_두_모양을_다_읽고_야후_꼴_심볼로(self):
        for 모양 in ("rows", "table"):
            j = _나스닥(3, {"BRK/B": (480.0, 1_040_000_000_000), "NVDA": (180.0, 4_400_000_000_000)}, 모양)
            j["data"].get("rows", j["data"].get("table", {}).get("rows")).append(
                {"symbol": "XNA", "lastsale": "NA", "marketCap": "NA"})
            줄 = {r["symbol"]: r for r in rs.나스닥_목록_읽기(j)}
            assert "BRK-B" in 줄 and "BRK/B" not in 줄
            assert "XNA" not in 줄, "가격을 모르는 줄을 담았다"
            assert (줄["NVDA"]["price"], 줄["NVDA"]["market_cap"]) == (180.0, 4_400_000_000_000)
        assert rs.나스닥_목록_읽기(None) == [] and rs.나스닥_목록_읽기([1]) == []

    def test_등락률_거래량_거래대금(self):
        줄 = {r["symbol"]: r for r in rs.나스닥_목록_읽기(_나스닥(1, {"AAPL": (227.52, 3.4e12)}))}["AAPL"]
        assert 줄["change_rate"] == 1.0 and 줄["volume"] == 5_000_000
        assert 줄["amount"] == pytest.approx(227.52 * 5_000_000) and 줄["market_cap"] == 3.4e12

    @pytest.mark.parametrize("원래,다듬은", [
        ("Apple Inc. Common Stock", "Apple Inc."),
        ("Alphabet Inc. Class A Common Stock", "Alphabet Inc."),
        ("Taiwan Semiconductor Manufacturing Company Ltd. American Depositary Shares", "Taiwan Semiconductor Manufacturing Company Ltd."),
        ("Spotify Technology S.A. Ordinary Shares", "Spotify Technology S.A."),
    ])
    def test_이름_꼬리를_뗀다(self, 원래, 다듬은):
        j = {"data": {"rows": [{"symbol": "X", "name": 원래, "lastsale": "$1.00", "marketCap": "1"}]}}
        assert rs.나스닥_목록_읽기(j)[0]["name"] == 다듬은

    def test_시총이_없으면_주식수_곱하기_가격(self, monkeypatch):
        # 둘 다 주식 수를 안다 — 받은 시가총액이 있으면 그것을 써야 한다
        monkeypatch.setattr(rs, "_주식수", {"NVDA": 24_000_000_000, "AAPL": 15_000_000_000})
        monkeypatch.setattr(rs, "us_universe", lambda: ["NVDA", "AAPL"])
        cache.set("price:NVDA", {"symbol": "NVDA", "price": 190.0}, 60)
        cache.set("price:AAPL", {"symbol": "AAPL", "price": 230.0, "market_cap": 3_400_000_000_000}, 60)
        try:
            줄 = {r["symbol"]: r for r in rs._us_rows_from_cache()}
            assert 줄["NVDA"]["market_cap"] == pytest.approx(24e9 * 190.0)
            assert 줄["AAPL"]["market_cap"] == 3_400_000_000_000, "받은 시가총액을 덮었다"
        finally:
            cache.delete("price:NVDA")
            cache.delete("price:AAPL")


class Test마친장:
    @pytest.mark.parametrize("utc,날", [
        ((2026, 10, 8, 19, 0), date(2026, 10, 7)),     # 목 15:00 ET — 아직 장중 → 수요일
        ((2026, 10, 8, 20, 10), date(2026, 10, 7)),    # 목 16:10 ET — 마감 여유 30분 전
        ((2026, 10, 8, 20, 40), date(2026, 10, 8)),    # 목 16:40 ET — 목요일 장이 끝났다
        ((2026, 10, 10, 15, 0), date(2026, 10, 9)),    # 토 → 금
        ((2026, 10, 12, 14, 0), date(2026, 10, 9)),    # 월 10:00 ET → 금
    ])
    def test_마지막으로_끝난_장(self, utc, 날):
        from datetime import datetime, timezone
        그날, 마감 = rs.마친장(datetime(*utc, tzinfo=timezone.utc))
        assert 그날 == 날
        assert datetime.fromtimestamp(마감, timezone.utc).hour == 20, "마감은 그날 16:00 ET(서머타임 UTC 20시)"


@pytest.fixture
def 나스닥새로(사진DB, monkeypatch):
    """프로세스가 막 떴다 — 나스닥 목록을 아직 안 받았고 주식 수도 안 읽었다."""
    for k, v in (("_주식수", {}), ("_주식수_불러옴", False), ("_나스닥_장", None),
                 ("_나스닥_줄수", 0), ("_나스닥_시도때", 0.0), ("_한바퀴", False)):
        monkeypatch.setattr(rs, k, v)
    monkeypatch.setattr(rs.memory, "has_headroom", lambda *a, **k: True)
    health.reset()
    return 사진DB


def _전종목줄() -> dict:
    return {x["name"]: x for x in health.snapshot()}.get("해외 전종목(나스닥)") or {}


class Test나스닥_챙기기:
    def test_한_번에_전종목을_표에_넣는다(self, 나스닥새로, monkeypatch):
        monkeypatch.setattr(rs.httpx, "get", lambda url, **k: _나스닥응답(200, _나스닥()))
        assert not rs.전종목_채움()
        assert rs.나스닥_챙기기() == 600
        assert len(cache.get(rs.US_ROWS_CK)) == 600
        assert rs.전종목_채움()
        assert "600종목" in _전종목줄()["detail"]

    def test_같은_장이면_다시_안_받고_장이_끝나면_받는다(self, 나스닥새로, monkeypatch):
        물음: list = []
        monkeypatch.setattr(rs.httpx, "get", lambda url, **k: 물음.append(url) or _나스닥응답(200, _나스닥()))
        monkeypatch.setattr(rs, "마친장", lambda *a: 지난장)
        rs.나스닥_챙기기()
        rs.나스닥_챙기기()
        assert len(물음) == 1, "같은 장인데 또 받았다"
        monkeypatch.setattr(rs, "마친장", lambda *a: (date(2025, 10, 9), T1))
        rs.나스닥_챙기기()
        assert len(물음) == 2, "장이 하나 끝났는데 안 받았다"

    def test_업종_산업_국가는_따로_남기고_몇_곳에만_붙어_왔으면_있던_것을_지킨다(self, 나스닥새로, monkeypatch):
        """스크리닝의 섹터·산업·국가(나스닥 분류). 몇 곳에만 붙어 왔으면 응답 모양이 바뀐 것이다"""
        j = _나스닥()
        for z in j["data"]["rows"]:
            z.update(sector="Technology", industry="Semiconductors", country="United States")
        monkeypatch.setattr(rs.httpx, "get", lambda url, **k: _나스닥응답(200, j))
        monkeypatch.setattr(rs, "_나스닥_분류", {})
        rs.나스닥_챙기기()
        assert len(rs.나스닥_분류()) == 600 and rs.나스닥_분류()["S1"] == ("Technology", "Semiconductors", "United States")
        assert rs._분류_db()["S1"] == ("Technology", "Semiconductors", "United States"), "DB 에도 남긴다"
        j2 = _나스닥()
        for z in j2["data"]["rows"][:10]:
            z.update(sector="Energy", industry="Oil", country="United States")
        monkeypatch.setattr(rs.httpx, "get", lambda url, **k: _나스닥응답(200, j2))
        monkeypatch.setattr(rs, "마친장", lambda *a: (date(2025, 10, 9), T1))
        rs.나스닥_챙기기()
        assert len(rs.나스닥_분류()) == 600 and rs.나스닥_분류()["S1"][0] == "Technology"

    def test_상장한_해도_받아_곧바로_쓴다(self, 나스닥새로, monkeypatch):
        """서버가 뜨자마자 누가 물어 빈 것을 읽어 둔 뒤에 받아도, 받은 것을 곧바로 쓴다(다시 뜰 때까지 비지 않게)"""
        j = _나스닥()
        for z in j["data"]["rows"]:
            z.update(sector="Technology", industry="Semiconductors", country="United States", ipoyear="2026")
        monkeypatch.setattr(rs, "_나스닥_분류", {})
        monkeypatch.setattr(rs, "_나스닥_상장해", {})
        monkeypatch.setattr(rs, "_나스닥_상장해_읽음", False)
        assert rs.나스닥_상장해() == {}
        monkeypatch.setattr(rs.httpx, "get", lambda url, **k: _나스닥응답(200, j))
        rs.나스닥_챙기기()
        assert len(rs.나스닥_상장해()) == 600 and rs.나스닥_상장해()["S1"] == 2026
        assert rs._분류_db(칸="ipo_years")["S1"] == 2026, "DB 에도 남긴다"

    def test_다시_뜨면_DB_의_주식수부터(self, 나스닥새로, monkeypatch):
        monkeypatch.setattr(rs.httpx, "get", lambda url, **k: _나스닥응답(200, _나스닥()))
        rs.나스닥_챙기기()
        # 다시 떴는데 이번엔 나스닥이 막혔다 — 그래도 DB 의 주식 수로 시가총액을 낸다
        for k, v in (("_주식수", {}), ("_주식수_불러옴", False), ("_나스닥_장", None), ("_나스닥_시도때", 0.0)):
            monkeypatch.setattr(rs, k, v)
        monkeypatch.setattr(rs.httpx, "get", lambda url, **k: _나스닥응답(403))
        assert rs.나스닥_챙기기() == 0
        assert len(rs._주식수) == 600

    def test_막히면_이유를_남기고_한동안_안_묻는다(self, 나스닥새로, monkeypatch):
        물음: list = []
        monkeypatch.setattr(rs.httpx, "get", lambda url, **k: 물음.append(url) or _나스닥응답(403))
        assert rs.나스닥_챙기기() == 0
        줄 = _전종목줄()
        assert 줄["streak"] == 1 and "HTTP 403" in 줄["last_error"]
        rs.나스닥_챙기기()
        assert len(물음) == 1, "막힌 동안 또 물었다"

    def test_처음_두_번은_10분_뒤에_그_뒤로는_한_시간_뒤에_다시_묻는다(self, 나스닥새로, monkeypatch):
        """서버가 막 떠 바쁠 때 한 번 끊겼다고 한 시간을 쉬면, 그동안 전 종목 표가 안 찬다"""
        물음: list = []
        monkeypatch.setattr(rs.httpx, "get", lambda url, **k: 물음.append(url) or _나스닥응답(403))
        monkeypatch.setattr(rs, "_나스닥_실패수", 0)
        물은수 = []
        for 지난 in (0, 601, 601, 601, 3601):
            monkeypatch.setattr(rs, "_나스닥_시도때", rs._나스닥_시도때 - 지난)
            rs.나스닥_챙기기()
            물은수.append(len(물음))
        assert 물은수 == [1, 2, 3, 3, 4]
        # 받으면 처음부터 다시 센다
        monkeypatch.setattr(rs, "_나스닥_시도때", 0.0)
        monkeypatch.setattr(rs.httpx, "get", lambda url, **k: _나스닥응답(200, _나스닥()))
        assert rs.나스닥_챙기기() == 600 and rs._나스닥_실패수 == 0

    def test_목록_모양이_바뀌면_있던_것을_지킨다(self, 나스닥새로, monkeypatch):
        monkeypatch.setattr(rs, "_주식수", {"NVDA": 24e9})
        monkeypatch.setattr(rs, "_주식수_불러옴", True)
        monkeypatch.setattr(rs.httpx, "get", lambda url, **k: _나스닥응답(200, {"data": {"rows": []}}))
        rs.나스닥_챙기기()
        assert rs._주식수 == {"NVDA": 24e9} and not rs.전종목_채움()
        assert "모양이 바뀜" in _전종목줄()["last_error"]

    def test_야후의_더_새_값은_덮지_않는다(self, 나스닥새로, monkeypatch):
        cache.set(rs.US_ROWS_CK, [{"symbol": "NVDA", "name": "NVIDIA", "price": 190.0, "change_rate": 2.0,
                                   "market_cap": 0, "regular_time": T1}], 900)
        monkeypatch.setattr(rs.httpx, "get", lambda url, **k: _나스닥응답(
            200, _나스닥(600, {"NVDA": (180.0, 4_400_000_000_000)})))
        monkeypatch.setattr(rs, "마친장", lambda *a: 지난장)
        rs.나스닥_챙기기()
        nvda = {r["symbol"]: r for r in cache.get(rs.US_ROWS_CK)}["NVDA"]
        assert nvda["price"] == 190.0 and nvda["regular_time"] == T1, "방금 받은 값을 지난 장 값으로 덮었다"
        assert nvda["market_cap"] == pytest.approx(4_400_000_000_000 / 180.0 * 190.0), "모르는 시가총액은 채워야 한다"

    def test_지난_장_줄은_오늘_등락률_순위에_안_섞인다(self, 나스닥새로, monkeypatch):
        """장중에 받은 목록이 어제 값이면, 어제 오른 종목이 오늘 상승률에 섞인다"""
        오늘줄 = [{"symbol": f"K{i}", "price": 10.0, "change_rate": 1.0 + i / 100, "volume": 100,
                  "amount": 1000.0, "market_cap": 10**9, "regular_time": T1} for i in range(rs.US_SESSION_MIN_ROWS)]
        cache.set(rs.US_ROWS_CK, 오늘줄, 900)
        monkeypatch.setattr(rs.httpx, "get", lambda url, **k: _나스닥응답(
            200, _나스닥(600, {"OLDUP": (50.0, 5_000_000_000_000)})))
        monkeypatch.setattr(rs, "마친장", lambda *a: 지난장)
        rs.나스닥_챙기기()
        표 = cache.get(rs.US_ROWS_CK)
        assert {r["symbol"] for r in rs._sort_us(표, "상승률")} <= {r["symbol"] for r in 오늘줄}
        assert rs._sort_us(표, "시가총액")[0]["symbol"] == "OLDUP", "시가총액에는 전종목이 들어야 한다"

    def test_묵은_캐시가_나스닥_마감값을_되돌리지_않는다(self, monkeypatch):
        cache.set(rs.US_ROWS_CK, [{"symbol": "AAPL", "price": 230.0, "regular_time": T1}], 900)
        try:
            표 = {r["symbol"]: r for r in rs._표에_쌓기([{"symbol": "AAPL", "price": 225.0, "regular_time": T0}])}
            assert 표["AAPL"]["price"] == 230.0
            표 = {r["symbol"]: r for r in rs._표에_쌓기([{"symbol": "AAPL", "price": 231.0, "regular_time": T1 + 60}])}
            assert 표["AAPL"]["price"] == 231.0, "더 새 값은 들어가야 한다"
        finally:
            cache.delete(rs.US_ROWS_CK)

    def test_spark_로만_받아도_전종목_시가총액_순위가_선다(self, 나스닥새로, monkeypatch):
        """이번 일의 한가운데 — 처음 뜬 서버 · 남긴 순위 없음 · 야후 일괄 시세 막힘"""
        monkeypatch.setattr(rs.httpx, "get", lambda url, **k: _나스닥응답(200, _나스닥(
            600, {"NVDA": (180.0, 4_400_000_000_000), "AAPL": (230.0, 3_450_000_000_000),
                  "MSFT": (450.0, 3_380_000_000_000)})))
        monkeypatch.setattr(rs, "마친장", lambda *a: 지난장)
        _일괄시세_막기(monkeypatch)
        새값 = {"NVDA": 190.0, "AAPL": 220.0, "MSFT": 460.0}
        monkeypatch.setattr(pf.httpx, "AsyncClient", _가짜야후(
            lambda 판, 심볼들: (200, _v7({s: 새값[s] for s in 심볼들 if s in 새값}))))
        monkeypatch.setattr(rs, "us_universe", lambda: list(새값))
        monkeypatch.setattr(rs, "_us_cursor", 0)
        asyncio.run(rs.refresh_us_rows())
        순위 = rs.get_us_rankings("시가총액")
        # 애플은 230→220 으로 내려 3.30조, 마이크로소프트는 450→460 으로 올라 3.46조 —
        # 지금 가격으로 셈하므로 나스닥 목록 때와 순서가 바뀐다
        assert [r["symbol"] for r in 순위[:3]] == ["NVDA", "MSFT", "AAPL"]
        assert 순위[0]["market_cap"] == pytest.approx(4_400_000_000_000 / 180.0 * 190.0), "지금 가격으로 셈하지 않았다"
        assert len(cache.get(rs.US_ROWS_CK)) == 603, "전종목이 표에 없다"
        줄 = _해외순위표줄()
        assert "순위표 603종목(전체 목록 3)" in 줄["detail"] and "나스닥 전종목 603" in 줄["detail"]

    def test_장중_시작_경로도_전종목을_챙긴다(self, 나스닥새로, monkeypatch):
        """장중에 다시 뜨면 인기·S&P500 갱신이 먼저 돈다 — 거기서도 챙겨야 첫 화면부터 선다"""
        from app.services import scheduler as S
        from app.core.config import settings
        물음: list = []
        monkeypatch.setattr(rs.httpx, "get", lambda url, **k: 물음.append(url) or _나스닥응답(200, _나스닥()))
        monkeypatch.setattr(settings, "FINNHUB_API_KEY", "", raising=False)
        monkeypatch.setattr(S, "POPULAR_US", ["S1", "S2"])
        monkeypatch.setattr("app.services.market.yf_service.symbols.SP500_SYMBOLS", [])

        async def spark뿐(심볼들):
            return {s: {"symbol": s, "name": s, "price": 11.0} for s in 심볼들}
        monkeypatch.setattr(S, "fetch_yf_quotes", spark뿐)

        async def 안기다림(*a, **k):
            return None
        monkeypatch.setattr(S.asyncio, "sleep", 안기다림)
        try:
            asyncio.run(S.refresh_us_stocks())
            assert any("nasdaq" in u for u in 물음) and rs.전종목_채움()
        finally:
            for s in ("S1", "S2"):
                cache.delete(f"price:{s}")


class Test첫_바퀴:
    def test_훑기가_한_바퀴를_돌면_전종목을_채운_것이다(self, monkeypatch):
        monkeypatch.setattr(rs.memory, "has_headroom", lambda *a, **k: True)

        async def 받기(심볼들):
            return {s: {"symbol": s, "price": 1.0} for s in 심볼들}
        monkeypatch.setattr(pf, "fetch_yf_quotes", 받기)
        monkeypatch.setattr(rs, "us_universe", lambda: [f"U{i}" for i in range(10)])
        monkeypatch.setattr(rs, "_us_cursor", 0)
        asyncio.run(rs.refresh_us_rows(sweep=4))
        assert not rs.전종목_채움(), "10종목 중 4개만 훑었는데 다 찼다고 한다"
        asyncio.run(rs.refresh_us_rows(sweep=7))          # 남은 여섯 + 묶음마다 끼우는 늘 오는 종목 하나
        assert rs.전종목_채움()
        for i in range(10):
            cache.delete(f"price:U{i}")

    def test_메모리_때문에_멈춘_훑기는_한_바퀴가_아니다(self, monkeypatch):
        여유 = iter([True] + [False] * 10)
        monkeypatch.setattr(rs.memory, "has_headroom", lambda *a, **k: next(여유, False))

        async def 받기(심볼들):
            return {s: {"symbol": s, "price": 1.0} for s in 심볼들}
        monkeypatch.setattr(pf, "fetch_yf_quotes", 받기)
        monkeypatch.setattr(rs, "us_universe", lambda: [f"M{i}" for i in range(300)])
        monkeypatch.setattr(rs, "_us_cursor", 0)
        asyncio.run(rs.refresh_us_rows(sweep=300))
        assert not rs.전종목_채움(), "300종목 중 100개에서 멈췄는데 다 돌았다고 한다"
        for i in range(300):
            cache.delete(f"price:M{i}")

    def _훑기준비(self, monkeypatch, 목록, 답) -> list:
        """목록을 훑게 한다 — 답(몇 번째 부름, 심볼들) → 시세가 오는 종목들. 부른 묶음들을 돌려준다"""
        monkeypatch.setattr(rs.memory, "has_headroom", lambda *a, **k: True)
        monkeypatch.setattr(rs, "us_universe", lambda: 목록)
        monkeypatch.setattr(rs, "_us_cursor", 0)
        묶음들: list = []

        async def 받기(심볼들):
            묶음들.append(list(심볼들))
            return {s: {"symbol": s, "price": 1.0} for s in 답(len(묶음들), 심볼들)}
        monkeypatch.setattr(pf, "fetch_yf_quotes", 받기)
        cache.delete(rs.US_ROWS_CK)
        for s in 목록:
            cache.delete(f"price:{s}")
        return 묶음들

    def test_야후가_모르는_종목은_두_번_물어_보고_없는_것으로(self, monkeypatch):
        """몰라서 안 오는 종목을 끝없이 다시 물으면 영영 다 차지 않고, 다 찰 때까지는 아무도 안 쓰는 동안에도 계속 훑는다.
        그런 종목끼리 한 묶음에 몰려도 야후가 막힌 것으로 보지 않게, 묶음마다 늘 오는 종목이 하나 있다"""
        목록 = ["AAPL"] + [f"BAD{i}" for i in range(150)] + [f"OK{i}" for i in range(50)]
        묶음들 = self._훑기준비(monkeypatch, 목록, lambda n, 심볼들: [s for s in 심볼들 if not s.startswith("BAD")])
        asyncio.run(rs.refresh_us_rows(sweep=100))                         # 앞쪽 100개 — BAD0~98
        assert not rs.전종목_채움()
        for _ in range(5):
            묶음들.clear()
            asyncio.run(rs.refresh_us_rows(sweep=200))
            assert all(b[0] == "AAPL" and len(b) <= rs.US_BATCH for b in 묶음들)
            if rs.전종목_채움():
                break
        assert rs.전종목_채움(), "야후가 모르는 종목 때문에 다 찼다고 하지 못한다"
        assert {r["symbol"] for r in cache.get(rs.US_ROWS_CK)} == {"AAPL"} | {f"OK{i}" for i in range(50)}
        assert not rs._확인한것 and not rs._안온수, "다 찼으면 세던 것을 놓아준다"
        묶음들.clear()
        asyncio.run(rs.refresh_us_rows(sweep=100))
        assert 묶음들 == [목록[100:200]], "다 찬 뒤에는 평소대로 자리를 따라 돈다"

    def test_일부만_막혔으면_그_종목을_다시_묻는다(self, monkeypatch):
        """묶음은 스무 개씩 나눠 묻는다 — 그중 하나가 거절당하면 그 스무 개가 다음 바퀴까지 몇 시간을 빠져 있었다"""
        목록 = [f"P{i}" for i in range(200)]
        self._훑기준비(monkeypatch, 목록, lambda n, 심볼들: [s for i, s in enumerate(심볼들) if n > 2 or not 40 <= i < 60])
        asyncio.run(rs.refresh_us_rows(sweep=200))
        assert len(cache.get(rs.US_ROWS_CK)) == 160 and not rs.전종목_채움(), "40곳이 빠졌는데 다 찼다고 한다"
        asyncio.run(rs.refresh_us_rows(sweep=200))
        assert len(cache.get(rs.US_ROWS_CK)) == 200 and rs.전종목_채움()

    def test_야후가_막혀_하나도_안_오면_확인한_것이_아니다(self, monkeypatch):
        목록 = [f"X{i}" for i in range(150)]
        묶음들 = self._훑기준비(monkeypatch, 목록, lambda n, 심볼들: [])
        for _ in range(4):
            asyncio.run(rs.refresh_us_rows())
        assert 묶음들 and not rs.전종목_채움() and not rs._확인한것 and not rs._안온수

    def test_모르는_종목이_앞에_몰려도_spark_가_막힌_줄_알고_멈추지_않는다(self, monkeypatch):
        """진짜 spark 길로 — 첫 스무 개가 하나도 안 오면 막힌 것으로 보고 그 묶음을 버린 뒤 5분을 쉰다. 덜 찬 표에서 빠진
        종목만 모으면 야후가 모르는 종목이 맨 앞에 몰려, 회차마다 거기서 멈췄다"""
        있는것 = {"AAPL": 230.0, **{f"OK{i}": 10.0 + i for i in range(30)}}
        목록 = ["AAPL"] + [f"BAD{i}" for i in range(60)] + [f"OK{i}" for i in range(30)]
        self._훑기준비(monkeypatch, 목록, lambda n, 심볼들: [])
        monkeypatch.setattr(pf, "fetch_yf_quotes", _진짜_시세받기)
        _일괄시세_막기(monkeypatch)
        monkeypatch.setattr(pf, "_spark_막힌때", 0.0)
        monkeypatch.setattr(pf.httpx, "AsyncClient", _가짜야후(
            lambda 판, 심볼들: (200, _v7({s: 있는것[s] for s in 심볼들 if s in 있는것}))))
        monkeypatch.setattr(rs, "_us_cursor", 1)                           # 앞쪽은 이미 훑었다
        monkeypatch.setattr(rs, "_확인한것", {"AAPL"})
        for _ in range(2):
            asyncio.run(rs.refresh_us_rows())
        assert {r["symbol"] for r in cache.get(rs.US_ROWS_CK)} == set(있는것) and rs.전종목_채움()

    def test_덜_찼으면_장이_닫혀도_10분마다_훑는다(self):
        import ast, inspect, textwrap
        from app.services import scheduler as S
        본문 = ast.unparse(ast.parse(textwrap.dedent(inspect.getsource(S.periodic_refresh))))
        자리 = 본문[본문.index("미국닫힘 ="):본문.index("_미국순위표_돌리기()")]
        assert "전종목_채움()" in 자리 and "(not 미국닫힘 or 덜참) and counter % 60 == 30" in 자리


# ── 전 종목 표도 DB 에 남긴다 ─────────────────────────────────
# 운영에서 서버가 다시 뜬 지 17분에 스크리닝 해외 탭이 1,315종목이었다(다 차면 5천 9백여). 나스닥 목록이 안 와서
# 10분마다 1,500개씩 처음부터 다시 훑고 있었다.
def _전종목(n=400, t=T1, **더) -> list[dict]:
    return [{"symbol": f"W{i}", "name": f"W{i} Inc.", "price": 10.0 + i, "change": 0.5, "change_rate": 1.5,
             "volume": 100 + i, "amount": (10.0 + i) * (100 + i), "market_cap": 1e9 + i, "regular_time": t,
             "_demo": False, **({"kind": "ETF"} if i == 3 else {}), **더} for i in range(n)]


@pytest.fixture
def 전종목새로(사진DB, monkeypatch):
    """프로세스가 막 떴다 — DB 에 남긴 전 종목 표를 아직 안 읽었다"""
    monkeypatch.setattr(rs, "_전종목_남기기", _진짜_전종목_남기기)
    monkeypatch.setattr(rs.memory, "has_headroom", lambda *a, **k: True)
    _전종목_다시뜸(monkeypatch)
    return 사진DB


def _전종목_다시뜸(monkeypatch) -> None:
    _다시_뜬_서버(monkeypatch)
    for k, v in (("_전종목_읽음", False), ("_전종목_실패때", [-1e9]), ("_이어갈곳", 0), ("_us_cursor", 0), ("_한바퀴", False),
                 ("_나스닥_장", None), ("_전종목_남긴것", {"수": 0, "때": 0.0, "다참": False}),
                 ("_확인한것", set()), ("_안온수", {})):
        monkeypatch.setattr(rs, k, v)


def _남은_전종목(엔진) -> dict:
    from sqlalchemy.orm import Session
    from app.models.stock import RankingSnapshot
    with Session(엔진) as db:
        줄 = db.get(RankingSnapshot, rs.전종목_열쇠)
        return 줄.data if 줄 else {}


class Test전종목_표를_남긴다:
    def _남기고_다시_뜨기(self, monkeypatch, 줄들, 다참=True, 커서=0):
        assert rs.해외_전종목_깔기() is False, "남긴 것이 없는데 깔았다"
        monkeypatch.setattr(rs, "_한바퀴", 다참)
        monkeypatch.setattr(rs, "_us_cursor", 커서)
        assert rs._전종목_남기기(줄들) is True
        _전종목_다시뜸(monkeypatch)

    def test_다시_뜨면_지난번_표를_그대로_깐다(self, 전종목새로, monkeypatch):
        self._남기고_다시_뜨기(monkeypatch, _전종목())
        assert rs.해외_전종목_깔기() is True
        assert cache.get(rs.US_ROWS_CK) == _전종목(), "남긴 값과 다르다"
        assert rs.전종목_채움(), "다 찬 표를 깔고도 덜 찼다고 서둘러 훑는다"
        assert rs.해외_전종목_깔기() is False, "한 번만 읽는다"

    def test_이미_있는_더_새_값은_지키고_모르는_시가총액은_채운다(self, 전종목새로, monkeypatch):
        self._남기고_다시_뜨기(monkeypatch, _전종목(t=T0))
        cache.set(rs.US_ROWS_CK, [{"symbol": "W1", "name": "W1", "price": 99.0, "market_cap": 0, "regular_time": T1},
                                  {"symbol": "NEW", "name": "New Co", "price": 5.0, "market_cap": 7e8, "regular_time": T1}], 900)
        rs.해외_전종목_깔기()
        표 = {r["symbol"]: r for r in cache.get(rs.US_ROWS_CK)}
        assert len(표) == 401 and 표["NEW"]["price"] == 5.0
        assert (표["W1"]["price"], 표["W1"]["market_cap"], 표["W1"]["name"]) == (99.0, 1e9 + 1, "W1 Inc.")

    def test_묵은_줄과_모르는_줄은_안_남긴다(self, 전종목새로, monkeypatch):
        """상장폐지된 회사가 시가총액 순위에 계속 서지 않게"""
        rs.해외_전종목_깔기()
        줄들 = _전종목() + [
            {"symbol": "DEAD", "price": 50.0, "market_cap": 9e12, "regular_time": T1 - 8 * 86400},
            {"symbol": "HOLIDAY", "price": 50.0, "market_cap": 1e9, "regular_time": T1 - 6 * 86400},
            {"symbol": "NOTIME", "price": 50.0, "market_cap": 9e12},
            {"symbol": "DEMO", "price": 50.0, "market_cap": 9e12, "regular_time": T1, "_demo": True},
            {"symbol": "NOPRICE", "price": 0, "market_cap": 9e12, "regular_time": T1},
            {"symbol": "NAN", "price": 3.0, "change_rate": float("nan"), "market_cap": 1e8, "regular_time": T1}]
        assert rs._전종목_남기기(줄들) is True
        남은 = {r["symbol"]: r for r in rs._전종목_풀기(_남은_전종목(전종목새로))}
        assert set(남은) - {f"W{i}" for i in range(400)} == {"HOLIDAY", "NAN"}
        assert 남은["NAN"]["change_rate"] is None, "NaN 은 Postgres JSON 칸에 못 들어간다"
        assert 남은["W3"]["kind"] == "ETF" and "kind" not in 남은["W4"]

    def test_누가_상세를_연_종목도_남긴다(self, 전종목새로, monkeypatch):
        """상세(핀허브)의 시세에 체결 시각이 없어, 사람이 연 종목만 '언제 것인지 모르는 줄' 이 됐다 — 서버가 다시 뜨면
        스크리닝에서 사라졌다(운영: 05:24 에 있던 SCHD 가 05:34 배포 뒤 없었다)"""
        from app.core.config import settings
        from app.services.market.finnhub_service import finnhub_service as fh
        monkeypatch.setattr(settings, "FINNHUB_API_KEY", "시험")
        monkeypatch.setattr(fh, "_get", lambda 길, 인자=None: {"c": 34.48, "pc": 34.38, "o": 34.2, "h": 35.0, "l": 34.0,
                                                             "dp": 0.29, "t": T1 + 60} if 길 == "/quote" else {})
        monkeypatch.setattr(rs, "us_universe", lambda: ["SCHD"])
        rs.해외_전종목_깔기()
        cache.set(rs.US_ROWS_CK, _전종목(), 900)
        cache.delete("fh:quote:SCHD")
        cache.set("price:SCHD", fh.get_stock_detail("SCHD"), 15)
        try:
            rows = rs._표에_쌓기(rs._us_rows_from_cache())
            assert rs._전종목_남기기(rows) is True
        finally:
            for k in ("price:SCHD", "fh:quote:SCHD", "fh:profile:SCHD", "fh:metrics:SCHD"):
                cache.delete(k)
        남은 = {r["symbol"]: r for r in rs._전종목_풀기(_남은_전종목(전종목새로))}
        assert 남은["SCHD"]["price"] == 34.48 and 남은["SCHD"]["regular_time"] == T1 + 60

    def test_시각을_안_주는_시세가_덮어도_알던_시각을_남긴다(self, 전종목새로, monkeypatch):
        """yfinance 단건 시세에는 시각이 없다. 가격은 새것으로, 시각은 알던 것으로 — 순위와 남기기에서 안 빠지게"""
        rs.해외_전종목_깔기()
        cache.set(rs.US_ROWS_CK, _전종목(), 900)
        monkeypatch.setattr(rs, "us_universe", lambda: ["W5"])
        cache.set("price:W5", {"symbol": "W5", "name": "W5", "price": 77.0, "volume": 9}, 15)
        try:
            rows = rs._표에_쌓기(rs._us_rows_from_cache())
        finally:
            cache.delete("price:W5")
        줄 = next(r for r in rows if r["symbol"] == "W5")
        assert (줄["price"], 줄["regular_time"]) == (77.0, T1)
        assert "W5" in {r["symbol"] for r in rs._마지막_장만(rows)}, "등락 순위에서 빠졌다"
        assert rs._전종목_남기기(rows) is True
        assert "W5" in {r["symbol"] for r in rs._전종목_풀기(_남은_전종목(전종목새로))}

    def test_가격만_물어도_알던_이름과_거래량을_남긴다(self, 전종목새로, monkeypatch):
        """관심종목·내 자산에 담는 창은 가격만 묻는다(/price). 핀허브 답에는 이름·거래량·시가총액이 없다"""
        from app.api.routes.stocks import _common as _공용
        from app.core.config import settings
        monkeypatch.setattr(settings, "FINNHUB_API_KEY", "시험")
        monkeypatch.setattr(_공용.finnhub_service, "get_quote",
                            lambda s: {"symbol": s, "price": 78.0, "change_rate": 1.0, "currency": "USD", "regular_time": T1 + 60})
        monkeypatch.setattr(rs, "us_universe", lambda: ["W5"])
        cache.set("price:W5", {"symbol": "W5", "name": "W5 Inc.", "price": 77.0, "volume": 900, "market_cap": 5e9,
                               "regular_time": T1}, 0.01)
        time.sleep(0.03)
        try:
            답 = asyncio.run(_공용.get_us_price("W5"))
            줄 = rs._us_rows_from_cache()[0]
        finally:
            cache.delete("price:W5")
        assert (답["price"], 답["name"], 답["volume"], 답["market_cap"]) == (78.0, "W5 Inc.", 900, 5e9)
        assert (줄["price"], 줄["volume"], 줄["name"], 줄["regular_time"]) == (78.0, 900, "W5 Inc.", T1 + 60)

    def test_언제_남기나(self, 전종목새로, monkeypatch):
        assert rs._전종목_남기기(_전종목()) is False, "남겨 둔 것을 깔기도 전에 덮었다"
        rs.해외_전종목_깔기()
        assert rs._전종목_남기기(_전종목(299)) is False, "막 떠 얇은 표를 남겼다"
        assert rs._전종목_남기기(_전종목(400)) is True
        assert rs._전종목_남기기(_전종목(699)) is False, "조금 늘었는데 1MB 를 또 썼다"
        assert rs._전종목_남기기(_전종목(700)) is True, "300종목이 늘었는데 안 남겼다"
        monkeypatch.setattr(rs, "_한바퀴", True)
        assert rs._전종목_남기기(_전종목(700)) is True, "이제 다 찼는데 안 남겼다"
        assert _남은_전종목(전종목새로)["full"] is True
        assert rs._전종목_남기기(_전종목(700)) is False
        rs._전종목_남긴것["때"] -= rs.전종목_간격 + 1
        assert rs._전종목_남기기(_전종목(700)) is True, "3시간이 지났는데 가격을 새로 안 남겼다"

    def test_다시_뜬_직후에는_또_쓰지_않는다(self, 전종목새로, monkeypatch):
        self._남기고_다시_뜨기(monkeypatch, _전종목())
        rs.해외_전종목_깔기()
        assert rs._전종목_남기기(cache.get(rs.US_ROWS_CK)) is False

    def test_열흘_넘게_묵은_표는_안_깐다(self, 전종목새로, monkeypatch):
        import time
        self._남기고_다시_뜨기(monkeypatch, _전종목())
        지금 = time.time()
        monkeypatch.setattr(rs.time, "time", lambda: 지금 + rs.전종목_못쓸때 + 60)
        assert rs.해외_전종목_깔기() is False and not cache.get(rs.US_ROWS_CK)
        assert rs._전종목_남기기(_전종목()) is True, "못 쓸 표를 새 표로 안 바꿨다"

    def test_하루가_지났거나_덜_찬_표는_깔되_서둘러_마저_훑는다(self, 전종목새로, monkeypatch):
        import time
        self._남기고_다시_뜨기(monkeypatch, _전종목(), 다참=False)
        assert rs.해외_전종목_깔기() is True and not rs.전종목_채움()
        monkeypatch.setattr(rs, "_한바퀴", True)
        assert rs._전종목_남기기(cache.get(rs.US_ROWS_CK)) is True          # 이제 다 찼다
        _전종목_다시뜸(monkeypatch)
        지금 = time.time()
        monkeypatch.setattr(rs.time, "time", lambda: 지금 + 86400 + 60)
        assert rs.해외_전종목_깔기() is True and not rs.전종목_채움(), "하루 넘게 묵은 가격을 다 찼다고 쳤다"

    def test_메모리가_빠듯하거나_DB_를_못_읽으면_다음에_다시(self, 전종목새로, monkeypatch):
        from app.db import database
        self._남기고_다시_뜨기(monkeypatch, _전종목())
        monkeypatch.setattr(rs.memory, "has_headroom", lambda *a, **k: False)
        assert rs.해외_전종목_깔기() is False and not rs._전종목_읽음
        monkeypatch.setattr(rs.memory, "has_headroom", lambda *a, **k: True)
        진짜, 부름 = database.SessionLocal, []

        def 터짐():
            부름.append(1)
            raise RuntimeError("DB 없음")
        monkeypatch.setattr(database, "SessionLocal", 터짐)
        assert rs.해외_전종목_깔기() is False and rs.해외_전종목_깔기() is False
        assert len(부름) == 1, "못 읽은 직후 부를 때마다 DB 를 다시 두드렸다"
        assert rs._전종목_남기기(_전종목(9000)) is False, "못 읽었는데 덮어썼다"
        monkeypatch.setattr(database, "SessionLocal", 진짜)
        rs._전종목_실패때[0] = -1e9
        assert rs.해외_전종목_깔기() is True

    def test_모양이_다르면_없는_것으로(self, 전종목새로):
        assert rs._전종목_풀기(None) == rs._전종목_풀기({"rows": 3}) == rs._전종목_풀기({"rows": [], "cols": []}) == []
        assert rs._전종목_풀기({"cols": ["symbol", "price"], "rows": [["A", 2.0], ["B", None], [None, 1.0]]}) == [
            {"symbol": "A", "price": 2.0, "amount": 0.0, "_demo": False}]

    def _천종목_훑기(self, monkeypatch) -> tuple[list, list]:
        """(목록 W0~W999, 훑은 종목이 쌓이는 곳) — 묶음마다 끼우는 W0 은 빼고 적는다"""
        목록 = [f"W{i}" for i in range(1000)]
        monkeypatch.setattr(rs, "us_universe", lambda: 목록)
        훑음: list = []

        async def 받기(심볼들):
            훑음.extend(심볼들 if 심볼들[1] == "W1" else [s for s in 심볼들 if s != "W0"])
            return {s: {"symbol": s, "name": s, "price": 77.0, "regular_time": T1 + 60} for s in 심볼들}
        monkeypatch.setattr(pf, "fetch_yf_quotes", 받기)
        return 목록, 훑음

    def test_훑기는_앞쪽을_한_번_훑고_빠진_종목부터_채운다(self, 전종목새로, monkeypatch):
        """뜰 때마다 앞의 1,500개부터 다시 훑으면 뒤쪽은 늘 묵는다. 다 찬 뒤에는 지난번 자리부터 잇는다"""
        목록, 훑음 = self._천종목_훑기(monkeypatch)
        self._남기고_다시_뜨기(monkeypatch, _전종목(700), 다참=False, 커서=700)
        rs.해외_전종목_깔기()
        rs._전종목_남긴것["때"] = 0.0                  # 남긴 지 오래다 — 첫 회차에 곧바로 또 남긴다
        try:
            asyncio.run(rs.refresh_us_rows(sweep=200))
            assert 훑음 == 목록[:200], "다시 뜬 첫 회차는 앞쪽(인기·S&P500)부터"
            남은 = _남은_전종목(전종목새로)
            assert 남은["rows"][0][2] == 77.0 and 남은["cursor"] == 700, "첫 회차에 지난 자리를 잊었다"
            훑음.clear()
            asyncio.run(rs.refresh_us_rows(sweep=200))
            assert 훑음 == 목록[700:898], "묶음마다 하나는 늘 오는 종목이라 198개다"
            assert not rs.전종목_채움()
            asyncio.run(rs.refresh_us_rows(sweep=200))
            assert rs.전종목_채움(), "지난번에 채운 것과 합쳐 다 찼다"
            assert len(cache.get(rs.US_ROWS_CK)) == 1000
            남은 = _남은_전종목(전종목새로)
            assert 남은["full"] is True and len(남은["rows"]) == 1000 and 남은["cursor"] == 700
            훑음.clear()
            asyncio.run(rs.refresh_us_rows(sweep=200))
            assert 훑음 == 목록[700:900], "다 찬 뒤에는 지난 프로세스가 훑던 자리부터 이어 새로 받는다"
        finally:
            for s in 목록:
                cache.delete(f"price:{s}")

    def test_앞쪽에서_빠진_종목이_있으면_다_찬_것이_아니다(self, 전종목새로, monkeypatch):
        """예전엔 훑던 자리가 목록 끝에 닿으면 다 찬 것으로 쳤다 — 그 자리보다 앞쪽에서 빠진 종목(운영: 인터랙티브
        브로커스·사이타임)은 자리가 한 바퀴를 다시 돌 때까지 빠져 있었다"""
        목록, 훑음 = self._천종목_훑기(monkeypatch)
        빠짐 = {"W250", "W600"}
        있는줄 = [r for r in _전종목(1000) if r["symbol"] not in 빠짐]
        self._남기고_다시_뜨기(monkeypatch, 있는줄, 다참=False, 커서=900)
        rs.해외_전종목_깔기()
        try:
            asyncio.run(rs.refresh_us_rows(sweep=200))                     # 앞쪽 W0~W199
            assert not rs.전종목_채움()
            훑음.clear()
            asyncio.run(rs.refresh_us_rows(sweep=200))
            assert 훑음 == ["W250", "W600"] and rs.전종목_채움()
            assert 빠짐 <= {r["symbol"] for r in cache.get(rs.US_ROWS_CK)}
            assert _남은_전종목(전종목새로)["full"] is True, "두 줄만 늘었어도 이제 다 찼으니 곧바로 남긴다"
        finally:
            for s in 목록:
                cache.delete(f"price:{s}")

    def test_옛_판이_다_찼다고_적은_표는_깔되_그_말은_안_믿는다(self, 전종목새로, monkeypatch):
        """옛 판의 '다 찼다' 는 훑던 자리가 목록 끝에 닿았다는 뜻이라, 앞쪽에서 빠진 종목이 있어도 그렇게 적혀 있다"""
        self._남기고_다시_뜨기(monkeypatch, _전종목())
        from sqlalchemy.orm import Session
        from app.models.stock import RankingSnapshot
        with Session(전종목새로) as db:
            줄 = db.get(RankingSnapshot, rs.전종목_열쇠)
            assert 줄.data["v"] == rs.전종목_판
            줄.data = {k: v for k, v in 줄.data.items() if k != "v"}
            db.commit()
        assert rs.해외_전종목_깔기() is True and len(cache.get(rs.US_ROWS_CK)) == 400
        assert not rs.전종목_채움() and len(rs._확인한것) == 400, "있는 종목은 다시 안 묻고 빠진 것만 채운다"

    def test_인기_SP500_갱신도_표를_쌓기_전에_깐다(self, 전종목새로, monkeypatch):
        from app.services import scheduler as S
        from app.core.config import settings
        self._남기고_다시_뜨기(monkeypatch, _전종목())
        monkeypatch.setattr(settings, "FINNHUB_API_KEY", "", raising=False)
        monkeypatch.setattr(S, "POPULAR_US", ["W1", "W2"])
        monkeypatch.setattr("app.services.market.yf_service.symbols.SP500_SYMBOLS", [])
        monkeypatch.setattr(rs, "us_universe", lambda: ["W1", "W2"])

        async def 시세(심볼들):
            return {s: {"symbol": s, "name": s, "price": 11.0, "regular_time": T1 + 60} for s in 심볼들}
        monkeypatch.setattr(S, "fetch_yf_quotes", 시세)

        async def 안기다림(*a, **k):
            return None
        monkeypatch.setattr(S.asyncio, "sleep", 안기다림)
        try:
            asyncio.run(S.refresh_us_stocks())
            표 = {r["symbol"]: r for r in cache.get(rs.US_ROWS_CK)}
            assert len(표) == 400 and 표["W1"]["price"] == 11.0
        finally:
            for s in ("W1", "W2"):
                cache.delete(f"price:{s}")


class Test이벤트_루프를_안_붙잡는다:
    """1만 줄을 풀고 쌓고 일곱 가지로 줄 세우는 데 0.15 CPU 로 2초쯤 걸린다. 이벤트 루프에서 하던 때는 장중 5분마다 그동안
    들어온 모든 요청이 멈췄다"""

    def _누가_했나(self, monkeypatch) -> list:
        import threading
        한곳: list = []
        진짜 = rs._미국순위_모두_담기
        monkeypatch.setattr(rs, "_미국순위_모두_담기", lambda rows: 한곳.append(threading.current_thread()) or 진짜(rows))
        return 한곳

    def test_훑기(self, 사진DB, monkeypatch):
        import threading
        monkeypatch.setattr(rs.memory, "has_headroom", lambda *a, **k: True)
        monkeypatch.setattr(rs, "us_universe", lambda: ["NVDA"])
        monkeypatch.setattr(rs, "_us_cursor", 0)

        async def 받기(심볼들):
            return {s: {"symbol": s, "price": 1.0} for s in 심볼들}
        monkeypatch.setattr(pf, "fetch_yf_quotes", 받기)
        한곳 = self._누가_했나(monkeypatch)
        asyncio.run(rs.refresh_us_rows())
        assert 한곳 and threading.main_thread() not in 한곳

    def test_장중_갱신(self, 사진DB, monkeypatch):
        import threading
        from app.services import scheduler as S
        from app.core.config import settings
        새값 = [f"ZE{i}" for i in range(rs.US_MIN_ROWS)]
        monkeypatch.setattr(rs, "us_universe", lambda: 새값)
        monkeypatch.setattr(S, "POPULAR_US", 새값)
        monkeypatch.setattr("app.services.market.yf_service.symbols.SP500_SYMBOLS", [])
        monkeypatch.setattr(settings, "FINNHUB_API_KEY", "", raising=False)

        async def 시세(심볼들):
            return {s: {"symbol": s, "name": s, "price": 11.0, "market_cap": 1e9, "volume": 1} for s in 심볼들}
        monkeypatch.setattr(S, "fetch_yf_quotes", 시세)

        async def 안기다림(*a, **k):
            return None
        monkeypatch.setattr(S.asyncio, "sleep", 안기다림)
        한곳 = self._누가_했나(monkeypatch)
        try:
            asyncio.run(S.refresh_us_stocks())
            assert 한곳 and threading.main_thread() not in 한곳
        finally:
            for s in 새값:
                cache.delete(f"price:{s}")

    def test_둘이_같이_쌓아도_서로_지우지_않는다(self, 사진DB, monkeypatch):
        """워커 스레드로 옮겼으니 나스닥 목록을 쌓는 쪽과 시세를 쌓는 쪽이 겹칠 수 있다 — 둘 다 읽고 나서 따로 담으면
        뒤에 담은 쪽만 남는다"""
        import threading, time
        monkeypatch.setattr(rs, "us_universe", lambda: ["NVDA", "AAPL", "MSFT", "TSLA"])
        cache.set("price:NVDA", {"symbol": "NVDA", "name": "NVIDIA", "price": 190.0, "regular_time": T1}, 60)
        읽었다, 진짜쌓기 = threading.Event(), rs._표에_쌓기

        def 느린쌓기(이번회차, 지난표=None):
            지난표 = cache.get(rs.US_ROWS_CK) or []
            읽었다.set()
            time.sleep(0.2)                         # 표를 읽고 담기 전 — 이 사이에 다른 쪽이 담는다
            return 진짜쌓기(이번회차, 지난표)
        monkeypatch.setattr(rs, "_표에_쌓기", 느린쌓기)
        t = threading.Thread(target=rs._회차_담기)
        t.start()
        assert 읽었다.wait(3)
        rs._나스닥_쌓기([{"symbol": f"S{i}", "price": 1.0, "market_cap": 1e6} for i in range(50)], T0)
        t.join()
        try:
            assert {r["symbol"] for r in cache.get(rs.US_ROWS_CK)} == {"NVDA"} | {f"S{i}" for i in range(50)}
        finally:
            cache.delete("price:NVDA")
