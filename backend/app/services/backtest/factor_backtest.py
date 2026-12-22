"""팩터 전략 백테스트 — 여러 종목 가운데 한 가지 성격(팩터)이 센 종목만 골라 정해진 때마다 갈아탄다(사용자:
"팩터전략백테스트 만들어줘" — 앞서 "모멘텀주에만 투자하는 전략, 가치주에만 투자하는 전략 이렇게 해서 예측하는 거"를
물었다).

주가 하나를 맞히는 일이 아니다. '이런 성격의 종목 묶음이 여러 해에 걸쳐 평균보다 나았나' 를 잰다. 같은 종목 묶음
전부를 똑같은 비중으로 산 것(기준)과 견주어 '고르기' 의 몫만 본다. 79종목 10년으로 먼저 재 보니 모멘텀 위 3분의 1이
국내 연 +6.6%p · 해외 +2.7%p 앞섰지만 10년 중 4년은 졌고, 오늘 유명한 종목만 담은 표본이라 부풀었을 수 있었다.

팩터 — 모두 갈아타는 날까지의 종가로만 셈한다(앞날을 보지 않는다)
  · 모멘텀(12-1) — 12개월 전부터 1개월 전까지의 수익. 최근 1개월은 뺀다(한 달짜리 되돌림을 피하는 흔한 방법)
  · 모멘텀(6-1) — 6개월 전부터 1개월 전까지
  · 52주 고점 근처 — 종가 ÷ 지난 52주(252 거래일) 최고 종가
  · 낮은 변동성 — 지난 1년(252 거래일) 하루 수익의 출렁임이 작은 것
  · 단기 반전 — 지난 1개월 많이 내린 것
  가치(PER·PBR)는 지난 실적이 그날그날 있어야 해서 아직 없다(지난 실적 자료가 붙으면 더한다)

굴리기
  · 첫 갈아타는 날부터 매달(또는 석 달마다) 신호로 줄 세워 위쪽 몫과 아래쪽 몫을 똑같은 비중으로 사서 다음 갈아타는
    날까지 들고 있는다. 그 사이 달 끝마다 값을 적는다
  · 거래 비용 — 갈아탈 때 판 몫 + 산 몫에 한쪽 비용률을 곱한다(처음에는 산 몫만). 들고 있는 종목의 비중을 다시
    똑같이 맞추는 작은 거래는 뺀다
  · 시세가 끊긴 종목은 마지막 종가로 들고 있는다(현금처럼)
  · 배당은 뺀 주가만 — 배당을 많이 주는 종목(대개 낮은 변동성 쪽)에 조금 불리하다
  · 종목 묶음은 '오늘' 목록이다(생존 편향) — 그사이 떨어져 나간 종목이 없어 결과가 실제보다 좋게 나온다

이 파일은 숫자만 다룬다(받기·담아 두기는 routes/backtest).
"""
from __future__ import annotations

import math
from typing import NamedTuple, Optional

from app.core.느린모듈 import np
from app.services.market.bars import 종가정리

#: 1년(거래일) — 변동성·52주 고점을 재는 길이
연일수 = 252
#: 갈아타는 날 줄 세울 종목이 이보다 적으면 그날은 갈아타지 않는다(처음이면 그날부터 시작하지 않는다)
최소종목 = 5
#: 고를 몫 · 갈아타는 주기(달)
몫들 = (0.1, 0.2, 0.3)
주기달 = {"monthly": 1, "quarterly": 3}

#: 팩터 — 열쇠 → (이름, 화면 설명). 신호가 클수록 '위쪽' 이다
팩터들 = {
    "mom_12_1": ("모멘텀(12-1)", "지난 12개월 많이 오른 종목(최근 1개월은 빼고)"),
    "mom_6_1": ("모멘텀(6-1)", "지난 6개월 많이 오른 종목(최근 1개월은 빼고)"),
    "high_52w": ("52주 고점 근처", "종가가 52주 최고가에 가까운 종목"),
    "low_vol": ("낮은 변동성", "지난 1년 하루하루 덜 출렁인 종목"),
    "reversal_1m": ("단기 반전", "지난 1개월 많이 내린 종목"),
}


