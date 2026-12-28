"""두 분기 견주기와 주식 분할 — 주식 수가 딱 N배면 더 산 것이 아니라 분할한 것이다."""
from __future__ import annotations

import math
import statistics

from . import store
from .tickers import _ftd티커, 어울리는이름, 이어진이름_찾기, 티커풀기

#: 이만큼 안 바뀐 주식 수는 '유지'(반올림·소수점 주식)
유지폭 = 0.005
#: 액면분할·병합으로 볼 비율 N(병합은 1/N)
분할배수 = (2, 3, 4, 5, 6, 8, 10, 12, 15, 20, 25, 30, 40, 50, 100)
#: 분할을 그대로 넘긴 대가로 볼 폭 — 주식 수가 딱 N배에서 이만큼 안
_분할_주식폭 = 0.03
#: 분할 뒤 그 분기에 한 주 값이 움직였다고 볼 폭(로그로 위아래 같게). 맞는 대가가 둘 넘으면 넓힌다 — 엔비디아
#  10:1(2024-06)은 분할을 빼고도 그 분기에 +37% 올랐다
_분할_값폭 = 0.35
_분할_값폭_여럿 = 0.8
#: 병합(1:N)은 큰 회사엔 드물어 좁게 본다 — 소로스가 아틀라시안을 1/3만 남긴 분기(한 주 값 2.3배)를 1:3 병합으로
#  본 적이 있다(2026-09, SEC 주식 수로 병합 아님을 확인)
_병합_값폭 = 0.15
_병합_값폭_여럿 = 0.35
_배후보 = (1.0, *(float(n) for n in 분할배수), *(1.0 / n for n in 분할배수))
#: 한 주 값이 남들과 딱 N배 다른 대가 — 분할한 뒤에 공시를 내며 앞 분기 주식 수를 이미 나눈 수로 적었다고 볼 폭
_바탕폭 = 0.015
#: SEC 발행 주식 수가 1배·N배라고 볼 폭 — 반년 사이 자사주 매입·새 발행은 대개 이 안이다
_sec폭 = 0.04
#: 한 주 값이 이만큼 넘게 움직인 종목만 SEC 발행 주식 수를 찾아본다 — 2:1 분할로 볼 수 있는 경계가 √2 다
_sec후보 = 1.4
#: 증권 번호가 바뀐 종목의 한 주 값이 이만큼 넘게 움직였는데 까닭(병합 비율)을 모르면, 늘렸는지 줄였는지 모르는 것으로 둔다
_번호바뀜_값폭 = 1.8


_없음 = object()


def _맞는배(x: float, 폭: float) -> "float | None":
    """x 가 1·N·1/N(분할배수) 가운데 하나에서 폭 안이면 그 값"""
    if not x or x <= 0:
        return None
    for r in _배후보:
        if abs(x / r - 1) <= 폭:
            return r
    return None


def _sec로(sec, 값배: float):
    """SEC 발행 주식 수 (배, 13F 두 분기 말을 다 덮었나) → 분할 비율 · None(분할 없음) · _없음(모른다)"""
    try:
        배, 다덮음 = float(sec[0]), bool(sec[1])
    except (TypeError, ValueError, IndexError):
        return _없음
    n = _맞는배(배, _sec폭)
    if n is None:
        return _없음                        # 주식을 많이 새로 냈다(인수·증자) — 대가들로 본다
    if n == 1.0:
        return None if 다덮음 else _없음      # 다 덮지 못했으면 그 뒤에 나눴을 수 있다
    # 나눴다 — 13F 두 분기 말 사이였나는 한 주 값으로 가린다: 분할로 볼 때 덜 움직였으면 그 사이다
    return n if abs(math.log(n * 값배)) < abs(math.log(값배)) else None


#: 야후가 적는 분할 비율 중 믿는 것 — 정수 분할(2:1 … 100:1)·병합과 작은 정수끼리의 비(3:2 · 5:4 · 2:3 …).
#  야후는 회사를 쪼개 내보낸 것(분사)도 분할 칸에 1.243 같은 조정 비율로 적는다(미들비 2026년 3분기) — 그건 가진
#  사람의 주식 수가 바뀐 게 아니다
_야후비율 = sorted({*_배후보, *(p / q for p in range(1, 11) for q in range(1, 11))})


