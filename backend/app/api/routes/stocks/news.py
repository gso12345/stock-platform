"""공시와 뉴스.

원래 stocks.py 한 파일에 있던 것을 탭 단위로 가른 조각이다.
공용 폴백·시한 처리는 _common 에 있다.
"""
import asyncio
import re
from typing import Literal

from fastapi import HTTPException, Path, Query, Request, Response

from app.core import fetchcache
from app.core.cache import cache
from app.services.demo_data import DEMO_PRICES
from app.services.fundamentals.dart_service import dart_service

from ._common import _SYMBOL_PATTERN, _run, limiter, router_새로, 바깥_허락, 예산_쓰기

router = router_새로()

#: 공시를 못 받았을 때 이만큼은 다시 안 묻는다(초). 화면이 저절로 두 번 더 묻는 것(0.4·1.2초 뒤)은 막고, 사람이
#: '다시 시도' 를 누르면 다시 받는다 — 네이버 한 번이라 길게 막을 까닭이 없다
공시_못받음_초 = 10


@router.get("/{market}/{symbol}/disclosures")
# 제한이 아예 없었다 — 기호만 바꿔 가며 부르면 DART 를 마음껏 두드릴 수 있었다(점검). 종목 화면 한 번에 한 번
# 부르므로, 1분에 20종목을 넘겨 보는 사람도 안 막히게 60/분
@limiter.limit("60/minute")
async def get_disclosures(request: Request, market: Literal["KR","US","ETF"], symbol: str = Path(..., pattern=_SYMBOL_PATTERN)):
    """국내 공시 목록 — DART(서버에 인증키가 있으면), 아니면 네이버. 못 받으면 503, 정말 없으면 [].

    DART 는 처음 한 번 전체 기업코드 매핑 파일(corpCode.xml, 수 MB)을 내려받아야 해서 일반 API 보다 오래 걸릴 수
    있다 — 공용 _run(15초)이 아닌 넉넉한 시한을 쓴다. 상장 목록에 없는 종목은 바깥에 안 묻는다."""
    if market != "KR":
        return []
    from app.core.external_budget import 예산다씀
    from app.core.single_flight import 한번만
    from app.services.listings.ticker_service import 상장됐나
    코드 = symbol.upper()
    ck = dart_service.공시열쇠(코드)
    if (c := cache.get(ck)) is not None:
        return c
    if 상장됐나(코드, market) is False:
        return []
    허락 = 바깥_허락(request, "disclosures")

    async def _받기():
        return await asyncio.get_running_loop().run_in_executor(
            None, lambda: dart_service.get_disclosures(코드, 허락=허락))

    답 = None
    if not fetchcache.빈손인가(ck):
        try:
            # 같은 종목을 여럿이 함께 열어도 한 번만 받는다
            답 = await asyncio.wait_for(한번만(("disclosures", ck), _받기), timeout=45)
        except 예산다씀:
            raise
        except Exception:
            답 = None
        if 답 is None:
            fetchcache.빈손_표시(ck, 공시_못받음_초)
    if 답 is None:
        raise HTTPException(503, "공시를 잠시 못 받았어요. 잠시 뒤 다시 시도해 주세요.")
    return 답


# 법인 접미사 (종목명 끝부분) — 해외 종합피드 매칭용 검색어 추출 시 제거
_CORP_SUFFIX_RE = re.compile(r"\s+(Inc\.?|Corporation|Corp\.?|Co\.?|Company|Platforms|Holdings|Group|plc|Trust|ETF|N\.V\.|Ltd\.?|\.com)\s*$", re.I)
# 종목명만으로는 검색어가 모호한 해외 종목 — 직접 지정
_US_NAME_OVERRIDES = {
    "AMD": "AMD", "V": "Visa", "JPM": "JPMorgan", "AMZN": "Amazon",
    "GOOGL": "Alphabet", "GOOG": "Alphabet",
}
# 해외 뉴스가 국내 언론사 기사(한글)로 대체됨에 따라, 한글 기사 제목 매칭을 위한 주요 종목 한글명
_US_NAME_KO = {
    "AAPL": "애플", "TSLA": "테슬라", "MSFT": "마이크로소프트", "GOOGL": "알파벳", "GOOG": "알파벳",
    "AMZN": "아마존", "NVDA": "엔비디아", "META": "메타", "NFLX": "넷플릭스", "INTC": "인텔",
    "QCOM": "퀄컴", "BA": "보잉", "DIS": "디즈니", "JPM": "JP모건", "V": "비자", "MA": "마스터카드",
    "PYPL": "페이팔", "ORCL": "오라클", "CRM": "세일즈포스", "ADBE": "어도비", "PFE": "화이자",
    "JNJ": "존슨앤드존슨", "KO": "코카콜라", "PEP": "펩시코", "WMT": "월마트", "XOM": "엑손모빌",
    "CVX": "셰브론", "BAC": "뱅크오브아메리카", "GS": "골드만삭스", "UBER": "우버", "SBUX": "스타벅스",
    "NKE": "나이키", "MCD": "맥도날드",
}


