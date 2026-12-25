"""해외 종목의 해마다 매출과 최근 1년 EPS — 여러 곳의 값 가운데 어느 것을 쓰나.

실제로 있던 일(운영 2026-12-25)
  매출     SEC 묶음 자료는 이름표 하나의 값이라, 매출을 갈래로 나눠 적는 은행·리츠는 그 한 갈래만 왔다 — M&T 은행의 막대가 96억에서 15억
           달러로 떨어졌다(실제 92억)
  EPS·PER  최근 1년 순이익을 지금 주식 수로 나눠 냈다. 재무 자료가 발표보다 몇 주 늦어 크로거 PER 이 37배(맞는 값 14배), 합병으로 주식이
           늘어난 킴벌리클라크가 10배(20배)였다
  예상     텍사스 퍼시픽 랜드는 주식을 두 번 쪼갰는데 예상 EPS 가 그대로라 예상 PER 이 3.8배(34배)였다
"""
import time

import numpy as np
import pandas as pd
import pytest

from app.services.screening.table import 만들기, 원천표, 호가이익칸
from app.services.screening.table.history import _단위_바로잡기

백만 = 1e6
_해 = [2022, 2023, 2024, 2025]


def _줄(매출, 순익, eps=None, 해=None, **더):
    """원천 한 줄(백만 달러) — eps 가 있으면 SEC 것, 없으면 야후 것"""
    해 = 해 or _해
    줄 = {"fin_years": 해, "rev_hist": [None if v is None else v * 백만 for v in 매출],
         "ni_hist": [None if v is None else v * 백만 for v in 순익], **더}
    if eps:
        줄.update(fin_year=해[-1], eps_hist=eps, eps=eps[-1], revenue=줄["rev_hist"][-1], earnings=줄["ni_hist"][-1], equity=1e10)
    return 줄


def _표(sec: dict, 야후: dict, 시총: dict | None = None):
    기초 = [{"symbol": s, "price": 100.0, "market_cap": (시총 or {}).get(s, 2e10), "country": "United States"} for s in sec]
    return 만들기("US", 기초, [], {"us_sec": 원천표("us_sec", sec), "us_fin": 원천표("us_fin", 야후) if 야후 else None})


def _매출(표, 종목: str) -> list:
    r = 표.한줄(종목)
    return [r["fin_years"], [v if v is None else round(v / 백만) for v in r["rev_hist"]]]


