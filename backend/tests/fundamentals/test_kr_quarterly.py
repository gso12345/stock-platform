"""국내 분기 재무 더 길게(사용자: "분기자료를 더 길게 받아와줘").

야후·네이버는 국내 분기 재무를 최근 5분기만 줘서, 가치 위치가 그 앞을 연간 실적으로 셈했다(삼성전자 2026년 6월 —
2025년 2분기가 비어 '가장 비쌀 때 54.7배'). DART 재무정보 일괄다운로드를 파일 하나로 줄여(dart_bulk) 코드와 함께 두고,
서버는 그 종목의 줄만 읽어 합친다(kr_quarterly).
"""
import asyncio
import gzip
import io
import json
import re
import shutil
import subprocess
import zipfile
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.api.routes.stocks import valuation as R
from app.core.cache import cache
from app.main import app
from app.services.fundamentals import dart_bulk as B
from app.services.fundamentals import kr_quarterly as K
from app.services.fundamentals import valuation as V

API = "/api/v1/stocks"
#: 코드와 함께 두는 파일 — 검사에서는 conftest 가 K.파일 을 없는 곳으로 돌려 두므로 여기 따로 적는다
진짜파일 = Path(K.__file__).resolve().parents[3] / "data" / "kr_quarterly.tsv.gz"
저장소 = 진짜파일.parents[2]

# ── 일괄 파일 흉내 ─────────────────────────────────────────────
_앞 = ["재무제표종류", "종목코드", "회사명", "시장구분", "업종", "업종명", "결산월", "결산기준일", "보고서종류", "통화",
      "항목코드", "항목명"]
분기손익머리 = _앞 + ["당기 1분기 3개월 ", "당기 1분기 누적 ", "전기 1분기 3개월 ", "전기 1분기 누적 ", "전기", "전전기"]
연간손익머리 = _앞 + ["당기", "전기", "전전기"]
재무상태머리 = _앞 + ["당기 1분기말", "전기말", "전전기말"]


def _줄(종류, 코드, 기준, 항목, *값, 통화="KRW"):
    return [종류, f"[{코드}]", "회사", "유가증권시장상장법인", "264", "업종", "12", 기준, "1분기보고서", 통화, 항목, "  항목", *값]


def _zip(파일들: dict[str, list[list[str]]]) -> bytes:
    """{이름: [머리, 줄…]} → zip(안의 글은 cp949 TSV — DART 와 같다)"""
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for 이름, 줄들 in 파일들.items():
            z.writestr(이름, ("\r\n".join("\t".join(x) for x in 줄들) + "\r\n").encode("cp949"))
    return b.getvalue()


순지배, 순전체 = B.순이익칸
자본지배, 자본전체 = B.자본칸


class Test목록:
    def test_내려받기_줄을_읽는다(self):
        html = """<td><a href="javascript:download_ext002('2026','FQ', 'PL', '2026_1Q_PL_20261204030656.zip');">PL</a>
                  <a href="javascript:download_ext002( '2015' , 'FY' , 'BS' , '2015_4Q_BS_20230503040109.zip' )">"""
        assert B.목록읽기(html) == [(2026, "FQ", "PL", "2026_1Q_PL_20261204030656.zip"),
                                 (2015, "FY", "BS", "2015_4Q_BS_20230503040109.zip")]
        assert B.목록읽기("") == [] and B.목록읽기(None) == []

    @pytest.mark.parametrize("글,수", [("49,236,027,000,000", 49_236_027_000_000), ("-11,618,644,000,000", -11_618_644_000_000),
                                      (" 1,234 ", 1234), ("", None), ("-", None), ("N/A", None), ("12.6", 13), (None, None)])
    def test_수_읽기(self, 글, 수):
        assert B._수(글) == 수

    def test_zip_안_한글_이름(self):
        정보 = zipfile.ZipInfo("x.txt")
        정보.filename = "2026_1분기보고서_02_손익계산서_연결.txt".encode("cp949").decode("cp437")
        정보.flag_bits = 0
        assert B._이름(정보) == "2026_1분기보고서_02_손익계산서_연결.txt"
        정보.flag_bits = 0x800
        정보.filename = "유니코드.txt"
        assert B._이름(정보) == "유니코드.txt"


class Test표읽기:
    def _손익(self):
        별도 = "손익계산서, 기능별 분류 - 별도"
        연결 = "포괄손익계산서, 기능별 분류 - 연결"
        return _zip({
            # 별도 파일이 먼저 와도 연결을 쓴다
            "2026_1분기보고서_03_포괄손익계산서_20261204.txt": [분기손익머리,
                _줄(별도, "005930", "2026-03-31", 순전체, "39,924,263,000,000", "39,924,263,000,000", "6", "6"),
                _줄(별도, "123450", "2026-03-31", 순전체, "-1,000", "-1,500", "", ""),            # 별도만 내는 회사
                _줄(별도, "999990", "2026-03-31", 순전체, "7", "7", "", "", 통화="USD")],         # 원화가 아니면 뺀다
            "2026_1분기보고서_03_포괄손익계산서_연결_20261204.txt": [분기손익머리,
                _줄(연결, "005930", "2026-03-31", 순전체, "47,225,272,000,000", "47,225,272,000,000", "8", "8"),
                _줄(연결, "005930", "2026-03-31", 순지배, "47,101,190,000,000", "47,101,190,000,000", "8", "8"),
                _줄(연결, "005930", "2026-03-31", "dart_OperatingIncomeLoss", "57", "57", "", "")],
            "2026_1분기보고서_02_손익계산서_연결_20261204.txt": [분기손익머리,
                _줄(연결, "005930", "2026-03-31", 순지배, "1", "1", "", "")],                      # 두 표에 같은 항목 — 앞의 것
            "읽지마.csv": [["아무것"]],
            "2026_머리없음.txt": [["종목코드", "통화"], ["[005930]", "KRW"]],
        })

    def test_연결_지배주주_몫을_쓴다(self):
        표 = B.표읽기(self._손익(), B.순이익칸)
        assert 표["005930"] == {"끝": "2026-03-31", "값": 47_101_190_000_000, "누적": 47_101_190_000_000,
                                "전기": 8, "전기누적": 8, "fs": "연결"}                # 전기 — 지난해 1분기(정정된 값)

    def test_별도만_내면_당기순이익(self):
        assert B.표읽기(self._손익(), B.순이익칸)["123450"] == {"끝": "2026-03-31", "값": -1000, "누적": -1500,
                                                               "전기": None, "전기누적": None, "fs": "별도"}

    def test_원화가_아니면_뺀다(self):
        assert "999990" not in B.표읽기(self._손익(), B.순이익칸)

    def test_사업보고서는_연간_값_누적은_없다(self):
        z = _zip({"2025_사업보고서_02_손익계산서_연결.txt": [연간손익머리,
                   _줄("손익계산서 - 연결", "005930", "2025-12-31", 순지배, "44,260,956,000,000", "33", "")]})
        # 사업보고서의 '전기' 는 지난해 연간(정정된 값)
        assert B.표읽기(z, B.순이익칸)["005930"] == {"끝": "2025-12-31", "값": 44_260_956_000_000, "누적": None,
                                                 "전기": 33, "전기누적": None, "fs": "연결"}

    def test_재무상태는_분기말_자본(self):
        z = _zip({"2026_1분기보고서_01_재무상태표_연결.txt": [재무상태머리,
                   _줄("재무상태표, 유동/비유동법 - 연결", "005930", "2026-03-31", 자본전체, "480,000", "450,000", ""),
                   _줄("재무상태표, 유동/비유동법 - 연결", "005930", "2026-03-31", 자본지배, "473,964", "440,000", "")],
                  "2026_1분기보고서_01_재무상태표.txt": [재무상태머리,
                   _줄("재무상태표, 유동/비유동법 - 별도", "000660", "2026-03-31", 자본전체, "164,291", "", "")]})
        표 = B.표읽기(z, B.자본칸)
        assert 표["005930"]["값"] == 473_964 and 표["005930"]["fs"] == "연결"
        assert 표["005930"]["전기"] is None                              # '전기말' 은 지난해 연말이라 안 쓴다
        assert 표["000660"]["값"] == 164_291 and 표["000660"]["fs"] == "별도"

    def test_항목이_없으면_그_회사는_없다(self):
        z = _zip({"a.txt": [분기손익머리, _줄("손익계산서 - 연결", "005930", "2026-03-31", "dart_OperatingIncomeLoss", "1", "1", "", "")]})
        assert B.표읽기(z, B.순이익칸) == {}


