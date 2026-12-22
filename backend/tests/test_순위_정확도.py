"""
사용자 보고: "대시보드 순위가 정확하지도 않고 느려"

재 보니 이랬다.

국내 (2026-12-23 부터는 네이버 순위 목록(JSON)을 받는다 — 예전 HTML 순위 쪽이 없어졌다)
  · 거래대금 순위를 '거래량 상위 100' 안에서만 다시 줄 세웠다. 주가가 높은
    대형주(SK하이닉스 같은)는 거래대금 1·2위권인데도 후보에 없었다.
  · 그 거래대금 순위는 처음 한 번 만든 것이 **계속** 나갔다. 스케줄러는 네
    가지만 새로 받았고, 만료되면 KIS(최대 6초)를 거쳐 다시 지난 것을 줬다.
  · KIS 순위는 20위까지뿐이었고 거래량·거래대금도 시가총액 주소로 물었다.
  · 시가총액 페이지에는 '액면가' 칸이 끼어 있어, 칸 위치로 읽으면 거래량
    자리에서 외국인비율을 읽는다.
  · 시가총액 순위의 가격을 지난 값(몇 시간·며칠 전)으로 덮었다.

해외
  · 장이 열려 있는 동안 전종목 훑기가 안 돌아, 인기·S&P500 을 뺀 종목은 전날
    마감 값이었다 — 상승률 순위에 어제 오른 종목이 섞였다.
  · 정렬해 둔 순위가 만료돼도 지난 것을 계속 꺼내 줘서 장중 내내 멈춰 있었다.
"""
import asyncio
import json
import threading
import time
import types
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from app.core.cache import cache
from app.services.market import ranking_service as rs

뉴욕 = ZoneInfo("America/New_York")


@pytest.fixture(autouse=True)
def _비우기():
    for c in rs.ALLOWED_CATEGORIES:
        cache.delete(f"rank:kr:{c}")
        cache.delete(f"rank:us:{c}")
    cache.delete("rank:kr:_rows")
    cache.delete(rs.US_ROWS_CK)
    rs._국내갱신 = None
    rs._국내갱신_실패 = 0.0
    yield
    rs._국내갱신 = None
    rs._국내갱신_실패 = 0.0


# ── 네이버 순위 목록(JSON)을 읽는다 ──────────────────────────
def _원본(코드="005930", 이름="삼성전자", 가격="71,000", 변동="500", 률="0.71", 거래량="10,123,456",
         대금="718,765", 시총="4,238,560", 소속="0", 종류="stock", 체결="2026-12-23T10:30:05+09:00", **더) -> dict:
    """네이버 목록 한 줄 — 숫자가 모두 쉼표 든 글이다(2026-12-23 에 받은 모양)."""
    return {"itemCode": 코드, "stockName": 이름, "sosok": 소속, "stockEndType": 종류, "closePrice": 가격,
            "compareToPreviousClosePrice": 변동, "fluctuationsRatio": 률, "accumulatedTradingVolume": 거래량,
            "accumulatedTradingValue": 대금, "marketValue": 시총, "localTradedAt": 체결, **더}


def _몸(*줄들, 장="OPEN") -> bytes:
    return json.dumps({"stocks": list(줄들), "totalCount": len(줄들), "marketStatus": 장}, ensure_ascii=False).encode()


class Test순위_목록을_읽는다:
    def test_칸마다_제_뜻으로_읽는다(self):
        줄들, 장 = rs._목록_읽기(_몸(_원본()))
        줄 = 줄들[0]
        assert 장 == "OPEN"
        assert (줄["symbol"], 줄["name"], 줄["market"]) == ("005930.KS", "삼성전자", "KOSPI")
        assert (줄["price"], 줄["change"], 줄["change_rate"]) == (71_000, 500, 0.71)
        assert 줄["volume"] == 10_123_456
        assert 줄["amount"] == 718_765 * 10**6, "거래대금은 백만원 단위다"
        assert 줄["market_cap"] == 4_238_560 * 10**8, "시가총액은 억원 단위다"

    def test_코스닥은_KQ_글자가_든_종목코드도_읽는다(self):
        줄들, _ = rs._목록_읽기(_몸(_원본("0126Z0", "새로 상장", 소속="1")))
        assert (줄들[0]["symbol"], 줄들[0]["market"]) == ("0126Z0.KQ", "KOSDAQ")

    @pytest.mark.parametrize("변동", ["-600", "600"])
    def test_내린_종목의_변동폭은_음수다(self, 변동):
        """네이버가 크기만 주든 부호까지 주든 — 등락률과 부호가 어긋나지 않게"""
        줄들, _ = rs._목록_읽기(_몸(_원본(변동=변동, 률="-0.84")))
        assert (줄들[0]["change"], 줄들[0]["change_rate"]) == (-600, -0.84)

    def test_거래대금_단위가_바뀌면_가격_곱하기_거래량을_쓴다(self):
        """백만원이 천원·원으로 바뀌어도 천 배 큰 거래대금을 내지 않는다"""
        줄들, _ = rs._목록_읽기(_몸(_원본(대금="718,765,000")))
        assert 줄들[0]["amount"] == 71_000 * 10_123_456

    def test_아직_거래가_없으면_빼기_표가_온다(self):
        줄들, 장 = rs._목록_읽기(_몸(_원본(변동="0", 률="0.00", 거래량="-", 대금="-"), 장="PREOPEN"))
        assert 장 == "PREOPEN"
        assert (줄들[0]["change"], 줄들[0]["volume"], 줄들[0]["amount"]) == (0, 0, 0)
        assert 줄들[0]["market_cap"] == 4_238_560 * 10**8

    def test_가격이_없거나_모르는_시장이면_뺀다(self):
        줄들, _ = rs._목록_읽기(_몸(_원본(가격="-"), _원본(소속="9"), _원본(코드=""), "글자", _원본("000660")))
        assert [r["symbol"] for r in 줄들] == ["000660.KS"]

    def test_모양이_바뀐_응답이면_빈손이다(self):
        assert rs._목록_읽기(b"[]") == ([], "")
        assert rs._목록_읽기(b'{"stocks": null}') == ([], "")


