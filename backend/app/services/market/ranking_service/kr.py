"""국내 순위 — 네이버 목록으로 만들고, 막히면 남겨 둔 순위나 전일 종가로."""
import asyncio
import logging
import threading
import time

from app.core.cache import cache
from app.services.listings.ticker_service import get_fdr_price, get_kr_db

from .common import (
    _DB_다시읽기_초,
    ALLOWED_CATEGORIES,
    NAVER_RANK_KINDS,
    RANK_TTL,
    ROWS_TTL,
    US_SNAPSHOT_EVERY,
    _순위사진_쓰기,
)
from .kr_naver import fetch_naver_rank

log = logging.getLogger(__name__)


def 상장주식수(symbol: str) -> int:
    """종목의 상장주식수. 모르면 0.

    KRX(또는 그 CSV 사본)가 종목 목록과 함께 주는 값이라 정확하고, 분할·
    증자 때만 바뀌므로 하루 한 번 받아도 충분하다."""
    p = get_fdr_price(symbol) or {}
    return int(p.get("shares") or 0)


def _시가총액(symbol: str, price: float, p: dict) -> int:
    """시가총액 = 현재가 × 상장주식수.

    남이 만든 숫자를 받아 쓰는 대신 직접 계산한다. 이유가 둘 있다.

    1) 정확하다. 예전에는 Naver 시세 HTML 의 표에서 '몇 번째 칸'인지로
       시총을 읽었다. 네이버가 컬럼을 하나 끼워 넣으면 옆 칸(액면가 같은
       것)을 시총으로 읽게 되는데, 숫자가 나오긴 하므로 아무도 눈치채지
       못한다. 실제로 시가총액 순위에서 삼성전자가 사라지는 일이 있었다.
       거래대금 순위는 다른 페이지라 멀쩡했던 것이 단서였다.

    2) 최신이다. 주식수는 거의 안 변하고 가격만 변하므로, 실시간 가격을
       곱하면 시총도 실시간이 된다. 받아온 시총 값은 전일 종가 기준이다.

    주식수를 모르는 종목만 받아온 값을 쓴다 (신규 상장 직후 등)."""
    n = int(p.get("shares") or 0) or 상장주식수(symbol)
    if n > 0 and price > 0:
        return int(price * n)

    # 여기까지 오면 계산을 못 한 것이다. 넘겨받은 p 에만 시총이 있는지
    # 보면 안 된다 — p 가 실시간 시세면 거기엔 시총 칸이 아예 없다.
    #
    # 그래서 실제로 이런 일이 났다. 사람이 많이 보는 종목일수록 실시간
    # 시세가 채워져 있는데, 그 종목들만 시총이 0 이 되어 순위에서 통째로
    # 빠졌다. 시가총액 1위인 삼성전자가 가장 먼저 사라졌다.
    #
    # 목록과 함께 받아 둔 값이 있으면 그걸 쓴다. 전일 종가 기준이라
    # 정확하진 않지만, 0 으로 만들어 순위에서 지워 버리는 것보다는 낫다.
    if 받아둔것 := int(p.get("market_cap") or 0):
        return 받아둔것
    from app.services.listings.ticker_service import get_fdr_price
    return int((get_fdr_price(symbol) or {}).get("market_cap") or 0)


# ── FDR 전체 종목 기반 순위 ────────────────────────────────
def _build_all_kr_rows() -> list[dict]:
    """FDR 캐시에서 전체 KRX 종목 데이터 구성.

    2,872 종목을 훑는다. 카테고리마다 새로 만들면 같은 일을 7번 하므로
    결과를 짧게 캐시해 둔다."""
    if cached := cache.get("rank:kr:_rows"):
        return cached
    kr_db = get_kr_db()
    rows = []
    for item in kr_db:
        sym = item["s"]
        fdr = get_fdr_price(sym)
        live = cache.get(f"price:{sym}") or cache.get_stale(f"price:{sym}")
        # 실시간 캐시 우선, 없으면 FDR 일봉 데이터
        p = (live if live and live.get("price") and not live.get("_demo") else None) or fdr
        if not p or not p.get("price"):
            continue
        price  = p.get("price") or 0
        volume = p.get("volume") or 0
        rows.append({
            "symbol":      sym,
            "name":        item["n"],
            "market":      item["x"],
            "price":       price,
            "change":      p.get("change") or 0,
            "change_rate": p.get("change_rate") or 0,
            "volume":      volume,
            "amount":      (price * volume) if price and volume else 0,
            "market_cap":  _시가총액(sym, price, p),
            "high":        p.get("high") or 0,
            "low":         p.get("low") or 0,
        })
    if rows:
        cache.set("rank:kr:_rows", rows, ROWS_TTL)
    return rows


