"""종목 검색 — 국내는 코드·이름, 미국은 얼마나 잘 맞았는지 순으로."""
from . import korean_names, us
from .builtin import US_TICKERS
from .korean_names import _ko_불러오기, ko_name
from .kr import get_kr_db


# ── 검색 함수 ──────────────────────────────────────────────
def search_stocks(query: str, market_filter: str = "ALL") -> list[dict]:  # noqa: C901
    """
    전체 종목 검색
    market_filter: ALL, KR, US, ETF
    """
    q_up  = query.strip().upper()
    q_low = query.strip().lower()

    seen, results = set(), []

    def add(item: dict):
        sym = item["s"]
        if sym not in seen:
            seen.add(sym)
            # 미국·ETF 는 한글 이름(별칭 → 네이버)을 이름으로, 영문은 name_en 으로 — 예전엔 한글로 찾아도 영문만 보였다
            한글 = item.get("ko_name") if item["m"] in ("US", "ETF") else None
            results.append({
                "symbol":   sym,
                "name":     한글 or item["n"],
                # 예비 목록(GitHub 거울)은 이름 자리에 티커만 있다 — 그건 영문 이름이 아니다
                "name_en":  item["n"] if 한글 and item["n"] not in (한글, sym) else None,
                "market":   item["m"],
                "exchange": item["x"],
                "type":     "ETF" if item["m"] == "ETF" else "EQUITY",
                "code":     item.get("c", ""),
            })

    # 한국 DB 검색
    if market_filter in ("ALL", "KR"):
        kr_db = get_kr_db()
        # 6자리 숫자 입력 → 코드 직접 매칭
        if q_up.isdigit() and len(q_up) == 6:
            for item in kr_db:
                if item.get("c") == q_up or item["s"].startswith(q_up):
                    add(item)
        # 심볼/이름 검색
        for item in kr_db:
            if q_up in item["s"].upper() or q_low in item["n"].lower():
                add(item)
            if len(results) >= 30:
                break

    # 미국/ETF DB 검색 (심볼, 영문명, 한국어명)
    if market_filter in ("ALL", "US", "ETF"):
        for item in _us_등수매기기(q_up, q_low, market_filter):
            add(item)

    return results[:20]


# '어딘가 들어 있기만 한' 매치는 이만큼만 담는다. 'A' 한 글자에 6천 건이
# 걸리는데, 그걸 다 모아서 정렬하는 비용이 훑는 비용보다 크다. 어차피
# 20개만 돌려주므로 이 정도면 남는다.
_US_느슨한매치_상한 = 60


def _us_등수매기기(q_up: str, q_low: str, market_filter: str) -> list[dict]:
    """미국 종목을 '얼마나 잘 맞았는지' 순으로 돌려준다.

    목록이 128개일 때는 순서가 상관없었다. 훑다가 걸리는 대로 담아도
    사람이 아는 종목뿐이었기 때문이다. 9천 개가 되면 얘기가 달라진다 —
    'A' 를 치면 알파벳 앞쪽 아무거나 스무 개가 나오고, 정작 애플은 없다.

    등수는 낮을수록 먼저다.
      0 심볼이 정확히 같음        AAPL → AAPL
      1 한국어 별칭이 앞부터 맞음  애플 → AAPL
      2 심볼이 앞부터 맞음        AAP → AAPL
      3 이름이 앞부터 맞음        Apple → AAPL
      4 그밖에 어딘가 들어 있음
    같은 등수 안에서는 내장 목록(한국어 별칭이 붙은 주요 종목)이 먼저,
    그다음은 심볼이 짧은 것이 먼저다. 'BRK' 를 치면 BRK-B 를 찾는
    것이지 BRKHU·BRKRP 를 찾는 게 아닌데, 담긴 순서만으로 줄을 세우면
    파일에 먼저 나온 잡다한 쪽이 위를 차지한다.

    잘 맞은 것(0~3등)은 도중에 끊지 않고 끝까지 훑는다. 매치 개수로 끊으면
    'AB' 같은 짧은 입력에서 느슨한 매치 수백 건에 밀려, 정작 심볼이 정확히
    'AB' 인 종목이 목록 뒤에 있다는 이유로 빠진다. 9천 개를 다 훑어도
    3~6ms 라 끊을 이유가 없다."""
    if not q_up:
        return []
    잘맞은것: list[tuple[tuple, dict]] = []
    느슨한것: list[tuple[tuple, dict]] = []
    내장수 = len(US_TICKERS)
    _ko_불러오기()
    한글표 = korean_names._ko_검색            # 별칭 + 네이버 이름(소문자·띄어쓰기 뺀 것) — '크래프트하인즈' 도 '크래프트 하인즈' 에 맞는다
    q_ko = q_low.replace(" ", "")
    for 순번, item in enumerate(us._us_db):
        m = item["m"]
        if m == "ETF" and market_filter not in ("ALL", "ETF"):
            continue
        if m == "US" and market_filter == "ETF":
            continue
        sym = item["s"]
        이름 = item["n"].lower()
        ko_names = 한글표.get(sym, ())

        if sym == q_up:
            등수 = 0
        elif q_ko and any(ko.startswith(q_ko) for ko in ko_names):
            등수 = 1
        elif sym.startswith(q_up):
            등수 = 2
        elif 이름.startswith(q_low):
            등수 = 3
        elif q_up in sym or q_low in 이름 or (q_ko and any(q_ko in ko for ko in ko_names)):
            등수 = 4
        else:
            continue

        한글 = ko_name(sym)
        if 한글:
            item = {**item, "ko_name": 한글}
        줄세우기 = (등수, 0 if 순번 < 내장수 else 1, len(sym), 순번)
        if 등수 < 4:
            잘맞은것.append((줄세우기, item))
        elif len(느슨한것) < _US_느슨한매치_상한:
            느슨한것.append((줄세우기, item))

    잘맞은것.sort(key=lambda t: t[0])
    느슨한것.sort(key=lambda t: t[0])
    return [t[1] for t in 잘맞은것 + 느슨한것]