class _답:
    def __init__(self, 몸, 상태=200):
        self.content, self.status_code = 몸, 상태


def _네이버_통신(monkeypatch, 답들: dict, 물은것: list | None = None):
    """목록 이름(marketValue·up …) → 응답. 없으면 404(네이버가 쪽을 없앴을 때)."""
    class 클라이언트:
        def __init__(self, *a, **k): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def get(self, url, params=None, **k):
            if 물은것 is not None:
                물은것.append((url, dict(params or {})))
            몸 = 답들.get(url.split("/stocks/")[1].split("/")[0])
            return _답(몸) if 몸 is not None else _답(b"", 404)
    monkeypatch.setattr("httpx.AsyncClient", 클라이언트)


class Test목록_받기:
    def test_코스피_코스닥을_합친_목록을_백_줄까지_묻는다(self, monkeypatch):
        물은것: list = []
        _네이버_통신(monkeypatch, {"marketValue": _몸(_원본())}, 물은것)
        줄들, _ = asyncio.run(rs.fetch_naver_rank("시가총액"))
        assert 줄들[0]["symbol"] == "005930.KS"
        (주소, 물음), = 물은것
        assert 주소.endswith("/stocks/marketValue/all") and 물음["pageSize"] == 100

    def test_적는_값의_차례로_선다(self, monkeypatch):
        _네이버_통신(monkeypatch, {"priceTop": _몸(_원본("111111", 가격="1,000", 거래량="1,000,000", 대금="1,000"),
                                               _원본("000660", 가격="200,000", 거래량="5,000,000", 대금="1,000,000"))})
        줄들, _ = asyncio.run(rs.fetch_naver_rank("거래대금"))
        assert [r["symbol"] for r in 줄들] == ["000660.KS", "111111.KS"], "거래대금 1조가 10억보다 아래에 섰다"

    def test_신고가에는_회사만_남긴다(self, monkeypatch):
        """52주 신고가 목록은 금리 ETF 가 채운다 — 날마다 조금씩 올라 늘 신고가다"""
        _네이버_통신(monkeypatch, {"high52week": _몸(_원본("459580", "KODEX CD금리액티브(합성)", 종류="etf"),
                                                 _원본("000660", "SK하이닉스"))})
        줄들, _ = asyncio.run(rs.fetch_naver_rank("신고가"))
        assert [r["name"] for r in 줄들] == ["SK하이닉스"]

    def test_쪽이_없어지면_빈손이다(self, monkeypatch, caplog):
        """예전 순위 쪽(finance.naver.com/sise/*.nhn)이 없어졌는데 아무 소리도 안 났다"""
        _네이버_통신(monkeypatch, {})
        with caplog.at_level("WARNING", logger=rs.log.name):
            assert asyncio.run(rs.fetch_naver_rank("상승률")) == ([], "")
        assert "404" in caplog.text

    def test_모르는_분류는_묻지도_않는다(self, monkeypatch):
        물은것: list = []
        _네이버_통신(monkeypatch, {}, 물은것)
        assert asyncio.run(rs.fetch_naver_rank("아무거나")) == ([], "") and not 물은것

    def test_JSON_은_이벤트_루프_밖에서_푼다(self, monkeypatch):
        """한 목록이 190KB 다 — 루프에서 풀면 0.15 CPU 에서 그동안 모든 요청이 선다"""
        _네이버_통신(monkeypatch, {"up": _몸(_원본())})
        읽은곳, 원래 = [], rs._목록_읽기
        monkeypatch.setattr(rs, "_목록_읽기", lambda 몸: (읽은곳.append(threading.get_ident()), 원래(몸))[1])

        async def go():
            await rs.fetch_naver_rank("상승률")
            return threading.get_ident()
        assert asyncio.run(go()) not in 읽은곳 and 읽은곳


