"""
사용자 요청: "공모주 상장 시가 예측할 수 있는 메뉴를 만들어줘"

자료는 38커뮤니케이션의 세 목록(수요예측결과·청약일정·신규상장)이다. 여기서는
그 페이지 모양(겹겹이 든 표, EUC-KR, 단위가 괄호로 붙은 머리글)을 흉내 낸 가짜
페이지로 읽기·받기·합치기·저장을, 만든 기록으로 예측과 시간순 검증을 본다.
"""
import json
import math
import random
import threading
import time
from datetime import date, timedelta
from urllib.parse import parse_qs, urlparse

import pytest
from helpers import 한몸

from app.core import health

S = 한몸("app.services.ipo_service")


@pytest.fixture(autouse=True)
def _메모리_여유(monkeypatch):
    """뒤에서 받기는 메모리 여유(has_headroom)를 먼저 본다 — 진짜 값을 보면 CI 에서 시험 프로세스가 커졌을 때
    (387/512MB) 받기가 막혀 시험이 흔들린다. 여유가 없을 때는 test_memory_guard 가 본다"""
    from app.core import memory
    monkeypatch.setattr(memory, "has_headroom", lambda *a, **k: True)


# ── 가짜 38 페이지 ───────────────────────────────────────────
def _쪽(제목: str, 머리글: list, 줄들: list) -> bytes:
    """바깥 화면 틀 표 안에 자료 표가 든, EUC-KR 페이지."""
    머리 = "".join(f"<td>{h}</td>" for h in 머리글)
    몸 = "".join(
        "<tr>" + "".join(f"<td>{c}</td>" for c in 줄) + "</tr>"
        f'<tr><td colspan="{len(머리글)}" height="1"></td></tr>'
        for 줄 in 줄들)
    html = (
        '<html><head><meta http-equiv="Content-Type" content="text/html; charset=euc-kr"></head><body>'
        '<table width="100%"><tr><td>'
        '<table><tr><td><a href="/">38커뮤니케이션</a></td><td>공모주</td><td>장외</td><td>게시판</td></tr></table>'
        f'<table width="100%" summary="{제목}"><tr bgcolor="#eeeeee">{머리}</tr>{몸}</table>'
        '</td></tr></table></body></html>')
    return html.encode("cp949")


def _이름(n: str, no: int) -> str:
    return f'<a href="/html/fund/?o=v&no={no}&l=&page=1"><font color="#333">{n}</font></a>'


수요예측_머리 = ["기업명", "예측일", "희망공모가(원)", "공모가(원)", "공모금액<br>(백만원)",
            "기관<br>경쟁률", "의무보유<br>확약", "주간사"]
청약_머리 = ["종목명", "공모주일정", "확정공모가", "희망공모가", "청약경쟁률", "주간사", "분석"]
상장_머리 = ["기업명", "신규상장일", "현재가(원)", "전일비(%)", "공모가(원)", "공모가대비 등락률(%)",
          "시초가(원)", "시초/공모(%)", "첫날종가(원)"]


class _응답:
    def __init__(self, status=200, content=b"", ctype="text/html"):
        self.status_code = status
        self.content = content
        self.headers = {"content-type": ctype}


def _상세쪽(유통="3,500,000 주 (35.20%)", 균등="2 주", 건수="152,345 건",
           청약="1,234.56:1 (비례 2,469.12:1)",
           상장공모="신주모집 : 1,200,000 주 (80%) / 구주매출 : 300,000 주 (20%)",
           총="1,500,000 주", 덧붙임="") -> bytes:
    """38 공모주 상세 페이지 흉내 — 이름칸 | 값칸 이 줄마다 두 쌍씩 든 표들. 값이 None 이면 그 줄을 뺀다.
    (실제 페이지를 열어 보지 못해 알려진 모양을 따랐다 — 칸 이름이 아니라 '유통가능' 같은 말로 읽는다)"""
    def 줄(*칸):
        return "<tr>" + "".join(f"<td>{c}</td>" for c in 칸) + "</tr>"
    공모 = (줄("총공모주식수", 총, "액면가", "500 원") if 총 else "") \
        + (줄("상장공모", 상장공모, "", "") if 상장공모 else "") \
        + 줄("희망공모가액", "10,000 ~ 12,000 원", "청약경쟁률", 청약 or "-") \
        + 줄("확정공모가", "12,000 원", "공모금액", "180 억원")
    결과 = (줄("균등배정", 균등, "", "") if 균등 else "") + (줄("청약건수", 건수, "", "") if 건수 else "")
    html = ('<html><head><meta http-equiv="Content-Type" content="text/html; charset=euc-kr"></head><body>'
            '<table width="100%"><tr><td>'
            '<table><tr><td><a href="/">38커뮤니케이션</a></td><td>공모주</td></tr></table>'
            f'<table summary="공모정보">{공모}</table>'
            f'<table summary="청약결과">{결과}</table>'
            + (f'<table summary="유통">{줄("상장일 유통가능주식수", 유통)}</table>' if 유통 else "")
            + 덧붙임 + '</td></tr></table></body></html>')
    return html.encode("cp949")


def _가짜원천(monkeypatch, 쪽들: dict, 상태=200):
    """쪽들: {("수요예측", 1): bytes, …, ("상세", "2101"): bytes}. 없는 쪽은 마지막 쪽을 다시 준다
    (실제 사이트처럼). 없는 상세 페이지는 값 없는 빈 틀을 준다."""
    물음: list = []

    def get(url, **k):
        물음.append(url)
        if 상태 != 200:
            return _응답(상태)
        # 'o=r' 이 'o=r1' 안에도 들어 있다 — 글자 포함이 아니라 값으로 가른다
        물음칸 = parse_qs(urlparse(url).query)
        o = 물음칸["o"][0]
        if o == "v":
            return _응답(200, 쪽들.get(("상세", 물음칸["no"][0]), _상세쪽(None, None, None, None, None, None)))
        목록 = next(n for n, p in S._목록경로.items() if parse_qs(urlparse(p).query)["o"][0] == o)
        쪽 = int(url.rsplit("page=", 1)[1])
        있는 = sorted(p for (n, p) in 쪽들 if n == 목록)
        if not 있는:
            return _응답(200, _쪽("빈", ["메뉴"], []))
        return _응답(200, 쪽들[(목록, min(쪽, 있는[-1]))])
    monkeypatch.setattr(S.httpx, "get", get)
    return 물음


@pytest.fixture(autouse=True)
def _깨끗이(monkeypatch):
    monkeypatch.setattr(S, "_기록", None)
    monkeypatch.setattr(S, "_받은때", 0.0)
    monkeypatch.setattr(S, "_시도때", 0.0)
    monkeypatch.setattr(S, "_상태", {})
    monkeypatch.setattr(S, "_갱신중", False)
    monkeypatch.setattr(S, "_좋은바탕", None)
    monkeypatch.setattr(S, "쪽_쉼", 0)
    monkeypatch.setattr(S, "상세_쉼", 0)
    monkeypatch.setattr(S, "_db_읽기", lambda: ({}, 0.0, {}))
    monkeypatch.setattr(S, "_db_쓰기", lambda 기록, 상태: None)
    monkeypatch.setattr(S, "_코드붙이기", lambda 기록: None)
    monkeypatch.setattr(S, "_진단보관", {"글": {}, "본말": set(), "칸": [], "본곳": 0})
    monkeypatch.setattr(S, "_판", 0)
    monkeypatch.setattr(S, "_저장때", 0.0)
    monkeypatch.setattr(S, "_남긴값_읽음", False)
    monkeypatch.setattr(S, "_남긴값_읽기", lambda: None)
    monkeypatch.setattr(S, "_남긴값_쓰기", lambda 값: None)
    S._예측보관.clear()
    yield
    S._예측보관.clear()


# ── 글자 → 값 ───────────────────────────────────────────────
class Test글자를_값으로:
    def test_숫자(self):
        assert S._수("12,000원") == 12000 and S._수("-") is None and S._수("") is None

    def test_경쟁률(self):
        assert S._경쟁률("1,234.56:1") == pytest.approx(1234.56)
        assert S._경쟁률("1234.56 : 1") == pytest.approx(1234.56)
        assert S._경쟁률("-") is None and S._경쟁률("0:1") is None, "0 은 아직 없음이다"

    def test_확약_0퍼센트는_값이다(self):
        assert S._퍼센트("0.00%") == 0.0 and S._퍼센트("45.67%") == pytest.approx(45.67)
        assert S._퍼센트("-") is None

    def test_밴드(self):
        assert S._범위("11,000~13,000") == (11000, 13000)
        assert S._범위("15,000") == (15000, 15000) and S._범위("-") == (None, None)

    def test_날짜와_기간(self):
        assert S._날짜("2025.10.13") == date(2025, 10, 13) == S._날짜("2025/10/13")
        assert S._기간("2025.10.13~10.14") == (date(2025, 10, 13), date(2025, 10, 14))
        assert S._기간("2025.12.31~01.02") == (date(2025, 12, 31), date(2026, 1, 2)), "해를 넘긴다"
        assert S._기간("2025.10.13") == (date(2025, 10, 13), date(2025, 10, 13))

    def test_같은_종목을_같은_열쇠로(self):
        assert S.열쇠("에이비씨 바이오") == S.열쇠("(주)에이비씨바이오") == S.열쇠("에이비씨바이오(코스닥)")

    def test_스팩과_리츠는_따로(self):
        assert S.종류("미래에셋비전스팩7호") == "spac" and S.종류("한화제12호스팩") == "spac"
        assert S.종류("케이티리츠") == "reit" and S.종류("에이비씨바이오") == "normal"


# ── 표 읽기 ─────────────────────────────────────────────────
def _수요예측쪽(*줄):
    return _쪽("수요예측결과", 수요예측_머리, list(줄))


class Test표를_머리글로_읽는다:
    def test_수요예측결과(self):
        html = _수요예측쪽(
            [_이름("에이비씨바이오", 2101), "2025.10.01", "11,000~13,000", "15,000", "18,000",
             "1,234.56:1", "45.67%", "미래에셋증권"]).decode("cp949")
        줄들, 이유 = S.읽기_수요예측(html)
        assert 이유 == "" and len(줄들) == 1
        r = 줄들[0]
        assert r["name"] == "에이비씨바이오" and r["no"] == "2101"
        assert (r["band_low"], r["band_high"], r["offer_price"]) == (11000, 13000, 15000)
        assert r["offer_amount"] == 18000 and r["inst_ratio"] == pytest.approx(1234.56)
        assert r["lockup_pct"] == pytest.approx(45.67) and r["forecast_date"] == "2025-10-01"

    def test_칸_순서가_바뀌어도_읽는다(self):
        머리 = ["기업명", "기관경쟁률", "의무보유확약", "희망공모가", "공모가", "예측일"]
        html = _쪽("수요예측결과", 머리, [["가나다", "500:1", "10%", "9,000~10,000", "10,000", "2025.09.01"]]).decode("cp949")
        r = S.읽기_수요예측(html)[0][0]
        assert (r["inst_ratio"], r["lockup_pct"], r["offer_price"]) == (500, 10, 10000)

    def test_청약일정(self):
        html = _쪽("청약일정", 청약_머리, [[_이름("에이비씨바이오", 2101), "2025.10.13~10.14", "15,000",
                                         "11,000~13,000", "1,500.25:1", "미래에셋증권", "분석"]]).decode("cp949")
        r = S.읽기_청약(html)[0][0]
        assert (r["sub_start"], r["sub_end"]) == ("2025-10-13", "2025-10-14")
        assert r["sub_ratio"] == pytest.approx(1500.25) and r["offer_price"] == 15000

    def test_신규상장(self):
        html = _쪽("신규상장", 상장_머리, [["에이비씨바이오", "2025/10/22", "30,000", "+2.0", "15,000",
                                         "+100.0", "33,000", "220.00", "31,500"]]).decode("cp949")
        r = S.읽기_신규상장(html)[0][0]
        assert (r["list_date"], r["offer_price"], r["open_price"], r["close_price"]) == \
            ("2025-10-22", 15000, 33000, 31500), "공모가 대비·시초/공모 칸과 헷갈렸다"

    def test_비슷한_이름의_칸이_앞에_와도_헷갈리지_않는다(self):
        머리 = ["기업명", "공모가대비 등락률(%)", "시초/공모(%)", "신규상장일", "공모가(원)", "시초가(원)"]
        html = _쪽("신규상장", 머리, [["가나다", "+50.0", "180.00", "2025/10/22", "10,000", "18,000"]]).decode("cp949")
        r = S.읽기_신규상장(html)[0][0]
        assert (r["offer_price"], r["open_price"]) == (10000, 18000)

    def test_수요예측_일정_표는_결과로_읽지_않고_일정으로_읽는다(self):
        """처음 배포에서 결과 자리(o=r)에 온 표 — 경쟁률·확약이 없는 '일정' 이었다"""
        머리 = ["종목명", "수요예측일", "희망공모가(원)", "확정공모가", "공모금액(백만)", "주간사"]
        html = _쪽("수요예측일정", 머리, [[_이름("가나바이오", 77), "2025.10.13~10.14", "11,000~13,000",
                                         "-", "18,000", "KB증권"]]).decode("cp949")
        줄들, 이유 = S.읽기_수요예측(html)
        assert 줄들 == [] and "종목명 | 수요예측일" in 이유
        r = S.읽기_수요예측일정(html)[0][0]
        assert (r["forecast_date"], r["band_low"], r["band_high"]) == ("2025-10-13", 11000, 13000)
        assert r["offer_amount"] == 18000 and r["offer_price"] is None and r["underwriter"] == "KB증권"

    def test_수요예측_결과는_경쟁률과_확약만_있으면_읽는다(self):
        for 머리, 줄 in (
            (["기업명", "예측일", "공모희망가(원)", "공모가(원)", "공모금액(백만원)", "기관경쟁률", "의무보유확약", "주간사"],
             ["가나", "2025.10.01", "9,000~11,000", "12,000", "15,000", "1,523.45:1", "38.20%", "증권"]),
            (["기업명", "기관경쟁률", "의무보유확약"], ["가나", "1,523.45:1", "38.20%"]),
        ):
            r = S.읽기_수요예측(_쪽("수요예측결과", 머리, [줄]).decode("cp949"))[0][0]
            assert r["inst_ratio"] == pytest.approx(1523.45) and r["lockup_pct"] == pytest.approx(38.2)
        assert "offer_price" not in r and "band_low" not in r, "표에 없는 칸까지 실었다"

    def test_확약이_줄표면_기관경쟁률이_나왔을_때_0퍼센트(self):
        """원천은 확약 0% 를 목록에 '-' 로 적는다 — 엠비디(2026-11)가 목록은 '-', 상세 페이지는 '의무보유확약 0.00%'.
        기관경쟁률도 아직 없으면 결과 전이라 모른다"""
        html = _수요예측쪽(
            [_이름("엠비디", 2321), "2026.11.02", "9,600~11,700", "7,000", "14,000", "187.10", "-", "하나증권"],
            [_이름("결과전", 2322), "2026.11.20", "9,000~11,000", "-", "-", "-", "-", "증권"],
            [_이름("빈칸", 2323), "2026.11.02", "9,000~11,000", "10,000", "12,000", "300.5", "", "증권"],
            [_이름("확약있음", 2324), "2026.11.02", "9,000~11,000", "10,000", "12,000", "300.5", "12.5%", "증권"],
        ).decode("cp949")
        r = {x["name"]: x for x in S.읽기_수요예측(html)[0]}
        assert r["엠비디"]["inst_ratio"] == pytest.approx(187.1) and r["엠비디"]["lockup_pct"] == 0.0
        assert r["엠비디"]["offer_price"] == 7000
        assert r["결과전"]["inst_ratio"] is None and r["결과전"]["lockup_pct"] is None
        assert r["빈칸"]["lockup_pct"] == 0.0 and r["확약있음"]["lockup_pct"] == pytest.approx(12.5)
        assert S._확약("—", 10.0) == 0.0 and S._확약("–", 10.0) == 0.0 and S._확약(None, 10.0) == 0.0
        assert S._확약("모름", 10.0) is None, "숫자도 줄표도 아닌 글은 0 으로 만들지 않는다"
        assert S._확약("0.00%", None) == 0.0, "확약 0% 는 경쟁률과 상관없이 값이다"

    def test_머리글이_바뀌면_지금_머리글을_이유로_남긴다(self):
        html = _쪽("수요예측결과", ["회사", "날짜", "가격대", "가격", "금액", "비율", "약속", "증권사"],
                   [["가", "2025.01.01", "1~2", "2", "3", "4:1", "5%", "증권"]]).decode("cp949")
        줄들, 이유 = S.읽기_수요예측(html)
        assert 줄들 == [] and "표를 못 찾음" in 이유 and "회사 | 날짜" in 이유
        # 원천의 글을 그대로 옮긴 것임을 밝힌다(원천은 '주간사' 같은 옛 용어를 쓴다)
        assert "원천 표 머리글(그대로)" in 이유

    def test_바깥_틀_표를_자료_표로_보지_않는다(self):
        """바깥 표의 한 칸에 안쪽 표 글자가 다 들어 있어도 그걸 머리글로 쓰지 않는다"""
        html = _수요예측쪽([_이름("가", 1), "2025.10.01", "1,000~2,000", "2,000", "100",
                           "10:1", "1%", "증권"]).decode("cp949")
        표들 = S._표들(html)
        assert len(표들) == 3
        assert len(표들[0]) == 1, "바깥 틀 표에 안쪽 표의 줄이 섞였다"
        assert S.읽기_수요예측(html)[0][0]["name"] == "가"