#: 종합 뉴스가 아직 안 담겼을 때(서버가 막 깨어났을 때) 종목 뉴스를 담아 두는 시간(초)
종합뉴스_없을때초 = 60


def _us_search_terms(symbol: str, name: str | None) -> list[str]:
    """해외 종합피드에서 이 종목을 언급한 기사를 찾기 위한 검색어 목록"""
    terms = []
    ko = _US_NAME_KO.get(symbol)
    if ko:
        terms.append(ko)
    # 위 표(33곳) 밖의 종목도 한글 기사에서 찾게 — 앱이 쓰는 한글 이름(별칭 → 네이버, ticker_service)을 더한다.
    # 예전엔 표에 없는 종목은 영문 이름·기호로만 맞춰 봐, 국내 언론사의 한글 기사가 거의 안 걸렸다
    try:
        from app.services.listings.ticker_service.builtin import KO_NAME_MAP
        from app.services.listings.ticker_service.korean_names import _기호꼴들, ko_name
        for 꼴 in _기호꼴들(symbol):
            terms.extend(KO_NAME_MAP.get(꼴, []))
        # 영문 약자('HP')는 뺀다 — 두세 글자라 엉뚱한 기사에 걸린다. 영문 이름과 기호로는 아래에서 찾는다
        if (한글 := ko_name(symbol)) and re.search("[가-힣]", 한글):
            terms.append(한글)
    except Exception:
        pass
    terms = [t for t in terms if len(t) >= 2]
    override = _US_NAME_OVERRIDES.get(symbol)
    if override:
        terms.append(override)
    elif (영문 := _영문검색이름(name)):
        terms.append(영문)
    if len(symbol) >= 3:
        terms.append(symbol)
    return list(dict.fromkeys(terms))


#: 회사 이름의 첫 낱말이 이것이면 그 낱말 하나로는 못 찾는다 — 'The Coca-Cola Company' 를 'The' 로 맞춰 봐, 영문
#  기사 거의 전부가 걸렸다(실측: 코카콜라 뉴스 76건이 다 상관없는 기사)
_흔한첫낱말 = {
    "the", "a", "an", "american", "united", "general", "first", "national", "international", "global", "new",
    "north", "south", "east", "west", "great", "royal", "bank", "capital", "energy", "health", "real", "digital",
    "advanced", "applied", "western", "eastern", "pacific", "atlantic", "southern", "northern", "texas", "york",
}


def _영문검색이름(name: str | None) -> str | None:
    """영문 회사 이름에서 기사를 찾을 이름 — 법인 꼬리(Inc.·Corp.…)·쉼표·앞의 'The' 를 떼고 첫 낱말.
    첫 낱말이 흔한 말이면 앞 두 낱말('American Express'), 둘째가 of·& 면 세 낱말('Bank of America').

    예전엔 'Tesla, Inc.' 에서 쉼표가 남아 'Tesla,' 로 맞춰 봐 아무것에도 안 걸렸다(테슬라 0건)."""
    if not name:
        return None
    base = _CORP_SUFFIX_RE.sub("", name.strip())
    base = _CORP_SUFFIX_RE.sub("", re.sub(r"[,;]+", " ", base).strip()).strip()
    words = base.split()
    if words and words[0].lower() == "the":
        words = words[1:]
    if not words:
        return None
    first = words[0].strip(".")
    if first.lower() not in _흔한첫낱말:
        return first if len(first) >= 3 else None
    if len(words) >= 3 and words[1].lower() in ("of", "&", "and"):
        return " ".join(words[:3])
    return " ".join(words[:2]) if len(words) >= 2 else None