def _줄(sym, price, volume, rate=1.0, cap=0):
    return {"symbol": sym, "name": sym, "market": "KOSPI", "price": price, "change": 0,
            "change_rate": rate, "volume": volume, "amount": price * volume, "market_cap": cap,
            "_종류": "stock", "_체결": None}


# ── 국내 순위 만들기 ─────────────────────────────────────────
def _네이버(monkeypatch, 페이지: dict, 불림: list | None = None, 장: str = "OPEN"):
    """fetch_naver_rank 를 가짜로 — 페이지가 통째로 비면 네이버가 막힌 것이다(장 상태도 못 받는다)."""
    async def 가짜(category):
        if 불림 is not None:
            불림.append(category)
        await asyncio.sleep(0)
        if not 페이지 and 장 == "OPEN":
            return [], ""
        return [dict(r) for r in 페이지.get(category, [])], 장
    monkeypatch.setattr(rs, "fetch_naver_rank", 가짜)
    monkeypatch.setattr(rs, "get_fdr_price", lambda s: {"shares": 1000})


def _페이지(배수: int = 1) -> dict:
    return {
        "시가총액": [_줄("005930.KS", 70_000 * 배수, 9_000_000), _줄("000660.KS", 200_000, 5_000_000)],
        "상승률":   [_줄("111111.KQ", 1_000, 100_000, 29.9), _줄("222222.KQ", 2_000, 50_000, 10.0)],
        "하락률":   [_줄("333333.KQ", 1_000, 100_000, -20.0)],
        "거래량":   [_줄("444444.KQ", 500, 90_000_000 * 배수)],
        "거래대금": [_줄("000660.KS", 200_000, 5_000_000), _줄("005930.KS", 70_000 * 배수, 9_000_000)],
        "신고가":   [_줄("222222.KQ", 2_000, 50_000, 10.0)],
        "신저가":   [_줄("333333.KQ", 1_000, 100_000, -20.0)],
    }


class Test국내_순위를_한꺼번에_만든다:
    def test_일곱_가지를_다_만들고_언제_순위인지_적는다(self, monkeypatch):
        페이지 = _페이지()
        체결 = int(time.time()) - 3600                       # 한 시간 전 체결이 마지막이다
        for 줄들 in 페이지.values():
            for r in 줄들:
                r["_체결"] = 체결
        _네이버(monkeypatch, 페이지)
        assert asyncio.run(rs.refresh_kr_rankings_from_naver())
        for c in ("시가총액", "상승률", "하락률", "거래량", "거래대금", "신고가", "신저가"):
            줄들 = cache.get(f"rank:kr:{c}")
            assert 줄들, f"{c} 를 안 만들었다"
            assert [r["rank"] for r in 줄들] == list(range(1, len(줄들) + 1))
            assert all(r["as_of"] == 체결 for r in 줄들), "쉬는 날에도 '지금 기준' 이라고 적는다"
            assert not [k for r in 줄들 for k in r if k.startswith("_")], "안에서만 쓰는 칸이 응답에 섞였다"

    def test_체결_시각을_모르면_받은_때를_적는다(self, monkeypatch):
        _네이버(monkeypatch, _페이지())
        전 = int(time.time())
        asyncio.run(rs.refresh_kr_rankings_from_naver())
        assert 전 <= cache.get("rank:kr:상승률")[0]["as_of"] <= time.time()

    def test_갱신할_때마다_새로_담는다(self, monkeypatch):
        """예전에는 처음 만든 거래대금 순위가 그 뒤로 계속 나갔다."""
        _네이버(monkeypatch, _페이지(1))
        asyncio.run(rs.refresh_kr_rankings_from_naver())
        첫번째 = cache.get("rank:kr:거래대금")[1]["price"]
        _네이버(monkeypatch, _페이지(100))
        asyncio.run(rs.refresh_kr_rankings_from_naver())
        assert (첫번째, cache.get("rank:kr:거래대금")[1]["price"]) == (70_000, 7_000_000)

    def test_분류마다_순위_번호가_따로다(self, monkeypatch):
        """같은 종목이 상승률 2위이면서 신고가 1위다 — 번호를 서로 덮어쓰지 않는다"""
        _네이버(monkeypatch, _페이지())
        asyncio.run(rs.refresh_kr_rankings_from_naver())
        상승 = {r["symbol"]: r["rank"] for r in cache.get("rank:kr:상승률")}
        신고 = {r["symbol"]: r["rank"] for r in cache.get("rank:kr:신고가")}
        assert (상승["222222.KQ"], 신고["222222.KQ"]) == (2, 1)

    def test_동시에_불러도_네이버에는_한_번만_묻는다(self, monkeypatch):
        불림: list = []
        _네이버(monkeypatch, _페이지(), 불림)

        async def 셋이_같이():
            await asyncio.gather(*(rs.refresh_kr_rankings_from_naver() for _ in range(3)))
        asyncio.run(셋이_같이())
        assert sorted(불림) == sorted(rs.NAVER_RANK_KINDS), f"겹쳐 물었다: {불림}"

    def test_일곱_목록을_한꺼번에_받는다(self, monkeypatch):
        """차례로 받으면 일곱 배가 걸린다 — 처음 여는 사람은 그동안 기다린다"""
        async def 느린(category):
            await asyncio.sleep(0.2)
            return [_줄("005930.KS", 70_000, 1)], "OPEN"
        monkeypatch.setattr(rs, "fetch_naver_rank", 느린)
        monkeypatch.setattr(rs, "get_fdr_price", lambda s: {"shares": 1000})
        t = time.perf_counter()
        asyncio.run(rs.refresh_kr_rankings_from_naver())
        assert time.perf_counter() - t < 0.6

    def test_하나도_못_받으면_있던_순위를_지우지_않는다(self, monkeypatch):
        cache.set("rank:kr:시가총액", [{"symbol": "OLD"}], 900)
        _네이버(monkeypatch, {})
        assert asyncio.run(rs.refresh_kr_rankings_from_naver()) is False
        assert cache.get("rank:kr:시가총액") == [{"symbol": "OLD"}]

    def test_하나만_못_받으면_그것만_지난_것을_둔다(self, monkeypatch):
        cache.set("rank:kr:하락률", [{"symbol": "OLD"}], 900)
        _네이버(monkeypatch, {c: r for c, r in _페이지().items() if c != "하락률"})
        assert asyncio.run(rs.refresh_kr_rankings_from_naver())
        assert cache.get("rank:kr:하락률") == [{"symbol": "OLD"}]
        assert cache.get("rank:kr:상승률")[0]["symbol"] == "111111.KQ"


