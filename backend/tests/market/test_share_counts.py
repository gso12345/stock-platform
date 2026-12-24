"""해외 종목의 주식 수(시가총액) · 배당 · 순이익 단위 — 나스닥 목록과 네이버 목록을 맞대어 고른다.

2026-11-20 에 8:1 로 쪼갠 샌디스크가 한 달이 지나도록 121억 달러(실제 970억)로 나왔다. 나스닥 목록이 옛 주식 수를 주는데
운영의 해외 시가총액은 그 수 × 시세뿐이었다. 여기 쓴 수들은 2026-12-24 에 받은 진짜 값이다. 바깥은 부르지 않는다."""
import time
from datetime import datetime, timezone

import numpy as np
import pandas as pd
import pytest

from app.core import health
from app.services.listings import naver_world as N
from app.services.market import share_counts as J
from app.services.screening import service as S
from app.services.screening import sources, store
from app.services.screening.table.build import 만들기
from app.services.screening.table.history import 원천표
from app.services.screening.table.corrections import 주식수_고침, 주식수_채움
from helpers import 한몸

R = 한몸("app.services.market.ranking_service")

없음 = float("nan")


# ── 규칙 ─────────────────────────────────────────────────────
def 골라(나스닥, 네이버, 미국=True, 형제=False, 장부=없음, 더센곳=False):
    수 = J.고르기(*(np.array([v], dtype=float) for v in (나스닥, 네이버)), 미국=np.array([미국]), 형제=np.array([형제]),
               장부=np.array([장부], dtype=float), 더센곳=np.array([더센곳]))[0]
    return "네이버" if 수 == 네이버 else "나스닥" if 수 == 나스닥 else None


class Test고르기:
    def test_네이버가_더_많으면_네이버_미국이든_해외든_여러_종류든(self):
        assert 골라(19.4e6, 154.8e6) == "네이버", "샌디스크 — 8:1 로 쪼갠 뒤 나스닥이 옛 수"
        assert 골라(118e6, 445e6) == "네이버", "인터랙티브브로커스 — 나스닥이 A 만 셌다"
        assert 골라(45.8e6, 183.5e6, 미국=False) == "네이버", "엠브라에르 4:1"
        assert 골라(2.1e6, 8.1e6, 형제=True) == "네이버", "세네카푸즈 5:1 — 여러 종류가 상장됐어도"
        assert 골라(100.0, 109.0) == "나스닥" and 골라(100.0, 111.0) == "네이버"

    def test_네이버가_적으면_미국_회사만_네이버(self):
        assert 골라(1467e6, 977e6) == "네이버", "몬스터 베버리지"
        assert 골라(6444e6, 3718e6, 미국=False) == "나스닥", "페트로브라스 — 네이버는 보통주 ADR 만 센다"
        assert 골라(100.0, 91.0) == "나스닥" and 골라(100.0, 89.0) == "네이버"

    def test_여러_종류가_상장된_회사는_네이버가_적어도_나스닥(self):
        assert 골라(12100e6, 6560e6, 형제=True) == "나스닥", "알파벳 — 네이버는 A 만"
        assert 골라(196e6, 19.6e6, 형제=True) == "나스닥", "유홀 — 10분의 1 이라도"

    def test_장부의_주식_수가_나스닥_쪽이면_나스닥(self):
        assert 골라(71.6e6, 40.7e6, 장부=69.5e6) == "나스닥", "투시롤 — 상장 안 한 B 가 있다"
        assert 골라(193e6, 124e6, 장부=149e6) == "나스닥", "차터 — 네이버 쪽에 조금 가깝지만 여유 안이다"
        assert 골라(100.0, 50.0, 장부=52.0) == "네이버"
        assert 골라(19.4e6, 154.8e6, 장부=19.0e6) == "네이버", "쪼개기 전 회계연도의 장부는 옛 수다 — 많을 때는 안 본다"

    def test_훨씬_적으면_해외도_네이버(self):
        assert 골라(380e9, 4.05e9, 미국=False) == "네이버", "인포시스 — 나스닥이 루피로 셌다"
        assert 골라(500e6, 110e6, 미국=False) == "나스닥", "KT — 5분의 1 까지는 ADR 을 한 종류만 센 것일 수 있다"

    def test_의결권_주식까지_센_곳은_손으로_적었다(self):
        assert 골라(238e6, 180e6, 미국=False, 더센곳=True) == "네이버"
        assert {"RACE", "ONON", "KLAR", "WSE"} == J.나스닥이_더_센_곳

    def test_한쪽만_알면_그것_둘_다_모르면_모름(self):
        assert 골라(없음, 5e6) == "네이버" and 골라(5e6, 없음) == "나스닥" and 골라(없음, 없음) is None
        assert 골라(5e6, 0.0) == "나스닥", "0 은 주식 수가 아니다"

    def test_네이버의_칸_뜻이_통째로_바뀌면_안_쓴다(self):
        """시가총액이 천 달러 단위로 바뀌거나 원으로 오면 수천 종목이 한꺼번에 틀린다"""
        n = np.full(J.견줄수, 100.0)
        아님, 모름 = np.zeros(len(n), dtype=bool), np.full(len(n), np.nan)
        쓸 = dict(미국=~아님, 형제=아님, 장부=모름, 더센곳=아님)
        assert (J.고르기(n, n * 1380, **쓸) == n).all() and (J.고르기(n, n / 1000, **쓸) == n).all()
        쪼갬 = n.copy()
        쪼갬[:5] = 800.0
        assert J.고르기(n, 쪼갬, **쓸)[:6].tolist() == [800.0] * 5 + [100.0], "몇 곳만 다르면 그곳만"
        assert (J.고르기(n[1:], n[1:] * 1380, **{k: v[1:] for k, v in 쓸.items()}) != n[1:]).all(), "견줄 곳이 적으면 못 가린다"


