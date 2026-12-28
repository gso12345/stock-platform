"""CUSIP(미국 증권 번호) → 티커, 화면에 보일 회사 이름."""
from __future__ import annotations

import io
import re
import time
import zipfile
from collections.abc import Callable
from datetime import date

import httpx

from . import store
from .sec import FTD_URL, _받기
from .store import _판

#: 결제 불이행 자료에서 못 찾은 CUSIP 은 이만큼 지나 다시 찾는다(새로 상장·새로 거래된 종목)
티커재시도 = 7 * 86400
#: 결제 불이행 자료를 몇 개까지 뒤지나(보름에 하나 — 열두 달 치). 석 달 치(6)로는 못 찾은 종목이 26곳이었는데
#  열두 달 치로 3곳이 됐다 — 거래가 드물어 석 달 동안 결제 불이행이 없던 종목(리 루·소로스의 작은 종목들)
FTD최대 = 24
#: 못 찾은 것(miss)을 적은 꼴의 판 — 뒤지는 범위를 넓히면 올려, 이레를 기다리지 않고 바로 다시 찾게 한다
티커판 = 2


# ── CUSIP → 티커 ──────────────────────────────────────────
def ftd_이름들(오늘: date, 개수: int = 10) -> list[str]:
    """결제 불이행 자료 이름(새것부터) — 'YYYYMMa'(1~15일) · 'YYYYMMb'(16일~말일)"""
    out: list[str] = []
    y, m = 오늘.year, 오늘.month
    while len(out) < 개수:
        out += [f"{y}{m:02d}b", f"{y}{m:02d}a"]
        y, m = (y, m - 1) if m > 1 else (y - 1, 12)
    return out[:개수]


#: 결제 불이행 자료 하나를 풀었을 때의 상한 — 실제로는 6~10MB(zip 1.3MB). 작게 와서 크게 풀리는 파일을 막는다
_FTD풀림최대 = 80 * 1024 * 1024


def ftd_읽기(zip본문: bytes, 찾을: set[str]) -> dict[str, list[str]]:
    """결제 불이행 자료(zip 안의 '|' 로 나눈 글) → {CUSIP: [티커, 설명]} — 찾을 것만.
    푼 크기는 zip 이 적어 둔 값(file_size)만 믿지 않고 읽으면서도 센다 — 적어 둔 값은 거짓일 수 있다"""
    out: dict[str, list[str]] = {}
    읽음 = 0
    with zipfile.ZipFile(io.BytesIO(zip본문)) as zf:
        for 정보 in zf.infolist():
            if 정보.file_size > _FTD풀림최대:
                raise ValueError("결제 불이행 자료가 너무 큼")
            with zf.open(정보) as f:
                for 줄 in io.TextIOWrapper(f, encoding="latin-1", errors="replace"):
                    읽음 += len(줄)
                    if 읽음 > _FTD풀림최대:
                        raise ValueError("결제 불이행 자료가 너무 큼")
                    칸 = 줄.rstrip("\r\n").split("|")
                    if len(칸) < 5:
                        continue
                    c = 칸[1].strip().upper()
                    if c in 찾을 and c not in out:
                        s = 칸[2].strip().upper()
                        if s:
                            out[c] = [s, 칸[4].strip()[:80]]
    return out


