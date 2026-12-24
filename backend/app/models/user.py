"""회원 표."""
from sqlalchemy import Boolean, Column, DateTime, Integer, String
from sqlalchemy.sql import func

from app.db.database import Base


class User(Base):
    __tablename__ = "users"
    #: SQLite 는 맨 끝 줄을 지우면 그 번호를 다음 사람에게 다시 준다 — 탈퇴한 사람이 받아 둔 토큰(번호로 사람을 찾는다)이
    #  새로 가입한 사람의 것이 된다. 번호를 다시 쓰지 않게 한다(PostgreSQL 은 원래 다시 쓰지 않는다)
    __table_args__ = {"sqlite_autoincrement": True}

    id              = Column(Integer, primary_key=True, index=True)
    username        = Column(String(50), unique=True, index=True, nullable=False)
    email           = Column(String(200), unique=True, index=True, nullable=True)  # 선택
    hashed_password = Column(String(200), nullable=False)
    is_active            = Column(Boolean, default=True)
    is_admin             = Column(Boolean, default=False)
    is_community_banned  = Column(Boolean, default=False, nullable=True)
    oauth_provider  = Column(String(20), nullable=True, index=True)   # google / naver / kakao
    oauth_id        = Column(String(100), nullable=True, index=True)  # 제공자별 고유 사용자 ID
    created_at      = Column(DateTime(timezone=True), server_default=func.now())
    #: 예전 탈퇴의 표시 — 2026-12 까지는 탈퇴해도 계정만 닫고(is_active=False) 기록을 남겼다. 지금은 탈퇴하면 줄째로
    #  지우므로 새로 적히지 않는다. 남은 줄은 관리자 화면(유저 상세)에서 지운다.
    withdrawn_at    = Column(DateTime(timezone=True), nullable=True)
    #: 토큰의 판. 비밀번호를 바꾸거나 '다른 기기 로그아웃' 을 하면 1 오르고, 그 전에 나간 토큰은 모두 못 쓴다
    #  (core/deps.get_current_user). 비어 있으면(이 칸이 생기기 전의 줄) 0 으로 본다
    token_version   = Column(Integer, default=0, server_default="0", nullable=True)