def test_여러종류는_이름과_티커가_다_같은_회사여야():
    이름 = {"GOOGL": "Alphabet Inc. - Class A Common Stock", "GOOG": "Alphabet Inc. - Class C Capital Stock",
           "BBD": "Banco Bradesco Sa American Depositary Shares", "BBDO": "Banco Bradesco Sa American Depositary Shares",
           "AAPL": "Apple Inc. - Common Stock", "FBP": "First BanCorp. New Common Stock",
           "ZZZ": "First BanCorp. Common Stock", "NONE": None, "NAN": 없음}
    assert J.여러종류(이름) == {"GOOGL", "GOOG", "BBD", "BBDO"}


# ── 네이버 목록 ────────────────────────────────────────────────
def 네줄(티커, 시총, 시세, 배당="0.00", 준때=None, 돈="USD", 이름="회사"):
    return {"stockName": 이름, "symbolCode": 티커, "marketValueRaw": 시총, "closePriceRaw": 시세, "dividend": 배당,
            "dividendPayAt": 준때, "currencyType": {"code": 돈}}


class Test네이버목록:
    지금 = datetime(2026, 12, 24, tzinfo=timezone.utc)

    def test_주식_수는_시가총액을_시세로_나눈_것_배당은_1년_주당(self):
        쪽 = {"stocks": [네줄("AAPL", "4959833716600", "341.30", "1.08", "2026-11-16T21:00:00Z"),
                        네줄("BRK.B", "1,000", "10"), 네줄("ABR PRD", "5", "1")]}
        값 = N.쪽_값들(쪽, self.지금)
        assert set(값) == {"AAPL", "BRK-B"}, "우선주(티커 꼴이 아니다)는 뺀다"
        assert 값["AAPL"] == (pytest.approx(14.532e9, rel=1e-3), 1.08) and 값["BRK-B"] == (100.0, 0.0)

    def test_달러가_아니거나_모르는_값은_비운다(self):
        쪽 = {"stocks": [네줄("KRW", "100", "10", "1", 돈="KRW"), 네줄("ZERO", "0", "10"), 네줄("NOPX", "5", None, "-"),
                        {"stockName": "옛 꼴", "symbolCode": "OLD"}]}
        assert N.쪽_값들(쪽, self.지금) == {"KRW": (None, None), "ZERO": (None, 0.0), "NOPX": (None, None),
                                        "OLD": (None, None)}

    def test_마지막으로_준_지_400일이_지난_배당은_그만둔_것(self):
        쪽 = {"stocks": [네줄("TV", "9", "3", "0.17", "2025-06-12T20:00:00Z"), 네줄("OK", "9", "3", "0.17", "2025-12-18T20:00:00Z"),
                        네줄("NEXT", "9", "3", "0.17", "2027-02-01T20:00:00Z"), 네줄("NODATE", "9", "3", "0.17")]}
        assert {t: d for t, (_, d) in N.쪽_값들(쪽, self.지금).items()} == {"TV": 0.0, "OK": 0.17, "NEXT": 0.17, "NODATE": 0.17}

    @staticmethod
    def _웹(monkeypatch, 쪽):
        class 답:
            def __init__(self, j): self.j, self.status_code = j, 200 if j is not None else 500
            def json(self): return self.j

        class 웹:
            def __init__(self, **kw): pass
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def get(self, url, params): return 답(쪽(url.split("/")[-2], params["page"]))
        monkeypatch.setattr(N.httpx, "Client", 웹)
        monkeypatch.setattr(N.time, "sleep", lambda s: None)
        monkeypatch.setattr(N, "최소이름수", 2)

    def test_한글_이름이_없는_쪽이_끼어도_끝까지_읽는다(self, monkeypatch):
        쪽들 = {1: [네줄("AA", "10", "1")], 2: [네줄("BB", "20", "1", 이름="No Hangul")], 3: [네줄("CC", "30", "1", "0.5", "2099-01-01")]}
        self._웹(monkeypatch, lambda 거래소, 쪽: {"stocks": 쪽들.get(쪽, []) if 거래소 == "NASDAQ" else []})
        assert N.받기() == {"names": {"AA": "회사", "CC": "회사"}, "shares": {"AA": 10.0, "BB": 20.0, "CC": 30.0},
                         "dps": {"AA": 0.0, "BB": 0.0, "CC": 0.5}}

    def test_먼저_온_거래소의_것을_쓰고_한_거래소가_막혀도_나머지는(self, monkeypatch):
        def 쪽(거래소, n):
            return None if 거래소 in ("NASDAQ", "etf") else {"stocks": [네줄("AA", "10" if 거래소 == "NYSE" else "99", "1"),
                                                                      네줄(거래소[:2], "7", "1")]}
        self._웹(monkeypatch, 쪽)
        assert N.받기()["shares"] == {"AA": 10.0, "NY": 7.0, "AM": 7.0}

    def test_ETF_는_따로_있는_목록에서_60곳씩(self, monkeypatch):
        """ETF 목록은 한 쪽 60곳까지만 주고(100 이면 400), 시세를 글자로만 준다. 받은 모양 그대로다(2026-12-24)"""
        ETF = {"stockName": "Schwab US Dividend Equity ETF", "symbolCode": "SCHD", "reutersCode": "SCHD.K", "closePrice": "34.50",
               "marketValueRaw": "123714407460", "dividend": "1.06", "dividendPayAt": "2026-12-14T21:00:00Z", "currencyType": {"code": "USD"}}
        본: list = []
        monkeypatch.setattr(N, "ETF쪽크기", 1)

        def 쪽(거래소, n):
            본.append((거래소, n))
            if 거래소 == "etf":
                return {"etfs": [ETF] if n == 1 else [{**ETF, "symbolCode": "AA", "marketValueRaw": "9"}] if n == 2 else []}
            return {"stocks": [네줄("AA", "10", "1"), 네줄("BB", "20", "1")] if n == 1 else []}
        self._웹(monkeypatch, 쪽)
        r = N.받기()
        assert r["shares"]["SCHD"] == pytest.approx(3.586e9, rel=1e-3) and r["dps"]["SCHD"] == 1.06
        assert r["shares"]["AA"] == 10.0, "같은 티커면 주식 것"
        assert r["names"] == {"AA": "회사", "BB": "회사"}, "ETF 이름은 영문이라 안 쓴다"
        assert [n for 곳, n in 본 if 곳 == "etf"] == [1, 2, 3] and N.ETF주소.endswith("/etf/marketValue")

    def test_ETF_목록이_막혀도_주식_것은_산다(self, monkeypatch):
        self._웹(monkeypatch, lambda 거래소, n: None if 거래소 == "etf" else {"stocks": [네줄("AA", "10", "1"), 네줄("BB", "20", "1")]})
        assert N.받기()["shares"] == {"AA": 10.0, "BB": 20.0}

    def test_원천은_이름과_함께_판을_달고_못_받으면_None(self, monkeypatch):
        받음 = {"names": {"A": "에이"}, "shares": {"A": 1.0}, "dps": {}}
        monkeypatch.setattr(N, "받기", lambda: 받음)
        값 = sources.미국_한글이름()
        assert (값["rows"], 값["shares"], 값["dps"], 값["v"]) == ({"A": "에이"}, {"A": 1.0}, {}, sources.네이버목록_판)
        assert "주식 수 1종목" in str(health.snapshot())
        monkeypatch.setattr(N, "받기", dict)
        assert sources.미국_한글이름() is None


