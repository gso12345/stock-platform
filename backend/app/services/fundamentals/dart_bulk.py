"""DART 재무정보 일괄다운로드 → 종목별 분기 순이익·자본(사용자: "분기자료를 더 길게 받아와줘").
(받을 때만 requests 를 쓴다 — 읽고 쌓는 셈은 표준 라이브러리만)

왜 — 국내 종목의 분기 재무는 야후·네이버·와이즈리포트 모두 최근 5분기뿐이다(운영 밖에서 확인). 가치 위치(지난 5년의
PER 자리)는 날마다 '그날 알려져 있던 최근 4분기 순이익' 으로 셈하는데, 분기가 짧으면 그 앞은 연간 실적으로 셈해 실적이
빠르게 바뀐 종목이 크게 틀린다(삼성전자 2026년 6월 — 2025년 2분기가 비어 2025년 연간 순이익으로 셈해 '가장 비쌀 때
54.7배', 4분기 합이면 30배 안팎). DART 키 없이 긴 분기를 주는 곳은 OpenDART 의 '재무정보 일괄다운로드' 뿐이다 —
2016년 1분기부터 보고서마다 전 상장사의 손익계산서·재무상태표를 zip(분기당 손익 3MB · 재무상태 5MB)으로 준다.

어디서 — 받고 푸는 일이 무거워(풀면 분기당 80MB 남짓) 0.15 CPU 서버에서는 하지 않는다. GitHub Actions 가 석 달에 한 번
이 파일을 스크립트로 돌려 1MB 남짓한 파일 하나로 줄이고(.github/workflows/kr-quarterly.yml), 그 파일을 코드와 함께 배포해
서버가 읽는다(kr_quarterly). 그래서 이 파일은 표준 라이브러리만 쓴다(앱을 불러오지 않는다).

무엇을
  · 순이익 — 지배기업 소유주 몫(연결)이 있으면 그것(공식 PER·EPS 와 같은 기준), 없으면(별도만 내는 회사) 당기순이익.
    분기 보고서의 '당기 N분기 3개월' 이 그 분기 값. 4분기는 사업보고서의 연간 값 − 3분기 보고서의 누적(9개월)
  · 자본 — 지배기업 소유주 몫이 있으면 그것, 없으면 자본총계. 보고서의 '당기 …말'
  · 연결 재무제표가 있으면 연결, 없으면 별도. 원화(KRW)만
  · 기간의 끝은 보고서의 결산기준일 — 3월 결산 회사도 제 날짜로 선다

파일 모양(backend/data/kr_quarterly.tsv.gz) — 종목마다 한 줄, 종목코드 차례로 '코드<탭>아래 JSON'
  {"v": 3, "code": "005930", "fs": "연결", "q": [["2026-03-31", 순이익, 자본], …], "y": [["2025-12-31", 순이익, 자본], …]}
  값이 없으면 null. q 는 분기(3개월) 순이익, y 는 연간 순이익. 둘 다 날짜 차례.
  첫 줄만 다르다 — '#<탭>{"v": 3, "at": 만든 날, "from_year": 시작 해, "companies": 종목 수}'

돌리기 — python dart_bulk.py <내보낼 파일> [시작 해] [--cache 보관 폴더] [--jobs 동시 수]
"""
from __future__ import annotations

import gzip
import io
import json
import os
import re
import threading
import time
import zipfile
from datetime import date, datetime, timezone

쪽주소 = "https://opendart.fss.or.kr/disclosureinfo/fnltt/dwld/main.do"
목록주소 = "https://opendart.fss.or.kr/disclosureinfo/fnltt/dwld/list.do"
받기주소 = "https://opendart.fss.or.kr/cmm/downloadFnlttZip.do?fl_nm="
_UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"