class Test해마다_매출:
    """막대와 3년 성장률"""
    은행 = _줄([8179, 9643, 1541, 1657], [1992, 2741, 2588, 2851], [11.53, 15.79, 14.64, 17.0])

    def test_갈래_하나만_온_은행은_야후의_합계로(self):
        # 야후의 순이익은 보통주 몫이라 우선주 배당만큼 적다
        t = _표({"MTB": self.은행}, {"MTB": _줄([8013, 9398, 9231, 9632], [1891, 2636, 2449, 2699])})
        assert _매출(t, "MTB") == [_해, [8013, 9398, 9231, 9632]]
        assert t.한줄("MTB")["rev_cagr_3y"] == 6.3 and t.한줄("MTB")["_rev_yoy"] == 4.34

    def test_야후를_아직_안_받았으면_SEC_그대로(self):
        assert _매출(_표({"MTB": self.은행}, {}), "MTB") == [_해, [8179, 9643, 1541, 1657]]

    def test_순이익이_안_맞으면_다른_회사의_장부다(self):
        """슈퍼누스 — 합병한 뒤 SEC 는 새 모회사(인디비어)의 것, 야후는 옛 회사의 것을 준다"""
        t = _표({"SUPN": _줄([901, 1093, 1188, 1239], [-53, 2, 8, 210], [-0.3, -0.92, 0.05, 1.64])},
               {"SUPN": _줄([667, 608, 662, 719], [61, 1, 74, -39])})
        assert _매출(t, "SUPN") == [_해, [901, 1093, 1188, 1239]]

    def test_일월에_해가_끝나는_회사는_이름표가_한_해_어긋난다(self):
        """엔비디아 — 2026년 1월에 끝난 해를 SEC 는 2025, 야후는 2026 이라 한다. 해를 그대로 맞대면 매출이 한 해씩 밀린다"""
        t = _표({"NVDA": _줄([26974, 60922, None, 21590], [4368, 29760, 72880, 120067], [0.17, 1.19, 2.94, 4.9])},
               {"NVDA": _줄([26974, 60922, 130497, 215938], [4368, 29760, 72880, 120067], 해=[2023, 2024, 2025, 2026])})
        assert _매출(t, "NVDA") == [_해, [26974, 60922, 130497, 215938]]

    @pytest.mark.parametrize("야후해", [[2023, 2024, 2025, 2026], [2024, 2025, 2026, 2027]])
    def test_야후가_한_해_더_새것이면_그_해까지(self, 야후해):
        """9월에 해가 끝나는 은행 — SEC 의 묶음 자료는 한 해 늦다"""
        t = _표({"WAFD": _줄([26, 26, 28, 30], [236, 257, 200, 226], [3.0, 3.2, 2.5, 2.5])},
               {"WAFD": _줄([743, 722, 725, 813], [257, 200, 226, 271.2], 해=야후해)}, {"WAFD": 9.04e9})
        assert _매출(t, "WAFD") == [[2023, 2024, 2025, 2026], [743, 722, 725, 813]]
        assert t.한줄("WAFD")["eps_hist"] == [3.2, 2.5, 2.5, 3.0]

    @pytest.mark.parametrize(("지금주", "마지막eps"), [(461, 2.4), (320, 3.46), (3200, 3.46)])
    def test_새_해의_EPS_는_지금_주식_수로(self, 지금주, 마지막eps):
        """앰코 — 합병으로 주식이 3.2억 → 4.61억 주. 장부의 1주가 시세의 1주와 다른 회사(열 배)는 장부의 수로 나눈 뒤 흐름째 맞춘다"""
        from app.services.screening.table.history import _매출_야후로

        def 벌(끝, 매출, eps, 순익):
            return (np.array([끝], float), *(np.array([v], float) for v in (매출, eps, 순익)))
        나 = np.nan
        새 = _매출_야후로(벌(2025, [14544, 10410, 13640, 15009], [0.53, 4.95, 4.38, 1.6], [805, 1048, 730, 512]),
                    벌(2026, [14694, 13640, 15009, 23506], [나] * 4, [1048, 730, 512, 1107]), np.array([지금주], float))
        assert (새[0][0], list(새[1][0]), list(새[2][0].round(2))) == (2026, [14694, 13640, 15009, 23506], [4.95, 4.38, 1.6, 마지막eps])

    def test_뜻이_다르면_야후에_없는_해를_SEC_것으로_안_잇는다(self):
        t = _표({"BNK": _줄([10, 11, 12, 13], [100, 120, 140, 160], [1.0, 1.2, 1.4, 1.6]),
                "OK": _줄([500, 520, 540, 60], [100, 120, 140, 160], [1.0, 1.2, 1.4, 1.6])},
               {"BNK": _줄([None, 520, 540, 560], [None, 120, 140, 160]), "OK": _줄([None, 520, 540, 560], [None, 120, 140, 160])})
        assert _매출(t, "BNK") == [_해, [None, 520, 540, 560]], "수수료 1천만 → 매출 5억 — 없는 성장이 생긴다"
        assert "rev_cagr_3y" not in {k: v for k, v in t.한줄("BNK").items() if v is not None}
        assert _매출(t, "OK") == [_해, [500, 520, 540, 560]], "나머지 해가 맞으면 같은 뜻이다 — 틀린 해만 바꾸고 이어 쓴다"

    def test_야후에_매출이_없으면_SEC_것을_지우지_않는다(self):
        t = _표({"BIO": _줄([5, 6, 7, 8], [-50, -60, -70, -80], [-1.0, -1.1, -1.2, -1.3])},
               {"BIO": _줄([None] * 4, [-50, -60, -70, -80])})
        assert _매출(t, "BIO") == [_해, [5, 6, 7, 8]]


def _한줄(sec=None, 호가=None, 핀=None, 나라="United States", 가격=100.0, 시총=1e10):
    """주식 1억 주인 회사 하나"""
    원천 = {칸: 원천표(칸, {"QZQ": 줄}) for 칸, 줄 in (("us_sec", sec), ("us_q", 호가), ("us_fh", 핀)) if 줄}
    return 만들기("US", [{"symbol": "QZQ", "price": 가격, "market_cap": 시총, "country": 나라}], [], 원천).한줄("QZQ")