def _야후로(배, 값배: float, 여럿: bool = False):
    """야후가 적은 두 분기 말 사이 액면분할(비율의 곱, 없으면 1) → 분할 비율 · None(분할 없음) · _없음(모른다).
    믿는 비율(_야후비율 의 0.1% 안)이고 한 주 값이 분할 쪽으로 움직였을 때만 분할로 본다. '분할 없음' 은 가진 사람이
    하나일 때만 믿는다 — 여럿이면 그들의 주식 수가 더 센 증거다(티커가 엇갈려 다른 종목을 물었을 수 있다)"""
    try:
        배 = float(배)
    except (TypeError, ValueError):
        return _없음
    if abs(배 - 1) < 1e-6:
        return _없음 if 여럿 else None
    맞음 = next((r for r in _야후비율 if abs(배 / r - 1) <= 0.001), None)
    if 맞음 is None or abs(맞음 - 1) < 1e-9:
        return _없음
    return 맞음 if abs(math.log(맞음 * 값배)) < abs(math.log(값배)) else _없음


def _대가들로(배들: list[float], 바탕증거: list[float], 값배: float) -> "float | None":
    """SEC 가 모를 때 — 주식 수가 N배(±3%)인 대가(+ 바탕이 N배 다른 대가)가 1배(±3%)인 대가보다 많고, 한 주 값이
    거꾸로 N배 언저리로 움직였을 때만 분할로 본다. 주식을 정말 두 배로 산 것(한 주 값이 그대로)과 가른다"""
    그대로 = sum(1 for q in 배들 if abs(q - 1) <= _분할_주식폭)
    고른: list[tuple[int, float]] = []
    for r in _배후보[1:]:
        맞음 = (sum(1 for q in 배들 if abs(q / r - 1) <= _분할_주식폭)
              + sum(1 for b in 바탕증거 if abs(b / r - 1) < 1e-6))
        if 맞음 <= 그대로:
            continue
        if r > 1:
            폭 = _분할_값폭_여럿 if 맞음 >= 2 else _분할_값폭
        else:
            폭 = _병합_값폭_여럿 if 맞음 >= 2 else _병합_값폭
        # 분할 r 이면 지금 한 주 값 ≈ 앞 한 주 값 ÷ r × (1 + 그 분기 수익)
        if abs(math.log(r * 값배)) <= math.log(1 + 폭):
            고른.append((맞음, r))
    if not 고른:
        return None
    고른.sort(reverse=True)
    if len(고른) > 1 and 고른[0][0] == 고른[1][0]:
        return None     # 대가들이 두 비율로 갈린다 — 모른다
    return 고른[0][1]