#: 보고서 갈래(목록의 두 번째 값) — 1분기 · 반기 · 3분기 · 사업보고서
보고서들 = ("FQ", "HY", "TQ", "FY")
#: 순이익 — 앞의 것이 있으면 그것(연결의 지배주주 몫), 없으면 뒤의 것(당기순이익)
순이익칸 = ("ifrs-full_ProfitLossAttributableToOwnersOfParent", "ifrs-full_ProfitLoss")
#: 자본 — 지배주주 몫, 없으면 자본총계
자본칸 = ("ifrs-full_EquityAttributableToOwnersOfParent", "ifrs-full_Equity")
#: 파일 모양의 판 — 서버(kr_quarterly)가 모르는 판이면 안 쓴다. 2: 다음 해 보고서의 정정된 값을 먼저 쓰고 4분기를
#: 연간 − 1·2·3분기 합으로(1 은 그때그때 보고서 값이라 3,005곳 가운데 356곳이 어느 해엔가 분기 합과 연간이 15% 넘게
#: 어긋났다).
#: 3: 정정된 연간이 분기 정정과 어긋나면 그해 4분기와 가까운 연간을 쓴다(네이버 2021년 4분기가 15조 3천억으로 튀었다)
판 = 3

_목록꼴 = re.compile(r"download_ext002\(\s*'(\d{4})'\s*,\s*'(\w+)'\s*,\s*'(\w+)'\s*,\s*'([^']+\.zip)'\s*\)")
_날꼴 = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_코드꼴 = re.compile(r"^[0-9A-Z]{6}$")


def 목록읽기(html: str) -> list[tuple[int, str, str, str]]:
    """일괄다운로드 목록(list.do 의 HTML) → [(사업연도, 보고서 FQ·HY·TQ·FY, 표 BS·PL·CF·CE, zip 이름)]"""
    return [(int(y), k, s, f) for y, k, s, f in _목록꼴.findall(html or "")]


def _수(글: str) -> int | None:
    """'49,236,027,000,000' · '-11,618,644,000,000' → 수. 빈칸·'-' 는 None"""
    s = (글 or "").replace(",", "").strip()
    if not s or s == "-":
        return None
    try:
        return int(s)
    except ValueError:
        try:
            return int(round(float(s)))
        except ValueError:
            return None


def _이름(정보: zipfile.ZipInfo) -> str:
    """zip 안의 한글 파일 이름 — 표시 비트가 없으면 cp437 로 읽혀 있다(실제는 cp949)"""
    if 정보.flag_bits & 0x800:
        return 정보.filename
    try:
        return 정보.filename.encode("cp437").decode("cp949")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return 정보.filename