# ── 받기 ────────────────────────────────────────────────────
class Test받기:
    def test_EUC_KR_로_읽는다(self, monkeypatch):
        _가짜원천(monkeypatch, {("수요예측", 1): _수요예측쪽(
            [_이름("에이비씨바이오", 1), "2025.10.01", "1~2", "2", "3", "4:1", "5%", "증권"])})
        줄들, 이유 = S._목록받기("수요예측", 1)
        assert 줄들[0]["name"] == "에이비씨바이오"

    def test_끝_쪽을_넘으면_멈춘다(self, monkeypatch):
        쪽들 = {("수요예측", p): _수요예측쪽(
            [_이름(f"종목{p}", p), "2025.10.01", "1~2", "2", "3", "4:1", "5%", "증권"]) for p in (1, 2)}
        물음 = _가짜원천(monkeypatch, 쪽들)
        줄들, _ = S._목록받기("수요예측", 30)
        assert [r["name"] for r in 줄들] == ["종목1", "종목2"]
        assert len(물음) == 3, "같은 쪽을 다시 받으면 거기서 멈춰야 한다"

    def test_새_규칙_한참_전까지_가면_멈춘다(self, monkeypatch):
        쪽들 = {("수요예측", p): _수요예측쪽(
            [_이름(f"종목{p}", p), f"{2024 - p * 1}.05.01", "1~2", "2", "3", "4:1", "5%", "증권"]) for p in range(1, 6)}
        물음 = _가짜원천(monkeypatch, 쪽들)
        S._목록받기("수요예측", 30)
        assert len(물음) == 2, "2022년 쪽에서 멈춰야 한다"

    def test_https_가_안_되면_http_로(self, monkeypatch):
        물음: list = []

        def get(url, **k):
            물음.append(url)
            if url.startswith("https://"):
                raise S.httpx.ConnectError("막힘")
            return _응답(200, _수요예측쪽([_이름("가", 1), "2025.10.01", "1~2", "2", "3", "4:1", "5%", "증권"]))
        monkeypatch.setattr(S.httpx, "get", get)
        assert S._목록받기("수요예측", 1)[0]
        앞 = len(물음)
        S._목록받기("수요예측", 1)
        assert 물음[앞:] == [물음[-1]] and 물음[-1].startswith("http://"), "된 쪽을 기억해 먼저 묻는다"

    def test_처음에는_거슬러_받고_마친_목록은_앞쪽만(self, monkeypatch):
        쪽들 = {("신규상장", p): _쪽("신규상장", 상장_머리, [[f"종목{p}", "2025/10/22", "1", "+0", "10,000", "+1", "12,000", "120", "1"]])
               for p in range(1, 6)}
        물음 = _가짜원천(monkeypatch, 쪽들)
        S.새로받기()
        assert sum("o=nw" in u for u in 물음) == 6, "처음에는 끝까지 거슬러 받는다"
        assert S._상태["신규상장"]["backfilled"] is True
        물음.clear()
        S.새로받기()
        assert sum("o=nw" in u for u in 물음) == S.평소_쪽수

    def test_못_받은_목록은_다음에도_거슬러_받는다(self, monkeypatch):
        """나중에 고친 목록(수요예측결과)이 다른 목록 덕에 '다 받았다' 로 보여
        과거를 영영 안 받으면, 비교할 공모주에 기관경쟁률·확약이 없다"""
        쪽들 = {("신규상장", p): _쪽("신규상장", 상장_머리, [[f"종목{p}", "2025/10/22", "1", "+0", "10,000", "+1", "12,000", "120", "1"]])
               for p in range(1, 4)}
        물음 = _가짜원천(monkeypatch, 쪽들)
        S.새로받기()                                     # 수요예측(결과)은 표가 없어 실패
        assert not S._상태["수요예측"]["backfilled"]
        쪽들.update({("수요예측", p): _수요예측쪽(
            [_이름(f"가{p}", p), "2025.10.01", "1~2", "2", "3", "4:1", "5%", "증권"]) for p in range(1, 5)})
        물음.clear()
        S.새로받기()
        assert sum("o=r1" in u for u in 물음) == 5, "고쳐진 목록을 거슬러 받지 않았다"
        assert sum("o=nw" in u for u in 물음) == S.평소_쪽수

    def test_수요예측_일정도_받아_공모금액을_채운다(self, monkeypatch):
        머리 = ["종목명", "수요예측일", "희망공모가(원)", "확정공모가", "공모금액(백만)", "주간사"]
        _가짜원천(monkeypatch, {
            ("수요예측일정", 1): _쪽("수요예측일정", 머리, [[_이름("가나바이오", 7), "2025.10.13~10.14",
                                                         "11,000~13,000", "13,000", "18,000", "KB증권"]]),
            ("수요예측", 1): _수요예측쪽([_이름("가나바이오", 7), "2025.10.14", "11,000~13,000", "13,000",
                                         "", "1,200:1", "41%", "KB증권"]),
        })
        S.새로받기(쪽수=1)
        r = S.기록들()[S.열쇠("가나바이오")]
        assert r["offer_amount"] == 18000 and r["inst_ratio"] == 1200 and r["lockup_pct"] == 41
        assert S._상태["수요예측일정"]["rows"] == 1

    def test_막히면_이유를_관리자_화면에(self, monkeypatch):
        health.reset()
        _가짜원천(monkeypatch, {}, 상태=403)
        S.새로받기(쪽수=1)
        줄 = {h["name"]: h for h in health.snapshot()}["공모주 수요예측"]
        assert 줄["streak"] == 1 and "HTTP 403" in 줄["last_error"]

    def test_받으면_줄_수를_관리자_화면에(self, monkeypatch):
        health.reset()
        _가짜원천(monkeypatch, {("수요예측", 1): _수요예측쪽(
            [_이름("가", 1), "2025.10.01", "1~2", "2", "3", "4:1", "5%", "증권"])})
        S.새로받기(쪽수=1)
        assert "1줄" in {h["name"]: h for h in health.snapshot()}["공모주 수요예측"]["detail"]


# ── 상세 페이지 ─────────────────────────────────────────────
class Test상세_읽기:
    """사용자: "균등수량, 경쟁률, 비례경쟁률, 상장일 유통물량 등을 넣으면 어때?"

    목록에 없는 값이라 공모주마다 상세 페이지를 한 번 더 받는다. 실제 페이지를 열어 보지
    못해 칸 자리가 아니라 '유통가능' 같은 말로 읽는다 — 모양이 조금 달라도 읽혀야 한다."""

    def test_이름칸_값칸에서_읽는다(self):
        r = S.읽기_상세(_상세쪽().decode("cp949"))
        assert r["float_pct"] == pytest.approx(35.2) and r["float_shares"] == 3_500_000
        assert r["equal_shares"] == 2 and r["sub_accounts"] == 152_345
        assert r["prop_ratio"] == pytest.approx(2469.12)
        assert r["old_pct"] == 20 and r["total_shares"] == 1_500_000
        assert "상장일유통가능주식수" in r["_칸"] and "균등배정" in r["_칸"]

    def test_표가_아니라_글로_적혀_있어도(self):
        글 = ("<p>상장일 유통가능 물량은 4,000,000주(40.5%)이며, 균등 배정 수량은 약 1.53주입니다."
             " 청약건수 98,765건</p>")
        r = S.읽기_상세(_상세쪽(None, None, None, None, None, None, 덧붙임=글).decode("cp949"))
        assert r["float_pct"] == pytest.approx(40.5) and r["float_shares"] == 4_000_000
        assert r["equal_shares"] == pytest.approx(1.53) and r["sub_accounts"] == 98_765

    def test_이름칸을_먼저_본다_글에_다른_퍼센트가_먼저_나와도(self):
        글 = "<p>안내: 유통가능 물량은 상장 1개월 뒤 50%로 늘어납니다.</p>"
        r = S.읽기_상세(_상세쪽(덧붙임="").decode("cp949").replace("<body>", "<body>" + 글))
        assert r["float_pct"] == pytest.approx(35.2)

    def test_긴_글_칸은_이름칸이_아니다(self):
        """화면 틀의 왼쪽 칸(안내 글)이 '유통가능' 을 품고 오른쪽 칸이 페이지 본문 전체라면,
        그 둘을 이름·값으로 읽으면 본문의 첫 % (상장공모 80%)를 유통물량으로 읽는다"""
        본문 = _상세쪽().decode("cp949").split("<body>", 1)[1].rsplit("</body>", 1)[0]
        html = ('<html><body><table><tr><td>공모주 상장일 유통가능주식수와 의무보유 안내는 아래를 보세요</td>'
                f'<td>{본문}</td></tr></table></body></html>')
        assert S.읽기_상세(html)["float_pct"] == pytest.approx(35.2)

    def test_구주매출이_없으면_0(self):
        assert S.읽기_상세(_상세쪽(상장공모="신주모집 : 1,500,000 주 (100%)").decode("cp949"))["old_pct"] == 0
        assert S.읽기_상세(_상세쪽(상장공모="신주모집 : 1,500,000 주 (100%) / 구주매출 : -")
                         .decode("cp949"))["old_pct"] == 0

    def test_균등_몫_전체만_있으면_청약_건수로_나눈다(self):
        """'균등배정 750,000주' 는 계좌당이 아니라 균등 몫 전체다 — 청약한 계좌 수로 나눠야 한 계좌 몫"""
        r = S.읽기_상세(_상세쪽(균등="750,000 주 (50%)").decode("cp949"))
        assert r["equal_shares"] == pytest.approx(750_000 / 152_345, abs=0.01)
        assert "equal_shares" not in S.읽기_상세(_상세쪽(균등="750,000 주 (50%)", 건수=None).decode("cp949")), \
            "청약 건수를 모르면 계좌당 수량도 모른다"

    def test_유통물량_유통주식으로_적어도_읽는다(self):
        """사용자: "공모주에도 균등수량은 안나와" — 38 이 '유통가능' 말고 다른 말로 적을 수 있다"""
        for 이름 in ("상장일 유통물량", "유통주식수(상장일)"):
            쪽 = _상세쪽(유통=None, 덧붙임=f'<table><tr><td>{이름}</td><td>4,100,000 주 (41.0%)</td></tr></table>')
            assert S.읽기_상세(쪽.decode("cp949"))["float_pct"] == pytest.approx(41.0), 이름
        # 이름칸 없이 글로만 '유통물량' · '유통주식' 이라 적어도
        for 글 in ("상장일 유통물량은 4,100,000주(41.0%)입니다", "유통주식 수는 상장일 기준 4,100,000주 (41.0%)"):
            쪽 = _상세쪽(유통=None, 덧붙임=f"<p>{글}</p>")
            assert S.읽기_상세(쪽.decode("cp949"))["float_pct"] == pytest.approx(41.0), 글
        쪽 = _상세쪽(유통=None, 덧붙임='<table><tr><td>유통제한물량</td><td>6,000,000 주 (60.0%)</td></tr></table>')
        assert "float_pct" not in S.읽기_상세(쪽.decode("cp949")), "'유통제한' 을 유통물량으로 읽었다"
        쪽 = _상세쪽(유통=None, 덧붙임="<p>비유통물량은 6,000,000주(60.0%)입니다</p>")
        assert "float_pct" not in S.읽기_상세(쪽.decode("cp949")), "'비유통' 을 유통물량으로 읽었다"
        # 이름칸이 먼저다 — 글에 다른 % 가 먼저 나와도
        쪽 = _상세쪽(유통=None, 덧붙임='<p>유통물량은 상장 1개월 뒤 50%로 늘어난다</p>'
                                     '<table><tr><td>상장일 유통물량</td><td>4,100,000 주 (41.0%)</td></tr></table>')
        assert S.읽기_상세(쪽.decode("cp949"))["float_pct"] == pytest.approx(41.0)
        쪽 = _상세쪽(유통=None, 덧붙임='<p>유통물량은 상장 1개월 뒤 50%로 늘어난다</p>'
                                     '<table><tr><td>유통가능물량(매각제한분 제외)</td>'
                                     '<td>4,100,000 주 (41.0%)</td></tr></table>')
        assert S.읽기_상세(쪽.decode("cp949"))["float_pct"] == pytest.approx(41.0), "이름칸에 '제한' 이 있다고 버렸다"

    def test_최소청약_수량은_균등_수량이_아니다(self):
        r = S.읽기_상세(_상세쪽(유통=None, 균등=None, 덧붙임="<p>균등방식 배정은 최소청약 10주 기준</p>").decode("cp949"))
        assert "equal_shares" not in r, "최소청약 10주를 계좌당 균등 수량으로 읽었다"
        r = S.읽기_상세(_상세쪽(균등="최소청약 10 주 · 계좌당 1.2 주").decode("cp949"))
        assert r["equal_shares"] == pytest.approx(1.2)

    def test_못_읽은_값의_원문_조각을_남긴다(self):
        r = S.읽기_상세(_상세쪽(유통=None, 균등=None, 덧붙임="<p>균등방식 배정은 최소청약 10주 기준</p>").decode("cp949"))
        assert "균등방식 배정은" in r["_글"]["균등"] and "유통" not in r["_글"]
        # 안내 글에 먼저 나온 말이 아니라 값이 적힌 자리를
        쪽 = _상세쪽(유통=None, 균등=None, 건수=None,
                    덧붙임="<p>균등 배정 물량 : 450,000주 / 청약자 117,489명</p>").decode("cp949")
        r = S.읽기_상세(쪽.replace("<body>", "<body><p>균등방식과 비례방식 안내(2024년 개정) — 자세한 설명은 아래 글을 꼭 읽어 보세요</p>"))
        assert "equal_shares" not in r and "450,000주" in r["_글"]["균등"], "안내 글 조각으로는 고칠 단서가 없다"

    def test_유통_비율이_말이_안_되면_버린다(self):
        assert "float_pct" not in S.읽기_상세(_상세쪽(유통="3,500,000 주 (135.2%)").decode("cp949"))

    def test_없는_값은_만들지_않는다(self):
        r = S.읽기_상세(_상세쪽(None, None, None, "-", None, None).decode("cp949"))
        assert not {"float_pct", "float_shares", "equal_shares", "sub_accounts", "prop_ratio",
                    "old_pct", "total_shares"} & set(r)


