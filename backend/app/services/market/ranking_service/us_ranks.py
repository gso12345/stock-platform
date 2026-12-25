"""표 → 분류별 해외 순위."""
import logging
import threading

from app.core.cache import cache
from app.services.listings.us_listing import 주식아닌이름인가

from . import us_state
from .common import ALLOWED_CATEGORIES
from .us_nasdaq import 나스닥_분류
from .us_saved import US_SNAPSHOT_MIN_ROWS, _순위사진_남기기, 해외순위_사진_불러오기
from .us_state import US_MIN_ROWS, US_ROWS_CK, US_ROWS_TTL, US_SORTED_TTL, _표_잠금
from .us_table import _build_us_rows, _us_rows_from_cache, _표에_쌓기

log = logging.getLogger(__name__)


#: 등락·거래 순위를 한 장(같은 날 정규장)의 값으로만 매기려면 그 장에서 이만큼은
#: 모여야 한다 — 장이 막 열려 아직 몇 종목만 받았으면 그 앞 장으로 줄 세운다
US_SESSION_MIN_ROWS = 20


def _미국_하루시작(t: int) -> int:
    """정규장 마지막 체결 시각(유닉스 초) → 그날 0시(뉴욕 기준)의 유닉스 초.

    market_hours 와 같은 동부시각 계산을 쓴다(서머타임 근사). 줄마다 날짜로
    바꾸지 않고 '하루의 시작' 하나와 견준다 — 6천 줄을 매번 변환하면 0.15
    CPU 에서 그것만으로 눈에 띄게 걸린다."""
    from datetime import datetime, timezone

    from app.services.market.market_hours import _et_now
    뉴욕 = _et_now(datetime.fromtimestamp(t, timezone.utc))
    return int(뉴욕.replace(hour=0, minute=0, second=0, microsecond=0).timestamp())


def _마지막_장만(rows: list[dict]) -> list[dict]:
    """가장 최근 정규장의 값만 남긴다 (등락률·거래량·거래대금 순위용).

    표는 여러 번에 걸쳐 나눠 쌓는다. 미국장이 열려 있는 동안 인기·S&P500 은
    자주 받지만 나머지는 전날 장 마감 값 그대로였다 — 그래서 상승률 순위에
    **어제 오른 종목** 이 오늘 오른 종목과 섞여 위에 앉아 있었다.

    정규장 마지막 체결 시각(regular_time)의 날짜로 장을 가른다. 가장 최근
    장에 충분히(US_SESSION_MIN_ROWS) 모였으면 그 장 것만, 아직 덜 모였으면
    (장이 막 열려 받는 중) 그 앞 장 것만 쓴다 — 어느 쪽이든 한 장의 값끼리만
    견준다. 체결 시각을 아는 줄이 없으면(옛 캐시) 거르지 않는다."""
    남은 = [r for r in rows if (r.get("regular_time") or 0) > 0]
    while 남은:
        시작 = _미국_하루시작(max(r["regular_time"] for r in 남은))
        그날 = [r for r in 남은 if r["regular_time"] >= 시작]
        if len(그날) >= US_SESSION_MIN_ROWS:
            return 그날
        남은 = [r for r in 남은 if r["regular_time"] < 시작]
    return rows


def _해외시총_바로(rows: list[dict]) -> list[dict]:
    """해외 회사(ADR)의 시가총액을 달러로 — 야후가 그 나라 돈으로 준 값(TSMC 대만 달러·SK하이닉스 ADR 원)을
    가린다(foreign_cap; 사용자: "대시보드 순위표에 SK하이닉스 TSMC 해외 시총이 달러랑 안맞아").
      · 스크리닝 표가 바로잡은 종목(나라 돈으로 온 것 · 나스닥 목록의 주식 수가 틀렸거나 빈 것) — 그 표의 주식 수 × 지금
        시세(스크리닝과 같은 값. 표가 비운 곳은 뺀다)
      · 아니면 미국 회사가 아닌 곳(나스닥 분류의 나라 · 국내 ADR)과 상한을 넘는 곳 — 나스닥 주식 수(닻)·미국 회사
        크기(상한)로 가린다(표는 매출·환율도 보지만 여기는 그것을 모른다)
    받은 줄은 그대로 둔다(스크리닝 기초 줄도 이 표를 읽는다) — 고친 줄만 새로 만든다"""
    from app.services.market import foreign_cap
    try:
        from app.services.screening.service import 해외시총_주식수
        표주식수 = 해외시총_주식수()
    except Exception as e:
        log.debug("스크리닝 표의 해외 시가총액을 못 읽음: %s", type(e).__name__)
        표주식수 = {}
    분류 = 나스닥_분류()

    def 나라(sym) -> str:
        return (분류.get(sym) or ("", "", ""))[2] or ""

    # 상한은 미국 회사로만 — 분류를 못 받았으면 크기로는 가리지 않는다(미국 회사를 해외로 잘못 보고 비울 수 있다)
    상한값 = foreign_cap.상한(r.get("market_cap") for r in rows
                          if 나라(r.get("symbol")) == "United States") if 분류 else None
    out = []
    for r in rows:
        sym, 값, 가격 = r.get("symbol"), r.get("market_cap"), r.get("price")
        새값 = 값
        if sym in 표주식수 and 가격:
            새값 = 표주식수[sym] * 가격
        elif 값 and 가격 and (sym in foreign_cap.국내_ADR or 나라(sym) != "United States" and (
                나라(sym) or 상한값 is not None and 값 > 상한값)):
            n = us_state._주식수.get(sym)
            새값 = foreign_cap.고르기(값, 닻=n * 가격 if n else None, 상한값=상한값) or 0
        out.append(r if 새값 == 값 else {**r, "market_cap": 새값})
    return out