def 분할정하기(짝들: "list[tuple[float, float, float, float]]", sec=None,
              야후=None) -> "tuple[float | None, list[float]]":
    """한 종목을 앞 분기와 이번 분기에 다 가진 대가들의 (지금 주식 수, 앞 주식 수, 지금 평가액, 앞 평가액) →
    (액면분할 비율(2 → 2:1, 0.1 → 1:10 병합) 또는 None, 대가마다 앞 주식 수에 곱해 지금 주식 수와 견줄 배).

    sec — SEC 가 적은 그 회사 발행 주식 수의 배(13F 앞 분기 말 전 → 지금 분기 말 뒤)와 두 분기 말을 다 덮었나.
    있으면 그것을 믿는다(_sec로). 없으면(여러 종류 주식·ETF·해외 회사는 한 값으로 적지 않는다) 야후가 적은 분할
    (야후 — 그 사이 분할 비율의 곱, _야후로), 그것도 없으면 대가들로(_대가들로).
    한 주 값(평가액 ÷ 주식 수)은 그 분기 말 값이라 누구에게나 같다 — 한 사람만 보면 그 사람이 그 분기에 사고판
    종목은 분할을 놓치고(달리오 암페놀 2:1 → '축소 -60%', 실은 -80%), 우연히 1/3만 남긴 종목을 병합으로 본다
    (소로스 아틀라시안). 예전엔 분할이 '추가 +900%' 로 보였다."""
    쓸것 = [i for i, x in enumerate(짝들) if min(x) > 0]
    if not 쓸것:
        return None, [1.0] * len(짝들)
    지금값 = statistics.median(짝들[i][2] / 짝들[i][0] for i in 쓸것)
    앞값 = statistics.median(짝들[i][3] / 짝들[i][1] for i in 쓸것)
    # 바탕 — 분할한 뒤에 공시를 내며 앞 분기 주식 수를 이미 나눈 수로 적은 대가가 있다(아크의 크라우드스트라이크
    # 2026-06 분: 한 주 값이 남들의 딱 1/4). 한 주 값이 남들과 딱 N배 다르면 그만큼 맞추고 분할의 증거로 센다
    바탕: dict[int, tuple[float, float]] = {}
    for i in 쓸것:
        s, ps, v, pv = 짝들[i]
        바탕[i] = (_맞는배(앞값 / (pv / ps), _바탕폭) or 1.0, _맞는배(지금값 / (v / s), _바탕폭) or 1.0)
    r = _sec로(sec, 지금값 / 앞값) if sec else _없음
    if r is _없음 and 야후 is not None:
        r = _야후로(야후, 지금값 / 앞값, 여럿=len(쓸것) >= 2)
    if r is _없음:
        r = _대가들로([짝들[i][0] / 짝들[i][1] * 바탕[i][0] / 바탕[i][1] for i in 쓸것],
                    [바탕[i][0] for i in 쓸것 if 바탕[i][0] != 1.0]
                    + [1.0 / 바탕[i][1] for i in 쓸것 if 바탕[i][1] != 1.0], 지금값 / 앞값)
    배수 = [r or 1.0] * len(짝들)
    for i in 쓸것:
        배수[i] = (r or 1.0) * 바탕[i][1] / 바탕[i][0]
    return r, 배수


def _변화(지금주식: float, 앞주식: float, 배: float = 1.0) -> tuple[str, float]:
    """(change, change_pct) — 분할이면 앞 분기 주식 수에 그 배를 곱해 견준다"""
    앞 = 앞주식 * (배 or 1.0)
    d = (지금주식 - 앞) / 앞
    return ("same" if abs(d) < 유지폭 else ("add" if d > 0 else "reduce")), round(d * 100, 2)


def 견주기(지금: dict[str, dict], 전: "dict[str, dict] | None",
         최대: "int | None" = None) -> tuple[list[dict], list[dict]]:
    """이번 분기와 앞 분기 → (보유 종목들(평가액 큰 것부터, 비중·변화 포함), 다 판 종목들)

    change: new(새로 삼) · add(늘림) · reduce(줄임) · same(그대로) · None(앞 분기를 모름).
    분할·병합한 종목은 앞 분기 주식 수를 그 비율로 맞춰 견주고 split 에 비율을 적는다.
    최대를 주면 두 분기 가운데 한 번이라도 평가액이 큰 최대 개 안에 든 종목만 돌려준다 — 비중과 변화는 공시 전부로 센 것
    그대로다. 이번 분기에 큰 것만 남기면 크게 줄인 종목이 '축소' 도 '매도' 도 아닌 채 사라져, 산 것만 많아 보인다"""
    합 = sum(h["value"] for h in 지금.values()) or 0.0
    보유 = []
    for c, h in 지금.items():
        p = 전.get(c) if 전 is not None else None
        줄 = {**h, "weight": (h["value"] / 합 * 100) if 합 > 0 else 0.0,
              "prev_shares": p["shares"] if p else None, "prev_value": p["value"] if p else None,
              "change": None, "change_pct": None}
        if 전 is not None:
            if not p or p["shares"] <= 0:
                줄["change"] = "new"
            else:
                # 이 사람만 보고 정한다 — 대가들을 다 받은 뒤 분할맞추기 가 같은 종목을 가진 사람들·SEC 발행 주식
                # 수와 함께 다시 본다
                분할, 배수 = 분할정하기([(h["shares"], p["shares"], h["value"], p["value"])])
                줄["change"], 줄["change_pct"] = _변화(h["shares"], p["shares"], 배수[0])
                if 분할:
                    줄["split"] = 분할
        보유.append(줄)
    보유.sort(key=lambda x: -x["value"])
    판것 = []
    if 전 is not None:
        앞합 = sum(h["value"] for h in 전.values()) or 0.0
        for c, p in 전.items():
            if c not in 지금:
                판것.append({**p, "prev_weight": (p["value"] / 앞합 * 100) if 앞합 > 0 else 0.0})
        판것.sort(key=lambda x: -x["value"])
        _번호바뀜_잇기(보유, 판것)
    if 최대:
        앞큰 = {h["cusip"] for h in 큰것부터(전 or {})[:최대]}
        보유 = [h for i, h in enumerate(보유) if i < 최대 or h["cusip"] in 앞큰 or h.get("from_cusip") in 앞큰]
        판것 = [p for p in 판것 if p["cusip"] in 앞큰]
    return 보유, 판것


