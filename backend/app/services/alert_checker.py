"""걸어 둔 가격 알림이 조건에 닿았는지 본다.

값이 거의 안 드는 것이 요점이다.

  · 새로 조회하지 않는다. 이미 받아 둔 price:{symbol} 캐시만 읽는다.
    시세는 주기 갱신이 계속 받아 오고 있으므로 그걸로 충분하다.
  · 켜져 있는 알림만 훑는다. 한 번 울린 것은 스스로 꺼진다.
  · 캐시에 값이 없는 종목은 그냥 넘어간다. 그 종목을 받아 오는 것은
    이 함수가 할 일이 아니다 — 다음 회차에 시세가 들어오면 그때 본다.
    받아 오는 것은 scheduler.알림종목_시세_받기 다(켜진_알림종목 을 1분마다 받는다).

울릴 때는 새 알림 파이프라인을 안 만들고 기존 notifications 표에
kind="price_alert" 로 한 줄 넣는다. 종·읽지않음·목록이 이미 다 돌아간다.
"""
import logging

from app.services.listings.ticker_service import get_display_name

log = logging.getLogger(__name__)

#: 한 회차에 볼 최대 알림 수. 사용자가 늘면 여기가 커지는데,
#: 캐시만 읽어도 수만 건이면 0.15 CPU 에 얹힌다.
한회차_최대 = 2000
#: 한 회차에 한 사람 몫으로 보는 알림 수 — 알림 상한(routes/alerts.최대_알림수)과 같다. 예전엔 켜진 것을 순서
#  없이 2000개만 봤다. 상한을 넘겨 켜 둔 사람(예전 길의 빈틈)이나 알림이 많은 몇 사람이 그 2000을 채우면 나머지
#  사람들의 알림은 영영 안 울렸다(점검). 사람마다 30개까지, 사람 순서는 회차마다 돌아가며 본다.
한사람_최대 = 30
#: 지난 회차에 2000개를 다 채웠을 때 마지막으로 본 사람 — 다음 회차는 그 다음 사람부터 본다(0 이면 처음부터)
_다음_사람 = [0]


def _순번(PriceAlert):
    """사람마다 알림에 붙인 순번(1, 2, …) — 오래 건 것부터"""
    from sqlalchemy import func
    return func.row_number().over(partition_by=PriceAlert.user_id, order_by=PriceAlert.id)


def _값(symbol: str) -> "float | None":
    from app.core.cache import cache
    p = cache.get(f"price:{symbol}") or cache.get_stale(f"price:{symbol}")
    v = (p or {}).get("price")
    try:
        return float(v) if v else None
    except (TypeError, ValueError):
        return None


def _닿았나(방향: str, 목표: float, 지금: float) -> bool:
    return 지금 >= 목표 if 방향 == "above" else 지금 <= 목표


def _문구(이름: str, 방향: str, 목표: float, 지금: float, 시장: str) -> str:
    돈 = (lambda v: f"{v:,.0f}원") if 시장 == "KR" else (lambda v: f"${v:,.2f}")
    말 = "이상" if 방향 == "above" else "이하"
    return f"{이름} {돈(목표)} {말} — 지금 {돈(지금)}"


