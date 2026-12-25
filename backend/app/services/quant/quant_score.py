"""
퀀트 점수 계산 — 가치/품질/모멘텀/성장/안정성 5개 팩터를 0~100점으로 매겨 가중합한 종합 점수, 시장 안 순위
('상위 N%')와 등급(S~F)을 낸다.

── 지표 점수 ──────────────────────────────────────────────────

지표마다 **같은 시장의 전 종목**(스크리닝 표 — 국내 약 2,600·미국 약 5,000) 가운데 몇 % 위인지(백분위)가 점수다.
분포는 quant_percentile_service 가 표에서 미리 만들어 둔다(분위수 201개 — 요청 때는 이분 탐색만 한다).
PER·PBR 처럼 업종마다 보통 수준이 크게 다른 지표(SECTOR_RELATIVE_METRICS)는 같은 업종 안에서 비교한다.

예전에는 분포를 '한 번이라도 조회된 종목'(미국 스무여 개·국내 열댓 개)으로 만들었다 — 점수가 3.6~12.5점씩 뛰었고,
대형주끼리 견주느라 애플·MS 도 C 였고, 남이 새 종목을 조회하면 내 종목 점수가 바뀌었다. 국내는 표본이 모자라
가치·품질이 고정 구간으로 매겨져 미국과 견줄 수도 없었다(점검: 사용자 "퀀트점수 기준 개선할 거 있는지 알아봐줘").

표본이 모자란 지표는 일반적인 기준 구간(lo~hi)으로 매긴다(고정 기준). 지표마다 어떤 기준으로 매겼는지(basis)를
같이 보낸다 — 화면이 적는다. 6-1 모멘텀·200일선·변동성도 이제 표에 있다(1년 시세로 낸다 — 예전엔 한 종목만 2년
시세로 내고 전 종목 자료가 없어 고정 기준이었다).

은행·보험·증권(금융업)은 부채비율을 안 본다 — 예금·보험금처럼 빚이 곧 영업 밑천이다(MSCI 품질 지수도 뺀다).

── 0 이하 값 ─────────────────────────────────────────────────

작을수록 좋은 지표(PER·PBR·PSR·EV/EBITDA·PEG)가 0 이하면 **최저점**이다 — 적자라 비율이 뜻을 잃는다. 부채비율은
0 보다 작을 때만(자본잠식) — 빚이 없는 0 은 가장 좋은 값이다(야후의 '빌린 돈 ÷ 자본' 은 빚 없는 회사가 0 이다).
예전에는 백분위로 매기면서 음수를 '가장 싼 값' 으로 읽어 100점을 줬다(운영에서 36종목 중 11종목 — 적자인
RIVN·LCID 의 가치가 97~100점, 자본잠식인 MCD·SBUX 의 안정성이 80~95점). 분포에서도 뺀다.
자본잠식(자본 0 이하)이면 ROE 는 부호가 뒤집혀 뜻이 없으므로 아예 뺀다.

── 순위와 등급 ────────────────────────────────────────────────

종합 점수(가중 평균)의 '시장 안 순위' 를 전 종목의 지표 점수로 — 내 종목과 **같은 지표·같은 규칙·같은 가중치**로
전 종목의 팩터·종합 점수를 내어 견준다(사용자가 지표를 골라 써도 무리도 그 지표로). 등급은 그 순위로 —
S 상위 5% · A 20% · B 50% · C 80% · D 95% · F 그 아래. 예전처럼 점수 구간(90·80·60…)으로 나누면 백분위들의
평균이 50 근처에 몰려 S·A 가 거의 안 나왔다(36종목 중 S·A 0, C 21). 데이터가 너무 적은 종목은 등급을 매기지
않는다(grade_note). 분포가 아직 없으면(서버가 처음 뜬 직후) 점수 구간으로 매긴다.
"""
from __future__ import annotations

import base64
import bisect
import math
import statistics

#: 모은 지표의 판 — 지표 정의가 바뀌면 올린다. DB 에 남긴 옛 판은 안 쓰고 새로 모은다(quant_store)
#: PSR 을 더했지만 판은 그대로 — 더한 것뿐이라 옛 지표도 그대로 쓸 만하다(빈 PSR 은 다음에 모을 때 찬다). 판을
#: 올리면 DB 에 남긴 지표를 다 버려, 배포 직후(스크리닝 표가 아직 없을 때) 반쪽을 채울 바탕이 없어진다
지표판 = 2

#: 시장 전체 백분위를 쓰는 최소 표본 수 — 이보다 적으면 고정 기준
MIN_PERCENTILE_SAMPLES = 100
#: 업종 안 백분위를 쓰는 최소 표본 수 — 이보다 적으면 시장 전체
MIN_SECTOR_SAMPLES = 30

#: 같은 시장이라도 업종별로 정상 범위가 크게 다른 지표 — 업종 안에서 비교한다. 은행은 부채비율이 1,000% 를
#  넘는 것이 정상이고 ROA 는 1% 안팎이다 — 시장 전체와 견주면 늘 바닥이었다
SECTOR_RELATIVE_METRICS = {"per", "forward_per", "pbr", "psr", "ev_ebitda", "peg",
                           "roe", "roa", "op_margin", "net_margin", "debt_ratio"}

