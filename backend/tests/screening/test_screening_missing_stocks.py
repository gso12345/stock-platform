"""스크리닝에 빠지던 종목 · 한 회사의 여러 종류 주식.

사용자: "스크리닝에 안나오는 종목들 나오도록 해줘 그고 알파벳 A와 C같은 거는 합쳐야되는 거 아닌가?"
운영 스크리닝(미국 6,070 · 국내 2,879 · ETF 23)을 상장 목록(나스닥 13,307줄 · KRX 2,879)과 견줘 찾은 것:
  ① ETF 탭이 손으로 적은 23곳뿐 — 미국 ETF 5천여·국내 ETF 1,194곳이 없었다
  ② 합자회사(MLP) 지분 'Common Units …'(MPLX·CQP·WES·SUN·BEP·IEP 등 23곳)가 'units' 에 걸려 빠졌다
  ③ 주식이 아닌 회사채('Senior Notes due 2030'·'Mortgage Bonds')·스팩 'Unit'·'Tangible Equity Units' 가 100곳 넘게
     주식으로 섞여 같은 회사가 여러 줄로 나왔다
  ④ 같은 회사의 종류가 따로 — 대시보드 시가총액 순위 알파벳 3·4위(GOOGL·GOOG), 버크셔 13·15위(BRK-A·BRK-B)
  ⑤ 백테스트·스크리닝이 같이 쓰는 미국 대형주 목록 311곳 가운데 29곳이 상장폐지·티커 바뀜·없는 티커
"""
import time

import pandas as pd
import pytest
from helpers import 한몸

from app.core.cache import cache
from app.services.listings import us_listing as ul
from app.services.market import share_classes as H
from app.services.screening import service as S
from app.services.screening import sources
from app.services.screening.table.build import 만들기, 원천에서_낸값
from app.services.screening.table.history import 원천표


