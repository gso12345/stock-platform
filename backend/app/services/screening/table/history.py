"""원천(SEC·DART·KRX)에서 낸 4년 흐름과 성장률."""
from __future__ import annotations

import math

from app.core.lazy_modules import np, pd

from .cells import _글자, _나눔, _목록, _수
from .columns import 흐름해수

#: 원천 줄의 흐름 목록(해들·값들) → 해마다 숫자 칸('rev@2024') — (해들 칸, 값들 칸, 숫자 칸 머리)
_흐름목록 = {
    "us_sec": (("fin_years", "rev_hist", "rev"), ("fin_years", "eps_hist", "eps"), ("fin_years", "ni_hist", "ni")),
    "us_fin": (("fin_years", "rev_hist", "rev"), ("fin_years", "ni_hist", "ni")),
    "kr_dart": (("rev_years", "rev_hist", "rev"),),
    "kr_krx": (("eps_years", "eps_hist", "eps"),),
    # 네이버 연간 실적 — DART 키가 없고 KRX 가 로그인을 요구하는 동안 국내 흐름은 여기서 온다
    "kr_naver": (("rev_years", "rev_hist", "rev"), ("eps_years", "eps_hist", "eps")),
}
#: 4년 흐름을 내는 원천 — 시장 → (매출 원천들, EPS 원천들). 앞 원천에 없는 종목·해만 뒤 원천으로
_흐름원천 = {"US": (("us_sec",), ("us_sec",)), "KR": (("kr_dart", "kr_naver"), ("kr_krx", "kr_naver"))}


def 원천표(칸: str, 줄들: dict) -> pd.DataFrame | None:
    """원천 줄들({종목: {칸: 값}}) → 표. 흐름 목록(해들·값들)은 해마다 숫자 칸('rev@2024')으로 편다 —
    종목마다 목록을 들면 7천 줄에 몇 MB 이고, 표를 합칠 때도 줄마다 파이썬으로 돌아 느리다"""
    if not 줄들:
        return None
    펴기 = _흐름목록.get(칸)
    if 펴기:
        펼친: dict[str, dict] = {}
        for sym, 줄 in 줄들.items():
            줄 = dict(줄)
            for 해칸, 값칸, 머리 in 펴기:
                해들, 값들 = _목록(줄.get(해칸)), _목록(줄.pop(값칸, None))
                if 해들 and 값들 and len(해들) == len(값들):
                    for y, v in zip(해들, 값들):
                        if isinstance(v, (int, float)) and math.isfinite(v):
                            줄[f"{머리}@{int(y)}"] = float(v)
            for 해칸, _값칸, _머리 in 펴기:
                줄.pop(해칸, None)
            펼친[sym] = 줄
        줄들 = 펼친
    return pd.DataFrame.from_dict(줄들, orient="index")


def _해마다(df: pd.DataFrame | None, 머리: str, idx: pd.Index) -> dict[int, np.ndarray]:
    """원천 표의 해마다 숫자 칸 → {해: 값 배열(idx 차례, 모르면 NaN)}"""
    if df is None:
        return {}
    return {int(c.split("@", 1)[1]): pd.to_numeric(df[c], errors="coerce").reindex(idx).to_numpy(dtype=float)
            for c in df.columns if isinstance(c, str) and c.startswith(머리 + "@")}


def _국내재무(df: pd.DataFrame | None, idx: pd.Index, 시총: pd.Series, 비율칸: bool = False) -> dict:
    """국내 재무 원천 한 벌(DART · 네이버 연간 실적) → 칸들. 네이버는 ROE·부채비율을 낸 값으로 준다(비율칸)"""
    if df is None:
        return {}
    매출, 순이익, 자본 = _수(df, "revenue", idx), _수(df, "net_income", idx), _수(df, "equity", idx)
    return {
        "revenue": 매출, "earnings": 순이익,
        "operating_margin": _나눔(_수(df, "op_income", idx), 매출, 100),
        "profit_margin": _나눔(순이익, 매출, 100),
        "roe": _수(df, "roe", idx) if 비율칸 else _나눔(순이익, 자본, 100),
        "roa": None if 비율칸 else _나눔(순이익, _수(df, "assets", idx), 100),
        "debt_ratio": _수(df, "debt_ratio", idx) if 비율칸 else _나눔(_수(df, "liabilities", idx), 자본, 100),
        "ps_ratio": _나눔(시총, 매출),
    }