def 티커채우기(cusip들: set[str], 표: dict, 지금: "float | None" = None) -> bool:
    """표({"ftd": {CUSIP: [티커, 설명]}, "miss": {CUSIP: 못 찾은 때}, "seen": {반달: 훑은 때}})에 없는 CUSIP 을
    결제 불이행 자료에서 찾는다. 바뀌었으면 True.

    결제 불이행 자료는 한 번 올라오면 바뀌지 않는다 — 다 훑은 반달(seen)은 처음 찾는 CUSIP 이 있을 때만 다시 연다.
    못 찾았던 것을 이레마다 다시 찾을 때 열두 달 치(31MB)를 또 받지 않고, 그 뒤에 올라온 반달만 본다."""
    지금 = time.time() if 지금 is None else 지금
    알던것, 못찾은것 = 표.setdefault("ftd", {}), 표.setdefault("miss", {})
    훑은것 = 표.setdefault("seen", {})
    판바뀜 = 표.get("v") != 티커판
    if 판바뀜:
        못찾은것.clear()        # 뒤지는 범위를 넓혔다 — 못 찾았던 것을 이레 기다리지 않고 바로 다시 찾는다
        훑은것.clear()
        표["v"] = 티커판
    찾을 = {c for c in cusip들
           if c not in 알던것 and (c not in 못찾은것 or 지금 - float(못찾은것[c] or 0) >= 티커재시도)}
    if not 찾을:
        return 판바뀜
    처음 = {c for c in 찾을 if c not in 못찾은것}
    찾은: dict[str, list[str]] = {}
    본수 = 0
    for ym in ftd_이름들(date.today(), FTD최대 + 6):     # 아직 안 올라온 반달(404)을 건너뛸 몫까지
        남은 = 찾을 - 찾은.keys()
        if 본수 >= FTD최대 or not 남은:
            break
        if ym in 훑은것:
            본수 += 1
            남은 &= 처음                    # 못 찾았던 것은 이 반달에 없었다
            if not 남은:
                continue
        try:
            본문 = _받기(FTD_URL.format(ym=ym))
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                continue                     # 아직 안 올라온 반달
            raise
        if ym not in 훑은것:
            본수 += 1
        찾은.update(ftd_읽기(본문, 남은))
        훑은것[ym] = 지금
    if not 본수:
        return 판바뀜
    알던것.update(찾은)
    for c in 찾을 - 찾은.keys():
        못찾은것[c] = 지금
    for ym in sorted(훑은것)[:-(FTD최대 + 6)]:       # 열두 달보다 오래된 반달 기록은 버린다
        del 훑은것[ym]
    return True


#: 가장 새 반달 몇 개에서 다시 보나 — 거래되는 종목은 거의 반달마다 결제 불이행 자료에 나온다
다시볼반달 = 2
#: 다시 보는 간격 — 그사이 새로 볼 것(방금 상장 목록에서 빠진 종목)이 생기면 하루 뒤에
다시보기간격 = 7 * 86400
다시보기빨리 = 86400


def 티커_다시보기(cusip들: set[str], 표: dict, 미국: dict, 지금: "float | None" = None) -> bool:
    """티커는 아는데 우리 종목 DB 에 없는 CUSIP(인수돼 없어졌거나 티커를 바꿨다)을 가장 새 결제 불이행 자료에서 다시 찾는다.
    나오면 아직 거래되는 것이다 — 티커가 달라졌으면 새것으로 고친다. 안 나오면 표["live"]["off"] 에 적는다(없어졌나).
    바뀌었으면 True. 우리 종목 DB 를 다 못 읽었으면(내장 목록뿐) 보지 않는다"""
    if not 미국["full"]:
        return False
    지금 = time.time() if 지금 is None else 지금
    알던것 = 표.setdefault("ftd", {})
    볼 = {c for c in cusip들 if (원 := (알던것.get(c) or [""])[0]) and 원 not in 미국["syms"] and 원 not in 미국["strip"]}
    전 = 표.get("live") or {}
    지남 = 지금 - float(전.get("at") or 0)
    본것 = set(전.get("on") or ()) | set(전.get("off") or ())
    if not 볼 or 지남 < 다시보기빨리 or (지남 < 다시보기간격 and 볼 <= 본것):
        return False
    찾은: dict[str, list[str]] = {}
    본반달: list[str] = []
    for ym in ftd_이름들(date.today(), 다시볼반달 + 6):
        if len(본반달) >= 다시볼반달:
            break
        try:
            본문 = _받기(FTD_URL.format(ym=ym))
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                continue                     # 아직 안 올라온 반달
            raise
        본반달.append(ym)
        for c, 값 in ftd_읽기(본문, 볼).items():
            찾은.setdefault(c, 값)            # 새 반달의 티커가 이긴다
    if len(본반달) < 다시볼반달:
        return False
    for c, 값 in 찾은.items():
        if 값[0] != 알던것[c][0]:
            알던것[c] = 값
    표["live"] = {"at": 지금, "yms": 본반달, "on": sorted(찾은), "off": {c: 1 for c in sorted(볼 - 찾은.keys())}}
    return True