class Test상세_받기:
    def _기록(self):
        return {
            "상장한": {"name": "상장한", "kind": "normal", "no": "11", "list_date": "2026-09-01",
                    "open_price": 20000, "offer_price": 10000},
            "곧상장": {"name": "곧상장", "kind": "normal", "no": "12", "sub_end": "2099-01-03"},
            "번호없음": {"name": "번호없음", "kind": "normal", "list_date": "2026-09-01"},
            "옛것": {"name": "옛것", "kind": "normal", "no": "13", "list_date": "2022-01-05"},
        }

    def test_상장한_것은_한_번_받고_상장_전_것은_상세_갱신간격마다(self, monkeypatch):
        물음 = _가짜원천(monkeypatch, {("상세", "11"): _상세쪽(), ("상세", "12"): _상세쪽(유통=None)})
        기록 = self._기록()
        진단 = S.상세채우기(기록)
        assert 진단["받음"] == 2 and len(물음) == 2, "번호 없는 것·새 규칙 한참 전 것은 받지 않는다"
        assert 기록["상장한"]["float_pct"] == pytest.approx(35.2) and 기록["상장한"]["detail_done"]
        assert not 기록["곧상장"]["detail_done"] and "float_pct" not in 기록["곧상장"]
        물음.clear()
        S.상세채우기(기록)
        assert 물음 == [], "상세_갱신간격 안에는 다시 받지 않는다"
        for k in ("상장한", "곧상장"):
            기록[k]["detail_at"] -= S.상세_갱신간격 + 1
        S.상세채우기(기록)
        assert len(물음) == 1 and "no=12" in 물음[0], "상장한 뒤 받은 것은 끝, 상장 전 것만 다시"

    def test_상장한_뒤에_한_번_더_받아_마무리(self, monkeypatch):
        _가짜원천(monkeypatch, {("상세", "12"): _상세쪽()})
        기록 = self._기록()
        S.상세채우기(기록)
        기록["곧상장"].update(open_price=30000, offer_price=10000, list_date="2026-10-01")
        기록["곧상장"]["detail_at"] -= S.상세_갱신간격 + 1
        S.상세채우기(기록)
        assert 기록["곧상장"]["detail_done"] and 기록["곧상장"]["equal_shares"] == 2

    def test_읽은_값이_다음에_빠져도_알던_값을_지우지_않는다(self, monkeypatch):
        쪽들 = {("상세", "12"): _상세쪽()}
        _가짜원천(monkeypatch, 쪽들)
        기록 = self._기록()
        S.상세채우기(기록)
        쪽들[("상세", "12")] = _상세쪽(None, None, None, None, None, None)
        기록["곧상장"]["detail_at"] -= S.상세_갱신간격 + 1
        S.상세채우기(기록)
        assert 기록["곧상장"]["float_pct"] == pytest.approx(35.2)

    def test_관리자_줄에_못_읽은_값의_원문을(self, monkeypatch):
        _가짜원천(monkeypatch, {("상세", "12"): _상세쪽(유통=None, 균등=None, 덧붙임="<p>균등방식 최소청약 10주</p>")})
        기록 = self._기록()
        글 = S._상세진단글(S.상세채우기(기록), 기록)
        assert "원문 — 균등: '" in 글 and "균등방식 최소청약" in 글 and "유통: 페이지에 없음" in 글, 글
        _가짜원천(monkeypatch, {("상세", "12"): _상세쪽()})
        기록 = self._기록()
        글 = S._상세진단글(S.상세채우기(기록), 기록)
        assert "균등: 다 읽음" in 글 and "유통: 다 읽음" in 글, "읽은 곳의 조각은 단서가 아니다 — " + 글

    def test_관리자_줄의_단서는_받을_것이_없던_차례에도_남는다(self, monkeypatch):
        """차례마다 받는 곳이 다르다(상장 전 몇 곳만이거나 0곳) — 수백 곳을 다시 읽은 때의 단서가
        다음 차례에 지워지면 관리자가 볼 때는 이미 없다"""
        health.reset()
        monkeypatch.setattr(S, "_데우기", lambda: None)
        _가짜원천(monkeypatch, {("상세", "12"): _상세쪽(균등=None, 건수=None,
                                                      덧붙임="<p>균등 배정 물량 : 450,000주</p>")})
        기록 = self._기록()
        S._상세받기(기록, {})
        S._상세받기(기록, {})                       # 이번엔 받을 것이 없다
        줄 = {h["name"]: h for h in health.snapshot()}["공모주 상세"]["detail"]
        assert "이번 0곳" in 줄 and "균등: '" in 줄 and "450,000주" in 줄 and "유통: 다 읽음" in 줄, 줄
        assert "총공모주식수" in 줄, "페이지에 있던 칸 이름도 남긴다 — " + 줄

    def test_읽는_법이_바뀌면_받아_둔_것도_다시_읽는다(self, monkeypatch):
        """사용자: "유통물량과 균등수량, 구주매출은 여전히 안나와" — 상장한 공모주는 상세를 한 번만
        받아서, 읽는 법을 고쳐도 이미 받아 둔 지난 공모주에는 닿지 않았다"""
        물음 = _가짜원천(monkeypatch, {("상세", "11"): _상세쪽(균등=None, 덧붙임="<p>균등방식 최소청약 10주</p>")})
        기록 = self._기록()
        # 옛 판이 받아 끝낸 것 — '최소청약 10주' 를 균등 수량으로 잘못 읽어 두었다
        기록["상장한"].update(detail_done=True, detail_at=time.time(), equal_shares=10.0)
        S.상세채우기(기록)
        r = 기록["상장한"]
        assert any("no=11" in u for u in 물음), "옛 판으로 읽고 끝낸 것을 다시 받지 않았다"
        assert r["detail_ver"] == S.상세판 and r["float_pct"] == pytest.approx(35.2)
        assert "equal_shares" not in r, "새 판으로 다시 읽었으면 옛 판이 잘못 읽은 값은 버린다"
        물음.clear()
        S.상세채우기(기록)
        assert 물음 == [], "지금 판으로 읽은 것은 다시 받지 않는다(상장 전 것은 상세_갱신간격마다)"

    def test_받을_차례는_안_받은_것_옛_판_다시_볼_것(self, monkeypatch):
        물음 = _가짜원천(monkeypatch, {})
        monkeypatch.setattr(S, "상세_한번", 1)
        옛때 = time.time() - S.상세_갱신간격 - 1
        기록 = {
            "다시볼것": {"name": "다시볼것", "kind": "normal", "no": "1", "sub_end": "2099-01-09",
                     "detail_at": 옛때, "detail_ver": S.상세판},
            "옛판": {"name": "옛판", "kind": "normal", "no": "2", "list_date": "2026-09-01",
                   "detail_at": 옛때, "detail_done": True},
            "안받은것": {"name": "안받은것", "kind": "normal", "no": "3", "list_date": "2025-01-01"},
        }
        for _ in range(3):
            S.상세채우기(기록)
        assert [parse_qs(urlparse(u).query)["no"][0] for u in 물음] == ["3", "2", "1"]

    def test_막혀_있으면_세_곳만_두드린다(self, monkeypatch):
        물음 = _가짜원천(monkeypatch, {}, 상태=403)
        기록 = {f"가{i}": {"name": f"가{i}", "kind": "normal", "no": str(i), "sub_end": "2099-01-01"}
              for i in range(20)}
        진단 = S.상세채우기(기록)
        assert 진단["받음"] == 0 and 진단["실패"] == 3 and "403" in 진단["이유"]
        assert len(물음) == 6, "곳마다 https·http 두 번씩, 세 곳에서 멈춘다"

    def test_수백_곳이면_중간에_남긴다(self, monkeypatch):
        _가짜원천(monkeypatch, {})
        기록 = {f"가{i}": {"name": f"가{i}", "kind": "normal", "no": str(i), "sub_end": "2099-01-01"}
              for i in range(120)}
        남김: list = []
        S.상세채우기(기록, 저장=lambda 기: 남김.append(len(기)))
        assert 남김 == [120, 120], "50곳·100곳에서 남긴다"

    def test_새로받기에서_목록_다음에_받고_관리자_화면에(self, monkeypatch):
        health.reset()
        _가짜원천(monkeypatch, {
            ("수요예측", 1): _수요예측쪽([_이름("에이비씨바이오", 2101), "2025.10.01", "11,000~13,000", "12,000",
                                         "18,000", "1,234:1", "45%", "증권"]),
            ("상세", "2101"): _상세쪽(),
        })
        S.새로받기(쪽수=1)
        r = S.기록들()[S.열쇠("에이비씨바이오")]
        assert r["float_pct"] == pytest.approx(35.2) and r["equal_shares"] == 2
        줄 = {h["name"]: h for h in health.snapshot()}["공모주 상세"]
        assert "이번 1곳" in 줄["detail"] and "유통물량 1" in 줄["detail"] and "균등 1" in 줄["detail"]
        assert "상장일유통가능주식수" in 줄["detail"], "페이지에 있던 칸 이름 — 못 읽으면 고칠 단서"

    def test_상세가_막히면_관리자_화면에_이유(self, monkeypatch):
        health.reset()
        _가짜원천(monkeypatch, {("수요예측", 1): _수요예측쪽(*[
            [_이름(f"가나{i}", i), "2025.10.01", "1~2", "2", "3", "4:1", "5%", "증권"] for i in range(5)])})
        원래 = S.httpx.get
        monkeypatch.setattr(S.httpx, "get", lambda url, **k: _응답(403) if "o=v" in url else 원래(url, **k))
        S.새로받기(쪽수=1)
        줄 = {h["name"]: h for h in health.snapshot()}["공모주 상세"]
        assert 줄["streak"] == 1 and "HTTP 403" in 줄["last_error"]

    def _방금_받은_서버(self, monkeypatch, 기록):
        monkeypatch.setattr(S, "_기록", 기록)
        monkeypatch.setattr(S, "_받은때", time.time())          # 목록은 방금 받았다
        monkeypatch.setattr(S, "_시도때", 0.0)
        monkeypatch.setattr(S, "_상태", {k: {"rows": 10, "reason": ""} for k in S._목록경로})

    def test_목록이_새것이어도_상세가_모자라면_상세만_받는다(self, monkeypatch):
        """사용자: "유통물량 균등수량 안불러오고 있는데" — 상세를 목록과 함께만 받았더니, 배포
        직전에 목록을 받아 둔 서버는 배포 뒤 6시간 동안 상세를 한 번도 받지 않았다"""
        _가짜원천(monkeypatch, {("상세", "2101"): _상세쪽()})
        self._방금_받은_서버(monkeypatch, {"가": {"name": "가", "kind": "normal", "no": "2101",
                                                "sub_end": "2099-01-03"}})
        monkeypatch.setattr(S, "새로받기", lambda *a, **k: pytest.fail("목록은 갱신간격 안이라 다시 받으면 안 된다"))
        assert S._뒤에서_받기() is True
        for _ in range(100):
            if not S._갱신중:
                break
            time.sleep(0.02)
        assert S.기록들()["가"]["float_pct"] == pytest.approx(35.2) and S.기록들()["가"]["equal_shares"] == 2
        assert S._시도때 > 0, "막혀 있으면 실패쉼마다 한 번만 — 시도한 때를 남긴다"

    def test_상세가_다_있으면_따로_받지_않는다(self, monkeypatch):
        self._방금_받은_서버(monkeypatch, {
            "가": {"name": "가", "kind": "normal", "no": "1", "list_date": "2026-09-01", "detail_done": True,
                  "detail_ver": S.상세판},
            "나": {"name": "나", "kind": "normal", "no": "2", "sub_end": "2099-01-03", "detail_at": time.time(),
                  "detail_ver": S.상세판},
        })
        assert S._뒤에서_받기() is False
        S.기록들()["가"]["detail_ver"] = S.상세판 - 1
        불림: list = []
        monkeypatch.setattr(S, "상세만받기", lambda: 불림.append(1))
        assert S._뒤에서_받기() is True, "옛 판으로 읽은 것이 있으면 다시 받는다"
        for _ in range(100):
            if not S._갱신중:
                break
            time.sleep(0.02)
        assert 불림 == [1], "목록은 새것이라 상세만"

    def test_목록_링크에_상세_번호가_없으면_관리자_화면에(self):
        html = _쪽("청약", 청약_머리, [['<a href="javascript:view(12)">가나바이오</a>', "2025.10.13~10.14",
                                        "12,000", "11,000~13,000", "1,234:1", "증권", "분석"]]).decode("cp949")
        r = S.읽기_청약(html)[0][0]
        assert "no" not in r and r["link"] == "javascript:view(12)"
        기록 = {"가나바이오": {**r, "kind": "normal"}}
        글 = S._상세진단글({"받음": 0, "읽은수": {}, "칸": []}, 기록)
        assert "상세 주소 0/1곳" in 글 and "목록 링크에 상세 번호가 없음(예: javascript:view(12))" in 글

    def test_새로_받으면_화면_값을_미리_셈해_둔다(self, monkeypatch):
        _가짜원천(monkeypatch, {("수요예측", 1): _수요예측쪽(
            [_이름("가", 1), "2025.10.01", "1~2", "2", "3", "4:1", "5%", "증권"])})
        S.새로받기(쪽수=1)
        assert S._예측보관.get("값") and S._예측보관["열"] == S._보관열(S.기록들(), S.오늘())


class Test받는_주기:
    """사용자: "자료를 항상 더 빨리 받도록 해줘" — 목록은 6시간 → 30분(상장한 날 시초가가 몇 시간
    늦게 들어왔다). 상장 전 공모주의 상세 페이지는 공모주마다 한 쪽씩이라 따로 1시간."""

    def test_목록은_30분_상세는_1시간(self):
        assert S.갱신간격 == 30 * 60 and S.상세_갱신간격 == 60 * 60

    def test_목록을_받을_때가_돼도_상세는_1시간_안이면_다시_안_받는다(self):
        지금 = time.time()
        기록 = {"가": {"name": "가", "kind": "normal", "no": "1", "sub_end": "2099-01-03",
                     "detail_at": 지금 - S.갱신간격 - 1, "detail_ver": S.상세판}}
        assert S._상세받을것(기록, 지금) == []
        기록["가"]["detail_at"] = 지금 - S.상세_갱신간격 - 1
        assert S._상세받을것(기록, 지금) == ["가"]

    def test_30분이_지나면_화면을_열_때_뒤에서_다시_받는다(self, monkeypatch):
        불림 = threading.Event()
        monkeypatch.setattr(S, "_기록", {})
        monkeypatch.setattr(S, "_상태", {k: {"rows": 10, "reason": ""} for k in S._목록경로})
        monkeypatch.setattr(S, "새로받기", lambda *a, **k: 불림.set())
        monkeypatch.setattr(S, "_받은때", time.time() - 29 * 60)
        assert S._뒤에서_받기() is False, "30분 안에는 다시 받지 않는다"
        monkeypatch.setattr(S, "_받은때", time.time() - 31 * 60)
        assert S._뒤에서_받기() is True and 불림.wait(3)


# ── 합치기 ──────────────────────────────────────────────────
class Test세_목록을_합친다:
    def test_한_종목_기록으로(self):
        기록: dict = {}
        S.합치기(기록, [{"name": "에이비씨바이오", "inst_ratio": 1200.0, "lockup_pct": 0.0, "offer_price": 15000}])
        S.합치기(기록, [{"name": "에이비씨 바이오", "sub_ratio": 1500.0, "sub_start": "2025-10-13"}])
        S.합치기(기록, [{"name": "(주)에이비씨바이오", "list_date": "2025-10-22", "open_price": 33000,
                        "offer_price": 15000}])
        assert len(기록) == 1
        r = next(iter(기록.values()))
        assert (r["inst_ratio"], r["sub_ratio"], r["open_price"]) == (1200.0, 1500.0, 33000)
        assert r["lockup_pct"] == 0.0, "확약 0% 를 '없음' 으로 지웠다"

    def test_빈_칸이_알던_값을_지우지_않는다(self):
        기록: dict = {}
        S.합치기(기록, [{"name": "가", "inst_ratio": 900.0}])
        S.합치기(기록, [{"name": "가", "inst_ratio": None, "underwriter": ""}])
        assert 기록["가"]["inst_ratio"] == 900.0


# ── 일정표에서 빠진 공모주 ──────────────────────────────────
일정_머리 = ["종목명", "수요예측일", "희망공모가(원)", "확정공모가", "공모금액(백만)", "주간사"]


def _일정쪽(*이름날):
    """수요예측일정 한 쪽 — (이름, 수요예측일)"""
    return _쪽("수요예측일정", 일정_머리, [[_이름(n, 3000 + i), d, "10,000~12,000", "", "20,000", "증권"]
                                     for i, (n, d) in enumerate(이름날)])


def _청약쪽(*이름날):
    """청약일정 한 쪽 — (이름, 청약 시작일)"""
    return _쪽("청약일정", 청약_머리, [[_이름(n, 3000 + i), f"{d}~{d[5:]}", "", "10,000~12,000", "", "증권", ""]
                                   for i, (n, d) in enumerate(이름날)])


