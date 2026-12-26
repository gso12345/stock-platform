"""회사마다 대가들이 무엇을 했나 — 여럿이 고른 종목 목록들과, 종목 화면의 '투자 대가 보유', 내 종목을 가진 대가.

한 회사는 하나로, 한 사람은 한 번만 센다. 구글은 GOOGL·GOOG 두 종류라 한쪽을 줄이면서 다른 쪽을 늘린 사람이 있다 —
종류마다 세면 그 사람이 산 쪽에도 판 쪽에도 들어간다. 그래서 사람마다 종류를 합쳐 한 방향만 정한다(_한방향).

  held    많이 담은      — 가진 사람 수
  bought  순매수         — 신규·추가한 사람 수 − 축소·매도한 사람 수
  sold    순매도         — 그 거꾸로
  added   신규·추가      — 신규·추가한 사람 수(판 사람은 빼지 않는다)
  cut     축소·매도      — 축소·매도한 사람 수(산 사람은 빼지 않는다)
  fresh   새로 크게 산   — 새로 사서 바로 큰 비중을 실은 것(한 사람이라도)

목록과 종목 화면이 같은 셈(_맺기)을 쓴다 — 예전엔 같은 구글이 목록에선 15명, 종목 화면에선 GOOGL 13명·GOOG 12명이었다."""
from __future__ import annotations

import re
import statistics

from . import store
from .people import 대가들
from .refresh import 자료, 흐름_다있나, 흐름분기수
from .rows import _메타, _붙이기, _화면판, 기준분기
from .splits import 유지폭
from .store import _화면캐시, _흐름
from .tickers import _ftd역, _미국표

#: 목록마다 보내는 종목 수 — 화면은 열 개를 먼저 보이고 '더 보기' 를 누르면 스무 개를 보인다
보낼수 = 20
#: 이만큼은 겹쳐야 '여럿이 고른' 것으로 친다(순매수·순매도는 뺀 뒤의 사람 수로)
여럿 = 2
#: 새로 사서 이만큼(%) 넘게 실었으면 '새로 크게 산' 것 — 한 분기에 신규가 천 줄 넘는데 1% 를 넘는 것은 서른 줄쯤이다
크게 = 1.0
#: 내 종목을 한 번에 물을 수 있는 수
종목최대 = 200


def _회사열쇠(줄: dict, 미국: dict) -> str:
    """같은 회사로 묶는 열쇠 — 발행사 번호(CUSIP 앞 여섯 자리)와 보일 이름이 같으면 한 회사(구글 GOOGL·GOOG).
    ETF 는 운용사(아이셰어즈) 하나가 같은 발행사 번호로 여러 펀드를 내서 티커로만 가른다"""
    sym = 줄.get("symbol")
    if sym and sym not in 미국["etf"] and 미국["full"]:
        return f"i:{줄['cusip'][:6]}:{줄.get('display') or ''}"
    return sym or "cusip:" + 줄["cusip"]


def _옛몫(h: dict, 값배: float) -> float:
    """앞 분기에 가졌던 주식을 지금 값으로 친 것(달러)"""
    if h.get("change") == "new":
        return 0.0
    퍼센트 = h.get("change_pct")
    if 퍼센트 is not None and 퍼센트 > -99.9:
        return h["value"] / (1 + 퍼센트 / 100)
    return (h.get("prev_value") or h["value"]) * 값배


def _값배(줄들: list[dict]) -> float:
    """그 분기에 한 주 값이 움직인 배(분할은 맞춰서). 다 판 줄에는 앞 분기 평가액만 있어, 지금 값으로 옮길 때 곱한다"""
    배들 = [_옛몫(h, 1.0) / h["prev_value"] for h in 줄들
           if h.get("prev_value") and (h.get("change_pct") or 0) > -99.9 and h.get("change") in ("add", "reduce", "same")]
    return statistics.median(배들) if 배들 else 1.0


