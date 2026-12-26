"""누구를 보나 — 투자 대가와 그 운용사(CIK 는 SEC 의 회사 번호)."""
from __future__ import annotations

#: 대가 목록 — 사람마다 공시를 내는 회사(CIK). 순서가 화면 순서다.
#: 고르는 기준: 국내 투자자가 많이 찾는 이름 + 지금도 13F 를 내는 곳(마지막 공시를 SEC 에서 확인했다).
#:   · 애크먼은 2026년 2분기부터 퍼싱 스퀘어 Inc.(2026053)가 낸다 — 예전 운용사(1336528)는 '다른 곳이 낸다'(13F-NT).
#:     그 앞 분기는 예전 운용사의 공시를 읽는다(before: (예전 번호, 그 번호로 낸 마지막 분기)). 새 회사도 그 전부터 공시를
#:     냈지만 한 종목뿐이라, 분기별 흐름에서 네 분기 동안 '1종목' 이었다가 갑자기 열다섯 종목이 됐다
#:   · 오크트리(하워드 막스)는 2026년 3분기부터 13F-NT(브룩필드가 함께 낸다) — 오래된 것만 남아 뺐다
#:   · 그린라이트(아인혼)는 2023년 말 뒤로 13F 가 없어 뺐다
#:   · 사이언(마이클 버리)은 2025년 3분기가 마지막이다 — 많이 찾는 이름이라 남기고 '공시 멈춤' 을 단다
대가들: tuple[dict, ...] = (
    {"id": "buffett", "cik": 1067983, "name": "워런 버핏", "en": "Warren Buffett",
     "firm": "버크셔 해서웨이", "style": "가치투자"},
    {"id": "ackman", "cik": 2026053, "name": "빌 애크먼", "en": "Bill Ackman",
     "firm": "퍼싱 스퀘어", "style": "소수 종목 집중", "before": (1336528, "2026-03-31")},
    {"id": "nps", "cik": 1608046, "name": "국민연금", "en": "National Pension Service",
     "firm": "국민연금공단 (미국 주식)", "style": "연기금"},
    {"id": "wood", "cik": 1697748, "name": "캐시 우드", "en": "Cathie Wood",
     "firm": "ARK 인베스트", "style": "혁신 성장주"},
    {"id": "burry", "cik": 1649339, "name": "마이클 버리", "en": "Michael Burry",
     "firm": "사이언 애셋 매니지먼트", "style": "역발상"},
    {"id": "dalio", "cik": 1350694, "name": "레이 달리오", "en": "Ray Dalio",
     "firm": "브리지워터 어소시에이츠 (달리오가 세운 회사)", "style": "거시경제·분산"},
    {"id": "soros", "cik": 1029160, "name": "조지 소로스", "en": "George Soros",
     "firm": "소로스 펀드 매니지먼트", "style": "거시경제"},
    {"id": "druckenmiller", "cik": 1536411, "name": "스탠리 드러켄밀러", "en": "Stanley Druckenmiller",
     "firm": "듀케인 패밀리 오피스", "style": "거시경제·성장주"},
    {"id": "tepper", "cik": 1656456, "name": "데이비드 테퍼", "en": "David Tepper",
     "firm": "아팔루사 매니지먼트", "style": "역발상"},
    {"id": "klarman", "cik": 1061768, "name": "세스 클라먼", "en": "Seth Klarman",
     "firm": "바우포스트 그룹", "style": "가치투자"},
    {"id": "lilu", "cik": 1709323, "name": "리루", "en": "Li Lu",
     "firm": "히말라야 캐피털", "style": "가치투자"},
    {"id": "icahn", "cik": 921669, "name": "칼 아이칸", "en": "Carl Icahn",
     "firm": "아이칸 엔터프라이즈", "style": "행동주의"},
    {"id": "gates", "cik": 1166559, "name": "빌 게이츠", "en": "Bill Gates",
     "firm": "게이츠 재단 신탁", "style": "장기 보유"},
    {"id": "smith", "cik": 1569205, "name": "테리 스미스", "en": "Terry Smith",
     "firm": "펀드스미스", "style": "우량주 장기 보유"},
    {"id": "pabrai", "cik": 1549575, "name": "모니시 파브라이", "en": "Mohnish Pabrai",
     "firm": "달랄 스트리트", "style": "가치투자·집중"},
    {"id": "coleman", "cik": 1167483, "name": "체이스 콜먼", "en": "Chase Coleman",
     "firm": "타이거 글로벌", "style": "기술 성장주"},
    {"id": "loeb", "cik": 1040273, "name": "대니얼 로브", "en": "Daniel Loeb",
     "firm": "서드 포인트", "style": "행동주의"},
    {"id": "peltz", "cik": 1345471, "name": "넬슨 펠츠", "en": "Nelson Peltz",
     "firm": "트라이언 펀드 매니지먼트", "style": "행동주의"},
    {"id": "gayner", "cik": 1096343, "name": "토머스 게이너", "en": "Thomas Gayner",
     "firm": "마켈 그룹", "style": "가치투자·장기 보유"},
    {"id": "watsa", "cik": 915191, "name": "프렘 왓사", "en": "Prem Watsa",
     "firm": "페어팩스 파이낸셜", "style": "가치투자"},
    {"id": "akre", "cik": 1112520, "name": "척 에이크리", "en": "Chuck Akre",
     "firm": "에이크리 캐피털 (에이크리가 세운 회사)", "style": "복리 성장주"},
    # 2026-12 더한 여섯 — 점검의 '대가 추가'. 예로 든 하워드 막스·데이비드 아인혼은 위처럼 13F 를 더 내지 않아,
    # 지금도 분기마다 내는 곳(2026년 3분기 13F-HR 을 SEC 에서 확인)으로 골랐다
    {"id": "greenblatt", "cik": 1510387, "name": "조엘 그린블라트", "en": "Joel Greenblatt",
     "firm": "고담 애셋 매니지먼트", "style": "마법공식·가치투자"},
    {"id": "hohn", "cik": 1647251, "name": "크리스토퍼 혼", "en": "Christopher Hohn",
     "firm": "TCI 펀드 매니지먼트", "style": "행동주의·집중"},
    {"id": "laffont", "cik": 1135730, "name": "필립 라퐁", "en": "Philippe Laffont",
     "firm": "코투 매니지먼트", "style": "기술 성장주"},
    {"id": "miller", "cik": 1135778, "name": "빌 밀러", "en": "Bill Miller",
     "firm": "밀러 밸류 파트너스", "style": "역발상 가치투자"},
    {"id": "cohen", "cik": 1603466, "name": "스티브 코헨", "en": "Steve Cohen",
     "firm": "포인트72 애셋 매니지먼트", "style": "멀티 전략"},
    {"id": "cooperman", "cik": 898382, "name": "리언 쿠퍼먼", "en": "Leon Cooperman",
     "firm": "오메가 패밀리 오피스", "style": "가치투자"},
)
_대가 = {d["id"]: d for d in 대가들}
