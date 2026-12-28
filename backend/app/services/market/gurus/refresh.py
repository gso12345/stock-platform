"""새로 받기 — 한 사람씩 최근 두 분기를 받아 견주고, 분기별 흐름을 채우고, 새 공시를 알린다."""
from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timezone

import httpx

from . import store
from .filings import 대가의_공시들, 분기자료, 최근기간
from .people import _대가, 대가들
from .split_evidence import _분할증거_새로
from .splits import 견주기, 번호_다시잇기, 분할맞추기, 큰것부터
from .store import _db_쓰기, _db_읽기, _상태, _자물쇠, _판, _흐름
from .tickers import _미국표, 티커_다시보기, 티커채우기

log = logging.getLogger(__name__)


#: 그 분기 공시를 다시 볼 간격 — 13F 는 분기 끝나고 45일 안에 몰려 나온다
갱신간격 = 6 * 3600
#: 못 받았으면 이만큼 쉬고 다시
실패쉼 = 15 * 60
#: 한 대가를 못 받았으면 그 사람은 이만큼 지나 다시 — 공시를 멈춘 곳 하나 때문에 15분마다 모두를 다시 묻지 않게
실패다시 = 3600
#: 저장하는 꼴의 판 — 바뀌면 공시가 그대로여도 다시 받아 새로 견준다(분할을 대가들끼리 맞춰 보려면 줄마다 앞 분기
#  평가액이 있어야 한다 — 3 · 증권 번호가 바뀐 종목을 잇는다(_번호바뀜_잇기) — 4 · 이름을 낱말로 견준다 — 5)
자료판 = 5
#: 티커와 이름을 맞추는 법의 판 — 올리면 공시를 다시 받지 않고, 다음 확인(6시간)도 기다리지 않고 바로 다시 맞춘다. 지워 둔
#  티커(번호_다시잇기)도 새 법으로 다시 본다(잘린 이름을 알아본다 — 1)
맞춤판 = 1
#: 분기별 흐름 — 대가마다 남기는 분기 수(두 해). 지금·앞 분기는 받는 김에, 그 앞은 한 번만 받아 둔다(흐름:{id})
흐름분기수 = 8
#: 한 분기에 비중까지 남기는 종목 수(큰 것부터) — 흐름은 지금 위쪽 종목만 그리니 다 남길 까닭이 없다(DB 를 아낀다).
#  나머지는 번호만 한 줄 글로 남긴다("more") — 종목 화면의 '보유 인원 추이' 가 그 분기에 가졌는지 본다
흐름종목수 = 200
#: DB 를 못 읽었으면 이만큼 쉬고 다시 읽는다(초). 그동안은 '받는 중' 으로 보인다
읽기쉼 = 30.0


def 한사람받기(대가: dict, 전값: "dict | None" = None, 흐름: "dict | None" = None) -> dict:
    """대가 한 명의 최근 두 분기를 받아 견준다. 공시가 그대로면 전값을 그대로(확인한 때만 고쳐) 돌려준다.
    흐름(분기별 비중 기록 {"periods": {분기: …}})을 주면 최근 흐름분기수 만큼 채운다 — 없는 분기만 받는다"""
    cik, 최대 = 대가["cik"], 대가.get("keep")
    회사, 공시들 = 대가의_공시들(대가)
    기간들 = 최근기간(공시들)
    if not 기간들:
        raise ValueError("13F 공시 없음")
    필요 = sorted(f["acc"] for f in 공시들 if f["period"] in 기간들)
    지금때 = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if 전값 and 전값.get("source") == 필요 and 전값.get("v") == 자료판 and 전값.get("keep") == 최대:
        if 흐름 is not None:
            _흐름채우기(cik, 공시들, 흐름, {}, 최대, {h["cusip"] for h in 전값.get("holdings") or ()})
        return {**전값, "checked_at": 지금때}
    지금 = 분기자료(cik, 기간들[0], 공시들)
    if 지금 is None:
        raise ValueError("13F 공시 없음")
    전 = 분기자료(cik, 기간들[1], 공시들) if len(기간들) > 1 else None
    전부 = 지금["holdings"].values()
    보유, 판것 = 견주기(지금["holdings"], 전["holdings"] if 전 else None, 최대)
    if 흐름 is not None:
        _흐름채우기(cik, 공시들, 흐름, {x["period"]: x for x in (지금, 전) if x}, 최대, {h["cusip"] for h in 보유})
    return {
        "id": 대가["id"], "cik": cik, "filer": 회사,
        "period": 지금["period"], "filed": 지금["filed"], "accession": 지금["accession"],
        "amended": 지금["amended"], "last_filed": 지금["last_filed"],
        "prev_period": 전["period"] if 전 else None,
        "prev_total": sum(h["value"] for h in 전["holdings"].values()) if 전 else None,
        # 합계와 종목 수는 공시 전부로 — 큰 것만 남기는 곳(keep)도
        "total": sum(h["value"] for h in 전부), "count": len(전부), **({"keep": 최대} if 최대 else {}),
        "holdings": [_줄이기(h) for h in 보유],
        "sold": [_줄이기(h) for h in 판것],
        "options": 지금["options"], "bonds": 지금["bonds"],
        "source": 필요, "checked_at": 지금때, "fetched_at": 지금때, "v": 자료판,
    }