def 표읽기(zip바이트: bytes, 칸들: tuple[str, ...]) -> dict[str, dict]:
    """일괄다운로드 zip 하나(손익 PL 또는 재무상태 BS) → {종목코드: {"끝": 결산기준일, "값": 당기, "누적": 당기 누적,
    "전기": 지난해 같은 때(정정된 값), "전기누적": 지난해 같은 때 누적}}.

    zip 안에는 손익계산서·포괄손익계산서(또는 재무상태표)가 별도·연결 · 일반·금융·보험·은행·증권으로 나뉜 TSV(cp949)가
    여럿 있다. 종목마다 연결이 있으면 연결, 없으면 별도를 쓰고, 칸들 가운데 앞의 것부터 찾는다. '값' 은 첫 '당기' 열
    (분기 보고서의 손익은 3개월 · 재무상태는 그 분기 말 · 사업보고서는 연간), '누적' 은 손익 분기 보고서의 '당기 … 누적'.
    '전기' 는 손익 분기 보고서의 '전기 … 3개월', 사업보고서의 '전기'(지난해 연간) — 그 뒤에 정정된 값이다"""
    모음: dict[str, dict[str, dict]] = {}          # 코드 → {"연결"|"별도": {"끝", 항목코드: (값, 누적, 전기, 전기누적)}}
    with zipfile.ZipFile(io.BytesIO(zip바이트)) as z:
        for 정보 in z.infolist():
            if not _이름(정보).lower().endswith(".txt"):
                continue
            with z.open(정보) as f:
                줄들 = io.TextIOWrapper(f, encoding="cp949", errors="replace", newline="")
                머리 = [h.strip() for h in next(줄들, "").rstrip("\r\n").split("\t")]
                try:
                    종류i, 코드i, 기준i, 통화i, 항목i = (머리.index(h) for h in
                                                       ("재무제표종류", "종목코드", "결산기준일", "통화", "항목코드"))
                except ValueError:
                    continue
                당기들 = [i for i, h in enumerate(머리) if h.startswith("당기")]
                if not 당기들:
                    continue
                값i = 당기들[0]
                누적i = next((i for i in 당기들 if "누적" in 머리[i]), None)
                # 지난해 같은 때 — 분기 보고서는 '전기 N분기 3개월'·'전기 N분기 누적', 사업보고서는 '전기'. 재무상태표의
                # '전기말' 은 지난해 연말이라(같은 분기 말이 아니다) 안 쓴다
                전기i = next((i for i, h in enumerate(머리) if h.startswith("전기") and "3개월" in h),
                            next((i for i, h in enumerate(머리) if h == "전기"), None))
                전기누적i = next((i for i, h in enumerate(머리) if h.startswith("전기") and "누적" in h), None)

                def 열(칸: list, i: int | None) -> int | None:
                    return _수(칸[i]) if i is not None and len(칸) > i else None
                for 줄 in 줄들:
                    칸 = 줄.rstrip("\r\n").split("\t")
                    if len(칸) <= 값i or 칸[항목i].strip() not in 칸들:
                        continue
                    코드 = 칸[코드i].strip().strip("[]").strip()
                    기준 = 칸[기준i].strip()
                    if not _코드꼴.match(코드) or not _날꼴.match(기준) or 칸[통화i].strip() != "KRW":
                        continue
                    쪽 = "연결" if 칸[종류i].strip().endswith("연결") else "별도"
                    자리 = 모음.setdefault(코드, {}).setdefault(쪽, {"끝": 기준})
                    값 = _수(칸[값i])
                    if 값 is not None and 칸[항목i].strip() not in 자리:      # 같은 항목이 두 표(손익·포괄손익)에 있으면 앞의 것
                        자리[칸[항목i].strip()] = (값, 열(칸, 누적i), 열(칸, 전기i), 열(칸, 전기누적i))
    out: dict[str, dict] = {}
    for 코드, 쪽들 in 모음.items():
        for 쪽 in ("연결", "별도"):
            자리 = 쪽들.get(쪽)
            if not 자리:
                continue
            항목 = next((자리[c] for c in 칸들 if c in 자리), None)
            if 항목 is None:
                continue
            out[코드] = {"끝": 자리["끝"], "값": 항목[0], "누적": 항목[1], "전기": 항목[2], "전기누적": 항목[3], "fs": 쪽}
            break
    return out


def _한해앞(끝: str) -> str:
    """'2026-03-31' → '2025-03-31'(2월 29일은 28일로)"""
    y, m, d = int(끝[:4]) - 1, int(끝[5:7]), int(끝[8:10])
    if m == 2 and d == 29:
        d = 28
    return f"{y:04d}-{m:02d}-{d:02d}"


def 날짜마다_하나(줄들: list[list]) -> list[list]:
    """[끝, 순이익, 자본]을 날짜 차례로, 한 날짜에 하나만. 결산월을 바꾼 회사는 같은 날이 두 보고서에 걸린다(3,005곳
    가운데 14곳) — 자본까지 적힌 줄이 그날의 보고서다(자본이 늘어난 만큼이 그 줄의 순이익과 맞는다)"""
    고른 = {줄[0]: 줄 for 줄 in sorted(줄들, key=lambda x: x[2] is not None)}
    return [고른[끝] for 끝 in sorted(고른)]


