"""칸 다루기 — 숫자로 읽기, 앞의 것이 비었을 때만 뒤의 것, 나누기."""
from __future__ import annotations

from app.core.lazy_modules import np, pd


def _틀(줄들: list[dict]) -> pd.DataFrame:
    """줄 목록 → 종목(symbol)을 열쇠로 한 표. 같은 종목이 둘이면 앞의 것"""
    if not 줄들:
        return pd.DataFrame(index=pd.Index([], name="symbol", dtype=object))
    df = pd.DataFrame.from_records(줄들)
    if "symbol" not in df.columns:
        return pd.DataFrame(index=pd.Index([], name="symbol", dtype=object))
    df = df[df["symbol"].notna()].drop_duplicates("symbol", keep="first")
    return df.set_index("symbol")


def _수(df: pd.DataFrame | None, 칸: str, idx: pd.Index) -> pd.Series | None:
    if df is None or 칸 not in df.columns:
        return None
    return pd.to_numeric(df[칸], errors="coerce").reindex(idx)


def _먼저(idx: pd.Index, *들: "pd.Series | None", 숫자: bool = True) -> pd.Series:
    """앞의 것이 비었을 때만 뒤의 것. 글자 칸은 빈 글자도 빈 것으로 본다"""
    out = pd.Series(np.nan if 숫자 else None, index=idx, dtype=float if 숫자 else object)
    for s in 들:
        if s is None:
            continue
        s = s.reindex(idx)
        if not 숫자:
            s = s.where(s.map(lambda v: isinstance(v, str) and bool(v.strip())), None)
        out = out.where(out.notna(), s)
    return out


def _글자(df: pd.DataFrame | None, 칸: str, idx: pd.Index, 바꿈=None) -> pd.Series | None:
    """글자 칸. 바꿈(번역 따위)은 서로 다른 값마다 한 번만 부른다 — 7천 줄에 업종은 열몇 가지다"""
    if df is None or 칸 not in df.columns:
        return None
    s = df[칸].reindex(idx)
    if not 바꿈:
        return s
    return s.map({v: 바꿈(v) for v in s.dropna().unique()})


def _나눔(위: pd.Series | None, 아래: pd.Series | None, 곱: float = 1.0, 양수만: bool = True):
    """위 ÷ 아래 × 곱. 아래가 0 이하(양수만)거나 모르면 모름"""
    if 위 is None or 아래 is None:
        return None
    아래 = 아래.where(아래 > 0) if 양수만 else 아래.where(아래 != 0)
    return (위 / 아래 * 곱).round(2)


def _목록(v) -> list | None:
    return list(v) if isinstance(v, (list, tuple, np.ndarray)) and len(v) else None