class Test일정표에서_빠지면:
    """사용자: "공모청약날인데도 공모가예측이 안되는 종목이 있어" — 씨앤엠·제이앤티지는 2026-11-11 수요예측 뒤 상장을
    철회했다. 원천은 일정표에서 지웠는데 받아 둔 일정(청약 11/12~13)이 남아 '확정 공모가가 나오면 예측해요' 로 청약
    날까지 떠 있었고, 청약 아침 알림·달력에도 남았다"""
    일정 = [("가나", "2026.11.03"), ("씨앤엠", "2026.11.03"), ("다라", "2026.11.10"), ("마바", "2026.11.16")]
    청약 = [("가나", "2026.11.12"), ("씨앤엠", "2026.11.12"), ("다라", "2026.11.19")]

    def _받기(self, monkeypatch, 일정, 청약):
        _가짜원천(monkeypatch, {("수요예측일정", 1): _일정쪽(*일정), ("청약", 1): _청약쪽(*청약)})
        S.새로받기(쪽수=1)
        return S.기록들()

    def test_두_일정표_모두에서_빠지면_철회로_보고_어디에도_안_보인다(self, monkeypatch):
        from app.services import ipo_calendar, push_service
        self._받기(monkeypatch, self.일정, self.청약)
        assert not any(r.get("gone") for r in S.기록들().values())
        기록 = self._받기(monkeypatch, [x for x in self.일정 if x[0] != "씨앤엠"], [x for x in self.청약 if x[0] != "씨앤엠"])
        assert 기록[S.열쇠("씨앤엠")]["gone"] == S.오늘().isoformat()
        assert [k for k, r in 기록.items() if r.get("gone")] == [S.열쇠("씨앤엠")]
        그날 = date(2026, 11, 12)
        assert "씨앤엠" not in [r["name"] for r in S._다가오는(기록, 그날)]
        assert "가나" in [r["name"] for r in S._다가오는(기록, 그날)]
        assert [r["name"] for r in push_service.오늘_청약(기록, 그날)] == ["가나"], "철회한 공모주를 청약하라고 알렸다"
        assert "씨앤엠" not in [r["name"] for r in ipo_calendar.고르기(기록, 그날)]
        assert "씨앤엠" not in [r["name"] for r in ipo_calendar.고르기(기록, 그날, 이름="씨앤엠")]
        다시볼때 = time.time() + 2 * S.상세_갱신간격                              # 상장 전 것을 다시 받을 때
        assert S.열쇠("가나") in S._상세받을것(기록, 다시볼때)
        assert S.열쇠("씨앤엠") not in S._상세받을것(기록, 다시볼때), "철회한 것의 상세를 계속 받는다"

    def test_다시_보이면_표시를_뗀다(self, monkeypatch):
        self._받기(monkeypatch, self.일정, self.청약)
        self._받기(monkeypatch, [x for x in self.일정 if x[0] != "씨앤엠"], [x for x in self.청약 if x[0] != "씨앤엠"])
        기록 = self._받기(monkeypatch, self.일정, [("씨앤엠", "2026.12.01"), *self.청약[:1]])   # 미뤘다가 다시 잡았다
        assert "gone" not in 기록[S.열쇠("씨앤엠")] and 기록[S.열쇠("씨앤엠")]["sub_start"] == "2026-12-01"

    def test_한_일정표에만_있어도_빠진_것이_아니다(self, monkeypatch):
        self._받기(monkeypatch, self.일정, self.청약)
        기록 = self._받기(monkeypatch, self.일정, [x for x in self.청약 if x[0] != "씨앤엠"])
        assert not 기록[S.열쇠("씨앤엠")].get("gone")

    def test_받은_범위보다_앞의_것과_상장한_것은_보지_않는다(self, monkeypatch):
        self._받기(monkeypatch, [("옛날", "2026.09.01"), *self.일정], [("옛날", "2026.09.10"), *self.청약])
        S._기록[S.열쇠("가나")]["open_price"] = 15000                    # 상장했다 — 일정표에서 빠지는 게 맞다
        기록 = self._받기(monkeypatch, [x for x in self.일정 if x[0] != "가나"], [x for x in self.청약 if x[0] != "가나"])
        assert not 기록[S.열쇠("옛날")].get("gone"), "받은 쪽들보다 앞 날짜인 것을 빠졌다고 봤다"
        assert not 기록[S.열쇠("가나")].get("gone"), "상장한 것을 빠졌다고 봤다"

    def test_상장해서_목록에서_빠진_것은_잘못_읽었나를_셀_때_넣지_않는다(self, monkeypatch):
        일곱 = [(n, f"2026.11.0{i + 1}") for i, n in enumerate("가나다라마바사")]
        self._받기(monkeypatch, 일곱, [(n, "2026.11.2" + d[-1]) for n, d in 일곱])
        for n in "나다라":
            S._기록[S.열쇠(n)]["open_price"] = 15000
        남은 = [x for x in 일곱 if x[0] not in "나다라마"]                 # 나다라는 상장해 목록에서 빠졌고, 마는 철회
        기록 = self._받기(monkeypatch, 남은, [(n, "2026.11.2" + d[-1]) for n, d in 남은])
        assert [r["name"] for r in 기록.values() if r.get("gone")] == ["마"], "상장한 것까지 세어 표를 안 믿었다"

    def test_많이_빠졌으면_표를_잘못_읽은_것으로_보고_아무것도_안_단다(self, monkeypatch):
        """범위 안의 3분의 1 넘게 빠지면 철회가 아니라 표가 바뀐 것이다 — 다가오는 공모주가 통째로 사라지면 안 된다"""
        self._받기(monkeypatch, self.일정, self.청약)
        기록 = self._받기(monkeypatch, [("마바", "2026.11.16"), ("새것", "2026.11.03")],
                          [("새것", "2026.11.12")])
        assert not any(r.get("gone") for r in 기록.values())

    def test_전에_빠진_것은_새_철회를_가리지_않는다(self, monkeypatch):
        """빠진 것이 쌓여도 — 이미 빠짐 표시가 붙은 것은 '표를 잘못 읽었나' 를 셀 때 넣지 않는다"""
        여섯 = [(f"공모{i}", "2026.11.0" + str(i + 1)) for i in range(6)]
        청약 = [(n, "2026.11.2" + d[-1]) for n, d in 여섯]
        self._받기(monkeypatch, 여섯, 청약)
        남은 = lambda 빼기: ([x for x in 여섯 if x[0] not in 빼기], [x for x in 청약 if x[0] not in 빼기])  # noqa: E731
        기록 = self._받기(monkeypatch, *남은({"공모2", "공모3"}))                 # 둘이 철회(6곳 중 2곳)
        assert sorted(r["name"] for r in 기록.values() if r.get("gone")) == ["공모2", "공모3"]
        기록 = self._받기(monkeypatch, *남은({"공모2", "공모3", "공모4"}))         # 하나 더
        assert sorted(r["name"] for r in 기록.values() if r.get("gone")) == ["공모2", "공모3", "공모4"]
        # 가장 앞 날짜의 것이 빠지면 받은 쪽들 밖으로 밀려난 것과 가를 수 없다 — 빠졌다고 하지 않는다
        기록 = self._받기(monkeypatch, *남은({"공모0", "공모2", "공모3", "공모4"}))
        assert not 기록[S.열쇠("공모0")].get("gone")

    def test_받기_전_기록은_고치지_않는다(self, monkeypatch):
        """빠짐 표시는 새로 받은 기록에만 — 받기 전 기록(_기록)과 나눠 쓰는 줄을 그 자리에서 고치지 않는다"""
        self._받기(monkeypatch, self.일정, self.청약)
        전 = S._기록[S.열쇠("씨앤엠")]
        self._받기(monkeypatch, [x for x in self.일정 if x[0] != "씨앤엠"], [x for x in self.청약 if x[0] != "씨앤엠"])
        assert "gone" not in 전 and S._기록[S.열쇠("씨앤엠")]["gone"]


# ── 저장 ────────────────────────────────────────────────────
class Test다시_떠도_남는다:
    def test_DB_에_남기고_다시_읽는다(self, tmp_path, monkeypatch):
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker

        from app.db import database
        from app.models.stock import IpoSnapshot
        엔진 = create_engine(f"sqlite:///{tmp_path}/ipo.db")
        IpoSnapshot.__table__.create(엔진)
        monkeypatch.setattr(database, "SessionLocal", sessionmaker(bind=엔진))
        monkeypatch.undo()        # _깨끗이 가 막아 둔 DB 함수를 풀고 다시 깐다
        monkeypatch.setattr(database, "SessionLocal", sessionmaker(bind=엔진))
        monkeypatch.setattr(S, "_기록", None)
        monkeypatch.setattr(S, "쪽_쉼", 0)
        monkeypatch.setattr(S, "상세_쉼", 0)
        monkeypatch.setattr(S, "_코드붙이기", lambda 기록: None)
        _가짜원천(monkeypatch, {("수요예측", 1): _수요예측쪽(
            [_이름("에이비씨바이오", 1), "2025.10.01", "1~2", "2", "3", "4:1", "5%", "증권"])})
        S.새로받기(쪽수=1)
        monkeypatch.setattr(S, "_기록", None)            # 서버가 다시 떴다
        monkeypatch.setattr(S, "_받은때", 0.0)
        assert "에이비씨바이오" in S.기록들()
        assert S._받은때 > 0, "언제 받은 것인지도 남아야 다시 받을 때를 안다"
        엔진.dispose()

    def test_하나도_못_받으면_있던_기록을_덮지_않는다(self, monkeypatch):
        써짐: list = []
        monkeypatch.setattr(S, "_db_쓰기", lambda 기록, 상태: 써짐.append(1))
        monkeypatch.setattr(S, "_기록", {"가": {"name": "가"}})
        _가짜원천(monkeypatch, {}, 상태=500)
        S.새로받기(쪽수=1)
        assert 써짐 == [] and "가" in S.기록들()


# ── 만든 기록 ────────────────────────────────────────────────
def _만든기록(n=70, 시작=date(2023, 7, 3), 씨앗=1, 잡음=0.08) -> dict:
    """y = 기관·확약·청약이 클수록 높게 시작하는 세상."""
    rnd = random.Random(씨앗)
    기록 = {}
    for i in range(n):
        d = 시작 + timedelta(days=7 * i)
        기관 = rnd.choice([50, 150, 400, 800, 1200, 1600])
        확약 = rnd.uniform(0, 60)
        청약 = rnd.choice([30, 200, 800, 1500, 2500])
        y = 0.15 * math.log1p(기관) + 0.01 * 확약 + 0.05 * math.log1p(청약) - 1.0 + rnd.gauss(0, 잡음)
        배율 = min(max(math.exp(y), 0.6), 4.0)
        기록[f"T{i}"] = {"name": f"테스트{i}", "kind": "normal", "list_date": d.isoformat(),
                         "offer_price": 10000, "open_price": round(10000 * 배율),
                         "inst_ratio": 기관, "lockup_pct": 확약, "sub_ratio": 청약,
                         "band_low": 8000, "band_high": 10000, "offer_amount": 20000}
    return 기록


def _대상(**k):
    기본 = {"name": "대상", "kind": "normal", "offer_price": 10000, "inst_ratio": 800,
          "lockup_pct": 20, "sub_ratio": 800, "band_low": 8000, "band_high": 10000, "offer_amount": 20000}
    return {**기본, **k}


def _유통기록(n=200, 씨앗=5) -> dict:
    """시초가가 상장일 유통물량에 크게 갈리는 세상 — 적게 풀릴수록 높게 시작한다."""
    rnd = random.Random(씨앗)
    시작 = S.오늘() - timedelta(days=4 * n)
    기록 = {}
    for i in range(n):
        기관 = rnd.choice([50, 150, 400, 800, 1200, 1600])
        확약 = rnd.uniform(0, 60)
        청약 = rnd.choice([30, 200, 800, 1500, 2500])
        유통 = rnd.uniform(15, 50)
        y = (0.15 * math.log1p(기관) + 0.01 * 확약 + 0.05 * math.log1p(청약) - 1.0
             + 2.0 * (0.32 - 유통 / 100) + rnd.gauss(0, 0.08))
        기록[f"F{i}"] = {"name": f"유통{i}", "kind": "normal",
                         "list_date": (시작 + timedelta(days=4 * i)).isoformat(),
                         "offer_price": 10000, "open_price": S.가격으로(10000, math.exp(y)),
                         "inst_ratio": 기관, "lockup_pct": 확약, "sub_ratio": 청약,
                         "band_low": 8000, "band_high": 10000, "offer_amount": 20000,
                         "float_pct": round(유통, 2), "equal_shares": rnd.choice([0.5, 1, 2, 3]), "old_pct": 0.0}
    return 기록


def _국면기록(n=200, 씨앗=1, 국면=0.45, 국면길이=12, 잡음=0.12) -> dict:
    """분위기가 '국면길이' 곳마다 바뀌는 세상 — 2026년 7~8월(연달아 낮게)·9월(연달아 높게)처럼.
    국면이 뜨거우면 기관경쟁률도 조금 높게 나온다. 마지막 상장이 오늘 바로 앞이 되게 깐다."""
    rnd = random.Random(씨앗)
    시작 = S.오늘() - timedelta(days=4 * n)
    기록, 층 = {}, 0.0
    for i in range(n):
        if i % 국면길이 == 0:
            층 = rnd.choice([-국면, 0.0, 국면])
        밀기 = 1 if 층 > 0 else (-1 if 층 < 0 else 0)
        기관 = rnd.choice([50, 150, 400, 800, 1200, 1600][max(0, 밀기):6 + min(0, 밀기)])
        확약 = rnd.uniform(0, 60)
        청약 = rnd.choice([30, 200, 800, 1500, 2500])
        y = 0.15 * math.log1p(기관) + 0.01 * 확약 + 0.05 * math.log1p(청약) - 1.0 + 층 + rnd.gauss(0, 잡음)
        기록[f"R{i}"] = {"name": f"국면{i}", "kind": "normal",
                         "list_date": (시작 + timedelta(days=4 * i)).isoformat(),
                         "offer_price": 10000, "open_price": S.가격으로(10000, math.exp(y)),
                         "inst_ratio": 기관, "lockup_pct": 확약, "sub_ratio": 청약,
                         "band_low": 8000, "band_high": 10000, "offer_amount": 20000}
    return 기록


오늘 = date(2025, 1, 1)


class Test예측:
    def test_수요가_셀수록_높게_본다(self):
        기록 = _만든기록()
        센 = S.예측하기(기록, _대상(inst_ratio=1600, lockup_pct=55, sub_ratio=2500), 오늘)
        약한 = S.예측하기(기록, _대상(inst_ratio=50, lockup_pct=2, sub_ratio=30), 오늘)
        assert 센["ok"] and 약한["ok"]
        assert 센["ratio"] > 약한["ratio"] * 1.5, (센["ratio"], 약한["ratio"])

    def test_가격은_첫날_범위_안이고_호가에_맞는다(self):
        p = S.예측하기(_만든기록(), _대상(offer_price=12_345), 오늘)
        assert 0.6 * 12_345 <= p["price"] <= 4.0 * 12_345
        assert p["price"] % S.호가단위(p["price"]) == 0

    def test_호가단위(self):
        for 가격, 단위 in ((1_999, 1), (2_000, 5), (4_999, 5), (5_000, 10), (19_999, 10), (20_000, 50),
                         (49_999, 50), (50_000, 100), (199_999, 100), (200_000, 500), (500_000, 1_000)):
            assert S.호가단위(가격) == 단위, 가격

    def test_4배_위로는_안_본다(self):
        assert S.가격으로(15_000, 9.0) == 60_000 and S.가격으로(15_000, 0.1) == 9_000

    def test_비슷한_공모주와_회귀의_가운데(self):
        p = S.예측하기(_만든기록(), _대상(), 오늘)
        이웃, 회귀 = p["parts"]["neighbors_ratio"], p["parts"]["regression_ratio"]
        assert 회귀 is not None
        assert p["ratio"] == pytest.approx(math.sqrt(이웃 * 회귀), rel=2e-3)

    def test_예측_배율도_4배를_넘지_않는다(self):
        기록 = _만든기록()
        for r in 기록.values():
            r["open_price"] = 40_000 if r["inst_ratio"] >= 800 else 10_000
        p = S.예측하기(기록, _대상(inst_ratio=90_000, lockup_pct=99, sub_ratio=90_000), 오늘)
        assert p["ratio"] <= 4.0 and p["price"] <= 40_000

    def test_딱_2배로_시작한_것도_따블이다(self):
        기록 = _만든기록()
        for r in 기록.values():
            r["open_price"] = 20_000
        p = S.예측하기(기록, _대상(), 오늘)
        assert p["p_double"] == 1.0 and p["p_below"] == 0.0

    def test_범위와_확률이_이웃에서_나온다(self):
        p = S.예측하기(_만든기록(), _대상(), 오늘)
        assert p["range"]["low_ratio"] <= p["range"]["high_ratio"]
        assert 0 <= p["p_double"] <= 1 and 0 <= p["p_below"] <= 1
        assert 1 <= len(p["neighbors"]) <= 5 and p["neighbors"][0]["name"].startswith("테스트")

    def test_청약_전이면_청약경쟁률_없이_맞히고_그렇다고_말한다(self):
        p = S.예측하기(_만든기록(), _대상(sub_ratio=None), 오늘)
        assert p["ok"] and "청약경쟁률" in p["missing"] and "청약경쟁률" not in p["used"]

    def test_수요예측_전에는_예측하지_않는다(self):
        p = S.예측하기(_만든기록(), _대상(inst_ratio=None), 오늘)
        assert p == {"ok": False, "reason": "수요예측 결과(기관경쟁률)가 나오면 예측해요"}
        assert S.예측하기(_만든기록(), _대상(offer_price=None), 오늘) == {
            "ok": False, "reason": "확정 공모가가 나오면 예측해요"}

    def test_확약이_없어도_기관경쟁률이_있으면_맞히고_빠졌다고_말한다(self):
        """사용자: "공모청약날인데도 공모가예측이 안되는 종목이 있어. 확정공모가가 정해졌는데 왜 예측을 안하는거야" —
        확약이 없으면 예측을 막았었다. 견줄 항목에서 빠질 뿐이다"""
        p = S.예측하기(_만든기록(), _대상(lockup_pct=None), 오늘)
        assert p["ok"] and "의무보유확약" in p["missing"] and "의무보유확약" not in p["used"]
        assert "기관경쟁률" in p["used"]
        # 확약 0% 는 값이다 — 견준다
        p0 = S.예측하기(_만든기록(), _대상(lockup_pct=0.0), 오늘)
        assert p0["ok"] and "의무보유확약" in p0["used"]

    def test_새_규칙_전_상장은_쓰지_않는다(self):
        """2023-06-26 전에는 시초가가 공모가의 2배에서 막혀 있었다"""
        기록 = _만든기록()
        앞 = S.예측하기(기록, _대상(), 오늘)
        for i in range(30):
            기록[f"옛{i}"] = {**_대상(name=f"옛{i}"), "list_date": f"2022-0{1 + i % 9}-1{i % 9}",
                             "open_price": 6000}
        assert S.예측하기(기록, _대상(), 오늘)["ratio"] == 앞["ratio"]

    def test_기준일_뒤에_상장한_것은_쓰지_않는다(self):
        기록 = _만든기록()
        앞 = S.예측하기(기록, _대상(), date(2024, 6, 1))
        for k, r in 기록.items():
            if r["list_date"] >= "2024-06-01":
                r["open_price"] = 40_000          # 미래가 터무니없어도
        assert S.예측하기(기록, _대상(), date(2024, 6, 1))["ratio"] == 앞["ratio"], "미래를 보고 맞혔다"

    def test_스팩은_스팩끼리(self):
        기록 = _만든기록()
        p = S.예측하기(기록, _대상(name="한화제30호스팩", kind="spac", offer_price=2000), 오늘)
        assert not p["ok"] and "스팩" in p["reason"]
        for i in range(10):
            기록[f"S{i}"] = {**_대상(name=f"가나{i}호스팩", kind="spac", offer_price=2000,
                                    inst_ratio=100 + 50 * i, lockup_pct=2 * i, sub_ratio=200 + 100 * i),
                            "list_date": (date(2024, 1, 5) + timedelta(days=9 * i)).isoformat(),
                            "open_price": 2000 + 30 * i}
        p = S.예측하기(기록, _대상(name="한화제30호스팩", kind="spac", offer_price=2000), 오늘)
        assert p["ok"] and all(n["name"].endswith("스팩") for n in p["neighbors"])

    def test_분위기는_그날_전_상장만(self):
        기록 = {f"A{i}": {"name": f"A{i}", "kind": "normal", "list_date": "2024-03-04",
                         "offer_price": 10000, "open_price": 20000} for i in range(4)}
        기록.update({f"B{i}": {"name": f"B{i}", "kind": "normal", "list_date": "2024-03-11",
                              "offer_price": 10000, "open_price": 10000} for i in range(4)})
        assert S.분위기(기록, date(2024, 3, 11)) == pytest.approx(math.log(2)), "같은 날 상장이 섞였다"
        assert S.분위기(기록, date(2024, 3, 4)) is None
        표 = S.모델(기록).표("normal")
        assert all(x[0]["mood"] == pytest.approx(math.log(2)) for x in 표 if x[2]["name"].startswith("B")), \
            "학습표의 분위기에 같은 날 상장이 섞였다"