#: 보통주가 아닌 것(우선주·워런트·유닛·권리·채권) — 13F 의 종류나 결제 불이행 자료의 설명에 적힌 말
_딴증권말 = re.compile(r"\b(?:PFD|PREF|PREFERRED|WTS?|WARRANTS?|UNITS?|RTS?|RIGHTS?|NOTES?|DEBT|DEB|CNV|CONV|CVR)\b|\*W")
#: 티커 꼴로 — 나스닥은 다섯째 글자(W 워런트 · U 유닛 · R 권리 · M~P 우선주 · L·Z 그 밖), 뉴욕은 WS · PR + 글자
_딴증권꼴 = re.compile(r"^(?:[A-Z]{4}[WURPONMLZ]|[A-Z]{1,4}WS[A-Z]?|[A-Z]{1,4}PR[A-Z])$")


def 없어졌나(h: dict, 표: dict, 미국: dict) -> bool:
    """이 줄의 보통주가 이제 거래되지 않나(회사가 인수됐거나 상장이 폐지됐다). 우리 종목 DB(날마다 새로 받는 상장 목록)에
    그 티커도 같은 이름의 회사도 없고, 가장 새 결제 불이행 자료에도 안 나올 때만 — 하나라도 모르면 아니라고 한다"""
    if not 미국["full"] or h["cusip"] not in ((표.get("live") or {}).get("off") or ()):
        return False
    티커, *설명 = (표.get("ftd") or {}).get(h["cusip"]) or [""]
    if not 티커 or 티커 in 미국["syms"] or 티커 in 미국["strip"] or _딴증권꼴.match(티커):
        return False
    if _딴증권말.search(f"{h.get('cls') or ''} {설명[0] if 설명 else ''}".upper()):
        return False
    return not 미국["names"].get(이름열쇠(h.get("name")))


_꼬리말 = frozenset({
    "INC", "INCORPORATED", "CORP", "CORPORATION", "CO", "COMPANY", "COMPANIES", "COS", "LTD", "LIMITED", "PLC", "LP",
    "LLC", "HLDGS", "HLDG", "HOLDINGS", "HOLDING", "GROUP", "GRP", "THE", "NEW", "DEL", "SA", "NV", "AG",
    "SE", "COM", "N", "V", "TR", "TRUST", "ORD", "SHS", "STK"})
_종류말 = re.compile(r"\b(?:CLASS|CL|SERIES|SER)\s+[A-Z]\b|\b(?:COMMON STOCK|COMMON SHARES|ORDINARY SHARES?|"
                    r"AMERICAN DEPOSITARY SHARES?|DEPOSITARY SHARES?|SPONSORED ADR|ADR|ADS|CAP STK)\b.*$")


#: 13F 의 이름 칸이 끝나는 자리 — 긴 이름은 여기서 잘려 마지막 낱말이 반 토막 난다('… HOLDINGS CORPORATIO' · '… GROUP IN')
_이름칸길이 = (28, 30)
#: 반 토막 난 꼬리말 — 한 글자는 스팩의 번호(… CORP I)나 주식 종류(… C)일 수 있어 보지 않는다
_잘린꼬리 = frozenset(w[:n] for w in ("INCORPORATED", "CORPORATION", "COMPANY", "COMPANIES", "LIMITED", "HOLDINGS", "HLDGS",
                                  "GROUP", "TRUST", "PLC", "LTD", "LLC", "NEW") for n in range(2, len(w)))


def _잘린꼬리말(낱말: str, 이름길이: int) -> bool:
    """이름의 마지막 낱말이 칸이 모자라 잘린 꼬리말인가 — 다섯 글자가 넘으면(CORPO … CORPORATIO) 어디서 끝났든 그렇고, 짧으면
    (IN · COR · HOL) 이름이 이름 칸의 길이로 딱 끝났을 때만"""
    return 낱말 in _잘린꼬리 and (len(낱말) >= 5 or 이름길이 in _이름칸길이)


def 이름낱말(이름: str) -> list[str]:
    """회사 이름 → 법인·주식 종류를 가리키는 말을 뺀 낱말들. 'THE REAL BROKERAGE INC' → ['REAL', 'BROKERAGE'] ·
    'EXXONMOBIL HOLDINGS CORPORATIO'(칸이 모자라 잘렸다) → ['EXXONMOBIL']"""
    원 = str(이름 or "").strip().upper()
    s = _종류말.sub(" ", 원.split(" - ")[0])
    s = s.replace("&", " AND ")
    말 = re.sub(r"[^A-Z0-9]+", " ", s).split()
    if len(말) > 1 and _잘린꼬리말(말[-1], len(원)):
        말.pop()
    return [w for w in 말 if w not in _꼬리말]


