"""미국 종목의 한글 이름 — 별칭이 먼저, 없으면 네이버 해외주식 이름.

_ko_names·_ko_검색 은 통째로 바뀐다 — 들여오지 말고 korean_names._ko_검색 처럼 거쳐 읽는다."""
import logging
import re
import threading

from .builtin import KO_NAME_MAP, SHORT_NAME_MAP

log = logging.getLogger(__name__)


# ── 미국 종목 한글 이름 ─────────────────────────────────────
# 사용자: "해외종목들 회사이름 모두 한국어로 나오도록 해줘". 네이버 해외주식에서 받은 전 종목 한글 이름(스크리닝 원천
# us_ko — 이레마다 받아 DB 에 남긴다)을 스크리닝·대시보드만 쓰고, 관심종목·내 자산·종목 상세·검색·투자 대가는 위의
# 주요 159곳(KO_NAME_MAP)만 써서 나머지가 영어로 나왔다. 한글 이름을 정하는 곳을 여기 하나로 모은다.
#   · 순서: 위에 적어 둔 별칭(사람들이 부르는 이름 — '구글') → 네이버 이름('크래프트 하인즈') → 없음
#   · 둘 다 없으면 영문 약자로 부르는 이름(SHORT_NAME_MAP — 'HP'), 그것도 없으면 같은 회사의 다른 종류 이름(레나 B주)
#   · 네이버 이름은 스크리닝 표를 짓지 않아도(메모리가 빠듯하면 안 짓는다) 쓸 수 있게, 처음 물을 때 DB 에서 한 번 읽는다
_ko_names: dict[str, str] = {}
_ko_판 = [0]
_ko_읽음 = [False]
_ko_잠금 = threading.Lock()


def _한글_검색표(네이버: dict[str, str]) -> dict[str, tuple[str, ...]]:
    """종목 → 검색에 맞춰 볼 한글 이름들(소문자·띄어쓰기 뺀 것). 별칭이 먼저"""
    out: dict[str, list[str]] = {}
    for s, 별칭들 in KO_NAME_MAP.items():
        out[s] = [a.lower().replace(" ", "") for a in 별칭들]
    for s, 이름 in 네이버.items():
        k = 이름.lower().replace(" ", "")
        줄 = out.setdefault(s, [])
        if k and k not in 줄:
            줄.append(k)
    return {s: tuple(v) for s, v in out.items()}


_ko_검색 = _한글_검색표({})


def set_ko_names(names: dict[str, str]) -> None:
    """네이버 해외주식 한글 이름을 바꿔 끼운다(스크리닝 원천이 새로 받았거나 DB 에서 읽었을 때)"""
    global _ko_names, _ko_검색
    이름들 = {str(k).upper(): str(v).strip() for k, v in (names or {}).items() if k and v and str(v).strip()}
    _ko_names, _ko_검색 = 이름들, _한글_검색표(이름들)
    _ko_판[0] += 1
    _ko_읽음[0] = True


def _ko_불러오기() -> None:
    if _ko_읽음[0]:
        return
    with _ko_잠금:
        if _ko_읽음[0]:
            return
        try:
            from app.services.screening import store
            값, _때 = store.읽기("US_KO")
            줄들 = (값 or {}).get("rows") or {}
            if isinstance(줄들, dict) and 줄들 and not _ko_names:
                set_ko_names(줄들)
        except Exception as e:
            log.debug("미국 종목 한글 이름 읽기 실패: %s", type(e).__name__)
        finally:
            _ko_읽음[0] = True        # 못 읽었어도 한 번만 — 이름을 물을 때마다 DB 를 두드리지 않게


def _기호꼴들(symbol: str) -> tuple[str, ...]:
    """같은 종목의 기호 꼴들 — 우리 DB 는 'BRK-B', 주소·핀허브·네이버는 'BRK.B'·'BRK/B' 로도 쓴다.
    예전엔 꼴이 다르면 한글 이름을 못 찾아 '/stocks/US/BRK.B' 가 영문(Berkshire Hathaway Inc)으로 나왔다"""
    s = str(symbol or "").strip().upper()
    if not s:
        return ()
    줄표 = s.replace(".", "-").replace("/", "-")
    return tuple(dict.fromkeys((s, 줄표, 줄표.replace("-", "."))))


def ko_name(symbol: str) -> str | None:
    """미국·ETF 종목의 한글 이름 — 별칭(KO_NAME_MAP) → 네이버 해외주식 이름 → 영문 약자(SHORT_NAME_MAP) → 같은 회사의 다른
    종류. 모르면 None. 'BRK.B' · 'BRK/B' 도 'BRK-B' 와 같게 본다(_기호꼴들)"""
    꼴들 = _기호꼴들(symbol)
    for s in 꼴들:
        별칭 = KO_NAME_MAP.get(s)
        if 별칭:
            return 별칭[0]
    if not 꼴들:
        return None
    _ko_불러오기()
    for s in 꼴들:
        if _ko_names.get(s):
            return _ko_names[s]
    return SHORT_NAME_MAP.get(꼴들[0]) or _다른종류의_이름(꼴들)


_종류꼴 = re.compile(r"^([A-Z]+)-([AB])$")


def _다른종류의_이름(꼴들: tuple[str, ...]) -> str | None:
    """A·B 주로 나뉜 회사인데 이쪽 이름이 없으면 다른 쪽 이름에서 — '레나 Class A'(LEN) → '레나 Class B'(LEN-B).
    네이버가 종류를 적는 꼴('폭스 Class B')과 같게"""
    for s in 꼴들:
        if not (m := _종류꼴.match(s)):
            continue
        for 형제 in (m[1], f"{m[1]}-A", f"{m[1]}-B"):
            이름 = (KO_NAME_MAP.get(형제) or [""])[0] or _ko_names.get(형제)
            if 형제 != s and 이름:
                return f"{re.sub(r' Class [A-Z]$', '', 이름)} Class {m[2]}"
    return None


def ko_search_names(symbol: str) -> tuple[str, ...]:
    """검색에 맞춰 볼 한글 이름들(소문자·띄어쓰기 뺀 것)"""
    _ko_불러오기()
    for s in _기호꼴들(symbol):
        if s in _ko_검색:
            return _ko_검색[s]
    return ()


def ko_version() -> int:
    """한글 이름이 바뀔 때마다 올라간다 — 이름을 담아 둔 화면 캐시의 열쇠에 넣는다"""
    _ko_불러오기()
    return _ko_판[0]


def get_display_name(symbol: str, market: str, fallback: str = "") -> str:
    """해외(US/ETF) 종목은 한글 이름(별칭 → 네이버)이 있으면 그걸로, 없으면 받은 이름"""
    if market in ("US", "ETF") and symbol:
        이름 = ko_name(symbol)
        if 이름:
            return 이름
    return fallback or symbol


def with_ko_name(row: dict, market: str | None = None, symbol: str | None = None) -> dict:
    """한 줄(검색 결과·종목 상세)의 name 을 한글 이름으로, 받은 영문 이름은 name_en 으로 — 새 dict.
    받은 dict 는 캐시에 담긴 것일 수 있어 고치지 않는다. 국내·모르는 종목은 그대로"""
    if not isinstance(row, dict) or (market or row.get("market")) not in ("US", "ETF"):
        return row
    코드 = symbol or row.get("symbol") or ""
    한글 = ko_name(코드)
    영문 = row.get("name")
    if not 한글 or 한글 == 영문:
        return row
    영문 = 영문 if isinstance(영문, str) and 영문.strip() and 영문 != 코드 else row.get("name_en")
    return {**row, "name": 한글, "name_en": 영문 or None}