# ── ② ③ 상장 목록 거르기 ──────────────────────────────────────
class Test상장목록:
    @pytest.mark.parametrize("이름", [
        "MPLX LP Common Units Representing Limited Partner Interests",
        "Energy Transfer LP Common Units",
        "Brookfield Renewable Partners L.P. Limited Partnership Units",
        "Icahn Enterprises L.P. - Depositary Units representing Limited Partner Interests",
        "Greystone Housing Impact Investors LP Beneficial Unit Certificates representing assignments",
        "Alphabet Inc. - Class C Capital Stock",
        "United Rentals, Inc. Common Stock",
        "First United Corporation - Common Stock",
        "Unit Corporation Common Stock",
        "Alibaba Group Holding Limited American Depositary Shares",
        # 브라질·콜롬비아 회사의 우선주를 담은 예탁증서 — 그 회사의 대표 종목이다(이타우가 스크리닝과 찾기에서 빠져 있었다)
        "Itau Unibanco Banco Holding SA American Depositary Shares (Each repstg 500 Preferred shares)",
        "Petroleo Brasileiro S.A. Petrobras American Depositary Shares representing Preferred Shares",
        # 새로 넣은 낱말과 비슷한 회사들
        "STRATTEC SECURITY CORPORATION - Common Stock",
        "John Hancock Income Securities Trust Common Stock",
        "Ares Capital Corporation - Closed End Fund",
        "Central Securities Corporation Common Stock",
        # 투자 대가가 가진 종목인데 목록에 없어 눌러 볼 수 없던 것들(2026-12) — 실제 상장 목록의 이름 그대로
        "Bank Nova Scotia Halifax Pfd 3 Ordinary Shares",
        "Coca Cola Femsa S.A.B. de C.V.  American Depositary Shares, each representing 10 Units (each Unit consists of 3 "
        "Series B Shares and 5 Series L Shares)",
        "Banco Santander Brasil SA American Depositary Shares, each representing one unit",
        "Grupo Aval Acciones y Valores S.A. ADR (Each representing 20 preferred shares)",
        "AllianceBernstein Holding L.P.  Units",
        "Preferred Bank - Common Stock",
        "Perpetuals.com Ltd - American Depositary Shares",
        "BSR Real Estate Investment Trust Units",
        "Belpointe PREP, LLC Class A Units",
        "PermRock Royalty Trust Units of Beneficial Interest",
        "New England Realty Associates Limited Partnership Class A Depositary Receipts Evidencing Units of Limited Partnership",
        # 우선주를 담는 폐쇄형 펀드 — 펀드의 주식이지 우선주가 아니다
        "Nuveen Preferred & Income Opportunities Fund",
        "Flaherty & Crumrine Dynamic Preferred and Income Fund Inc. Common Stock",
        "Cohen & Steers Tax-Advantaged Preferred Securities and Income Fund Common Shares of Beneficial Interest",
        "John Hancock Pfd Income Fund II Pfd Income Fund II",
        # '권리' 라는 말이 든 예탁증서 설명
        "RLX Technology Inc. American Depositary Shares, each representing the right to receive one (1) ordinary share",
        "Waterdrop Inc. American Depositary Shares (each representing the right to receive 10 Class A Ordinary Shares)",
        "Some Bright Inc. - Class A Common Stock",
    ])
    def test_주식과_합자회사_지분은_남긴다(self, 이름):
        assert not ul._버릴이름인가(이름), 이름

    @pytest.mark.parametrize("이름", [
        "Activate Energy Acquisition Corp. - Unit",
        "Ares Acquisition Corporation III Units, each consisting of one Class A ordinary share",
        "Novanta Inc. - Tangible Equity Units",
        "Adamas Trust, Inc. - 9.125% Senior Notes Due 2030",
        "Qwest Corporation - 6.500% Notes due 2051",
        "Entergy New Orleans, LLC First Mortgage Bonds, 5.0% Series due 2052",
        "Liberty Latin America Ltd. - 9.0% Fixed Rate Cumulative Perpetual Redeemable Series A Preference Shares",
        "Brookfield Renewable Partners L.P. 5.25% Class A Preferred Limited Partnership Units, Series 17",
        "Some Acquisition Corp. Rights",
        "Some Acquisition Corp - Right",
        "Some Acquisition Corp. - Warrant",
        "Federal Agricultural Mortgage Corp Pfd Series C",
        "American Financial Group, Inc. 5.875% Subordinated Debentures due 2059",
        "Some Shipping Inc. American Depositary Shares representing 9.25% Series E Preferred",
        # 채권이라는 말이 없는 채권 — 컴캐스트의 것은 시가총액 2,237억 달러로, 테네시밸리공사의 것은 PER 0.19배로 서 있었다
        "Comcast Holdings ZONES",
        "Tennessee Valley Authority Common Stock",
        "Dillard's Capital Trust I",
        "Goldman Sachs Group Securities STRATS Trust for Goldman Sachs Group Securities, Series 2006-2",
        "Synthetic Fixed-Income Securities, Inc. on behalf of STRATS(SM) Trust for Wal-Mart Stores, Inc. Securities, Series 2004-5",
        "Structured Products Corp 8.205% CorTS 8.205% Corporate Backed Trust Securities (CorTS)",
        "Lehman ABS 3.50 3.50% Adjustable Corp Backed Tr Certs GS Cap I",
        "PPlus Tr GSC-2 Tr Ctf Fltg Rate",
        # 살린 이름들과 비슷한 것
        "Bruker Corporation - 6.375% Mandatory Convertible Preferred Stock, Series A",
        "Strategy Inc - Variable Rate Series A Perpetual Stretch Preferred Stock",
        "Alphabet Inc. - Depositary Shares representing a 1/20th Interest in a Share of Series A Mandatory Convertible Preferred Stock",
        "Duke Energy Corporation Corporate Units",
        "Bain Capital GSS Investment Corp. Units, each consisting of one Class A Ordinary Share and one-fifth of one redeemable warrant",
        "Nuveen Preferred & Income Opportunities Fund 5.25% Series A Term Preferred Shares",
        "Some Income Fund Preferred Shares Series B",
        "Some Investment Corp. - Units",
        "1RT Acquisition Corp. - Units",
    ])
    def test_채권_유닛_우선은_뺀다(self, 이름):
        assert ul._버릴이름인가(이름), 이름

    def test_ETF_는_이름으로_거르지_않는다(self):
        """'iShares Preferred and Income Securities ETF'(PFF) 는 우선주를 담는 멀쩡한 ETF 다 — 예전엔 빠졌다"""
        본문 = ("Symbol|Security Name|Market Category|Test Issue|Financial Status|Round Lot Size|ETF|NextShares\n"
                "PFF|iShares Preferred and Income Securities ETF|G|N|N|100|Y|N\n"
                "FNGU|MicroSectors FANG+ Index 3X Leveraged Exchange Traded Notes|G|N|N|100|Y|N\n"
                "MPLX|MPLX LP Common Units Representing Limited Partner Interests|Q|N|N|100|N|N\n"
                "ADAMG|Adamas Trust, Inc. - 9.125% Senior Notes Due 2030|Q|N|N|100|N|N\n"
                "AEAQU|Activate Energy Acquisition Corp. - Unit|Q|N|N|100|N|N\n")
        줄 = {r["s"]: r["m"] for r in ul._파싱(본문, "NASDAQ")}
        assert 줄 == {"PFF": "ETF", "FNGU": "ETF", "MPLX": "US"}

    @pytest.mark.parametrize("이름", ["iPath Series B S&P 500 VIX Short-Term Futures ETN", "GraniteShares Gold Trust Shares of Beneficial Interest",
                                     "MicroSectors FANG  Index 2X Leveraged ETNs due January 8, 2038", "iPath Series B Carbon Exchange-Traded Notes"])
    def test_목록이_ETF_라고_안_적은_지수연동증권도_ETF_다(self, 이름):
        """나스닥 목록의 ETF 칸이 'N' 이라 VXX 가 주식 스크리닝에 회사처럼 섰다"""
        assert ul.종류(이름, etf=False) == "ETF" and ul.종류("Apple Inc. - Common Stock", etf=False) == "US"

    @pytest.mark.parametrize("영문, 한글, 뺀다", [
        ("Comcast Holdings Corp.", "컴캐스트 홀딩스 후순위 채권 2% 만기 2029년 10월", True),
        ("Cadiz Inc.", "카디즈 우선주 8.875%", True),
        ("MainStreet Bancshares, Inc.", "메인스트리트 뱅크셰어스 우선주 시리즈 A 7.50%", True),
        ("Banco Bradesco S.A.", "방쿠 브라데스쿠 우선주 ADR", False), ("Joint Stock Company Kaspi.kz", "카스피.kz 우선주", False),
        ("Apple Inc.", "애플", False), ("Apple Inc.", None, False)])
    def test_나스닥_업종_목록에서_온_채권은_한국어_이름으로도_가린다(self, monkeypatch, 영문, 한글, 뺀다):
        """상장 목록에서 뺀 종목도 나스닥 업종 목록에 있으면 표에 든다 — 그쪽 영문 이름은 회사 이름뿐이다"""
        from app.services.listings import ticker_service
        from app.services.market import ranking_service as R
        monkeypatch.setattr(ticker_service, "get_us_db", lambda: [])
        monkeypatch.setattr(R, "나스닥_분류", lambda: {"QZQ": ("Technology", "", "United States")})
        monkeypatch.setattr(R, "나스닥_상장해", lambda: {})
        monkeypatch.setattr(S, "한글이름", lambda s: 한글)
        S.cache.set(R.US_ROWS_CK, [{"symbol": "QZQ", "name": 영문, "price": 10.0, "market_cap": 1e9}], 60)
        assert [r["symbol"] for r in S._미국기초()] == ([] if 뺀다 else ["QZQ"])


