"""앱 설정 — 관리자 화면에서 바꾸는 값(열쇠 → 글).

첫 손님은 SEC 연락 이메일이다. SEC 는 자료를 받아 가는 앱에 '이름 + 연락받을 이메일' 을 요구하는데, 예전엔
Render 환경변수(SEC_USER_AGENT)로만 넣을 수 있어 관리자가 Render 대시보드를 찾아 들어가야 했다(사용자: "다른 방법
없어"). 저장소가 공개라 코드에는 못 넣는다 — 그래서 DB 에 둔다."""
from sqlalchemy import Column, DateTime, String, Text

from app.db.database import Base


class AppSetting(Base):
    __tablename__ = "app_settings"

    key = Column(String(60), primary_key=True)
    value = Column(Text, nullable=False, default="")
    updated_at = Column(DateTime, nullable=False)