def 확인하기() -> int:
    """조건에 닿은 알림을 울린다. 울린 개수를 돌려준다.

    스케줄러에서 부른다. 어떤 예외도 밖으로 안 내보낸다 — 알림 확인이
    주기 갱신 전체를 멈춰 세우면 고치려던 것보다 나쁘다."""
    try:
        from datetime import datetime, timezone

        from app.db.database import SessionLocal
        from app.models.community import Notification
        from app.models.stock import PriceAlert
    except Exception as e:
        log.debug("알림 확인 건너뜀: %s", type(e).__name__)
        return 0

    db = SessionLocal()
    울린수 = 0
    새것들: list = []
    try:
        from sqlalchemy import case, select
        안쪽 = (select(PriceAlert.id.label("aid"), _순번(PriceAlert).label("rn"))
                .where(PriceAlert.is_active.is_(True))).subquery()
        시작 = _다음_사람[0]
        켜진것 = (db.query(PriceAlert)
                  .join(안쪽, 안쪽.c.aid == PriceAlert.id)
                  .filter(안쪽.c.rn <= 한사람_최대)
                  .order_by(case((PriceAlert.user_id > 시작, 0), else_=1), PriceAlert.user_id, 안쪽.c.rn)
                  .limit(한회차_최대).all())
        # 이번에 다 채웠으면(못 본 사람이 남았을 수 있다) 다음 회차는 마지막 사람 다음부터 — 늘 같은 사람들만 보지 않게
        _다음_사람[0] = 켜진것[-1].user_id if len(켜진것) >= 한회차_최대 else 0
        if not 켜진것:
            return 0

        이제 = datetime.now(timezone.utc)
        for a in 켜진것:
            지금 = _값(a.symbol)
            if 지금 is None:
                continue                      # 시세가 아직 없다. 다음 회차에
            if not _닿았나(a.direction, a.target, 지금):
                continue

            울림 = Notification(
                user_id=a.user_id,
                actor_id=None,                # 사람이 한 일이 아니다
                kind="price_alert",
                symbol=a.symbol, market=a.market,
                preview=_문구(get_display_name(a.symbol, a.market, a.name or a.symbol),
                              a.direction, a.target, 지금, a.market)[:100],
            )
            db.add(울림)
            새것들.append(울림)
            """한 번 울리면 스스로 끈다.

            8만원을 넘나드는 동안 계속 울리면 알림 화면이 그 종목 하나로
            뒤덮인다. 다시 받고 싶으면 사용자가 켠다 — 그게 '알림을 봤다'
            는 뜻이다."""
            a.is_active = False
            a.fired_at = 이제
            a.fired_price = 지금
            울린수 += 1

        if 울린수:
            db.flush()
            새id = [n.id for n in 새것들]
            db.commit()
            log.info("가격 알림 %d건 울림", 울린수)
            # 앱을 닫고 기다리는 사람에게는 휴대폰으로 — 뒤에서 보낸다(이 함수는 기다리지 않는다)
            from app.services import push_service
            push_service.알림_보내기(새id)
        return 울린수
    except Exception as e:
        try:
            db.rollback()
        except Exception:
            pass
        log.warning("가격 알림 확인 실패: %s", type(e).__name__)
        try:
            from app.core import errors
            errors.남기기("가격 알림 확인", e)
        except Exception:
            pass
        return 0
    finally:
        try:
            db.close()
        except Exception:
            pass


def 켜진_알림종목() -> list[tuple[str, str]]:
    """켜져 있는 알림이 걸린 (종목, 시장) — 겹치지 않게.

    확인하기() 는 캐시만 읽으므로, 이 종목들의 시세는 누군가 받아 줘야 한다
    (scheduler.알림종목_시세_받기). 어떤 예외도 안 내보낸다 — 못 읽으면 빈 목록."""
    try:
        from app.db.database import SessionLocal
        from app.models.stock import PriceAlert
    except Exception as e:
        log.debug("알림 종목 읽기 건너뜀: %s", type(e).__name__)
        return []

    db = SessionLocal()
    try:
        # 사람마다 30개까지만 세고(한사람_최대), 사람들의 첫 번째 알림 종목 → 두 번째 … 순으로 고르게 — 예전엔
        # 순서 없는 겹침 없는 2000개라, 종목을 잔뜩 건 몇 사람이 그 자리를 다 채울 수 있었다(점검)
        from sqlalchemy import func, select
        안쪽 = (select(PriceAlert.symbol.label("sym"), PriceAlert.market.label("mkt"), _순번(PriceAlert).label("rn"))
                .where(PriceAlert.is_active.is_(True))).subquery()
        쌍 = (db.query(안쪽.c.sym, 안쪽.c.mkt)
              .filter(안쪽.c.rn <= 한사람_최대)
              .group_by(안쪽.c.sym, 안쪽.c.mkt)
              .order_by(func.min(안쪽.c.rn), 안쪽.c.sym)
              .limit(한회차_최대).all())
        return [(s, m) for s, m in 쌍]
    except Exception as e:
        log.debug("알림 종목 읽기 실패: %s", type(e).__name__)
        return []
    finally:
        try:
            db.close()
        except Exception:
            pass