def _형제_묶음(rows: list[dict]) -> dict[str, list[str]]:
    """한 회사의 여러 종류 주식(알파벳 GOOGL·GOOG, 버크셔 BRK-A·BRK-B …) → {대표: [대표, 나머지 …]} — 순위에는 거래대금이
    가장 큰 종류 하나만 남긴다. 사용자: "알파벳 A와 C같은 거는 합쳐야되는 거 아닌가?" — 시가총액 순위에 알파벳이 3·4위,
    버크셔가 13·15위로 두 번씩 섰다. 스크리닝(table._종류_묶기)과 같은 규칙(market/share_classes)"""
    from app.services.market.share_classes import 묶기
    try:
        from app.services.listings.ticker_service import get_us_db
        상장 = {t["s"]: t.get("n") for t in get_us_db() if t.get("s")}
    except Exception:
        상장 = {}
    return 묶기(rows, 상장)


def _sort_us(rows: list[dict], category: str, 장거름: bool = True, 묶음: dict | None = None) -> list[dict]:
    """미국 순위 하나. 장거름=False 면 이미 한 장으로 거른 줄을 받은 것이다
    (_미국순위_모두_담기 가 일곱 가지를 만들며 한 번만 거른다). 묶음 — 한 회사의 여러 종류(없으면 여기서 묶는다)"""
    from app.services.market.share_classes import 보일이름, 숨길것
    if 묶음 is None:
        묶음 = _형제_묶음(rows)
    숨길 = 숨길것(묶음)
    sortable = [r for r in rows if r.get("price") and r.get("symbol") not in 숨길]
    if 장거름 and category != "시가총액":
        sortable = _마지막_장만(sortable)
    if category == "상승률":
        sortable.sort(key=lambda x: x.get("change_rate") or -9999, reverse=True)
    elif category == "하락률":
        sortable.sort(key=lambda x: x.get("change_rate") or 9999)
    elif category == "거래대금":
        # 거래량을 모르는 줄(spark v8 은 거래량을 안 준다)은 뺀다 — 시가총액과
        # 같은 규칙이다. 두면 '거래대금 0' 인 종목이 순위를 채운다
        sortable = [r for r in sortable if (r.get("amount") or 0) > 0]
        sortable.sort(key=lambda x: x.get("amount") or 0, reverse=True)
    elif category == "거래량":
        sortable = [r for r in sortable if (r.get("volume") or 0) > 0]
        sortable.sort(key=lambda x: x.get("volume") or 0, reverse=True)
    elif category in ("신고가", "신저가"):
        rev = (category == "신고가")
        sortable.sort(key=lambda x: x.get("change_rate") or 0, reverse=rev)
    else:
        """시가총액을 모르는 종목은 순위에서 뺀다.

        0 은 '0원' 이 아니라 '모른다' 는 뜻이다. 야후 v7 배치가 marketCap 을
        늘 주지는 않는다 — ETF 는 시가총액 대신 순자산(totalAssets)을 쓰고,
        배치가 실패해 단건 폴백으로 받은 것은 아예 0 으로 채운다.

        그것들을 그냥 두면 '거래량 순위인데 거래량을 모르는 종목이 43위에
        앉아 있는' 것과 같은 표가 된다. 국내 순위는 진작 이렇게 하고 있다."""
        sortable = [r for r in _해외시총_바로(sortable) if (r.get("market_cap") or 0) > 0]
        sortable.sort(key=lambda x: x.get("market_cap") or 0, reverse=True)
    # 번호는 복사본에 매긴다 — 표의 줄에 매기면 분류마다 서로 덮어쓴다.
    # 복사는 내보낼 100줄만(6천 줄을 다 복사할 이유가 없다)
    try:
        from app.services.screening.service import 한글이름
    except Exception:
        한글이름 = None
    위 = []
    for r in sortable:
        if len(위) == 100:
            break
        이름 = 한글이름(r.get("symbol") or "") if 한글이름 else None
        # 나스닥 전종목 표에는 상장 목록에서 뺀 채권도 있다 — 컴캐스트의 채권(CCZ)이 시가총액 2,237억 달러로 50위 바로 밑이었다
        if r.get("kind") != "ETF" and 주식아닌이름인가(r.get("name"), 이름):
            continue
        줄 = dict(r, rank=len(위) + 1)
        # 언제 장의 값인가 — 화면이 'M/D HH:MM 기준' 으로 보여 준다
        if r.get("regular_time"):
            줄["as_of"] = r["regular_time"]
        # 스크리닝·관심종목과 같은 한글 이름(엔비디아·TSMC) — 이름(name)은 영문 그대로 둔다(스크리닝 찾기가 쓴다)
        if 이름:
            # 묶은 대표는 종류를 뗀 이름('알파벳 Class C' → '알파벳') — 스크리닝과 같게
            줄["name_ko"] = 보일이름(이름) if r.get("symbol") in 묶음 else 이름
        위.append(줄)
    return 위