def _sort_kr(rows: list[dict], category: str) -> list[dict]:
    # 가격을 모르는 종목은 순위표에 넣지 않는다. 예전에는 뒤에 붙여
    # 100위 안을 채웠는데, '거래량 순위'인데 거래량을 모르는 종목이
    # 43위에 앉아 있으면 그 표는 순위표가 아니다.
    sortable = [r for r in rows if r.get("price")]

    if category == "상승률":
        sortable.sort(key=lambda x: x.get("change_rate") or -9999, reverse=True)
    elif category == "하락률":
        sortable.sort(key=lambda x: x.get("change_rate") or 9999)
    elif category == "거래대금":
        sortable.sort(key=lambda x: x.get("amount") or 0, reverse=True)
    elif category == "거래량":
        sortable.sort(key=lambda x: x.get("volume") or 0, reverse=True)
    elif category == "신고가":
        # 당일 등락률 상위 (신고가 근접)
        sortable = [r for r in sortable if (r.get("change_rate") or 0) > 0]
        sortable.sort(key=lambda x: x.get("change_rate") or 0, reverse=True)
    elif category == "신저가":
        # 당일 등락률 하위 (신저가 근접)
        sortable = [r for r in sortable if (r.get("change_rate") or 0) < 0]
        sortable.sort(key=lambda x: x.get("change_rate") or 0)
    else:  # 시가총액
        sortable.sort(key=lambda x: x.get("market_cap") or 0, reverse=True)

    # 번호는 복사본에 매긴다(_sort_us 와 같은 이유) — 내보낼 100줄만
    return [dict(r, rank=i + 1) for i, r in enumerate(sortable[:100])]


# ── 공개 인터페이스 ────────────────────────────────────────
#: 네이버를 못 받아 전일 종가(FDR)로 만든 대체 순위의 수명.
#: 오래 담아 두면 네이버가 돌아와도 그동안 어제 순위를 낸다.
FDR_RANK_TTL = 60

#: 대체 순위를 만들 수 있는 최소 종목 수. 전일 종가 표가 비어 있으면(KRX 가 막힌 날) 방금 누가 본 몇 종목만 값이
#: 있는데, 그것으로 줄을 세우면 '국내 1위 …, 2위 …' 하고 끝나는 두 줄짜리 순위가 됐다(사용자: "국내순위가 안나와")
KR_MIN_ROWS = 100


def get_kr_rankings(category: str = "시가총액") -> list[dict]:
    """국내 순위 — 담아 둔 것이 없을 때만 쓰는 **대체 경로**(전일 종가 기준).

    평소 순위는 refresh_kr_rankings_from_naver 가 네이버 순위 목록으로 만든다."""
    ck = f"rank:kr:{category}"
    cached = cache.get(ck)
    if cached:
        return cached

    # 캐시가 막 만료됐을 뿐이라면, 몇 분 전 실시간 순위가 어제 종가로 새로
    # 만든 순위보다 훨씬 정확하다. 스케줄러가 곧 갱신해 준다.
    if stale := cache.get_stale(ck):
        return stale

    rows = _build_all_kr_rows()
    if len(rows) < KR_MIN_ROWS:
        return []
    result = _sort_kr(rows, category)
    if result:
        cache.set(ck, result, FDR_RANK_TTL)
    return result