class Test시간순_검증:
    def test_그때까지_상장한_것만으로_맞혀_본다(self):
        기록 = _만든기록()
        검증 = S.걸어가며_검증(기록, 최근=20)
        assert 검증["n"] == 20 and len(검증["rows"]) == 20
        assert 검증["median_abs_diff_pct"] is not None and 0 <= 검증["direction_hit"] <= 1
        # 잡음이 작은 세상이라 꽤 맞아야 한다
        assert 검증["median_abs_diff_pct"] < 10, 검증["median_abs_diff_pct"]
        assert 검증["hit_rate"] > 0.6, 검증["hit_rate"]

    def test_잡음이_클수록_덜_맞는다(self):
        """맞힘 비율이 늘 비슷한 값(범위 기준의 50% 처럼)으로 모이면 아무것도 재지 못한다."""
        작은 = S.걸어가며_검증(_만든기록(잡음=0.08), 최근=20)
        큰 = S.걸어가며_검증(_만든기록(잡음=0.4), 최근=20)
        assert 작은["hit_rate"] > 큰["hit_rate"] + 0.3, (작은["hit_rate"], 큰["hit_rate"])
        assert 작은["median_abs_diff_pct"] < 큰["median_abs_diff_pct"]

    def test_자기_결과를_보고_맞히지_않는다(self):
        기록 = _만든기록()
        가운데 = sorted(기록.values(), key=lambda r: r["list_date"])[50]
        앞 = {r["name"]: r["pred_ratio"] for r in S.걸어가며_검증(기록, 최근=30)["rows"]}
        가운데["open_price"] = 39_000 if 가운데["open_price"] < 20_000 else 6_000
        뒤 = {r["name"]: r["pred_ratio"] for r in S.걸어가며_검증(기록, 최근=30)["rows"]}
        assert 앞[가운데["name"]] == 뒤[가운데["name"]], "맞힐 대상의 실제 시초가가 예측에 들어갔다"

    def test_확약이_빈_지난_공모주도_맞혀_본다(self):
        """예전에는 확약이 비면 예측이 막혀 그 공모주가 정확도에서 빠졌다(확약 0% 를 '-' 로 적은 약한 공모주들)"""
        기록 = _만든기록()
        빈 = sorted(기록.values(), key=lambda r: r["list_date"])[-3]
        빈["lockup_pct"] = None
        이름들 = [r["name"] for r in S.걸어가며_검증(기록, 최근=10)["rows"]]
        assert 빈["name"] in 이름들 and len(이름들) == 10

    def test_맞힌_뒤의_결과가_예측을_바꾸지_않는다(self):
        기록 = _만든기록()
        첫 = {r["name"]: r["pred_ratio"] for r in S.걸어가며_검증(기록, 최근=10)["rows"]}
        마지막 = max(기록.values(), key=lambda r: r["list_date"])
        마지막["open_price"] = 40_000
        둘째 = {r["name"]: r["pred_ratio"] for r in S.걸어가며_검증(기록, 최근=10)["rows"]}
        del 첫[마지막["name"]], 둘째[마지막["name"]]
        assert 첫 == 둘째


class Test맞힘_기준:
    """사용자: "270% 300%는 30%p차이가 나는데도 거의 비슷하게 맞췄다고 할 수 있어"
    → "±10으로 해줘" → "±20%로 기준을 바꿔줘"

    맞힘(✓)은 실제 시초가가 예측 시초가의 ±20% 안인지로 가른다. 수익률 %p 로 재면
    많이 오른 공모주일수록 차이가 커 보이고, 예상 범위 안인지로 재면 50% 로 모인다."""

    def _검증(self, monkeypatch, 쌍들):
        """쌍들 — [(예측 배율, 실제 시초가)], 공모가는 10,000원. 예측을 박아 넣고 검증한다."""
        기록, 답 = {}, {}
        for i, (배율, 시초) in enumerate(쌍들):
            이름 = f"맞힘{i}"
            기록[이름] = {"name": 이름, "kind": "normal", "offer_price": 10_000, "open_price": 시초,
                         "list_date": (date(2024, 1, 2) + timedelta(days=7 * i)).isoformat()}
            답[이름] = {"ok": True, "ratio": 배율, "price": S.가격으로(10_000, 배율)}
        monkeypatch.setattr(S.모델, "예측", lambda self, 대상, 기준일=None: 답[대상["name"]])
        검증 = S.걸어가며_검증(기록)
        return 검증, {r["name"]: r for r in 검증["rows"]}

    def test_많이_오른_공모주도_값으로_견준다(self, monkeypatch):
        # 둘 다 30%p 차이 — +270% 예측에 +300%, +20% 예측에 +50%
        _, 줄 = self._검증(monkeypatch, [(3.7, 40_000), (1.2, 15_000)])
        assert 줄["맞힘0"]["pred_price"] == 37_000
        assert 줄["맞힘0"]["diff_pct"] == 8 and 줄["맞힘0"]["hit"], 줄["맞힘0"]
        assert 줄["맞힘1"]["diff_pct"] == 25 and not 줄["맞힘1"]["hit"], 줄["맞힘1"]

    def test_아래로_빗나가도_같은_폭(self, monkeypatch):
        _, 줄 = self._검증(monkeypatch, [(2.0, 16_000), (2.0, 15_800)])
        assert 줄["맞힘0"]["diff_pct"] == -20 and 줄["맞힘0"]["hit"], 줄["맞힘0"]
        assert 줄["맞힘1"]["diff_pct"] == -21 and not 줄["맞힘1"]["hit"], 줄["맞힘1"]

    def test_적힌_정수로_가른다(self, monkeypatch):
        """20.4% 는 화면에 20% 로 적힌다 — 여기에 ✗ 가 붙으면 '±20% 안인데 왜 ✗' 가 된다."""
        _, 줄 = self._검증(monkeypatch, [(1.0, 12_040), (1.0, 12_060)])
        assert 줄["맞힘0"]["diff_pct"] == 20 and 줄["맞힘0"]["hit"], 줄["맞힘0"]
        assert 줄["맞힘1"]["diff_pct"] == 21 and not 줄["맞힘1"]["hit"], 줄["맞힘1"]

    def test_보여_준_예측가와_견준다(self, monkeypatch):
        """예측 시초가는 호가 단위로 맞춰 적힌다(12,005.1 → 12,010원). 적힌 값과 견줘야
        화면의 두 가격으로 셈한 차이와 같다 — 14,470원은 12,010원의 +20.48%(✓)지만,
        맞추기 전 값과 견주면 +20.53%(✗)가 된다."""
        _, 줄 = self._검증(monkeypatch, [(1.20051, 14_470)])
        assert 줄["맞힘0"]["pred_price"] == 12_010
        assert 줄["맞힘0"]["diff_pct"] == 20 and 줄["맞힘0"]["hit"], 줄["맞힘0"]

    def test_요약(self, monkeypatch):
        # 차이 +8 · +25 · −15 · −40 · +3 — ±20% 안은 +8 · −15 · +3
        검증, _ = self._검증(monkeypatch, [(3.7, 40_000), (1.2, 15_000), (2.0, 17_000), (1.0, 6_000),
                                         (1.5, 15_500)])
        assert 검증["hit_band_pct"] == 20
        assert 검증["hit_rate"] == 0.6
        assert 검증["median_abs_diff_pct"] == 15          # 3 · 8 · 15 · 25 · 40 의 가운데
        assert 검증["direction_hit"] == 0.8               # 넷째는 공모가 그대로로 봤는데 아래로 시작
        assert 검증["rows"][0]["name"] == "맞힘4", "최근 상장이 위로 와야 한다"


class Test청약전_정확도:
    """청약할지는 청약 전에 정한다. 그때의 예측은 청약경쟁률·균등 없이 맞힌 값이라 더 빗나가는데,
    '최근 상장' 정확도는 청약 결과까지 넣고 맞힌 값이었다 — 청약 전 예측의 성적을 따로 낸다."""

    def _기록(self, n=30):
        return {f"가{i}": {"name": f"가{i}", "kind": "normal", "offer_price": 10_000, "open_price": 15_000,
                           "sub_ratio": 1000.0, "equal_shares": 2.0, "float_pct": 30.0, "old_pct": 10.0,
                           "list_date": (date(2024, 1, 2) + timedelta(days=7 * i)).isoformat()}
                for i in range(n)}

    def test_청약_결과_없이_맞힌_성적을_따로_낸다(self, monkeypatch):
        본것: list = []

        def 예측(self, 대상, 기준일=None):
            본것.append(대상)
            if 대상.get("sub_ratio") is not None:
                return {"ok": True, "ratio": 1.5}                    # 청약 결과까지 알면 딱 맞힌다
            if 대상["name"] in ("가28", "가29"):
                return {"ok": False, "reason": "못 맞힘"}            # 청약 전에는 못 맞힌 곳
            # 맞혀 볼 스무 곳(가10~가29) 가운데 가20~가27 은 공모가 아래로 볼 만큼 빗나간다
            return {"ok": True, "ratio": 0.9 if 대상["name"] in {f"가{i}" for i in range(20, 28)} else 1.0}
        monkeypatch.setattr(S.모델, "예측", 예측)
        검증 = S.걸어가며_검증(self._기록(), 최근=20)
        assert 검증["n"] == 20 and 검증["hit_rate"] == 1.0
        전 = 검증["pre_sub"]
        assert 전["n"] == 18, "청약 전에 못 맞힌 곳은 세지 않는다"
        # +50% 열 곳, +67% 여덟 곳 — 가운데는 +50%. 공모가 위·아래는 열 곳만 맞혔다
        assert 전["hit_rate"] == 0.0 and 전["median_abs_diff_pct"] == 50
        assert 전["direction_hit"] == pytest.approx(10 / 18, abs=0.001)
        청약전 = [d for d in 본것 if d.get("sub_ratio") is None]
        assert 청약전 and all(d.get("equal_shares") is None for d in 청약전), "균등은 청약 뒤에 나온다"
        assert all(d["float_pct"] == 30.0 and d["old_pct"] == 10.0 for d in 청약전), \
            "유통물량·구주매출은 청약 전에도 안다 — 빼면 실제보다 나쁘게 잰다"

    def test_보정은_청약_결과까지_넣은_예측의_오차로_붙인다(self, monkeypatch):
        """다가오는 공모주를 청약 전에 맞힐 때 붙이는 보정과 같게 — 그래야 화면의 예측과 같은 것을 잰다"""
        def 예측(self, 대상, 기준일=None):
            return {"ok": True, "ratio": 1.2 if 대상.get("sub_ratio") is not None else 1.0}
        monkeypatch.setattr(S.모델, "예측", 예측)
        검증 = S.걸어가며_검증(self._기록(), 최근=20)
        # 늘 1.2 로 봤는데 1.5 로 시작 — 치우침이 한결같아 직전 8곳 오차를 모두 반영하는 넓은 보정이
        # 딱 맞는다. 보정 = log(1.25), 청약 전 1.0 × 1.25 = 12,500원 → +20%.
        # (청약 전 예측의 오차로 보정했다면 log(1.5) 라 0% 가 됐을 것이다)
        assert 검증["method"]["key"] == "base_wide"
        assert 검증["pre_sub"]["median_abs_diff_pct"] == 20, 검증["pre_sub"]


    def test_한눈에도_실린다(self):
        값, _ = S._한눈에값(_만든기록(n=120), S.오늘())
        전 = 값["accuracy"]["pre_sub"]
        assert 전["n"] > 0 and 0 <= 전["hit_rate"] <= 1 and 전["median_abs_diff_pct"] is not None


class Test따블_점검:
    """사용자: "따블확률점검도 해줘" — 화면의 '따블 이상으로 시작 23%' 같은 숫자가 지난 결과에서
    실제로 그만큼 맞았나. 예측한 확률을 구간으로 묶어 실제로 따블이었던 비율과 견준다."""

    def test_구간마다_예측한_확률과_실제_비율(self):
        쌍 = [(0.05, False), (0.15, True), (0.1, False), (0.45, True), (0.55, False), (1.0, True), (0.8, True)]
        r = S._따블점검(쌍)
        assert r["n"] == 7
        assert [(b["from"], b["to"], b["n"]) for b in r["bins"]] == [(0, 20, 3), (40, 60, 2), (80, 100, 2)], \
            "곳이 없는 구간은 빼고, 100% 는 마지막 구간에"
        assert r["bins"][0]["predicted"] == pytest.approx(0.1) and r["bins"][0]["actual"] == pytest.approx(1 / 3, abs=0.001)
        assert r["bins"][1]["predicted"] == pytest.approx(0.5) and r["bins"][1]["actual"] == 0.5
        assert r["bins"][2]["actual"] == 1.0
        assert r["predicted"] == pytest.approx(3.1 / 7, abs=0.001) and r["actual"] == pytest.approx(4 / 7, abs=0.001)
        assert S._따블점검([]) == {"n": 0, "bins": [], "predicted": None, "actual": None}

    def test_걸어가며_그날_고른_방식이_낸_확률로(self, monkeypatch):
        기록 = {f"가{i}": {"name": f"가{i}", "kind": "normal", "offer_price": 10_000,
                         "open_price": 25_000 if i % 2 else 12_000,
                         "list_date": (date(2024, 1, 2) + timedelta(days=7 * i)).isoformat()} for i in range(30)}

        def 예측(self, 대상, 기준일=None):
            따블 = int(대상["name"][1:]) % 2 == 1
            # 다 똑같이 맞혀 '기본' 을 고른다 — 다른 모델의 확률(0.5)을 쓰면 구간이 달라진다
            p = (0.7 if 따블 else 0.1) if (self.반감, self.상세) == (None, False) else 0.5
            return {"ok": True, "ratio": 1.5, "p_double": p}
        monkeypatch.setattr(S.모델, "예측", 예측)
        점검 = S.걸어가며_검증(기록, 최근=20)["double_check"]
        assert 점검["n"] == 20
        assert [(b["from"], b["n"], b["predicted"], b["actual"]) for b in 점검["bins"]] == \
            [(0, 10, 0.1, 0.0), (60, 10, 0.7, 1.0)]
        assert 점검["predicted"] == pytest.approx(0.4) and 점검["actual"] == 0.5

    def test_한눈에도_실린다(self):
        값, _ = S._한눈에값(_만든기록(n=120), S.오늘())
        점검 = 값["accuracy"]["double_check"]
        assert 점검["n"] > 0 and sum(b["n"] for b in 점검["bins"]) == 점검["n"]


