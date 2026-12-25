"""커뮤니티 API(/community) — 글·댓글·피드·프로필·알림·신고.

길(주소)이 있는 조각
  posts          글 — 목록·쓰기·고치기·지우기·좋아요·저장·투표
  comments       댓글
  images         글 사진·프로필 사진을 파일로 내주기
  feed           전체 피드 — 최신·인기·검색·팔로잉, 새 글이 있나
  me             내가 쓴 글·좋아요한 글·저장한 글
  profiles       프로필·팔로우·활동
  notifications  알림 쌓기와 알림함
  reports        신고(여럿이 신고하면 저절로 가리기)

같이 쓰는 조각
  _common           쓰기 횟수 제한, 보이는 글의 조건, 프로필 이름·사진 주소, 사진 검사
  schemas           받는 값과 그 한도(글·댓글·투표·태그)
  content           본문에 투표·포트폴리오·사진 이름을 담는 형식, 검색용 납작한 사본
  load              글 읽기 — 한 번의 질의로, 여럿이 보는 목록은 캐시로
  serialize         글·댓글을 답으로 바꾸기, 보는 사람마다 다른 것 붙이기
  photos            글 사진 받기·고치기·주소
  shared_portfolio  글에 붙은 포트폴리오를 비중으로
  reactions         좋아요·투표·저장 — 여럿이 동시에 눌러도 수가 맞게
  views             조회수
  blocks            차단
  removal           글·댓글 지우기(가리키는 것까지)
"""
from fastapi import APIRouter

from app.api.fast_include import 길_붙이기

from . import comments, feed, images, me, notifications, posts, profiles, reports

router = APIRouter(prefix="/community", tags=["community"])

for _조각 in (posts, comments, images, feed, me, profiles, notifications, reports):
    길_붙이기(router, _조각.router)
