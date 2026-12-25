"""한 사람이 같은 것에 두 번 남지 않게 — 좋아요·저장·투표·팔로우·차단.

모델에는 두 칸 묶음의 유일 제약(UniqueConstraint)이 적혀 있지만, create_all 은 이미 있는 표를 건드리지 않는다. 제약 없이
만들어진 표에서는 'ON CONFLICT DO NOTHING' 이 아무것도 막지 못해, 두 번 누르면 두 줄이 된다. 그래서 서버가 뜬 뒤 한 번
확인하고(main._뒤늦은_손질), 없으면 겹친 줄을 하나만 남기고 붙인다. 이미 있으면 아무 일도 안 한다."""
import logging

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

log = logging.getLogger(__name__)

두칸 = (
    ("stock_post_likes", "post_id", "user_id"),
    ("stock_post_saves", "post_id", "user_id"),
    ("stock_comment_likes", "comment_id", "user_id"),
    ("stock_post_poll_votes", "post_id", "user_id"),
    ("user_follows", "follower_id", "following_id"),
    ("user_blocks", "blocker_id", "blocked_id"),
)


def 없는것(engine: Engine) -> list[tuple[str, str, str]]:
    """유일 제약도 유일 색인도 없는 (표, 칸, 칸)."""
    살피기 = inspect(engine)
    있는표 = set(살피기.get_table_names())
    볼표 = [표 for 표, _, _ in 두칸 if 표 in 있는표]
    if not 볼표:
        return []
    있는묶음 = {(열쇠[1], frozenset(색인["column_names"])) for 열쇠, 색인들
             in 살피기.get_multi_indexes(filter_names=볼표).items() for 색인 in 색인들 if 색인.get("unique")}
    있는묶음 |= {(열쇠[1], frozenset(제약["column_names"])) for 열쇠, 제약들
              in 살피기.get_multi_unique_constraints(filter_names=볼표).items() for 제약 in 제약들}
    return [(표, 가, 나) for 표, 가, 나 in 두칸 if 표 in 볼표 and (표, frozenset((가, 나))) not in 있는묶음]


def 붙이기(engine: Engine) -> int:
    """없는 것을 붙인다. 붙인 표 수를 돌려준다. 하나가 실패해도 나머지는 한다."""
    붙인수 = 0
    for 표, 가, 나 in 없는것(engine):
        try:
            with engine.begin() as conn:
                지운수 = conn.execute(text(
                    f"DELETE FROM {표} WHERE id NOT IN (SELECT MIN(id) FROM {표} GROUP BY {가}, {나})")).rowcount
                conn.execute(text(f"CREATE UNIQUE INDEX IF NOT EXISTS uq_{표}_{가}_{나} ON {표} ({가}, {나})"))
            붙인수 += 1
            log.info("%s 에 유일 색인을 붙였습니다(겹친 줄 %d개 지움)", 표, 지운수 or 0)
        except Exception as e:
            log.warning("%s 에 유일 색인을 못 붙였습니다: %s", 표, type(e).__name__)
    return 붙인수
