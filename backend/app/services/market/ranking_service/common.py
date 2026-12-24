"""순위 분류와 캐시 수명, 순위를 DB(RankingSnapshot)에 남기기 — 국내·해외가 같이 쓴다."""
import logging

log = logging.getLogger(__name__)


# 순위 캐시 수명.
#
# 예전에는 60초였다. 그런데 이 캐시를 채우는 Naver 갱신은 장중 60초,
# 휴장 중 10분 주기다. 즉 휴장 중에는 9분 동안 캐시가 비어 있었고, 그
# 사이 들어온 요청은 전부 '전일 종가(FDR)'로 순위를 새로 만들었다.
# 한국장은 하루 6시간 반만 열리므로, 대부분의 시간 동안 화면에 뜨는
# 순위가 어제 것이었다는 뜻이다. 게다가 그 계산은 2,872 종목을 훑는
# 일이라 요청이 몇 개만 겹쳐도 눈에 띄게 느려졌다.
#
# 캐시는 갱신 주기보다 넉넉히 길어야 한다. 스케줄러가 갱신할 때마다
# 덮어쓰므로, 길다고 값이 묵지 않는다 — 갱신과 갱신 사이에 구멍이
# 생기지 않게 하는 것이 목적이다.
RANK_TTL = 900          # 15분 (휴장 중 갱신 주기 10분보다 길게)

# 전체 종목을 훑어 만든 표를 잠깐 재사용한다. 카테고리가 7개라 이걸
# 안 하면 같은 계산을 7번 한다.
ROWS_TTL = 60
#: 분류 → 네이버 목록 이름. 거래대금·신고가·신저가도 네이버가 따로 매긴 목록이 있다 — 예전에는 그 셋이 없어 다른
#: 넷에서 어림했다(신고가는 그냥 '오늘 오른 종목' 이었다)
NAVER_RANK_KINDS = {
    "시가총액": "marketValue",
    "상승률":   "up",
    "하락률":   "down",
    "거래량":   "quantTop",
    "거래대금": "priceTop",
    "신고가":   "high52week",
    "신저가":   "low52week",
}

# 허용된 순위 카테고리 — 이 목록에 없는 값은 라우트에서 거절한다.
#
# 예전에는 검증이 없었다. category 가 그대로 캐시 키(rank:kr:{category})가 되고,
# 모르는 값이면 '시가총액'으로 취급해 2,873개 종목을 전부 정렬한 뒤 그 임의
# 키로 저장했다. 인증 없이 40번만 불러도 캐시가 4.3MB → 10.2MB 로 불었고,
# 500번이면 시세·차트·뉴스 캐시가 전부 밀려난다.
ALLOWED_CATEGORIES = tuple(NAVER_RANK_KINDS)
CATEGORY_PATTERN = "^(" + "|".join(ALLOWED_CATEGORIES) + ")$"


#: DB 를 못 읽었을 때 다시 읽기까지(초) — 예전엔 읽기 전에 '읽었다' 를 표시해, 서버가 뜰 때 DB 가 잠깐 안 되면 이
#: 프로세스 내내 나스닥 분류(나라 — 해외 회사 시가총액 바로잡기에 쓴다)를 다시 안 읽었다(점검)
_DB_다시읽기_초 = 60.0
#: 남기는 간격(초). 표는 5~10분마다 바뀐다 — 그때마다 쓸 까닭은 없다
US_SNAPSHOT_EVERY = 600


def _순위사진_쓰기(시장: str, 모두: dict) -> None:
    try:
        import math
        from datetime import datetime

        from app.db.database import SessionLocal
        from app.models.stock import RankingSnapshot
        깨끗 = {c: [{k: (None if isinstance(v, float) and not math.isfinite(v) else v)
                     for k, v in r.items()} for r in 줄들]
                for c, 줄들 in 모두.items() if 줄들}
        if not 깨끗:
            return
        db = SessionLocal()
        try:
            줄 = db.get(RankingSnapshot, 시장)
            if 줄:
                # 이번에 못 만든 분류는 지난 것을 둔다 — spark 로만 받는 동안은
                # 시가총액을 몰라 시가총액 순위가 안 서는데, 그걸로 남겨 둔
                # 시가총액 순위를 지우면 안 된다
                지난 = 줄.data if isinstance(줄.data, dict) else {}
                줄.data, 줄.fetched_at = {**지난, **깨끗}, datetime.utcnow()
            else:
                db.add(RankingSnapshot(market=시장, data=깨끗, fetched_at=datetime.utcnow()))
            db.commit()
        except Exception:
            db.rollback()
        finally:
            db.close()
    except Exception as e:
        log.debug("해외 순위 사진 남기기 실패: %s", type(e).__name__)