def 큰것부터(주식: dict[str, dict]) -> list[dict]:
    """한 분기에 가진 종목을 평가액 큰 것부터"""
    return sorted(주식.values(), key=lambda h: -h["value"])


def _번호바뀜_잇기(보유: list[dict], 판것: list[dict]) -> None:
    """같은 회사가 증권 번호(CUSIP)를 바꾼 것을 잇는다 — 본사를 옮기거나 회사를 다시 세우면 번호가 바뀐다.
    앞 분기엔 옛 번호, 이번 분기엔 새 번호로 적혀 '다 판 것' 과 '신규' 로 갈렸다(트라이언의 퍼거슨: 'Ferguson Plc'
    매도 6.1% · 'Ferguson Enterprises' 신규 7.3% — 실은 21% 줄였다). 이름이 이어지는(이어진이름) 신규·다 판 것이 서로
    하나씩만 맞고, 발행사 번호(앞 여섯 자리)가 다를 때만 — 같으면 같은 회사의 다른 종류(구글 A주를 다 팔고 C주를 산 것)다.
    주식 수가 다섯 배 넘게 다르면 잇지 않는다. 티커를 안 뒤에 번호_다시잇기 가 마저 본다"""
    새것 = [h for h in 보유 if h.get("change") == "new"]
    if not 새것 or not 판것:
        return
    찾기 = 이어진이름_찾기([n.get("name") for n in 새것])
    짝: dict[int, list[dict]] = {}
    for p in 판것:
        맞는 = [i for i in 찾기(p.get("name")) if 새것[i]["cusip"][:6] != p["cusip"][:6]]
        if len(맞는) == 1:
            짝.setdefault(맞는[0], []).append(p)
    for i, 옛것 in 짝.items():
        if len(옛것) != 1:
            continue
        n, p = 새것[i], 옛것[0]
        if not (p["shares"] > 0 and 0.2 <= n["shares"] / p["shares"] <= 5):
            continue
        n.update(_이은칸(n, p))
        판것.remove(p)


def _이은칸(n: dict, p: dict) -> dict:
    """신규 줄 n 을 다 판 줄 p 에서 이어진 것으로 고칠 칸들 — from_cusip·from_name 에 옛 번호·이름"""
    변화, 퍼센트 = _변화(n["shares"], p["shares"])
    return {"change": 변화, "change_pct": 퍼센트, "prev_shares": p["shares"], "prev_value": p["value"],
            "from_cusip": p["cusip"], "from_name": p.get("name")}


