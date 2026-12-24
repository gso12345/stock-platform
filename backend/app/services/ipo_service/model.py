"""예측 — 비슷했던 공모주(이웃)와 회귀(릿지)의 가운데."""
from __future__ import annotations

import bisect
import math
from datetime import date

from .values import _d, 새규칙_시작, 오늘, 종류

하한배율, 상한배율 = 0.6, 4.0


# ── 예측 ──────────────────────────────────────────────────
#: 견줄 항목 — (이름, 화면 이름)
기본항목 = (("inst", "기관경쟁률"), ("lock", "의무보유확약"), ("sub", "청약경쟁률"),
          ("band", "밴드 안 위치"), ("size", "공모금액"), ("mood", "최근 분위기"))
#: 상세 페이지에서 읽은 항목 — '유통물량 등' 방식만 쓴다(방식들). 상장일에 팔 수 있는
#: 주식이 적을수록, 개인이 많이 몰려 계좌당 균등 수량이 적을수록 위로 튀기 쉽다
상세항목 = (("float", "유통물량"), ("equal", "균등 수량"), ("old", "구주매출 비중"))
항목들 = 기본항목 + 상세항목
#: 상세 항목은 학습표의 이만큼 이상에 값이 있어야 쓴다 — 덜 받은 동안 몇 곳만으로 견주지 않게
상세_최소몫 = 0.6
이웃수 = 8
#: 그룹 안에 결과가 이만큼은 있어야 예측한다
최소학습 = 8
#: 회귀는 이만큼 줄이 있어야 세운다
최소회귀 = 15


def 특징(r: dict, 분위기: "float | None") -> dict:
    """기록 → 견줄 값들. 모르는 것은 None."""
    def _v(k):
        v = r.get(k)
        return float(v) if isinstance(v, (int, float)) else None
    기관, 확약, 청약 = _v("inst_ratio"), _v("lockup_pct"), _v("sub_ratio")
    공모가, 상단, 금액 = _v("offer_price"), _v("band_high"), _v("offer_amount")
    유통, 균등, 구주 = _v("float_pct"), _v("equal_shares"), _v("old_pct")
    return {
        "inst": math.log1p(기관) if 기관 is not None else None,
        "lock": 확약 / 100 if 확약 is not None else None,
        "sub": math.log1p(청약) if 청약 is not None else None,
        "band": (공모가 / 상단 - 1) if 공모가 and 상단 else None,
        "size": math.log(금액) if 금액 and 금액 > 0 else None,
        "mood": 분위기,
        "float": 유통 / 100 if 유통 is not None else None,
        # 계좌당 0.3주(추첨)부터 수십 주까지 — 몇 배 차이가 뜻이 있어 로그로
        "equal": math.log(균등 + 0.1) if 균등 is not None else None,
        "old": 구주 / 100 if 구주 is not None else None,
    }


def 결과배율(r: dict) -> "float | None":
    시초, 공모 = r.get("open_price"), r.get("offer_price")
    if not 시초 or not 공모 or 시초 <= 0 or 공모 <= 0:
        return None
    return 시초 / 공모


def _학습감(기록: dict, 그룹: str) -> list:
    """새 규칙 뒤 상장해 시초가가 있는 같은 그룹 공모주를 상장일 순으로."""
    out = []
    for r in 기록.values():
        d = _d(r.get("list_date"))
        if (r.get("kind") or 종류(r.get("name"))) != 그룹 or not d or d < 새규칙_시작:
            continue
        if 결과배율(r) is None:
            continue
        out.append(r)
    out.sort(key=lambda r: r["list_date"])
    return out


def _분위기값(앞y: list, 반감: "float | None" = None) -> "float | None":
    """앞서 상장한 공모주들의 log(시초가/공모가) 를 모은 값 — 요즘 공모주 시장 온도.

    반감이 없으면 직전 10곳 평균(처음 방식). 있으면 직전 20곳을, 그 곳 수만큼
    거슬러 갈 때마다 무게가 절반이 되게 가중평균한다 — 분위기가 바뀌면 빨리 따라간다."""
    if len(앞y) < 3:
        return None
    if 반감 is None:
        앞 = 앞y[-10:]
        return sum(앞) / len(앞)
    앞 = 앞y[-20:]
    무게 = [0.5 ** ((len(앞) - 1 - k) / 반감) for k in range(len(앞))]
    return sum(w * y for w, y in zip(무게, 앞)) / sum(무게)


