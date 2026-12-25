"""야후가 뺀 총매출 되살리기 — 쿠팡 매출이 실제의 76%, 비자가 1.3배, 필립모리스가 2.3배로 나오던 것.

야후가 2026-12 에 'Total Revenue' 줄을 빼 'Operating Revenue' 를 매출로 읽었는데, 둘이 다른 회사가 있다. 야후의 영업이익은
총매출 − 총비용이라 더하면 총매출이 되돌아온다(운영 자료 1,400곳으로 확인 — yf_service.되살린_총매출).
"""
import asyncio

import pandas as pd
import pytest
from helpers import 한몸

from app.api.routes.stocks import metrics
from app.core.cache import cache
from app.services.fundamentals import fundamentals_service as FS
from app.services.market import yahoo_financials as 야후재무

Y = 한몸("app.services.market.yf_service")


@pytest.fixture(autouse=True)
def _비우기():
    cache.clear()
    yield
    cache.clear()


def _시계열답(값들: dict, 돈="USD") -> dict:
    """야후 재무 시계열의 답 모양. 돈 — 숫자마다 붙어 오는 돈 이름표(또는 {날: 돈})"""
    return {"timeseries": {"result": [{"meta": {"type": [항목]}, "timestamp": [1], 항목: [
        {"asOfDate": 날, "currencyCode": 돈.get(날) if isinstance(돈, dict) else 돈, "reportedValue": {"raw": v}}
        for 날, v in 칸들.items()]} for 항목, 칸들 in 값들.items()]}}


#: 실제 비율 그대로 — 쿠팡(영업수익이 매출의 한 갈래), 필립모리스(담배세를 빼기 전)
쿠팡 = {"annualOperatingRevenue": {"2024-12-31": 230.0, "2025-12-31": 262.0},
      "annualOperatingIncome": {"2024-12-31": 4.0, "2025-12-31": 5.0},
      "annualTotalExpenses": {"2024-12-31": 299.0, "2025-12-31": 340.0},
      "annualNetIncome": {"2025-12-31": 2.0},
      "quarterlyOperatingRevenue": {"2026-06-30": 68.0, "2026-09-30": 70.0},
      "quarterlyOperatingIncome": {"2026-06-30": 1.0, "2026-09-30": 2.0},
      "quarterlyTotalExpenses": {"2026-09-30": 91.0},
      "trailingOperatingRevenue": {"2026-09-30": 276.0}, "trailingOperatingIncome": {"2026-09-30": 6.0},
      "trailingTotalExpenses": {"2026-09-30": 358.0}}


def _모음(값들, 돈="USD"):
    return 야후재무._모으기(_시계열답(값들, 돈=돈)["timeseries"]["result"])


class Test되살리기:
    def test_영업이익에_총비용을_더한다(self):
        assert Y.되살린_총매출({"가": 262.0, "나": 100.0}, {"가": 5.0, "나": 20.0}, {"가": 340.0, "나": 81.0}) == (
            {"가": 345.0, "나": 100.0}, True), "1% 다른 해는 야후의 숫자 그대로"

    @pytest.mark.parametrize("셋", [
        ({"가": 100.0}, {"가": 20.0}, {"가": 80.0}), ({"가": 100.0}, {"가": 20.0}, {"가": 81.9}),
        ({"가": 100.0}, {}, {"가": 80.0}), ({"가": 100.0}, {"가": 20.0}, {}),        # 은행 — 총비용이 없다
        ({}, {}, {}), ({"가": 100.0}, {"가": -90.0}, {"가": 80.0}),                  # 더해서 음수면 되살린 것이 아니다
    ])
    def test_다른_해가_없으면_어긋난_회사가_아니다(self, 셋):
        assert Y.되살린_총매출(*셋)[1] is False