def _미국이름(symbol: str) -> str | None:
    """들고 있는 미국 종목 목록에서 영문 이름 — 새로 받지 않는다(요청 안에서 부른다)"""
    try:
        from app.services.listings.ticker_service import get_us_db
        from app.services.listings.ticker_service.korean_names import _기호꼴들
        꼴들 = set(_기호꼴들(symbol))
        for t in get_us_db() or []:
            if t.get("s") in 꼴들 and t.get("n"):
                return t["n"]
    except Exception:
        pass
    return None


def _구글뉴스(검색어: str, 한국어: bool = True, 최대: int = 100, 기간: str | None = "30d") -> list[dict]:
    """구글 뉴스 RSS 검색 — 종목 이름으로 찾은 기사. 그림이 없다(화면이 뉴스사진으로 따로 묻는다).

    feedparser.parse(주소) 로 바로 받으면 시한이 없다. 구글이 응답을 멈추면 스레드 하나가 영영 묶이고(바깥의 15초
    시한은 기다림만 끊을 뿐 스레드는 못 끊는다), 그게 쌓이면 다른 요청이 쓸 스레드가 모자란다. 뉴스 수집·내 자산
    뉴스와 같이 바이트를 받아 읽는다.

    구글 검색은 관련도 순이라 몇 해 묵은 기사가 섞인다(실측 12/20: 에코프로비엠 97건 중 30일 안은 3건, 2020년
    기사까지 — 사용자: "뉴스 너무 옛날꺼는 나오지 않도록 해줘"). 그래서 'when:30d' 로 최근 것만 묻는다. 이게
    가끔 0건을 주어(실측: 같은 검색이 한 번 0 → 다시 51) 0건이면 기간 없이 한 번 더 묻는다 — 묵은 것은 합칠 때
    거른다(_merge_news)."""
    import urllib.parse
    from datetime import datetime, timedelta, timezone
    from urllib.parse import urlparse

    import httpx

    from app.core.http import SSL
    from app.services.news_service import (
        _FEED_HEADERS,
        _FEED_TIMEOUT,
        _clean_text,
        _extract_thumbnail,
        _safe_url,
        피드읽기,
    )
    from app.services.portfolio.portfolio_news import _제목열쇠

    KST = timezone(timedelta(hours=9))
    말 = "hl=ko&gl=KR&ceid=KR:ko" if 한국어 else "hl=en-US&gl=US&ceid=US:en"

    def 받기(q: str) -> list:
        주소 = f"https://news.google.com/rss/search?q={urllib.parse.quote(q)}&{말}"
        resp = httpx.get(주소, headers=_FEED_HEADERS, timeout=_FEED_TIMEOUT, follow_redirects=True, verify=SSL)
        if resp.status_code >= 400:
            return []
        return list(피드읽기(resp.content).entries or [])

    받은것 = 받기(f"{검색어} when:{기간}" if 기간 else 검색어)
    if not 받은것 and 기간:
        받은것 = 받기(검색어)
    entries = sorted(
        (e for e in 받은것 if e.get("published_parsed")),
        key=lambda e: e.published_parsed, reverse=True,
    )[:최대]
    items = []
    for entry in entries:
        try:
            utc_dt = datetime(*entry.published_parsed[:6], tzinfo=timezone.utc)
        except Exception:
            continue
        source = ((entry.get("source") or {}).get("title") or "").strip()
        if source.startswith(("http://", "https://")):
            # 언론사 이름 대신 주소가 올 때가 있다('https://www.ppss.kr') — 주소의 이름만
            source = (urlparse(source).hostname or source).removeprefix("www.")
        title = _제목다듬기(entry.get("title", ""), (entry.get("source") or {}).get("title") or "")
        # 외부 RSS가 주는 주소는 그대로 쓰지 않는다 — javascript: 같은 실행 가능한 스킴이 섞이면 기사를 누르는 순간
        # 우리 사이트 권한으로 실행된다 (뉴스 탭과 동일한 검증)
        link = _safe_url(entry.get("link"))
        if not title or not link:
            continue
        # 구글의 요약은 '제목 + 언론사' 뿐이다 — 화면에 제목이 두 번 보였다. 그러면 비운다
        summary = _clean_text(entry.get("summary") or "")
        if _제목열쇠(summary).startswith(_제목열쇠(title)[:20]):
            summary = ""
        items.append({
            "title": title,
            "link": link,
            "source": source,
            "published": utc_dt.astimezone(KST).strftime("%Y/%m/%d %H:%M"),
            # 종합피드와 같은 float — 예전엔 ISO 글이라 섞이면 최신순 정렬이 죽었다(_발행초)
            "published_ts": utc_dt.timestamp(),
            "summary": summary,
            "image": _safe_url(_extract_thumbnail(entry)),
        })
    return items