class Test방식:
    """사용자: "너무 낮은데 예측률이"

    운영 화면에서 2026년 7~8월에는 연달아 높게, 9월 말부터는 여섯 곳이 연달아 예측보다
    38~92% 높게 시작했다 — 직전 10곳 평균으로 잰 분위기가 바뀐 시장을 늦게 따라갔다.
    빠른 분위기·최근 오차 보정을 더한 네 방식을 걸어가며 맞혀 보고, 그때까지 가장 잘
    맞아 온 것을 쓴다."""

    def test_빠른_분위기는_요즘_상장을_크게_본다(self):
        앞 = [0.0] * 10 + [1.0, 1.0]           # 오래 잠잠하다가 막 두 곳이 뜨겁게 시작
        assert S._분위기값(앞) == pytest.approx(0.2)              # 직전 10곳 평균
        assert S._분위기값(앞, 3) > 0.35
        # 세 곳 앞 상장은 무게가 절반
        무게 = [0.5, 0.5 ** (2 / 3), 0.5 ** (1 / 3), 1.0]
        assert S._분위기값([1.0, 0.0, 0.0, 0.0], 3) == pytest.approx(0.5 / sum(무게))
        assert S._분위기값([1.0, 1.0], 3) is None                 # 셋은 있어야 잰다
        # 직전 20곳까지만 — 그보다 앞은 무게가 1% 도 안 된다
        assert S._분위기값([5.0] + [0.0] * 20, 3) == 0.0

    def test_모델의_학습표와_대상이_같은_분위기를_쓴다(self):
        기록 = _국면기록()
        빠른 = S.모델(기록, 3)
        표 = 빠른.표("normal")
        assert 표[-1][0]["mood"] == pytest.approx(S._분위기값([x[1] for x in 표[:-1]], 3))
        assert 빠른.분위기("normal", S.오늘()) == pytest.approx(S._분위기값([x[1] for x in 표], 3))
        assert S.모델(기록).분위기("normal", S.오늘()) == pytest.approx(S._분위기값([x[1] for x in 표]))

    def test_맞힐_대상도_같은_분위기로_잰다(self, monkeypatch):
        기록 = _국면기록(씨앗=2)
        빠른 = S.모델(기록, 3)
        표 = 빠른.표("normal")                  # 학습표는 미리 — 아래에서는 대상만 잰다
        받은: list = []
        원래 = S.특징
        monkeypatch.setattr(S, "특징", lambda r, 분위기: 받은.append(분위기) or 원래(r, 분위기))
        assert 빠른.예측(_대상(), S.오늘())["ok"]
        assert 받은 == [pytest.approx(S._분위기값([x[1] for x in 표], 3))]
        assert 받은[0] != pytest.approx(S._분위기값([x[1] for x in 표]))

    def _걸음(self, 쌍들, 기준일=date(2025, 3, 10)):
        """[(며칠 전, 실제 y)] → 예측이 늘 0 인 걸음(오차 = 실제 y)"""
        return [({}, 기준일 - timedelta(days=전), y, {열: 0.0 for 열 in self._열들()}) for 전, y in 쌍들]

    @staticmethod
    def _열들():
        return {(b, x) for _, _, b, _, x in S.방식들}

    @staticmethod
    def _나쁨(n):
        """기본 넷(base·fast·base_fix·fast_fix) 밖의 방식 — '유통물량 등' 넷, 넓게 보는 보정, 여러 방식의
        평균 — 고르기 시험에서 늘 크게 빗나가게"""
        return {k: [9.0] * n for k, *_ in S.방식들 if k not in ("base", "fast", "base_fix", "fast_fix")}

    def test_보정은_그날_전_직전_세_곳의_오차_절반(self):
        d = date(2025, 3, 10)
        # 넷째 앞(40일 전)은 직전 세 곳 밖이고, 같은 날 상장은 아직 모른다
        걸음 = self._걸음([(40, 9.0), (30, 0.3), (20, 0.2), (10, 0.1), (0, 9.0)])
        assert S._보정값(걸음, [0.0] * 5, d) == pytest.approx(0.5 * 0.2)

    def test_보정은_오래된_상장을_안_쓰고_한도가_있다(self):
        d = date(2025, 3, 10)
        assert S._보정값(self._걸음([(120, 0.3), (100, 0.3), (91, 0.3)]), [0.0] * 3, d) == 0.0
        assert S._보정값(self._걸음([(30, 2.0), (20, 2.0), (10, 2.0)]), [0.0] * 3, d) == pytest.approx(math.log(1.5))
        assert S._보정값(self._걸음([(30, -2.0), (20, -2.0), (10, -2.0)]), [0.0] * 3, d) == pytest.approx(-math.log(1.5))
        assert S._보정값([], [], d) == 0.0

    def test_그날_전_가장_잘_맞아_온_방식을_고른다(self):
        d = date(2025, 3, 10)
        걸음 = self._걸음([(50 - k, 1.0) for k in range(15)] + [(-5, 1.0)])
        방식값 = {"base": [0.0] * 16, "fast": [0.5] * 16, "base_fix": [0.8] * 16, "fast_fix": [0.95] * 16,
                 **self._나쁨(16)}
        방식값["base"][-1] = 1.0                      # 기준일 뒤의 성적은 보지 않는다
        assert S._고르기(걸음, 방식값, d) == "fast_fix"
        # 덜 쌓였으면(10곳 아래) 기본
        assert S._고르기(걸음[:9], {k: v[:9] for k, v in 방식값.items()}, d) == "base"
        # 같으면 앞의 것
        assert S._고르기(걸음, {k: [0.5] * 16 for k in 방식값}, d) == "base"
        # 같은 날 상장은 아직 결과를 모른다 — 그날 전 9곳뿐이면 덜 쌓인 것
        같은날 = 걸음[:9] + [({}, d, 1.0, {})]
        assert S._고르기(같은날, {k: v[:10] for k, v in 방식값.items()}, d) == "base"

    def test_고를_때는_직전_40곳만_본다(self):
        d = date(2025, 3, 10)
        걸음 = self._걸음([(200 - k, 0.0) for k in range(60)])
        # 오래된 20곳은 fast 가 훨씬 낫고, 직전 40곳 가운데 앞 10곳은 base, 뒤 30곳은 fast 가 조금 낫다
        base = [3.0] * 20 + [0.0] * 10 + [0.2] * 30
        fast = [0.0] * 20 + [1.0] * 10 + [0.1] * 30
        방식값 = {"base": base, "fast": fast, "base_fix": [9.0] * 60, "fast_fix": [9.0] * 60, **self._나쁨(60)}
        assert S._고르기(걸음, 방식값, d) == "base"

    def test_오차는_크기로_잰다(self):
        d = date(2025, 3, 10)
        걸음 = self._걸음([(50 - k, 0.0) for k in range(20)])
        출렁 = [1.0 if k % 2 else -1.0 for k in range(20)]     # 더하면 0 이지만 매번 크게 빗나간다
        방식값 = {"base": 출렁, "fast": [0.1] * 20, "base_fix": [9.0] * 20, "fast_fix": [9.0] * 20, **self._나쁨(20)}
        assert S._고르기(걸음, 방식값, d) == "fast"

    def test_분위기가_바뀌는_세상에서는_기본보다_잘_맞힌다(self):
        고른, 기본 = [], []
        for 씨앗 in (1, 2, 3, 4):
            검증 = S.걸어가며_검증(_국면기록(씨앗=씨앗), 최근=60)
            방식 = {m["key"]: m for m in 검증["methods"]}
            assert set(방식) == {"base", "fast", "base_fix", "fast_fix",
                                 "base_x", "fast_x", "base_fix_x", "fast_fix_x", "base_wide", "avg"}
            assert 검증["median_abs_diff_pct"] <= 방식["base"]["median_abs_diff_pct"], 씨앗
            고른.append(검증["hit_rate"]); 기본.append(방식["base"]["hit_rate"])
        assert sum(고른) > sum(기본) + 0.3, (고른, 기본)

    def test_분위기가_안_바뀌는_세상에서도_손해가_없다(self):
        검증 = S.걸어가며_검증(_만든기록(n=200), 최근=60)
        기본 = next(m for m in 검증["methods"] if m["key"] == "base")
        assert 검증["hit_rate"] >= 기본["hit_rate"] - 0.05, (검증["hit_rate"], 기본)

    def test_지금_보정은_고른_방식의_직전_오차로(self):
        기록 = _국면기록(씨앗=2)
        검증, 지금 = S._검증(기록, 60, S.오늘())
        assert 지금["key"] == 검증["method"]["key"] and 지금["key"].endswith("_fix")
        걸음 = S._걸음(기록, 60 + S.고르기_곳 + S.보정_곳)
        assert 지금["보정"] == pytest.approx(
            S._보정값(걸음, [e[3][(지금["반감"], 지금["상세"])] for e in 걸음], S.오늘()))
        assert 지금["보정"] != 0

    def test_보정해도_줄마다_첫날_범위_안(self):
        for 씨앗 in (2, 3):
            for r in S.걸어가며_검증(_국면기록(씨앗=씨앗, 국면=0.9), 최근=60)["rows"]:
                assert 0.6 <= r["pred_ratio"] <= 4.0 and 0.6 * 10_000 <= r["pred_price"] <= 40_000, r

    def test_줄마다_쓴_방식과_지금_방식을_알려_준다(self):
        검증 = S.걸어가며_검증(_국면기록(씨앗=2), 최근=60)
        assert {r["method"] for r in 검증["rows"]} <= {k for k, *_ in S.방식들}
        assert 검증["method"]["key"] in {k for k, *_ in S.방식들} and 검증["method"]["pick_window"] == 40
        assert 검증["method"]["name"] == dict((k, 이름) for k, 이름, *_ in S.방식들)[검증["method"]["key"]]

    def test_방식을_고르고_보정할_때도_그_뒤_결과는_안_본다(self):
        기록 = _국면기록(씨앗=3)
        순서 = sorted(기록.values(), key=lambda r: r["list_date"])
        가운데 = 순서[-20]
        앞 = {r["name"]: (r["pred_ratio"], r["method"]) for r in S.걸어가며_검증(기록, 최근=40)["rows"]}
        가운데["open_price"] = 39_000 if 가운데["open_price"] < 20_000 else 6_000
        뒤 = {r["name"]: (r["pred_ratio"], r["method"]) for r in S.걸어가며_검증(기록, 최근=40)["rows"]}
        그때까지 = {r["name"] for r in 순서 if r["list_date"] <= 가운데["list_date"]}
        assert all(앞[n] == 뒤[n] for n in 앞 if n in 그때까지), "맞힐 날 뒤의 결과가 들어갔다"
        assert any(앞[n] != 뒤[n] for n in 앞 if n not in 그때까지), "지난 결과를 다음 예측에 쓰지 않았다"

    def _보정된_지금(self):
        return {"key": "base_fix", "name": "기본 + 최근 오차 보정", "반감": None, "상세": False,
                "보정": math.log(1.3)}

    def test_다가오는_공모주에_보정을_씌운다(self):
        기록 = _만든기록()
        지금 = self._보정된_지금()
        p = S._방식대로(S._모델들(기록, 지금), _대상(), 오늘, 지금)
        기본 = S.예측하기(기록, _대상(), 오늘)
        assert p["ratio"] == pytest.approx(기본["ratio"] * 1.3, abs=1e-4)
        assert p["price"] == S.가격으로(10_000, 기본["ratio"] * 1.3)
        assert p["return_pct"] == pytest.approx((p["ratio"] - 1) * 100, abs=0.1)
        assert p["method"] == {"key": "base_fix", "name": "기본 + 최근 오차 보정"}
        assert p["parts"]["correction_pct"] == 30
        # 범위(비슷했던 공모주 절반)는 그 공모주들이 실제로 시작한 값 그대로 둔다
        assert p["range"] == 기본["range"]

    def test_보정해도_첫날_범위_안(self):
        기록 = _만든기록()
        지금 = {**self._보정된_지금(), "보정": math.log(1.5)}
        센 = _대상(inst_ratio=1600, lockup_pct=60, sub_ratio=2500)
        기본 = S.예측하기(기록, 센, 오늘)
        p = S._방식대로(S._모델들(기록, 지금), 센, 오늘, 지금)
        assert p["ratio"] == pytest.approx(min(기본["ratio"] * 1.5, 4.0), abs=1e-4) and p["price"] <= 40_000

    def test_스팩과_리츠는_기본_그대로(self):
        기록 = _만든기록()
        for i in range(10):
            기록[f"S{i}"] = {**_대상(name=f"가나{i}호스팩", kind="spac", offer_price=2000,
                                    inst_ratio=100 + 50 * i, lockup_pct=2 * i, sub_ratio=200 + 100 * i),
                            "list_date": (date(2024, 1, 5) + timedelta(days=9 * i)).isoformat(),
                            "open_price": 2000 + 30 * i}
        지금 = self._보정된_지금()
        스팩 = _대상(name="한화제30호스팩", kind="spac", offer_price=2000)
        p = S._방식대로(S._모델들(기록, 지금), 스팩, 오늘, 지금)
        assert p["ok"] and p == S.예측하기(기록, 스팩, 오늘) and "method" not in p

    def test_빠른_분위기를_고르면_그_모델로_맞힌다(self):
        기록 = _국면기록(씨앗=2)
        지금 = {"key": "fast", "name": "빠른 분위기", "반감": 3, "상세": False, "보정": 0.0}
        p = S._방식대로(S._모델들(기록, 지금), _대상(), S.오늘(), 지금)
        assert p["ratio"] == S.모델(기록, 3).예측(_대상(), S.오늘())["ratio"]
        assert p["ratio"] != S.모델(기록).예측(_대상(), S.오늘())["ratio"]
        assert p["parts"]["correction_pct"] == 0

    def test_화면과_직접_넣어_보기가_같은_방식으로(self, monkeypatch):
        기록 = _국면기록(씨앗=2)
        기록["UP"] = _대상(name="곧상장", sub_start="2099-01-02", sub_end="2099-01-03")
        monkeypatch.setattr(S, "_기록", 기록)
        monkeypatch.setattr(S, "_받은때", time.time())
        monkeypatch.setattr(S, "_시도때", time.time())
        monkeypatch.setattr(S, "_예측보관", {})
        값 = S.한눈에()
        지금 = 값["accuracy"]["method"]
        곧 = next(u for u in 값["upcoming"] if u["name"] == "곧상장")["prediction"]
        assert 곧["method"] == {"key": 지금["key"], "name": 지금["name"]}
        assert 곧["parts"]["correction_pct"] != 0, "이 세상에서는 요즘 오차를 보정해야 한다"
        넣은것 = {k: 기록["UP"][k] for k in ("offer_price", "inst_ratio", "lockup_pct", "sub_ratio",
                                             "band_low", "band_high", "offer_amount")}
        직접 = S.직접_예측(넣은것)
        assert 직접["method"] == 곧["method"] and 직접["ratio"] == 곧["ratio"]
        # 화면을 연 뒤에는 고른 방식을 다시 고르지 않는다(걸어가며 맞히기가 무겁다)
        def 다시고름(*a, **k):
            raise AssertionError("보관한 방식을 두고 다시 골랐다")
        with monkeypatch.context() as mp:
            mp.setattr(S, "_검증", 다시고름)
            assert S.직접_예측(넣은것)["ratio"] == 곧["ratio"]
        # 화면을 열기 전(서버가 막 떴을 때)에도 같은 방식을 골라 쓴다
        monkeypatch.setattr(S, "_예측보관", {})
        assert S.직접_예측(넣은것)["ratio"] == 곧["ratio"]


class Test상세_항목:
    """유통물량·균등 수량·구주매출 비중 — '유통물량 등' 방식만 견주고, 실제로 더 잘 맞을 때만 골라진다."""

    def test_특징으로(self):
        f = S.특징({"float_pct": 25.0, "equal_shares": 1.9, "old_pct": 10.0}, None)
        assert f["float"] == 0.25 and f["equal"] == pytest.approx(math.log(2.0)) and f["old"] == pytest.approx(0.1)
        assert S.특징({}, None)["float"] is None and S.특징({}, None)["equal"] is None

    def test_기본_모델은_상세_항목을_보지_않는다(self):
        기록 = _유통기록()
        assert S.모델(기록).항목 == tuple(f for f, _ in S.기본항목)
        p = S.모델(기록).예측(_대상(float_pct=20.0), S.오늘())
        assert "유통물량" not in p["used"] and "유통물량" not in p["missing"]

    def test_상세_모델은_유통물량까지_견준다(self):
        m = S.모델(_유통기록(), None, True)
        p = m.예측(_대상(float_pct=20.0, equal_shares=1.0, old_pct=0.0), S.오늘())
        assert {"유통물량", "균등 수량"} <= set(p["used"])
        적게 = m.예측(_대상(float_pct=16.0, equal_shares=1.0, old_pct=0.0), S.오늘())
        많이 = m.예측(_대상(float_pct=48.0, equal_shares=1.0, old_pct=0.0), S.오늘())
        assert 적게["ratio"] > 많이["ratio"] * 1.3, "적게 풀릴수록 높게 봐야 한다"

    def test_덜_찬_상세_항목은_쓰지_않는다(self):
        import numpy as np
        F = np.array([[i, v] for i, v in enumerate([0.1, 0.2, 0.3, 0.4, 0.5] + [np.nan] * 5)], dtype=float)
        assert "float" not in S._통계(F, ("inst", "float")), "10곳 중 5곳 — 60% 아래"
        F[5, 1] = 0.6
        assert "float" in S._통계(F, ("inst", "float"))
        F[:, 0] = [1, 2, 3, 4, 5] + [np.nan] * 5
        assert "inst" in S._통계(F, ("inst", "float")), "기본 항목은 다섯 곳이면 쓴다"

    def test_상세까지_맞는_공모주가_모자라면_기본_항목으로(self):
        """상세 값은 있는데 청약경쟁률·밴드가 빈 공모주와, 그 반대인 공모주만 있으면
        아홉 항목으로는 견줄 곳이 없다 — 이때 '못 맞힘' 이 아니라 기본 항목으로 견준다."""
        기록 = {}
        for i in range(20):
            r = {"name": f"가{i}", "kind": "normal", "list_date": (date(2024, 1, 2) + timedelta(days=7 * i)).isoformat(),
                 "offer_price": 10000, "inst_ratio": 100 + 80 * i, "lockup_pct": 2.0 * i,
                 "offer_amount": 10000 + 1000 * i}
            if i < 12:      # 상세 값은 있고 청약경쟁률·밴드가 빈 곳 — 높게 시작
                r.update(float_pct=20.0 + i, equal_shares=1.0 + i % 3, old_pct=float(i % 4),
                         open_price=30000 + 137 * i)
            else:           # 그 반대 — 낮게 시작
                r.update(sub_ratio=300.0 + 100 * i, band_high=9000 + 100 * i, open_price=12000 + 211 * i)
            기록[r["name"]] = r
        대상 = _대상(float_pct=25.0, equal_shares=2.0, old_pct=1.0)
        상세 = S.모델(기록, None, True).예측(대상, 오늘)
        assert 상세["ok"] and 상세["ratio"] == S.모델(기록).예측(대상, 오늘)["ratio"]

    def test_한_항목_넘게_빠진_공모주는_견주지_않는다(self):
        import numpy as np
        열 = ("inst", "lock", "sub")
        # 앞 8곳은 셋 다 있고 조금 다르다 · 뒤 8곳은 기관경쟁률만 있는데 대상과 똑같다
        F = np.array([[1.5, 1.5, 1.5]] * 8 + [[1.0, np.nan, np.nan]] * 8, dtype=float)
        표 = [(None, None, {"name": i}, None) for i in range(16)]
        통계 = {f: (1.0, 1.0) for f in 열}
        이웃, _ = S._이웃(F, np.arange(16.0), 표, {"inst": 1.0, "lock": 1.0, "sub": 1.0}, 통계, 열, 열)
        assert {r["name"] for _, _, r in 이웃} == set(range(8))

    def test_회귀는_덜_찬_항목부터_덜어_낸다(self):
        import numpy as np
        rnd = random.Random(3)
        열 = ("inst", "sub")
        F = np.array([[rnd.random(), rnd.random() if i < 10 else np.nan] for i in range(30)])
        Y = F[:, 0] * 2 + 0.1 + np.array([rnd.gauss(0, 0.05) for _ in range(30)])
        통계 = S._통계(F, 열)
        대상 = {"inst": 0.5, "sub": 0.9}
        assert S._릿지(F, Y, 대상, 통계, 열, 열) == pytest.approx(S._릿지(F, Y, 대상, 통계, 열, ("inst",))), \
            "청약경쟁률이 10곳뿐이라(15곳 미만) 빼고 세워야 한다"

    def test_상세_값이_없으면_짝_방식과_같다(self):
        방식 = {m["key"]: m for m in S.걸어가며_검증(_국면기록(씨앗=2), 최근=60)["methods"]}
        for k in ("base", "fast", "base_fix", "fast_fix"):
            assert (방식[k + "_x"]["hit_rate"], 방식[k + "_x"]["median_abs_diff_pct"]) == \
                   (방식[k]["hit_rate"], 방식[k]["median_abs_diff_pct"]), k

    def test_유통물량이_시초가를_가르는_세상에서는_유통물량_방식을_고른다(self):
        검증, 지금 = S._검증(_유통기록(), 60, S.오늘())
        방식 = {m["key"]: m for m in 검증["methods"]}
        assert 지금["key"].endswith("_x") and 지금["상세"], 지금
        assert 방식["base_x"]["hit_rate"] > 방식["base"]["hit_rate"] + 0.3, 방식
        assert 검증["hit_rate"] > 방식["base"]["hit_rate"] + 0.3

    def test_다가오는_공모주도_유통물량_방식으로(self):
        기록 = _유통기록()
        지금 = S._검증(기록, 60, S.오늘())[1]
        대상 = _대상(float_pct=16.0, equal_shares=1.0, old_pct=0.0)
        p = S._방식대로(S._모델들(기록, 지금), 대상, S.오늘(), 지금)
        assert "유통물량" in p["used"] and p["method"]["key"] == 지금["key"]

    def test_화면에_상세_값을_보낸다(self):
        공개 = S._공개({"float_pct": 30.5, "equal_shares": 2.0, "sub_accounts": 1e5, "prop_ratio": 2400.0,
                       "old_pct": 0.0})
        assert (공개["float_pct"], 공개["equal_shares"], 공개["prop_ratio"], 공개["old_pct"]) == (30.5, 2.0, 2400.0, 0.0)