# ── ④ 한 회사의 여러 종류 ──────────────────────────────────────
class Test형제주식:
    @pytest.mark.parametrize("a, b", [("GOOG", "GOOGL"), ("BRK-A", "BRK-B"), ("FOX", "FOXA"), ("HEI", "HEI-A"),
                                      ("LBTYA", "LBTYK"), ("Z", "ZG"), ("UA", "UAA"), ("LEN", "LEN-B")])
    def test_종류꼬리만_다르면_형제(self, a, b):
        assert H.종류꼬리만다른가(a, b) and H.종류꼬리만다른가(b, a)

    @pytest.mark.parametrize("a, b", [("FBP", "FBNC"), ("DHC", "DHCNL"), ("BRK-B", "BRK-B"), ("AB", "CD"),
                                      ("GOOG", "GOOG1"), ("PMT", "PMT-1"), ("ABC", "ABD1")])
    def test_남남은_아니다(self, a, b):
        assert not H.종류꼬리만다른가(a, b)

    def test_대표는_거래대금이_큰_종류(self):
        줄들 = [{"symbol": "GOOG", "name": "Alphabet Inc.", "price": 296.6, "volume": 30_449_409},
                {"symbol": "GOOGL", "name": "Alphabet Inc.", "price": 299.98, "volume": 41_793_715},
                {"symbol": "BRK-A", "name": "Berkshire Hathaway Inc.", "price": 859_800.0, "volume": 159},
                {"symbol": "BRK-B", "name": "Berkshire Hathaway Inc.", "price": 573.72, "volume": 3_329_170},
                {"symbol": "AAPL", "name": "Apple Inc.", "price": 280.0, "volume": 5e7}]
        묶음 = H.묶기(줄들)
        assert 묶음 == {"GOOGL": ["GOOGL", "GOOG"], "BRK-B": ["BRK-B", "BRK-A"]}
        assert H.숨길것(묶음) == {"GOOG", "BRK-A"}

    def test_세_종류도_한_묶음_거래대금이_같으면_짧은_티커(self):
        줄들 = [{"symbol": s, "name": "Liberty Global Ltd.", "price": 10.0, "volume": v}
                for s, v in (("LBTYB", 6672), ("LBTYA", 4_159_263), ("LBTYK", 2_210_102))]
        assert H.묶기(줄들) == {"LBTYA": ["LBTYA", "LBTYK", "LBTYB"]}
        같음 = [{"symbol": "FOXA", "name": "Fox Corporation"}, {"symbol": "FOX", "name": "Fox Corporation"}]
        assert H.묶기(같음) == {"FOX": ["FOX", "FOXA"]}, "거래량을 모르면 짧은 티커"

    def test_예탁증서와_이름만_같은_남남은_묶지_않는다(self):
        줄들 = [{"symbol": "BBD", "name": "Banco Bradesco S.A.", "price": 2.74, "volume": 68_064_508},
                {"symbol": "BBDO", "name": "Banco Bradesco S.A.", "price": 2.57, "volume": 133_402},
                {"symbol": "FBP", "name": "First BanCorp.", "price": 23.9, "volume": 1_333_069},
                {"symbol": "FBNC", "name": "First Bancorp", "price": 60.9, "volume": 152_674}]
        상장 = {"BBD": "Banco Bradesco Sa American Depositary Shares", "BBDO": "Banco Bradesco Sa ADS (common)"}
        assert H.묶기(줄들, 상장) == {}
        assert H.묶기(줄들)["BBD"] == ["BBD", "BBDO"], "상장 이름을 모르면 영문 이름만으로는 가리지 못한다"

    def test_보일_이름은_종류를_뗀다(self):
        assert H.보일이름("알파벳 Class A") == "알파벳"
        assert H.보일이름("리버티 미디어 Series C") == "리버티 미디어"
        assert H.보일이름("맥코믹 앤 컴퍼니 무의결권주") == "맥코믹 앤 컴퍼니"
        assert H.보일이름("Berkshire Hathaway Inc.") == "Berkshire Hathaway Inc."
        assert H.보일이름("Class A") == "Class A" and H.보일이름(None) is None