def _흐름줄(x: dict, 출처: list[str], 최대: "int | None" = None, 더남길: "set[str] | frozenset" = frozenset()) -> dict:
    """분기자료 → 분기별 흐름에 남길 한 분기 — 평가액 합·종목 수·비중 큰 흐름종목수 개의 비중(%)·나머지 종목의 번호.
    최대를 주면 평가액이 큰 최대 개와 더남길 것만 남긴다(합과 종목 수는 전부로)"""
    줄들 = 큰것부터(x["holdings"])
    합 = sum(h["value"] for h in 줄들) or 0.0
    out = {"filed": x["filed"], "total": round(합), "count": len(줄들), "src": 출처}
    if 최대:
        out["keep"] = 최대
        줄들 = [h for i, h in enumerate(줄들) if i < 최대 or h["cusip"] in 더남길]
    out["w"] = {h["cusip"]: round(h["value"] / 합 * 100, 3) for h in 줄들[:흐름종목수]} if 합 > 0 else {}
    if len(줄들) > 흐름종목수:
        out["more"] = " ".join(h["cusip"] for h in 줄들[흐름종목수:])
    return out


def _흐름의_큰것(한분기: dict, 최대: "int | None") -> set[str]:
    """그 분기에 평가액이 큰 최대 개의 번호 — w 와 more 는 큰 것부터 적혀 있다"""
    return set([*(한분기.get("w") or ()), *(한분기.get("more") or "").split()][:최대]) if 최대 else set()


def 흐름_다있나(한분기: dict) -> bool:
    """그 분기에 가진 종목의 번호가 다 있나 — 예전에는 비중 큰 것만 남겨 나머지는 가졌는지 모른다. 큰 것만 남기는 곳(keep)은
    남기기로 한 것이 다 있다"""
    return "more" in 한분기 or "keep" in 한분기 or (한분기.get("count") or 0) <= 흐름종목수


def _흐름채우기(cik: int, 공시들: list[dict], 흐름: dict, 받은: dict, 최대: "int | None" = None,
            보유번호: "set[str] | frozenset" = frozenset()) -> None:
    """최근 흐름분기수 분기 중 흐름에 없는(또는 고친 공시가 붙어 출처가 바뀌었거나, 나머지 종목의 번호가 없는) 분기를
    채운다 — 받은({분기: 분기자료})은 다시 받지 않고 쓴다. 한 분기를 못 받아도 나머지는 채운다(다음에 다시 — 못 받은 분기는
    "holes" 에 적어, 보유 인원 추이가 적게 센 수를 보이지 않게 한다).

    큰 것만 남기는 곳(최대)은 분기마다 견주기 와 같은 것을 남긴다 — 그 분기나 바로 앞 분기에 최대 안에 든 종목. 그래서 오래된
    분기부터 본다. 가장 새 분기는 지금 보유 줄의 번호(보유번호)와 똑같이 — 추이의 끝 막대가 보유 인원과 같아야 한다"""
    분기들 = 흐름.setdefault("periods", {})
    흐름["holes"] = []
    기간들 = 최근기간(공시들, 흐름분기수)       # 새 분기부터
    앞큰: set[str] = set()
    for p in reversed(기간들):
        출처 = sorted(f["acc"] for f in 공시들 if f["period"] == p)
        있던 = 분기들.get(p) or {}
        if p in 받은 or not (있던.get("src") == 출처 and 있던.get("keep") == 최대 and 흐름_다있나(있던)):
            try:
                x = 받은.get(p) or 분기자료(cik, p, 공시들)
            except Exception as e:
                log.info("분기별 흐름 %s %s 받기 실패: %s", cik, p, type(e).__name__)
                흐름["holes"].append(p)
                x = None
            if x:
                있던 = 분기들[p] = _흐름줄(x, 출처, 최대, 보유번호 if p == 기간들[0] else 앞큰)
        앞큰 = _흐름의_큰것(있던, 최대)
    for p in sorted(분기들)[:-흐름분기수]:
        del 분기들[p]