# ── 한눈에 ──────────────────────────────────────────────────
class Test한눈에:
    def _채우기(self, monkeypatch):
        기록 = _만든기록(n=90, 시작=date(2023, 7, 3))
        기록["UP1"] = _대상(name="곧상장", sub_start="2099-01-02", sub_end="2099-01-03")
        기록["UP2"] = {"name": "예측전", "kind": "normal", "forecast_date": "2099-01-01"}
        기록["OLD"] = {"name": "지난것", "kind": "normal", "forecast_date": "2020-01-01"}
        monkeypatch.setattr(S, "_기록", 기록)
        monkeypatch.setattr(S, "_받은때", time.time())
        monkeypatch.setattr(S, "_시도때", time.time())
        return 기록

    def test_다가오는_공모주와_예측(self, monkeypatch):
        self._채우기(monkeypatch)
        값 = S.한눈에()
        이름들 = [u["name"] for u in 값["upcoming"]]
        assert "곧상장" in 이름들 and "예측전" in 이름들 and "지난것" not in 이름들
        곧 = next(u for u in 값["upcoming"] if u["name"] == "곧상장")
        assert 곧["prediction"]["ok"] and 곧["stage"] == "청약 완료"
        assert not next(u for u in 값["upcoming"] if u["name"] == "예측전")["prediction"]["ok"]
        assert 값["accuracy"]["n"] > 0 and 값["recent"] and 값["train_since"] == "2023-06-26"

    def test_최근_상장은_맞혀_본_곳을_모두_보낸다(self):
        """사용자: "최근상장 개수를 늘려줘" — 60곳을 맞혀 보고 30곳만 보냈다. 정확도도 보이는 곳들로 센다"""
        값, _ = S._한눈에값(_만든기록(n=200), S.오늘())
        assert len(값["recent"]) == 값["accuracy"]["n"] == 100

    def test_오래됐으면_뒤에서_새로_받는다(self, monkeypatch):
        self._채우기(monkeypatch)
        불림 = threading.Event()
        monkeypatch.setattr(S, "새로받기", lambda *a, **k: 불림.set())
        monkeypatch.setattr(S, "_받은때", time.time() - S.갱신간격 - 1)
        monkeypatch.setattr(S, "_시도때", 0.0)
        assert S.한눈에()["refreshing"] is True
        assert 불림.wait(3)

    def test_못_받은_목록이_있으면_갱신간격을_기다리지_않는다(self, monkeypatch):
        """고친 것을 배포해도 몇 시간 뒤에야 반영되던 것 — 처음 배포의 상태 그대로"""
        self._채우기(monkeypatch)
        불림 = threading.Event()
        monkeypatch.setattr(S, "새로받기", lambda *a, **k: 불림.set())
        monkeypatch.setattr(S, "_시도때", 0.0)
        monkeypatch.setattr(S, "_상태", {
            "수요예측": {"rows": 0, "reason": "표를 못 찾음 — 머리글: 종목명 | 수요예측일"},
            "청약": {"rows": 420, "reason": ""}, "신규상장": {"rows": 300, "reason": ""}})
        S.한눈에()
        assert 불림.wait(3), "못 받은 목록이 있는데 갱신간격을 기다렸다"

    def test_다_받았고_갱신간격_안이면_다시_안_받는다(self, monkeypatch):
        self._채우기(monkeypatch)
        불림: list = []
        monkeypatch.setattr(S, "새로받기", lambda *a, **k: 불림.append(1))
        monkeypatch.setattr(S, "_시도때", 0.0)
        monkeypatch.setattr(S, "_상태", {k: {"rows": 10, "reason": ""} for k in S._목록경로})
        S.한눈에()
        time.sleep(0.1)
        assert 불림 == []

    def test_막혀_있으면_화면을_열_때마다_두드리지_않는다(self, monkeypatch):
        self._채우기(monkeypatch)
        불림: list = []
        monkeypatch.setattr(S, "새로받기", lambda *a, **k: 불림.append(1))
        monkeypatch.setattr(S, "_받은때", 0.0)
        monkeypatch.setattr(S, "_시도때", time.time())     # 방금 시도했다(실패)
        S.한눈에()
        time.sleep(0.1)
        assert 불림 == []


# ── 단계 ────────────────────────────────────────────────────
@pytest.mark.parametrize("기록,단계", [
    ({"open_price": 1}, "상장"),
    ({"list_date": "2025-01-01"}, "상장"),
    ({"list_date": "2025-02-01"}, "상장 예정"),
    ({"sub_ratio": 100.0}, "청약 완료"),
    ({"inst_ratio": 100.0, "sub_end": "2025-01-20"}, "청약 예정"),
    ({"inst_ratio": 100.0}, "수요예측 완료"),
    ({}, "수요예측 전"),
])
def test_단계(기록, 단계):
    assert S.단계(기록, date(2025, 1, 10)) == 단계


# ── API ─────────────────────────────────────────────────────
@pytest.fixture
def client():
    from fastapi.testclient import TestClient

    from app.main import app
    return TestClient(app)


class TestAPI:
    def test_한눈에(self, client, monkeypatch):
        monkeypatch.setattr(S, "_기록", _만든기록())
        monkeypatch.setattr(S, "_받은때", time.time())
        r = client.get("/api/v1/ipo")
        assert r.status_code == 200
        assert {"upcoming", "recent", "accuracy", "source", "as_of"} <= set(r.json())
        assert {"method", "methods"} <= set(r.json()["accuracy"])

    def test_직접_넣어_보기(self, client, monkeypatch):
        monkeypatch.setattr(S, "_기록", _만든기록())
        r = client.post("/api/v1/ipo/predict", json={
            "offer_price": 10000, "inst_ratio": 1200, "lockup_pct": 30, "sub_ratio": 1500,
            "band_low": 8000, "band_high": 10000, "offer_amount_eok": 200})
        assert r.status_code == 200 and r.json()["ok"] and r.json()["price"] > 0

    def test_공모금액은_억원으로_받아_백만원으로(self, client, monkeypatch):
        받은: list = []
        monkeypatch.setattr(S, "직접_예측", lambda 값: 받은.append(값) or {"ok": False, "reason": "x"})
        client.post("/api/v1/ipo/predict", json={"offer_price": 10000, "inst_ratio": 1,
                                                 "lockup_pct": 1, "offer_amount_eok": 250})
        assert 받은[0]["offer_amount"] == 25_000

    def test_상세_항목도_받아_넘긴다(self, client, monkeypatch):
        받은: list = []
        monkeypatch.setattr(S, "직접_예측", lambda 값: 받은.append(값) or {"ok": False, "reason": "x"})
        client.post("/api/v1/ipo/predict", json={"offer_price": 10000, "inst_ratio": 1, "lockup_pct": 1,
                                                 "float_pct": 25.5, "equal_shares": 1.5, "old_pct": 0})
        assert (받은[0]["float_pct"], 받은[0]["equal_shares"], 받은[0]["old_pct"]) == (25.5, 1.5, 0)

    def test_직접_넣은_유통물량으로_맞힌다(self, monkeypatch):
        """카드의 '이 숫자로 직접 바꿔 보기' 가 같은 값을 내려면 계산기도 상세 항목을 받아야 한다"""
        기록 = _유통기록()
        monkeypatch.setattr(S, "_기록", 기록)
        monkeypatch.setattr(S, "_받은때", time.time())
        넣은것 = {k: _대상()[k] for k in ("offer_price", "inst_ratio", "lockup_pct", "sub_ratio",
                                           "band_low", "band_high", "offer_amount")}
        적게 = S.직접_예측({**넣은것, "float_pct": 16.0, "equal_shares": 1.0, "old_pct": 0.0})
        많이 = S.직접_예측({**넣은것, "float_pct": 48.0, "equal_shares": 1.0, "old_pct": 0.0})
        assert 적게["method"]["key"].endswith("_x") and "유통물량" in 적게["used"]
        assert 적게["ratio"] > 많이["ratio"] * 1.3

    @pytest.mark.parametrize("몸", [
        {"inst_ratio": 1, "lockup_pct": 1},                                   # 공모가 없음
        {"offer_price": 1000, "inst_ratio": 1, "lockup_pct": 1, "float_pct": 0},       # 유통 0%
        {"offer_price": 1000, "inst_ratio": 1, "lockup_pct": 1, "float_pct": 120},     # 유통 120%
        {"offer_price": 1000, "inst_ratio": 1, "lockup_pct": 1, "equal_shares": -1},   # 균등 −1주
        {"offer_price": 1000, "inst_ratio": 1, "lockup_pct": 1, "old_pct": 101},       # 구주 101%
        {"offer_price": 0, "inst_ratio": 1, "lockup_pct": 1},                 # 0원
        {"offer_price": 1000, "inst_ratio": 1, "lockup_pct": 120},            # 확약 120%
        {"offer_price": 1000, "inst_ratio": 1, "lockup_pct": 1, "band_low": 2000, "band_high": 1000},
        {"offer_price": 1000, "inst_ratio": 1, "lockup_pct": 1, "kind": "etf"},
    ])
    def test_잘못_넣으면_422(self, client, 몸):
        assert client.post("/api/v1/ipo/predict", json=몸).status_code == 422


# ── 새 후보 방식 둘 ─────────────────────────────────────────────
class Test새_방식:
    """넓게 보는 보정·여러 방식의 평균 — 지난번에 제안한 후보 둘(사용자: "할 수 있는 것은 모두 해줘").

    다른 방식과 똑같이 걸어가며 맞혀 보고, 직전 40곳에서 가장 잘 맞았을 때만 쓰인다."""

    @staticmethod
    def _걸음(쌍들, 기준일=date(2025, 3, 10)):
        """[(며칠 전, 실제 y)] → 예측이 늘 0 인 걸음(오차 = 실제 y)"""
        열들 = {(b, x) for _, _, b, _, x in S.방식들}
        return [({}, 기준일 - timedelta(days=전), y, {열: 0.0 for 열 in 열들}) for 전, y in 쌍들]

    def test_넓게_보는_보정은_직전_8곳_오차를_모두(self):
        d = date(2025, 3, 10)
        걸음 = self._걸음([(90 - 9 * k, 0.03 * k) for k in range(10)])     # 90일 안 열 곳, 오래된 것부터
        직전8 = [0.03 * k for k in range(2, 10)]
        assert S._보정값(걸음, [0.0] * 10, d, *S.넓은보정) == pytest.approx(sum(직전8) / 8)
        # 기본 보정(직전 3곳의 절반)과는 다르다
        assert S._보정값(걸음, [0.0] * 10, d) == pytest.approx(0.5 * sum(0.03 * k for k in (7, 8, 9)) / 3)
        # 한도는 같다 — 하나가 크게 튀어도 1.5배까지만 옮긴다
        크게 = self._걸음([(90 - 9 * k, 0.1 * k) for k in range(10)])
        assert S._보정값(크게, [0.0] * 10, d, *S.넓은보정) == pytest.approx(math.log(1.5))
        # 90일보다 오래된 상장은 안 쓴다
        assert S._보정값(self._걸음([(120, 0.3), (100, 0.3)]), [0.0] * 2, d, *S.넓은보정) == 0.0

    def test_방식_목록에_둘이_들고_이름이_있다(self):
        이름 = {k: n for k, n, *_ in S.방식들}
        assert 이름["base_wide"] == "기본 + 넓게 보는 보정" and 이름["avg"] == "여러 방식의 평균"
        assert S.넓은보정 == (8, 1.0) and S._보정_최대곳 == 8
        assert [k for k, *_ in S._평균_구성()] == [k for k, *_ in S.방식들 if k != "avg"]

    def test_평균은_같은_줄의_나머지_방식을_평균한다(self):
        d0 = date(2025, 3, 10)
        예측 = {(None, False): 0.1, (3, False): 0.3, (None, True): 0.1, (3, True): 0.3}
        전 = {(None, False): 0.0, (3, False): None, (None, True): 0.0, (3, True): None}
        걸음 = [({}, d0 + timedelta(days=i), 0.2, 예측, 전, {}) for i in range(5)]
        값 = S._방식별(걸음)
        for j in range(5):
            나머지 = [값[k][j] for k, *_ in S._평균_구성()]
            assert 값["avg"][j] == pytest.approx(sum(나머지) / len(나머지))
        # 청약 전에 못 맞힌 방식(빠른 분위기 쪽 넷)은 빼고 평균한다
        전값 = S._방식별(걸음, 4)
        for j in range(5):
            있음 = [전값[k][j] for k, *_ in S._평균_구성() if 전값[k][j] is not None]
            assert len(있음) == 5 and 전값["avg"][j] == pytest.approx(sum(있음) / len(있음))
        # 모두 못 맞혔으면 평균도 없다
        못함 = [(r, d, y, p, {k: None for k in 전}, {}) for r, d, y, p, _, _ in 걸음]
        assert S._방식별(못함, 4)["avg"] == [None] * 5

    def test_방식마다_반대로_빗나가는_세상에서는_평균을_고른다(self):
        """기본 쪽과 빠른 쪽이 줄마다 반대로 빗나간다 — 하나를 고르면 늘 0.3 씩 틀리고, 평균은 거의 맞는다"""
        d0 = date(2025, 1, 1)
        걸음 = []
        for i in range(30):
            s = 1 if i % 2 else -1
            예측 = {(None, False): 0.3 * s, (None, True): 0.3 * s, (3, False): -0.3 * s, (3, True): -0.3 * s}
            걸음.append(({}, d0 + timedelta(days=3 * i), 0.0, 예측, 예측, {}))
        assert S._고르기(걸음, S._방식별(걸음), d0 + timedelta(days=100)) == "avg"

    def test_한결같이_빗나가는_세상에서는_넓은_보정을_고른다(self):
        """늘 0.3 낮게 본다 — 직전 8곳 오차를 모두 따라가면 딱 맞고, 반만 따라가면 반이 남는다"""
        d0 = date(2025, 1, 1)
        예측 = {(None, False): 0.0, (None, True): 0.0, (3, False): 0.0, (3, True): 0.0}
        걸음 = [({}, d0 + timedelta(days=3 * i), 0.3, 예측, 예측, {}) for i in range(30)]
        assert S._고르기(걸음, S._방식별(걸음), d0 + timedelta(days=100)) == "base_wide"

    def test_평균을_고르면_구성마다_그날_보정이_담긴다(self, monkeypatch):
        기록 = _국면기록(씨앗=2)
        monkeypatch.setattr(S, "_고르기", lambda 걸음, 방식값, 기준일: "avg")
        검증, 지금 = S._검증(기록, 60, S.오늘())
        assert 지금["key"] == "avg" and 지금["name"] == "여러 방식의 평균"
        assert (지금["반감"], 지금["상세"]) == (None, False) and len(지금["구성"]) == 9
        걸음 = S._걸음(기록, 60 + S.고르기_곳 + S._보정_최대곳)
        for (b, x, c), (_, _, b2, f, x2) in zip(지금["구성"], S._평균_구성()):
            기대 = S._보정값(걸음, [e[3][(b2, x2)] for e in 걸음], S.오늘(), *f) if f else 0.0
            assert (b, x) == (b2, x2) and c == pytest.approx(기대)
        assert any(c for *_, c in 지금["구성"]), "이 세상에서는 요즘 오차를 보정하는 구성이 있다"
        assert 지금["보정"] == pytest.approx(sum(c for *_, c in 지금["구성"]) / 9)
        assert 검증["method"]["key"] == "avg"

    def test_한_방식을_고르면_구성은_그것_하나(self, monkeypatch):
        기록 = _국면기록(씨앗=2)
        monkeypatch.setattr(S, "_고르기", lambda 걸음, 방식값, 기준일: "base_wide")
        _, 지금 = S._검증(기록, 60, S.오늘())
        assert len(지금["구성"]) == 1 and 지금["구성"][0][:2] == (None, False)
        걸음 = S._걸음(기록, 60 + S.고르기_곳 + S._보정_최대곳)
        assert 지금["보정"] == pytest.approx(
            S._보정값(걸음, [e[3][(None, False)] for e in 걸음], S.오늘(), *S.넓은보정))

    def test_평균으로_다가오는_공모주를_맞힌다(self):
        기록 = _국면기록(씨앗=2)
        구성 = [(b, x, 0.05 * i) for i, (_, _, b, _, x) in enumerate(S._평균_구성())]
        지금 = {"key": "avg", "name": "여러 방식의 평균", "반감": None, "상세": False,
                "보정": sum(c for *_, c in 구성) / len(구성), "구성": 구성}
        모델들 = S._모델들(기록, 지금)
        assert set(모델들) == {(None, False), (3, False), (None, True), (3, True)}
        p = S._방식대로(모델들, _대상(), S.오늘(), 지금)
        아래, 위 = math.log(0.6), math.log(4.0)
        로그들 = [min(max(math.log(S.모델(기록, b, x).예측(_대상(), S.오늘())["ratio"]) + c, 아래), 위)
                 for b, x, c in 구성]
        기대 = math.exp(sum(로그들) / len(로그들))
        assert p["ratio"] == pytest.approx(기대, abs=1e-4)
        assert p["price"] == S.가격으로(10_000, 기대)
        assert p["return_pct"] == pytest.approx((p["ratio"] - 1) * 100, abs=0.1)
        assert p["method"] == {"key": "avg", "name": "여러 방식의 평균"}
        assert p["parts"]["correction_pct"] == round((math.exp(지금["보정"]) - 1) * 100)
        # 범위·비슷했던 공모주는 기본 모델 것 그대로 — 실제로 시작한 값들이다
        기본 = S.모델(기록).예측(_대상(), S.오늘())
        assert p["range"] == 기본["range"] and p["neighbors"] == 기본["neighbors"]

    def test_평균의_구성도_첫날_범위로_자른다(self):
        """한 구성이 크게 보정돼 400% 를 넘으면 그 구성은 400% 로 — 걸어가며 맞힐 때(_방식별)와 같게"""
        기록 = _국면기록(씨앗=2)
        구성 = [(b, x, 3.0 if i == 0 else 0.0) for i, (_, _, b, _, x) in enumerate(S._평균_구성())]
        지금 = {"key": "avg", "name": "여러 방식의 평균", "반감": None, "상세": False,
                "보정": 3.0 / len(구성), "구성": 구성}
        p = S._방식대로(S._모델들(기록, 지금), _대상(), S.오늘(), 지금)
        로그들 = [min(max(math.log(S.모델(기록, b, x).예측(_대상(), S.오늘())["ratio"]) + c, math.log(0.6)),
                      math.log(4.0)) for b, x, c in 구성]
        assert 로그들[0] == pytest.approx(math.log(4.0))
        assert p["ratio"] == pytest.approx(math.exp(sum(로그들) / len(로그들)), abs=1e-4)

    def test_걸어가며_맞힐_때_가장_멀리_보는_보정만큼_앞에서_시작한다(self, monkeypatch):
        """직전 8곳을 보는 보정이 첫 줄들에서 3곳만 보면, 그 방식만 손해를 보고 덜 골라진다"""
        받은 = []
        원래 = S._걸음
        monkeypatch.setattr(S, "_걸음", lambda 기록, 곳: 받은.append(곳) or 원래(기록, 곳))
        S._검증(_국면기록(씨앗=2), 60, S.오늘())
        assert 받은 == [60 + S.고르기_곳 + 8]

    def test_평균도_스팩은_기본_그대로(self):
        기록 = _만든기록()
        for i in range(10):
            기록[f"S{i}"] = {**_대상(name=f"가나{i}호스팩", kind="spac", offer_price=2000,
                                    inst_ratio=100 + 50 * i, lockup_pct=2 * i, sub_ratio=200 + 100 * i),
                            "list_date": (date(2024, 1, 5) + timedelta(days=9 * i)).isoformat(),
                            "open_price": 2000 + 30 * i}
        구성 = [(b, x, 0.1) for _, _, b, _, x in S._평균_구성()]
        지금 = {"key": "avg", "name": "여러 방식의 평균", "반감": None, "상세": False, "보정": 0.1, "구성": 구성}
        스팩 = _대상(name="한화제30호스팩", kind="spac", offer_price=2000)
        assert S._방식대로(S._모델들(기록, 지금), 스팩, 오늘, 지금) == S.예측하기(기록, 스팩, 오늘)