def _글만(값) -> str:
    """HTML 태그를 벗기고 엔티티(&quot; 따위)를 푼 한 줄 글"""
    import html
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", str(값 or "")))).strip()


def _네이버종목뉴스(code6: str, 최대: int = 50) -> list[dict]:
    """네이버 증권의 종목 뉴스 — 국내 종목의 첫 출처. 최신순이고 기사마다 사진이 있다.

    예전엔 구글 뉴스 검색이 국내 종목 기사의 거의 전부였다. 그런데 관련도 순이라 몇 해 묵은 기사가 섞이고, RSS 에
    사진이 없어 목록 대부분이 글자뿐이었다(사용자: "뉴스 사진 모두 나오도록 해줘"). 실측(12/20, 운영과 같은 바깥
    망): 삼성전자·에코프로비엠 50건 모두 사진, 카카오·한미반도체·유한양행·제일기획 20건 중 18~20건.

    답은 묶음(clusters) 목록이다 — [{total, items:[{officeName, datetime "YYYYMMDDHHmm"(한국 시각), title(엔티티
    섞임), titleFull, body, imageOriginLink, mobileNewsUrl, …}]}]."""
    from datetime import datetime, timedelta, timezone

    import httpx

    from app.core.http import SSL
    from app.services.market.price_fetcher import NAVER_HEADERS
    from app.services.news_service import _safe_url

    if not re.fullmatch(r"[0-9A-Z]{6}", code6 or ""):
        return []
    KST = timezone(timedelta(hours=9))
    resp = httpx.get(f"https://m.stock.naver.com/api/news/stock/{code6}", params={"pageSize": 최대, "page": 1},
                     headers=NAVER_HEADERS, timeout=8, verify=SSL)
    if resp.status_code != 200:
        return []
    try:
        묶음들 = resp.json()
    except ValueError:
        return []
    items: list[dict] = []
    for 묶음 in 묶음들 if isinstance(묶음들, list) else []:
        for a in (묶음.get("items") or []) if isinstance(묶음, dict) else []:
            if not isinstance(a, dict):
                continue
            제목 = _글만(a.get("titleFull") or a.get("title"))
            주소 = a.get("mobileNewsUrl") or (
                f"https://n.news.naver.com/mnews/article/{a['officeId']}/{a['articleId']}"
                if a.get("officeId") and a.get("articleId") else None)
            주소 = _safe_url(주소)
            try:
                때 = datetime.strptime(str(a.get("datetime") or ""), "%Y%m%d%H%M").replace(tzinfo=KST)
            except ValueError:
                continue
            if not 제목 or not 주소:
                continue
            items.append({
                "title": 제목,
                "link": 주소,
                "source": _글만(a.get("officeName")),
                "published": 때.strftime("%Y/%m/%d %H:%M"),
                "published_ts": 때.timestamp(),
                "summary": _글만(a.get("body"))[:200],
                "image": _safe_url(a.get("imageOriginLink")),
            })
    return items[:최대]


def _to_kst_published(value, short_mmdd: bool = False) -> str:
    """다양한 형식의 발행시각을 'YYYY/MM/DD HH:MM' (KST) 문자열로 정규화"""
    from datetime import datetime, timedelta, timezone
    KST = timezone(timedelta(hours=9))
    try:
        if short_mmdd:
            # 종합피드의 'MM/DD HH:MM' (연도 없음) → 현재 연도 기준 보완
            now_kst = datetime.now(KST)
            month = int(str(value)[:2])
            year = now_kst.year if month <= now_kst.month else now_kst.year - 1
            return f"{year}/{value}"
        if isinstance(value, (int, float)) and value:
            dt = datetime.fromtimestamp(value, tz=timezone.utc)
            return dt.astimezone(KST).strftime("%Y/%m/%d %H:%M")
        if isinstance(value, str) and value:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(KST).strftime("%Y/%m/%d %H:%M")
    except Exception:
        pass
    return value if isinstance(value, str) else ""


#: 종목 뉴스를 몇 건까지 싣나 — 최신순으로 자른다. 화면은 20건씩 펴 보인다(NewsTab '뉴스 더 보기')
종목뉴스_최대 = 80
#: 이보다 묵은 기사는 싣지 않는다(일). 발행 시각을 모르는 기사도 뺀다 — 묵은 것인지 알 수 없다
뉴스_최근일 = 30
#: 네이버에서 최근 기사가 이만큼 안 되면 구글 뉴스로 보탠다(작은 종목은 네이버 기사가 몇 달에 걸쳐 띄엄띄엄이다)
네이버_넉넉 = 30