def _줄이기(h: dict) -> dict:
    """저장할 칸만 — 수는 반올림해 JSON 을 줄인다"""
    out = {"cusip": h["cusip"], "name": h["name"], "cls": h["cls"],
           "value": round(h["value"]), "shares": round(h["shares"], 4)}
    for k in ("weight", "prev_weight"):
        if k in h:
            out[k] = round(h[k], 4)
    if "change" in h:
        out["change"] = h["change"]
        out["change_pct"] = h["change_pct"]
        out["prev_shares"] = round(h["prev_shares"], 4) if h["prev_shares"] is not None else None
        out["prev_value"] = round(h["prev_value"]) if h.get("prev_value") is not None else None
    if h.get("split"):
        out["split"] = round(h["split"], 4)
    if h.get("from_cusip"):
        out["from_cusip"], out["from_name"] = h["from_cusip"], h.get("from_name")
    return out


_갱신중 = False
_시도때 = 0.0
_시도한때: dict[str, float] = {}     # 대가 id → 마지막으로 받으러 간 때(성공·실패 모두)
_못읽은때 = [float("-inf")]          # DB 를 마지막으로 못 읽은 때(monotonic)


def 자료() -> dict[str, dict]:
    """받아 둔 대가들 — 처음 부를 때 DB 에서 한 번 읽는다. DB 에 못 닿았으면 빈 것을 주되 담아 두지 않고(읽었나 가 거짓),
    읽기쉼 뒤에 다시 읽는다. 예전엔 빈 것을 담아 두어, 서버가 뜨는 순간 DB 가 한 번 비틀하면 모두를 SEC 에서
    처음부터 다시 받아 덮어썼다"""
    if store._자료 is None:
        with _자물쇠:
            if store._자료 is None:
                if time.monotonic() - _못읽은때[0] < 읽기쉼:
                    return {}
                읽은것 = _db_읽기()
                if 읽은것 is None:
                    _못읽은때[0] = time.monotonic()
                    return {}
                읽은, store._티커표 = 읽은것
                try:
                    분할맞추기(읽은)     # 받다가 멈춰 맞춰 보지 못한 채 남은 것까지 — 몇 천 줄이라 금방이다
                except Exception as e:
                    log.warning("분할 맞춰 보기 실패: %s", type(e).__name__)
                store._자료 = 읽은
                _판[0] += 1                # 못 읽은 동안 지어 둔 빈 화면을 버린다
    return store._자료


def 읽었나() -> bool:
    """받아 둔 자료를 DB 에서 읽었나 — 아니면 받지도(다 다시 받게 된다) 알리지도 않는다"""
    자료()
    return store._자료 is not None


def _오래된가(지금: float) -> bool:
    """다시 받을 대가가 있나 — 확인한 지 갱신간격이 지났거나 아직 없거나 저장 꼴(자료판)이 옛것인데, 최근(실패다시)에
    받으러 가지 않은 사람. 맞추는 법(맞춤판)이 바뀌었을 때도. 받아 둔 것을 아직 못 읽었으면 모른다 — 받지 않는다"""
    if not 읽었나():
        return False
    d = 자료()
    if d and store._티커표.get("mv") != 맞춤판:
        return True
    for x in 대가들:
        v = d.get(x["id"])
        try:
            때 = datetime.fromisoformat(str(v.get("checked_at"))).timestamp() if v and v.get("v") == 자료판 else 0.0
        except (TypeError, ValueError):
            때 = 0.0
        if 지금 - 때 >= 갱신간격 and 지금 - _시도한때.get(x["id"], 0.0) >= 실패다시:
            return True
    return False


def 분기이름(기간: str) -> str:
    """'2026-09-30' → '2026년 3분기'"""
    try:
        return f"{int(기간[:4])}년 {(int(기간[5:7]) - 1) // 3 + 1}분기"
    except (TypeError, ValueError):
        return str(기간)