def _한방향(보유: list[tuple], 판것: list[tuple], 값배: float = 1.0) -> "tuple[str | None, float | None]":
    """한 사람이 한 회사를 이번 분기에 → (new·add·same·reduce·sold, 주식이 몇 % 늘고 줄었나). 모르면 (None, None).
    보유·판것은 (저장한 줄, 티커) 들. 종류가 여럿이면 앞 분기에 가졌던 것을 모두 지금 값으로 쳐서 견준다 — 한쪽을 팔아
    다른 쪽을 그만큼 산 것은 '그대로' 다"""
    if not 보유:
        return "sold", None
    if len(보유) == 1 and not 판것:
        return 보유[0][0].get("change"), 보유[0][0].get("change_pct")
    if any(h.get("change") is None for h, _ in 보유):
        return None, None
    새티커 = {s for h, s in 보유 if s and h["change"] == "new"}
    if any(s in 새티커 for _, s in 판것):
        return None, None               # 같은 종목이 증권 번호만 바뀌었다(주식 병합 따위) — 샀는지 팔았는지 모른다
    옛 = sum(_옛몫(h, 값배) for h, _ in 보유) + sum((h.get("value") or 0) for h, _ in 판것) * 값배
    if 옛 <= 0:
        return "new", None
    몫 = sum(h["value"] for h, _ in 보유) / 옛 - 1
    return ("same" if abs(몫) < 유지폭 else "add" if 몫 > 0 else "reduce"), round(몫 * 100, 2)


def _모으기(d: dict[str, dict], 미국: dict) -> tuple[dict[str, list[tuple]], dict[str, str]]:
    """대가들의 보유·다 판 종목을 회사마다 모은다 → ({열쇠: 줄들}, {티커: 열쇠}).
    줄은 (대가 id, 0 보유·1 다 팖, 저장한 줄, 티커, 시장, 보일 이름, 없어진 종목인가) — 회사가 수천 개라 모으기만 하고, 셈은
    볼 때 한다(_맺기)"""
    모은: dict[str, list[tuple]] = {}
    티커: dict[str, str] = {}
    for 대가 in 대가들:
        v = d.get(대가["id"])
        if not v:
            continue
        for 번, 칸 in enumerate(("holdings", "sold")):
            for h in v.get(칸) or ():
                줄 = _붙이기(h, 미국)
                sym = 줄["symbol"]
                # 티커가 같으면 발행사 번호가 달라도 한 회사다(본사를 옮겨 번호가 바뀌었다)
                열쇠 = 티커.get(sym)
                if 열쇠 is None:
                    열쇠 = _회사열쇠(줄, 미국)
                    if sym:
                        티커[sym] = 열쇠
                칸들 = 모은.get(열쇠)
                if 칸들 is None:
                    칸들 = 모은[열쇠] = []
                칸들.append((대가["id"], 번, h, sym, 줄["market"], 줄["display"], 줄.get("gone", False)))
    return 모은, 티커


def _맺기(줄들: list[tuple]) -> dict:
    """한 회사의 줄들 → {"symbol", "market", "display", "symbols": 종류들, "people": {대가 id: 그 사람의 값}}.
    대표 종류는 가진 사람이 가장 많은 것(구글이면 GOOGL)"""
    종류: dict[str, list] = {}          # 티커(없으면 증권 번호) → [보유 수, 매도 수, 평가액, 티커, 시장, 이름, 없어졌나]
    모은: dict[str, tuple[list, list]] = {}
    for gid, 번, h, sym, 시장, 이름, 없어짐 in 줄들:
        t = 종류.setdefault(sym or h["cusip"], [0, 0, 0.0, sym, 시장, 이름, 없어짐])
        t[번] += 1
        t[2] += h.get("value") or 0
        모은.setdefault(gid, ([], []))[번].append((h, sym))
    사람 = {}
    for gid, (보유, 판것) in 모은.items():
        값배 = _값배([h for _, 번, h, *_ in 줄들 if not 번]) if 보유 and 판것 else 1.0
        변화, 퍼센트 = _한방향(보유, 판것, 값배)
        것들 = 보유 or 판것
        사람[gid] = {"change": 변화, "change_pct": 퍼센트,
                   "weight": round(sum((h.get("weight" if 보유 else "prev_weight") or 0.0) for h, _ in 것들), 4),
                   "value": sum((h.get("value") or 0) for h, _ in 것들),
                   "split": 보유[0][0].get("split") if len(보유) == 1 else None}
    종류들 = sorted(종류.values(), key=lambda t: (-t[0], -t[1], -t[2]))
    _, _, _, 티커, 시장, 이름, 없어짐 = 종류들[0]
    return {"symbol": 티커, "market": 시장, "display": 이름, "gone": 없어짐,
            "symbols": [t[3] for t in 종류들 if t[3]], "people": 사람}