class Test장_시작_전:
    """08~09시 — 네이버가 하루치를 비운다(상승·하락·거래량·거래대금 0줄, 시가총액은 등락이 모두 0)."""
    장전 = {"시가총액": [_줄("005930.KS", 70_000, 0, 0.0)]}

    def test_지난_장의_순위를_그대로_둔다(self, monkeypatch):
        for c in ("시가총액", "상승률"):
            cache.set(f"rank:kr:{c}", [{"symbol": "어제", "change_rate": 3.0}], 1)
        time.sleep(1.1)                                       # 만료 — 지난 값만 남았다
        _네이버(monkeypatch, self.장전, 장="PREOPEN")
        assert asyncio.run(rs.refresh_kr_rankings_from_naver())
        for c in ("시가총액", "상승률"):
            assert cache.get(f"rank:kr:{c}")[0]["symbol"] == "어제", "등락 0 짜리로 덮었다"
        assert not rs.국내갱신_막힘(), "비어 있는 것이 정상인데 막힌 것으로 쳤다"

    def test_아무것도_없으면_시가총액이라도_채운다(self, monkeypatch):
        _네이버(monkeypatch, self.장전, 장="PREOPEN")
        asyncio.run(rs.refresh_kr_rankings_from_naver())
        assert cache.get("rank:kr:시가총액")[0]["symbol"] == "005930.KS"
        assert cache.get("rank:kr:상승률") is None