class Test재무표:
    def test_어긋난_회사는_분기와_최근_1년도(self):
        값 = _모음(쿠팡, 돈="USD")
        assert 값["annualTotalRevenue"] == {"2024-12-31": (303.0, "USD"), "2025-12-31": (345.0, "USD")}
        assert 값["quarterlyTotalRevenue"] == {"2026-09-30": (93.0, "USD")}, "총비용이 없는 분기는 빈칸 — 한 갈래를 매출로 보이지 않게"
        assert 값["trailingTotalRevenue"] == {"2026-09-30": (364.0, "USD")}
        assert not [k for k in 값 if k.endswith("OperatingRevenue")]

    def test_맞는_회사는_그대로(self):
        맞음 = {"annualOperatingRevenue": {"2024-12-31": 90.0, "2025-12-31": 100.0}, "annualOperatingIncome": {"2025-12-31": 20.0},
              "annualTotalExpenses": {"2025-12-31": 80.0}, "quarterlyOperatingRevenue": {"2025-12-31": 30.0}}
        값 = _모음(맞음)
        assert not [k for k in 값 if k.endswith("TotalRevenue")]
        assert 값["annualOperatingRevenue"] == {"2024-12-31": (90.0, "USD"), "2025-12-31": (100.0, "USD")}, \
            "총비용을 모르는 해도 지우지 않는다"

    def test_분기만_어긋난_회사는_분기만(self):
        """스냅(실제 숫자) — 연간은 총매출인데 분기는 광고 매출이고, 4분기는 연간에서 셋을 뺀 값이라 거꾸로 크다"""
        스냅 = {"annualOperatingRevenue": {"2025-12-31": 5.931}, "annualOperatingIncome": {"2025-12-31": -0.5},
              "annualTotalExpenses": {"2025-12-31": 6.431},
              "quarterlyOperatingRevenue": {"2025-09-30": 1.317, "2025-12-31": 2.230},
              "quarterlyOperatingIncome": {"2025-09-30": -0.128, "2025-12-31": 0.05},
              "quarterlyTotalExpenses": {"2025-09-30": 1.635, "2025-12-31": 1.666}}
        값 = _모음(스냅)
        assert {날: round(v, 3) for 날, (v, _) in 값["quarterlyTotalRevenue"].items()} == {"2025-09-30": 1.507, "2025-12-31": 1.716}
        assert "annualTotalRevenue" not in 값 and 값["annualOperatingRevenue"]["2025-12-31"][0] == 5.931

    def test_야후가_총매출을_다시_주면_그것을(self):
        값 = _모음({**쿠팡, "annualTotalRevenue": {"2025-12-31": 346.0}})
        assert 값["annualTotalRevenue"] == {"2025-12-31": (346.0, "USD")} and "quarterlyTotalRevenue" not in 값

    def test_탭이_읽는_표에_들어간다(self):
        표 = 야후재무._읽기(_시계열답(쿠팡, 돈={"2024-12-31": "KRW", "2025-12-31": "USD"})["timeseries"]["result"])
        assert Y.야후손익(표["financials"], "2025-12-31")["매출"] == 345.0
        assert Y.야후손익(표["quarterly_financials"], "2026-09-30")["매출"] == 93.0
        assert Y.야후손익(표["quarterly_financials"], "2026-06-30")["매출"] is None
        assert 표["financials"].돈 == {"2024-12-31": "KRW", "2025-12-31": "USD"}

    def test_총비용도_묻는다(self):
        assert "Total Expenses" in 야후재무._손익


class Test화면:
    def test_재무제표와_지표_추이의_매출(self, monkeypatch):
        """두 탭이 한 벌을 나눠 쓴다 — 매출과 이익률이 총매출 기준이다"""
        monkeypatch.setattr(야후재무, "_받기", lambda 주소, 값들: _시계열답(쿠팡))
        r = asyncio.run(FS._yf_financials("CPNG", "US"))
        assert [(x["period"], x["revenue"]) for x in r["annual"]] == [("2024-12-31", 303), ("2025-12-31", 345)]
        assert r["annual"][-1]["op_income"] == 5 and r["quarterly"][-1]["revenue"] == 93

    def test_지표_추이의_매출과_이익률도(self, monkeypatch):
        from fastapi.testclient import TestClient

        from app.main import app

        def 받기(주소, 값들):
            if "type" not in 값들:
                raise OSError("주식 수·종가는 못 받았다")
            return _시계열답(쿠팡)
        monkeypatch.setattr(야후재무, "_받기", 받기)
        r = TestClient(app).get("/api/v1/stocks/US/ZTR1/metrics-history").json()
        assert (r["annual"][-1]["revenue"], r["annual"][-1]["op_margin"]) == (345, 1.45), "262 로 나누면 1.91% 다"

    def test_예전에_받아_둔_기록은_다시_받는다(self):
        assert FS.재무판 >= 3 and metrics.지표판 >= 3


class Test스크리닝_흐름:
    def _표(self, 비용=(299.0, 340.0)):
        return pd.DataFrame({"Operating Revenue": (230.0, 262.0), "Operating Income": (4.0, 5.0), "Total Expenses": 비용,
                             "Net Income Common Stockholders": (1.0, 2.0)},
                            index=[pd.Timestamp("2024-12-31"), pd.Timestamp("2025-12-31")]).T

    def test_4년_막대도_총매출로(self):
        assert Y.연간흐름(self._표())["rev_hist"] == [303, 345]
        assert Y.연간흐름(self._표(비용=(226.0, 257.0)))["rev_hist"] == [230, 262]
        assert Y.연간흐름(self._표(비용=(float("nan"), 340.0)), 주식수=1.0)["rev_hist"] == [None, 345], \
            "어긋난 회사의 모르는 해는 빈칸 — 다른 뜻의 매출을 한 막대에 섞지 않는다"

    def test_예전_판의_흐름은_다시_받는다(self):
        assert "fin_v" in Y.흐름_칸, "지난 사진에서 이어 쓸 때 판도 따라와야 한다"
        assert Y._옛판흐름({"fin_at": 1.0, "eps_basis": None}) and not Y._옛판흐름({"fin_at": 1.0, "fin_v": Y.흐름_판})
        assert not Y._옛판흐름({}), "처음 받는 줄은 판과 상관없이 받는다"