def _미국기초():
    return [
        {"symbol": "GOOGL", "name": "알파벳 Class A", "name_en": "Alphabet Inc.", "price": 299.98, "volume": 41_793_715,
         "market_cap": 3.688e12, "_상장이름": "Alphabet Inc. - Class A Common Stock"},
        {"symbol": "GOOG", "name": "알파벳 Class C", "name_en": "Alphabet Inc.", "price": 296.6, "volume": 30_449_409,
         "market_cap": 3.646e12, "_상장이름": "Alphabet Inc. - Class C Capital Stock"},
        {"symbol": "BRK-A", "name": "버크셔해서웨이", "name_en": "Berkshire Hathaway Inc.", "price": 859_800.0,
         "volume": 159, "market_cap": 1.265e12, "_상장이름": "Berkshire Hathaway Inc. Class A"},
        {"symbol": "BRK-B", "name": "버크셔해서웨이", "name_en": "Berkshire Hathaway Inc.", "price": 573.72,
         "volume": 3_329_170, "market_cap": 1.219e12, "_상장이름": "Berkshire Hathaway Inc. Class B"},
        {"symbol": "BBD", "name": "방쿠 브라데스쿠 우선주 ADR", "name_en": "Banco Bradesco S.A.", "price": 2.74,
         "volume": 68_064_508, "market_cap": 3.068e10, "_상장이름": "Banco Bradesco Sa American Depositary Shares"},
        {"symbol": "BBDO", "name": "방쿠 브라데스쿠 ADR", "name_en": "Banco Bradesco S.A.", "price": 2.57,
         "volume": 133_402, "market_cap": 2.878e10, "_상장이름": "Banco Bradesco Sa American Depositary Shares"},
        {"symbol": "AAPL", "name": "애플", "name_en": "Apple Inc.", "price": 280.0, "volume": 5e7, "market_cap": 5.1e12},
    ]


class Test표_한회사_여러종류:
    def test_목록에는_대표_한_줄_종류는_티커_옆에(self):
        표 = 만들기("US", _미국기초(), [])
        줄들, 전체 = 표.결과({}, "", "market_cap", True, 0, 50)
        assert [r["symbol"] for r in 줄들] == ["AAPL", "GOOGL", "BRK-B", "BBD", "BBDO"] and 전체 == 5
        g = 줄들[1]
        assert g["share_classes"] == ["GOOGL", "GOOG"] and g["name"] == "알파벳"
        assert 줄들[2]["share_classes"] == ["BRK-B", "BRK-A"] and 줄들[2]["name"] == "버크셔해서웨이"
        assert "share_classes" not in 줄들[0] and "share_classes" not in 줄들[3], "예탁증서(우선주 ADR)는 따로"

    def test_숨긴_종류로도_찾고_종목_하나는_그대로(self):
        표 = 만들기("US", _미국기초(), [])
        for 말 in ("GOOG", "brk-a", "알파벳"):
            줄들, 전체 = 표.결과({}, 말, "market_cap", True, 0, 50)
            assert 전체 == 1 and 줄들[0]["symbol"] in ("GOOGL", "BRK-B"), 말
        # 관심종목·종목 상세가 찾는 한 줄은 숨긴 종류도 그 종류의 값으로
        c = 표.한줄("GOOG")
        assert c["price"] == 296.6 and c["name"] == "알파벳 Class C" and "share_classes" not in c
        assert 표.한줄("BRK-A")["price"] == 859_800.0

    def test_거르기에도_대표만(self):
        표 = 만들기("US", _미국기초(), [])
        줄들, 전체 = 표.결과({"price": {"min": 290}}, "", "price", True, 0, 50)
        assert [r["symbol"] for r in 줄들] == ["BRK-B", "GOOGL"], "BRK-A·GOOG 는 대표 줄로만"

    def test_국내는_묶지_않는다_우선주는_따로(self):
        기초 = [{"symbol": "005930", "name": "삼성전자", "price": 195500.0, "market_cap": 1.14e15, "volume": 1.6e7},
                {"symbol": "005935", "name": "삼성전자우", "price": 158800.0, "market_cap": 1.27e14, "volume": 3.2e6}]
        줄들, 전체 = 만들기("KR", 기초, []).결과({}, "", "market_cap", True, 0, 50)
        assert 전체 == 2 and not any("share_classes" in r for r in 줄들)