# ── 스크리닝 표 ────────────────────────────────────────────────
def 네표(shares=None, dps=None):
    return pd.DataFrame({"shares": pd.Series(shares or {}, dtype=float), "dps": pd.Series(dps or {}, dtype=float)})


def 줄(symbol, price, market_cap=None, country="United States", 상장이름=None, **더):
    return {"symbol": symbol, "price": price, "market_cap": market_cap, "country": country, "_상장이름": 상장이름, **더}


#: 상한(셋째로 큰 미국 회사의 두 배)을 내는 큰 회사들
_큰곳 = [줄("AAPL", 340.0, 5.0e12), 줄("NVDA", 140.0, 3.4e12), 줄("MSFT", 460.0, 3.4e12)]


def 지은(기초, 네이버=None, sec=None, 풍부=(), **원천):
    if sec:
        원천["us_sec"] = 원천표("us_sec", sec)
    return 만들기("US", _큰곳 + list(기초), list(풍부), {"us_nv": 네이버, **원천})


class Test표_시가총액:
    쪼갠 = [줄("SPLT", 100.0, 1.0e9)]                         # 나스닥은 아직 1천만 주
    장부 = {"SPLT": {"earnings": 4.0e8, "eps": 40.0, "revenue": 2.0e9, "equity": 1.0e9}}

    def test_쪼갠_회사의_시가총액과_EPS_PER_PBR_PSR_이_함께_고쳐진다(self):
        옛, 새 = 지은(self.쪼갠, None, self.장부).한줄("SPLT"), 지은(self.쪼갠, 네표({"SPLT": 8.0e7}), self.장부).한줄("SPLT")
        assert (옛["market_cap"], 옛["per"], 옛["pbr"]) == (1.0e9, 2.5, 1.0)
        assert (새["market_cap"], 새["eps"], 새["per"], 새["pbr"], 새["ps_ratio"]) == (8.0e9, 5.0, 20.0, 8.0, 4.0)

    def test_고친_곳과_채운_곳을_적는다(self):
        표 = 지은(self.쪼갠 + [줄("FUND", 20.0), 줄("SAME", 10.0, 1.0e9)], 네표({"SPLT": 8.0e7, "FUND": 5.0e7, "SAME": 1.001e8}))
        assert 표.시총바꿈 == {"SPLT": 주식수_고침, "FUND": 주식수_채움}
        assert 표.한줄("FUND")["market_cap"] == 1.0e9 and 표.한줄("SAME")["market_cap"] == 1.0e9

    def test_종목별_야후_줄이_준_시가총액이_먼저(self):
        야후 = [{"symbol": "SPLT", "price": 100.0, "market_cap": 6.0e9}, {"symbol": "NOCAP", "price": 10.0}]
        표 = 지은(self.쪼갠 + [줄("NOCAP", 10.0, 1.0e8)], 네표({"SPLT": 8.0e7, "NOCAP": 4.0e7}), 풍부=야후)
        assert 표.한줄("SPLT")["market_cap"] == 6.0e9 and 표.한줄("NOCAP")["market_cap"] == 4.0e8
        assert 표.시총바꿈 == {"NOCAP": 주식수_고침}

    def test_가장_큰_회사들의_두_배를_넘는_네이버_값은_안_쓴다(self):
        표 = 지은([줄("BADFX", 100.0, 1.0e10), 줄("BLANK", 100.0)], 네표({"BADFX": 1.38e11, "BLANK": 7.0e10}))
        assert 표.한줄("BADFX")["market_cap"] == 1.0e10 and 표.한줄("BLANK").get("market_cap") is None and not 표.시총바꿈

    def test_장부는_미국_회사만_본다(self):
        기초 = [줄("TR", 36.0, 2.58e9), 줄("CDN", 36.0, 2.58e9, "Canada"), 줄("ADRX", 36.0, 2.58e9)]
        장부 = {"earnings": 1.0e8, "eps": 1.44}                  # 6,944만 주 — 나스닥 쪽
        표 = 지은(기초, 네표({s: 4.07e7 for s in ("TR", "CDN", "ADRX")}), {"TR": 장부, "ADRX": {**장부, "foreign": 1}})
        assert 표.한줄("TR")["market_cap"] == 2.58e9 and 표.한줄("CDN")["market_cap"] == 2.58e9
        assert 표.한줄("ADRX")["market_cap"] == round(4.07e7 * 36), "원주 1주의 EPS 로는 못 견준다"

    def test_여러_종류가_상장된_회사는_상장_이름으로(self):
        기초 = [줄("GOOGL", 290.0, 3.5e12, 상장이름="Alphabet Inc. - Class A Common Stock"),
              줄("GOOG", 291.0, 3.5e12, 상장이름="Alphabet Inc. - Class C Capital Stock")]
        표 = 지은(기초, 네표({"GOOGL": 6.56e9, "GOOG": 5.4e9}))
        assert 표.한줄("GOOGL")["market_cap"] == 3.5e12 and not 표.시총바꿈

    def test_형제_주식의_줄이_아직_없어도_상장_명단으로_안다(self, monkeypatch):
        """서버가 뜬 직후에는 줄이 차례로 찬다 — 유홀 보통주만 먼저 오면 네이버의 적은 수(10분의 1)로 바뀌었다"""
        기초 = [줄("UHAL", 51.0, 1.0e10, 상장이름="U-Haul Holding Company Common Stock")]
        명단 = {"UHAL": "U-Haul Holding Company Common Stock", "UHAL-B": "U-Haul Holding Company Series N Non-Voting Common Stock"}
        네 = 네표({"UHAL": 1.96e7})
        assert 지은(기초, 네, us_names=명단).한줄("UHAL")["market_cap"] == 1.0e10
        assert 지은(기초, 네).한줄("UHAL")["market_cap"] == 9.996e8, "명단이 없으면 모른다"
        # 서비스가 그 명단을 넘긴다
        ts = 한몸("app.services.listings.ticker_service")
        monkeypatch.setattr(ts, "get_us_db", lambda: [{"s": s, "n": n} for s, n in 명단.items()])
        받은 = {}
        monkeypatch.setattr(S, "만들기", lambda 시장, 기초, 풍부, 원천: 받은.update(원천) or 만들기(시장, 기초, 풍부, 원천))
        monkeypatch.setattr(S, "기초줄", lambda 시장: _큰곳)
        monkeypatch.setattr(S, "_표", {})
        monkeypatch.setattr(S, "_표판", {})
        S._짓기("US", [], (0, 0, 0))
        assert 받은["us_names"] == 명단

    def test_다른_돈으로_센_해외_회사도_네이버로_고치고_닻도_그_수로(self):
        """인포시스 — 나스닥 목록이 루피로 4.5조라 스크리닝 2위였다. 닻(나스닥 주식 수)까지 그대로면 고친 값을 되돌린다"""
        기초 = [줄("INFY", 12.0, 4.5253e12, "India")]
        장부 = {"INFY": {"revenue": 2.0e10, "earnings": 3.3e9, "fin_fx": "INR", "foreign": 1}}
        for 장부표, 환율 in ((None, None), (장부, None), (장부, 원천표("us_fx", {"INR": {"usd": 0.0105}}))):
            표 = 지은(기초, 네표({"INFY": 4.05e9}), 장부표, us_shares={"INFY": 4.5253e12 / 12}, us_fx=환율)
            assert 표.한줄("INFY")["market_cap"] == 4.86e10 and 표.시총바꿈 == {"INFY": 주식수_고침}

    def test_네이버_목록이_없거나_시세를_모르면_그대로(self):
        assert 지은(self.쪼갠).한줄("SPLT")["market_cap"] == 1.0e9
        assert not 지은(self.쪼갠).시총바꿈
        표 = 지은([줄("NOPX", None, 1.0e9)], 네표({"NOPX": 8.0e7}))
        assert 표.한줄("NOPX")["market_cap"] == 1.0e9 and not 표.시총바꿈

    def test_국내_표에는_쓰지_않는다(self):
        표 = 만들기("KR", [{"symbol": "005930", "price": 100.0, "market_cap": 1.0e9}], [], {"us_nv": 네표({"005930": 8.0e7})})
        assert 표.한줄("005930")["market_cap"] == 1.0e9