def _색인() -> tuple[dict[str, list[tuple]], dict[str, str]]:
    """_모으기 — 자료가 그대로면 모아 둔 것(목록과 종목 화면이 함께 쓴다)"""
    d, 미국 = 자료(), _미국표()
    열쇠 = _화면판(미국, 기준분기())
    if _화면캐시.get("companies", (None,))[0] != 열쇠:
        _화면캐시["companies"] = (열쇠, _모으기(d, 미국))
    return _화면캐시["companies"][1]


def _인원(회사: dict, 멈춘: set[str]) -> dict:
    """이번 분기에 무엇을 했나로 나눈 대가 id 들과 순매수 인원. 공시를 멈춘 사람(멈춘)은 '이번 분기' 가 아니라 뺀다"""
    한일: dict[str, list[str]] = {k: [] for k in ("new", "add", "same", "reduce", "sold")}
    for gid, p in 회사["people"].items():
        if gid not in 멈춘 and p["change"] in 한일:
            한일[p["change"]].append(gid)
    return {"moves": 한일,
            "net": len(한일["new"]) + len(한일["add"]) - len(한일["reduce"]) - len(한일["sold"])}


def _회사줄(회사: dict, 누구: list[str], 보유자: list[str], 인원: dict) -> dict:
    """목록 한 줄 — count·who 는 그 목록이 세는 사람(담은 · 신규·추가한 · 축소·매도한), holders 는 지금 가진 사람 수"""
    out = {"symbol": 회사["symbol"], "market": 회사["market"], "display": 회사["display"],
           "count": len(누구), "who": 누구,
           "weight_sum": round(sum(회사["people"][gid]["weight"] for gid in 누구), 2),
           "holders": len(보유자), **인원}
    if 회사["gone"]:
        out["gone"] = True
    return out


def _한사람도되나(줄들: list[tuple], 멈춘: set[str]) -> bool:
    """한 줄뿐인 회사인데 '새로 크게 산' 것일 수 있나"""
    gid, 번, h, *_ = 줄들[0]
    return not 번 and h.get("change") == "new" and (h.get("weight") or 0) >= 크게 and gid not in 멈춘