#: 금융업 이름 — 표는 '금융'(나스닥 Finance·야후 Financial Services·국내 은행·보험·증권·여신·투자), 종목 상세는
#  '금융서비스'(야후 업종을 옮긴 것)로 온다
_금융_영문 = frozenset({"Financial Services", "Financials", "Finance"})


def 금융업인가(업종: object) -> bool:
    """은행·보험·증권 같은 금융업인가 — 부채비율을 안 본다. 예금·보험금처럼 빚이 곧 영업 밑천이라 부채비율이
    위험을 말하지 않는다(MSCI 품질 지수도 금융 업종은 부채비율을 뺀다). 예전엔 넓은 '금융' 업종 안에서 견줘, 빚으로
    장사하는 은행·보험이 자산운용·창업투자처럼 빚이 적은 금융사 밑에 깔렸다(운영: 국내 은행 안정성 23~25점)"""
    return isinstance(업종, str) and ("금융" in 업종 or 업종 in _금융_영문)

DEFAULT_WEIGHTS = {
    "value": 25.0,
    "quality": 25.0,
    "momentum": 25.0,
    "growth": 15.0,
    "risk": 10.0,
}

FACTOR_LABELS = {
    "value": "가치",
    "quality": "품질",
    "momentum": "모멘텀",
    "growth": "성장",
    "risk": "안정성",
}

# (metric_key, label, direction, lo, hi, unit)
# direction "low"  : 값이 작을수록 좋음 (lo=100점 기준, hi=0점 기준, 0 이하는 0점)
# direction "high" : 값이 클수록 좋음 (lo=0점 기준, hi=100점 기준)
# lo·hi 는 고정 기준(표본이 모자랄 때)에만 쓴다
METRIC_DEFS: dict[str, list[tuple]] = {
    # PSR(시가총액 ÷ 매출) — 이익이 없거나 들쭉날쭉한 회사도 값이 있다. 예전엔 적자 회사의 가치 점수가 PBR 하나나
    # 'PER·EV/EBITDA 가 0 이하라 최저점' 으로만 났다
    "value": [
        ("per",         "PER",        "low",  8,    35,  "배"),
        ("forward_per", "선행PER",     "low",  8,    30,  "배"),
        ("pbr",         "PBR",        "low",  0.8,  4,   "배"),
        ("psr",         "PSR",        "low",  0.5,  6,   "배"),
        ("ev_ebitda",   "EV/EBITDA",  "low",  5,    20,  "배"),
        ("peg",         "PEG",        "low",  0.5,  2.5, "배"),
    ],
    "quality": [
        ("roe",        "ROE",       "high", 0, 20, "%"),
        ("roa",        "ROA",       "high", 0, 10, "%"),
        ("op_margin",  "영업이익률", "high", 0, 25, "%"),
        ("net_margin", "순이익률",   "high", 0, 20, "%"),
    ],
    # 최근 1개월은 뺀다 — 팩터 연구에서 1개월 수익률은 오히려 되돌림을 보여(단기 반전), 보통 '최근 1개월을 뺀
    # 12개월(12-1)' 로 잰다. 예전엔 1·3·6·12개월·60일선·200일선 여섯이 거의 같은 것을 재면서 1개월을 '오를수록
    # 좋음' 으로 넣었다
    "momentum": [
        ("mom_12_1",  "12개월 수익률(최근 1개월 제외)", "high", -40, 40, "%"),
        ("mom_6_1",   "6개월 수익률(최근 1개월 제외)",  "high", -30, 30, "%"),
        ("high_52w",  "52주 최고가 대비",               "high", -40, 0,  "%"),
        ("ma200_dev", "200일 이평 이격도",              "high", -25, 25, "%"),
    ],
    # 마지막 한 해의 전년 대비만 보면 최대 1년 묵은 한 해치라 들쭉날쭉하다 — 3년 연평균을 같이 본다
    "growth": [
        ("revenue_growth",    "매출성장률(YoY)",       "high", -10, 30, "%"),
        ("op_income_growth",  "영업이익성장률(YoY)",   "high", -10, 40, "%"),
        ("net_income_growth", "순이익성장률(YoY)",     "high", -10, 40, "%"),
        ("revenue_cagr_3y",   "매출 3년 연평균 성장률", "high", -5,  25, "%"),
        ("eps_cagr_3y",       "EPS 3년 연평균 성장률",  "high", -10, 30, "%"),
    ],
    # 부채비율은 부채총계 ÷ 자본총계(국내에서 말하는 그 부채비율). 예전엔 원천마다 정의가 달라(야후는 빌린 돈 ÷
    # 자본) JPM 138% 와 KB금융 1,212% 가 한 분포에 섞였다
    "risk": [
        ("debt_ratio", "부채비율",      "low", 30, 150, "%"),
        ("volatility", "연환산 변동성", "low", 15, 60,  "%"),
    ],
}

# 팩터별 사용 가능한 지표 키 목록 — enabled_metrics 유효성 검사용
FACTOR_METRIC_KEYS: dict[str, list[str]] = {
    fkey: [mkey for (mkey, *_rest) in defs] for fkey, defs in METRIC_DEFS.items()
}

#: 예전 지표 키 → 새 키. 저장해 둔 '쓸 지표' 가 조용히 다른 지표가 되지 않게 옮긴다(없어진 것은 버린다)
옛지표키 = {"mom_12m": "mom_12_1", "mom_6m": "mom_6_1"}