def _발행초(값) -> float:
    """발행 시각을 float epoch 하나로 — 못 읽으면 0(맨 뒤).

    출처마다 꼴이 다르다: 종합피드는 float, 구글 뉴스는 ISO 글, yfinance 는 아예 없고 화면용 글
    ('2026/12/20 09:30', KST)만 있다. 한 목록에 float 과 글이 섞이면 최신순 정렬(sorted)이 TypeError 로
    죽는다 — 예전엔 종합피드 기사가 1~7건인 종목에서 구글 기사가 덧붙으면 그렇게 섞였다."""
    from app.services.portfolio.portfolio_news import _시각
    return _시각(값)


def _제목다듬기(title: str, source: str) -> str:
    """구글 뉴스 제목 끝의 ' - 언론사' 를 뗀다 — 화면이 언론사를 따로 적고, 같은 기사를 알아볼 때 방해가 된다"""
    t = (title or "").strip()
    s = (source or "").strip()
    if s and t.endswith(f" - {s}"):
        return t[: -len(f" - {s}")].rstrip()
    return t


def _최근것만(items: list, 일: int | None = 뉴스_최근일) -> list:
    """뉴스_최근일 안의 기사만 — 사용자: "뉴스 너무 옛날꺼는 나오지 않도록 해줘". 발행 시각을 모르면 뺀다"""
    if not 일:
        return list(items or [])
    import time
    경계 = time.time() - 일 * 86400
    return [a for a in items or [] if _발행초(a.get("published_ts") or a.get("published")) >= 경계]


_한글꼴 = re.compile(r"[가-힣]")


def _말붙이기(items: list) -> list:
    """기사마다 lang — 제목에 한글이 있으면 "ko"(한국 기사), 없으면 "en"(해외 기사). 해외 종목 뉴스 탭의
    '한국 기사 / 해외 기사' 칩이 본다(내 자산 뉴스와 같은 칸 이름)"""
    return [{**a, "lang": a.get("lang") or ("ko" if _한글꼴.search(a.get("title") or "") else "en")}
            for a in items or []]