def _시가총액_다시매기기(rows: list[dict]) -> list[dict]:
    """시가총액 순위를 현재가 × 상장주식수 로 다시 매겨 줄 세운다.

    받은 시가총액을 그대로 믿지 않는다. 예전에는 '캐시 값과 파싱
    값 중 큰 쪽' 을 골랐는데, 한쪽이 엉뚱하게 크면 그 종목이 그대로 1위가
    됐다. 실제로 시가총액 순위에서 삼성전자가 사라졌다. 현재가 × 상장주식수는
    추측이 아니다 — 계산할 수 없는 종목만 받아 온 값을 쓴다.

    가격은 방금 받은 네이버 값을 쓰고, **신선한** 실시간 시세가 있을 때만
    그것으로 바꾼다. 예전에는 지난 값(get_stale)까지 꺼내 덮었다. 그 값은
    몇 시간·며칠 묵은 것일 수 있어서, 1분 전에 받은 가격을 어제 가격으로
    바꿔 놓고 등락률은 네이버 것 그대로 두었다 — 가격과 등락률이 서로
    맞지 않는 줄이 순위에 섞였다. 실시간 값으로 바꿀 때는 등락도 같이 바꾼다."""
    for r in rows:
        sym = r["symbol"]
        실시간 = cache.get(f"price:{sym}") or {}
        if 실시간.get("price") and not 실시간.get("_demo"):
            r["price"] = 실시간["price"]
            if 실시간.get("change_rate") is not None:
                r["change_rate"] = 실시간["change_rate"]
                r["change"] = 실시간.get("change", r.get("change"))
        # 주식수를 모를 때 쓸 값 — 방금 읽은 이 줄의 시가총액이 전일 값보다 낫다
        계산 = _시가총액(sym, r.get("price") or 0, {**r, **실시간})
        if 계산 > 0:
            r["market_cap"] = 계산
    rows.sort(key=lambda x: x.get("market_cap") or 0, reverse=True)
    return rows


#: 국내 순위 사진(ranking_snapshots 의 'KR' 줄) — 해외와 같은 까닭이다. 순위가 메모리에만 있어, 서버가 잠들었다 깨면
#: 네이버가 답할 때까지(장 시작 전 한 시간은 네이버도 비어 있다) 국내 순위 카드가 비었다
_국내사진 = {"불러옴": False, "실패때": -1e9, "남긴때": 0.0, "남긴기준": 0}


def _국내사진_남기기(모두: dict, 기준: int) -> None:
    지금 = time.time()
    # 읽기 전에는 쓰지 않고, 마지막 체결이 그대로면(장이 끝났다) 같은 것을 또 쓰지 않는다
    if (not _국내사진["불러옴"] or 지금 - _국내사진["남긴때"] < US_SNAPSHOT_EVERY
            or 기준 == _국내사진["남긴기준"]):
        return
    _국내사진.update(남긴때=지금, 남긴기준=기준)
    threading.Thread(target=_순위사진_쓰기, args=("KR", 모두), daemon=True).start()


def 국내순위_사진_불러오기() -> bool:
    """DB 에 남긴 마지막 국내 순위를 '지난 순위' 로 깐다(프로세스당 한 번). DB 를 읽으므로 스레드에서 부른다.

    1초만 신선한 값으로 담는다 — 부르는 쪽(_get_kr_rankings)이 지난 순위로 다룬다: 장이 닫혀 있으면 곧바로 보여 주고
    뒤에서 새로 받고, 장중이면 새로 받는 동안만 기다린다. 줄마다 언제 값인지(as_of) 실려 있다."""
    if _국내사진["불러옴"] or time.monotonic() - _국내사진["실패때"] < _DB_다시읽기_초:
        return False
    try:
        from app.db.database import SessionLocal
        from app.models.stock import RankingSnapshot
        db = SessionLocal()
        try:
            줄 = db.get(RankingSnapshot, "KR")
        finally:
            db.close()
    except Exception as e:
        log.debug("국내 순위 사진 읽기 실패: %s", type(e).__name__)
        _국내사진["실패때"] = time.monotonic()
        return False
    _국내사진["불러옴"] = True
    깐것 = {}
    for c, 줄들 in (줄.data if 줄 and isinstance(줄.data, dict) else {}).items():
        ck = f"rank:kr:{c}"
        if c in ALLOWED_CATEGORIES and 줄들 and not (cache.get(ck) or cache.get_stale(ck)):
            cache.set(ck, 줄들, 1)
            깐것[c] = len(줄들)
    if 깐것:
        log.info("국내 순위 사진을 깔았다 (%s)", ", ".join(f"{c} {n}" for c, n in 깐것.items()))
    return bool(깐것)