#: 등급 — 시장 안 순위(상위 %) 이하면 그 등급. 위에서부터 본다
RANK_GRADES = [(5, "S"), (20, "A"), (50, "B"), (80, "C"), (95, "D"), (100, "F")]

# 분포가 아직 없을 때만 — 점수 임계값(이상) → 등급, 내림차순으로 검사
GRADE_BANDS = [
    (90, "S"),
    (80, "A"),
    (60, "B"),
    (40, "C"),
    (20, "D"),
    (0,  "F"),
]

#: ETF 는 가치·품질·성장 지표가 원래 없다 — 이 둘로 등급을 매긴다
ETF_팩터 = ("momentum", "risk")
#: 쓴 지표가 이 몫보다 적으면 등급을 안 매긴다
최소_지표몫 = 0.4


def grade_for_score(score: float) -> str:
    for threshold, grade in GRADE_BANDS:
        if score >= threshold:
            return grade
    return "F"


def grade_for_rank(상위: float) -> str:
    for 끝, grade in RANK_GRADES:
        if 상위 <= 끝:
            return grade
    return "F"


#: 작을수록 좋은 지표 가운데 0 이 뜻 있는 값(가장 좋은 값)인 것 — 0 보다 작을 때만 뜻을 잃는다(자본잠식)
_0도_값 = frozenset({"debt_ratio"})


def 뜻없는값(mkey: str, direction: str, raw: float) -> bool:
    """작을수록 좋은 지표가 뜻을 잃는 값인가 — 0 이하(적자 PER·EV/EBITDA …), 부채비율은 0 보다 작을 때만"""
    if direction != "low":
        return False
    return raw < 0 if mkey in _0도_값 else raw <= 0


def _score_metric(value: float, direction: str, lo: float, hi: float) -> float:
    """value를 lo~hi 구간 기준 0~100점으로 환산 (구간 밖은 클램프). 뜻을 잃는 값(뜻없는값)은 부르는 쪽이 거른다"""
    if direction == "low":
        if value <= lo:
            return 100.0
        if value >= hi:
            return 0.0
        return (hi - value) / (hi - lo) * 100
    else:
        if value <= lo:
            return 0.0
        if value >= hi:
            return 100.0
        return (value - lo) / (hi - lo) * 100


def _percentile_score(value: float, sorted_values: list[float], direction: str) -> float:
    """value가 sorted_values(오름차순 — 전부든 분위수든) 내에서 차지하는 백분위를 0~100점으로 환산.
    direction="high"면 값이 클수록(=상위 percentile일수록) 높은 점수,
    "low"면 값이 작을수록 높은 점수."""
    n = len(sorted_values)
    if direction == "high":
        rank = bisect.bisect_right(sorted_values, value)
    else:
        rank = n - bisect.bisect_left(sorted_values, value)
    return rank / n * 100


def _수(v) -> float | None:
    """유한한 숫자만 — None·NaN·글자는 '없음'"""
    if v is None or isinstance(v, bool):
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def 고를분포(분포: dict, mkey: str, 업종: str | None) -> tuple[dict | None, str | None, str | None]:
    """그 지표를 견줄 분포 — (분포, 'sector'|'market', 이름). 업종 안 비교 지표면 그 업종에 표본이 넉넉할 때 업종,
    아니면 시장 전체. 둘 다 모자라면 (None, None, None) — 고정 기준"""
    if mkey in SECTOR_RELATIVE_METRICS and 업종:
        d = (((분포.get("sector") or {}).get(업종)) or {}).get(mkey)
        if d and d.get("n", 0) >= MIN_SECTOR_SAMPLES and d.get("q"):
            return d, "sector", 업종
    d = (분포.get("market") or {}).get(mkey)
    if d and d.get("n", 0) >= MIN_PERCENTILE_SAMPLES and d.get("q"):
        return d, "market", 분포.get("label")
    return None, None, None


def 지표점수(mkey: str, direction: str, lo: float, hi: float, raw: float | None,
            분포: dict, 업종: str | None, 자본잠식: bool) -> tuple[float | None, dict | None]:
    """지표 하나의 점수와 그 기준 — (점수 또는 None, basis). 전 종목을 한꺼번에 매기는
    quant_percentile_service.지표별_점수 와 같은 규칙이어야 한다(순위가 그 둘을 견준다)"""
    if mkey == "debt_ratio" and 금융업인가(업종):
        return None, {"type": "excluded", "label": "금융업은 부채비율을 안 봐요"}
    if 자본잠식 and mkey == "roe":
        # 자본이 0 이하면 ROE 는 부호가 뒤집힌다(적자 ÷ 마이너스 자본 = 플러스 ROE) — 뜻이 없다
        return None, {"type": "excluded", "label": "자본잠식이라 뺐어요"}
    if 자본잠식 and mkey in ("pbr", "debt_ratio"):
        # 자본이 0 이하면 PBR·부채비율은 숫자가 없거나 음수다 — 빚이 자산보다 많은 것이니 최저점
        return 0.0, {"type": "rule", "label": "자본잠식이라 최저점"}
    if raw is None:
        return None, None
    if 뜻없는값(mkey, direction, raw):
        return 0.0, {"type": "rule", "label": "0 이하(적자 등)라 최저점"}
    d, 범위, 이름 = 고를분포(분포, mkey, 업종)
    if d is not None:
        return round(_percentile_score(raw, d["q"], direction), 1), {"type": 범위, "label": 이름, "n": d["n"]}
    return round(_score_metric(raw, direction, lo, hi), 1), {"type": "fixed"}