def 이름열쇠(이름: str) -> str:
    """회사 이름 → 견줄 열쇠. 'Amazon.com, Inc. - Common Stock' 과 'AMAZON COM INC' 가 같아진다"""
    return "".join(이름낱말(이름))


def 이어진이름(ㄱ: str, ㄴ: str) -> bool:
    """한 회사의 앞뒤 이름인가 — 열쇠가 같거나, 짧은 쪽이 긴 쪽의 앞 낱말들일 때('FERGUSON' · 'FERGUSON ENTERPRISES').
    낱말로 견준다 — 글자로 견주면 'BIOTE' 가 'BIO TECHNE' 의 앞부분이라, 서로 다른 두 회사가 이어졌다"""
    짧, 긴 = sorted((이름낱말(ㄱ), 이름낱말(ㄴ)), key=len)
    붙 = "".join(짧)
    return len(붙) >= 4 and (붙 == "".join(긴) or 긴[:len(짧)] == 짧)


def 이어진이름_찾기(이름들: list[str]) -> Callable[[str], set[int]]:
    """이름 여럿 가운데 이어진이름 인 것들의 자리를 바로 찾아 주는 함수를 만든다. 하나하나 견주면 시타델은 신규 7백 ×
    다 판 것 7백 번이라 2초가 걸렸다 — 낱말을 붙인 글과 앞 낱말들로 찾는다"""
    붙인글: dict[str, set[int]] = {}
    낱말들: dict[tuple, set[int]] = {}
    앞낱말들: dict[tuple, set[int]] = {}        # 그 이름보다 짧은 앞부분들
    for i, 이름 in enumerate(이름들):
        말 = tuple(이름낱말(이름))
        붙인글.setdefault("".join(말), set()).add(i)
        낱말들.setdefault(말, set()).add(i)
        for n in range(1, len(말)):
            앞낱말들.setdefault(말[:n], set()).add(i)

    def 찾기(이름: str) -> set[int]:
        말 = tuple(이름낱말(이름))
        붙 = "".join(말)
        답 = 붙인글.get(붙, set()) | 앞낱말들.get(말, set()) if len(붙) >= 4 else set()
        for n in range(1, len(말)):
            if len("".join(말[:n])) >= 4:
                답 |= 낱말들.get(말[:n], set())
        return 답
    return 찾기


def 어울리는이름(ㄱ: str, ㄴ: str) -> bool:
    """티커까지 같은 두 이름이 한 회사인가 — 이어진이름 보다 너그럽다. 열쇠가 같으면 짧아도('BRC') 되고, 첫 낱말(네 글자
    넘는)만 같아도 된다('THE REAL BROKERAGE INC' · 'REAL REMAX GROUP INC')"""
    가, 나 = 이름낱말(ㄱ), 이름낱말(ㄴ)
    if not 가 or not 나:
        return False
    return "".join(가) == "".join(나) or (가[0] == 나[0] and len(가[0]) >= 4) or 이어진이름(ㄱ, ㄴ)


_미국꼴 = re.compile(r"^[A-Z]{1,5}(-[A-Z])?$")
#: 미국 종목 DB 가 이만큼은 돼야 '다 읽었다' 고 본다(내장 목록은 백몇십 개뿐)
미국DB최소 = 1000
_미국표캐시: dict = {}