class 종목달(NamedTuple):
    """한 종목의 달 끝 값들 — 달('YYYY-MM') 차례"""
    달들: list
    날: list
    종가: np.ndarray
    #: 연 변동성 — 그날까지 252 거래일의 하루 로그 수익 표준편차 × √252. 모자라면 nan
    변동성: np.ndarray
    #: 그날까지 252 거래일의 최고 종가. 모자라면 nan
    고점: np.ndarray


def 달표(봉들: Optional[list]) -> Optional[종목달]:
    """일봉 → 달 끝 값들. 종가가 30일이 안 되면 None. 일봉 전체를 들고 있지 않으려고(종목 수백 개를 한꺼번에 받는다)
    받는 대로 이것만 남긴다"""
    날들, C = 종가정리(봉들)
    if len(날들) < 30:
        return None
    r = np.diff(np.log(C))
    끝자리: dict = {}
    for i, d in enumerate(날들):
        끝자리[d[:7]] = i
    달들 = sorted(끝자리)
    자리 = [끝자리[m] for m in 달들]
    변동 = np.array([float(np.std(r[i - 연일수: i]) * math.sqrt(연일수)) if i >= 연일수 else np.nan for i in 자리])
    고점 = np.array([float(C[i - 연일수 + 1: i + 1].max()) if i >= 연일수 - 1 else np.nan for i in 자리])
    return 종목달(달들, [날들[i] for i in 자리], C[자리].astype(float), 변동, 고점)


def _달더하기(달: str, n: int) -> str:
    y, m = int(달[:4]), int(달[5:7])
    k = y * 12 + (m - 1) + n
    return f"{k // 12:04d}-{k % 12 + 1:02d}"


def _앞으로채움(a: np.ndarray) -> np.ndarray:
    """열마다 nan 을 앞의 값으로(처음 값 앞은 nan 그대로)"""
    out = a.copy()
    for t in range(1, len(out)):
        빈 = np.isnan(out[t])
        out[t, 빈] = out[t - 1, 빈]
    return out


def 신호(팩터: str, P: np.ndarray, V: np.ndarray, H: np.ndarray, t: int) -> np.ndarray:
    """t 번째 달 끝의 신호(종목마다, 클수록 위쪽) — 셀 수 없으면 nan. P·V·H 는 달 × 종목(앞으로 채운 것)"""
    nan = np.full(P.shape[1], np.nan)
    with np.errstate(invalid="ignore", divide="ignore"):
        if 팩터 == "mom_12_1":
            return P[t - 1] / P[t - 12] - 1 if t >= 12 else nan
        if 팩터 == "mom_6_1":
            return P[t - 1] / P[t - 6] - 1 if t >= 6 else nan
        if 팩터 == "high_52w":
            return P[t] / H[t]
        if 팩터 == "low_vol":
            return -V[t]
        if 팩터 == "reversal_1m":
            return -(P[t] / P[t - 1] - 1) if t >= 1 else nan
    raise ValueError(f"모르는 팩터: {팩터}")


def 보일값(팩터: str, 값: float) -> float:
    """화면에 보일 신호 값 — 반전·낮은 변동성은 부호를 되돌린다(지난 1개월 수익 · 연 변동성)"""
    return -값 if 팩터 in ("low_vol", "reversal_1m") else 값


def _고르기(값: np.ndarray, 몫: float) -> "tuple[list, list, list] | None":
    """(위쪽, 아래쪽, 전부) 종목 자리 — 줄 세울 종목이 최소종목보다 적으면 None. 같은 값이면 앞 자리가 먼저"""
    된 = np.flatnonzero(np.isfinite(값))
    if len(된) < 최소종목:
        return None
    k = max(1, int(round(몫 * len(된))))
    차례 = 된[np.argsort(-값[된], kind="stable")]
    return list(차례[:k]), list(차례[::-1][:k]), list(된)


def _바꾼몫(앞: "set | None", 새: set) -> float:
    """판 몫 + 산 몫(비중 기준) — 처음이면 산 몫 1"""
    if not 앞:
        return 1.0
    return len(앞 - 새) / len(앞) + len(새 - 앞) / len(새)