def 팩터순서() -> list[str]:
    return list(METRIC_DEFS)


#: 전 종목 지표 점수를 담는 꼴 — 점수 × 10 을 부호 없는 16비트로(0~1000), 없으면 이 값. 2,400종목 × 지표 스무 개가
#  100KB 남짓이다(숫자 목록으로 담으면 몇 배이고, 메모리에서는 숫자마다 파이썬 객체라 더 크다)
_없음 = 65535


def 점수_싸기(s) -> str:
    """전 종목의 한 지표 점수(numpy 배열, 없으면 NaN) → 글자(base64)"""
    import numpy as np
    a = np.asarray(s, dtype=float)
    u = np.where(np.isfinite(a), np.clip(np.round(a * 10), 0, 1000), _없음).astype("<u2")
    return base64.b64encode(u.tobytes()).decode("ascii")


def 점수_풀기(글: str):
    """점수_싸기 의 반대 → numpy 배열(없으면 NaN)"""
    import numpy as np
    u = np.frombuffer(base64.b64decode(글), dtype="<u2").astype(float)
    return np.where(u == _없음, np.nan, u / 10)


#: 시장 전 종목의 점수 — 분포를 새로 지을 때만 바뀐다. (이름, 지은 때) → ('지표'|'팩터', {열쇠: 배열}, 종목 수)
_우주행렬: dict[tuple, tuple] = {}


def _우주(분포: dict) -> tuple[str, dict, int] | None:
    """분포에 담긴 전 종목 점수 → ('지표', {지표: 배열}, n). 지을 때마다 한 번만 푼다.
    옛 판(팩터 점수만 담은 것)은 ('팩터', {팩터: 배열}, n) — 서버가 막 떠 표가 덜 찼으면 새 분포를 못 지으니, 그때까지
    옛것으로 견준다(안 그러면 배포 뒤 몇십 분 동안 순위가 통째로 빈다)"""
    import numpy as np
    점수, 팩터 = 분포.get("scores"), 분포.get("factors")
    if not 점수 and not 팩터:
        return None
    열쇠 = (분포.get("label"), 분포.get("built_at"))
    if (있음 := _우주행렬.get(열쇠)) is not None:
        return 있음
    if 점수:
        배열 = {k: 점수_풀기(v) for k, v in 점수.items() if isinstance(v, str)}
        종류 = "지표"
    else:
        배열 = {f: np.array([np.nan if v is None else float(v) for v in (팩터.get(f) or [])]) for f in 팩터순서()}
        종류 = "팩터"
    n = max((len(a) for a in 배열.values()), default=0)
    if not n:
        return None
    배열 = {k: (a if len(a) == n else np.concatenate([a, np.full(n - len(a), np.nan)])) for k, a in 배열.items()}
    if len(_우주행렬) > 6:
        _우주행렬.clear()
    _우주행렬[열쇠] = (종류, 배열, n)
    return _우주행렬[열쇠]


def _쓸지표(fkey: str, enabled_metrics: dict | None) -> list[str]:
    """그 팩터에서 쓰는 지표 — 사용자가 골랐으면 고른 것만(compute_quant_score 와 같은 뜻)"""
    고름 = (enabled_metrics or {}).get(fkey)
    return [k for (k, *_r) in METRIC_DEFS[fkey] if 고름 is None or k in 고름]


def 전종목_팩터점수(분포: dict, enabled_metrics: dict | None = None):
    """전 종목의 팩터 점수 행렬(팩터 × 종목, 없으면 NaN) — 한 종목을 매길 때와 같은 지표(고른 지표)의 평균.
    옛 분포는 담긴 팩터 점수 그대로(고른 지표를 못 따른다). 분포가 없으면 None"""
    import numpy as np
    U = _우주(분포)
    if U is None:
        return None
    종류, 배열, n = U
    줄들 = []
    for f in 팩터순서():
        if 종류 == "팩터":
            줄들.append(배열.get(f, np.full(n, np.nan)))
            continue
        있는 = [배열[k] for k in _쓸지표(f, enabled_metrics) if k in 배열]
        if not 있는:
            줄들.append(np.full(n, np.nan))
            continue
        M = np.vstack(있는)
        잼 = ~np.isnan(M)
        수 = 잼.sum(axis=0)
        with np.errstate(invalid="ignore", divide="ignore"):
            줄들.append(np.where(수 > 0, np.where(잼, M, 0.0).sum(axis=0) / np.maximum(수, 1), np.nan))
    return np.vstack(줄들)