class Test대시보드_순위:
    def _줄들(self):
        return [{"symbol": s, "name": n, "price": p, "volume": v, "amount": p * v, "market_cap": c,
                 "change_rate": 1.0, "regular_time": 1}
                for s, n, p, v, c in (("AAPL", "Apple Inc.", 280.0, 5e7, 5.1e12),
                                      ("GOOGL", "Alphabet Inc.", 299.98, 41_793_715, 3.688e12),
                                      ("GOOG", "Alphabet Inc.", 296.6, 30_449_409, 3.646e12),
                                      ("BRK-A", "Berkshire Hathaway Inc.", 859_800.0, 159, 1.265e12),
                                      ("BRK-B", "Berkshire Hathaway Inc.", 573.72, 3_329_170, 1.219e12))]

    def test_시가총액_순위에_한_회사는_한_번(self, monkeypatch):
        R = 한몸("app.services.market.ranking_service")
        monkeypatch.setattr(R, "_해외시총_바로", lambda 줄들: 줄들)
        순위 = R._sort_us(self._줄들(), "시가총액")
        assert [r["symbol"] for r in 순위] == ["AAPL", "GOOGL", "BRK-B"]
        assert [r["rank"] for r in 순위] == [1, 2, 3]

    def test_묶은_대표의_한글_이름은_종류를_뗀다(self, monkeypatch):
        """배포 뒤 운영 대시보드에 '알파벳 Class C' 로 나왔다 — 스크리닝처럼 '알파벳'"""
        R = 한몸("app.services.market.ranking_service")
        from app.services.screening import service as SV
        monkeypatch.setattr(R, "_해외시총_바로", lambda 줄들: 줄들)
        이름들 = {"GOOGL": "알파벳 Class A", "GOOG": "알파벳 Class C", "AAPL": "애플", "BRK-B": "버크셔해서웨이 Class B"}
        monkeypatch.setattr(SV, "한글이름", lambda s: 이름들.get(s))
        순위 = {r["symbol"]: r for r in R._sort_us(self._줄들(), "시가총액")}
        assert 순위["GOOGL"]["name_ko"] == "알파벳" and 순위["BRK-B"]["name_ko"] == "버크셔해서웨이"
        assert 순위["AAPL"]["name_ko"] == "애플"
        혼자 = R._sort_us([r for r in self._줄들() if r["symbol"] == "GOOG"], "시가총액")
        assert 혼자[0]["name_ko"] == "알파벳 Class C", "묶을 형제가 없으면 이름 그대로"

    def test_모든_순위를_한_번에_만들_때도(self, monkeypatch):
        R = 한몸("app.services.market.ranking_service")
        monkeypatch.setattr(R, "_해외시총_바로", lambda 줄들: 줄들)
        monkeypatch.setattr(R, "_마지막_장만", lambda 줄들: 줄들)
        monkeypatch.setattr(R, "_순위사진_남기기", lambda 모두: None)
        모두 = R._미국순위_모두_담기(self._줄들())
        for 분류, 줄들 in 모두.items():
            심볼 = [r["symbol"] for r in 줄들]
            assert "GOOG" not in 심볼 and "BRK-A" not in 심볼, 분류
        assert [r["symbol"] for r in 모두["거래대금"]][:2] == ["AAPL", "GOOGL"]