def _성적(값들: np.ndarray, 달수: int) -> dict:
    r = 값들[1:] / 값들[:-1] - 1
    해 = 달수 / 12
    연 = (값들[-1] / 값들[0]) ** (1 / 해) - 1 if 해 > 0 else 0.0
    변 = float(np.std(r) * math.sqrt(12)) if len(r) else 0.0
    낙 = float((값들 / np.maximum.accumulate(값들) - 1).min())
    return {"total": round(float(값들[-1] / 값들[0] - 1), 4), "cagr": round(float(연), 4),
            "vol": round(변, 4), "mdd": round(낙, 4),
            "sharpe": round(float(np.mean(r) * 12 / 변), 2) if 변 > 0 else None}


def 굴리기(표들: dict, 팩터: str, 몫: float = 0.2, 주기: str = "monthly", 비용: float = 0.0,
          시작: str = "0000-00-00", 끝: str = "9999-99-99") -> dict:
    """표들: 종목 → 종목달. 비용은 한쪽 비율(0.0015 = 0.15%). 시작·끝은 'YYYY-MM-DD'.
    {"curve", "stats", "versus", "years", "picks", "months", "rebalances", "avg_eligible", "avg_picked", "symbols_used"}
    셀 만큼 자료가 없으면 ValueError(까닭)"""
    if 팩터 not in 팩터들:
        raise ValueError(f"모르는 팩터: {팩터}")
    표들 = {s: x for s, x in 표들.items() if x is not None and len(x.달들)}
    if not 표들:
        raise ValueError("시세를 받은 종목이 없어요")
    종목들 = sorted(표들)
    처음달 = min(x.달들[0] for x in 표들.values())
    끝달 = max(x.달들[-1] for x in 표들.values())
    달들 = [처음달]
    while 달들[-1] < 끝달:
        달들.append(_달더하기(달들[-1], 1))
    자리 = {m: t for t, m in enumerate(달들)}
    T, N = len(달들), len(종목들)
    P, V, H = (np.full((T, N), np.nan) for _ in range(3))
    날: list = [""] * T
    for j, s in enumerate(종목들):
        x = 표들[s]
        t = [자리[m] for m in x.달들]
        P[t, j], V[t, j], H[t, j] = x.종가, x.변동성, x.고점
        for k, m in zip(t, x.날):
            날[k] = max(날[k], m)
    # 그달에 실제로 거래된 종목만 새로 산다 — 시세가 끊긴(거래 정지·상장 폐지) 종목을 마지막 값으로 고르면 안 된다
    살아 = np.isfinite(P)
    # 들고 있던 종목은 거래가 없던 달에도 앞의 값으로 — 자료가 끝난 종목은 마지막 종가로 들고 있는다
    P, V, H = _앞으로채움(P), _앞으로채움(V), _앞으로채움(H)
    for t in range(1, T):
        날[t] = 날[t] or 날[t - 1]

    def 그날신호(t: int) -> np.ndarray:
        return np.where(살아[t], 신호(팩터, P, V, H, t), np.nan)

    쓸달 = [t for t in range(T) if 날[t] and 시작 <= 날[t] <= 끝]
    if not 쓸달:
        raise ValueError("고른 기간에 시세가 없어요")
    간격 = 주기달[주기]
    # 첫 갈아타는 날 — 줄 세울 종목이 모자라면 다음 달로
    t0 = next((t for t in 쓸달 if _고르기(그날신호(t), 몫)), None)
    if t0 is None:
        raise ValueError("팩터를 셀 만큼 지난 시세가 있는 종목이 모자라요(1년 넘게 필요해요)")
    마지막 = 쓸달[-1]
    if 마지막 - t0 < 12:
        raise ValueError("팩터를 셀 수 있는 기간이 1년이 안 돼요 — 기간을 늘려 주세요")

    묶음 = ("top", "bottom", "all")
    값 = {g: [1.0] for g in 묶음}
    들고 = {g: None for g in 묶음}                  # (종목 자리 목록, 산 날의 종가, 산 날의 값)
    앞모음 = {g: None for g in 묶음}
    비용합 = {g: 0.0 for g in 묶음}
    바꾼 = []
    갈아탄 = 0
    셈수, 고른수 = [], []
    썼던: set = set()
    for t in range(t0, 마지막 + 1):
        if t > t0:
            for g in 묶음:
                들, 산값, 기준 = 들고[g]
                값[g].append(기준 * float(np.mean(P[t, 들] / 산값)))
        if (t - t0) % 간격 == 0 and t < 마지막:
            골라 = _고르기(그날신호(t), 몫)
            if 골라 is None:
                continue                              # 줄 세울 종목이 모자라면 들던 것을 그대로
            갈아탄 += 1
            썼던 |= set(골라[2])
            셈수.append(len(골라[2]))
            고른수.append(len(골라[0]))
            for g, 들 in zip(묶음, 골라):
                새 = set(들)
                몫바꿈 = _바꾼몫(앞모음[g], 새)
                if g == "top" and 앞모음[g]:
                    바꾼.append(len(새 - 앞모음[g]) / len(새))
                깎 = 비용 * 몫바꿈
                비용합[g] += 깎
                앞모음[g] = 새
                # 그날 값(갈아타기 전)은 그대로 적고, 새로 산 것은 비용을 뺀 돈으로 — 비용은 다음 달 수익에 든다
                들고[g] = (들, P[t, 들].copy(), 값[g][-1] * (1 - 깎))

    곡선 = [{"date": 날[t], "top": round(값["top"][i] * 100, 2), "bottom": round(값["bottom"][i] * 100, 2),
            "all": round(값["all"][i] * 100, 2)} for i, t in enumerate(range(t0, 마지막 + 1))]
    달수 = 마지막 - t0
    배열 = {g: np.array(값[g]) for g in 묶음}
    성적 = {g: _성적(배열[g], 달수) for g in 묶음}
    해 = 달수 / 12

    # 해마다 — 달 수익을 그 달 끝이 든 해로 묶는다(첫 해·마지막 해는 몇 달뿐일 수 있다)
    해들: dict = {}
    for i in range(1, len(곡선)):
        y = 곡선[i]["date"][:4]
        for g in 묶음:
            해들.setdefault(y, {h: 1.0 for h in 묶음})[g] *= 배열[g][i] / 배열[g][i - 1]
    해표 = [{"year": int(y), **{g: round(float(v[g]) - 1, 4) for g in 묶음},
            "months": sum(1 for c in 곡선[1:] if c["date"][:4] == y)} for y, v in sorted(해들.items())]

    위r = 배열["top"][1:] / 배열["top"][:-1] - 1
    전r = 배열["all"][1:] / 배열["all"][:-1] - 1
    반 = len(위r) // 2

    def _연(r) -> float:
        return float(np.prod(1 + r) ** (12 / len(r)) - 1) if len(r) else 0.0

    versus = {
        "excess": round(성적["top"]["cagr"] - 성적["all"]["cagr"], 4),
        "excess_bottom": round(성적["bottom"]["cagr"] - 성적["all"]["cagr"], 4),
        "months_won": round(float(np.mean(위r > 전r)), 4),
        "years_won": sum(1 for x in 해표 if x["top"] > x["all"]),
        "years": len(해표),
        "first_half": round(_연(위r[:반]) - _연(전r[:반]), 4),
        "second_half": round(_연(위r[반:]) - _연(전r[반:]), 4),
        "turnover": round(float(np.mean(바꾼)), 4) if 바꾼 else 0.0,
        "cost_drag": round(비용합["top"] / 해, 4) if 해 > 0 else 0.0,
    }

    # 지금 신호로 고르면 — 마지막 달 끝(오늘까지의 종가)
    지금신호 = 그날신호(마지막)
    지금 = _고르기(지금신호, 몫)
    picks = {"date": 날[마지막], "items": [
        {"symbol": 종목들[j], "value": round(보일값(팩터, float(지금신호[j])), 4)} for j in (지금[0] if 지금 else [])]}

    return {
        "curve": 곡선, "stats": 성적, "versus": versus, "years": 해표, "picks": picks,
        "months": 달수, "rebalances": 갈아탄,
        "avg_eligible": round(float(np.mean(셈수)), 1) if 셈수 else 0.0,
        "avg_picked": round(float(np.mean(고른수)), 1) if 고른수 else 0.0,
        #: 한 번이라도 줄 세운(그날 신호가 있던) 종목 수
        "symbols_used": len(썼던),
    }