def _고르기(모은: dict[str, list[tuple]], 멈춘: set[str], 미국: dict) -> dict:
    """목록마다 보낼수 개씩(목록의 뜻은 이 파일 맨 위)"""
    표: dict[str, list[dict]] = {k: [] for k in ("held", "bought", "sold", "added", "cut", "fresh")}
    for 줄들 in 모은.values():
        # 한 줄뿐이면 한 사람이다 — 절반이 넘는 회사가 여기서 끝난다
        if len(줄들) < 여럿 and not _한사람도되나(줄들, 멈춘):
            continue
        회사 = _맺기(줄들)
        사람 = {gid: p for gid, p in 회사["people"].items() if gid not in 멈춘}
        인원 = _인원(회사, 멈춘)
        보유자 = [gid for gid, p in 사람.items() if p["change"] != "sold"]

        def 줄(누구: list[str]) -> dict:
            return _회사줄(회사, 누구, 보유자, 인원)
        새로 = sorted((gid for gid, p in 사람.items() if p["change"] == "new" and p["weight"] >= 크게),
                     key=lambda gid: -사람[gid]["weight"])
        if 새로:
            표["fresh"].append({**줄(새로), "weight": round(사람[새로[0]]["weight"], 2)})
        if len(사람) < 여럿:
            continue
        if len(보유자) >= 여럿:
            표["held"].append(줄(보유자))
        산 = [gid for gid, p in 사람.items() if p["change"] in ("new", "add")]
        판 = [gid for gid, p in 사람.items() if p["change"] in ("reduce", "sold")]
        if len(산) >= 여럿:
            표["added"].append(줄(산))
        if 인원["net"] >= 여럿:
            표["bought"].append(줄(산))
        # 아무도 안 가졌고 우리 종목 DB 에도 없으면 상장 폐지된 것이다(회사가 인수돼 주식이 없어졌다 — 일렉트로닉 아츠).
        # 판 것이 아니라 뺀다
        if not (보유자 or 회사["market"] or not 미국["full"]):
            continue
        if len(판) >= 여럿:
            표["cut"].append(줄(판))
        if 인원["net"] <= -여럿:
            표["sold"].append(줄(판))
    # 사람 수(순매수·순매도는 뺀 수)가 같으면 산(판) 사람이 많은 것, 그것도 같으면 그 사람들이 담은 비중이 큰 것부터
    차례 = {"bought": lambda x: (-x["net"], -x["count"], -x["weight_sum"]),
          "sold": lambda x: (x["net"], -x["count"], -x["weight_sum"]),
          "fresh": lambda x: (-x["weight"], -x["count"])}
    for k, 줄들 in 표.items():
        줄들.sort(key=차례.get(k) or (lambda x: (-x["count"], -x["weight_sum"])))
    return {k: 줄들[:보낼수] for k, 줄들 in 표.items()}


def _멈춘(d: dict[str, dict], 기준: str) -> set[str]:
    return {gid for gid, v in d.items() if v["period"] < 기준}


def _모두의선택(d: dict[str, dict], 기준: str, 미국: dict) -> dict:
    return _고르기(_모으기(d, 미국)[0], _멈춘(d, 기준), 미국)


#: 종목 기호 꼴 — 프론트(utils/stockPath)·서버(routes/stocks/_common 의 _SYMBOL_PATTERN)와 같다
_종목꼴 = re.compile(r"^[A-Z0-9][A-Z0-9.\-]{0,19}$")


def _기호(글: str, 티커: dict[str, str]) -> str:
    """주소나 화면이 보낸 종목 기호 → 색인의 기호. 기호 꼴이 아니면 ''. 'BRK.B' 여도 우리 DB 의 'BRK-B' 로 — 예전엔 점
    꼴이면 아무도 안 가진 것으로 나왔다"""
    sym = str(글 or "").strip().upper()
    if not _종목꼴.match(sym):
        return ""
    return sym if sym in 티커 else sym.replace(".", "-")


def _증권번호들(줄들: list[tuple], 회사: dict) -> set[str]:
    """이 회사를 적었던 증권 번호들 — 지금 줄의 번호, 바뀌기 전 번호(from_cusip · 적어 둔 alias), 같은 티커를 적은 번호"""
    별명 = store._티커표.get("alias") or {}
    역 = _ftd역(store._티커표, _미국표())
    번호 = {c for _, _, h, *_ in 줄들 for c in (h["cusip"], h.get("from_cusip")) if c}
    번호 |= {c for s in 회사["symbols"] for c in 역.get(s, ())}
    할일 = list(번호)
    while 할일:
        옛 = 별명.get(할일.pop())
        if 옛 and 옛 not in 번호:
            번호.add(옛)
            할일.append(옛)
    return 번호