def 상위비율(분포: dict, 팩터점수: dict, weights: dict, 최소팩터: int,
           enabled_metrics: dict | None = None) -> tuple[float | None, int]:
    """종합 점수가 시장 전 종목 가운데 상위 몇 %인가 — 전 종목의 팩터 점수를 **같은 지표·같은 가중치**로 합쳐 견준다.
    팩터가 최소팩터보다 적게 잰 종목은 견줄 무리에서 뺀다 → (상위 %, 견준 종목 수). 무리가 모자라면 (None, 수).

    견준 수를 같이 돌려준다 — 표의 줄 수가 아니다. 운영의 미국 표는 2,350줄인데 재무가 붙은 줄이 3백 남짓이라,
    팩터를 셋 이상 잰 종목(견준 무리)은 250곳이었다. 화면이 '2,350곳 중' 이라고 적으면 부풀린 말이다.

    예전엔 전 종목의 팩터 점수를 지을 때 모든 지표로 한 번만 냈다 — 사용자가 지표를 골라 쓰면(가치는 PER 만) 내 종목은
    한 지표, 무리는 다섯 지표의 평균이라 퍼짐이 달라 순위가 끝으로 쏠렸다. 이제 지표마다 전 종목 점수를 담아 두고
    요청마다 같은 지표로 평균한다"""
    import numpy as np
    S = 전종목_팩터점수(분포, enabled_metrics)
    if S is None:
        return None, 0
    순서 = 팩터순서()
    w = np.array([max(float(weights.get(f) or 0), 0.0) for f in 순서])
    if w.sum() <= 0:
        return None, 0
    잼 = ~np.isnan(S) & (w[:, None] > 0)
    수 = 잼.sum(axis=0)
    가중합 = (잼 * w[:, None]).sum(axis=0)
    with np.errstate(invalid="ignore", divide="ignore"):
        합계 = (np.where(잼, S, 0.0) * w[:, None]).sum(axis=0) / np.where(가중합 > 0, 가중합, 1.0)
    고름 = (수 >= 최소팩터) & (가중합 > 0)
    n = int(고름.sum())
    if n < MIN_PERCENTILE_SAMPLES:
        return None, n
    내것 = [(팩터점수.get(f), w[i]) for i, f in enumerate(순서) if 팩터점수.get(f) is not None and w[i] > 0]
    if not 내것:
        return None, n
    내합 = sum(s * x for s, x in 내것) / sum(x for _, x in 내것)
    위 = int((합계[고름] > 내합).sum())
    # 무리의 누구보다 낮으면 (n + 0.5)/n 이라 100 을 넘었다(운영에서 '상위 100.2') — 0.1~100 안으로
    return min(100.0, max(0.1, round((위 + 0.5) / n * 100, 1))), n


def compute_quant_score(
    metrics: dict,
    weights: dict | None = None,
    분포: dict | None = None,
    enabled_metrics: dict | None = None,
    시장: str = "",
) -> dict:
    """
    metrics: {metric_key: raw_value, ..., "_sector": 업종, "_자본잠식": bool} — 누락/None은 해당 지표 제외
    weights: {"value":25,"quality":25,"momentum":25,"growth":15,"risk":10} (합 100 아니어도 자동 정규화)
    분포: quant_percentile_service.분포(시장) — 시장 전 종목의 지표 분포(분위수)·업종 분포·팩터 점수. 없으면 고정 기준
    enabled_metrics: {factor_key: [metric_key, ...]} — 지정된 팩터는 목록에 있는 지표만 사용.
        팩터가 키에 없으면 해당 팩터는 전체 지표 사용(기본값).
    시장: KR/US/ETF — ETF 는 모멘텀·안정성만으로 등급을 매긴다
    """
    weights = {**DEFAULT_WEIGHTS, **(weights or {})}
    분포 = 분포 or {}
    enabled_metrics = enabled_metrics or {}
    업종 = metrics.get("_sector") if isinstance(metrics.get("_sector"), str) else None
    자본잠식 = bool(metrics.get("_자본잠식"))

    factors = []
    for fkey, metric_defs in METRIC_DEFS.items():
        allowed = enabled_metrics.get(fkey)
        metric_results = []
        for mkey, label, direction, lo, hi, unit in metric_defs:
            if allowed is not None and mkey not in allowed:
                continue
            raw = _수(metrics.get(mkey))
            score, basis = 지표점수(mkey, direction, lo, hi, raw, 분포, 업종, 자본잠식)
            metric_results.append({
                "key": mkey, "label": label, "value": raw,
                "score": score, "unit": unit, "direction": direction, "basis": basis,
            })

        available = [m["score"] for m in metric_results if m["score"] is not None]
        factor_score = round(sum(available) / len(available), 1) if available else None
        factors.append({
            "key": fkey,
            "label": FACTOR_LABELS[fkey],
            "weight": weights.get(fkey, DEFAULT_WEIGHTS[fkey]),
            "score": factor_score,
            #: 지표 몇 개 중 몇 개로 냈나 — 하나로 낸 팩터 점수는 덜 믿을 만하다(화면이 적는다)
            "used": len(available),
            "total": len(metric_results),
            "metrics": metric_results,
        })

    weighted_sum = 0.0
    weight_total = 0.0
    for f in factors:
        if f["score"] is None:
            continue
        w = f["weight"]
        weighted_sum += f["score"] * w
        weight_total += w

    total_score = round(weighted_sum / weight_total, 1) if weight_total > 0 else None

    # ── 등급을 매길 만큼 데이터가 있나 ──
    볼팩터 = [f for f in factors if (f["weight"] or 0) > 0 and (시장 != "ETF" or f["key"] in ETF_팩터)]
    잰팩터 = [f for f in 볼팩터 if f["score"] is not None]
    쓴수 = sum(f["used"] for f in 볼팩터)
    볼수 = sum(f["total"] for f in 볼팩터)
    필요팩터 = 1 if 시장 == "ETF" else min(3, len(볼팩터))

    rank_pct = None
    견준수 = 0
    grade = None
    grade_note = None
    if total_score is not None:
        if len(잰팩터) < max(필요팩터, 1) or (볼수 and 쓴수 / 볼수 < 최소_지표몫):
            grade_note = "쓸 수 있는 지표가 적어 등급을 매기지 않았어요"
        else:
            rank_pct, 견준수 = 상위비율(분포, {f["key"]: f["score"] for f in factors}, weights, 필요팩터,
                                      enabled_metrics)
            grade = grade_for_rank(rank_pct) if rank_pct is not None else grade_for_score(total_score)

    return {
        "total_score": total_score,
        "grade": grade,
        #: 시장 전 종목 가운데 상위 몇 %인가(작을수록 위). 분포가 없으면 None
        "rank_pct": rank_pct,
        #: 순위를 견준 무리 — n 은 실제로 견준 종목 수(표의 줄 수가 아니다)
        "universe": ({"label": 분포.get("label"), "n": 견준수} if rank_pct is not None else None),
        "coverage": {"used": 쓴수, "total": 볼수},
        "grade_note": grade_note,
        "flags": {"capital_impaired": 자본잠식},
        "factors": factors,
    }