# ── ① ETF 탭 — 상장된 ETF 전부 ──────────────────────────────────
네이버ETF = {"result": {"etfItemList": [
    {"itemcode": "069500", "etfTabCode": 1, "itemname": "KODEX 200", "nowVal": 84135, "risefall": "2", "changeVal": 1040,
     "changeRate": 1.25, "nav": 84323.0, "threeMonthEarnRate": -22.8694, "quant": 20259185, "amonut": 1717079,
     "marketSum": 216395},
    {"itemcode": "360750", "etfTabCode": 4, "itemname": "TIGER 미국S&P500", "nowVal": 24270, "changeRate": 0.58,
     "threeMonthEarnRate": -7.4022, "quant": 23390284, "amonut": 568644, "marketSum": 205834},
    {"itemcode": "0091C0", "itemname": "새 코드 ETF", "nowVal": 10000, "changeRate": 0, "quant": 10, "amonut": 1,
     "marketSum": 100},
    {"itemcode": "12", "itemname": "모양이 틀린 코드", "nowVal": 1000},
    {"itemcode": "999999", "itemname": "가격 없음", "nowVal": 0},
    "줄이 아님",
]}}


class Test국내ETF목록:
    def test_네이버_목록을_기초_줄로(self):
        줄 = sources.국내_ETF_읽기(네이버ETF)
        assert list(줄) == ["069500", "360750", "0091C0"]
        k = 줄["069500"]
        assert (k["market"], k["exchange"], k["currency"], k["country"]) == ("KR", "KOSPI", "KRW", "대한민국")
        assert k["price"] == 84135 and k["change_rate"] == 1.25 and k["volume"] == 20259185
        assert k["market_cap"] == 216395 * 1e8 and k["return_3m"] == -22.8694 and k["_거래대금"] == 1717079 * 1e6

    @pytest.mark.parametrize("본문", [None, {}, {"result": None}, {"result": {"etfItemList": "x"}}, [1, 2]])
    def test_모르는_꼴은_빈_것(self, 본문):
        assert sources.국내_ETF_읽기(본문) == {}

    def test_받아_오기와_못_받음(self, monkeypatch):
        import httpx
        글 = __import__("json").dumps(네이버ETF, ensure_ascii=False).encode("euc-kr", "replace")

        class 응답:
            content = 글

            def raise_for_status(self):
                pass
        물음 = []
        monkeypatch.setattr(httpx, "get", lambda url, **kw: 물음.append((url, kw["params"])) or 응답())
        assert set(sources.국내_ETF()) == {"069500", "360750", "0091C0"}
        assert 물음[0] == (sources.NAVER_ETF, {"etfType": 0, "targetColumn": "market_sum", "sortOrder": "desc"})

        def 막힘(url, **kw):
            raise httpx.ConnectError("막힘")
        monkeypatch.setattr(httpx, "get", 막힘)
        assert sources.국내_ETF() is None


@pytest.fixture
def ETF원천(monkeypatch):
    T = 한몸("app.services.listings.ticker_service")
    R = 한몸("app.services.market.ranking_service")
    cache.set(R.US_ROWS_CK, [
        {"symbol": "SPY", "name": "SPDR S&P 500 ETF Trust", "price": 739.0, "change_rate": 0.5, "volume": 6e7,
         "amount": 739.0 * 6e7},
        {"symbol": "SCHD", "name": "Schwab U.S. Dividend Equity ETF", "price": 35.3, "volume": 1.4e7, "amount": 35.3 * 1.4e7},
        {"symbol": "QQQ", "name": "QQQ", "price": 600.0, "volume": 4e7, "amount": 600.0 * 4e7},
        {"symbol": "NOPX", "name": "No Price ETF", "price": 0},
        {"symbol": "AAPL", "name": "Apple Inc.", "price": 280.0, "volume": 5e7, "amount": 1.4e10}], 60)
    monkeypatch.setattr(T, "_us_db", [
        {"s": "SPY", "n": "SPDR S&P 500 ETF Trust", "x": "NYSE ARCA", "m": "ETF"},
        {"s": "SCHD", "n": "Schwab U.S. Dividend Equity ETF", "x": "NYSE ARCA", "m": "ETF"},
        {"s": "QQQ", "n": "Invesco QQQ Trust, Series 1", "x": "NASDAQ", "m": "ETF"},
        {"s": "NOPX", "n": "No Price ETF", "x": "NYSE ARCA", "m": "ETF"},
        {"s": "AAPL", "n": "Apple Inc. - Common Stock", "x": "NASDAQ", "m": "US"}])
    cache.delete(S._국내ETF_열쇠)
    부름 = []
    monkeypatch.setattr(S, "원천_받기", True)
    monkeypatch.setattr(sources, "국내_ETF", lambda: 부름.append("kr_etf") or sources.국내_ETF_읽기(네이버ETF))
    yield 부름
    cache.delete(R.US_ROWS_CK)
    cache.delete(S._국내ETF_열쇠)