class 모델:
    """기록 한 벌로 여러 번 맞힐 때 학습표를 한 번만 만든다.

    학습표의 각 줄은 '그 공모주 상장일 전' 의 분위기를 쓴다 — 줄의 값이
    맞힐 대상에 따라 달라지지 않으므로, 대상마다 '그날 전 상장' 까지만
    잘라 쓰면 된다(시간순 검증이 60번 맞혀도 표는 한 번).

    반감 — 분위기를 모으는 방식(_분위기값). 학습표와 맞힐 대상이 같은 방식을 쓴다.
    상세 — 상세 페이지 항목(유통물량 등)까지 견주나."""

    def __init__(self, 기록: dict, 반감: "float | None" = None, 상세: bool = False):
        self.기록 = 기록
        self.반감 = 반감
        self.상세 = 상세
        self.항목 = tuple(f for f, _ in (항목들 if 상세 else 기본항목))
        self._표: dict = {}
        self._배열: dict = {}

    def 표(self, 그룹: str) -> list:
        """[(특징, y, 기록, 상장일)] — 상장일 순."""
        if 그룹 not in self._표:
            감 = _학습감(self.기록, 그룹)
            ys = [math.log(결과배율(r)) for r in 감]
            날 = [_d(r["list_date"]) for r in 감]
            표, j = [], 0
            for i, r in enumerate(감):
                while j < i and 날[j] < 날[i]:      # 같은 날 상장은 서로의 '앞' 이 아니다
                    j += 1
                표.append((특징(r, _분위기값(ys[:j], self.반감)), ys[i], r, 날[i]))
            self._표[그룹] = 표
        return self._표[그룹]

    def 배열(self, 그룹: str) -> tuple:
        """학습표를 숫자 배열로 — (특징 n×항목(없으면 nan), y, 상장일 서수, 학습표). 맞힐 때마다
        '그날 전' 은 앞에서부터의 한 덩어리라(상장일 순) 잘라 쓰기만 하면 된다.

        예전에는 맞힐 때마다 줄을 하나씩 돌며 통계·거리·회귀를 셈했는데, 방식이 넷(모델 넷)
        으로 늘자 걸어가며 맞히기가 0.15 CPU 서버에서 몇 초씩 걸렸다."""
        if 그룹 not in self._배열:
            import numpy as np
            표 = self.표(그룹)
            F = np.array([[np.nan if x[0][f] is None else x[0][f] for f in self.항목] for x in 표],
                         dtype=float).reshape(len(표), len(self.항목))
            self._배열[그룹] = (F, np.array([x[1] for x in 표], dtype=float),
                               [x[3].toordinal() for x in 표], 표)
        return self._배열[그룹]

    def 그날전(self, 그룹: str, 기준일: date) -> list:
        return [x for x in self.표(그룹) if x[3] < 기준일]

    def 분위기(self, 그룹: str, 기준일: date) -> "float | None":
        return _분위기값([x[1] for x in self.그날전(그룹, 기준일)], self.반감)

    def 예측(self, 대상: dict, 기준일: "date | None" = None) -> dict:
        return _예측(self, 대상, 기준일 or 오늘())


def 분위기(기록: dict, 기준일: date, 그룹: str = "normal") -> "float | None":
    """기준일 전 상장한 공모주 10개의 log(시초가/공모가) 평균 — 요즘 공모주 시장 온도."""
    return 모델(기록).분위기(그룹, 기준일)


def _가중분위(값무게: list, q: float) -> float:
    쌍 = sorted(값무게)
    전체 = sum(w for _, w in 쌍)
    누적 = 0.0
    for v, w in 쌍:
        누적 += w
        if 누적 >= q * 전체 - 1e-12:
            return v
    return 쌍[-1][0]


def _통계(F, 열: tuple) -> dict:
    """항목마다 (평균, 표준편차) — 값이 5곳 넘게 있고 흩어진 것만. 상세 항목은 학습표의
    상세_최소몫 넘게 차 있어야 한다(덜 받은 동안은 쓰지 않는다). F 의 칸 = 열."""
    import numpy as np
    상세 = {f for f, _ in 상세항목}
    있음 = ~np.isnan(F)
    개수 = 있음.sum(axis=0)
    with np.errstate(invalid="ignore", divide="ignore"):
        평 = np.where(있음, F, 0.0).sum(axis=0) / 개수
        편 = np.sqrt(np.where(있음, (F - 평) ** 2, 0.0).sum(axis=0) / 개수)
    return {f: (float(평[j]), float(편[j])) for j, f in enumerate(열)
            if 개수[j] >= 5 and (f not in 상세 or 개수[j] >= 상세_최소몫 * len(F)) and 편[j] > 1e-9}