def 새공시_알리기(대가: dict, v: dict) -> int:
    """새 분기 13F 가 나왔다 — 이 대가를 팔로우한 사람들에게 알림(알림 화면 + 휴대폰 푸시). 보낸 수.
    같은 분기를 이미 알린 사람은 건너뛴다(보내다 서버가 꺼져 다시 부를 때)"""
    from app.db.database import SessionLocal
    from app.models.community import Notification
    from app.models.stock import GuruFollow
    보유 = v.get("holdings") or []
    세기 = {k: sum(1 for h in 보유 if h.get("change") == k) for k in ("new", "add", "reduce")}
    머리 = f"{대가['name']} · {분기이름(v['period'])} 13F"
    글 = (f"{머리} — 신규 {세기['new']} · 추가 {세기['add']} · "
          f"축소 {세기['reduce']} · 매도 {len(v.get('sold') or [])}")[:100]
    db = SessionLocal()
    try:
        받는이 = [u for (u,) in db.query(GuruFollow.user_id).filter(GuruFollow.guru_id == 대가["id"]).all()]
        if 받는이:
            알린 = {u for (u,) in db.query(Notification.user_id).filter(
                Notification.user_id.in_(받는이), Notification.kind == "guru_filing",
                Notification.symbol == 대가["id"], Notification.preview.startswith(머리, autoescape=True)).all()}
            받는이 = [u for u in 받는이 if u not in 알린]
        if not 받는이:
            return 0
        새것 = [Notification(user_id=u, actor_id=None, kind="guru_filing", symbol=대가["id"], market="GURU",
                            preview=글) for u in 받는이]
        db.add_all(새것)
        db.flush()
        ids = [n.id for n in 새것]
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
    from app.services import push_service
    push_service.알림_보내기(ids)
    return len(ids)


def 알릴것_보내기(d: dict[str, dict]) -> int:
    """새 분기가 들어온 대가("announce")를 팔로우한 사람들에게 알리고 표시를 지운다 → 알린 대가 수. 표시는 자료와 함께 DB 에
    있어, 보내기 전에 서버가 꺼져도 다음에 보낸다. 예전엔 받는 도중에 알려서 분할을 맞추기 전의 수가 갔고(화면과 달랐다),
    그때 못 보내면 다시는 안 갔다"""
    n = 0
    for gid, v in list(d.items()):
        if not v or not v.get("announce"):
            continue
        try:
            if gid in _대가:
                새공시_알리기(_대가[gid], v)
        except Exception as e:      # 못 알려도 자료는 그대로 남기고 다음에 다시 보낸다
            log.warning("새 공시 알림 실패 %s: %s", gid, type(e).__name__)
            continue
        d[gid] = {k: x for k, x in v.items() if k != "announce"}
        _db_쓰기("guru:" + gid, d[gid])
        n += 1
    return n


def _번호_적어두기(d: dict[str, dict], 표: dict) -> bool:
    """번호가 바뀐 종목의 {새 번호: 옛 번호} 를 표["alias"] 에 남긴다 — 다음 분기에는 앞 분기도 새 번호라 줄에 옛 번호가 없다.
    분기별 흐름과 보유 인원 추이가 옛 분기를 찾을 때 쓴다. 바뀌었으면 True"""
    옛 = 표.get("alias") or {}
    새 = {h["cusip"]: h["from_cusip"] for v in d.values() for h in v.get("holdings") or () if h.get("from_cusip")}
    if all(옛.get(k) == x for k, x in 새.items()):
        return False
    표["alias"] = {**옛, **새}
    return True


def _티커들_맞추기(d: dict[str, dict]) -> bool:
    """CUSIP→티커를 채우고, 상장 목록에 없는 것을 다시 보고, 번호가 바뀐 종목을 잇는다(줄이 바뀐 대가는 d 에서 통째로 갈아
    끼운다) → 티커 표가 바뀌었나"""
    표 = store._티커표
    cusip들 = {h["cusip"] for v in d.values() for h in (v.get("holdings") or []) + (v.get("sold") or [])}
    바뀜 = 표.get("mv") != 맞춤판
    if 바뀜:
        표["ftd"] = {c: 값 for c, 값 in (표.get("ftd") or {}).items() if (값 or [""])[0]}
        표["mv"] = 맞춤판
    for 이름, 일 in (("받기", lambda: 티커채우기(cusip들, 표)), ("다시 보기", lambda: 티커_다시보기(cusip들, 표, _미국표()))):
        try:
            바뀜 = 일() or 바뀜
        except Exception as e:
            log.warning("CUSIP→티커 %s 실패: %s", 이름, type(e).__name__)
    try:
        표고침 = 번호_다시잇기(d, 표, _미국표())[1]
        바뀜 = _번호_적어두기(d, 표) or 표고침 or 바뀜
    except Exception as e:
        log.warning("번호가 바뀐 종목 잇기 실패: %s", type(e).__name__)
    if 바뀜:
        _db_쓰기("tickers", 표)
    return 바뀜