class Test한_해만_단위가_틀린_값:
    """그 한 해 때문에 성장률 순위의 맨 위에 섰다(운영 2026-12-26)"""

    def test_1주_몫을_백만_배로_적은_해는_되돌린다(self):
        """선벨트 — SEC 에 3.15달러를 3,150,000달러로 적어 냈다. EPS 성장이 연 9,482% 였다"""
        r = _표({"SUNB": _줄([9667, 10859, 10791, 11154], [1618, 1572, 1553, 1325], [3.58, 3.55, 3.15, 3150000.0])}, {}, {"SUNB": 4e10}).한줄("SUNB")
        assert r["eps_hist"] == [3.58, 3.55, 3.15, 3.15] and r["eps_cagr_3y"] == -4.2

    def test_단위가_안_맞으면_그_해만_비운다(self):
        """플로우코 — 상장 전 해에 순이익(3,273만 달러)을 천 달러로 적은 수가 1주 몫으로 왔다"""
        r = _표({"FLOC": _줄([149, 243, 535, 760], [32.7, 58.1, 80.2, 41.4], [32729.0, 11.39, 10.41, 1.24])}, {}, {"FLOC": 2.1e9}).보일줄("FLOC")
        assert r["eps_hist"] == [None, 11.39, 10.41, 1.24] and r["rev_hist"][0] == 149 * 백만
        assert "eps_cagr_3y" not in r and r["rev_cagr_3y"] == 72.1

    def test_돈이_틀린_해는_통째로_비운다(self):
        """YPF — 야후가 달러 장부의 첫해를 페소라 적어, 바꿔 담은 매출이 1,132만 달러였다(연 1,073% 성장)"""
        r = _표({"YPF": {}}, {"YPF": _줄([11.3, 16995, 19124, 18284], [1.4, -1312, 2348, -826])}).보일줄("YPF")
        assert r["fin_years"] == [2023, 2024, 2025] and "rev_cagr_3y" not in r

    @pytest.mark.parametrize("매출, 순익, eps", [
        ([16, 229, 1915, 5131], [-31, -594, -863, -1200], [-0.2, -2.33, -1.8, -2.4]),       # 코어위브 — 해마다 몇 배로 뛴 회사
        ([0.5, 900, 950, 990], [1, 2, 3, 4], [0.01, 0.02, 0.03, 5.0]),                       # 작은 회사가 큰 계약을 땄다, 이익이 막 났다
        ([100, 110, 120, 130], [50, 60, 70, 80], [25_000.0, 30_000.0, 35_000.0, 40_000.0]),  # 다른 종류 주식의 1주 몫(버크셔 A 를 B 시세로)
    ])
    def test_정말_크게_뛴_회사는_그대로(self, 매출, 순익, eps):
        끝, 새매출, 새eps, _ = _단위_바로잡기((np.array([2025.0]), np.array([매출]) * 백만, np.array([eps]), np.array([순익]) * 백만),
                                      np.array([5e8]), np.array([100.0]))
        assert 새매출[0].tolist() == [v * 백만 for v in 매출] and 새eps[0].tolist() == eps


class Test최근_1년_EPS:
    재무 = {"fin_year": 2025, "revenue": 4e9, "earnings": 2e8, "eps": 2.0, "equity": 1e9, "earnings_now": 2.7e8, "revenue_now": 5e9}

    def test_미국_회사는_야후_호가의_것(self):
        """크로거 — 재무는 아직 앞 분기까지라 2.7달러, 호가는 발표 다음 날의 7.1달러"""
        r = _한줄(self.재무, {"eps": 7.1})
        assert (r["eps"], r["per"], r[호가이익칸]) == (7.1, 14.08, 1.0)
        r = _한줄(self.재무)
        assert (r["eps"], r["per"], r.get(호가이익칸)) == (2.7, 37.04, None), "호가를 못 받았으면 우리가 낸 것"
        r = _한줄(None, {"eps": 7.1})
        assert (r["eps"], r["per"], r[호가이익칸]) == (7.1, 14.08, 1.0), "재무가 아직 없는 회사"

    def test_적자로_돌아섰으면_PER_은_없다(self):
        r = _한줄(self.재무, {"eps": -0.4})
        assert r["eps"] == -0.4 and r.get("per") is None

    @pytest.mark.parametrize(("호가", "예상", "맞는"), [
        (15.5, 5.0, 2.7),          # 펨사 — 호가가 딴 기준의 것이다
        (4.1, 5.0, 4.1),           # 매뉴라이프 — 우리가 낸 것이 틀렸다(최근 1년 순이익이 덜 왔다)
        (3.0, 5.0, 2.7),           # 크게 다르지 않으면 우리가 낸 것
        (4.1, None, 2.7),          # 견줄 예상이 없으면 우리가 낸 것
    ])
    def test_해외_회사는_둘이_크게_다를_때만_예상에_가까운_쪽(self, 호가, 예상, 맞는):
        r = _한줄(self.재무, {"eps": 호가, **({"forward_eps": 예상} if 예상 else {})}, 나라="Mexico")
        assert r["eps"] == 맞는 and r["per"] == round(100 / 맞는, 2)
        assert r.get(호가이익칸) == (1.0 if 맞는 == 호가 else None)

    def test_부호가_다르면_크게_다른_것이다(self):
        """소니 — 자회사를 떼어 낸 손실로 최근 1년 순이익이 마이너스다"""
        r = _한줄({**self.재무, "earnings_now": -1.2e8}, {"eps": 1.3, "forward_eps": 1.2}, 나라="Japan")
        assert r["eps"] == 1.3 and r["per"] == 76.92

    def test_장부가_달러가_아니면_나라가_미국이어도_해외_회사로(self):
        """렌토킬 — 나스닥 목록이 나라를 미국으로 적은 영국 회사의 ADR"""
        r = _한줄({**self.재무, "fin_fx": "GBP"}, {"eps": 15.5, "forward_eps": 5.0})
        assert r["eps"] == 2.7

    def test_예상_성장률도_같은_EPS_로(self):
        r = _한줄(self.재무, {"eps": 7.1, "forward_eps": 8.0})
        assert r["forward_eps_growth"] == 12.7