def _미국표() -> dict:
    """우리 미국 종목 DB → {"syms": {티커: 이름}, "strip": {구분자 뺀 티커: 티커}, "names": {이름열쇠: [티커…]},
    "etf": {ETF 티커}, "full": bool}"""
    try:
        from app.services.listings import ticker_service as ts
        ts.ensure_us_db()       # 서버가 막 떠 아직 안 읽었으면 지금 — 반쪽 목록으로 센 숫자를 보이지 않게
        db = ts.get_us_db() or []
    except Exception:
        db = []
    열쇠 = (id(db), len(db))
    if _미국표캐시.get("key") == 열쇠:
        return _미국표캐시["value"]
    syms: dict[str, str] = {}
    strip: dict[str, str | None] = {}
    names: dict[str, list[str]] = {}
    etf: set[str] = set()
    for r in db:
        s = str(r.get("s") or "").upper()
        if not s or r.get("m") not in ("US", "ETF"):
            continue
        # 이름 없이 티커만 든 목록도 있다(나스닥 파일이 막혀 다른 곳에서 받은 때 — 이름이 'OXY') — 그런 이름은 버린다
        이름 = str(r.get("n") or "").strip()
        syms[s] = "" if 이름.upper() == s else 이름
        k = s.replace("-", "")
        strip[k] = s if k not in strip else (strip[k] if strip[k] == s else None)
        if r.get("m") == "US" and syms[s]:
            names.setdefault(이름열쇠(이름), []).append(s)
        elif r.get("m") == "ETF":
            etf.add(s)
    값 = {"syms": syms, "strip": {k: v for k, v in strip.items() if v}, "names": names, "etf": etf,
         "full": len(syms) >= 미국DB최소}
    _미국표캐시.update(key=열쇠, value=값)
    return 값


def 티커풀기(h: dict, 표: dict, 미국: dict) -> str:
    """보유 줄 → 우리 화면의 티커('' 은 모름). 결제 불이행 자료의 티커는 구분자가 없어(BRKB) DB 로 맞춘다."""
    원 = ((표.get("ftd") or {}).get(h["cusip"]) or [""])[0]
    if 원:
        if 원 in 미국["syms"]:
            return 원
        if 원 in 미국["strip"]:
            return 미국["strip"][원]
        if not 미국["full"] and _미국꼴.match(원):
            return 원
        return ""
    if h.get("put_call") or "PRN" in str(h.get("kind") or ""):
        return ""
    후보 = 미국["names"].get(이름열쇠(h.get("name"))) or []
    if len(후보) > 1:
        # 같은 회사의 여러 종류(버크셔 A·B) — 13F 의 종류(CL A)와 DB 이름의 'Class A' 가 맞는 하나만. DB 이름에 종류가
        # 없으면(나스닥 목록이 둘 다 'Berkshire Hathaway Inc.' 로 줄 때) 기호 끝의 종류 글자로(BRK-A). 예전엔 이때
        # 마켈·페어팩스의 버크셔 A주(결제 불이행이 거의 없는 종목)가 종목 화면으로 이어지지 않았다. 종류를 이름에 적은 곳도
        # 있다(피셔의 'BERKSHIRE HATHAWAY INC CL A')
        m = re.search(r"\bCL(?:ASS)?\s+([A-Z])\b", f"{h.get('cls') or ''} {h.get('name') or ''}".upper())
        if not m:
            return ""
        이름맞음 = [s for s in 후보 if re.search(rf"\bClass {m.group(1)}\b", 미국["syms"].get(s, ""), re.I)]
        후보 = 이름맞음 or [s for s in 후보 if s.endswith("-" + m.group(1))]
    if len(후보) != 1:
        return ""
    # 결제 불이행 자료가 이 티커를 같은 회사의 다른 증권 번호(발행사 여섯 자리가 같은 것)에 적었다 — 이 줄은 그 회사의
    # 워런트·우선주 같은 다른 증권이다(국민연금의 옥시덴탈 워런트를 'OCCIDENTAL PETROLEUM · COM' 으로 적었다)
    if any(c != h["cusip"] and c[:6] == h["cusip"][:6] for c in _ftd역(표, 미국).get(후보[0], ())):
        return ""
    return 후보[0]


_ftd역캐시: dict = {}