def 쌓기(손익: dict[tuple[int, str], dict], 자본: dict[tuple[int, str], dict]) -> dict[str, dict]:
    """보고서마다 읽은 표 → 종목별 분기·연간 줄.

    손익·자본 — {(사업연도, 보고서): 표읽기 결과}. 분기 순이익은 그 분기의 3개월 값, 4분기는 연간 − 1·2·3분기 합(한
    분기라도 없으면 연간 − 3분기 누적) — 그래서 네 분기의 합이 늘 그해 연간과 같다. 줄의 날짜는 그 보고서의
    결산기준일(손익이 없으면 자본 쪽, 그해 보고서가 없으면 다음 해 보고서의 날짜에서 한 해 앞).

    정정 — 회사는 지난 분기 실적을 뒤 보고서에서 고쳐 낸다(중단영업 재분류 따위). 그때그때 보고서 값만 쓰면 네 분기의
    합이 연간과 크게 어긋났다(네이버 2022년 — 분기 합 1조 1,879억 · 연간 7,603억. 전체 3,005곳 가운데 356곳이 어느 해엔가
    15% 넘게 어긋나, 가치 위치가 분기 실적을 통째로 안 쓰고 연간으로 셈했다). 다음 해 보고서가 있으면 그 '전기'(정정된
    지난해 같은 때) 값을 먼저 쓴다. 자본은 분기 말의 값이라 그해 보고서 것을 쓴다"""
    코드들 = {c for 표 in (*손익.values(), *자본.values()) for c in 표}
    해들 = sorted({해 for 해, _ in (*손익, *자본)})
    out: dict[str, dict] = {}
    for 코드 in sorted(코드들):
        분기: list[list] = []
        연간: list[list] = []
        연결 = False
        for 해 in 해들:
            pl = {k: 손익.get((해, k), {}).get(코드) for k in 보고서들}
            bs = {k: 자본.get((해, k), {}).get(코드) for k in 보고서들}
            다음 = {k: 손익.get((해 + 1, k), {}).get(코드) for k in 보고서들}
            연결 |= any(x and x.get("fs") == "연결" for x in (*pl.values(), *bs.values()))

            def 고친값(k: str, 칸: str = "전기", 내칸: str = "값"):
                """다음 해 보고서의 정정된 값, 없으면 그해 보고서 값"""
                v = (다음[k] or {}).get(칸)
                return v if v is not None else (pl[k] or {}).get(내칸)
            q값 = {k: 고친값(k) for k in ("FQ", "HY", "TQ")}
            연 = 고친값("FY")
            넷째 = None
            if 연 is not None:
                구달 = 고친값("TQ", "전기누적", "누적")
                if all(v is not None for v in q값.values()):
                    세분기 = sum(q값.values())
                    연그해 = (pl["FY"] or {}).get("값")
                    누적그해 = (pl["TQ"] or {}).get("누적")
                    if 연그해 is not None and 누적그해 is not None and 연그해 != 연:
                        # 정정된 연간이 분기 정정에 없는 것까지 담으면(네이버 2021년 — 다음 해 사업보고서는 연간을 1조 5천억
                        # → 16조 5천억으로 고쳤는데 다음 해 분기 보고서의 '전기' 는 그대로) 그 차이가 몽땅 4분기로 몰린다
                        # (4분기 15조 3천억). 그해 보고서끼리 셈한 4분기(연간 − 3분기 누적)와 더 가까운 연간을 쓴다
                        그해넷째 = 연그해 - 누적그해
                        연 = min((연, 연그해), key=lambda f: abs((f - 세분기) - 그해넷째))
                    넷째 = 연 - 세분기
                elif 구달 is not None:
                    넷째 = 연 - 구달
            for k in 보고서들:
                끝 = (pl[k] or bs[k] or {}).get("끝")
                if not 끝 and (다음[k] or {}).get("끝"):
                    끝 = _한해앞(다음[k]["끝"])
                if not 끝:
                    continue
                순 = 넷째 if k == "FY" else q값[k]
                자 = (bs[k] or {}).get("값")
                if 순 is not None or 자 is not None:
                    분기.append([끝, 순, 자])
                if k == "FY" and (연 is not None or 자 is not None):
                    연간.append([끝, 연, 자])
        if 분기 or 연간:
            out[코드] = {"v": 판, "code": 코드, "fs": "연결" if 연결 else "별도",
                        "q": 날짜마다_하나(분기), "y": 날짜마다_하나(연간)}
    return out