def _바꿔끼우기(d: dict[str, dict], 값들: dict[str, dict], 흐름들: dict[str, dict]) -> bool:
    """새 값과 흐름을 화면이 읽는 자료에 한꺼번에 끼우고 DB 에 적는다. 끼운 것이 있으면 True"""
    if not 값들 and not 흐름들:
        return False
    _흐름.update(흐름들)
    d.update(값들)
    _판[0] += 1
    for gid, 흐름 in 흐름들.items():
        _db_쓰기("flow:" + gid, 흐름)
    for gid, v in 값들.items():
        _db_쓰기("guru:" + gid, v)
    return True


def 새로받기() -> dict:
    """대가들의 13F 를 새로 받는다(공시가 그대로인 사람은 목록만 보고 넘어간다). 끝나면 CUSIP→티커를 채우고, 번호가 바뀐
    종목과 분할을 맞춘 뒤, 새 분기를 알린다.

    다 맞출 때까지 화면은 지난 값을 그대로 보인다 — 사본에서 맞추고 한꺼번에 바꿔 끼운다. 예전엔 받는 대로 끼워, 그 몇 분 동안
    번호가 바뀐 종목이 '신규' 와 '매도' 로 갈리고 이름만 비슷한 두 회사가 이어져 보였다. 한 사람을 받을 때마다 지어 둔 화면을
    모두 버려 여는 것도 느렸다. 목록에 새로 넣은 사람들도 다 맞춘 뒤 한꺼번에 보인다. 아무도 없던 때(새로 설치했다)만 받는
    대로 보인다(빈 화면이 채워진다)"""
    from app.services.fundamentals.sec_frames import 실패_까닭, 연락처로_막힘
    if not 읽었나():
        return dict(_상태)
    d = 자료()
    빈데서 = not d
    새것, 새흐름 = dict(d), {}
    실패: list[str] = []
    사유 = ""
    막힘 = False
    for 대가 in 대가들:
        if len(실패) >= 3 and len(실패) == 대가들.index(대가):
            # 처음 셋이 다 못 받았다 — 막힌 것이다. 더 두드리지 않는다(나머지도 받으러 간 것으로 친다)
            for 남은 in 대가들[대가들.index(대가):]:
                _시도한때[남은["id"]] = time.time()
            break
        gid = 대가["id"]
        _시도한때[gid] = time.time()
        전값 = d.get(gid)
        흐름전 = _흐름.get(gid) or {}
        # 사본 — 한 분기 줄은 고치지 않고 통째로 바꾼다
        흐름 = {"periods": dict(흐름전.get("periods") or {}), "holes": list(흐름전.get("holes") or [])}
        try:
            새값 = 한사람받기(대가, 전값, 흐름)
        except Exception as e:
            실패.append(gid)
            사유 = 실패_까닭(e) if isinstance(e, httpx.HTTPError) else type(e).__name__
            막힘 = 막힘 or 연락처로_막힘(e)
            log.warning("13F 받기 실패 %s: %s", gid, 사유)
            continue
        finally:
            # 못 받은 분기(holes)만 달라져도 적는다 — 안 적으면 보유 인원 추이가 그 분기를 적게 센다
            if 흐름["periods"] != (흐름전.get("periods") or {}) or 흐름["holes"] != (흐름전.get("holes") or []):
                새흐름[gid] = 흐름
        if 전값 and (새값.get("period", "") > str(전값.get("period") or "") or 전값.get("announce")):
            # 다 맞춘 뒤에 알린다(알릴것_보내기). 지난번에 못 알린 표시는 고친 공시가 와서 새로 견줘도 이어 간다
            새값["announce"] = 새값["period"]
        새것[gid] = 새값
        if 빈데서:                                               # 받는 대로 보인다
            _바꿔끼우기(d, {gid: 새값}, {gid: 새흐름.pop(gid)} if gid in 새흐름 else {})
        elif not 전값:
            # 새로 넣은 사람 — 다 맞춘 뒤에 보인다. 그 전에 서버가 꺼져도 처음부터 다시 받지 않게 DB 에는 지금 적는다.
            # 확인한 때는 비워 둔다: 다시 켜지면 아직 안 맞춘 것을 알고 마저 맞춘다(_오래된가)
            if gid in 새흐름:
                _db_쓰기("flow:" + gid, 새흐름[gid])
            _db_쓰기("guru:" + gid, {**새값, "checked_at": None})
        elif 새값.get("holdings") is 전값.get("holdings"):        # 공시가 그대로 — 확인한 때만 고쳤다. 지어 둔 화면을 쓴다
            d[gid] = 새값
            _db_쓰기("guru:" + gid, 새값)
    표바뀜 = False
    try:
        표바뀜 = _티커들_맞추기(새것)
        _분할증거_새로(새것)
        분할맞추기(새것)
    except Exception as e:      # 맞춰 보지 못해도 한 사람씩 본 것은 그대로 보인다
        log.warning("투자 대가 자료 맞춰 보기 실패: %s", type(e).__name__)
    if not _바꿔끼우기(d, {gid: v for gid, v in 새것.items() if d.get(gid) is not v}, 새흐름) and 표바뀜:
        _판[0] += 1
    알릴것_보내기(d)
    _상태.update(reason=사유 if 실패 else "", failed=실패, needs_contact=bool(실패) and 막힘,
                 at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    return dict(_상태)


def 다시_받게() -> bool:
    """SEC 연락처를 바꿨다 — 실패해서 쉬던 것(15분·한 시간)을 풀고 바로 다시 받는다. 시작했으면 True"""
    global _시도때
    _시도때 = 0.0
    _시도한때.clear()
    _상태.update(reason="", failed=[], at=None, needs_contact=False)
    _판[0] += 1
    return _뒤에서_받기()


def 받기상태() -> dict:
    """관리자 화면에 보일 것 — 몇 명을 받았나, 받는 중인가, 왜 못 받았나"""
    d = 자료()
    return {"loaded": sum(1 for x in 대가들 if d.get(x["id"])), "total": len(대가들),
            "refreshing": _갱신중, "failed": bool(_상태["failed"]),
            "needs_contact": bool(_상태.get("needs_contact")), "reason": _상태.get("reason") or "",
            "at": _상태.get("at")}


def _뒤에서_받기() -> bool:
    """오래됐거나 없는 대가가 있으면 뒤에서 새로 받는다(한 번에 하나만). 시작했으면 True."""
    global _갱신중, _시도때
    지금 = time.time()
    if _갱신중 or 지금 - _시도때 < 실패쉼 or not _오래된가(지금):
        return False
    try:
        from app.core import memory
        if not memory.has_headroom("투자 대가 자료", 더쓸mb=40):
            return False
    except Exception:
        pass
    _갱신중, _시도때 = True, 지금

    def 일():
        global _갱신중
        from app.core.cpu import 낮은_우선순위
        낮은_우선순위()
        try:
            새로받기()
        except Exception as e:
            log.warning("투자 대가 자료 받기 실패: %s", type(e).__name__)
        finally:
            _갱신중 = False
        from .views import 데우기_시작
        데우기_시작()               # 바뀐 화면을 사람이 열기 전에 지어 둔다
    threading.Thread(target=일, daemon=True, name="guru-refresh").start()
    return True


def 주기_확인() -> bool:
    """스케줄러가 5분마다 — 받을 사람이 있으면 뒤에서 받기 시작한다. 없으면, 지난번에 못 보낸 새 공시 알림을 마저 보낸다.
    예전엔 목록·상세를 여는 요청이 받기를 깨워, 로그인 안 한 요청도 SEC 받기를 시작하게 했다. 이제 요청은 읽기만 한다"""
    시작 = _뒤에서_받기()
    if not 시작 and not _갱신중 and 읽었나():
        알릴것_보내기(자료())
    return 시작


def _받는중() -> bool:
    """화면에 '받는 중' 으로 알릴지 — 뒤에서 받고 있거나, 아직 없는 사람이 있어 스케줄러가 곧(5분 안에) 받으러 갈 때.
    화면이 이걸 보고 몇 초마다 다시 물어, 받기 시작하면 이어서 채워진다. 실패해 쉬는 중이면 아니다"""
    if _갱신중 or not 읽었나():
        return True
    d = 자료()
    return (any(not d.get(x["id"]) for x in 대가들) and not _상태["failed"]
            and time.time() - _시도때 >= 실패쉼)
