"""스크리닝 표 — 거르기·세우기는 배열로, 화면에 보낼 한 쪽만 dict 로."""
from __future__ import annotations

import math
import re
import time

from app.core.lazy_modules import np, pd
from app.services.screening.names_ko import 나라_이름, 산업_이름

from .blanks import 까닭들
from .columns import (
    _정수칸,
    달수칸,
    물음칸,
    배수칸,
    성장칸,
    업종_한글,
    음수없는칸,
    잠식칸,
    장부돈칸,
    최근칸,
    호가이익칸,
)
from .history import _흐름_엮기


class 스크리닝표:
    """한 시장의 전 종목 표. 만든 뒤에는 바꾸지 않는다 — 새로 만들어 갈아 끼운다"""

    def __init__(self, df: pd.DataFrame, 기초수: int = 0, 만든때: float | None = None,
                 시총바꿈: dict[str, str] | None = None, 시장: str = ""):
        self.df = df
        self.시장 = 시장
        self.기초수 = 기초수
        self.만든때 = 만든때 or time.time()
        #: 시가총액을 달러로 바로잡은 해외 회사 → 까닭(바꾼 돈 또는 '닻') — 대시보드 해외 순위가 같은 값을 쓴다
        self.시총바꿈 = dict(시총바꿈 or {})
        self._고를값 = None

    def __len__(self) -> int:
        return len(self.df)

    def 고를값들(self) -> dict:
        """국가·섹터·산업·거래소 조건에 내놓을 값들 — 그 시장 전체에 실제로 있는 것만, 가나다(ABC)순"""
        if self._고를값 is None:
            self._고를값 = {
                k: (sorted({v for v in self.df[k].tolist() if isinstance(v, str) and v})
                    if k in self.df.columns else [])
                for k in ("country", "sector", "industry", "exchange")}
        return self._고를값

    def _거름(self, filters: dict, q: str) -> np.ndarray:
        df = self.df
        고름 = np.ones(len(df), dtype=bool)
        for 칸, 조건 in (filters or {}).items():
            if 칸 not in df.columns:
                return np.zeros(len(df), dtype=bool)        # 모르는 값 — 아무도 못 지난다
            값 = df[칸]
            if "eq" in 조건:
                # 업종·나라는 한글로 바꿔 담는다 — 예전에 영문('Technology')으로 저장해 둔 보기도
                # 같은 번역을 거쳐 맞춘다(안 그러면 저장한 보기가 조용히 0개가 된다)
                바꿈 = {"sector": 업종_한글, "country": 나라_이름, "industry": 산업_이름}.get(칸)
                목표 = 바꿈(조건["eq"]) if 바꿈 else 조건["eq"]
                고름 &= (값 == 목표).to_numpy(dtype=bool)
                continue
            수 = _견줄값(df, 칸)
            맞음 = ~np.isnan(수)                             # 값이 없으면 조건을 통과시키지 않는다
            if "min" in 조건:
                맞음 &= 수 >= 조건["min"]
            if "max" in 조건:
                맞음 &= 수 <= 조건["max"]
            고름 &= 맞음
        말들 = [m for m in (re.sub(r"\s+", "", 조각).lower() for 조각 in re.split(r"[,，]", q or "")) if m]
        if 말들 and "_찾기" in df.columns:
            글 = df["_찾기"]
            맞음 = np.zeros(len(df), dtype=bool)
            for m in 말들:
                맞음 |= 글.str.contains(m, regex=False).to_numpy(dtype=bool)
            고름 &= 맞음
        return 고름

    def 보일줄(self, 종목: str) -> dict | None:
        """한 종목의 줄 — 결과(목록)와 같은 꼴: 0 이하인 배수를 빼고 빈 칸의 까닭(why)을 붙인다. 없으면 None"""
        if 종목 not in self.df.index:
            return None
        return _화면줄({"symbol": 종목, **self.df.loc[종목].to_dict()}, self.시장)

    def 한줄(self, 종목: str) -> dict | None:
        """한 종목의 값 그대로(0 이하인 배수까지) + 퀀트와 종목 화면이 보는 안쪽 칸(성장칸·최근칸·호가이익칸·잠식칸·물음칸·달수칸·장부돈칸). 없으면 None"""
        if 종목 not in self.df.index:
            return None
        r = {"symbol": 종목, **self.df.loc[종목].to_dict()}
        줄 = _줄(r)
        for k in (*성장칸, 최근칸, 호가이익칸, 잠식칸, 물음칸, 달수칸):
            v = r.get(k)
            if isinstance(v, (int, float)) and math.isfinite(v):
                줄[k] = float(v)
        if isinstance(돈 := r.get(장부돈칸), str):
            줄[장부돈칸] = 돈
        return 줄

    def 결과(self, filters: dict, q: str, 세울칸: str, 내림: bool, 앞: int, 몇: int) -> tuple[list[dict], int]:
        """거르고 세운 뒤 앞(offset)부터 몇(limit) 줄. 값 없는 종목은 오름·내림 어느 쪽이든 맨 뒤
        (예전엔 없는 값을 0 으로 쳐서, PER 낮은 순이면 PER 모르는 적자 기업이 1등부터 깔렸다)"""
        고름 = self._거름(filters, q)
        if "_숨김" in self.df.columns:
            # 한 회사의 다른 종류(GOOG·BRK-A …) — 대표 줄 하나로 보인다(한줄 은 그대로 찾는다)
            고름 &= ~self.df["_숨김"].fillna(False).to_numpy(dtype=bool)
        자리 = np.flatnonzero(고름)
        if 세울칸 in self.df.columns and len(자리):
            값 = _견줄값(self.df, 세울칸)[자리]
            있음 = ~np.isnan(값)
            순서 = np.argsort(-값[있음] if 내림 else 값[있음], kind="stable")
            자리 = np.concatenate([자리[있음][순서], 자리[~있음]])
        쪽 = self.df.iloc[자리[앞:앞 + 몇]].reset_index()
        return [_화면줄(r, self.시장) for r in 쪽.to_dict("records")], len(자리)