def compute_momentum_volatility(closes: list[float]) -> dict:
    """일별 종가 리스트(오름차순, 최근값이 마지막)로 12-1·6-1개월 수익률(최근 1개월 제외) + 52주 최고가 대비 +
    200일 이동평균선 이격도 + 연환산 변동성 계산"""
    if not closes or len(closes) < 5:
        return {}
    n = len(closes)
    last = closes[-1]

    def _ret(앞: int, 뒤: int) -> float | None:
        """앞 거래일 전 → 뒤 거래일 전의 수익률(%)"""
        if n <= 앞:
            return None
        base, end = closes[n - 1 - 앞], closes[n - 1 - 뒤]
        if not base:
            return None
        return round((end - base) / base * 100, 2)

    result: dict = {}
    for 앞, key in ((252, "mom_12_1"), (126, "mom_6_1")):
        r = _ret(앞, 21)
        if r is not None:
            result[key] = r

    if n >= 20:
        고점 = max(closes[-252:])
        if 고점 > 0:
            result["high_52w"] = round((last / 고점 - 1) * 100, 2)

    # 이동평균선 이격도 — 현재가가 200일 이동평균선 대비 몇 % 위/아래인지
    if n >= 200:
        ma = sum(closes[-200:]) / 200
        if ma:
            result["ma200_dev"] = round((last - ma) / ma * 100, 2)

    # 최근 최대 126영업일(약 6개월) 일별 수익률의 표준편차 → 연환산(252거래일) 변동성(%)
    window = closes[-126:] if n > 126 else closes
    if len(window) >= 6:
        rets = [
            (window[i] - window[i - 1]) / window[i - 1]
            for i in range(1, len(window)) if window[i - 1]
        ]
        if len(rets) >= 5:
            stdev = statistics.pstdev(rets)
            result["volatility"] = round(stdev * (252 ** 0.5) * 100, 2)

    return result


#: 야후·네이버 펀더멘털에서 가져오는 지표. 부채비율은 뺀다 — 야후 값은 '빌린 돈 ÷ 자본' 이라 정의가 다르다
_FUND_KEYS = ("per", "forward_per", "pbr", "psr", "ev_ebitda", "peg",
              "roe", "roa", "op_margin", "net_margin")


#: 펀더멘털(PER·PBR·시총)이 있어야 나오는 가치 지표 — 하나도 없으면 펀더멘털 조회가 빈손이었던 것이다.
#  품질 지표(ROE·마진·부채비율)는 재무제표로도 채워지니 펀더멘털이 빈손이어도 남는다 — 그것으로는 못 가린다
_VALUE_KEYS = tuple(k for (k, *_rest) in METRIC_DEFS["value"])
#: 품질·성장 지표 — 둘 다 하나도 없으면 재무제표 조회가 빈손이었던 것이다
_품질성장_KEYS = tuple(k for f in ("quality", "growth") for (k, *_rest) in METRIC_DEFS[f])
#: 시세로 내는 지표 — 하나도 없으면 시세 조회가 빈손이었던 것이다(표의 1년 시세로도 온다)
_시세_KEYS = ("volatility", "mom_6_1", "ma200_dev")

#: 스크리닝 표의 칸 → 퀀트 지표. 시장 전 종목 분포(quant_percentile_service)가 **같은 칸**으로 만들어지므로, 대상
#  종목도 표의 값을 먼저 쓴다 — 다른 원천의 값(야후 PER·ROE)과 표의 분포를 견주면 정의가 미묘하게 어긋난다.
#  운영 서버에서는 야후 상세가 막혀 원래도 많은 칸이 표에서 왔다(KRX·DART·SEC·네이버를 합친 값 — services/screening)
_표에서 = {
    "per": "per", "forward_per": "forward_per", "pbr": "pbr", "psr": "ps_ratio", "ev_ebitda": "ev_ebitda",
    "peg": "peg_ratio",
    "roe": "roe", "roa": "roa", "op_margin": "operating_margin", "net_margin": "profit_margin",
    "debt_ratio": "debt_ratio",
    "revenue_growth": "_rev_yoy", "net_income_growth": "_ni_yoy", "op_income_growth": "_op_yoy",
    "revenue_cagr_3y": "rev_cagr_3y", "eps_cagr_3y": "eps_cagr_3y",
    "high_52w": "pct_from_52w_high", "ma200_dev": "ma200_dev", "volatility": "volatility",
}
#: 최근 한 달을 뺀 모멘텀 ← (그 기간 수익률 칸) — (1 + 기간) ÷ (1 + 한 달) − 1 은 '한 달 전 ÷ 기간 전' 이다
_한달뺀 = (("mom_12_1", "return_1y"), ("mom_6_1", "return_6m"))