def _말별로자르기(items: list, 최대: int = 종목뉴스_최대) -> list:
    """한국 기사·해외 기사를 반씩 — 한쪽이 모자라면 남는 자리를 다른 쪽이 쓴다. items 는 최신순, lang 이 있다.
    한 줄로 최신순 최대 건을 자르면 기사가 많은 쪽(보통 영어)이 자리를 다 차지했다"""
    한국 = [a for a in items if a.get("lang") == "ko"]
    해외 = [a for a in items if a.get("lang") != "ko"]
    한국수 = min(len(한국), max(최대 // 2, 최대 - len(해외)))
    해외수 = min(len(해외), 최대 - 한국수)
    return sorted([*한국[:한국수], *해외[:해외수]],
                  key=lambda a: _발행초(a.get("published_ts") or a.get("published")), reverse=True)


def _merge_news(primary: list, secondary: list, limit: int | None = 종목뉴스_최대,
                최근일: int | None = 뉴스_최근일) -> list:
    """종합피드(그림 있음, 여러 언론사)와 종목별 검색(구글 뉴스·yfinance)을 합친다 — 최신순으로 limit 건.
    최근일보다 묵은 기사(발행 시각을 모르는 것 포함)는 뺀다.

    예전엔 그림 있는 기사만 남기고, 그게 8건이 안 될 때만 그림 없는 기사로 8건까지 채웠다(목록 뒤쪽이 회색 신문
    아이콘으로 덮이는 게 싫어서). 그런데 구글 뉴스 RSS 에는 그림이 거의 없어, 종목 기사를 수십 건 받아 놓고 대부분
    종목에서 8건 남짓만 보였다(사용자: "종목상세탭 뉴스 너무 적게 나오는 거 같아"). 이제 다 싣는다 — 화면은 그림
    없는 기사를 그림 칸 없이 글자로만 그린다(NewsTab).

    같은 기사가 두 곳에서 오면(종합피드는 언론사 주소, 구글은 돌려보내는 주소) 한 번만 — 주소나 제목(' - 언론사'
    꼬리를 뗀 것)이 같으면 같은 기사다. 그림 있는 쪽을 남긴다."""
    from app.services.portfolio.portfolio_news import _제목열쇠
    남길것: list[dict] = []
    주소자리: dict[str, int] = {}
    제목자리: dict[str, int] = {}
    for item in (*primary, *secondary):
        link = item.get("link")
        if not link:
            continue
        열쇠 = _제목열쇠(item.get("title") or "")
        자리 = 주소자리.get(link)
        if 자리 is None and 열쇠:
            자리 = 제목자리.get(열쇠)
        if 자리 is not None:
            # 같은 기사 — 앞의 것에 그림이 없고 이것에 있으면 이것으로 바꾼다
            if not 남길것[자리].get("image") and item.get("image"):
                남길것[자리] = item
            continue
        주소자리[link] = len(남길것)
        if 열쇠:
            제목자리[열쇠] = len(남길것)
        남길것.append(item)
    남길것 = _최근것만(남길것, 최근일)
    남길것.sort(key=lambda a: _발행초(a.get("published_ts") or a.get("published")), reverse=True)
    return 남길것[:limit]


def _sort_and_clean_news(items: list, sort: str) -> list:
    """정렬한 뒤 내부 계산 필드를 뺀 응답을 만든다. published_ts 는 늘 float(_발행초)"""
    from app.services.news_service import strip_internal_fields
    고른 = [{**a, "published_ts": _발행초(a.get("published_ts") or a.get("published"))} for a in (items or [])]
    ordered = sorted(
        고른,
        key=(lambda a: (a.get("_trend_score", 0), a["published_ts"])) if sort == "popular"
            else (lambda a: a["published_ts"]),
        reverse=True,
    )
    return strip_internal_fields(ordered)


def _사진채우기(items: list) -> list:
    """그림 없는 기사 — 찾아 둔 사진이 있으면 싣고, 없으면 화면이 물어볼 수 있게 주소를 등록한다(services/news_images).
    캐시에서 내줄 때도 부른다 — 등록은 하루 지나면 지워지고, 사진은 뒤늦게 찾아질 수 있다"""
    from app.services import news_images as 뉴스사진
    채운: list = []
    물을것: list[str] = []
    for a in items or []:
        if not a.get("image") and a.get("link"):
            사진 = 뉴스사진.기억(a["link"])
            if 사진:
                a = {**a, "image": 사진}
            else:
                물을것.append(a["link"])
        채운.append(a)
    뉴스사진.등록(물을것)
    return 채운


def _응답(items: list, sort: str) -> list:
    return _사진채우기(_sort_and_clean_news(items, sort))


@router.get("/news-image")
# 화면이 그림 없는 기사가 보일 때 하나씩 묻는다(한 화면에 대여섯, 넘겨 보면 더). 찾아 둔 것은 바로 답하고,
# 바깥(구글·언론사)에 나갈 때만 사람(IP)마다 외부예산(news-image 60/분)으로 센다
@limiter.limit("120/minute")
async def get_news_image(request: Request, response: Response, u: str = Query(..., min_length=12, max_length=2000)):
    """그림 없는 기사의 대표 사진 → {"image": 주소 | null}.

    아무 주소나 받지 않는다 — 우리 종목 뉴스가 방금 내준 '그림 없는 기사' 주소만(뉴스사진.등록). 그 밖은 404.
    서버가 바깥 주소를 대신 받는 일이라, 열어 두면 누구나 서버를 시켜 아무 곳이나 두드리게 된다."""
    from fastapi import HTTPException

    from app.services import news_images as 뉴스사진
    if not 뉴스사진.등록됐나(u):
        raise HTTPException(status_code=404, detail="모르는 기사예요")
    사진 = 뉴스사진.기억(u)
    if 사진 is None:
        예산_쓰기(request, "news-image")          # 다 썼으면 429 — 화면은 사진 자리에 신문 그림을 둔다
        사진 = await 뉴스사진.사진찾기(u) or ""
    # 같은 기사에는 늘 같은 답이다 — 찾은 것은 하루, 못 찾은 것은 한 시간 브라우저가 들고 있게
    response.headers["Cache-Control"] = f"public, max-age={86400 if 사진 else 3600}"
    return {"image": 사진 or None}


@router.get("/{market}/{symbol}/news")
# 10/분이던 것을 60/분으로 — 종목을 넘겨 보는 사람(1분에 20종목)이 막혔다. 바깥(구글뉴스·야후)에 나가는 것은
# 캐시에 없을 때만이라 그때만 사람(IP)마다 외부예산(news 20/분)으로 센다
@limiter.limit("60/minute")
async def get_stock_news(
    request: Request,
    market: Literal["KR","US","ETF"],
    symbol: str = Path(..., pattern=_SYMBOL_PATTERN),
    sort: str = Query(default="latest", pattern="^(latest|popular)$"),
):
    """종목 관련 뉴스 — 종합 RSS 피드(다양한 언론사 + 이미지 보장) + 종목별 검색(KR: 구글뉴스, US: yfinance) 병합

    정렬은 서버가 한다 — 인기도 점수는 내부 계산값이라 응답에 싣지 않는다
    (뉴스 탭·대시보드와 동일한 방식)
    """
    ck = f"stock_news:{market}:{symbol}"
    if c := cache.get(ck):
        return _응답(c, sort)
    # 바깥에 나갈 참이다 — 예산을 쓴다. 다 썼으면 지난 뉴스(있으면)로 답하고, 없으면 429 + Retry-After
    if (지난 := 예산_쓰기(request, "news", cache.get_stale(ck))) is not None:
        return _응답(지난, sort)

    from app.services.news_service import _add_trending_score, _safe_url, get_kr_news, get_us_news, 종합뉴스_담겼나
    code6 = symbol.replace(".KS","").replace(".KQ","")

    if market == "KR":
        # 종목명 조회 — 데모 데이터 → 가격 캐시(실제 한글명) → 코드 순
        demo = DEMO_PRICES.get(symbol) or DEMO_PRICES.get(code6+".KS")
        stock_name = demo.get("name") if demo else None
        if not stock_name:
            cached_price = cache.get(f"price:{symbol}") or cache.get_stale(f"price:{symbol}")
            stock_name = (cached_price or {}).get("name")
        if not stock_name or stock_name in (symbol, code6):
            # 시세를 아직 안 받은 종목 — 들고 있는 상장 목록에서 이름을 찾는다(새로 받지 않는다). 예전엔 곧장 코드로
            # 넘어가 '005930 주식 주가' 로 검색하고 종합피드는 코드로 맞춰 봐, 뉴스가 거의 안 나왔다
            from app.services.listings import ticker_service
            for t in ticker_service.들고있는_국내():
                if str(t.get("c") or str(t.get("s") or "").split(".")[0]) == code6 and t.get("n"):
                    stock_name = t["n"]
                    break
        if not stock_name or stock_name == symbol:
            stock_name = code6

        def _fetch_naver():
            return _네이버종목뉴스(code6)

        # 구글 뉴스 — 네이버 기사가 모자랄 때만(아래). 사진이 없어 화면이 하나씩 따로 묻는다
        def _fetch_kr():
            return _구글뉴스(f"{stock_name} 주식 주가")

        def _match_feed_kr():
            matched = [
                dict(a) for a in get_kr_news(기다림=False)
                if stock_name in a.get("title", "") or stock_name in a.get("summary", "")
            ]
            for a in matched:
                a["published"] = _to_kst_published(a.get("published", ""), short_mmdd=True)
            return matched

        naver_items, feed_items = await asyncio.gather(_run(_fetch_naver), _run(_match_feed_kr), return_exceptions=True)
        if isinstance(naver_items, Exception):
            naver_items = []
        if isinstance(feed_items, Exception):
            feed_items = []
        google_items = []
        if len(_최근것만(naver_items)) < 네이버_넉넉:
            try:
                google_items = await _run(_fetch_kr)
            except Exception:
                google_items = []
        result = _merge_news([*naver_items, *feed_items], google_items or [])

    else:
        # 해외 종합피드에서 이 종목 관련 기사 매칭 (ETF 포함)
        demo = DEMO_PRICES.get(symbol)
        name = demo.get("name") if demo else None
        if not name:
            cached_price = cache.get(f"price:{symbol}") or cache.get_stale(f"price:{symbol}")
            name = (cached_price or {}).get("name")
        if not name or name == symbol:
            name = _미국이름(symbol) or name
        search_terms = _us_search_terms(symbol, name)
        # 해외 뉴스가 이제 국내 언론사 한글 기사이므로, 한글 검색어는 단순 포함 여부로,
        # 영문 심볼/회사명은 단어 경계 매칭으로 판별
        _korean_re = re.compile(r"[가-힣]")
        patterns = [
            (t, True) if _korean_re.search(t) else (re.compile(rf"\b{re.escape(t)}\b", re.I), False)
            for t in search_terms
        ]

        def _match_feed_us():
            if not patterns:
                return []
            def _hit(title: str) -> bool:
                for matcher, is_korean in patterns:
                    if is_korean:
                        if matcher in title:
                            return True
                    elif matcher.search(title):
                        return True
                return False
            matched = [
                dict(a) for a in get_us_news(기다림=False)
                if _hit(a.get("title", "")) or _hit(a.get("summary", ""))
            ]
            for a in matched:
                a["published"] = _to_kst_published(a.get("published", ""), short_mmdd=True)
            return matched

        # US: yfinance 뉴스
        from app.core.lazy_modules import yf
        def _fetch_us():
            try:
                ticker = yf.Ticker(symbol)
                items = []
                for n in (ticker.news or [])[:50]:
                    ct = n.get("content", {})
                    title = ct.get("title") or n.get("title", "")
                    # 링크·그림 주소는 화면이 그대로 <a href>·<img src> 에 넣는다 — 국내 피드처럼 http(s) 만
                    # 통과시킨다(_safe_url). 예전엔 미국 쪽만 거르지 않아 javascript: 주소가 그대로 실렸다(점검)
                    link  = _safe_url((ct.get("canonicalUrl") or {}).get("url") or n.get("link", ""))
                    pub   = ct.get("pubDate") or n.get("providerPublishTime", "")
                    provider = (ct.get("provider") or {}).get("displayName") or n.get("publisher", "")
                    if not title or not link:
                        continue
                    thumb = ct.get("thumbnail") or n.get("thumbnail") or {}
                    resolutions = thumb.get("resolutions") or []
                    image = _safe_url(resolutions[0].get("url") if resolutions else thumb.get("originalUrl"))
                    items.append({"title": title, "link": link, "source": provider, "published": _to_kst_published(pub),
                                  # 종합피드와 같은 float — 예전엔 없어서 최신순에서 맨 뒤로 갔다(_발행초)
                                  "published_ts": _발행초(pub),
                                  "summary": (ct.get("summary") or "")[:200], "image": image})
                return items
            except Exception:
                return []

        # 구글 뉴스 — 한국 기사(한글 이름으로)와 해외 기사(영문 이름으로)를 둘 다. 화면이 내 자산 뉴스처럼 '한국 기사 /
        # 해외 기사' 로 나눠 보인다(사용자: "해외종목상세탭 뉴스는 … 국내뉴스와 해외뉴스 나눠서 볼 수 있도록").
        # 예전엔 한글 이름이 있으면 한국 기사만, 없으면 영문 기사만 받았다. 그 전엔 yfinance 와 종합피드 맞춰 보기
        # 뿐이라, 서버에서 yfinance 가 막히면 테슬라·팔란티어 같은 종목도 뉴스가 0건이었다(실측)
        def _fetch_google_ko():
            from app.services.listings.ticker_service import ko_name
            한글 = ko_name(symbol)
            return _구글뉴스(f"{한글} 주가") if 한글 else []

        def _fetch_google_en():
            영문 = _영문검색이름(name) or symbol
            return _구글뉴스(f"{영문} stock", 한국어=False)

        yf_items, ko_items, en_items, feed_items = await asyncio.gather(
            _run(_fetch_us), _run(_fetch_google_ko), _run(_fetch_google_en), _run(_match_feed_us),
            return_exceptions=True)
        yf_items, ko_items, en_items, feed_items = (
            [] if isinstance(x, Exception) or not x else x for x in (yf_items, ko_items, en_items, feed_items))
        result = _말별로자르기(_말붙이기(_merge_news(feed_items, [*yf_items, *ko_items, *en_items], limit=None)))

    result = _말붙이기(result)
    # 인기순 정렬에 쓰는 점수 — 캐시에는 남기고 응답에서만 제거한다
    if result:
        result = _add_trending_score(result)

    # 종합 뉴스(언론사 49곳)는 기다리지 않는다 — 막 깨어난 서버에서는 훑는 데 10초가 넘고, 종목 기사는 대부분 네이버·구글에서
    # 온다. 아직 안 담겼으면 짧게만 담아 두고, 다 훑은 뒤의 다음 조회에서 그 기사까지 섞는다
    cache.set(ck, result, 300 if 종합뉴스_담겼나("kr" if market == "KR" else "us") else 종합뉴스_없을때초)
    return _응답(result, sort)