class Test쪼갠_뒤에_안_고친_예상:
    """텍사스 퍼시픽 랜드 — 시세 275달러, EPS 8.5, 매출 9.7억 달러, 주식 6,900만 주"""
    재무 = {"fin_year": 2025, "revenue": 9e8, "earnings": 5e8, "eps": 7.2, "equity": 1e9, "earnings_now": 5.8e8, "revenue_now": 9.7e8}

    def _줄(self, 예상, 핀=None, eps=8.46, 가격=275.0, 시총=1.9e10, **더):
        return _한줄({**self.재무, **더}, {"eps": eps, "forward_eps": 예상}, {"forward_eps": 핀} if 핀 else None, 가격=가격, 시총=시총)

    def test_핀허브의_예상으로(self):
        r = self._줄(73.12, 8.16)
        assert (r["forward_eps"], r["forward_per"]) == (8.16, 33.7)

    def test_그것도_없으면_비운다(self):
        r = self._줄(73.12)
        assert r.get("forward_eps") is None and r.get("forward_per") is None and r["per"] == 32.51

    def test_이익이_정말_늘_회사는_그대로(self):
        assert self._줄(30.0)["forward_eps"] == 30.0, "예상 PER 이 5배보다 높다 — 있을 수 있는 예상이다"
        assert self._줄(73.12, revenue_now=9e9)["forward_eps"] == 73.12, "매출이 그만큼 되는 회사"
        assert self._줄(73.12, eps=-3.0)["forward_eps"] == 73.12, "적자에서 돌아서는 회사는 몇 배인지 셀 수 없다"

    def test_모기지_리츠는_매출보다_예상_이익이_크다(self):
        """AGNC — EPS 0.02, 예상 1.45, 시세 9.9달러: 매출은 이자 차익이라 작다"""
        assert self._줄(1.4467, eps=0.02, 가격=9.9, 시총=1.05e10, revenue_now=2.4e8)["forward_eps"] == 1.4467


