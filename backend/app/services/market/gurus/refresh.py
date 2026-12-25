"""새로 받기 — 한 사람씩 최근 두 분기를 받아 견주고, 분기별 흐름을 채우고, 새 공시를 알린다."""
from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timezone

import httpx

from . import store
from .filings import _공시들_받기, 분기자료, 최근기간
from .people import 대가들
from .split_evidence import _분할증거_새로
from .splits import 견주기, 분할맞추기
from .store import _db_쓰기, _db_읽기, _상태, _자물쇠, _판, _흐름
from .tickers import 티커채우기

log = logging.getLogger(__name__)


#: 그 분기 공시를 다시 볼 간격 — 13F 는 분기 끝나고 45일 안에 몰려 나온다
갱신간격 = 6 * 3600
#: 못 받았으면 이만큼 쉬고 다시
실패쉼 = 15 * 60
#: 한 대가를 못 받았으면 그 사람은 이만큼 지나 다시 — 공시를 멈춘 곳 하나 때문에 15분마다 모두를 다시 묻지 않게
실패다시 = 3600
#: 저장하는 꼴의 판 — 바뀌면 공시가 그대로여도 다시 받아 새로 견준다(분할을 대가들끼리 맞춰 보려면 줄마다 앞 분기
#  평가액이 있어야 한다 — 3 · 증권 번호가 바뀐 종목을 잇는다(_번호바뀜_잇기) — 4)
자료판 = 4
#: 분기별 흐름 — 대가마다 남기는 분기 수(두 해). 지금·앞 분기는 받는 김에, 그 앞은 한 번만 받아 둔다(흐름:{id})
흐름분기수 = 8
#: 한 분기에 남기는 종목 수(비중 큰 것부터) — 흐름은 지금 위쪽 종목만 그리니 다 남길 까닭이 없다(DB 를 아낀다)
흐름종목수 = 200


def 한사람받기(대가: dict, 전값: "dict | None" = None, 흐름: "dict | None" = None) -> dict:
    """대가 한 명의 최근 두 분기를 받아 견준다. 공시가 그대로면 전값을 그대로(확인한 때만 고쳐) 돌려준다.
    흐름(분기별 비중 기록 {"periods": {분기: …}})을 주면 최근 흐름분기수 만큼 채운다 — 없는 분기만 받는다"""
    cik = 대가["cik"]
    회사, 공시들 = _공시들_받기(cik)
    기간들 = 최근기간(공시들)
    if not 기간들:
        raise ValueError("13F 공시 없음")
    필요 = sorted(f["acc"] for f in 공시들 if f["period"] in 기간들)
    지금때 = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if 전값 and 전값.get("source") == 필요 and 전값.get("v") == 자료판:
        if 흐름 is not None:
            _흐름채우기(cik, 공시들, 흐름, {})
        return {**전값, "checked_at": 지금때}
    지금 = 분기자료(cik, 기간들[0], 공시들)
    if 지금 is None:
        raise ValueError("13F 공시 없음")
    전 = 분기자료(cik, 기간들[1], 공시들) if len(기간들) > 1 else None
    if 흐름 is not None:
        _흐름채우기(cik, 공시들, 흐름, {x["period"]: x for x in (지금, 전) if x})
    보유, 판것 = 견주기(지금["holdings"], 전["holdings"] if 전 else None)
    return {
        "id": 대가["id"], "cik": cik, "filer": 회사,
        "period": 지금["period"], "filed": 지금["filed"], "accession": 지금["accession"],
        "amended": 지금["amended"], "last_filed": 지금["last_filed"],
        "prev_period": 전["period"] if 전 else None,
        "prev_total": sum(h["value"] for h in 전["holdings"].values()) if 전 else None,
        "total": sum(h["value"] for h in 보유), "count": len(보유),
        "holdings": [_줄이기(h) for h in 보유],
        "sold": [_줄이기(h) for h in 판것],
        "options": 지금["options"], "bonds": 지금["bonds"],
        "source": 필요, "checked_at": 지금때, "fetched_at": 지금때, "v": 자료판,
    }


def _흐름줄(x: dict, 출처: list[str]) -> dict:
    """분기자료 → 분기별 흐름에 남길 한 분기 — 평가액 합·종목 수·비중 큰 흐름종목수 개의 비중(%)"""
    줄들 = sorted(x["holdings"].values(), key=lambda h: -h["value"])
    합 = sum(h["value"] for h in 줄들) or 0.0
    return {"filed": x["filed"], "total": round(합), "count": len(줄들), "src": 출처,
            "w": {h["cusip"]: round(h["value"] / 합 * 100, 3) for h in 줄들[:흐름종목수]} if 합 > 0 else {}}


def _흐름채우기(cik: int, 공시들: list[dict], 흐름: dict, 받은: dict) -> None:
    """최근 흐름분기수 분기 중 흐름에 없는(또는 고친 공시가 붙어 출처가 바뀐) 분기를 채운다 — 받은({분기: 분기자료})은
    다시 받지 않고 쓴다. 한 분기를 못 받아도 나머지는 채운다(다음에 다시)"""
    분기들 = 흐름.setdefault("periods", {})
    for p in 최근기간(공시들, 흐름분기수):
        출처 = sorted(f["acc"] for f in 공시들 if f["period"] == p)
        if (분기들.get(p) or {}).get("src") == 출처:
            continue
        try:
            x = 받은.get(p) or 분기자료(cik, p, 공시들)
        except Exception as e:
            log.info("분기별 흐름 %s %s 받기 실패: %s", cik, p, type(e).__name__)
            continue
        if x:
            분기들[p] = _흐름줄(x, 출처)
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