def _ftd묶음(표: dict, 미국: dict) -> tuple[dict[str, tuple[str, ...]], dict[str, set[str]]]:
    """결제 불이행 자료를 거꾸로 — ({티커: 그 티커를 적은 CUSIP 들}(우리 DB 꼴의 티커로), {발행사 번호: 보통주의 티커들}).
    발행사 번호는 CUSIP 앞 여섯 자리다. 그쪽에는 상장이 끝난 회사(우리 DB 에 없는 티커)도 넣고 펀드는 뺀다 — 한 신탁이 ETF 를
    수십 개 내니 번호가 같다고 같은 종목이 아니다"""
    ftd = 표.get("ftd") or {}
    열쇠 = (id(ftd), len(ftd), id(미국), _판[0])     # 받기가 표를 그 자리에서 고쳐도(판이 오른다) 다시 짓게
    if _ftd역캐시.get("key") == 열쇠:
        return _ftd역캐시["value"]
    번호들: dict[str, list[str]] = {}
    발행사: dict[str, set[str]] = {}
    for c, 값 in ftd.items():
        원, *설명 = 값 or [""]
        t = 원 if 원 in 미국["syms"] else 미국["strip"].get(원, "")
        if t:
            번호들.setdefault(t, []).append(c)
        글 = (설명[0] if 설명 else "").upper()
        if t:
            보통주 = t not in (미국.get("etf") or ())
        else:
            보통주 = bool(원) and not (_딴증권꼴.match(원) or _딴증권말.search(글) or _펀드꼴.search(글))
        if 보통주:
            발행사.setdefault(c[:6], set()).add(t or 원)
    값 = {t: tuple(cs) for t, cs in 번호들.items()}, 발행사
    _ftd역캐시.update(key=열쇠, value=값)
    return 값


def _ftd역(표: dict, 미국: dict) -> dict[str, tuple[str, ...]]:
    """결제 불이행 자료로 찾은 티커 → 그 티커를 적은 CUSIP 들(우리 DB 꼴의 티커로)"""
    return _ftd묶음(표, 미국)[0]


def 다른종류의_본티커(h: dict, 표: dict, 미국: dict) -> str:
    """종목 화면으로 잇지 못한 줄이 어느 회사의 다른 증권(우선주·워런트·유닛·전환사채)인가 → 그 회사 보통주의 티커(이름만
    빌린다). 모르면 ''.

      · 결제 불이행 자료에 없는 줄: 티커풀기 가 '같은 회사의 다른 증권' 이라 비워 둔 것, 또는 발행사 번호가 같은 보통주가 하나뿐인
        것(13F 의 이름은 'SCHWAB CHARLES' · 'APOLLO GLOBAL MGMT' 처럼 달리 적은 것이 많아 이름만으로는 못 찾는다)
      · 거기 있는데 우리 종목 DB 에 없는 티커: 보통주 티커에 꼬리가 붙은 것(보잉 BAPRA · 코어 사이언티픽 CORZW · 듀크 DUKU).
        예전엔 'Boeing Co' 처럼 영문으로 나왔다"""
    if h.get("put_call") or "PRN" in str(h.get("kind") or ""):
        return ""
    티커 = ((표.get("ftd") or {}).get(h["cusip"]) or [""])[0]
    역, 발행사 = _ftd묶음(표, 미국)
    이름후보 = 미국["names"].get(이름열쇠(h.get("name"))) or []
    같은곳 = sorted(발행사.get(h["cusip"][:6]) or ())
    if not 티커:
        if len(이름후보) == 1 and any(c != h["cusip"] and c[:6] == h["cusip"][:6] for c in 역.get(이름후보[0], ())):
            return 이름후보[0]
        return 같은곳[0] if len(같은곳) == 1 else ""
    for 후보 in (이름후보, 같은곳):
        if len(후보) == 1 and 티커 != 후보[0].replace("-", "") and 티커.startswith(후보[0].replace("-", "")):
            return 후보[0]
    return ""


_이름꼬리 = re.compile(r"\s+(?:-\s+)?(?:Class [A-Z] )?(?:Common Stock|Common Shares|Ordinary Shares|"
                      r"American Depositary Shares).*$", re.I)