def _견줄값(df: pd.DataFrame, 칸: str) -> np.ndarray:
    """거르고 세울 숫자 — 0 이하인 배수(적자 회사의 EV/EBITDA …)와 음수 부채비율은 없는 값이다(columns.배수칸·음수없는칸)"""
    수 = pd.to_numeric(df[칸], errors="coerce").to_numpy(dtype=float)
    return np.where(수 > 0, 수, np.nan) if 칸 in 배수칸 else np.where(수 >= 0, 수, np.nan) if 칸 in 음수없는칸 else 수


def _셀수없나(칸: str, v) -> bool:
    return isinstance(v, (int, float)) and (v <= 0 if 칸 in 배수칸 else v < 0 and 칸 in 음수없는칸)


def 배수_가림(줄: dict) -> dict:
    """0 이하인 배수와 음수 부채비율을 뺀 새 줄 — 화면에 보낼 때만. 퀀트는 그것도 본다(낮을수록 좋은 지표라 적자가 1등이 되지 않게
    0점을 준다)"""
    return {칸: v for 칸, v in 줄.items() if not _셀수없나(칸, v)}


def _화면줄(r: dict, 시장: str) -> dict:
    줄 = 배수_가림(_줄(r))
    if 까닭 := 까닭들(r, 줄, ETF=시장 == "ETF"):
        줄["why"] = 까닭
    return 줄


def _줄(r: dict) -> dict:
    out = {}
    끝 = r.get("_흐름끝")
    if isinstance(끝, float) and math.isfinite(끝):
        out.update(_흐름_엮기(int(끝), r))
    for k, v in r.items():
        if k.startswith("_") or v is None:
            continue
        if isinstance(v, float):
            if not math.isfinite(v):
                continue
            if k in _정수칸:
                v = int(round(v))
        elif isinstance(v, (np.floating, np.integer)):
            v = v.item()
            if isinstance(v, float) and not math.isfinite(v):
                continue
        out[k] = v
    return out