def 자료() -> dict[str, dict]:
    if store._자료 is None:
        with _자물쇠:
            if store._자료 is None:
                읽은, store._티커표 = _db_읽기()
                try:
                    분할맞추기(읽은)     # 받다가 멈춰 맞춰 보지 못한 채 남은 것까지 — 몇 천 줄이라 금방이다
                except Exception as e:
                    log.warning("분할 맞춰 보기 실패: %s", type(e).__name__)
                store._자료 = 읽은
    return store._자료


def _오래된가(지금: float) -> bool:
    """다시 받을 대가가 있나 — 확인한 지 갱신간격이 지났거나 아직 없거나 저장 꼴(자료판)이 옛것인데, 최근(실패다시)에
    받으러 가지 않은 사람"""
    d = 자료()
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
    """새 분기 13F 가 나왔다 — 이 대가를 팔로우한 사람들에게 알림(알림 화면 + 휴대폰 푸시). 보낸 수"""
    from app.db.database import SessionLocal
    from app.models.community import Notification
    from app.models.stock import GuruFollow
    보유 = v.get("holdings") or []
    세기 = {k: sum(1 for h in 보유 if h.get("change") == k) for k in ("new", "add", "reduce")}
    글 = (f"{대가['name']} · {분기이름(v['period'])} 13F — 신규 {세기['new']} · 추가 {세기['add']} · "
          f"축소 {세기['reduce']} · 매도 {len(v.get('sold') or [])}")[:100]
    db = SessionLocal()
    try:
        받는이 = [u for (u,) in db.query(GuruFollow.user_id).filter(GuruFollow.guru_id == 대가["id"]).all()]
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


def 새로받기() -> dict:
    """대가들의 13F 를 새로 받는다(공시가 그대로인 사람은 목록만 보고 넘어간다). 끝나면 CUSIP→티커를 채운다."""
    from app.services.fundamentals.sec_frames import 실패_까닭, 연락처로_막힘
    d = 자료()
    실패: list[str] = []
    사유 = ""
    막힘 = False
    for 대가 in 대가들:
        if len(실패) >= 3 and len(실패) == 대가들.index(대가):
            # 처음 셋이 다 못 받았다 — 막힌 것이다. 더 두드리지 않는다(나머지도 받으러 간 것으로 친다)
            for 남은 in 대가들[대가들.index(대가):]:
                _시도한때[남은["id"]] = time.time()
            break
        _시도한때[대가["id"]] = time.time()
        전값 = d.get(대가["id"])
        흐름전 = _흐름.get(대가["id"]) or {}
        흐름 = {"periods": dict(흐름전.get("periods") or {})}     # 사본 — 한 분기 줄은 고치지 않고 통째로 바꾼다
        try:
            새값 = 한사람받기(대가, 전값, 흐름)
        except Exception as e:
            실패.append(대가["id"])
            사유 = 실패_까닭(e) if isinstance(e, httpx.HTTPError) else type(e).__name__
            막힘 = 막힘 or 연락처로_막힘(e)
            log.warning("13F 받기 실패 %s: %s", 대가["id"], 사유)
            continue
        finally:
            if 흐름["periods"] != (흐름전.get("periods") or {}):
                _흐름[대가["id"]] = 흐름
                _db_쓰기("flow:" + 대가["id"], 흐름)
                _판[0] += 1
        if 전값 and 새값.get("period", "") > str(전값.get("period") or ""):
            try:
                새공시_알리기(대가, 새값)
            except Exception as e:      # 알림을 못 보내도 자료는 그대로 남긴다
                log.warning("새 공시 알림 실패 %s: %s", 대가["id"], type(e).__name__)
        d[대가["id"]] = 새값
        _db_쓰기("guru:" + 대가["id"], 새값)
        _판[0] += 1
    cusip들 = {h["cusip"] for v in d.values() for h in (v.get("holdings") or []) + (v.get("sold") or [])}
    try:
        if 티커채우기(cusip들, store._티커표):
            _db_쓰기("tickers", store._티커표)
            _판[0] += 1
    except Exception as e:
        log.warning("CUSIP→티커 받기 실패: %s", type(e).__name__)
    _분할증거_새로(d)
    try:
        고친대가 = 분할맞추기(d)
    except Exception as e:      # 맞춰 보지 못해도 한 사람씩 본 것은 그대로 보인다
        log.warning("분할 맞춰 보기 실패: %s", type(e).__name__)
        고친대가 = set()
    for gid in 고친대가:
        _db_쓰기("guru:" + gid, d[gid])
    if 고친대가:
        _판[0] += 1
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
    threading.Thread(target=일, daemon=True, name="guru-refresh").start()
    return True


def 주기_확인() -> bool:
    """스케줄러가 5분마다 — 받을 사람이 있으면 뒤에서 받기 시작한다. 예전엔 목록·상세를 여는 요청이 받기를 깨워,
    로그인 안 한 요청도 SEC 받기를 시작하게 했다(쉼 간격이 막아 주긴 했다). 이제 요청은 읽기만 한다"""
    return _뒤에서_받기()


def _받는중() -> bool:
    """화면에 '받는 중' 으로 알릴지 — 뒤에서 받고 있거나, 아직 없는 사람이 있어 스케줄러가 곧(5분 안에) 받으러 갈 때.
    화면이 이걸 보고 몇 초마다 다시 물어, 받기 시작하면 이어서 채워진다. 실패해 쉬는 중이면 아니다"""
    if _갱신중:
        return True
    d = 자료()
    return (any(not d.get(x["id"]) for x in 대가들) and not _상태["failed"]
            and time.time() - _시도때 >= 실패쉼)