class Test표_배당:
    def test_네이버가_SEC_의_지난_회계연도보다_먼저(self):
        기초 = [줄("HXL", 80.0, 6.0e9), 줄("WHR", 25.0, 1.4e9), 줄("ONLY", 50.0, 1.0e9)]
        표 = 지은(기초, 네표(dps={"HXL": 0.72, "WHR": 0.0}), {"HXL": {"dps": 70.0}, "WHR": {"dps": 6.2}, "ONLY": {"dps": 1.0}})
        assert 표.한줄("HXL")["dividend_yield"] == 0.9 and 표.한줄("ONLY")["dividend_yield"] == 2.0
        assert 표.한줄("WHR")["dividend_yield"] == 0.0, "월풀은 배당을 그만뒀다 — SEC 에는 지난해 것이 남아 24.8% 였다"

    def test_해외_회사의_0은_모르는_것(self):
        기초 = [줄("AZN", 176.0, 2.7e11, "United Kingdom"), 줄("ACGL", 90.0, 3.0e10, "Bermuda"), 줄("RY", 170.0, 2.4e11, "Canada")]
        표 = 지은(기초, 네표(dps={"AZN": 0.0, "ACGL": 0.0, "RY": 4.96}), {"ACGL": {"dps": 1.8}})
        assert 표.한줄("AZN").get("dividend_yield") is None
        assert 표.한줄("ACGL")["dividend_yield"] == 2.0 and 표.한줄("RY")["dividend_yield"] == 2.92

    def test_시세의_절반을_넘는_배당은_어느_쪽_것이든_안_쓴다(self):
        기초 = [줄("GMEX", 0.5, 1.0e6), 줄("HMR", 1.0, 1.0e8), 줄("BOTH", 10.0, 1.0e8), 줄("EDGE", 10.0, 1.0e8)]
        표 = 지은(기초, 네표(dps={"GMEX": 3.8, "BOTH": 30.0, "EDGE": 5.0}), {"HMR": {"dps": 50000.0}, "BOTH": {"dps": 1.0}})
        assert 표.한줄("GMEX").get("dividend_yield") is None and 표.한줄("HMR").get("dividend_yield") is None
        assert 표.한줄("BOTH")["dividend_yield"] == 10.0 and 표.한줄("EDGE")["dividend_yield"] == 50.0

    def test_종목별_야후_줄이_있으면_그것(self):
        표 = 지은([줄("KO", 90.0, 4.0e11)], 네표(dps={"KO": 2.12}), {"KO": {"dps": 1.94}},
                 풍부=[{"symbol": "KO", "price": 90.0, "dividend_yield": 2.27}])
        assert 표.한줄("KO")["dividend_yield"] == 2.27


