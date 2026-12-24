"""공모주 메뉴가 부르는 것 — 한눈에 보기, 직접 넣어 보는 예측."""
from __future__ import annotations

from . import store
from .overview import _남긴값_꺼내기, _뒤에서_셈하기, _보관, _보관열, _셈중, _예측보관, _한눈에값
from .refresh import _뒤에서_받기
from .store import 기록들
from .validation import _검증, _모델들, _방식대로, 검증_곳
from .values import 오늘


def 한눈에() -> dict:
    """공모주 메뉴가 한 번에 받는 것 — 다가오는 공모주(예측과 함께)·최근 결과·정확도·자료 상태.

    화면 값은 방식마다 걸어가며 맞혀 보느라 무겁다(0.15 CPU 로 2~4초, 점검). 그래서 **요청 안에서 셈하지
    않는다** — 보관한 값이 있으면 그것을 곧바로 주고, 기록이 바뀌었거나 날이 바뀌었으면 뒤에서 새로 셈한다
    (그동안 refreshing=True 라 화면이 15초마다 다시 묻는다). 서버가 막 떠서 아무것도 없으면 DB 에 남겨 둔
    화면 값을 준다. 그것도 없을 때(처음 한 번)만 여기서 셈한다.

    예전엔 서버가 뜰 때마다·자정마다·새 목록이 들어올 때마다 보관한 값이 비어, 그 뒤 처음 연 사람이 통째로
    기다렸다(사용자: "공모주 성능 개선(정보 불러오는 속도)")."""
    기록 = 기록들()
    새로받는중 = _뒤에서_받기()
    기준일 = 오늘()
    열 = _보관열(기록, 기준일)
    있음 = _예측보관.get("값")
    if 있음 and _예측보관.get("열") == 열:
        return {**있음, "refreshing": 새로받는중 or store._갱신중}
    if not 있음 and (남긴것 := _남긴값_꺼내기()):
        # DB 에 남긴 것이 지금 기록(DB 에 남긴 때가 같다)·오늘로 셈한 것이면 그대로 지금 값이다
        같음 = (남긴것.get("저장때") == store._저장때 and 남긴것.get("기준일") == 기준일.isoformat())
        _예측보관.update(열=열 if 같음 else None, 값=남긴것["값"], 지금=남긴것.get("지금"))
        있음 = 남긴것["값"]
        if 같음:
            return {**있음, "refreshing": 새로받는중 or store._갱신중}
    if 있음:
        _뒤에서_셈하기()
        return {**있음, "refreshing": True}
    with _셈중:
        if not ((있음 := _예측보관.get("값")) and _예측보관.get("열") == 열):
            값, 지금 = _한눈에값(기록, 기준일)
            _보관(열, 값, 지금, 기준일)
            있음 = 값
    return {**있음, "refreshing": 새로받는중 or store._갱신중}


def 직접_예측(값: dict) -> dict:
    """사람이 넣은 숫자로 맞힌다(공모주 메뉴의 '직접 넣어 보기'). 다가오는 공모주와 같은 방식으로."""
    대상 = {
        "name": "직접 입력", "kind": 값.get("kind") or "normal",
        "offer_price": 값.get("offer_price"), "inst_ratio": 값.get("inst_ratio"),
        "lockup_pct": 값.get("lockup_pct"), "sub_ratio": 값.get("sub_ratio"),
        "band_low": 값.get("band_low"), "band_high": 값.get("band_high"),
        "offer_amount": 값.get("offer_amount"),
        "float_pct": 값.get("float_pct"), "equal_shares": 값.get("equal_shares"), "old_pct": 값.get("old_pct"),
    }
    기록 = 기록들()
    기준일 = 오늘()
    """화면을 열 때(한눈에) 고른 방식을 그대로 쓴다 — 조금 묵었어도(기록이 바뀌어 뒤에서 새로 셈하는 중) 그것으로.
    방식은 직전 40곳의 성적으로 고르므로 공모주 한두 곳에 잘 안 바뀐다. 예전엔 묵었으면 여기서 걸어가며 맞히기를
    통째로 다시 해(0.15 CPU 로 2초 남짓) '계산' 을 누를 때마다 기다렸다. 서버가 막 떠서 아무것도 없을 때만 고른다"""
    if (지금 := _예측보관.get("지금")) is None and (남긴것 := _남긴값_꺼내기()):
        _예측보관.setdefault("값", 남긴것["값"])
        지금 = _예측보관.setdefault("지금", 남긴것.get("지금"))
    if not 지금:
        지금 = _검증(기록, 검증_곳, 기준일)[1]
    elif _예측보관.get("열") != _보관열(기록, 기준일):
        _뒤에서_셈하기()
    return _방식대로(_모델들(기록, 지금), 대상, 기준일, 지금)