# ── 마지막 국내 순위를 DB 에 남긴다 ───────────────────────────
@pytest.fixture
def 사진DB(tmp_path, monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app.db import database
    from app.models.stock import RankingSnapshot
    엔진 = create_engine(f"sqlite:///{tmp_path}/사진.db")
    RankingSnapshot.__table__.create(엔진)
    monkeypatch.setattr(database, "SessionLocal", sessionmaker(bind=엔진))
    monkeypatch.setattr(rs, "_국내사진_남기기", _진짜_국내사진_남기기)
    # 스레드로 쓰지 않고 그 자리에서 — 언제 써졌는지 기다리지 않게(이 모듈이 부르는 것만 바꾼다)
    monkeypatch.setattr(rs, "threading", types.SimpleNamespace(Thread=_바로, Lock=threading.Lock))
    _다시_뜬_서버()
    yield 엔진
    엔진.dispose()


_진짜_국내사진_남기기 = rs._국내사진_남기기


class _바로:
    def __init__(self, target, args=(), daemon=None):
        self.일 = lambda: target(*args)

    def start(self):
        self.일()


def _다시_뜬_서버():
    for c in rs.ALLOWED_CATEGORIES:
        cache.delete(f"rank:kr:{c}")
    rs._국내사진.update(불러옴=False, 실패때=-1e9, 남긴때=0.0, 남긴기준=0)


def _남은것(엔진) -> dict:
    from sqlalchemy.orm import Session
    from app.models.stock import RankingSnapshot
    with Session(엔진) as db:
        줄 = db.get(RankingSnapshot, "KR")
        return dict(줄.data) if 줄 else {}


class Test마지막_국내_순위를_남긴다:
    def test_서버가_다시_떠도_장_시작_전에_어제_순위가_보인다(self, 사진DB, monkeypatch):
        """서버가 잠들었다 깨면 메모리가 비고, 08~09시에는 네이버도 비어 있다"""
        _네이버(monkeypatch, _페이지())
        asyncio.run(rs.refresh_kr_rankings_from_naver())
        assert set(_남은것(사진DB)) == set(rs.ALLOWED_CATEGORIES)
        _다시_뜬_서버()
        _네이버(monkeypatch, Test장_시작_전.장전, 장="PREOPEN")
        asyncio.run(rs.refresh_kr_rankings_from_naver())
        assert [r["symbol"] for r in cache.get("rank:kr:상승률")] == ["111111.KQ", "222222.KQ"]
        assert cache.get("rank:kr:시가총액")[0]["change_rate"] == 1.0

    def test_장_시작_전_것은_남기지_않는다(self, 사진DB, monkeypatch):
        _네이버(monkeypatch, Test장_시작_전.장전, 장="PREOPEN")
        asyncio.run(rs.refresh_kr_rankings_from_naver())
        assert _남은것(사진DB) == {}

    def test_남긴_지_얼마_안_됐거나_체결이_그대로면_또_쓰지_않는다(self, 사진DB, monkeypatch):
        쓴것: list = []
        monkeypatch.setattr(rs, "_순위사진_쓰기", lambda 시장, 모두: 쓴것.append(시장))
        페이지 = _페이지()
        for 줄들 in 페이지.values():
            for r in 줄들:
                r["_체결"] = 1_766_471_400
        _네이버(monkeypatch, 페이지)
        asyncio.run(rs.refresh_kr_rankings_from_naver())
        asyncio.run(rs.refresh_kr_rankings_from_naver())            # 방금 썼다
        rs._국내사진["남긴때"] = 0.0
        asyncio.run(rs.refresh_kr_rankings_from_naver())            # 오래됐지만 마지막 체결이 같다
        assert 쓴것 == ["KR"]

    def test_DB_를_못_읽어도_순위는_나온다(self, 사진DB, monkeypatch):
        from app.db import database
        monkeypatch.setattr(database, "SessionLocal", lambda: (_ for _ in ()).throw(RuntimeError("DB 끊김")))
        _네이버(monkeypatch, _페이지())
        assert asyncio.run(rs.refresh_kr_rankings_from_naver())
        assert cache.get("rank:kr:상승률")


class Test시가총액_가격:
    def test_묵은_실시간_값으로_가격을_덮지_않는다(self, monkeypatch):
        """예전에는 지난 값(get_stale)까지 꺼내 덮었다 — 1분 전에 받은 가격을
        어제 가격으로 바꾸고, 등락률은 네이버 것 그대로였다."""
        cache.set("price:005930.KS", {"price": 60_000, "change_rate": -5.0}, 1)
        time.sleep(1.1)                                   # 만료 — 지난 값만 남는다
        _네이버(monkeypatch, _페이지())
        asyncio.run(rs.refresh_kr_rankings_from_naver())
        삼성 = next(r for r in cache.get("rank:kr:시가총액") if r["symbol"] == "005930.KS")
        assert 삼성["price"] == 70_000 and 삼성["change_rate"] == 1.0
        cache.delete("price:005930.KS")

    def test_신선한_실시간_값이면_가격과_등락을_같이_쓴다(self, monkeypatch):
        cache.set("price:005930.KS", {"price": 72_000, "change": 2_000, "change_rate": 2.86}, 60)
        _네이버(monkeypatch, _페이지())
        asyncio.run(rs.refresh_kr_rankings_from_naver())
        삼성 = next(r for r in cache.get("rank:kr:시가총액") if r["symbol"] == "005930.KS")
        assert (삼성["price"], 삼성["change_rate"]) == (72_000, 2.86)
        assert 삼성["market_cap"] == 72_000 * 1000          # 시총도 그 가격으로
        cache.delete("price:005930.KS")


# ── 순위를 여는 라우트 ─────────────────────────────────────────
class Test국내_순위_라우트:
    @pytest.fixture
    def D(self, monkeypatch):
        from app.api.routes import dashboard as D
        from app.services.market.kis_service import kis_service
        monkeypatch.setattr(kis_service, "get_top_movers",
                            lambda *a, **k: pytest.fail("KIS 를 불렀다"), raising=False)
        return D

    def _장(self, monkeypatch, 상태):
        monkeypatch.setattr("app.services.market.market_hours.kr_session", lambda *a, **k: 상태)

    def test_신선한_캐시가_있으면_아무것도_안_부른다(self, D, monkeypatch):
        cache.set("rank:kr:거래대금", [{"symbol": "A"}], 900)
        monkeypatch.setattr(rs, "fetch_naver_rank", lambda c: pytest.fail("네이버를 불렀다"))
        assert asyncio.run(D._get_kr_rankings("거래대금")) == [{"symbol": "A"}]

    def test_처음이면_네이버에서_새로_받아_준다(self, D, monkeypatch):
        """예전에는 KIS(최대 6초) → 전일 종가로 전 종목 훑기(최대 6초) 순이었다."""
        self._장(monkeypatch, "regular")
        _네이버(monkeypatch, _페이지())
        줄들 = asyncio.run(D._get_kr_rankings("거래대금"))
        assert [r["symbol"] for r in 줄들][:2] == ["000660.KS", "005930.KS"]

    def test_장중에_묵은_순위면_새로_받는_동안_기다린다(self, D, monkeypatch):
        self._장(monkeypatch, "regular")
        cache.set("rank:kr:시가총액", [{"symbol": "OLD"}], 1)
        time.sleep(1.1)
        _네이버(monkeypatch, _페이지())
        assert asyncio.run(D._get_kr_rankings("시가총액"))[0]["symbol"] != "OLD"

    def test_장이_닫혔으면_지난_순위를_곧바로_주고_뒤에서_새로_받는다(self, D, monkeypatch):
        self._장(monkeypatch, "closed")
        cache.set("rank:kr:시가총액", [{"symbol": "OLD"}], 1)
        time.sleep(1.1)
        _네이버(monkeypatch, _페이지())

        async def 열기():
            처음 = await D._get_kr_rankings("시가총액")
            for _ in range(20):                       # 배경 갱신이 돌 틈을 준다
                await asyncio.sleep(0)
            return 처음
        assert asyncio.run(열기()) == [{"symbol": "OLD"}]
        assert cache.get("rank:kr:시가총액")[0]["symbol"] != "OLD", "뒤에서 새로 받지 않았다"

    def test_네이버가_방금_막혔으면_장중이라도_기다리지_않는다(self, D, monkeypatch):
        """막혀 있는 동안 순위를 여는 사람마다 6초씩 세우지 않는다"""
        self._장(monkeypatch, "regular")
        _네이버(monkeypatch, {})
        asyncio.run(rs.refresh_kr_rankings_from_naver())        # 실패 — 막힘 표시
        assert rs.국내갱신_막힘()
        cache.set("rank:kr:상승률", [{"symbol": "OLD"}], 1)
        time.sleep(1.1)
        monkeypatch.setattr(rs, "fetch_naver_rank", lambda c: pytest.fail("또 물었다"))
        t = time.perf_counter()
        assert asyncio.run(D._get_kr_rankings("상승률")) == [{"symbol": "OLD"}]
        assert time.perf_counter() - t < 0.5
        monkeypatch.setattr(rs, "_국내갱신_실패", 0.0)

    def test_다시_받으면_막힘이_풀린다(self, monkeypatch):
        _네이버(monkeypatch, {})
        asyncio.run(rs.refresh_kr_rankings_from_naver())
        assert rs.국내갱신_막힘()
        _네이버(monkeypatch, _페이지())
        asyncio.run(rs.refresh_kr_rankings_from_naver())
        assert not rs.국내갱신_막힘()

    def test_네이버가_안_되면_지난_순위를_준다(self, D, monkeypatch):
        self._장(monkeypatch, "regular")
        cache.set("rank:kr:상승률", [{"symbol": "OLD"}], 1)
        time.sleep(1.1)
        _네이버(monkeypatch, {})
        assert asyncio.run(D._get_kr_rankings("상승률")) == [{"symbol": "OLD"}]

    def test_아무것도_없고_네이버도_안_되면_전일_종가로라도(self, D, monkeypatch):
        self._장(monkeypatch, "regular")
        _네이버(monkeypatch, {})
        monkeypatch.setattr(rs, "get_kr_rankings", lambda c: [{"symbol": "FDR"}])
        assert asyncio.run(D._get_kr_rankings("거래량")) == [{"symbol": "FDR"}]

    def test_서버가_막_떴으면_남겨_둔_순위를_먼저_깐다(self, D, monkeypatch):
        """장이 닫혀 있으면 네이버를 기다리지 않고 곧바로 — 뒤에서 새로 받는다"""
        self._장(monkeypatch, "closed")
        monkeypatch.setattr(rs, "국내순위_사진_불러오기",
                            lambda: cache.set("rank:kr:상승률", [{"symbol": "어제"}], 1) or True)
        _네이버(monkeypatch, {})
        assert asyncio.run(D._get_kr_rankings("상승률")) == [{"symbol": "어제"}]

    def test_몇_종목뿐이면_순위를_만들지_않는다(self, monkeypatch):
        """전일 종가 표가 비어 있으면 방금 누가 본 두세 종목만 값이 있다 — 그걸로 '1위·2위' 두 줄짜리 순위가 섰다"""
        monkeypatch.setattr(rs, "_build_all_kr_rows",
                            lambda: [{"symbol": "A", "price": 1, "volume": 5}, {"symbol": "B", "price": 2, "volume": 3}])
        assert rs.get_kr_rankings("거래량") == []
        assert cache.get("rank:kr:거래량") is None

    def test_전일_종가_대체_순위는_오래_담아_두지_않는다(self, D, monkeypatch):
        """오래 담아 두면 네이버가 돌아와도 그동안 어제 순위를 낸다."""
        monkeypatch.setattr(rs, "_build_all_kr_rows",
                            lambda: [{"symbol": f"A{i}", "price": 1, "volume": i} for i in range(rs.KR_MIN_ROWS)])
        rs.get_kr_rankings("거래량")
        남은수명 = cache._store["rank:kr:거래량"][1] - time.time()
        assert 0 < 남은수명 <= 120

    def test_화면이_보는_50줄까지만_보낸다(self, D, monkeypatch):
        cache.set("rank:kr:거래량", [{"symbol": f"S{i}"} for i in range(100)], 900)
        cache.set("rank:us:거래량", [{"symbol": f"U{i}"} for i in range(100)], 900)
        assert len(asyncio.run(D.kr_rankings("거래량"))) == 50
        assert len(asyncio.run(D.us_rankings("거래량"))) == 50


# ── 해외: 한 장의 값끼리만 견준다 ─────────────────────────────
def _장시각(y, m, d, h=15, mi=59) -> int:
    return int(datetime(y, m, d, h, mi, tzinfo=뉴욕).timestamp())


def _미국줄(sym, rate, t, cap=10**9, volume=1000):
    return {"symbol": sym, "name": sym, "price": 10.0, "change": 0.1, "change_rate": rate,
            "volume": volume, "amount": 10.0 * volume, "market_cap": cap, "regular_time": t}


class Test해외는_한_장끼리만:
    어제 = _장시각(2026, 10, 6)
    오늘 = _장시각(2026, 10, 7, 11, 30)

    def test_어제_오른_종목이_오늘_상승률에_섞이지_않는다(self):
        줄들 = ([_미국줄("YDAY", 80.0, self.어제)]
              + [_미국줄(f"T{i}", 1.0 + i / 100, self.오늘) for i in range(rs.US_SESSION_MIN_ROWS)])
        out = rs._sort_us(줄들, "상승률")
        assert "YDAY" not in [r["symbol"] for r in out]
        assert out[0]["symbol"] == f"T{rs.US_SESSION_MIN_ROWS - 1}"

    def test_오늘_장이_막_열려_몇_개뿐이면_어제_장으로만_줄_세운다(self):
        줄들 = ([_미국줄("NOW", 5.0, self.오늘)]
              + [_미국줄(f"Y{i}", 1.0 + i / 100, self.어제) for i in range(rs.US_SESSION_MIN_ROWS)])
        out = [r["symbol"] for r in rs._sort_us(줄들, "상승률")]
        assert "NOW" not in out and len(out) == rs.US_SESSION_MIN_ROWS

    def test_체결_시각을_모르면_거르지_않는다(self):
        줄들 = [dict(_미국줄(f"S{i}", float(i), 0)) for i in range(5)]
        assert len(rs._sort_us(줄들, "상승률")) == 5

    def test_시가총액은_장을_가리지_않는다(self):
        줄들 = ([_미국줄("BIG", 0.0, self.어제, cap=3 * 10**12)]
              + [_미국줄(f"T{i}", 1.0, self.오늘) for i in range(rs.US_SESSION_MIN_ROWS)])
        assert rs._sort_us(줄들, "시가총액")[0]["symbol"] == "BIG"

    def test_언제_장의_값인지_적는다(self):
        out = rs._sort_us([_미국줄("A", 1.0, self.오늘)], "시가총액")
        assert out[0]["as_of"] == self.오늘

    def test_정렬해_둔_순위의_수명은_안전망일_뿐이다(self, monkeypatch):
        """표가 바뀌면 그 자리에서 다시 만든다. 그 길이 빠져도 5분 안에는 표에서
        다시 줄 세운다 — 예전에는 15분이었고 만료돼도 지난 것을 계속 꺼내 줬다."""
        표 = [_미국줄(f"T{i}", float(i), self.오늘) for i in range(rs.US_MIN_ROWS)]
        monkeypatch.setattr(rs, "_build_us_rows", lambda: 표)
        rs.get_us_rankings("상승률")
        남은수명 = cache._store["rank:us:상승률"][1] - time.time()
        assert 0 < 남은수명 <= 300

    def test_표를_한_번_풀어_일곱_가지를_함께_만든다(self, monkeypatch):
        """해외 탭을 열면 다섯 탭을 한꺼번에 미리 받는다. 분류마다 표(6천 줄)를
        다시 풀면 0.15 CPU 에서 그게 겹친다."""
        표 = [_미국줄(f"T{i}", float(i), self.오늘, volume=i + 1) for i in range(rs.US_MIN_ROWS)]
        불림 = []
        monkeypatch.setattr(rs, "_build_us_rows", lambda: 불림.append(1) or 표)
        for c in ("시가총액", "상승률", "하락률", "거래대금", "거래량"):
            assert rs.get_us_rankings(c)
        assert len(불림) == 1, f"표를 {len(불림)}번 풀었다"

    def test_순위표를_만들_때_체결_시각을_싣는다(self):
        """시세 캐시에서 표를 만들 때 체결 시각이 빠지면 장 가르기가 통째로 꺼진다"""
        cache.set("price:AAPL", {"symbol": "AAPL", "name": "Apple", "price": 230.0,
                                 "change_rate": 1.0, "volume": 1, "market_cap": 1,
                                 "regular_time": self.오늘}, 60)
        줄 = next(r for r in rs._us_rows_from_cache() if r["symbol"] == "AAPL")
        assert 줄["regular_time"] == self.오늘
        cache.delete("price:AAPL")

    def test_정렬할_때_표의_줄을_건드리지_않는다(self):
        표 = [_미국줄(f"T{i}", float(i), self.오늘) for i in range(3)]
        rs._sort_us(표, "상승률")
        assert all("rank" not in r for r in 표)


class Test야후_체결시각:
    def test_마지막_체결_시각을_받아_온다(self):
        from app.services.market import price_fetcher as P
        assert "regularMarketTime" in P._YF_QUOTE_FIELDS
        out = P._parse_yf_quotes([{"symbol": "AAPL", "regularMarketPrice": 230.0,
                                   "regularMarketTime": 1_791_000_000}])
        assert out["AAPL"]["regular_time"] == 1_791_000_000

    def test_없으면_0(self):
        from app.services.market import price_fetcher as P
        out = P._parse_yf_quotes([{"symbol": "AAPL", "regularMarketPrice": 230.0}])
        assert out["AAPL"]["regular_time"] == 0


class Test장중에도_표를_채운다:
    def test_인기_S_P500_갱신이_곧바로_표에_쌓인다(self, monkeypatch):
        from app.services import scheduler as S
        from app.core.config import settings
        monkeypatch.setattr(settings, "FINNHUB_API_KEY", "", raising=False)
        cache.set("rank:us:상승률", [{"symbol": "OLD"}], 900)

        async def 가짜(심볼들):
            return {s: {"symbol": s, "name": s, "price": 100.0, "change_rate": 1.0, "volume": 1,
                        "market_cap": 10**9, "regular_time": 1} for s in 심볼들}
        monkeypatch.setattr(S, "fetch_yf_quotes", 가짜)

        async def 안기다림(*a, **k):
            return None
        monkeypatch.setattr(S.asyncio, "sleep", 안기다림)
        asyncio.run(S.refresh_us_stocks())
        표 = cache.get(rs.US_ROWS_CK) or []
        assert len(표) >= rs.US_MIN_ROWS, "받은 값이 표에 안 쌓였다"
        새순위 = cache.get("rank:us:상승률")
        assert 새순위 and 새순위[0]["symbol"] != "OLD", "정렬해 둔 옛 순위가 그대로다"

    def test_장이_열려_있어도_전종목을_이어_훑는다(self):
        import ast
        import inspect
        import textwrap
        from app.services import scheduler as S
        본문 = ast.unparse(ast.parse(textwrap.dedent(inspect.getsource(S.periodic_refresh))))
        자리 = 본문[본문.index("미국닫힘 ="):본문.index("_미국순위표_돌리기()")]
        assert "not 미국닫힘" in 자리, "장중에 훑는 자리가 없다"
        assert "refresh_us_rows()" in inspect.getsource(S._미국순위표_돌리기)