def _항(끝, 값, 누적=None, fs="연결", 전기=None, 전기누적=None):
    return {"끝": 끝, "값": 값, "누적": 누적, "전기": 전기, "전기누적": 전기누적, "fs": fs}


class Test쌓기:
    def test_분기는_3개월_4분기는_연간_빼기_1_2_3분기_합(self):
        손익 = {(2025, "FQ"): {"005930": _항("2025-03-31", 10, 10)}, (2025, "HY"): {"005930": _항("2025-06-30", 20, 30)},
               (2025, "TQ"): {"005930": _항("2025-09-30", 30, 61)}, (2025, "FY"): {"005930": _항("2025-12-31", 100)},
               (2026, "FQ"): {"005930": _항("2026-03-31", 50, 50)}}
        자본 = {(2025, "FQ"): {"005930": _항("2025-03-31", 1000)}, (2025, "HY"): {"005930": _항("2025-06-30", 1100)},
               (2025, "TQ"): {"005930": _항("2025-09-30", 1200)}, (2025, "FY"): {"005930": _항("2025-12-31", 1300)},
               (2026, "FQ"): {"005930": _항("2026-03-31", 1400)}}
        d = B.쌓기(손익, 자본)["005930"]
        # 4분기 = 100 − (10 + 20 + 30) — 3분기 누적(61)이 아니라 세 분기의 합을 빼야 네 분기의 합이 연간과 같다
        assert d["q"] == [["2025-03-31", 10, 1000], ["2025-06-30", 20, 1100], ["2025-09-30", 30, 1200],
                          ["2025-12-31", 40, 1300], ["2026-03-31", 50, 1400]]
        assert sum(x[1] for x in d["q"][:4]) == d["y"][0][1]
        assert d["y"] == [["2025-12-31", 100, 1300]]
        assert d["v"] == B.판 and d["code"] == "005930" and d["fs"] == "연결"

    def test_한_분기가_비면_3분기_누적을_뺀다(self):
        손익 = {(2025, "FQ"): {"E00001": _항("2025-03-31", 10, 10)}, (2025, "TQ"): {"E00001": _항("2025-09-30", 30, 61)},
               (2025, "FY"): {"E00001": _항("2025-12-31", 100)}}
        d = B.쌓기(손익, {})["E00001"]
        assert d["q"] == [["2025-03-31", 10, None], ["2025-09-30", 30, None], ["2025-12-31", 39, None]]

    def test_다음_해_보고서의_정정된_값을_먼저_쓴다(self):
        """네이버 2022년처럼 — 1분기 보고서엔 10 이었는데 다음 해 1분기 보고서의 '전기' 는 4(정정), 연간도 다음 해
        사업보고서의 '전기'(90)로. 그러면 네 분기의 합이 정정된 연간과 같다"""
        손익 = {(2025, "FQ"): {"F00001": _항("2025-03-31", 10, 10)}, (2025, "HY"): {"F00001": _항("2025-06-30", 20, 30)},
               (2025, "TQ"): {"F00001": _항("2025-09-30", 30, 60)}, (2025, "FY"): {"F00001": _항("2025-12-31", 100)},
               (2026, "FQ"): {"F00001": _항("2026-03-31", 50, 50, 전기=4, 전기누적=4)},
               (2026, "HY"): {"F00001": _항("2026-06-30", 51, 101, 전기=None)},             # 정정 값이 없으면 그해 값
               (2026, "TQ"): {"F00001": _항("2026-09-30", 52, 153, 전기=31, 전기누적=55)},
               (2026, "FY"): {"F00001": _항("2026-12-31", 200, 전기=95)}}
        d = B.쌓기(손익, {})["F00001"]
        assert d["q"][:4] == [["2025-03-31", 4, None], ["2025-06-30", 20, None], ["2025-09-30", 31, None],
                              ["2025-12-31", 95 - (4 + 20 + 31), None]]
        assert d["y"] == [["2025-12-31", 95, None], ["2026-12-31", 200, None]]
        assert sum(x[1] for x in d["q"][:4]) == 95

    def test_정정된_연간이_분기_정정과_어긋나면_그해_4분기와_가까운_연간(self):
        """네이버 2021년 — 다음 해 사업보고서는 연간을 1조 5,248억 → 16조 4,898억으로 고쳤는데 다음 해 분기 보고서의
        '전기' 에는 그것이 없다. 정정된 연간을 쓰면 4분기가 15조 3,308억으로 튄다 — 그해 보고서끼리 셈한 4분기
        (1조 5,248억 − 3분기 누적 1조 1,114억 = 4,134억)와 가까운 원래 연간을 쓴다"""
        억 = 10**8
        손익 = {(2021, "FQ"): {"035420": _항("2021-03-31", 2995 * 억, 2995 * 억)},
               (2021, "HY"): {"035420": _항("2021-06-30", 3737 * 억, 6732 * 억)},
               (2021, "TQ"): {"035420": _항("2021-09-30", 4382 * 억, 11114 * 억)},
               (2021, "FY"): {"035420": _항("2021-12-31", 15248 * 억)},
               (2022, "FQ"): {"035420": _항("2022-03-31", 1712 * 억, 1712 * 억, 전기=2995 * 억)},
               (2022, "HY"): {"035420": _항("2022-06-30", 1833 * 억, 3545 * 억, 전기=5277 * 억)},
               (2022, "TQ"): {"035420": _항("2022-09-30", 2570 * 억, 6115 * 억, 전기=3319 * 억, 전기누적=11591 * 억)},
               (2022, "FY"): {"035420": _항("2022-12-31", 7603 * 억, 전기=164898 * 억)}}
        d = B.쌓기(손익, {})["035420"]
        q = {e: v for e, v, _ in d["q"]}
        assert q["2021-12-31"] == (15248 - (2995 + 5277 + 3319)) * 억 and ["2021-12-31", 15248 * 억, None] in d["y"]
        # 정정이 분기에도 고루 들어갔으면(재분류로 분기마다 20 씩 빠짐) 정정된 연간이 그해 4분기와 더 가깝다 — 그것을 쓴다
        손익2 = {(2025, k): {"J00001": _항(끝, 100, 누적)} for k, 끝, 누적 in
                 (("FQ", "2025-03-31", 100), ("HY", "2025-06-30", 200), ("TQ", "2025-09-30", 300))}
        손익2[(2025, "FY")] = {"J00001": _항("2025-12-31", 400)}
        for k, 끝 in (("FQ", "2026-03-31"), ("HY", "2026-06-30"), ("TQ", "2026-09-30")):
            손익2[(2026, k)] = {"J00001": _항(끝, 1, 1, 전기=80, 전기누적=240)}
        손익2[(2026, "FY")] = {"J00001": _항("2026-12-31", 9, 전기=320)}
        d2 = B.쌓기(손익2, {})["J00001"]
        assert ["2025-12-31", 80, None] in d2["q"] and ["2025-12-31", 320, None] in d2["y"]

    def test_한_분기가_비면_정정된_3분기_누적을_뺀다(self):
        손익 = {(2025, "TQ"): {"H00001": _항("2025-09-30", 30, 61)}, (2025, "FY"): {"H00001": _항("2025-12-31", 100)},
               (2026, "TQ"): {"H00001": _항("2026-09-30", 1, 3, 전기=29, 전기누적=55)}, (2026, "FY"): {"H00001": _항("2026-12-31", 9, 전기=90)}}
        d = B.쌓기(손익, {})["H00001"]
        assert ["2025-12-31", 90 - 55, None] in d["q"]

    def test_그해_보고서가_없으면_다음_해_날짜에서_한_해_앞(self):
        손익 = {(2025, "FY"): {"G00001": _항("2025-12-31", 100)},
                (2026, "FQ"): {"G00001": _항("2026-03-31", 50, 50, 전기=7)},
                (2027, "FY"): {"G00001": _항("2027-12-31", 300)}, (2028, "FQ"): {"G00001": _항("2028-02-29", 1, 1, 전기=2)}}
        d = B.쌓기(손익, {})["G00001"]
        assert ["2025-03-31", 7, None] in d["q"]                                  # 2025년 1분기 보고서가 없어도 정정 값으로
        assert ["2026-03-31", 50, None] in d["q"]                                 # 그해 보고서가 있으면 그 날짜
        assert ["2027-02-28", 2, None] in d["q"]                                  # 2월 29일은 한 해 앞이면 28일
        assert B._한해앞("2026-12-31") == "2025-12-31" and B._한해앞("2024-02-29") == "2023-02-28"

    def test_3분기_누적이_없으면_1_2_3분기_합을_뺀다(self):
        손익 = {(2025, "FQ"): {"A00001": _항("2025-03-31", 10)}, (2025, "HY"): {"A00001": _항("2025-06-30", 20)},
               (2025, "TQ"): {"A00001": _항("2025-09-30", 30)}, (2025, "FY"): {"A00001": _항("2025-12-31", 100, fs="별도")}}
        d = B.쌓기(손익, {})["A00001"]
        assert d["q"][-1] == ["2025-12-31", 40, None] and d["y"] == [["2025-12-31", 100, None]]
        assert d["fs"] == "연결"                                        # 한 번이라도 연결이면 연결

    def test_분기가_비면_4분기를_셈하지_않는다(self):
        손익 = {(2025, "FQ"): {"B00001": _항("2025-03-31", 10, fs="별도")}, (2025, "FY"): {"B00001": _항("2025-12-31", 100, fs="별도")}}
        d = B.쌓기(손익, {(2025, "FY"): {"B00001": _항("2025-12-31", 500, fs="별도")}})["B00001"]
        assert d["q"] == [["2025-03-31", 10, None], ["2025-12-31", None, 500]] and d["fs"] == "별도"

    def test_자본만_있어도_줄이_선다(self):
        d = B.쌓기({}, {(2026, "HY"): {"C00001": _항("2026-06-30", 77)}})["C00001"]
        assert d["q"] == [["2026-06-30", None, 77]] and d["y"] == []

    @pytest.mark.parametrize("결산달", [12, 3, 6, 9])
    def test_어느_날에_만들어도_지난_5년의_첫날에_쓸_4분기가_있다(self, 결산달):
        """올해 − 6 부터 받다가, 2027년이 되자 국내 종목의 '지난 5년' 에서 첫 석 달이 빠졌다 — 2022년 1월에 알려져 있던 최근
        4분기는 2020년 4분기부터다"""
        끝들 = [date(y + (m == 12), m % 12 + 1, 1) - timedelta(days=1)
              for y in range(2018, 2029) for m in range(1, 13) if (m - 결산달) % 3 == 0]
        for 날 in (date(2027, 1, 1) + timedelta(days=i) for i in range(0, 365, 5)):
            첫날 = 날 - timedelta(days=round(V.창년 * 365.25))
            처음분기 = [e for e in 끝들 if e + timedelta(days=V._늦음(e, 결산달)) <= 첫날][-4]
            결산해 = 처음분기.year + (처음분기.month > 결산달)
            사업연도 = 결산해 if 결산달 == 12 else 결산해 - 1                   # DART 는 회계연도가 시작한 해로 부른다
            assert B.받을첫해(날) <= 사업연도, (날, 처음분기)

    def test_결산월을_바꿔_같은_날이_둘이면_자본이_적힌_줄(self):
        """한국주철관(3월 → 12월 결산)의 2020년 9월 말이 둘이었다 — 자본이 석 달 사이 늘어난 만큼이 앞 줄의 순이익이다"""
        줄들 = [["2020-09-30", 64, None], ["2020-06-30", 27, 2679], ["2020-09-30", 18, 2697], ["2021-03-31", 99, None]]
        assert B.날짜마다_하나(줄들) == B.날짜마다_하나(줄들[::-1]) == [
            ["2020-06-30", 27, 2679], ["2020-09-30", 18, 2697], ["2021-03-31", 99, None]]
        손익 = {(2020, "HY"): {"A00001": _항("2020-09-30", 18, 45)}, (2020, "TQ"): {"A00001": _항("2020-09-30", 64, 64)}}
        d = B.쌓기(손익, {(2020, "HY"): {"A00001": _항("2020-09-30", 2697)}})["A00001"]
        assert d["q"] == [["2020-09-30", 18, 2697]]

    def test_3월_결산도_제_날짜로(self):
        손익 = {(2025, "FQ"): {"D00001": _항("2025-06-30", 5, 5)}, (2025, "FY"): {"D00001": _항("2026-03-31", 40)}}
        d = B.쌓기(손익, {})["D00001"]
        assert [x[0] for x in d["q"]] == ["2025-06-30"] and d["y"] == [["2026-03-31", 40, None]]