def _인원추이(줄들: list[tuple], 회사: dict, 기준: str) -> "dict | None":
    """분기마다 이 회사를 가졌던 대가 수 → {"periods", "counts"}(오래된 분기부터, 많아야 흐름분기수 개). 처음 가진 사람이
    나온 분기부터 — 그 앞은 상장 전이거나 번호를 모르는 때다. 누군가의 자료가 덜 온 분기(못 받았거나 나머지 종목의 번호를
    아직 모른다)는 적게 세게 되니 그 뒤 분기부터 보인다. 두 분기가 안 되면 None"""
    번호 = _증권번호들(줄들, 회사)
    수: dict[str, int] = {}
    덜온 = ""
    for f in list(_흐름.values()):
        덜온 = max(덜온, *f.get("holes") or (), "")
        for p, x in (f.get("periods") or {}).items():
            if p > 기준:                # 아직 몇 명만 낸 분기
                continue
            if not 흐름_다있나(x):
                덜온 = max(덜온, p)
            w, 나머지 = x.get("w") or {}, x.get("more") or ""
            수[p] = 수.get(p, 0) + any(c in w or c in 나머지 for c in 번호)
    ps = [p for p in sorted(수) if p > 덜온][-흐름분기수:]
    while ps and not 수[ps[0]]:
        ps.pop(0)
    return {"periods": ps, "counts": [수[p] for p in ps]} if len(ps) >= 2 else None


def 종목들의_대가(기호들: list[str]) -> dict:
    """여러 종목(내가 가졌거나 관심종목에 담은 것)마다 — '많이 담은' 과 같은 꼴의 줄에 물은 기호(asked)를 달아서. 지금 가졌거나
    이번 분기에 판 대가가 있는 종목만, 가진 사람이 많은 순으로"""
    d, 기준 = 자료(), 기준분기()
    모은, 티커 = _색인()
    멈춘 = _멈춘(d, 기준)
    물은: dict[str, list[str]] = {}
    for 글 in 기호들[:종목최대]:
        if (열쇠 := 티커.get(_기호(글, 티커))) and 글 not in 물은.setdefault(열쇠, []):
            물은[열쇠].append(글)
    줄들 = []
    for 열쇠, 기호 in 물은.items():
        회사 = _맺기(모은[열쇠])
        보유자 = [gid for gid, p in 회사["people"].items() if gid not in 멈춘 and p["change"] != "sold"]
        인원 = _인원(회사, 멈춘)
        if 보유자 or 인원["moves"]["sold"]:
            줄들.append({**_회사줄(회사, 보유자, 보유자, 인원), "asked": 기호})
    줄들.sort(key=lambda x: (-x["count"], -x["weight_sum"]))
    return {"rows": 줄들, "basis_period": 기준, "loaded": any(d.get(x["id"]) for x in 대가들)}


def 가진대가(symbol: str) -> "dict | None":
    """종목 상세의 '투자 대가 보유' — 최근 13F 에 이 회사를 담은 대가(비중 큰 순)와 이번 분기에 다 판 대가, 순매수 인원,
    분기마다 가졌던 사람 수(trend). 구글 GOOGL·GOOG 처럼 종류가 여럿이면 합친 값이다(symbols 에 그 종류들). 기호 꼴이
    아니면 None"""
    d, 기준 = 자료(), 기준분기()
    모은, 티커 = _색인()
    sym = _기호(symbol, 티커)
    if not sym:
        return None
    out = {"symbol": sym, "holders": [], "sold": [], "basis_period": 기준,
           "loaded": any(d.get(x["id"]) for x in 대가들)}
    줄들 = 모은.get(티커.get(sym, ""))
    if not 줄들:
        return out
    회사 = _맺기(줄들)
    멈춘 = _멈춘(d, 기준)
    for 대가 in 대가들:
        p, v = 회사["people"].get(대가["id"]), d.get(대가["id"])
        if not p or not v:
            continue
        공통 = {**_메타(대가), "period": v["period"], "stale": 대가["id"] in 멈춘, "value": p["value"]}
        if p["change"] == "sold":
            out["sold"].append({**공통, "prev_weight": p["weight"]})
        else:
            out["holders"].append({**공통, **{k: p[k] for k in ("weight", "change", "change_pct", "split")}})
    out["holders"].sort(key=lambda x: (x["stale"], -(x["weight"] or 0)))
    out["sold"].sort(key=lambda x: -(x["prev_weight"] or 0))
    인원 = _인원(회사, 멈춘)
    out.update(net=인원["net"], moves={k: len(v) for k, v in 인원["moves"].items()})
    if 추이 := _인원추이(줄들, 회사, 기준):
        out["trend"] = 추이
    if len(회사["symbols"]) > 1:
        out["symbols"] = 회사["symbols"]
    return out