class Test해외_ETF:
    """SCHD·JEPI 의 배당·시가총액이 비고 SPY 배당이 0.77%(실제 1.08%)였다 — 야후 요약이 막힌 서버라서. 네이버 ETF 목록으로"""

    @staticmethod
    def _표(기초, 네이버, 풍부=()):
        return 만들기("ETF", [{"market": "ETF", "currency": "USD", **r} for r in 기초], list(풍부), {"us_nv": 네이버})

    def test_주식_수와_분배금으로_낸다(self):
        표 = self._표([{"symbol": "SCHD", "price": 34.5, "volume": 1.0e7}, {"symbol": "IBIT", "price": 26.0, "volume": 1.0e7},
                     {"symbol": "NEW", "price": 10.0, "volume": 5.0}], 네표({"SCHD": 3.586e9, "IBIT": 1.234e9}, {"SCHD": 1.06, "IBIT": 0.0}))
        r = 표.한줄("SCHD")
        assert r["market_cap"] == pytest.approx(1.237e11, rel=1e-3) and r["dividend_yield"] == 3.07 and r["dividend_rate"] == 1.06
        assert 표.한줄("IBIT")["dividend_yield"] == 0.0, "안 주는 곳은 0"
        assert 표.한줄("NEW").get("market_cap") is None and 표.한줄("NEW").get("dividend_yield") is None
        assert [r["symbol"] for r in 표.결과({}, "", "market_cap", True, 0, 3)[0]] == ["SCHD", "IBIT", "NEW"]

    def test_묵은_야후_줄보다_먼저_다만_열_배_넘게_적으면_야후(self):
        풍부 = [{"symbol": "SPY", "market": "ETF", "price": 732.0, "market_cap": 7.8e11, "dividend_yield": 0.77, "dividend_rate": 5.66, "beta": 1.0},
              {"symbol": "DLCU", "market": "ETF", "price": 47.0, "market_cap": 1.38e10}]
        표 = self._표([], 네표({"SPY": 1.079e9, "DLCU": 550000.0}, {"SPY": 7.93}), 풍부)
        r = 표.한줄("SPY")
        assert r["dividend_yield"] == 1.08 and r["dividend_rate"] == 7.93 and r["market_cap"] == pytest.approx(7.9e11, rel=1e-2) and r["beta"] == 1.0
        assert 표.한줄("DLCU")["market_cap"] == 1.38e10

    def test_막_상장해_첫날_주식_수면_비운다(self):
        """HWO — 순자산 9억 달러인데 목록의 주식 수는 2만 주(50만 달러)"""
        표 = self._표([{"symbol": "HWO", "price": 25.2, "volume": 3.0e5}, {"symbol": "TINY", "price": 25.0, "volume": 900.0}],
                     네표({"HWO": 19953.0, "TINY": 20000.0}))
        assert 표.한줄("HWO").get("market_cap") is None and 표.한줄("TINY")["market_cap"] == 500000

    def test_국내_ETF_는_그대로(self):
        기초 = [{"symbol": "069500", "market": "KR", "currency": "KRW", "price": 40000.0, "market_cap": 7.0e12}]
        표 = self._표(기초, 네표({"SPY": 1.0e9}, {"SPY": 7.9}), [{"symbol": "069500", "market": "KR", "price": 40000.0, "dividend_yield": 1.9}])
        assert 표.한줄("069500")["market_cap"] == 7.0e12 and 표.한줄("069500")["dividend_yield"] == 1.9


