"""상장 목록에 있는 종목인가 — 가짜 종목으로 바깥을 두드리지 않게."""
from . import kr, us


# ── 상장 목록에 있는 종목인가 ─────────────────────────────────
# 종목 라우트는 형식(_SYMBOL_PATTERN)만 맞으면 무엇이든 받는다. 그래서 '000001'·'ZZZZQ' 같은 가짜 종목을 줄줄이
# 물으면, 요청마다 바깥(DART·FMP·야후)에 나갔다 — 국내 재무 미스 한 번이 DART 최대 22번, 해외는 FMP 4번(무료 하루
# 250회)이다(점검). 실시간 시세 구독도 가짜 종목으로 '보고 있는 종목' 상위를 채울 수 있었다.
#
# 그래서 바깥에 묻기 전에 상장 목록을 본다. 다만 **모르면 막지 않는다** — 목록이 덜 찼거나(서버가 막 떠 내장
# 115·128개로 돈다) ETF(국내 ETF 는 종목 목록에 없고 스크리닝의 ETF 목록에 있다)면 None 을 돌려준다. 있는 종목을
# 막는 것이 가짜 종목을 한 번 더 묻는 것보다 나쁘다.

#: 상장 목록으로 걸러도 되나 — 시험은 가짜 종목(ZZZZ·QZB…)을 쓰므로 conftest 가 끈다(이 확인을 보는 시험만 켠다)
상장_확인 = True
#: 목록이 이만큼은 차 있어야 '없다' 를 믿는다. 국내 상장사는 2,800곳 남짓·미국은 6,700곳 남짓이고, 내장 목록은
#  115·128곳이다 — 그 사이 어딘가에 두면 '다 받았다' 와 '내장으로 돈다' 가 갈린다
국내_믿을수 = 1000
미국_믿을수 = 2000

_기호모음: dict[str, tuple[int, int, frozenset]] = {}


def _모음(이름: str, 목록: list, 꺼내기) -> frozenset:
    """목록을 집합으로 — 목록이 바뀌었을 때(갱신은 새 목록으로 갈아 끼운다)만 다시 짓는다"""
    있던 = _기호모음.get(이름)
    if 있던 and 있던[0] == id(목록) and 있던[1] == len(목록):
        return 있던[2]
    모음 = frozenset(k for k in (꺼내기(x) for x in 목록) if k)
    _기호모음[이름] = (id(목록), len(목록), 모음)
    return 모음


def _국내코드(item: dict) -> str:
    return str(item.get("c") or str(item.get("s") or "").split(".")[0]).strip().upper()


def 상장됐나(symbol: str, market: str) -> "bool | None":
    """그 종목이 상장 목록에 있나 — True(있다) · False(없다) · None(모른다: 확인을 껐거나 목록이 덜 찼거나 ETF).

    목록을 새로 받지 않는다(이미 들고 있는 것만 본다) — 요청 안에서 부르는 자리라 느려지면 안 된다."""
    if not 상장_확인:
        return None
    s = str(symbol or "").strip().upper()
    if not s:
        return False
    if market == "KR":
        목록 = kr._kr_db
        if len(목록) < 국내_믿을수:
            return None
        코드 = s.split(".")[0]
        if 코드 in _모음("KR", 목록, _국내코드):
            return True
        # 국내 ETF 는 종목 목록에 없다(스크리닝의 ETF 목록에 있다). KR 로 열어도 막지 않는다. 그 목록을 아직 못
        # 받았으면(막 뜬 서버) 모르는 것이다 — 예전엔 '없다' 고 해, 다시 뜬 직후 연 국내 ETF 는 실시간 시세를 못 받았다
        try:
            from app.core.cache import cache
            국내ETF = cache.get_stale("screen:kr_etf")
            if not 국내ETF or 코드 in 국내ETF:
                return None
        except Exception:
            return None
        return False
    if market == "US":
        목록 = us._us_db
        if len(목록) < 미국_믿을수:
            return None
        모음 = _모음("US", 목록, lambda x: str(x.get("s") or "").strip().upper())
        # 클래스주는 BRK-B(야후 꼴·목록 꼴)와 BRK.B(거래소 꼴)로 둘 다 들어온다
        return s in 모음 or s.replace(".", "-") in 모음 or s.replace("-", ".") in 모음
    return None     # ETF 등 — 국내·미국 ETF 가 섞여 있어 이 목록으로는 가리지 않는다