# ── 받기(GitHub Actions 에서) ──────────────────────────────────

_곳 = threading.local()


def _세션():
    """줄기마다 세션 하나 — 연결을 이어 쓴다(keep-alive). 매번 새 연결을 맺으면(urllib) DART 가 같은 파일을 3~4분에
    걸쳐 줄 때가 잦았다(이어 쓰는 연결로는 8~13초 — 운영 밖에서 같은 파일로 잼). 처음에 첫 쪽을 열어 쿠키를 받는다"""
    import requests  # 받을 때(GitHub Actions)만 — 앱은 이 길을 안 쓴다
    s = getattr(_곳, "세션", None)
    if s is None:
        s = requests.Session()
        s.headers.update({"User-Agent": _UA, "Referer": 쪽주소, "X-Requested-With": "XMLHttpRequest"})
        s.get(쪽주소, timeout=60)
        _곳.세션 = s
    return s


def _받기(주소: str, 몸: bytes | None = None, 시한: int = 180, 번: int = 4) -> bytes:
    """몸이 있으면 POST. 끊기면 그 세션을 버리고 새 연결로 몇 번 더"""
    for i in range(번):
        try:
            s = _세션()
            r = s.post(주소, data=몸, timeout=시한) if 몸 is not None else s.get(주소, timeout=시한)
            r.raise_for_status()
            return r.content
        except Exception:
            _곳.세션 = None
            if i == 번 - 1:
                raise
            time.sleep(5 * (i + 1))
    raise RuntimeError("닿지 않음")


def _보관된것(보관곳: str | None, 이름: str) -> bytes | None:
    """보관해 둔 zip — 이름에 만든 시각이 붙어 있어(2020_1Q_PL_20231117043703.zip) 이름이 같으면 내용도 같다"""
    if not 보관곳:
        return None
    길 = os.path.join(보관곳, os.path.basename(이름))
    try:
        with open(길, "rb") as f:
            바이트 = f.read()
        zipfile.ZipFile(io.BytesIO(바이트)).testzip()              # 반쯤 받다 끊긴 것이면 다시 받는다
        return 바이트
    except Exception:
        return None


def _보관하기(보관곳: str | None, 이름: str, 바이트: bytes) -> None:
    if not 보관곳:
        return
    os.makedirs(보관곳, exist_ok=True)
    길 = os.path.join(보관곳, os.path.basename(이름))
    with open(길 + ".part", "wb") as f:
        f.write(바이트)
    os.replace(길 + ".part", 길)


def 받을첫해(오늘: date) -> int:
    """몇 년 보고서부터 받나 — 가치 위치는 지난 5년의 첫날에도 그날 알려져 있던 최근 4분기를 쓴다. 다섯 해 전 1월이면 3분기까지
    나와 있어서, 그 4분기는 일곱 해 전 4분기에서 시작한다(여섯 해만 받으면 해가 바뀔 때마다 첫 석 달이 빠진다)"""
    return 오늘.year - 7


def 파일쓰기(길: str, 종목들: dict[str, dict], 요약: dict) -> None:
    """파일 하나로 쓴다 — 서버가 앞에서부터 읽다가 묻는 종목에서 멈추게 종목코드 차례로(kr_quarterly).
    압축 머리에 만든 시각을 넣지 않아(mtime=0) 내용이 같으면 파일도 같다"""
    def 글(d: dict) -> str:
        return json.dumps(d, ensure_ascii=False, separators=(",", ":"))

    줄들 = [f"#\t{글(요약)}"] + [f"{코드}\t{글(종목들[코드])}" for 코드 in sorted(종목들)]
    os.makedirs(os.path.dirname(os.path.abspath(길)), exist_ok=True)
    with open(길, "wb") as f:
        f.write(gzip.compress(("\n".join(줄들) + "\n").encode("utf-8"), 9, mtime=0))