class TestETF탭:
    def test_기초_줄은_미국_ETF_전부와_국내_ETF_전부(self, ETF원천):
        줄들 = S.기초줄("ETF")
        assert [r["symbol"] for r in 줄들] == ["069500", "360750", "SPY", "QQQ", "SCHD", "0091C0"], \
            "주식(AAPL)·가격 없는 것은 빼고, 시장마다 거래대금 큰 차례"
        spy = 줄들[2]
        assert (spy["market"], spy["country"], spy["currency"], spy["exchange"]) == ("ETF", "미국", "USD", "NYSE ARCA")
        assert spy["name_en"] == "SPDR S&P 500 ETF Trust" and "market_cap" not in spy
        assert 줄들[3]["name_en"] == "Invesco QQQ Trust, Series 1", "야후 이름이 티커뿐이면 목록 이름"
        # 국내 ETF 목록은 10분 들고 있는다 — 표를 다시 지을 때마다 네이버에 묻지 않는다
        S.기초줄("ETF")
        assert ETF원천 == ["kr_etf"]

    def test_국내_목록을_못_받으면_지난_것_그것도_없으면_미국만(self, ETF원천, monkeypatch):
        S.기초줄("ETF")
        cache.set(S._국내ETF_열쇠, cache.get(S._국내ETF_열쇠), 0.01)
        time.sleep(0.05)
        monkeypatch.setattr(sources, "국내_ETF", lambda: None)
        assert "069500" in {r["symbol"] for r in S.기초줄("ETF")}, "지난 목록"
        cache.delete(S._국내ETF_열쇠)
        assert {r["symbol"] for r in S.기초줄("ETF")} == {"SPY", "QQQ", "SCHD"}

    def test_국가로_나눠_보면_한_통화로_순자산_순(self, ETF원천):
        기초 = S.기초줄("ETF")
        # 주요 ETF 는 종목별 야후 줄이 순자산(시가총액 칸)·배당을 준다
        풍부 = [{"symbol": "SPY", "market": "ETF", "price": 739.5, "market_cap": 7.97e11, "dividend_yield": 1.1}]
        표 = 만들기("ETF", 기초, 풍부)
        국내, n = 표.결과({"country": {"eq": "대한민국"}}, "", "market_cap", True, 0, 50)
        assert [r["symbol"] for r in 국내] == ["069500", "360750", "0091C0"] and n == 3
        assert 국내[0]["return_3m"] == -22.87 or round(국내[0]["return_3m"], 2) == -22.87
        해외, n = 표.결과({"country": {"eq": "미국"}}, "", "market_cap", True, 0, 50)
        assert [r["symbol"] for r in 해외] == ["SPY", "QQQ", "SCHD"], "순자산을 아는 것 먼저, 모르는 것은 거래대금 차례"
        assert 해외[0]["market_cap"] == 7.97e11 and 해외[0]["price"] == 739.5
        assert set(표.고를값들()["country"]) == {"대한민국", "미국"}
        # 찾기 — 'SCHD' 를 치면 나온다(예전엔 ETF 탭에 없었다)
        assert [r["symbol"] for r in 표.결과({}, "schd", "market_cap", True, 0, 5)[0]] == ["SCHD"]

    def test_기초_줄이_없는_ETF_도_나라로_거른다(self):
        """배포 직후 운영 — 미국 시세표가 순위 사진(344곳)부터 다시 차는 동안 SPY·QQQ 는 종목별 야후 줄에만 있었고, 그 줄에는
        나라가 없어 '해외 ETF' 칩에 4곳만 나왔다"""
        기초 = [{"symbol": "EDEN", "market": "ETF", "price": 130.0, "country": "미국", "currency": "USD"},
                {"symbol": "069500", "market": "KR", "price": 84135.0, "market_cap": 2.16e13, "country": "대한민국"}]
        풍부 = [{"symbol": "SPY", "market": "ETF", "price": 739.0, "market_cap": 7.97e11},
                {"symbol": "QQQ", "market": "ETF", "price": 600.0, "market_cap": 4.64e11},
                {"symbol": "114800", "market": "KR", "price": 950.0, "market_cap": 1.0e12}]
        표 = 만들기("ETF", 기초, 풍부)
        해외, n = 표.결과({"country": {"eq": "미국"}}, "", "market_cap", True, 0, 10)
        assert [r["symbol"] for r in 해외] == ["SPY", "QQQ", "EDEN"] and n == 3
        국내, n = 표.결과({"country": {"eq": "대한민국"}}, "", "market_cap", True, 0, 10)
        assert [r["symbol"] for r in 국내] == ["069500", "114800"]
        # 주식 표는 그대로 — 나라를 모르면 비운다
        assert "country" not in 만들기("US", [{"symbol": "AAA", "price": 1.0}], []).한줄("AAA")

    def test_ETF_1년_시세는_etf_px_에서(self):
        idx = pd.Index(["SPY", "069500"])
        시세 = 원천표("etf_px", {"SPY": {"high_52w": 800.0, "low_52w": 600.0, "rsi": 55.0, "return_1y": 12.0},
                                "069500": {"return_1m": -3.0}})
        낸 = 원천에서_낸값("ETF", idx, pd.Series([740.0, 84135.0], index=idx), pd.Series([None, None], index=idx),
                       {"etf_px": 시세})
        assert 낸["pct_from_52w_high"]["SPY"] == -7.5 and 낸["rsi"]["SPY"] == 55.0
        assert 낸["return_1m"]["069500"] == -3.0 and "revenue" not in 낸

    def test_돌아가며_받는_1년_시세는_국내는_코스피로_미국은_그대로(self, monkeypatch):
        표 = 만들기("ETF", [{"symbol": "SPY", "market": "ETF", "price": 1.0, "market_cap": 3.0},
                           {"symbol": "069500", "market": "KR", "price": 1.0, "market_cap": 2.0},
                           {"symbol": "0091C0", "market": "KR", "price": 1.0, "market_cap": 1.0}], [])
        monkeypatch.setitem(S._표, "ETF", 표)
        monkeypatch.setitem(S._원천, "etf_px", None)
        monkeypatch.setattr(sources, "국내_베타", lambda 거래소: {c: {"beta": 1.0, "months": 40} for c in 거래소})
        monkeypatch.setattr(sources, "미국_베타", lambda 심볼들: {})
        물음 = {}
        monkeypatch.setattr(sources, "국내_시세흐름", lambda 거래소: 물음.update(국내=dict(거래소)) or {
            c: {"rsi": 40.0, "at": time.time()} for c in 거래소})
        monkeypatch.setattr(sources, "미국_시세흐름", lambda 심볼들: 물음.update(미국=list(심볼들)) or {
            s: {"rsi": 60.0, "at": time.time()} for s in 심볼들})
        받음 = S._돌아가며_받기("etf_px")
        assert 물음 == {"국내": {"069500": "KOSPI", "0091C0": "KOSPI"}, "미국": ["SPY"]}
        assert set(받음["rows"]) == {"SPY", "069500", "0091C0"}
        assert 받음["rows"]["069500"]["beta"] == 1.0 and "beta" not in 받음["rows"]["SPY"], "베타도 같이 — 못 받으면 비운다"

    def test_ETF_표는_미리_짓지_않고_있을_때만_원천을_돌린다(self, monkeypatch):
        지음, 챙김 = [], []
        monkeypatch.setattr(S, "원천_받기", True)
        monkeypatch.setattr(S, "_뒤에서_새로", lambda 시장, 빈것만: 지음.append(시장))
        monkeypatch.setattr(S, "_원천_챙기기", lambda 시장, 빈것만: 챙김.append(시장))
        for 시장 in ("KR", "US", "ETF"):
            S._표.pop(시장, None)
        S.원천_돌리기()
        assert "ETF" not in 지음 and 챙김 == []
        monkeypatch.setitem(S._표, "ETF", 만들기("ETF", [{"symbol": "SPY", "price": 1.0}], []))
        S.원천_돌리기()
        assert 챙김 == ["ETF"]

    def test_종목마다_묻는_주요_ETF(self, ETF원천):
        Y = 한몸("app.services.market.yf_service")
        S.기초줄("ETF")                                  # 국내 목록을 받아 둔다
        목록 = Y.스크리닝_종목들("ETF")
        assert 목록[:len(Y.ETF_SYMBOLS)] == Y.ETF_SYMBOLS, "손으로 적은 것이 먼저"
        assert 목록.index("SCHD") > 0 and "NOPX" not in 목록 and "AAPL" not in 목록
        assert "360750.KS" in 목록 and "0091C0.KS" in 목록
        assert len(목록) == len(set(목록)), "겹친 것(SPY·QQQ·069500)은 한 번"


# ── ⑤ 미국 대형주 목록 ─────────────────────────────────────────
def test_미국_대형주_목록에_죽은_티커가_없다():
    from app.services.market.yf_service.symbols import SP500_SYMBOLS
    죽은 = {"DFS", "PXD", "ANSS", "SGEN", "HOLX", "K", "IAS", "COUP", "SMAR", "SUMO", "EVRI", "AGS", "CFLT", "CCCS",
           "WBD", "WISH", "IRONSRC", "SQ", "GPS", "FI", "ZI", "CTRIP", "L3H", "HEICO", "APPLOVIN", "ASMX", "GOTO",
           "SSNLF", "IFNNY", "TOELY", "ARMH", "SGMS"}
    assert not 죽은 & set(SP500_SYMBOLS)
    assert len(SP500_SYMBOLS) == len(set(SP500_SYMBOLS)), "두 번 적힌 종목"
    assert {"XYZ", "GAP", "FISV", "GTM", "LHX", "TCOM"} <= set(SP500_SYMBOLS), "바뀐 티커"