class Test만들기:
    def test_목록을_받아_손익_재무상태만_시작해부터_파일_하나로(self, tmp_path, monkeypatch):
        손익1 = _zip({"pl.txt": [분기손익머리, _줄("손익계산서 - 연결", "005930", "2025-03-31", 순지배, "10", "10", "", "")]})
        손익4 = _zip({"pl.txt": [연간손익머리, _줄("손익계산서 - 연결", "005930", "2025-12-31", 순지배, "100", "", "")]})
        자본1 = _zip({"bs.txt": [재무상태머리, _줄("재무상태표 - 연결", "005930", "2025-03-31", 자본지배, "1,000", "", "")]})
        목록 = "".join(f"download_ext002('{y}','{k}', '{s}', '{f}')" for y, k, s, f in [
            (2025, "FQ", "PL", "2025_1Q_PL.zip"), (2025, "FQ", "BS", "2025_1Q_BS.zip"), (2025, "FY", "PL", "2025_4Q_PL.zip"),
            (2025, "FQ", "CF", "2025_1Q_CF.zip"), (2018, "FY", "PL", "2018_4Q_PL.zip")])
        받은: list[str] = []

        def 받기(주소, 몸=None, **k):
            받은.append(주소)
            if 주소 == B.쪽주소:
                return b""
            if 주소 == B.목록주소:
                assert 몸 == b""                                   # 목록은 POST
                return 목록.encode()
            return {"2025_1Q_PL.zip": 손익1, "2025_4Q_PL.zip": 손익4, "2025_1Q_BS.zip": 자본1}[주소.split("fl_nm=")[1]]

        monkeypatch.setattr(B, "_받기", 받기)
        monkeypatch.setattr(B.time, "sleep", lambda s: None)
        요약 = B.만들기(str(tmp_path / "data" / "kr.gz"), 2025)            # 시작 해(2025)는 받고 그 앞(2018)은 안 받는다
        assert 요약["companies"] == 1 and [f["file"] for f in 요약["files"]] == ["2025_1Q_BS.zip", "2025_1Q_PL.zip", "2025_4Q_PL.zip"]
        assert not any("CF" in u or "2018" in u for u in 받은)
        첫줄, 줄 = gzip.decompress((tmp_path / "data" / "kr.gz").read_bytes()).decode().splitlines()
        코드, 글 = 줄.split("\t")
        d = json.loads(글)
        assert 코드 == d["code"] == "005930"
        # 2·3분기가 없어 4분기는 셈하지 않는다(그 줄은 자본도 없어 서지 않는다) — 연간 줄만
        assert d["q"] == [["2025-03-31", 10, 1000]]
        assert d["y"] == [["2025-12-31", 100, None]]
        assert json.loads(첫줄.split("\t")[1]) == {"v": B.판, "at": 요약["at"], "from_year": 2025, "companies": 1}
        assert 첫줄 < 줄                                                     # 첫 줄도 차례에 맞다 — 읽는 쪽이 거기서 멈추지 않게

    def test_목록이_비면_멈춘다(self, tmp_path, monkeypatch):
        monkeypatch.setattr(B, "_받기", lambda *a, **k: b"<html></html>")
        with pytest.raises(RuntimeError):
            B.만들기(str(tmp_path / "kr.gz"), 2020)
        assert not (tmp_path / "kr.gz").exists()                          # 있던 파일을 빈 것으로 덮지 않는다

    @pytest.mark.parametrize("동시", [1, 4])
    def test_보관해_둔_zip_은_다시_받지_않는다(self, tmp_path, monkeypatch, 동시):
        """DART 는 파일 하나에 몇 분씩 걸릴 때가 있다 — 60여 개를 다 못 받고 시한을 넘기면 다음에 이어서 받게, 이름(만든
        시각이 붙는다)이 같은 파일은 보관해 둔 것을 쓴다. 반쯤 받다 끊긴 파일은 다시 받는다"""
        손익 = _zip({"pl.txt": [분기손익머리, _줄("손익계산서 - 연결", "005930", "2025-03-31", 순지배, "10", "10", "", "")]})
        자본 = _zip({"bs.txt": [재무상태머리, _줄("재무상태표 - 연결", "005930", "2025-03-31", 자본지배, "1,000", "", "")]})
        목록 = "download_ext002('2025','FQ', 'PL', '2025_1Q_PL_1.zip')download_ext002('2025','FQ', 'BS', '2025_1Q_BS_1.zip')"
        zip들 = {"2025_1Q_PL_1.zip": 손익, "2025_1Q_BS_1.zip": 자본}
        받은: list[str] = []

        def 받기(주소, 몸=None, **k):
            if 주소 in (B.쪽주소, B.목록주소):
                return b"" if 주소 == B.쪽주소 else 목록.encode()
            받은.append(주소.split("fl_nm=")[1])
            return zip들[받은[-1]]

        monkeypatch.setattr(B, "_받기", 받기)
        monkeypatch.setattr(B.time, "sleep", lambda s: None)
        보관 = tmp_path / "보관"
        첫 = B.만들기(str(tmp_path / "가"), 2025, 보관곳=str(보관), 동시=동시)
        assert sorted(받은) == ["2025_1Q_BS_1.zip", "2025_1Q_PL_1.zip"] and all(f["new"] for f in 첫["files"])
        assert (보관 / "2025_1Q_PL_1.zip").read_bytes() == 손익 and not list(보관.glob("*.part"))
        받은.clear()
        둘 = B.만들기(str(tmp_path / "나"), 2025, 보관곳=str(보관), 동시=동시)
        assert 받은 == [] and not any(f["new"] for f in 둘["files"])
        assert (tmp_path / "가").read_bytes() == (tmp_path / "나").read_bytes()
        (보관 / "2025_1Q_BS_1.zip").write_bytes(자본[: len(자본) // 2])          # 반쯤 받다 끊긴 파일
        B.만들기(str(tmp_path / "다"), 2025, 보관곳=str(보관), 동시=동시)
        assert 받은 == ["2025_1Q_BS_1.zip"] and (보관 / "2025_1Q_BS_1.zip").read_bytes() == 자본


class Test받는_연결:
    """매번 새 연결을 맺으면(urllib) DART 가 같은 파일을 3~4분에 걸쳐 줄 때가 잦았다 — 줄기마다 세션 하나로 이어 쓰고,
    끊기면 그 세션을 버리고 새 연결로 다시 받는다"""

    @pytest.fixture
    def 세션들(self, monkeypatch):
        만든: list = []

        class 답:
            def __init__(self, 바이트, 상태=200):
                self.content, self.상태 = 바이트, 상태

            def raise_for_status(self):
                if self.상태 >= 400:
                    raise RuntimeError(f"HTTP {self.상태}")

        class 세션:
            def __init__(self):
                self.물음: list = []
                만든.append(self)

            def get(self, 주소, timeout=None):
                self.물음.append(("GET", 주소, timeout))
                if 주소.endswith("끊김") and len(만든) < 3:
                    raise ConnectionError("끊김")
                return 답(b"zip", 503 if 주소.endswith("503") else 200)

            def post(self, 주소, data=None, timeout=None):
                self.물음.append(("POST", 주소, data))
                return 답(b"list")

        def 세션주기():
            if getattr(B._곳, "세션", None) is None:
                B._곳.세션 = 세션()
            return B._곳.세션

        monkeypatch.setattr(B, "_세션", 세션주기)
        monkeypatch.setattr(B.time, "sleep", lambda s: None)
        B._곳.세션 = None
        yield 만든
        B._곳.세션 = None

    def test_같은_세션을_이어_쓴다(self, 세션들):
        assert B._받기("https://x/a") == b"zip" and B._받기("https://x/b", 시한=300) == b"zip"
        assert len(세션들) == 1 and 세션들[0].물음 == [("GET", "https://x/a", 180), ("GET", "https://x/b", 300)]

    def test_몸이_있으면_POST(self, 세션들):
        assert B._받기("https://x/list", 몸=b"") == b"list" and 세션들[0].물음 == [("POST", "https://x/list", b"")]

    def test_끊기면_새_연결로_다시(self, 세션들):
        assert B._받기("https://x/끊김") == b"zip"
        assert len(세션들) == 3                              # 두 번 끊긴 세션은 버리고 세 번째 새 연결로

    def test_계속_실패하면_멈춘다(self, 세션들):
        with pytest.raises(RuntimeError):
            B._받기("https://x/503", 번=3)
        assert len(세션들) == 3


def test_세션은_줄기마다_하나_첫_쪽에서_쿠키를_받는다(monkeypatch):
    import sys
    import threading as th
    import types

    만든: list = []

    class 세션:
        def __init__(self):
            self.headers: dict = {}
            self.물음: list = []
            만든.append(self)

        def get(self, 주소, timeout=None):
            self.물음.append(주소)

    monkeypatch.setitem(sys.modules, "requests", types.SimpleNamespace(Session=세션))
    B._곳.세션 = None
    try:
        가, 나 = B._세션(), B._세션()
        assert 가 is 나 and 만든 == [가] and 가.물음 == [B.쪽주소]
        assert 가.headers["Referer"] == B.쪽주소 and "Mozilla" in 가.headers["User-Agent"]
        다른줄기: list = []
        t = th.Thread(target=lambda: 다른줄기.append(B._세션()))
        t.start(); t.join()
        assert 다른줄기[0] is not 가 and len(만든) == 2           # 줄기마다 제 연결
    finally:
        B._곳.세션 = None


# ── 서버: 파일에서 읽기·합치기 ─────────────────────────────────
@pytest.fixture(autouse=True)
def _가치위치_캐시_비우기():
    def 지우기():
        for 항목 in cache.keys_with_ttl():
            열쇠 = 항목.get("key") if isinstance(항목, dict) else 항목
            if isinstance(열쇠, str) and 열쇠.startswith("valuation:"):
                cache.delete(열쇠)
        try:
            R.limiter._storage.reset()
        except Exception:
            pass
    지우기()
    yield
    지우기()


_줄하나 = {"v": 3, "code": "005930", "fs": "연결", "q": [["2025-03-31", 8, 400], ["2025-06-30", 5, 410]],
         "y": [["2024-12-31", 33, 390]]}


def _종목(코드, **칸):
    return {"v": 3, "code": 코드, "fs": "연결", "q": [], "y": [], **칸}


class Test받기:
    @pytest.fixture
    def 파일(self, tmp_path, monkeypatch):
        """만드는 쪽(dart_bulk.파일쓰기)이 쓴 것을 읽는 쪽이 읽는다 — 둘의 모양이 어긋나면 여기서 걸린다"""
        길 = tmp_path / "data" / "kr.tsv.gz"
        monkeypatch.setattr(K, "파일", 길)

        def 쓰기(**종목들):
            B.파일쓰기(str(길), 종목들, {"v": B.판, "at": "2026-12-31", "from_year": 2020, "companies": len(종목들)})
            return 길
        return 쓰기

    def test_그_종목의_줄만_읽는다(self, 파일):
        파일(**{"0193W0": _종목("0193W0"), "005930": _줄하나, "000660": _종목("000660"), "950210": _종목("950210")})
        assert asyncio.run(K.받기("005930.KS")) == _줄하나 == asyncio.run(K.받기(" 005930 "))
        assert [asyncio.run(K.받기(c))["code"] for c in ("000660", "0193w0", "950210.KQ")] == ["000660", "0193W0", "950210"]

    def test_없는_종목은_None(self, 파일):
        파일(**{"000660": _종목("000660"), "005930": _줄하나})
        for 기호 in ("", "000001", "005931", "999999", "AAPL", "#", "5930"):
            assert asyncio.run(K.받기(기호)) is None, 기호

    def test_찾으면_거기서_멈춘다(self, 파일, monkeypatch):
        """파일을 통째로 풀어 들고 있지 않는다(풀면 3MB 가 넘는다 — 메모리 512MB 서버)"""
        파일(**{f"{i:06d}": _종목(f"{i:06d}") for i in range(1, 50)})
        읽은: list = []
        원래 = K.gzip.open

        class 세는파일:
            def __init__(self, *a):
                self.f = 원래(*a)

            def __enter__(self):
                return self

            def __exit__(self, *a):
                self.f.close()

            def __iter__(self):
                for 줄 in self.f:
                    읽은.append(줄)
                    yield 줄

        monkeypatch.setattr(K.gzip, "open", 세는파일)
        assert K._읽기("000003")["code"] == "000003" and len(읽은) == 4                # 첫 줄(요약) + 셋
        읽은.clear()
        assert K._읽기("0000025") is None and len(읽은) == 4                          # 지나쳤으면 없는 것이다

    @pytest.mark.parametrize("줄", [_종목("005930") | {"v": 1}, _종목("005930") | {"v": 2}, ["모양이", "다름"],
                                   _종목("005930") | {"q": None}])
    def test_모르는_판이나_모양은_안_쓴다(self, 파일, 줄):
        파일(**{"005930": 줄})
        assert asyncio.run(K.받기("005930")) is None

    def test_파일이_없거나_깨져도_답한다(self, 파일):
        assert asyncio.run(K.받기("005930")) is None                                 # 아직 없다
        길 = 파일(**{"005930": _줄하나})
        온것 = 길.read_bytes()
        길.write_bytes(온것[: len(온것) // 2])
        assert asyncio.run(K.받기("005930")) is None
        길.write_bytes("글".encode())
        assert asyncio.run(K.받기("005930")) is None

    def test_출처(self):
        assert K.출처(_줄하나) == {"source": "DART", "first": "2025-03-31", "quarters": 2, "v": 3}
        assert K.출처(None) == K.출처(_종목("005930")) == {"source": None}


class Test코드와_함께_두는_파일:
    """저장소가 비공개면 서버가 저장소의 파일을 밖에서 받을 수 없다 — 그래서 코드와 함께 배포한다"""

    def test_지난_5년을_셈할_만큼_들어_있다(self):
        with gzip.open(진짜파일, "rt", encoding="utf-8") as f:
            표시, 요약 = next(f).rstrip("\n").split("\t")
            줄들 = [줄.rstrip("\n").split("\t") for 줄 in f]
        요약 = json.loads(요약)
        assert 표시 == "#" and 요약["v"] == B.판 == K.아는판 and 요약["companies"] == len(줄들) >= 1500
        쓰는날 = date.fromisoformat(요약["at"]) + timedelta(days=1)
        assert 요약["from_year"] <= B.받을첫해(쓰는날)
        코드들 = [c for c, _ in 줄들]
        assert 코드들 == sorted(set(코드들)) and all(B._코드꼴.match(c) for c in 코드들)       # 읽는 쪽은 이 차례를 믿고 멈춘다
        for 코드, 글 in 줄들:
            d = json.loads(글)
            assert K._맞는꼴(d) and d["code"] == 코드, 코드
            assert [x[0] for x in d["q"]] == sorted({x[0] for x in d["q"]}), 코드

    def test_서버가_그_파일을_읽는다(self, monkeypatch):
        monkeypatch.setattr(K, "파일", 진짜파일)
        for 기호 in ("005930.KS", "000660", "035420"):
            d = asyncio.run(K.받기(기호))
            assert len(d["q"]) >= 20 and len(d["y"]) >= 5 and K.출처(d)["source"] == "DART", 기호

    def test_작다(self):
        """저장소와 서버에 그대로 실린다 — 새로 만들 때마다 이만큼씩 늘어난다"""
        assert 진짜파일.stat().st_size < 3_000_000

    def test_내용이_같으면_파일도_같다(self, tmp_path):
        """바뀐 것이 없는데 커밋이 생기지 않게 — 압축 머리에 만든 시각을 넣지 않고, 넣은 차례에 흔들리지 않는다"""
        가, 나 = tmp_path / "가.gz", tmp_path / "나.gz"
        요약 = {"v": 3, "at": "2026-12-31", "from_year": 2020, "companies": 2}
        B.파일쓰기(str(가), {"005930": _줄하나, "000660": _종목("000660")}, 요약)
        B.파일쓰기(str(나), {"000660": _종목("000660"), "005930": _줄하나}, 요약)
        assert 가.read_bytes() == 나.read_bytes()


class Test만드는_작업:
    """.github/workflows/kr-quarterly.yml — 석 달에 한 번 도는 일이라 깨져도 한참 뒤에야 안다. 올리는 데까지 여기서 돌려 본다"""

    @pytest.fixture(scope="class")
    def 작업(self):
        yaml = pytest.importorskip("yaml")
        글 = (저장소 / ".github" / "workflows" / "kr-quarterly.yml").read_text(encoding="utf-8")
        문서 = yaml.safe_load(글)
        return 글, 문서.get("on") or 문서.get(True), [s for s in 문서["jobs"]["build"]["steps"] if "run" in s]

    def test_석_달에_두_번까지만(self, 작업):
        """처음부터 받으면 세 시간까지 걸린다 — 비공개 저장소는 한 달 2,000분쯤까지만 무료다. 두 번째는 이어서 받는 것이라 금방
        끝나게, 받은 zip 을 보관해 두는 7일 안이어야 한다"""
        (예약,), 손으로 = 작업[1]["schedule"], "workflow_dispatch" in 작업[1]
        날들, 달들 = ([int(x) for x in 칸.split(",")] for 칸 in 예약["cron"].split()[2:4])
        assert len(날들) == 2 and 0 < 날들[1] - 날들[0] < 7 and len(달들) == 4 and 손으로

    def test_서버가_읽는_자리에_쓴다(self, 작업):
        자리 = str(진짜파일.relative_to(저장소))
        assert f"dart_bulk.py {자리} " in next(s["run"] for s in 작업[2] if "dart_bulk" in s["run"])

    @pytest.mark.parametrize("종목수, 삼성, 올라가나", [(1500, True, True), (1499, True, False), (1600, False, False)])
    def test_살펴보고_올린_뒤_안내대로_합쳐진다(self, 작업, tmp_path, 종목수, 삼성, 올라가나):
        bash, git = shutil.which("bash"), shutil.which("git")
        if not (bash and git):
            pytest.skip("bash·git 없음")
        글, _, 걸음들 = 작업
        원격, 일터, 받는곳 = tmp_path / "me" / "app.git", tmp_path / "일터", tmp_path / "받는곳"
        # 올리는 주소(https://…@github.com/me/app.git)를 이 폴더의 저장소로 돌린다 — 바깥에 나가지 않는다
        토큰 = "t"
        환경 = {"PATH": "/usr/bin:/bin:/usr/local/bin", "HOME": str(tmp_path), "GH_TOKEN": 토큰, "GITHUB_REPOSITORY": "me/app",
                "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": f"url.{tmp_path.as_uri()}/.insteadOf",
                "GIT_CONFIG_VALUE_0": f"https://x-access-token:{토큰}@github.com/"}

        def 돌리기(명령, 곳):
            return subprocess.run([bash, "-e", "-c", 명령], cwd=곳, env=환경, text=True, capture_output=True, timeout=60)

        원격.parent.mkdir()
        일터.mkdir()
        사람 = "-c user.name=me -c user.email=name@example.com"
        r = 돌리기(f"git init -q --bare -b main {원격} && git clone -q {원격} {받는곳} && cd {받는곳} && mkdir -p backend/data && "
                f"echo 옛것 > backend/data/kr_quarterly.tsv.gz && git add -A && git {사람} commit -q -m 처음 && git push -q origin HEAD:main",
                tmp_path)
        assert r.returncode == 0, r.stderr
        코드들 = [f"{i:06d}" for i in range(1, 종목수)] + ["005930" if 삼성 else "999999"]
        새것 = 일터 / "backend" / "data" / "kr_quarterly.tsv.gz"
        B.파일쓰기(str(새것), {c: _종목(c) for c in 코드들}, {"v": 3, "at": "2027-04-21", "from_year": 2021, "companies": len(코드들)})
        살피기, 올리기 = [s["run"] for s in 걸음들 if "1500" in s["run"] or "git push" in s["run"]]
        r = 돌리기(살피기, 일터)
        assert (r.returncode == 0) is 올라가나, r.stdout + r.stderr
        if not 올라가나:
            return
        r = 돌리기(올리기, 일터)
        assert r.returncode == 0, r.stderr
        assert set(돌리기("git branch --format='%(refname:short)'", 원격).stdout.split()) == {"main", "kr-quarterly-update"}
        # 파일 맨 위에 적어 둔 대로 합친다
        합치는말 = re.search(r"^##   (git fetch .+)$", 글, re.M)[1]
        r = 돌리기(합치는말, 받는곳)
        assert r.returncode == 0, r.stderr
        assert (받는곳 / "backend/data/kr_quarterly.tsv.gz").read_bytes() == 새것.read_bytes()
        assert 돌리기("git status --short", 받는곳).stdout.split() == ["M", "backend/data/kr_quarterly.tsv.gz"]      # 그 파일만


class Test합치기:
    def test_같은_기간은_DART_값으로_없는_기간은_더한다(self):
        재무 = {"annual": [{"period": "2024-12-31", "net_income": 30, "total_equity": 380, "eps": 5},
                          {"period": "2023", "net_income": 1}],
                "quarterly": [{"period": "2025-06-30", "net_income": None, "total_equity": 405, "ebit": 9},
                              {"period": "2025-09-30", "net_income": 12, "total_equity": 420},
                              {"period": "2026Q1", "net_income": 99}],
                "source": "야후"}
        d = K.합치기(재무, {**_줄하나, "q": [*_줄하나["q"], ["2025-09-30", None, None]]})
        assert d["source"] == "야후"
        assert d["quarterly"] == [{"period": "2026Q1", "net_income": 99},
                                  {"period": "2025-03-31", "net_income": 8, "total_equity": 400},
                                  {"period": "2025-06-30", "net_income": 5, "total_equity": 410, "ebit": 9},
                                  {"period": "2025-09-30", "net_income": 12, "total_equity": 420}]   # DART 가 비면 야후 그대로
        assert d["annual"] == [{"period": "2023", "net_income": 1},
                               {"period": "2024-12-31", "net_income": 33, "total_equity": 390, "eps": 5}]
        assert 재무["quarterly"][0]["net_income"] is None                  # 받은 것은 건드리지 않는다

    def test_파일이_없으면_그대로(self):
        재무 = {"annual": [], "quarterly": []}
        assert K.합치기(재무, None) is 재무 and K.합치기(None, None) is None
        assert K.합치기(재무, {"v": 9, "q": [], "y": []}) is 재무
        assert K.합치기(재무, {"v": 1, "q": [["2025-03-31", 1, 2]], "y": []}) is 재무      # 옛 판은 안 쓴다
        assert K.합치기(재무, {"v": 2, "q": [["2025-03-31", 1, 2]], "y": []}) is 재무

    def test_재무가_없어도_DART_만으로(self):
        d = K.합치기(None, _줄하나)
        assert [x["period"] for x in d["quarterly"]] == ["2025-03-31", "2025-06-30"] and d["annual"][0]["net_income"] == 33

    def test_엉뚱한_줄은_넘어간다(self):
        d = K.합치기({"annual": [], "quarterly": []}, {"v": 3, "q": [["2025-03-31"], [1, 2, 3], ["2025-6-3", 1, 2], None,
                                                                 ["2025-03-31", "8", 400]], "y": []})
        assert d["quarterly"] == [{"period": "2025-03-31", "total_equity": 400}]


# ── 가치 위치에 실제로 쓰이나 ───────────────────────────────────
def _날들(n: int, 끝: str = "2026-11-11") -> list[str]:
    out, d = [], date.fromisoformat(끝)
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d.isoformat())
        d -= timedelta(days=1)
    return out[::-1]


def _분기끝들(첫해: int, 끝해: int) -> list[str]:
    return [f"{y}-{md}" for y in range(첫해, 끝해 + 1) for md in ("03-31", "06-30", "09-30", "12-31")]


@pytest.fixture
def 원천(monkeypatch):
    """야후 모양(연간 4년 · 최근 5분기 · 그 앞 분기 하나는 빈 줄) + DART 모양(2020년~ 분기) — 실적이 2025년 하반기부터
    빠르게 늘어 연간으로만 셈하면 그 무렵 PER 이 크게 부푼다"""
    날들 = _날들(1250)
    종가 = list(np.linspace(100, 300, len(날들)))
    끝들 = [e for e in _분기끝들(2020, 2026) if e <= "2026-09-30"]
    분기순 = {e: (10 if e < "2025-07-01" else 10 + 15 * (i + 1)) for i, e in enumerate(끝들)}
    연간 = [{"period": f"{y}-12-31", "net_income": sum(v for e, v in 분기순.items() if e.startswith(str(y))),
            "total_equity": 1000 + 100 * (y - 2020)} for y in range(2022, 2026)]
    야후분기 = [{"period": "2025-06-30", "net_income": None, "total_equity": None}] + [
        {"period": e, "net_income": 분기순[e], "total_equity": 2000} for e in 끝들 if e >= "2025-09-30"]
    상자 = {"재무": {"annual": 연간, "quarterly": 야후분기},
          "분기": {"v": 3, "code": "005930", "fs": "연결", "q": [[e, 분기순[e], 2000] for e in 끝들],
                 "y": [[f"{y}-12-31", sum(v for e, v in 분기순.items() if e.startswith(str(y))), 1000 + 100 * (y - 2020)]
                       for y in range(2020, 2026)]}}
    부름: list = []

    async def 재무(symbol, market, 기다림=None):
        return 상자["재무"]

    async def 지표(symbol, market, 기다림=None):
        return {"per": 10.0, "pbr": 1.5}

    async def 분기(symbol):
        부름.append(symbol)
        return 상자["분기"]

    monkeypatch.setattr(R.yf_service, "get_ohlcv", lambda *a: [{"date": d, "close": c} for d, c in zip(날들, 종가)])
    monkeypatch.setattr(R.fundamentals_service, "get_financials", 재무)
    monkeypatch.setattr(R.fundamentals_service, "get_fundamentals", 지표)
    monkeypatch.setattr(R.kr_quarterly, "받기", 분기)
    return 날들, 종가, 상자, 부름


class Test가치위치에_쓰인다:
    def test_국내는_DART_분기를_합쳐_셈한다(self, 원천):
        날들, 종가, 상자, 부름 = 원천
        d = TestClient(app).get(f"{API}/KR/005930/valuation-position").json()
        합친것 = K.합치기(상자["재무"], 상자["분기"])
        기대 = V.가치위치(날들, np.array(종가), 합친것)
        안합친것 = V.가치위치(날들, np.array(종가), 상자["재무"])
        assert 부름 == ["005930"]
        for 칸 in ("per", "pbr"):
            assert {k: d[칸][k] for k in 기대[칸]} == 기대[칸]
        # 합치지 않으면 야후의 빈 분기(2025-06-30) 때문에 2026년 3월 말까지 2024년 연간 실적으로 셈해, 실적이 뛴 뒤에도
        # PER 이 부푼 채로 남아 '가장 비쌌던 날' 이 연간 실적이 알려지기 전날로 밀린다(운영의 삼성전자와 같은 꼴)
        assert 안합친것["per"]["priciest"]["date"] == "2026-03-30"
        assert d["per"]["priciest"]["date"] == "2025-11-13"                 # 3분기 실적이 알려지기 전날(9월 말 + 45일)
        # 5년 창 내내 최근 4분기로 셈한다 — 합치지 않으면 2022년 연간 실적이 알려진 2023-03-31 부터
        assert d["per"]["from"] == 날들[0] and d["per"]["days"] == len(날들) - 1
        assert 안합친것["per"]["from"] == "2023-03-31"
        assert d["per"]["basis"] == {"kind": "ttm", "end": "2026-09-30"}

    def test_해외는_묻지_않는다(self, 원천):
        *_, 부름 = 원천
        r = TestClient(app).get(f"{API}/US/AAPL/valuation-position")
        assert r.status_code == 200 and 부름 == [] and "quarterly_source" not in r.json()

    def test_분기_자료_출처를_싣는다(self, 원천):
        """서버 기록을 볼 수 없는 곳(운영 확인)에서도 DART 분기로 셈했는지 보이게"""
        _, _, 상자, _ = 원천
        d = TestClient(app).get(f"{API}/KR/005930/valuation-position").json()
        assert d["quarterly_source"] == {"source": "DART", "first": "2020-03-31", "quarters": len(상자["분기"]["q"]),
                                         "v": 상자["분기"]["v"]}
        상자["분기"] = None
        assert TestClient(app).get(f"{API}/KR/000660/valuation-position").json()["quarterly_source"] == {"source": None}

    def test_DART_분기가_없는_종목도_한_시간_들고_있는다(self, 원천, monkeypatch):
        """파일에 없는 종목은 곧 다시 물어도 없다 — 재무를 아예 못 받았을 때만 짧게"""
        _, _, 상자, _ = 원천
        담은: dict = {}
        원래 = R.cache.set
        monkeypatch.setattr(R.cache, "set", lambda k, v, ttl=None: (담은.__setitem__(k, ttl), 원래(k, v, ttl)))
        상자["분기"] = None
        TestClient(app).get(f"{API}/KR/000660/valuation-position")
        assert 담은["valuation:position:v2:KR:000660"] == 3600
        상자["재무"] = None
        TestClient(app).get(f"{API}/KR/035420/valuation-position")
        assert 담은["valuation:position:v2:KR:035420"] == 300

    def test_읽다가_터져도_답한다(self, 원천, monkeypatch):
        async def 터짐(symbol):
            raise RuntimeError("디스크가 이상하다")
        monkeypatch.setattr(R.kr_quarterly, "받기", 터짐)
        r = TestClient(app).get(f"{API}/KR/005930/valuation-position")
        assert r.status_code == 200 and r.json()["per"]["why"] is None