def 표지표(줄: dict | None) -> dict:
    """스크리닝 표 한 줄 → 퀀트 지표(있는 칸만). 12-1·6-1 모멘텀은 1년·6개월 수익률과 1개월 수익률로 낸다"""
    if not 줄:
        return {}
    나온것 = {k: v for k, 칸 in _표에서.items() if (v := _수(줄.get(칸))) is not None}
    한달 = _수(줄.get("return_1m"))
    for 키, 칸 in _한달뺀:
        긴 = _수(줄.get(칸))
        if 긴 is not None and 한달 is not None and 한달 > -100:
            나온것[키] = round(((1 + 긴 / 100) / (1 + 한달 / 100) - 1) * 100, 2)
    return 나온것


def 표로_채우기(metrics: dict, 줄: dict | None) -> dict:
    """스크리닝 표의 한 줄 값으로 덮는다(표에 있는 칸만 — 없는 칸은 다른 원천 값 그대로). 업종도 표의 이름을
    쓴다 — 분포의 업종 이름과 같아야 업종 안에서 견준다"""
    if not 줄:
        return metrics
    metrics.update(표지표(줄))
    if isinstance(줄.get("sector"), str) and 줄["sector"]:
        metrics["_sector"] = 줄["sector"]
    return metrics


def 지표가_반쪽인가(metrics: dict | None, market: str = "") -> bool:
    """가치 지표나 시세(모멘텀)가, 또는 품질·성장 지표가 통째로 비었나 — 펀더멘털·재무제표·시세 조회가 시한에
    걸리거나 막힌 때다.

    그런 결과를 30분(DB 에는 일주일) 두면 그동안 그 회사의 가치·모멘텀(사용자: "가치 모멘텀 ... 안나오는 회사가
    있어"), 품질·성장(사용자: "품질, 성장점수가 안나오는 종목이 있어") 점수가 '—' 로 나온다. 짧게만 두고 곧 다시
    받는다. ETF 는 가치·품질 지표가 원래 없다 — 시세만 본다."""
    if not metrics:
        return True

    def 값(v) -> bool:
        # NaN 은 빈 칸이다 — DB 에 남길 때 비워지므로(quant_store._깨끗이) 남길 때와 읽을 때 판정이 갈렸다
        return v is not None and not (isinstance(v, float) and not math.isfinite(v))

    시세 = any(값(metrics.get(k)) for k in _시세_KEYS)
    if market == "ETF":
        return not 시세
    가치 = any(값(metrics.get(k)) for k in _VALUE_KEYS)
    품질성장 = any(값(metrics.get(k)) for k in _품질성장_KEYS)
    return not (시세 and 가치 and 품질성장)


#: 펀더멘털·재무제표를 기다려 주는 상한(초) — 2년 시세(아래 timeout)와 나란히 받으니 더 늦어지지 않는다.
#  화면 기본(4초, fetchcache.WAIT_SEC)만 기다리면 야후가 조금만 늦어도, 또 종목 상세의 다른 탭이 같은
#  펀더멘털을 받는 사이에 들어오면 빈 펀더멘털을 받아 가치·성장 점수가 통째로 비었다
QUANT_SOURCE_WAIT = 15


def _연평균(처음, 끝, 해수: int) -> float | None:
    """해수 년 연평균 성장률(%) — 둘 다 양수일 때만(적자→흑자는 뜻이 없다)"""
    a, b = _수(처음), _수(끝)
    if a is None or b is None or a <= 0 or b <= 0 or 해수 <= 0:
        return None
    return round(((b / a) ** (1 / 해수) - 1) * 100, 2)