def 번호_다시잇기(d: dict[str, dict], 표: dict, 미국: dict) -> tuple[set[str], bool]:
    """티커를 안 뒤에 번호가 바뀐 종목을 다시 본다 → (바뀐 대가 id 들, 티커 표를 고쳤나).

      · 티커가 같은 신규·다 판 것이 하나씩이고 이름이 어울리면 잇는다. 주식을 병합하면 번호가 바뀌고 주식 수도 몇 분의 일이
        된다 — 이름과 주식 수로만 보면 놓친다(코헨의 마르케타 · 달리오의 뉴 포트리스). 티커가 같으니 주식 수는 안 가린다.
        이름은 같은 번호에 다른 대가들이 적은 것까지 본다 — 한 곳이 이름을 이상하게 적었다고 모두의 티커를 지우지 않게
      · 이름으로 이었는데 두 번호의 티커가 다르고 옛 티커도 아직 상장돼 있으면 서로 다른 회사다 — 도로 가른다
      · 티커가 같은데 이름이 딴 회사면(합치기로 한 두 회사 — 결제 불이행 자료가 합친 뒤의 티커를 적는다) 상장 목록의 이름과
        안 맞는 쪽의 티커를 지운다. 남의 이름으로 보이지 않고 13F 의 이름으로 보인다"""
    바뀐: set[str] = set()
    표고침 = False
    적힌이름: dict[str, set[str]] = {}         # 번호 → 대가들이 적은 이름들

    def 티커(h: dict) -> str:
        return 티커풀기(h, 표, 미국) or _ftd티커(h, 표)

    def 그회사인가(h: dict, 본이름: str) -> bool:
        if not 적힌이름:
            for v in d.values():
                for x in (*((v or {}).get("holdings") or ()), *((v or {}).get("sold") or ())):
                    적힌이름.setdefault(x["cusip"], set()).add(str(x.get("name") or ""))
        return any(어울리는이름(이름, 본이름) for 이름 in 적힌이름.get(h["cusip"], ()))

    for gid, v in d.items():
        if not v or not v.get("prev_period"):
            continue
        보유, 판것 = list(v.get("holdings") or []), list(v.get("sold") or [])
        손댐 = False
        for i, h in enumerate(보유):
            if not h.get("from_cusip"):
                continue
            옛 = {"cusip": h["from_cusip"], "name": h.get("from_name"), "cls": ""}
            옛티커, 새티커 = 티커풀기(옛, 표, 미국), 티커(h)
            if 옛티커 and 새티커 and 옛티커 != 새티커 and 옛티커 in 미국["syms"]:
                표고침 = bool((표.get("alias") or {}).pop(h["cusip"], None)) or 표고침
                보유[i] = {**{k: x for k, x in h.items() if k not in ("from_cusip", "from_name", "split")},
                          "change": "new", "change_pct": None, "prev_shares": None, "prev_value": None}
                판것.append({**옛, "value": h.get("prev_value"), "shares": h.get("prev_shares"),
                            "prev_weight": round((h.get("prev_value") or 0) / v["prev_total"] * 100, 4)
                            if v.get("prev_total") else 0.0})
                판것.sort(key=lambda x: -(x["value"] or 0))
                손댐 = True
        새것: dict[str, list[int]] = {}
        for i, h in enumerate(보유):
            if h.get("change") == "new" and (t := 티커(h)):
                새것.setdefault(t, []).append(i)
        판줄: dict[str, list[dict]] = {}
        for p in 판것:
            if (t := 티커(p)) in 새것:
                판줄.setdefault(t, []).append(p)
        for t, 옛것 in 판줄.items():
            if len(옛것) != 1 or len(새것[t]) != 1:
                continue
            i, p = 새것[t][0], 옛것[0]
            n = 보유[i]
            if n["cusip"] == p["cusip"] or not (p.get("shares") or 0) > 0:
                continue
            본이름 = 미국["syms"].get(t)
            딴것 = [x for x in (n, p) if not 그회사인가(x, 본이름)] if 본이름 else []
            if 어울리는이름(n.get("name"), p.get("name")) or (본이름 and not 딴것):
                보유[i] = {**n, **_이은칸(n, p)}
                판것.remove(p)
                손댐 = True
            elif 본이름:
                if len(딴것) == 1 and (적힌 := (표.get("ftd") or {}).get(딴것[0]["cusip"])):
                    표["ftd"][딴것[0]["cusip"]] = ["", *적힌[1:]]
                    표고침 = True
        if 손댐:
            d[gid] = {**v, "holdings": 보유, "sold": 판것}
            바뀐.add(gid)
    return 바뀐, 표고침


