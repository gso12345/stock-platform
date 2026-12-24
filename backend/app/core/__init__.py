"""어디서나 쓰는 바탕. services 와 routes 에 기대지 않는다 — 종목 목록을 들여다보는 trends·memory 두 곳만 빼고.

설정·사람
  config            환경변수
  deps              로그인한 사람 꺼내기, 로그인 필수
  security          비밀번호 해시와 로그인 토큰
  oauth             소셜 로그인 공급자
  webpush           웹 푸시의 암호화

받기 — 바깥에 묻는 규칙
  http              함께 쓰는 연결
  cache             메모리 캐시
  fetchcache        캐시 먼저, 빈손도 기억, 낡은 값 먼저 주고 뒤에서 새로
  single_flight     같은 것을 동시에 두 번 받지 않기
  backoff           안 되는 곳은 쉬게 하기
  external_budget   한 사람이 바깥에 묻게 하는 횟수
  health            곳마다 마지막으로 된 때(관리자 화면)
  sanity            이상한 값 알아채기
  executor          뒤에서 받는 일꾼

한도와 안전
  inputs            받는 값의 한도
  body_limit        받는 것의 크기
  rate_limit_key    요청 제한을 누구에게 셀지
  untrusted_files   바깥에서 받은 XML·압축 읽기
  redact            기록에서 열쇠 가리기
  bounded_dict      넘치면 오래된 것부터 버리는 사전

작은 서버에서 돌기
  memory  cpu       메모리·CPU 를 보고 일을 줄이기
  lazy_modules      무거운 라이브러리는 쓸 때 부르기
  pykrx_light       pykrx 를 matplotlib 없이
  libmem            라이브러리마다 쓰는 메모리

기록
  activity          접속 중인 사람과 방문자
  trends            검색·기능 사용 횟수
  errors            난 오류

  utils             작은 것들
"""