async def collect_quant_metrics(symbol: str, market: str, fetch_ohlcv: bool = True) -> dict:
    """퀀트 점수용 원시 지표 수집 — 종목상세·비교 엔드포인트가 같은 정의를 쓰도록 한곳에 모음. 캐시 우선
    조회(fundamentals_service/yf_service)라 이미 캐시된 종목이면 추가 외부 호출 없이 즉시 반환된다.

    밑줄로 시작하는 칸 — _v(지표판), _sector(업종), _자본잠식(자본 0 이하)."""
    import asyncio

    from app.services.fundamentals.fundamentals_service import get_financials, get_fundamentals
    from app.services.market.yf_service import yf_service

    loop = asyncio.get_running_loop()
    tasks = [get_fundamentals(symbol, market, 기다림=QUANT_SOURCE_WAIT),
             get_financials(symbol, market, 기다림=QUANT_SOURCE_WAIT)]
    if fetch_ohlcv:
        tasks.append(asyncio.wait_for(
            loop.run_in_executor(None, yf_service.get_ohlcv, symbol, "2y", "1d", market),
            timeout=QUANT_SOURCE_WAIT,
        ))
    results = await asyncio.gather(*tasks, return_exceptions=True)
    fund = results[0] if not isinstance(results[0], Exception) else None
    fund = fund or {}
    fin_raw = results[1] if not isinstance(results[1], Exception) else None
    ohlcv_raw = results[2] if fetch_ohlcv and not isinstance(results[2], Exception) else None

    metrics: dict = {"_v": 지표판}
    metrics["_sector"] = fund.get("sector")
    for k in _FUND_KEYS:
        if fund.get(k) is not None:
            metrics[k] = fund[k]
    #: 자본이 0 이하인가 — 야후의 PBR·주당순자산이 음수이거나, 재무제표의 자본총계가 0 이하
    자본잠식 = any((v := _수(fund.get(k))) is not None and v < 0 for k in ("pbr", "bps"))

    try:
        fin = fin_raw or {}
        annual = fin.get("annual") or []
        if len(annual) >= 2:
            cur, prev = annual[-1], annual[-2]
            for key, gkey in (
                ("revenue", "revenue_growth"),
                ("net_income", "net_income_growth"),
                ("op_income", "op_income_growth"),
            ):
                cv, pv = cur.get(key), prev.get(key)
                if cv is not None and pv:
                    metrics[gkey] = round((cv - pv) / abs(pv) * 100, 2)
        # 3년 연평균 — 네 해치가 있어야 한다(annual 은 오래된 → 최신 순)
        if len(annual) >= 4:
            for key, gkey in (("revenue", "revenue_cagr_3y"), ("eps", "eps_cagr_3y")):
                if (v := _연평균(annual[-4].get(key), annual[-1].get(key), 3)) is not None:
                    metrics[gkey] = v

        if annual:
            latest = annual[-1]
            자본 = _수(latest.get("total_equity"))
            if 자본 is not None and 자본 <= 0:
                자본잠식 = True
            # 부채비율 = 부채총계 ÷ 자본총계 — 부채총계가 없으면 자산총계 − 자본총계
            부채 = _수(latest.get("total_liabilities"))
            if 부채 is None and _수(latest.get("total_assets")) is not None and 자본 is not None:
                부채 = latest["total_assets"] - 자본
            if 부채 is not None and 자본 is not None and 자본 > 0:
                metrics["debt_ratio"] = round(부채 / 자본 * 100, 2)
            # yfinance .info에 returnOnAssets/마진이 없는 종목(특히 국내 종목)은 재무제표에서 직접 계산한 값으로
            # 보완. 자본잠식이면 ROE 는 부호가 뒤집혀 있으니 안 채운다
            for mkey in ("roe", "roa", "op_margin", "net_margin"):
                if mkey == "roe" and 자본잠식:
                    continue
                if metrics.get(mkey) is None and latest.get(mkey) is not None:
                    metrics[mkey] = latest[mkey]

            # EV/EBITDA 보완 — market_cap(펀더멘털) + 최근 부채 - 현금, EBITDA(재무제표)
            if metrics.get("ev_ebitda") is None and latest.get("ebitda"):
                mc = fund.get("market_cap")
                if mc:
                    ev = mc + (latest.get("total_debt") or 0) - (latest.get("cash") or 0)
                    if ev:
                        metrics["ev_ebitda"] = round(ev / latest["ebitda"], 2)

            # PEG 보완 — PER ÷ EPS 5년 CAGR(%). annual은 오래된→최신 순이며 최대 5년치이므로
            # 가장 오래된 연도와 최신 연도 사이의 연평균 성장률(CAGR)을 사용 — 야후가 제공하는
            # PEG(5년 기준)와 같은 기준 연수로 통일해, 종목마다 기준이 1년/5년으로 섞이지 않게 함.
            # 둘 다 양수 EPS가 있어야 CAGR이 의미를 가짐(적자→흑자 전환 등은 계산하지 않음).
            if metrics.get("peg") is None and metrics.get("per") and len(annual) >= 2:
                oldest_eps, latest_eps = annual[0].get("eps"), annual[-1].get("eps")
                years = len(annual) - 1
                if oldest_eps is not None and oldest_eps > 0 and latest_eps is not None and latest_eps > 0:
                    eps_cagr = ((latest_eps / oldest_eps) ** (1 / years) - 1) * 100
                    if eps_cagr > 0:
                        metrics["peg"] = round(metrics["per"] / eps_cagr, 2)
    except Exception:
        pass

    if fetch_ohlcv and ohlcv_raw:
        try:
            closes = [b["close"] for b in ohlcv_raw if b.get("close")]
            metrics.update(compute_momentum_volatility(closes))
        except Exception:
            pass

    # 스크리닝 표(KRX·DART·SEC·네이버를 합친 것)의 값을 먼저 — 시장 전 종목 분포와 같은 정의
    try:
        from app.services.screening import service as 스크리닝
        from app.services.screening.table import 잠식칸
        줄 = await loop.run_in_executor(None, 스크리닝.한종목, market, symbol)
        표로_채우기(metrics, 줄)
        # 표가 가려 둔 것 — 투자지표는 그 PBR 을 빈칸으로 만들어(표로_채운_지표) 위에서는 안 보인다. PBR 이나 부채비율이 양수면 자본도
        # 양수다(야후의 지난 값보다 새것)
        표값 = [_수((줄 or {}).get(칸)) or 0 for 칸 in (잠식칸, "pbr", "debt_ratio")]
        if 표값[0] > 0 or 표값[1] < 0:
            자본잠식 = True
        elif max(표값) > 0:
            자본잠식 = False
    except Exception:
        pass

    if 자본잠식:
        metrics["_자본잠식"] = True
        metrics.pop("roe", None)
    return metrics
