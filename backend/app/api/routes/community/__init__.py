"""커뮤니티 API(/community) — 글·댓글·피드·프로필·알림·신고.

  _common        같이 쓰는 것: 쓰기 횟수 제한, 보이는 글의 조건, 프로필 이름·사진, 사진 검사
  schemas        받는 값과 그 한도(글·댓글·투표·태그)
  content        본문에 사진·포트폴리오를 담는 형식, 검색용 납작한 사본
  serialize      글·댓글을 답으로 바꾸기, 좋아요·투표 붙이기
  posts          글 — 목록·쓰기·고치기·지우기·좋아요·투표
  comments       댓글
  images         글 사진·프로필 사진을 파일로 내주기
  feed           전체 피드
  profiles       프로필·팔로우·활동
  notifications  알림 쌓기와 알림함
  reports        신고
"""
from fastapi import APIRouter

from app.api.fast_include import 길_붙이기

from . import comments, feed, images, notifications, posts, profiles, reports

router = APIRouter(prefix="/community", tags=["community"])

for _조각 in (posts, comments, images, feed, profiles, notifications, reports):
    길_붙이기(router, _조각.router)