def _비율모름(짝들: "list[tuple[float, float, float, float]]", sec, 야후) -> bool:
    """한 주 값이 크게 움직였는데 SEC·야후가 다 모른다 — 번호가 바뀐 종목이면 병합했을 수 있다(_번호바뀜_값폭)"""
    쓸것 = [x for x in 짝들 if min(x) > 0]
    if not 쓸것:
        return False
    값배 = statistics.median(v / s for s, _, v, _ in 쓸것) / statistics.median(pv / ps for _, ps, _, pv in 쓸것)
    if 1 / _번호바뀜_값폭 < 값배 < _번호바뀜_값폭:
        return False
    return ((not sec or _sec로(sec, 값배) is _없음)
            and (야후 is None or _야후로(야후, 값배, 여럿=len(쓸것) >= 2) is _없음))


def 분할맞추기(d: dict[str, dict], 증거: "dict | None" = None, 야후: "dict | None" = None) -> set[str]:
    """분할·병합을 다시 정한다 — 같은 두 분기에 같은 종목(CUSIP)을 가진 대가들을 함께, SEC 발행 주식 수(증거:
    {"cusip|앞 분기|이번 분기": [배, 다덮음]}, 없으면 받아 둔 것)와 함께 본다(분할정하기).
    바뀐 대가는 줄을 새로 만들어 통째로 갈아 끼운다 — 화면을 짓는 쪽이 반쯤 고친 줄을 읽지 않게.
    야후: {"cusip|앞|지금": 그 사이 분할 비율의 곱} — SEC 가 모를 때 쓴다(없으면 받아 둔 것).
    증권 번호가 바뀐 줄(from_cusip)은 옛 번호까지 같은 것끼리만 묶는다 — 병합하며 번호가 바뀐 것은 여기서 비율을 찾는다.
    비율을 끝내 모르는데 한 주 값이 크게 움직였으면(_번호바뀜_값폭) 늘렸는지 줄였는지 모르는 것(change None)으로 둔다.
    바뀐 대가 id 들을 돌려준다."""
    if 증거 is None:
        증거 = store._분할증거.get("sec") or {}
    if 야후 is None:
        야후 = store._분할증거.get("yahoo") or {}
    무리: dict[tuple, list[tuple[str, int]]] = {}
    for gid, v in d.items():
        if not v or not v.get("prev_period"):
            continue
        for i, h in enumerate(v.get("holdings") or []):
            if h.get("prev_value") is not None and (h.get("prev_shares") or 0) > 0:
                무리.setdefault((h["cusip"], h.get("from_cusip"), v["prev_period"], v["period"]), []).append((gid, i))
    고칠: dict[str, dict[int, dict]] = {}
    for (c, 옛번호, 앞, 지금), 자리들 in 무리.items():
        줄들 = [d[gid]["holdings"][i] for gid, i in 자리들]
        짝들 = [(h["shares"], h["prev_shares"], h["value"], h["prev_value"]) for h in 줄들]
        sec, 야 = 증거.get(f"{c}|{앞}|{지금}"), 야후.get(f"{c}|{앞}|{지금}")
        r, 배수 = 분할정하기(짝들, sec, 야)
        모름 = bool(옛번호) and r is None and _비율모름(짝들, sec, 야)
        분할 = round(r, 4) if r else None
        for (gid, i), h, 배 in zip(자리들, 줄들, 배수):
            변화, 퍼센트 = (None, None) if 모름 else _변화(h["shares"], h["prev_shares"], 배)
            if (h.get("change"), h.get("change_pct"), h.get("split")) == (변화, 퍼센트, 분할):
                continue
            새 = {k: x for k, x in h.items() if k != "split"}
            새.update(change=변화, change_pct=퍼센트)
            if 분할:
                새["split"] = 분할
            고칠.setdefault(gid, {})[i] = 새
    for gid, 새줄 in 고칠.items():
        v = d[gid]
        d[gid] = {**v, "holdings": [새줄.get(i, h) for i, h in enumerate(v["holdings"])]}
    return set(고칠)