async def _국내순위_만들기() -> bool:
    """네이버 순위 목록 일곱 가지를 한꺼번에 받아 담는다 — 차례로 받으면 일곱 배가 걸려, 순위를 처음 여는 사람이 그동안
    기다린다. 못 받은 분류는 지난 것을 그대로 둔다."""
    global _국내갱신_실패
    if not _국내사진["불러옴"]:
        await asyncio.to_thread(국내순위_사진_불러오기)
    분류들 = list(NAVER_RANK_KINDS)
    받은것 = await asyncio.gather(*(fetch_naver_rank(c) for c in 분류들), return_exceptions=True)
    답 = {c: r for c, r in zip(분류들, 받은것) if isinstance(r, tuple)}
    표 = {c: 줄들 for c, (줄들, _장) in 답.items() if 줄들}
    장전 = any(장 == "PREOPEN" for _줄들, 장 in 답.values())
    if not 표 and not 장전:
        _국내갱신_실패 = time.time()
        log.warning("국내 순위: 네이버 순위 목록을 하나도 못 받았다")
        return False
    _국내갱신_실패 = 0.0
    if 장전:
        # 장 시작 전(08~09시) — 네이버가 하루치를 비운다(상승·하락·거래량·거래대금은 0줄, 시가총액은 등락이 모두 0).
        # 지난 장의 순위가 아직 맞는 순위다 — 그대로 두고 수명만 늘린다. 아직 없는 분류만 받은 것으로 채운다
        for c in 분류들:
            ck = f"rank:kr:{c}"
            if 지난 := (cache.get(ck) or cache.get_stale(ck)):
                cache.set(ck, 지난, RANK_TTL)
                표.pop(c, None)
    if "시가총액" in 표:
        _시가총액_다시매기기(표["시가총액"])

    지금 = int(time.time())
    담은것 = {}
    for 분류, 줄들 in 표.items():
        # 언제의 순위인가 — 마지막 체결 때. 쉬는 날에 받아도 '지금 기준' 이라고 적지 않는다(화면이 'M/D HH:MM 기준')
        때 = max((r.get("_체결") or 0 for r in 줄들), default=0)
        기준 = min(때, 지금) if 때 else 지금
        담은것[분류] = [{**{k: v for k, v in r.items() if not k.startswith("_")}, "rank": i + 1, "as_of": 기준}
                     for i, r in enumerate(줄들[:100])]
        cache.set(f"rank:kr:{분류}", 담은것[분류], RANK_TTL)
    if 담은것:
        log.info("국내 순위 갱신: %s", ", ".join(f"{k} {len(v)}" for k, v in 담은것.items()))
        if not 장전:
            _국내사진_남기기(담은것, max(v[0]["as_of"] for v in 담은것.values()))
    return True


#: 지금 돌고 있는 국내 순위 갱신 (refresh_kr_rankings_from_naver 참고)
_국내갱신: "asyncio.Task | None" = None

#: 마지막으로 네이버에서 하나도 못 받은 시각. 막혀 있는 동안 순위를 여는
#: 사람마다 새로 받기를 기다리게(최대 6초) 하지 않으려고 둔다
_국내갱신_실패: float = 0.0
국내갱신_쉬는초 = 60


def 국내갱신_막힘() -> bool:
    """방금(국내갱신_쉬는초 안에) 네이버에서 하나도 못 받았는가."""
    return time.time() - _국내갱신_실패 < 국내갱신_쉬는초


async def refresh_kr_rankings_from_naver() -> bool:
    """국내 순위를 새로 만든다. 이미 만드는 중이면 그 결과를 같이 기다린다.

    스케줄러·시작 프리페치·순위를 여는 사람이 같은 순간에 부를 수 있다.
    따로 돌면 네이버에 같은 목록 일곱을 겹쳐 묻는다. 기다리던 쪽이 시간
    상한으로 그만둬도(wait_for) 갱신 자체는 끝까지 돈다(shield)."""
    global _국내갱신
    loop = asyncio.get_running_loop()
    작업 = _국내갱신
    if 작업 is None or 작업.done() or 작업.get_loop() is not loop:
        작업 = _국내갱신 = loop.create_task(_국내순위_만들기())
    return await asyncio.shield(작업)