def _해마다_합침(원천: dict, 원들: tuple[str, ...], 머리: str, idx: pd.Index) -> dict[int, np.ndarray]:
    """여러 원천의 해마다 값 — 앞 원천에 없는 종목·해만 뒤 원천으로(DART 에 세 해, 네이버에 네 해면 네 해)"""
    합: dict[int, np.ndarray] = {}
    for 원 in 원들:
        for y, a in _해마다(원천.get(원), 머리, idx).items():
            합[y] = a if y not in 합 else np.where(np.isnan(합[y]), a, 합[y])
    return 합


def 원천_흐름(시장: str, idx: pd.Index, 원천: dict) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """원천에서 낸 4년 흐름 → (끝해[줄], 매출[줄, 4], EPS[줄, 4], 순이익[줄, 4]). 네 해는 끝해(그 종목에 매출이나
    EPS 가 있는 마지막 해)에서 거슬러 이어진 해이고 오래된 해부터, 모르면 NaN. 값이 하나도 없는 종목은 끝해가 NaN
      미국  SEC — 매출·EPS·순이익 모두 frames 의 네 해(순이익은 EPS 가 없는 회사의 EPS 흐름을 어림하는 데만)
      국내  DART — 사업보고서의 당기·전기·전전기 매출, KRX — 해마다 같은 날 지표의 EPS"""
    n = len(idx)
    빈 = (np.full(n, np.nan), np.full((n, 흐름해수), np.nan), np.full((n, 흐름해수), np.nan),
         np.full((n, 흐름해수), np.nan))
    if 시장 not in _흐름원천:
        return 빈
    매출원들, eps원들 = _흐름원천[시장]
    매출, eps = _해마다_합침(원천, 매출원들, "rev", idx), _해마다_합침(원천, eps원들, "eps", idx)
    순익 = _해마다_합침(원천, ("us_sec",), "ni", idx) if 시장 == "US" else {}
    if not 매출 and not eps:
        return 빈
    # 앞에 빈 해를 붙여 둔다 — 어느 종목이든 끝해에서 거슬러 네 칸이 늘 들어간다
    해들 = list(range(min([*매출, *eps]) - 흐름해수 + 1, max([*매출, *eps]) + 1))
    M, E, N = (np.full((n, len(해들)), np.nan) for _ in range(3))
    for j, y in enumerate(해들):
        if y in 매출:
            M[:, j] = 매출[y]
        if y in eps:
            E[:, j] = eps[y]
        if y in 순익:
            N[:, j] = 순익[y]
    있음 = ~(np.isnan(M) & np.isnan(E))
    마지막 = len(해들) - 1 - np.argmax(있음[:, ::-1], axis=1)
    창 = 마지막[:, None] + np.arange(1 - 흐름해수, 1)[None, :]
    끝해 = np.where(있음.any(axis=1), np.asarray(해들, dtype=float)[마지막], np.nan)
    return (끝해, np.take_along_axis(M, 창, axis=1), np.take_along_axis(E, 창, axis=1),
            np.take_along_axis(N, 창, axis=1))


def _연평균(값: np.ndarray) -> np.ndarray:
    """[줄, 4] → 3년 전 → 마지막 해 연평균 성장률(%). 어느 한쪽이라도 없거나 0 이하면 NaN
    (yf_service._연평균성장 과 같은 식)"""
    처음, 끝 = 값[:, 0], 값[:, -1]
    with np.errstate(invalid="ignore", divide="ignore"):
        r = np.round(((끝 / 처음) ** (1 / 3) - 1) * 100, 1)
    return np.where((처음 > 0) & (끝 > 0), r, np.nan)


def _전년대비(지금, 전) -> np.ndarray | None:
    """(지금 − 전) ÷ |전| × 100 — quant_score.collect_quant_metrics 가 재무제표로 내는 성장률과 같은 식"""
    if 지금 is None or 전 is None:
        return None
    지금, 전 = np.asarray(지금, dtype=float), np.asarray(전, dtype=float)
    with np.errstate(invalid="ignore", divide="ignore"):
        v = np.round((지금 - 전) / np.abs(전) * 100, 2)
    return np.where(np.isfinite(v) & (전 != 0), v, np.nan)


def _흐름_엮기(끝: int, r: dict) -> dict:
    """표의 해마다 숫자 칸(_rev0…_eps3) → {fin_years, rev_hist, eps_hist}. 앞쪽의 빈 해만 뺀다
    (가운데를 빼면 '3년 전' 이 4년 전이 된다 — yf_service.연간흐름 과 같다)"""
    def 값(v, 자리):
        if not isinstance(v, (int, float)) or not math.isfinite(v):
            return None
        return int(round(float(v))) if 자리 is None else round(float(v), 자리)
    매출 = [값(r.get(f"_rev{i}"), None) for i in range(흐름해수)]
    eps = [값(r.get(f"_eps{i}"), 2) for i in range(흐름해수)]
    시작 = next((i for i in range(흐름해수) if 매출[i] is not None or eps[i] is not None), None)
    if 시작 is None:
        return {}
    return {"fin_years": list(range(끝 - 흐름해수 + 1 + 시작, 끝 + 1)),
            "rev_hist": 매출[시작:], "eps_hist": eps[시작:]}