# ── 속도 — 요청 안에서 셈하지 않는다(사용자: "공모주 성능 개선(정보 불러오는 속도)") ──────────────
class Test화면_값을_요청_안에서_셈하지_않는다:
    """화면 값은 방식마다 걸어가며 맞혀 보느라 0.15 CPU 로 2~4초가 걸린다(점검). 예전엔 서버가 뜰 때마다·자정
    마다·새 목록이 들어올 때마다 보관한 값을 비워, 그 뒤 처음 연 사람이 통째로 기다렸다."""

    def _채우기(self, monkeypatch, n=120):
        기록 = _만든기록(n=n)
        기록["UP"] = _대상(name="곧상장", sub_start="2099-01-02", sub_end="2099-01-03")
        monkeypatch.setattr(S, "_기록", 기록)
        monkeypatch.setattr(S, "_받은때", time.time())
        monkeypatch.setattr(S, "_시도때", time.time())       # 뒤에서 받기는 안 일어나게
        return 기록

    def _셈세기(self, monkeypatch):
        셈 = []
        진짜 = S._한눈에값
        monkeypatch.setattr(S, "_한눈에값", lambda 기록, 기준일: 셈.append(1) or 진짜(기록, 기준일))
        return 셈

    def _뒤셈_기다리기(self):
        for _ in range(300):
            if not S._셈중.locked() and not any(t.name == "ipo-overview" for t in threading.enumerate()):
                return
            time.sleep(0.02)
        raise AssertionError("뒤에서 셈하기가 안 끝났다")

    def test_기록이_바뀌면_앞_값을_곧바로_주고_뒤에서_새로_셈한다(self, monkeypatch):
        self._채우기(monkeypatch)
        앞 = S.한눈에()
        셈: list = []
        멈춤 = threading.Event()
        진짜 = S._한눈에값
        monkeypatch.setattr(S, "_한눈에값", lambda 기록, 기준일: (멈춤.wait(5), 셈.append(1), 진짜(기록, 기준일))[2])
        S._판 += 1                                    # 기록이 바뀌었다(새 목록·상세)
        t0 = time.time()
        뒤 = S.한눈에()
        assert time.time() - t0 < 0.5, "요청 안에서 셈했다"
        assert 뒤["refreshing"] is True and 뒤["upcoming"] == 앞["upcoming"]
        assert 셈 == [], "앞 값을 주기 전에 셈했다"
        멈춤.set()
        self._뒤셈_기다리기()
        assert 셈 == [1], "뒤에서 한 번 새로 셈해야 한다"
        assert S._예측보관["열"] == S._보관열(S.기록들(), S.오늘())
        assert S.한눈에()["refreshing"] is False

    def test_날이_바뀌어도_곧바로(self, monkeypatch):
        self._채우기(monkeypatch)
        S.한눈에()
        셈 = self._셈세기(monkeypatch)
        내일 = S.오늘() + timedelta(days=1)
        monkeypatch.setattr(S, "오늘", lambda: 내일)
        assert S.한눈에()["refreshing"] is True
        self._뒤셈_기다리기()
        assert 셈 == [1]

    def test_서버가_막_뜨면_DB_에_남긴_값을_준다(self, monkeypatch):
        """같은 기록(DB 에 남긴 때가 같다)·같은 날로 셈한 것이면 그대로 지금 값 — 다시 셈하지 않는다"""
        self._채우기(monkeypatch)
        남김: list = []
        monkeypatch.setattr(S, "_남긴값_쓰기", lambda 값: 남김.append(json.loads(json.dumps(값))))
        monkeypatch.setattr(S, "_저장때", 1_700_000_000.5)
        처음 = S.한눈에()
        assert len(남김) == 1 and 남김[0]["기준일"] == S.오늘().isoformat() and 남김[0]["저장때"] == 1_700_000_000.5
        # 서버가 다시 떴다 — 메모리는 비었고 DB 에는 남긴 값이 있다
        S._예측보관.clear()
        monkeypatch.setattr(S, "_남긴값_읽음", False)
        읽음: list = []
        monkeypatch.setattr(S, "_남긴값_읽기", lambda: 읽음.append(1) or 남김[0])
        셈 = self._셈세기(monkeypatch)
        다시 = S.한눈에()
        assert 다시["upcoming"] == 처음["upcoming"] and 다시["refreshing"] is False
        assert 셈 == [] and 읽음 == [1]
        S.한눈에()
        assert 읽음 == [1], "DB 는 한 번만 읽는다"

    def test_DB_에_남긴_값이_묵었으면_주고_뒤에서_새로(self, monkeypatch):
        self._채우기(monkeypatch)
        남김: list = []
        monkeypatch.setattr(S, "_남긴값_쓰기", lambda 값: 남김.append(json.loads(json.dumps(값))))
        S.한눈에()
        S._예측보관.clear()
        monkeypatch.setattr(S, "_남긴값_읽음", False)
        monkeypatch.setattr(S, "_남긴값_읽기", lambda: {**남김[0], "저장때": -1})      # 그 뒤 기록이 바뀌었다
        셈: list = []
        멈춤 = threading.Event()
        진짜 = S._한눈에값
        monkeypatch.setattr(S, "_한눈에값", lambda 기록, 기준일: (멈춤.wait(5), 셈.append(1), 진짜(기록, 기준일))[2])
        assert S.한눈에()["refreshing"] is True and 셈 == [], "요청 안에서 셈했다"
        멈춤.set()
        self._뒤셈_기다리기()
        assert 셈 == [1]

    def test_DB_에서_되살린_방식으로_직접_넣어_보기도(self, monkeypatch):
        """JSON 으로 남겼다 되살린 방식(튜플이 목록이 된다)으로도 같은 답 — 다시 고르지 않는다"""
        self._채우기(monkeypatch)
        남김: list = []
        monkeypatch.setattr(S, "_남긴값_쓰기", lambda 값: 남김.append(json.loads(json.dumps(값))))
        넣은것 = {k: _대상()[k] for k in ("offer_price", "inst_ratio", "lockup_pct", "sub_ratio",
                                          "band_low", "band_high", "offer_amount")}
        S.한눈에()
        원래 = S.직접_예측(넣은것)
        S._예측보관.clear()
        monkeypatch.setattr(S, "_남긴값_읽음", False)
        monkeypatch.setattr(S, "_남긴값_읽기", lambda: 남김[0])
        monkeypatch.setattr(S, "_검증", lambda *a, **k: pytest.fail("남긴 방식을 두고 다시 골랐다"))
        assert S.직접_예측(넣은것)["ratio"] == 원래["ratio"]

    def test_묵은_방식으로_직접_넣어_보기는_다시_고르지_않는다(self, monkeypatch):
        self._채우기(monkeypatch)
        S.한눈에()
        monkeypatch.setattr(S, "_한눈에값", lambda *a: (time.sleep(0.3), pytest.fail("x"))[1])
        monkeypatch.setattr(S, "_검증", lambda *a, **k: pytest.fail("묵은 방식을 두고 걸어가며 맞히기를 다시 했다"))
        S._판 += 1
        t0 = time.time()
        p = S.직접_예측({k: _대상()[k] for k in ("offer_price", "inst_ratio", "lockup_pct", "sub_ratio")})
        assert time.time() - t0 < 0.25 and p.get("ok")

    def test_처음엔_한_번만_셈한다(self, monkeypatch):
        """잠금이 없어 동시에 비어 있으면 여럿이 같은 셈을 했다"""
        self._채우기(monkeypatch)
        셈 = self._셈세기(monkeypatch)
        결과: list = []
        일꾼들 = [threading.Thread(target=lambda: 결과.append(S.한눈에())) for _ in range(4)]
        for t in 일꾼들:
            t.start()
        for t in 일꾼들:
            t.join(10)
        assert len(결과) == 4 and 셈 == [1]

    def test_못_받았고_상태도_그대로면_다시_셈하지_않는다(self, monkeypatch):
        """예전엔 받기에 실패해도 보관한 값을 비워, 다음에 연 사람이 통째로 기다렸다"""
        self._채우기(monkeypatch)
        상태 = {k: {"rows": 0, "reason": "막힘"} for k in S._목록경로}
        monkeypatch.setattr(S, "_상태", 상태)
        monkeypatch.setattr(S, "_목록받기", lambda 목록, 쪽수: ([], "막힘"))
        S.한눈에()
        셈 = self._셈세기(monkeypatch)
        판 = S._판
        S.새로받기(쪽수=1)
        assert S._판 == 판 and 셈 == []
        assert S.한눈에()["refreshing"] is False

    def test_상세를_못_받았으면_다시_셈하지_않는다(self, monkeypatch):
        self._채우기(monkeypatch)
        S.한눈에()
        셈 = self._셈세기(monkeypatch)
        monkeypatch.setattr(S, "상세채우기", lambda 기록, 저장=None: {
            "받음": 0, "실패": 0, "이유": "", "글": {}, "본말": set(), "칸": [], "읽은수": {}})
        S._상세받기(S.기록들(), {})
        assert 셈 == []

    def test_뒤에서_받기와_셈하기는_낮은_우선순위로(self, monkeypatch):
        from app.core import cpu
        낮춤: list = []
        monkeypatch.setattr(cpu, "낮은_우선순위", lambda: 낮춤.append(threading.current_thread().name))
        self._채우기(monkeypatch)
        S.한눈에()
        S._판 += 1
        S.한눈에()
        self._뒤셈_기다리기()
        assert "ipo-overview" in 낮춤
        monkeypatch.setattr(S, "새로받기", lambda *a, **k: None)
        monkeypatch.setattr(S, "_시도때", 0.0)
        monkeypatch.setattr(S, "_받은때", 0.0)
        assert S._뒤에서_받기() is True
        for _ in range(100):
            if "ipo-refresh" in 낮춤:
                break
            time.sleep(0.02)
        assert "ipo-refresh" in 낮춤


class Test화면_값_셈하기를_겹치지_않는다:
    """변이 시험이 찾은 빈틈 — 셈하는 동안 화면이 15초마다 물을 때마다 스레드가 쌓이거나, 이미 지금 것을 또 셈하거나,
    DB 를 거듭 읽지 않는다"""

    def _채우기(self, monkeypatch):
        기록 = _만든기록(n=120)
        monkeypatch.setattr(S, "_기록", 기록)
        monkeypatch.setattr(S, "_받은때", time.time())
        monkeypatch.setattr(S, "_시도때", time.time())

    def test_셈하는_동안_물어도_스레드는_하나(self, monkeypatch):
        self._채우기(monkeypatch)
        S.한눈에()
        멈춤 = threading.Event()
        진짜 = S._한눈에값
        monkeypatch.setattr(S, "_한눈에값", lambda 기록, 기준일: (멈춤.wait(5), 진짜(기록, 기준일))[1])
        S._판 += 1
        try:
            for _ in range(4):
                assert S.한눈에()["refreshing"] is True
                time.sleep(0.05)
            assert sum(1 for t in threading.enumerate() if t.name == "ipo-overview") == 1
        finally:
            멈춤.set()
        for _ in range(300):
            if not any(t.name == "ipo-overview" for t in threading.enumerate()):
                break
            time.sleep(0.02)

    def test_이미_지금_것이면_다시_셈하지_않는다(self, monkeypatch):
        self._채우기(monkeypatch)
        S.한눈에()
        셈: list = []
        진짜 = S._한눈에값
        monkeypatch.setattr(S, "_한눈에값", lambda 기록, 기준일: 셈.append(1) or 진짜(기록, 기준일))
        S._데우기()
        S._데우기()
        assert 셈 == []

    def test_남긴_값이_없으면_DB_는_한_번만(self, monkeypatch):
        self._채우기(monkeypatch)
        읽음: list = []
        monkeypatch.setattr(S, "_남긴값_읽기", lambda: 읽음.append(1) or None)
        넣은것 = {k: _대상()[k] for k in ("offer_price", "inst_ratio", "lockup_pct", "sub_ratio")}
        S.직접_예측(넣은것)
        S.직접_예측(넣은것)
        assert 읽음 == [1]