class Test순이익_단위:
    """SEC 에 순이익을 천·백만 달러 단위로 적어 낸 회사 — 스크리닝의 PER 이 15,000~60,000배로 나왔다"""

    @staticmethod
    def 하나(가격, 시총, **장부):
        나라 = "Canada" if 장부.get("foreign") else "United States"
        return 지은([줄("AAA", 가격, 시총, 나라)], sec={"AAA": 장부}).한줄("AAA")

    def test_천과_백만_단위를_달러로(self):
        pr = self.하나(20.31, 17.035e9, revenue=5.065e9, earnings=1098936.0, eps=1.28, equity=1.028e10)
        assert (pr["earnings"], pr["eps"], pr["per"]) == (1098936000.0, 1.28, 15.87), "퍼미안 리소스"
        assert (pr["roe"], pr["profit_margin"]) == (10.69, 21.7), "이익률도 제값으로"
        assert self.하나(81.08, 33.2e9, revenue=1.1154e10, earnings=1325.0, eps=3.15)["earnings"] == 1.325e9, "백만"
        손실 = self.하나(77.0, 8.9e9, revenue=1.9e8, earnings=-196539.0, eps=-3.11)
        assert 손실["earnings"] == -196539000.0 and 손실["eps"] == -3.11, "손실도"

    def test_크게_적은_것도(self):
        assert self.하나(7.285, 0.92e9, revenue=8.63e8, earnings=1.8963e10, eps=0.14)["earnings"] == 1.8963e7

    def test_상장_전의_적은_주식_수로_낸_EPS_는_근거로_안_쓴다(self):
        qnt = self.하나(63.81, 1.69e10, revenue=3.09e7, earnings=-1.92561e8, eps=-640.0)
        assert qnt["earnings"] == -1.92561e8, "1,000배로 고치면 손실이 1,926억 달러가 된다"

    def test_못_고치는데_매출과_시가총액보다_훨씬_크면_비운다(self):
        mdln = self.하나(41.7, 5.5e10, revenue=2.8432e10, earnings=1.157e12, eps=-0.01)
        assert mdln.get("earnings") is None and mdln.get("per") is None and mdln["eps"] == -0.01, "메드라인 1.2조 달러"

    def test_시가총액의_두_배가_넘는_손실도_매출로_말이_되면_둔다(self):
        assert self.하나(10.0, 1.0e8, revenue=1.0e9, earnings=-5.0e8, eps=-50.0)["earnings"] == -5.0e8, "망해 가는 회사"

    def test_매출보다_훨씬_커도_시가총액으로_말이_되면_둔다(self):
        assert self.하나(12.6, 7.9e9, revenue=6.1e6, earnings=3.48577e8, eps=0.56)["earnings"] == 3.48577e8, "코인을 들고 있는 회사"

    def test_멀쩡한_값과_해외_회사는_그대로(self):
        assert self.하나(100.0, 1.0e10, revenue=5.0e9, earnings=5.0e8, eps=5.0)["earnings"] == 5.0e8
        해외 = self.하나(100.0, 1.0e10, revenue=5.0e9, earnings=4.5e7, eps=450.0, foreign=1)
        assert 해외["earnings"] == 4.5e7 and 해외["eps"] == 0.45, "원주 1주의 EPS(엔)와는 천 배 차이가 정상이다"
        표 = 지은([줄("NOEPS", 10.0, 1.0e9)], sec={"NOEPS": {"revenue": 1.0e8, "earnings": 1.0e7}})
        assert 표.한줄("NOEPS")["per"] == 100.0