def _흐름_달러로(칸들: dict, idx: pd.Index, 환율표: pd.DataFrame | None) -> None:
    """야후 줄의 4년 흐름이 장부 돈(TSMC 대만 달러)이면 지금 환율로 시세 돈(달러)으로 바꾼다 — 사용자: "스크리닝
    TSMC가 대만달러로 나와". 해마다 그해 환율이 아니라 지금 환율로 바꾸므로 성장률은 장부 돈의 성장률 그대로다.
    환율을 모르는 돈은 그대로 둔다(fin_currency 도 장부 돈 그대로 — 화면이 그 돈으로 적는다). 바꾼 줄은 fin_fx 에
    원래 돈을 남긴다(화면 설명)"""
    장부 = 칸들.get("fin_currency")
    if 장부 is None or 환율표 is None or "usd" not in 환율표.columns:
        return
    달러 = pd.to_numeric(환율표["usd"], errors="coerce").to_dict()
    시세 = 칸들.get("currency")
    시세돈 = 시세.reindex(idx).tolist() if 시세 is not None else [None] * len(idx)
    바꿈: dict[str, str] = {}
    for s, 장, 시 in zip(idx, 장부.reindex(idx).tolist(), 시세돈):
        r = 달러.get(장) if isinstance(장, str) and 장 != "USD" else None
        if r is None or not (r > 0) or (isinstance(시, str) and 시 != "USD"):
            continue
        for 칸, 자리 in (("rev_hist", None), ("eps_hist", 2)):
            v = _목록(칸들[칸].get(s)) if 칸 in 칸들 else None
            if v is not None:
                칸들[칸].at[s] = [None if not isinstance(x, (int, float)) or not math.isfinite(x)
                                 else (int(round(x * r)) if 자리 is None else round(x * r, 자리)) for x in v]
                바꿈[s] = 장
    if 바꿈:
        칸들["fin_currency"] = 장부.copy()
        칸들["fin_currency"].loc[list(바꿈)] = "USD"
        칸들["fin_fx"] = pd.Series(바꿈, dtype=object).reindex(idx)
        # 야후의 해마다 EPS 는 원주 1주의 값이다(ADR 1주와 다를 수 있다) — 시세 1주로 맞출 근거가 없어 그대로 두고 적는다
        칸들["eps_basis"] = pd.Series({s: "ordinary" for s in 바꿈}, dtype=object).reindex(idx)


def _원천_흐름_설명(칸들: dict, idx: pd.Index, 원천줄: pd.Series, sec: pd.DataFrame | None,
                 배율: pd.Series | None, 어림eps: np.ndarray | None = None) -> None:
    """원천(SEC)의 흐름을 쓰는 줄의 설명 칸 — 해외 상장사의 값을 달러로 바꿨으면 원래 돈(fin_fx), EPS 흐름을 시세
    1주로 못 맞췄으면(시가총액·순이익을 몰라) 원주 1주 기준(eps_basis 'ordinary'), 순이익 ÷ 지금 주식 수로 어림했으면
    'implied'. 야후 흐름에서 온 설명은 지운다"""
    원래돈 = _글자(sec, "fin_fx", idx)
    외국 = _수(sec, "foreign", idx)
    if 원래돈 is not None or "fin_fx" in 칸들:
        있던 = 칸들.get("fin_fx", pd.Series(None, index=idx, dtype=object))
        새것 = 원래돈 if 원래돈 is not None else pd.Series(None, index=idx, dtype=object)
        칸들["fin_fx"] = 있던.astype(object).where(~원천줄, 새것)
    if 외국 is not None or "eps_basis" in 칸들:
        맞춤 = 배율.notna() if 배율 is not None else pd.Series(False, index=idx)
        못맞춤 = 원천줄 & (외국.fillna(0) > 0 if 외국 is not None else False) & ~맞춤
        있던 = 칸들.get("eps_basis", pd.Series(None, index=idx, dtype=object)).astype(object)
        칸들["eps_basis"] = 있던.where(~원천줄, None).where(~못맞춤, "ordinary")
    if 어림eps is not None and 어림eps.any():
        있던 = 칸들.get("eps_basis", pd.Series(None, index=idx, dtype=object)).astype(object)
        칸들["eps_basis"] = 있던.where(~(원천줄 & pd.Series(어림eps, index=idx)), "implied")