def _이웃(F, Y, 표: list, 대상: dict, 통계: dict, 열: tuple, 항목: tuple, k: int = 이웃수):
    """대상과 가까운 k 곳 [(거리, y, 기록)], 견준 항목. 거리는 표준화한 차이 제곱의 평균의
    제곱근 — 양쪽에 다 있는 항목으로만 재고, 쓸 항목에서 하나까지만 빠져도 된다."""
    import numpy as np
    쓸것 = [f for f in 항목 if 대상.get(f) is not None and f in 통계]
    if len(쓸것) < 2:
        return None
    칸 = [열.index(f) for f in 쓸것]
    값 = F[:, 칸]
    있음 = ~np.isnan(값)
    공통수 = 있음.sum(axis=1)
    차 = (np.array([대상[f] for f in 쓸것]) - 값) / np.array([통계[f][1] for f in 쓸것])
    with np.errstate(invalid="ignore", divide="ignore"):
        거리 = np.sqrt(np.where(있음, 차 * 차, 0.0).sum(axis=1) / 공통수)
    후보 = np.nonzero(공통수 >= max(2, len(쓸것) - 1))[0]
    if len(후보) < min(k, 최소학습):
        return None
    고른 = 후보[np.argsort(거리[후보], kind="stable")][:k]       # 같은 거리면 먼저 상장한 것
    return [(float(거리[i]), float(Y[i]), 표[i][2]) for i in 고른], 쓸것


def _릿지(F, Y, 대상: dict, 통계: dict, 열: tuple, 항목: tuple, λ: float = 1.0) -> "float | None":
    """대상에 있는 항목으로 직선 모델을 세워 맞힌다. 줄이 모자라면 항목을 덜어 낸다."""
    import numpy as np
    쓸것 = [f for f in 항목 if 대상.get(f) is not None and f in 통계]
    # 적게 채워진 항목부터 덜어 낸다
    개수 = {f: int((~np.isnan(F[:, 열.index(f)])).sum()) for f in 쓸것}
    쓸것.sort(key=lambda f: -개수[f])
    while 쓸것:
        칸 = [열.index(f) for f in 쓸것]
        완전 = ~np.isnan(F[:, 칸]).any(axis=1)
        if 완전.sum() >= 최소회귀:
            break
        쓸것.pop()
    if not 쓸것:
        return None
    평 = np.array([통계[f][0] for f in 쓸것])
    편 = np.array([통계[f][1] for f in 쓸것])
    X = (F[완전][:, 칸] - 평) / 편
    y = Y[완전]
    평y = y.mean()
    β = np.linalg.solve(X.T @ X + λ * np.eye(len(쓸것)), X.T @ (y - 평y))
    v = (np.array([대상[f] for f in 쓸것]) - 평) / 편
    return float(평y + v @ β)


def 호가단위(가격: float) -> int:
    """유가증권·코스닥 공통 호가 단위(2023-01-25 부터)."""
    for 위, 단위 in ((2_000, 1), (5_000, 5), (20_000, 10), (50_000, 50),
                     (200_000, 100), (500_000, 500)):
        if 가격 < 위:
            return 단위
    return 1_000


def 가격으로(공모가: float, 배율: float) -> int:
    """공모가 × 배율 을 첫날 범위(60~400%) 안으로 넣고 호가 단위에 맞춘다."""
    배율 = min(max(배율, 하한배율), 상한배율)
    p = 공모가 * 배율
    단위 = 호가단위(p)
    return int(round(p / 단위) * 단위)


def 예측하기(기록: dict, 대상: dict, 기준일: "date | None" = None) -> dict:
    """대상(기록 모양) 의 시초가를 맞힌다. 기준일 전에 상장한 것만 쓴다.

    돌려주는 것 — 예측이 되면 {"ok": True, ...}, 안 되면 {"ok": False, "reason"}."""
    return 모델(기록).예측(대상, 기준일)