def _미국순위_모두_담기(rows: list[dict]) -> dict[str, list[dict]]:
    """표 하나로 일곱 가지 순위를 한꺼번에 만들어 담는다.

    표는 6천 줄이 넘는다. 분류마다 따로 만들면 표를 풀고(압축돼 담겨 있다)
    장을 가르는 일을 일곱 번 한다 — 해외 탭을 열면 다섯 탭을 한꺼번에 미리
    받으므로 0.15 CPU 에서 그게 겹친다. 한 번 풀고 한 번 가른다."""
    가격있는 = [r for r in rows if r.get("price")]
    한장 = _마지막_장만(가격있는)
    #: 한 회사의 다른 종류는 표 전체로 한 번만 묶는다 — 장으로 거른 줄에서 묶으면 대표가 빠진 날 남은 종류가 선다
    묶음 = _형제_묶음(가격있는)
    모두 = {}
    for c in ALLOWED_CATEGORIES:
        줄들 = (_sort_us(가격있는, c, 묶음=묶음) if c == "시가총액"
               else _sort_us(한장, c, 장거름=False, 묶음=묶음))
        if 줄들:
            cache.set(f"rank:us:{c}", 줄들, US_SORTED_TTL)
        모두[c] = 줄들
    if len(rows) >= US_SNAPSHOT_MIN_ROWS:
        _순위사진_남기기(모두)
    return 모두


#: 미국 순위를 다시 세우는 일은 한 번에 하나만 — 순위 화면이 분류 다섯을 한꺼번에 미리 받아, 순위가 만료되면
#: 다섯 요청이 각자 6천여 줄을 풀고 일곱 분류를 다시 줄 세웠다(점검: 다섯 번)
_미국순위_잠금 = threading.Lock()


def get_us_rankings(category: str = "시가총액") -> list[dict]:
    ck = f"rank:us:{category}"
    cached = cache.get(ck)
    if cached:
        return cached
    with _미국순위_잠금:
        # 기다리는 동안 앞사람이 세워 두었을 수 있다
        if cached := cache.get(ck):
            return cached
        return _미국순위_세우기(category, ck)


def _미국순위_세우기(category: str, ck: str) -> list[dict]:
    rows = _build_us_rows()
    if len(rows) >= US_MIN_ROWS:
        if result := _미국순위_모두_담기(rows).get(category):
            return result
    # 표가 얇으면(재시작 직후 등) 그걸로 새로 줄 세운 것보다 지난 순위가 낫다
    if stale := cache.get_stale(ck):
        return stale
    # 지난 순위도 없으면(재시작 직후) DB 에 남겨 둔 마지막 순위를 꺼낸다
    if 해외순위_사진_불러오기() and (깐것 := cache.get(ck)):
        return 깐것
    result = _sort_us(rows, category)
    if result:
        cache.set(ck, result, US_SORTED_TTL)
    return result


def 미국표_다시쌓기() -> int:
    """지금 캐시에 있는 미국 시세를 순위표에 쌓고, 정렬해 둔 순위를 비운다.

    미국장이 열려 있는 동안 인기·S&P500 은 5분마다 새로 받는데(refresh_us_stocks),
    그 값이 표에는 표가 만료될 때(15분)에야 들어갔다. 받는 쪽에서 바로 쌓는다.
    이벤트 루프에서 부르지 않는다(_회차_담기 와 같은 까닭)."""
    with _표_잠금:
        rows = _표에_쌓기(_us_rows_from_cache())
        if len(rows) >= US_MIN_ROWS:
            cache.set(US_ROWS_CK, rows, US_ROWS_TTL)
    if len(rows) >= US_MIN_ROWS:
        # 순위도 이 자리에서 다시 만든다 — 비워만 두면 다음에 여는 사람이
        # 표를 다시 풀어 만드는 동안 기다린다
        _미국순위_모두_담기(rows)
    return len(rows)