#: 13F 이름이 운용사 신탁뿐인 펀드 — 'ISHARES TR' · 'SELECT SECTOR SPDR TR' · 'INVESCO EXCH TRADED FD TR II'.
#  펀드 이름은 결제 불이행 자료의 설명('ISHARES CORE S&P 500 ETF')에 있다. 예전엔 'Ishares Tr' 로만 보였다
_펀드꼴 = re.compile(r"\b(?:TR|TRUST|FD|FDS|FUND|FUNDS|ETF|ETFS|ETP|PORTFOLIO|SER|SERIES)\b(?:\s+[IVX]{1,4})?\s*$")
#: 13F 이름 끝의 법인 표시(델라웨어 법인·이름을 이은 새 회사 따위) — 'ONEOK INC NEW' · 'KKR & CO L P DEL'
_법인꼬리 = frozenset({"DEL", "NEW", "/DE/", "/DE", "/NEW/", "/NEW", "/MD/", "/PA/", "/VA/", "/NY/", "/MN/", "/NJ/"})
#: 첫 글자만 크게 하면 어색한 낱말
_고유표기 = {"ISHARES": "iShares", "SPDR": "SPDR", "ETF": "ETF", "ETFS": "ETFs", "ETN": "ETN", "MSCI": "MSCI",
           "REIT": "REIT", "ADR": "ADR", "USA": "USA", "NASDAQ": "Nasdaq", "VANECK": "VanEck",
           "PROSHARES": "ProShares", "WISDOMTREE": "WisdomTree", "JPMORGAN": "JPMorgan", "BLACKROCK": "BlackRock"}
_흔한말 = frozenset({"INC", "COM", "THE", "CO", "LTD", "PLC", "NEW", "DEL", "AND", "OF", "SA", "NV", "AG", "LP",
                   "LLC", "SE", "TR", "GRP", "HLD", "INTL", "FIN", "ENT"})


def _영문다듬기(이름: str) -> str:
    """대문자 13F 이름을 읽기 좋게 — 'KROGER CO' → 'Kroger Co' · 'CVS HEALTH CORP' → 'CVS Health Corp' ·
    'ONEOK INC NEW' → 'Oneok Inc' · 'ISHARES CORE S&P 500 ETF' → 'iShares Core S&P 500 ETF'.
    세 글자 이하 대문자는 약어(CVS·IBM)로 보고 두고, 숫자나 '&' 가 든 낱말(S&P·AT&T·500)도 그대로 둔다"""
    낱말 = 이름.split()
    if len(낱말) > 1 and _잘린꼬리말(낱말[-1].upper(), len(이름.strip())):
        낱말.pop()
    while len(낱말) > 1 and 낱말[-1].upper() in _법인꼬리:
        낱말.pop()
    out = []
    for w in 낱말:
        큰 = w.upper()
        if 큰 in _고유표기:
            out.append(_고유표기[큰])
        elif "&" in w or any(ch.isdigit() for ch in w) or (len(w) <= 3 and w.isupper() and 큰 not in _흔한말):
            out.append(w)
        else:
            out.append(w.capitalize())
    return " ".join(out)


def _ftd티커(h: dict, 표: "dict | None" = None) -> str:
    """결제 불이행 자료의 티커 — 우리 DB 에 없어 누를 곳이 없을 때 글로만 보인다(인수돼 상장 폐지된 종목 따위)"""
    t = (((store._티커표 if 표 is None else 표).get("ftd") or {}).get(h.get("cusip")) or [""])[0]
    return t if re.fullmatch(r"[A-Z][A-Z0-9]{0,6}", t or "") else ""


def 보일이름(sym: str, h: dict, 미국: dict, 설명: str = "") -> str:
    """한글 이름(별칭 → 네이버 해외주식) → 우리 DB 이름 → 13F 이름. 13F 이름이 운용사 신탁뿐인 펀드('ISHARES TR')는
    결제 불이행 자료의 설명(설명)을 쓴다. sym 은 우리 DB 에 없는 티커(글로만 보이는 것)여도 된다"""
    from app.services.listings.ticker_service.builtin import GONE_COMPANY_MAP, GONE_NAME_MAP
    if sym:
        from app.services.listings.ticker_service import ko_name
        한글 = ko_name(sym)
        if 한글:
            return 한글
        if 미국["syms"].get(sym):
            return _이름꼬리.sub("", 미국["syms"][sym].split(" - ")[0]).strip()
        if sym not in 미국["syms"] and sym in GONE_NAME_MAP:
            return GONE_NAME_MAP[sym]           # 상장이 끝난 회사
    이름 = str(h.get("name") or "").strip()
    if not sym and (한글 := GONE_COMPANY_MAP.get(이름열쇠(이름))):
        return 한글
    if 설명 and (not 이름 or _펀드꼴.search(이름.upper())):
        return _영문다듬기(설명)
    return _영문다듬기(이름) or h.get("cusip", "")
