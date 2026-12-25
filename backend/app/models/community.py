"""커뮤니티의 표 — 글·댓글·좋아요·투표, 프로필·팔로우·차단, 알림, 1:1 대화, 신고, 공지·팝업."""
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import backref, deferred, relationship
from sqlalchemy.sql import func

from app.db.database import Base


class StockPost(Base):
    __tablename__ = "stock_posts"

    id         = Column(Integer, primary_key=True, index=True)
    symbol     = Column(String(20), nullable=False, index=True)
    market     = Column(String(10), nullable=False, index=True)
    user_id    = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    content    = Column(Text, nullable=False)          # JSON {"v":1,"title":"..","body":".."} or plain text
    like_count = Column(Integer, default=0)
    comment_count = Column(Integer, default=0)
    view_count = Column(Integer, default=0, server_default="0")
    # 이미지는 본문(content) 밖에 둔다.
    #
    # 예전에는 base64 문자열이 content JSON 안에 들어 있었다. 피드 한
    # 페이지(20개)를 읽으면 이미지 20장이 SELECT 에 딸려 와 약 2MB 를
    # 끌어오고, 그걸 전부 json.loads 했다. 응답에서만 빼봐야 읽는 비용은
    # 그대로였다.
    #
    # 원본 바이트로 넣는다 — base64 는 3바이트를 4글자로 부풀리므로 저장도
    # 33% 더 먹고, 내보낼 때 매번 디코딩해야 한다.
    has_image   = Column(Boolean, nullable=False, server_default="false", default=False)
    image_mime  = Column(String(30), nullable=True)
    # 검색용 납작한 사본 — 제목·본문·종목코드·태그를 소문자로 이어 붙인 것.
    # content 는 JSON 이라 DB 가 안을 못 본다. 매번 파싱해 걸러내면 글이
    # 늘수록 그대로 느려진다.
    # 아래 둘은 **필요할 때만** 읽는다(deferred). 글 한 줄을 읽을 때마다
    # 그림 바이트(수백 KB)와 검색용 글을 같이 끌어왔다 — 좋아요·댓글·투표·
    # 관리자 목록 어디서도 안 쓰는데. 쓰는 곳에서 꺼내면 그때 한 번 더 읽는다.
    search_text = deferred(Column(Text, nullable=True))
    image_data  = deferred(Column(LargeBinary, nullable=True))
    is_deleted  = Column(Boolean, default=False)
    is_blinded  = Column(Boolean, default=False, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    user     = relationship("User")
    likes    = relationship("StockPostLike",    back_populates="post",    cascade="all, delete-orphan")
    comments = relationship("StockComment",     back_populates="post",    cascade="all, delete-orphan")


class StockPostImage(Base):
    """글에 붙인 사진 한 장. 글 하나에 여러 장일 수 있다.

    주소에는 번호 대신 사진마다 새로 뽑은 글자(key)를 쓴다. 사진을 바꾸면 주소도 바뀌므로, 기기가 오래 들고 있어도
    옛 사진이 새 사진 자리에 나오지 않는다. 몇 번째 사진인지는 글(content)의 images 에 key 가 차례로 적혀 있다 —
    목록을 읽을 때 이 표를 안 본다."""
    __tablename__ = "stock_post_images"

    id         = Column(Integer, primary_key=True, index=True)
    post_id    = Column(Integer, ForeignKey("stock_posts.id"), nullable=False, index=True)
    key        = Column(String(32), nullable=False, unique=True)
    mime       = Column(String(30), nullable=False)
    #: 원본 바이트 — 사진을 내줄 때만 읽는다
    data       = deferred(Column(LargeBinary, nullable=False))
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class StockPostSave(Base):
    """저장한 글 — 나만 본다(글쓴이에게도 알리지 않는다)."""
    __tablename__ = "stock_post_saves"
    __table_args__ = (UniqueConstraint("post_id", "user_id"),)

    id         = Column(Integer, primary_key=True, index=True)
    post_id    = Column(Integer, ForeignKey("stock_posts.id"), nullable=False, index=True)
    user_id    = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class StockPostLike(Base):
    __tablename__ = "stock_post_likes"
    __table_args__ = (UniqueConstraint("post_id", "user_id"),)

    id      = Column(Integer, primary_key=True, index=True)
    post_id = Column(Integer, ForeignKey("stock_posts.id"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)

    post = relationship("StockPost", back_populates="likes")


class StockComment(Base):
    __tablename__ = "stock_comments"

    id         = Column(Integer, primary_key=True, index=True)
    post_id    = Column(Integer, ForeignKey("stock_posts.id"), nullable=False, index=True)
    parent_id  = Column(Integer, ForeignKey("stock_comments.id"), nullable=True, index=True)
    user_id    = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    content    = Column(Text, nullable=False)
    like_count = Column(Integer, default=0)
    is_deleted  = Column(Boolean, default=False)
    is_blinded  = Column(Boolean, default=False, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    user    = relationship("User")
    likes   = relationship("StockCommentLike", back_populates="comment", cascade="all, delete-orphan")
    replies = relationship("StockComment", foreign_keys=[parent_id],
                           backref=backref("parent", remote_side=[id]),
                           cascade="all, delete-orphan")
    post    = relationship("StockPost", back_populates="comments")


class StockCommentLike(Base):
    __tablename__ = "stock_comment_likes"
    __table_args__ = (UniqueConstraint("comment_id", "user_id"),)

    id         = Column(Integer, primary_key=True, index=True)
    comment_id = Column(Integer, ForeignKey("stock_comments.id"), nullable=False, index=True)
    user_id    = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)

    comment = relationship("StockComment", back_populates="likes")


class UserProfile(Base):
    __tablename__ = "user_profiles"

    id           = Column(Integer, primary_key=True, index=True)
    user_id      = Column(Integer, ForeignKey("users.id"), unique=True, nullable=False, index=True)
    nickname     = Column(String(50), nullable=True)
    avatar_color = Column(Integer, default=0)   # 0~7 preset index
    bio          = Column(String(200), nullable=True)
    avatar_url   = Column(Text, nullable=True)  # base64 data URL 프로필 사진
    # 받지 않기로 한 알림 종류를 쉼표로 이어 둔다 (예: "post_like,follow").
    # '켠 것'이 아니라 '끈 것'을 저장하는 이유: 비어 있으면 전부 켜진 상태가 되어
    # 기존 사용자에게 값을 채워 넣지 않아도 되고, 나중에 알림 종류가 늘어도
    # 컬럼을 추가할 필요가 없다.
    noti_disabled = Column(String(200), nullable=True)
    updated_at   = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    user = relationship("User")


class UserFollow(Base):
    __tablename__ = "user_follows"
    __table_args__ = (UniqueConstraint("follower_id", "following_id"),)

    id           = Column(Integer, primary_key=True, index=True)
    follower_id  = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    following_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    created_at   = Column(DateTime(timezone=True), server_default=func.now())


class StockPostPollVote(Base):
    __tablename__ = "stock_post_poll_votes"
    __table_args__ = (UniqueConstraint("post_id", "user_id"),)

    id           = Column(Integer, primary_key=True, index=True)
    post_id      = Column(Integer, ForeignKey("stock_posts.id"), nullable=False, index=True)
    user_id      = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    option_index = Column(Integer, nullable=False)
    created_at   = Column(DateTime(timezone=True), server_default=func.now())


class Notification(Base):
    """내 글·댓글에 생긴 반응을 모아 보여준다.

    읽지 않은 개수를 자주 물어보게 되므로 (user_id, is_read) 조합으로 찾는 일이
    가장 잦다. 그래서 단일 컬럼 인덱스 대신 복합 인덱스를 둔다.
    actor_id는 '누가' 했는지 — 알림 목록에서 이름·프로필 사진을 함께 보여준다.
    """
    __tablename__ = "notifications"
    __table_args__ = (
        Index("ix_notifications_user_unread", "user_id", "is_read", "created_at"),
    )

    id         = Column(Integer, primary_key=True, index=True)
    user_id    = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)   # 받는 사람
    actor_id   = Column(Integer, ForeignKey("users.id"), nullable=True)                # 행동한 사람
    kind       = Column(String(20), nullable=False)   # comment, reply, post_like, comment_like, follow
    post_id    = Column(Integer, ForeignKey("stock_posts.id"), nullable=True, index=True)
    comment_id = Column(Integer, ForeignKey("stock_comments.id"), nullable=True)
    preview    = Column(String(100), nullable=True)   # 댓글 내용 앞부분 — 목록에서 바로 보이게
    # 가격 알림(kind="price_alert")이 가리키는 종목. 눌렀을 때 그 종목으로
    # 갈 수 있어야 알림이 쓸모 있다 — "8만원 닿았다" 만 보고 끝나면
    # 어차피 직접 찾아 들어가야 한다.
    symbol     = Column(String(20), nullable=True)
    market     = Column(String(10), nullable=True)
    is_read    = Column(Boolean, default=False, nullable=False, server_default="false")
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class SitePopup(Base):
    __tablename__ = "site_popups"

    id         = Column(Integer, primary_key=True, index=True)
    popup_type = Column(String(20), default="info")   # info, warning, event, feature
    title      = Column(String(200), nullable=False)
    content    = Column(Text, nullable=True)
    link_url   = Column(String(500), nullable=True)
    link_text  = Column(String(100), nullable=True)
    bg_color   = Column(String(20), default="blue")
    is_active  = Column(Boolean, default=True)
    starts_at  = Column(DateTime(timezone=True), nullable=True)
    ends_at    = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class UserBlock(Base):
    """차단 — 차단한 사람과 차단당한 사람 사이에는 메시지가 오가지 않는다(어느 쪽에서도).

    차단당한 사람에게는 '차단당했다' 고 알리지 않는다 — '메시지를 보낼 수 없어요' 로만 보인다.
    알리면 다른 계정으로 다시 찾아오게 만든다."""
    __tablename__ = "user_blocks"
    __table_args__ = (UniqueConstraint("blocker_id", "blocked_id"),)

    id         = Column(Integer, primary_key=True, index=True)
    blocker_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    blocked_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class DmThread(Base):
    """1:1 대화방 — 사용자: "상대방이랑 채팅도 할 수 있도록 해줘".

    두 사람에 방은 하나다. user_a_id < user_b_id 로 줄 세워 한 줄만 둔다 — (나, 너)·(너, 나) 가 따로 생기면 같은 대화가
    둘로 갈린다.

    사람마다 따로 둘 것이 셋이라 a_·b_ 짝으로 둔다:
      read_id     어디까지 읽었나(그 번호 이하는 읽음) — 안 읽은 수·상대의 '읽음' 표시
      cleared_id  '나가기' 한 곳 — 그 번호 이하는 내 화면에 안 나온다. 새 메시지가 오면 방이 다시 보인다
    last_message_id 는 외래키를 걸지 않는다 — 메시지와 서로 가리키면 지우는 순서가 꼬인다(탈퇴 정리)."""
    __tablename__ = "dm_threads"
    __table_args__ = (UniqueConstraint("user_a_id", "user_b_id"),)

    id              = Column(Integer, primary_key=True, index=True)
    user_a_id       = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    user_b_id       = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    last_message_id = Column(Integer, nullable=True)
    last_message_at = Column(DateTime(timezone=True), nullable=True, index=True)
    a_read_id       = Column(Integer, nullable=False, default=0, server_default="0")
    b_read_id       = Column(Integer, nullable=False, default=0, server_default="0")
    a_cleared_id    = Column(Integer, nullable=False, default=0, server_default="0")
    b_cleared_id    = Column(Integer, nullable=False, default=0, server_default="0")
    created_at      = Column(DateTime(timezone=True), server_default=func.now())


class DmMessage(Base):
    """대화방의 메시지 한 줄. 번호(id)가 곧 차례다 — 읽음·나가기·불러오기가 모두 번호로 잰다.

    지우기(보낸 사람)와 가리기(신고 처리)는 줄을 남겨 둔다 — 지운 자리를 '삭제된 메시지예요' 로 보여야 대화의
    앞뒤가 맞고, 신고된 메시지는 처리를 취소할 수 있어야 한다."""
    __tablename__ = "dm_messages"
    __table_args__ = (Index("ix_dm_messages_thread_id_id", "thread_id", "id"),)

    id         = Column(Integer, primary_key=True, index=True)
    thread_id  = Column(Integer, ForeignKey("dm_threads.id"), nullable=False, index=True)
    sender_id  = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    body       = Column(Text, nullable=False)
    is_deleted = Column(Boolean, nullable=False, default=False, server_default="false")
    is_blinded = Column(Boolean, nullable=False, default=False, server_default="false")
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class Report(Base):
    __tablename__ = "reports"

    id          = Column(Integer, primary_key=True, index=True)
    reporter_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    post_id     = Column(Integer, ForeignKey("stock_posts.id"), nullable=True, index=True)
    comment_id  = Column(Integer, ForeignKey("stock_comments.id"), nullable=True, index=True)
    #: 1:1 대화의 메시지 신고 — 받은 사람만 신고할 수 있다(routes/dm.py)
    message_id  = Column(Integer, ForeignKey("dm_messages.id"), nullable=True, index=True)
    reason      = Column(String(200), nullable=False)
    status      = Column(String(20), default="pending")  # pending, resolved, dismissed
    #: 처리할 때 **무엇을 했나** — blind / delete / dismiss. '처리 취소' 가 이걸 보고
    #  되돌린다. 없으면 무엇을 되돌려야 할지 몰라, 작성자가 스스로 지운 글까지
    #  되살릴 수 있다.
    #  auto 는 처리 전(pending)에만 붙는다 — 신고가 여러 사람에게서 모여 저절로 가려졌다는 표시다
    #  (routes/community/reports.py). 관리자가 '기각' 하면 이걸 보고 다시 보이게 한다.
    action      = Column(String(20), nullable=True)
    created_at  = Column(DateTime(timezone=True), server_default=func.now())

    reporter = relationship("User")