class Test주요_종목의_요약과:
    """주요 종목은 종목별 야후 줄(요약)이 따로 있다"""
    리노 = {"fin_year": 2025, "revenue": 3.7e11, "earnings": 1.4e11, "equity": 7e11, "fin_end": 20260930, "revenue_now": 4.104e11,
          "earnings_now": 1.685e11}

    def _국내(self, 재무, **요약):
        기초 = [{"symbol": "058470", "name": "리노공업", "price": 50000.0, "market_cap": 3.8e12}]
        줄 = {"symbol": "058470", "market": "KR", "price": 50000.0, "market_cap": 3.8e12, "revenue": 1.5e11, "earnings": 4.38e10,
             "roe": 6.0, "profit_margin": 29.2, "ps_ratio": 25.3, "info_at": time.time(), **요약}
        return 만들기("KR", 기초, [줄], {"kr_fin": 원천표("kr_fin", {"058470": 재무})}).한줄("058470")

    @pytest.mark.parametrize("요약분기", [{}, {"quarter_end": 20260930}, {"quarter_end": 20260630}])
    def test_국내는_분기_넷을_더한_것이_요약보다_먼저(self, 요약분기):
        """리노공업 — 야후 요약의 1년 매출이 1,500억·순이익 438억. 분기 넷을 더하면 4,104억·1,685억이고 네이버의 EPS 와도 맞는다"""
        r = self._국내(self.리노, **요약분기)
        assert (r["revenue"], r["earnings"]) == (4.104e11, 1.685e11)
        assert (r["roe"], r["profit_margin"], r["ps_ratio"]) == (24.07, 41.06, 9.26)

    def test_요약이_더_새_분기의_것이면_요약(self):
        """재무 자료는 발표보다 몇 주 늦다"""
        r = self._국내(self.리노, quarter_end=20261231)
        assert (r["revenue"], r["earnings"], r["roe"], r["ps_ratio"]) == (1.5e11, 4.38e10, 6.0, 25.3)
        r = self._국내(self.리노, quarter_end=20261231, info_at=1.0)
        assert r["revenue"] == 4.104e11, "그래도 묵은 요약은 안 쓴다"

    def test_최근_1년_실적이_없으면_요약이_지난_회계연도보다_새것이다(self):
        r = self._국내({k: v for k, v in self.리노.items() if not k.endswith("_now")})
        assert (r["revenue"], r["roe"]) == (1.5e11, 6.0)

    def test_해외는_요약이_있어도_호가의_EPS_가_먼저(self):
        """실적을 발표한 다음 날 — 요약은 막히면 며칠씩 묵고 호가는 날마다 온다. 매출·ROE 는 요약의 것 그대로"""
        기초 = [{"symbol": "QZQ", "price": 100.0, "market_cap": 1e10, "country": "United States"}]
        요약 = [{"symbol": "QZQ", "price": 100.0, "market_cap": 1e10, "eps": 5.0, "per": 20.0, "forward_eps": 6.0, "forward_per": 16.67,
               "forward_eps_growth": 20.0, "roe": 12.0, "revenue": 9e9, "info_at": time.time()}]
        호가 = {"us_q": 원천표("us_q", {"QZQ": {"eps": 8.0, "forward_eps": 10.0}})}
        r = 만들기("US", 기초, 요약, 호가).한줄("QZQ")
        assert (r["eps"], r["per"], r["forward_eps"], r["forward_per"], r["forward_eps_growth"]) == (8.0, 12.5, 10.0, 10.0, 25.0)
        assert (r["roe"], r["revenue"]) == (12.0, 9e9)
        r = 만들기("US", 기초, 요약, {}).한줄("QZQ")
        assert (r["eps"], r["per"], r["forward_per"]) == (5.0, 20.0, 16.67)

    def test_요약_줄에_어느_분기까지인지_적는다(self):
        from app.services.market.yf_service.screening_row import 스크리닝줄
        시세 = pd.DataFrame({"Close": [100.0, 101.0], "Volume": [1, 1]}, index=pd.date_range("2026-12-23", periods=2))
        줄 = 스크리닝줄("QZQ", "US", {"longName": "QZQ", "mostRecentQuarter": 1790726400}, 시세)
        assert 줄["quarter_end"] == 20260930
        assert 스크리닝줄("QZQ", "US", {"longName": "QZQ"}, 시세)["quarter_end"] is None


def test_자리를_맞추는_셈():
    """_자리맞춤 — 같은 이름표를 먼저 믿고, 한 해 앞의 것은 순이익이 꼭 맞을 때만"""
    from app.services.screening.table.history import _자리맞춤

    def 맞춤(끝, 순익, 야끝, 야순익):
        return _자리맞춤(np.array([끝], float), np.array([순익], float), np.array([야끝], float), np.array([야순익], float))[0]
    오르는 = [100, 105, 110, 116]
    assert 맞춤(2025, 오르는, 2025, 오르는) == 0
    assert 맞춤(2025, 오르는, 2025, [95, 100, 105, 110]) == -1, "6월에 해가 끝나고 SEC 가 한 해 더 새것"
    assert 맞춤(2025, 오르는, 2025, [96, 97, 104.5, 111]) == 0, "우선주 배당 4% — 한 해 앞의 것과도 비슷하면 같은 이름표를 믿는다"
    assert 맞춤(2025, 오르는, 2026, [105, 110, 116, 130]) == 1
    assert 맞춤(2025, 오르는, 2026, 오르는) == 0, "1월에 해가 끝난다"
    assert np.isnan(맞춤(2025, 오르는, 2025, [500, 1, 900, 3])) and np.isnan(맞춤(2025, 오르는, 2030, 오르는))
    assert np.isnan(맞춤(2025, [np.nan, np.nan, np.nan, 116], 2025, [np.nan, np.nan, np.nan, 116])), "한 해만 맞는 것은 우연일 수 있다"