def 만들기(내보낼파일: str, 시작해: int, 보관곳: str | None = None, 동시: int = 4) -> dict:
    """시작해부터 올해까지 손익·재무상태 zip 을 받아 파일 하나로 쓴다. 쓴 것의 요약을 돌려준다.

    보관곳 — 받은 zip 을 두는 폴더(GitHub Actions 캐시). 이름이 같은 파일은 다시 받지 않는다 — DART 는 파일 하나에
    몇 분씩 걸릴 때가 있어(운영 밖에서 잼: 같은 크기가 5초일 때도 4분일 때도) 60여 개를 다 받지 못하고 시한을 넘기면 다음에
    이어서 받는다. 동시 — 한꺼번에 받는 수(받는 대로 읽고 버려 메모리를 덜 쓴다)"""
    from concurrent.futures import ThreadPoolExecutor, as_completed
    목록 = 목록읽기(_받기(목록주소, 몸=b"").decode("utf-8", "replace"))
    if not 목록:
        raise RuntimeError("일괄다운로드 목록이 비었다(모양이 바뀌었나)")
    할것 = [x for x in sorted(목록) if x[0] >= 시작해 and x[1] in 보고서들 and x[2] in ("PL", "BS")]

    def 하나(이름: str) -> tuple[bytes, bool]:
        if (있던것 := _보관된것(보관곳, 이름)) is not None:
            return 있던것, False
        바이트 = _받기(받기주소 + 이름, 시한=300)
        _보관하기(보관곳, 이름, 바이트)
        time.sleep(1)                                        # 한 줄기에서 몰아 받지 않는다
        return 바이트, True

    손익: dict[tuple[int, str], dict] = {}
    자본: dict[tuple[int, str], dict] = {}
    받은것 = []
    시작 = time.time()
    with ThreadPoolExecutor(max_workers=max(1, 동시)) as 일꾼:
        일들 = {일꾼.submit(하나, 이름): (해, 보고서, 표, 이름) for 해, 보고서, 표, 이름 in 할것}
        for 일 in as_completed(일들):
            해, 보고서, 표, 이름 = 일들[일]
            바이트, 새로 = 일.result()
            읽은것 = 표읽기(바이트, 순이익칸 if 표 == "PL" else 자본칸)
            (손익 if 표 == "PL" else 자본)[(해, 보고서)] = 읽은것
            받은것.append({"file": 이름, "companies": len(읽은것), "bytes": len(바이트), "new": 새로})
            print(f"{이름}: {len(바이트):,}B · {len(읽은것):,}곳 · {'새로 받음' if 새로 else '보관된 것'} · "
                  f"{time.time() - 시작:.0f}초", flush=True)
    받은것.sort(key=lambda x: x["file"])
    종목들 = 쌓기(손익, 자본)
    요약 = {"v": 판, "at": datetime.now(timezone.utc).date().isoformat(), "from_year": 시작해, "companies": len(종목들)}
    파일쓰기(내보낼파일, 종목들, 요약)
    return {**요약, "files": 받은것}


if __name__ == "__main__":
    import argparse
    인자 = argparse.ArgumentParser(description="DART 재무정보 일괄다운로드 → 종목별 분기 순이익·자본")
    인자.add_argument("out", help="내보낼 파일(backend/data/kr_quarterly.tsv.gz)")
    인자.add_argument("from_year", nargs="?", type=int, default=받을첫해(date.today()), help="시작 해(기본: 올해 − 7)")
    인자.add_argument("--cache", default=None, help="받은 zip 을 보관하는 폴더 — 이름이 같으면 다시 받지 않는다")
    인자.add_argument("--jobs", type=int, default=2, help="한꺼번에 받는 수")
    a = 인자.parse_args()
    요약 = 만들기(a.out, a.from_year, 보관곳=a.cache, 동시=a.jobs)
    새로 = sum(1 for f in 요약["files"] if f.get("new"))
    print(f"{요약['companies']:,}곳 · 보고서 {len(요약['files'])}개(새로 받은 것 {새로}개)", flush=True)
