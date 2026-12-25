"""원천(SEC·DART·KRX)에서 낸 4년 흐름과 성장률."""
from __future__ import annotations

import math

from app.core.lazy_modules import np, pd

from .cells import _글자, _목록, _수
from .columns import 흐름해수

#: 원천 줄의 흐름 목록(해들·값들) → 해마다 숫자 칸('rev@2024') — (해들 칸, 값들 칸, 숫자 칸 머리)
_흐름목록 = {
    "us_sec": (("fin_years", "rev_hist", "rev"), ("fin_years", "eps_hist", "eps"), ("fin_years", "ni_hist", "ni")),
    "us_fin": (("fin_years", "rev_hist", "rev"), ("fin_years", "ni_hist", "ni")),
    "kr_fin": (("fin_years", "rev_hist", "rev"), ("fin_years", "ni_hist", "ni")),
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


def 덮어쓴표(옛: pd.DataFrame | None, 새: pd.DataFrame) -> pd.DataFrame:
    """돌아가며 받는 원천 — 이번에 받은 줄(새)로 갈아 끼운 표. 새 표에 없는 종목은 옛 줄 그대로, 칸은 둘을 합친 것.
    칸마다 배열로 잇는다(줄마다 dict 를 들고 있으면 3천 종목에 14~30MB 다 — 표로 들면 1~2MB)"""
    if 옛 is None or not len(옛):
        return 새
    남은 = 옛.loc[~옛.index.isin(새.index)]

    def 배열(df: pd.DataFrame, 칸: str, 글자: bool) -> np.ndarray:
        if 칸 not in df.columns:
            return np.full(len(df), None if 글자 else np.nan, dtype=object if 글자 else float)
        return df[칸].to_numpy(dtype=object) if 글자 else pd.to_numeric(df[칸], errors="coerce").to_numpy(dtype=float)
    칸들 = {}
    for 칸 in dict.fromkeys([*옛.columns, *새.columns]):
        글자 = any(칸 in df.columns and df[칸].dtype == object and df[칸].map(lambda v: isinstance(v, str)).any()
                 for df in (남은, 새))
        칸들[칸] = np.concatenate([배열(남은, 칸, 글자), 배열(새, 칸, 글자)])
    return pd.DataFrame(칸들, index=pd.Index([*남은.index, *새.index], dtype=object))


def _해마다(df: pd.DataFrame | None, 머리: str, idx: pd.Index) -> dict[int, np.ndarray]:
    """원천 표의 해마다 숫자 칸 → {해: 값 배열(idx 차례, 모르면 NaN)}"""
    if df is None:
        return {}
    return {int(c.split("@", 1)[1]): pd.to_numeric(df[c], errors="coerce").reindex(idx).to_numpy(dtype=float)
            for c in df.columns if isinstance(c, str) and c.startswith(머리 + "@")}


def _해마다_합침(원천: dict, 원들: tuple[str, ...], 머리: str, idx: pd.Index) -> dict[int, np.ndarray]:
    """여러 원천의 해마다 값 — 앞 원천에 없는 종목·해만 뒤 원천으로(DART 에 세 해, 네이버에 네 해면 네 해)"""
    합: dict[int, np.ndarray] = {}
    for 원 in 원들:
        for y, a in _해마다(원천.get(원), 머리, idx).items():
            합[y] = a if y not in 합 else np.where(np.isnan(합[y]), a, 합[y])
    return 합


def _네해(매출: dict, eps: dict, 순익: dict, n: int) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """해마다의 배열들({해: 값}) → (끝해[줄], 매출[줄, 4], EPS[줄, 4], 순이익[줄, 4]). 네 해는 끝해(그 종목에 매출·EPS·순이익 가운데
    하나라도 있는 마지막 해)에서 거슬러 이어진 해이고 오래된 해부터, 모르면 NaN. 값이 하나도 없는 종목은 끝해가 NaN"""
    모든해 = {*매출, *eps, *순익}
    if not 모든해:
        return (np.full(n, np.nan), *(np.full((n, 흐름해수), np.nan) for _ in range(3)))
    # 앞에 빈 해를 붙여 둔다 — 어느 종목이든 끝해에서 거슬러 네 칸이 늘 들어간다
    해들 = list(range(min(모든해) - 흐름해수 + 1, max(모든해) + 1))
    판들 = []
    for 값들 in (매출, eps, 순익):
        판 = np.full((n, len(해들)), np.nan)
        for j, y in enumerate(해들):
            if y in 값들:
                판[:, j] = 값들[y]
        판들.append(판)
    있음 = ~np.isnan(판들[0]) | ~np.isnan(판들[1]) | ~np.isnan(판들[2])
    마지막 = len(해들) - 1 - np.argmax(있음[:, ::-1], axis=1)
    창 = 마지막[:, None] + np.arange(1 - 흐름해수, 1)[None, :]
    끝해 = np.where(있음.any(axis=1), np.asarray(해들, dtype=float)[마지막], np.nan)
    return (끝해, *(np.take_along_axis(판, 창, axis=1) for 판 in 판들))


def _더찬것(앞: tuple, 뒤: tuple) -> tuple:
    """두 벌의 네 해 흐름 → 종목마다 더 찬 한 벌(같으면 앞의 것). 매출과 이익(EPS, 없으면 순이익)의 빈칸을 센다. 칸마다 섞지
    않는다 — 두 곳의 해가 다르게 매겨져 있다(SEC 는 달력의 해, 야후는 회계연도가 끝난 해)"""
    def 찬수(벌: tuple) -> np.ndarray:
        _끝, 매출, eps, 순익 = 벌
        return (~np.isnan(매출)).sum(axis=1) + np.maximum((~np.isnan(eps)).sum(axis=1), (~np.isnan(순익)).sum(axis=1))
    뒤씀 = 찬수(뒤) > 찬수(앞)
    return tuple(np.where(뒤씀 if a.ndim == 1 else 뒤씀[:, None], b, a) for a, b in zip(앞, 뒤))


#: 두 곳의 매출이 이 안에서 맞으면 같은 정의로 센 것이다(증권·보험은 네이버와 야후의 '매출' 이 다르다)
_매출_맞음 = 0.03
#: 두 곳의 순이익이 이 안에서 맞으면 같은 해의 것이다 — SEC 는 회사 전체, 야후는 보통주의 몫이라 우선주 배당만큼 다르다. 뒤의 것은
#: 두 곳이 같은 수를 적은 것으로 볼 만큼
_순익_맞음, _순익_같음 = 0.15, 0.01
#: 지금 주식 수와 장부의 주식 수가 이 배 안이면 같은 1주를 센 것이다 — 버크셔(장부는 A 주)·ADR 은 훨씬 벗어난다
_주식수_맞음 = 2.0


def _놓기(판: np.ndarray, 칸들: np.ndarray) -> np.ndarray:
    """네 해 판을 줄마다 몇 칸(1·0·−1) 밀어 놓는다. 1 이면 [빈칸, 첫 해, 둘째 해, 셋째 해]. 그 밖의 수(NaN)인 줄은 모두 빈칸"""
    빈 = np.full((len(판), 1), np.nan)
    out = np.full(판.shape, np.nan)
    for 칸, 민것 in ((0, 판), (1, np.hstack([빈, 판[:, :-1]])), (-1, np.hstack([판[:, 1:], 빈]))):
        out = np.where((칸들 == 칸)[:, None], 민것, out)
    return out


def _자리맞춤(끝: np.ndarray, 순익: np.ndarray, 야끝: np.ndarray, 야순익: np.ndarray) -> np.ndarray:
    """야후의 네 해를 몇 칸 밀어야 SEC 의 네 해와 같은 해끼리 놓이나(_놓기) — 1 야후가 한 해 더 새것, −1 SEC 가 한 해 더 새것, 못
    맞추면 NaN. 회계연도가 7~12월에 끝나는 회사는 두 곳이 같은 이름표를 붙이고, 1~6월에 끝나면 야후가 한 해 크게 붙인다 — 어느
    쪽인지는 순이익이 가린다"""
    def 견줌(칸들: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        with np.errstate(divide="ignore", invalid="ignore"):
            차이 = np.abs(_놓기(야순익, 칸들) - 순익) / np.abs(순익)
        둘 = np.isfinite(차이)
        수 = 둘.sum(axis=1)
        return (수 >= 2) & ((차이 <= _순익_같음) | ~둘).all(axis=1), (차이 <= _순익_맞음).sum(axis=1) >= np.maximum(2, 수 / 2)
    같은이름 = 야끝 - 끝
    (꼭, 비슷), (꼭뒤, 비슷뒤) = 견줌(같은이름), 견줌(같은이름 - 1)
    return np.where(꼭뒤 & ~꼭, 같은이름 - 1, np.where(비슷, 같은이름, np.where(비슷뒤, 같은이름 - 1, np.nan)))


def _매출_야후로(sec벌: tuple, 야후벌: tuple, 주식수: np.ndarray) -> tuple:
    """SEC 의 네 해 흐름에 야후의 해마다 매출을 얹는다. SEC 묶음 자료는 이름표 하나에 적힌 값이라, 매출을 갈래로 나눠 적는 회사는 그 한
    갈래만 온다 — 은행은 수수료(M&T 은행 2025년 17억 달러, 번 돈은 96억), 리츠는 관리비(캠든 1,300만 달러, 15.7억)다. 야후는 합계를
    주고, 표의 최근 1년 매출과 재무제표 탭도 야후 것이다.

    순이익으로 같은 해끼리 맞춘 회사만 바꾼다(_자리맞춤) — 안 맞으면 다른 회사의 장부다(합병한 뒤의 슈퍼누스). 매출이 한 해도 안
    맞으면 뜻이 다른 것이라 야후에 없는 해를 SEC 것으로 잇지 않는다. 야후가 한 해 더 새것이면 그 해까지 넣는다 — EPS 는 그해
    순이익을 지금 주식 수로 나눈다(앞 해의 수로 나누면 합병으로 주식이 늘어난 앰코가 3.5달러였다, 2.4). 장부의 1주가 시세의 1주와
    다른 회사(_주식수_맞음)만 앞 해의 수(순이익 ÷ EPS)로"""
    끝, 매출, eps, 순익 = sec벌
    야끝, 야매출, _야eps, 야순익 = 야후벌
    칸들 = _자리맞춤(끝, 순익, 야끝, 야순익)
    놓은 = _놓기(야매출, 칸들)
    맞음 = ~np.isnan(놓은).all(axis=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        같은뜻 = (np.abs(놓은 - 매출) <= _매출_맞음 * np.abs(매출)).any(axis=1)
        장부수 = 순익[:, -1] / eps[:, -1]
        배 = 주식수 / 장부수
        장부수 = np.where((배 > 1 / _주식수_맞음) & (배 < _주식수_맞음), 주식수, 장부수)
        새eps = np.where(np.isfinite(장부수) & (장부수 > 0), 야순익[:, -1] / 장부수, np.nan)
    새매출 = np.where(np.isnan(놓은) & 같은뜻[:, None], 매출, 놓은)
    매출 = np.where(맞음[:, None], 새매출, 매출)
    새해 = 맞음 & (칸들 == 1) & ~np.isnan(야순익[:, -1])

    def 잇기(판: np.ndarray, 새것: np.ndarray) -> np.ndarray:
        return np.where(새해[:, None], np.hstack([판[:, 1:], 새것[:, None]]), 판)
    return np.where(새해, 끝 + 1, 끝), 잇기(매출, 야매출[:, -1]), 잇기(eps, 새eps), 잇기(순익, 야순익[:, -1])


#: 한 해의 1주 몫이 시세의, 그리고 다른 해들의 이만큼(배)을 넘으면 단위를 틀리게 적은 것이다
_EPS_튐 = 100
#: 매출이 다음 해의 이만큼분의 1도 안 되면(다음 해가 10억 달러를 넘는 회사) 돈이나 단위가 틀린 해다 — 크게 뛴 코어위브도 14배다
_매출_튐, _큰매출 = 300, 1e9


def _단위_바로잡기(벌: tuple, 주식수: np.ndarray, 가격: np.ndarray) -> tuple:
    """미국 흐름에서 한 해만 단위가 틀린 값. 1주 몫을 천·백만 배로 적어 낸 해(선벨트 2026년 315만 달러 — EPS 성장 9,482%)는 순이익 ÷
    주식 수에 맞는 단위로 되돌리고, 안 맞으면(플로우코의 상장 전 32,729달러) 비운다. 매출이 틀린 해는 통째로 비운다 — 야후가 달러
    장부를 페소라 적어 천오백분의 1로 바꿔 담은 YPF(새로 받는 줄은 yahoo_financials._돈이름_고치기 가 바로잡는다)"""
    끝해, 매출, eps, 순익 = 벌
    with np.errstate(divide="ignore", invalid="ignore"):
        다른해 = np.stack([np.fmax.reduce(np.abs(np.delete(eps, i, axis=1)), axis=1) for i in range(흐름해수)], axis=1)
        튐 = (eps > _EPS_튐 * 다른해) & (eps > _EPS_튐 * 가격[:, None])
        if 튐.any():
            한주, 고친 = 순익 / 주식수[:, None], np.full_like(eps, np.nan)
            for 단위 in (1e3, 1e6):
                v = eps / 단위
                고친 = np.where((v < 3 * 한주) & (3 * v > 한주), v, 고친)
            eps = np.where(튐, 고친, eps)
        틀림, 뒤 = np.zeros(매출.shape, dtype=bool), 매출[:, -1]
        for i in range(흐름해수 - 2, -1, -1):
            틀림[:, i] = (매출[:, i] > 0) & (뒤 >= _큰매출) & (뒤 > _매출_튐 * 매출[:, i])
            뒤 = np.where(틀림[:, i] | np.isnan(매출[:, i]), 뒤, 매출[:, i])
    return 끝해, *(np.where(틀림, np.nan, 판) for 판 in (매출, eps, 순익))


def _반년결산(야후: pd.DataFrame | None, idx: pd.Index) -> np.ndarray:
    """반년마다 결산하는 회사인가(리츠) — 네이버는 반년치를 한 해라고 준다"""
    반년 = _수(야후, "half", idx)
    return np.zeros(len(idx), dtype=bool) if 반년 is None else 반년.notna().to_numpy()


def _매출_맞대기(매출: dict, 야매출: dict, 반년: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """네이버(DART)와 야후의 해마다 매출을 견준다 → (빈 해만 야후 것으로 이을 줄, 야후 것만 쓸 줄). 겹치는 해가 다 맞으면(_매출_맞음)
    잇는다. 안 맞으면 정의가 다른 것이라 섞지 않는다 — 야후가 더 여러 해면 야후 것만, 아니면 네이버 것만"""
    n = len(반년)

    def 수(값들: dict) -> np.ndarray:
        return sum(((~np.isnan(a)).astype(int) for a in 값들.values()), np.zeros(n, dtype=int))
    겹침, 맞음 = np.zeros(n, dtype=bool), np.ones(n, dtype=bool)
    with np.errstate(invalid="ignore"):
        for y in 매출.keys() & 야매출.keys():
            둘 = ~np.isnan(매출[y]) & ~np.isnan(야매출[y])
            겹침 |= 둘
            맞음 &= ~둘 | (np.abs(야매출[y] - 매출[y]) <= _매출_맞음 * np.abs(매출[y]))
    있던수, 야후수 = 수(매출), 수(야매출)
    이음 = ((있던수 == 0) | (겹침 & 맞음)) & ~반년
    return 이음, (~이음 & (야후수 > 있던수)) | (반년 & (야후수 > 0))


def 야후매출만(원천: dict, idx: pd.Index) -> np.ndarray:
    """국내에서 매출 흐름을 야후 것만 쓰는 종목인가 — 표의 매출·이익률·PSR 도 같은 곳의 것이라야 막대와 맞는다(LS증권: 네이버 2조
    2,953억은 판 돈 전부, 야후 1,969억은 번 돈이다)"""
    야후 = 원천.get("kr_fin")
    return _매출_맞대기(_해마다_합침(원천, _흐름원천["KR"][0], "rev", idx), _해마다(야후, "rev", idx), _반년결산(야후, idx))[1]


def _국내흐름_잇기(매출: dict, eps: dict, 야후: pd.DataFrame | None, idx: pd.Index) -> tuple[dict, dict]:
    """네이버 연간 실적은 지난 세 해뿐이라 3년 성장률(네 해)이 안 나온다 — 야후 재무의 네 해로 채운다 → (매출, EPS).

      매출  겹치는 해가 맞는 회사는 빈 해만, 정의가 다르거나 반년마다 결산하는 회사는 통째로(_매출_맞대기)
      EPS   야후는 EPS 를 안 준다. 겹치는 해의 순이익 ÷ EPS 가 그때의 주식 수다 — 빈 해의 순이익을 그것으로 나눈다. EPS 가 한 해도
            없는 종목은 원천_흐름 이 지금 주식 수로 어림한다"""
    야매출, 야순익 = _해마다(야후, "rev", idx), _해마다(야후, "ni", idx)
    if not 야매출 and not 야순익:
        return 매출, eps
    빈, 반년 = np.full(len(idx), np.nan), _반년결산(야후, idx)
    이음, 바꿈 = _매출_맞대기(매출, 야매출, 반년)
    with np.errstate(invalid="ignore", divide="ignore"):
        새매출 = {y: np.where(바꿈 | (이음 & np.isnan(매출.get(y, 빈))), 야매출.get(y, 빈), 매출.get(y, 빈))
                for y in 매출.keys() | 야매출.keys()}

        새eps = {y: np.where(반년, np.nan, a) for y, a in eps.items()}
        주수들 = {y: 야순익[y] / a for y, a in 새eps.items() if y in 야순익}
        for y, 순익 in 야순익.items():
            낸 = 새eps.get(y, 빈)
            for z in sorted(주수들, key=lambda z: abs(z - y)):
                낸 = np.where(np.isnan(낸) & (주수들[z] > 0) & np.isfinite(주수들[z]), 순익 / 주수들[z], 낸)
            새eps[y] = 낸
    return 새매출, 새eps


def 원천_흐름(시장: str, idx: pd.Index, 원천: dict, 주식수: np.ndarray,
          가격: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """원천에서 낸 4년 흐름 → (끝해[줄], 매출[줄, 4], EPS[줄, 4], EPS 를 순이익 ÷ 지금 주식 수로 어림한 줄[줄]).
      미국  SEC 의 네 해, 매출은 같은 해의 야후 것(_매출_야후로). SEC 의 것이 덜 찬 회사(막 상장했거나 매출 이름표를 바꾼 곳)는
            야후 재무의 네 해. 한 해만 단위가 틀린 값은 _단위_바로잡기
      국내  DART·네이버의 매출, KRX·네이버의 EPS 를 야후 재무로 이어 네 해(_국내흐름_잇기)
    EPS 가 한 해도 없는 회사는 해마다 순이익 ÷ 지금 주식 수(시가총액 ÷ 시세)로 어림한다 — EPS 를 주식 종류별로만 적는 곳(알파벳
    A·B·C — SEC frames 에 없다), 야후 재무로 채운 곳(야후는 EPS 를 안 준다). 마지막 해는 표의 EPS(순이익 × 시세 ÷ 시가총액)와 같다"""
    n = len(idx)
    if 시장 not in _흐름원천:
        return (*_네해({}, {}, {}, n)[:3], np.zeros(n, dtype=bool))
    매출원들, eps원들 = _흐름원천[시장]
    매출, eps = _해마다_합침(원천, 매출원들, "rev", idx), _해마다_합침(원천, eps원들, "eps", idx)
    야후 = 원천.get("kr_fin" if 시장 == "KR" else "us_fin")
    if 시장 == "KR":
        매출, eps = _국내흐름_잇기(매출, eps, 야후, idx)
        벌 = _네해(매출, eps, _해마다(야후, "ni", idx), n)
    else:
        벌 = _네해(매출, eps, _해마다_합침(원천, ("us_sec",), "ni", idx), n)
        if 야후 is not None:
            야후벌 = _네해(_해마다(야후, "rev", idx), {}, _해마다(야후, "ni", idx), n)
            벌 = _더찬것(_매출_야후로(벌, 야후벌, 주식수), 야후벌)
        벌 = _단위_바로잡기(벌, 주식수, 가격)
    끝해, 매출4, eps4, 순익4 = 벌
    어림 = np.isnan(eps4).all(axis=1) & ~np.isnan(순익4).all(axis=1) & np.isfinite(주식수)
    if 어림.any():
        eps4 = np.where(어림[:, None], 순익4 / np.where(어림, 주식수, 1.0)[:, None], eps4)
    return 끝해, 매출4, eps4, 어림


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