def _예측(m: "모델", 대상: dict, 기준일: date) -> dict:
    공모가 = 대상.get("offer_price")
    if not 공모가 or 공모가 <= 0:
        return {"ok": False, "reason": "확정 공모가가 나오면 예측해요"}
    # 확약은 없어도 맞힌다 — 견줄 항목에서 빠질 뿐이다(missing 에 '의무보유확약'). 예전에는 확약이 없으면 막아,
    # 확정 공모가·기관경쟁률이 다 나온 공모주가 청약 날에도 예측이 없었다(_확약)
    if 대상.get("inst_ratio") is None:
        return {"ok": False, "reason": "수요예측 결과(기관경쟁률)가 나오면 예측해요"}
    그룹 = 대상.get("kind") or 종류(대상.get("name"))
    F, Y, 날, 표 = m.배열(그룹)
    n = bisect.bisect_left(날, 기준일.toordinal())       # 상장일 순이라 '그날 전' 은 앞쪽 n 줄
    if n < 최소학습:
        이름 = {"spac": "스팩", "reit": "리츠"}.get(그룹, "공모주")
        return {"ok": False, "reason": f"견줄 {이름} 결과가 아직 {n}건뿐이에요"}
    F, Y = F[:n], Y[:n]
    통계 = _통계(F, m.항목)
    대상특징 = 특징(대상, _분위기값(Y[max(0, n - 20):].tolist(), m.반감))
    항목 = m.항목
    이웃결과 = _이웃(F, Y, 표, 대상특징, 통계, m.항목, 항목)
    if not 이웃결과 and m.상세:
        # 상세 항목까지 다 맞는 공모주가 모자라면(덜 받은 동안) 기본 항목으로 견준다
        항목 = tuple(f for f, _ in 기본항목)
        이웃결과 = _이웃(F, Y, 표, 대상특징, 통계, m.항목, 항목)
    if not 이웃결과:
        return {"ok": False, "reason": "견줄 만큼 비슷한 공모주가 없어요"}
    이웃, 쓴것 = 이웃결과
    무게 = [(y, 1.0 / (d + 0.25)) for d, y, _ in 이웃]
    이웃값 = _가중분위(무게, 0.5)
    회귀값 = _릿지(F, Y, 대상특징, 통계, m.항목, 항목)
    ŷ = (이웃값 + 회귀값) / 2 if 회귀값 is not None else 이웃값
    ŷ = min(max(ŷ, math.log(하한배율)), math.log(상한배율))
    합 = sum(w for _, w in 무게)
    아래, 위 = math.exp(_가중분위(무게, 0.25)), math.exp(_가중분위(무게, 0.75))
    배율 = math.exp(ŷ)
    이름표 = dict(항목들)
    return {
        "ok": True,
        "group": 그룹,
        "ratio": round(배율, 4),
        "price": 가격으로(공모가, 배율),
        "return_pct": round((min(max(배율, 하한배율), 상한배율) - 1) * 100, 1),
        "range": {"low_ratio": round(max(아래, 하한배율), 4), "high_ratio": round(min(위, 상한배율), 4),
                  "low_price": 가격으로(공모가, 아래), "high_price": 가격으로(공모가, 위)},
        "p_double": round(sum(w for y, w in 무게 if y >= math.log(2) - 1e-9) / 합, 3),
        "p_below": round(sum(w for y, w in 무게 if y < -1e-9) / 합, 3),
        "neighbors": [_이웃줄(r, y) for _, y, r in 이웃[:5]],
        "used": [이름표[f] for f in 쓴것],
        "missing": [이름표[f] for f in m.항목 if 대상특징.get(f) is None],
        "n_train": n,
        "parts": {"neighbors_ratio": round(math.exp(이웃값), 4),
                  "regression_ratio": round(math.exp(회귀값), 4) if 회귀값 is not None else None},
    }


def _이웃줄(r: dict, y: float) -> dict:
    return {"name": r.get("name"), "code": r.get("code"), "list_date": r.get("list_date"),
            "ratio": round(math.exp(y), 4), "inst_ratio": r.get("inst_ratio"),
            "lockup_pct": r.get("lockup_pct"), "sub_ratio": r.get("sub_ratio"),
            "offer_price": r.get("offer_price"), "open_price": r.get("open_price")}