# ── 원천을 들고 있기 · 다른 화면 ─────────────────────────────────
@pytest.fixture
def 빈서비스(monkeypatch):
    S.비우기()
    for 이름, 값 in (("_원천", {}), ("_원천때", {}), ("_시도때", {}), ("_표", {}), ("_표판", {})):
        monkeypatch.setattr(S, 이름, 값)
    ts = 한몸("app.services.listings.ticker_service")
    monkeypatch.setattr(ts, "_ko_names", ts._ko_names)
    monkeypatch.setattr(ts, "_ko_검색", ts._ko_검색)
    yield
    S.비우기()


class Test원천:
    받은 = {"at": 1.0, "v": sources.네이버목록_판, "rows": {"AAA": "에이", "BBB": "비"}, "shares": {"AAA": 10.0, "BBB": 5.0},
          "dps": {"AAA": 1.5}}

    def test_DB_에_남겨_서버가_다시_떠도_주식_수와_배당이_있다(self, 빈서비스, monkeypatch):
        칸 = {}
        monkeypatch.setattr(store, "남기기", lambda 열쇠, 값: 칸.update({열쇠: 값}))
        monkeypatch.setattr(store, "읽기", lambda 열쇠: (칸.get(열쇠), 2.0))
        S._남기기("us_ko", self.받은)
        S._원천_읽음[0] = False
        S._원천_불러오기()
        nv = S._원천_모음()["us_nv"]
        assert nv.loc["AAA"].tolist() == [10.0, 1.5] and nv.loc["BBB", "shares"] == 5.0 and np.isnan(nv.loc["BBB", "dps"])
        assert S._원천["us_ko"] == {"AAA": "에이", "BBB": "비"} and S._원천때["us_ko"] == 1.0
        # 이름만 있던 예전 것 — 쓰기는 하되 곧바로 새로 받는다
        칸["US_KO"] = {"at": time.time(), "rows": {"AAA": "에이"}}
        S._원천_읽음[0] = False
        S._원천_불러오기()
        assert S._원천때["us_ko"] == 0.0 and S._원천["us_ko"] == {"AAA": "에이"}
        assert 지은(Test표_시가총액.쪼갠, S._원천["us_nv"]).한줄("SPLT")["market_cap"] == 1.0e9, "주식 수가 비었으면 그대로"

    def test_주식_수는_하루_두_번_새로(self):
        assert S.원천들["us_ko"][1:3] == (12 * 3600, 3600)

    def test_이번에_안_온_종목은_지난번_것을_둔다(self, 빈서비스, monkeypatch):
        monkeypatch.setattr(sources, "미국_한글이름", lambda: self.받은)
        assert S._받기("us_ko") == self.받은, "처음에는 그대로"
        S._넣기("us_ko", self.받은, 1.0)
        monkeypatch.setattr(sources, "미국_한글이름", lambda: {"at": 9.0, "v": 2, "rows": {"BBB": "새비"}, "shares": {"BBB": 40.0},
                                                          "dps": {"BBB": 0.0}})
        assert S._받기("us_ko") == {"at": 9.0, "v": 2, "rows": {"AAA": "에이", "BBB": "새비"}, "shares": {"AAA": 10.0, "BBB": 40.0},
                                  "dps": {"AAA": 1.5, "BBB": 0.0}}
        monkeypatch.setattr(sources, "미국_한글이름", lambda: None)
        assert S._받기("us_ko") is None

    def test_고친_곳을_관리자_화면에_큰_회사부터(self, 빈서비스, monkeypatch):
        monkeypatch.setattr(S, "기초줄", lambda 시장: _큰곳 + Test표_시가총액.쪼갠 + [줄("BIG", 100.0, 5.0e9), 줄("FUND", 20.0)])
        monkeypatch.setattr(R, "_주식수", {})
        S._원천["us_nv"] = 네표({"SPLT": 8.0e7, "BIG": 5.0e8, "FUND": 5.0e7})
        health.reset()
        S._짓기("US", [], (0, 0, 0))
        기록 = {r["name"]: r["detail"] for r in health.snapshot()}
        assert 기록[S.이름_주식수] == "2곳을 네이버 주식 수로 고침 — BIG · SPLT · 나스닥이 안 적은 1곳은 네이버 것으로 채움"
        assert 기록[S.이름_시총] == "고친 곳 없음(모두 달러로 옴)", "나라 돈 이야기에는 안 섞는다"
        S._원천["us_nv"] = None
        health.reset()
        S._짓기("US", [], (0, 0, 0))
        assert S.이름_주식수 not in {r["name"] for r in health.snapshot()}


class Test대시보드_순위:
    def test_시가총액_순위도_스크리닝과_같은_주식_수로(self, monkeypatch):
        monkeypatch.setattr(S, "_표", {"US": 지은(Test표_시가총액.쪼갠 + [줄("FUND", 20.0)], 네표({"SPLT": 8.0e7, "FUND": 5.0e7}))})
        monkeypatch.setattr(R, "_나스닥_분류", {s: ("", "", "United States") for s in ("AAPL", "NVDA", "MSFT", "SPLT", "FUND")})
        monkeypatch.setattr(R, "_주식수", {})
        assert S.해외시총_주식수() == {"SPLT": 8.0e7, "FUND": 5.0e7}
        줄들 = [{"symbol": "SPLT", "price": 110.0, "market_cap": 1.1e9}, {"symbol": "FUND", "price": 21.0, "market_cap": 0},
              {"symbol": "AAPL", "price": 341.0, "market_cap": 5.0e12}]
        assert [r["market_cap"] for r in R._해외시총_바로(줄들)] == [8.8e9, 1.05e9, 5.0e12], "지금 시세에 곱한다"
        assert 줄들[0]["market_cap"] == 1.1e9, "받은 줄은 그대로 둔다"
