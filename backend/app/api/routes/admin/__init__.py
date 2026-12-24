"""관리자 전용 API(/admin). 공지·팝업을 읽는 길만 누구나 부른다(banners).

  _common      관리자 확인, 횟수 제한, 관리자가 한 일 기록
  stats        가입·방문·인기 종목·검색어·사용 통계
  system       서버 상태 — DB·메모리·뉴스·금리 원천·오류 기록·캐시
  sec_contact  SEC 에 알리는 연락 이메일(투자 대가 메뉴)
  users        회원 목록·상세·정지·관리자 내리기·지우기
  content      글·댓글 살펴보기와 가리기
  banners      공지와 팝업
  reports      신고 처리
  logs         관리자가 한 일 목록
"""
from fastapi import APIRouter

from app.api.fast_include import 길_붙이기

from . import banners, content, logs, reports, sec_contact, stats, system, users

router = APIRouter(prefix="/admin", tags=["관리자"])

for _조각 in (stats, system, sec_contact, users, content, banners, reports, logs):
    길_붙이기(router, _조각.router)
