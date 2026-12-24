"""주소(라우터). 받은 값과 '내 것인지' 를 확인하고, 셈과 받기는 services 에 맡긴다. 붙이는 곳은 main.py 맨 아래.

폴더로 나눈 것(폴더의 __init__.py 에 지도가 있다):
  stocks/      종목 상세 — 탭마다 파일 하나
  community/   글·댓글·피드·프로필·알림·신고
  backtest/    백테스트와 전략저장소
  admin/       관리자

한 파일로 된 것:
  auth         가입·로그인·비밀번호·소셜 로그인
  dashboard    지수·환율·금리·순위·뉴스
  search       종목 검색
  screening    조건으로 거르기, 조건 저장
  portfolio    내 자산 — 보유 종목·매매 기록·자산 그래프·배당 달력
  watchlist    관심종목
  alerts       가격 알림
  ipo          공모주
  gurus        투자 대가
  dm           1:1 대화
  push         웹 푸시 켜고 끄기
  clienterr    브라우저에서 난 오류 받기(관리자 화면에 보인다)
"""
