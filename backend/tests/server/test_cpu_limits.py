"""
CPU 할당량에 맞춘 스레드 수 — 응답이 느려지던 진짜 이유.

Render 무료 플랜은 CPU가 0.1개(10%)인데, 컨테이너 안에서 os.cpu_count()는
호스트의 코어 수를 돌려준다. 그 값을 믿고 스레드풀을 잡으면 실제 할당량의
수십 배가 만들어진다.

스레드가 많다고 CPU 총량이 늘지 않는다. 오히려 서로 나눠 쓰며 각자 느려지고,
타임아웃에 걸린 작업은 결과를 통째로 버린다. 실제로 뉴스 피드 63개를 스레드
64개로 동시에 긁다가 대부분 5초 타임아웃에 걸려, 화면에 한두 언론사만 떴다.
"""
import inspect
import os

import pytest

from app.core import cpu
from app.services import news_service as news


class Test할당량_감지:
    def test_숫자를_돌려준다(self):
        q = cpu.cpu_quota()
        assert isinstance(q, float) and q > 0

    def test_읽을_수_없으면_cpu_count로_떨어진다(self, monkeypatch):
        monkeypatch.setattr("builtins.open", lambda *a, **k: (_ for _ in ()).throw(OSError()))
        assert cpu.cpu_quota() == float(os.cpu_count() or 1)


class Test스레드_수:
    """CPU를 태우는 작업과 네트워크를 기다리는 작업을 구분해야 한다.

    한때 둘을 같은 기준(CPU)으로 줄였다가, 0.1 CPU에서 공용 스레드풀이 2개가
    됐다. 5분마다 도는 뉴스 수집 두 개가 그 2개를 전부 차지하는 동안
    대시보드·종목상세 요청(run_in_executor 33곳)이 통째로 대기했다."""

    @pytest.mark.parametrize("할당량, 최대", [(0.1, 2), (0.25, 2), (0.5, 3), (1.0, 6)])
    def test_파싱_스레드는_CPU에_맞춘다(self, monkeypatch, 할당량, 최대):
        monkeypatch.setattr(cpu, "cpu_quota", lambda: 할당량)
        assert cpu.cpu_worker_count(default=20) <= 최대

    @pytest.mark.parametrize("할당량", [0.1, 0.25, 0.5])
    def test_대기_스레드는_CPU가_적어도_넉넉히_둔다(self, monkeypatch, 할당량):
        # 이 스레드들은 CPU를 쓰지 않고 소켓을 기다린다. 줄이면 동시에
        # 기다릴 수 있는 요청 수만 줄어 서로 관계없는 작업이 줄줄이 밀린다
        monkeypatch.setattr(cpu, "cpu_quota", lambda: 할당량)
        assert cpu.io_worker_count(default=24) >= 8, \
            f"CPU {할당량}개에서 공용 스레드 {cpu.io_worker_count(default=24)}개는 너무 적다"

    def test_대기_스레드가_파싱_스레드보다_많다(self, monkeypatch):
        monkeypatch.setattr(cpu, "cpu_quota", lambda: 0.1)
        assert cpu.io_worker_count(24) > cpu.cpu_worker_count(6)

    def test_기본값을_넘지_않는다(self, monkeypatch):
        # CPU가 아무리 많아도 원래 의도한 상한은 지킨다
        monkeypatch.setattr(cpu, "cpu_quota", lambda: 64.0)
        assert cpu.cpu_worker_count(default=6) == 6
        assert cpu.io_worker_count(default=24) == 24

    def test_최소한은_보장한다(self, monkeypatch):
        # 0개가 되면 아무 작업도 못 한다
        monkeypatch.setattr(cpu, "cpu_quota", lambda: 0.01)
        assert cpu.cpu_worker_count(default=20) >= 2
        assert cpu.io_worker_count(default=20) >= 8

    def test_공용_스레드풀은_대기_기준으로_잡는다(self):
        # 요청 처리 중의 블로킹 작업이 전부 여기 얹힌다
        assert "io_worker_count" in inspect.getsource(cpu.configure_thread_limits)

    def test_수치_라이브러리_스레드도_제한한다(self):
        # 0.1 CPU 에서 BLAS 가 코어 수만큼 스레드를 열면 그 자체로 경합이다
        src = inspect.getsource(cpu.configure_thread_limits)
        for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
            assert var in src

    def test_asyncio_기본_스레드풀을_바꾼다(self):
        # run_in_executor 로 도는 작업이 전부 여기 얹힌다.
        # 기본값 min(32, cpu_count()+4) 는 컨테이너에서 과하게 잡힌다
        assert "set_default_executor" in inspect.getsource(cpu.configure_thread_limits)

    def test_시작할_때_적용한다(self):
        from app.main import lifespan
        assert "configure_thread_limits" in inspect.getsource(lifespan)


class Test뉴스_수집:
    def test_파싱_스레드가_CPU에_맞춰_잡힌다(self):
        # 예전에는 64개 고정이었다. RSS 파싱은 CPU를 태우므로 여기는 적게 잡는다
        assert news._FEED_WORKERS <= 8, f"뉴스 피드 스레드 {news._FEED_WORKERS}개는 과하다"

    @pytest.fixture
    def 쉼없음(self):
        """앞선 검사가 남긴 연속 실패 기록을 비운다 — 누가 '쉬는 곳' 이면 결과가 달라진다"""
        저장 = dict(news._연속실패)
        news._연속실패.clear()
        yield
        news._연속실패.clear()
        news._연속실패.update(저장)

    def test_기본은_매_회차_살아있는_곳을_전부_가져온다(self, 쉼없음):
        # 예전엔 14곳씩 돌아서 49곳 한 바퀴에 20분 — 화면에 '3/49 수집' 으로 보였다
        assert news._FEED_BATCH == 0
        고른것 = news._next_batch(news.KR_FEEDS, news._FEED_BATCH)
        assert {s for s, _ in 고른것} == {s for s, _ in news.KR_FEEDS}
        assert len(고른것) == len(news.KR_FEEDS), "같은 언론사를 두 번 넣었다"
        assert len(news._next_batch(news.US_FEEDS, news._FEED_BATCH)) == len(news.US_FEEDS)

    def test_전부_가져올_때도_계속_실패하는_곳은_몇_칸만_찔러본다(self, 쉼없음):
        # 죽은 주소 수십 곳이 매 회차 시간을 다 먹으면 살아 있는 곳까지 못 끝난다
        죽은곳 = [s for s, _ in news.KR_FEEDS[:10]]
        for 이름 in 죽은곳:
            news._연속실패[이름] = news._쉼_기준
        고른것 = [s for s, _ in news._next_batch(news.KR_FEEDS, 0)]
        assert set(s for s, _ in news.KR_FEEDS[10:]) <= set(고른것), "살아 있는 곳이 빠졌다"
        assert len(set(고른것) & set(죽은곳)) == min(news._되살림_칸, len(죽은곳))

    def test_전부_쉬는_중이면_전부_찔러본다(self, 쉼없음):
        # 여기서 빈 목록을 주면 뉴스가 통째로 멈추고 스스로 되살아날 길도 막힌다
        for 이름, _ in news.US_FEEDS:
            news._연속실패[이름] = news._쉼_기준
        assert len(news._next_batch(news.US_FEEDS, 0)) == len(news.US_FEEDS)

    def test_나눠_가져오도록_설정하면_예전처럼_돌아가며_가져온다(self, 쉼없음):
        # NEWS_FEED_BATCH=14 로 되돌릴 수 있어야 한다 — CPU 가 모자랄 때를 위해
        모인곳 = []
        for _ in range(-(-len(news.KR_FEEDS) // 14)):
            묶음 = news._next_batch(news.KR_FEEDS, 14)
            assert len(묶음) == 14 and len({s for s, _ in 묶음}) == 14
            모인곳 += [s for s, _ in 묶음]
        assert set(모인곳) == {s for s, _ in news.KR_FEEDS}

    def test_회차_시간은_가져올_곳_수에_맞춘다(self):
        # 40초 고정이면 49곳을 한꺼번에 가져올 때 뒤쪽이 통째로 버려진다
        바퀴 = -(-len(news.KR_FEEDS) // news._FEED_WORKERS)
        assert news._회차예산(len(news.KR_FEEDS)) >= 바퀴 * news._FEED_TIMEOUT
        assert news._회차예산(3) >= 40
        assert "as_completed(futures, timeout=예산)" in inspect.getsource(news._fetch_all_feeds)

    def test_실패한_언론사_기사는_이전_것을_남긴다(self):
        # 회차마다 일부만 가져오므로, 병합이 없으면 목록이 계속 비어 보인다
        src = inspect.getsource(news._do_refresh_news)
        assert "stale" in src and "all_news.append(a)" in src

    def test_나눠_가져오도록_설정했어도_캐시가_비면_한_번은_넓게_가져온다(self):
        # 배포 직후 캐시가 비면 한두 언론사만 뜨는 문제가 있었다
        src = inspect.getsource(news._do_refresh_news)
        assert "cold" in src and "_FEED_BATCH * 3" in src


class Test기사_보존:
    """수집은 성공했는데 화면에 언론사가 2곳만 뜬 적이 있다.
    원인은 RSS가 발행 시각을 안 주면 기사를 통째로 버린 것이었다.
    그런데 계측은 그것도 '성공'으로 세서, 지표가 문제를 가리고 있었다."""

    def _entry(self, title, dated=True):
        import time as _t
        e = {"title": title, "link": "https://news.example.com/1", "summary": "요약"}
        if dated:
            e["published_parsed"] = _t.gmtime()
        return e

    def _feed(self, entries):
        class F: pass
        f = F(); f.entries = entries
        return f

    def test_발행시각이_없어도_기사를_버리지_않는다(self, monkeypatch):
        import feedparser
        import httpx
        entries = [self._entry("삼성전자 주가 상승", dated=False)]
        monkeypatch.setattr(feedparser, "parse", lambda *a, **k: self._feed(entries))
        monkeypatch.setattr(httpx, "get", lambda *a, **k: type("R", (), {"status_code": 200, "content": b""})())
        items = news._parse_feed("https://x/rss", "테스트언론사", 10)
        assert len(items) == 1, "날짜가 없다고 기사를 버리면 언론사 하나가 통째로 사라진다"

    def test_날짜_있는_기사가_없는_기사보다_앞선다(self, monkeypatch):
        import feedparser
        import httpx
        entries = [self._entry("코스피 하락", dated=False), self._entry("환율 급등", dated=True)]
        monkeypatch.setattr(feedparser, "parse", lambda *a, **k: self._feed(entries))
        monkeypatch.setattr(httpx, "get", lambda *a, **k: type("R", (), {"status_code": 200, "content": b""})())
        items = news._parse_feed("https://x/rss", "테스트언론사", 10)
        ts = {i["title"]: i["_ts"] for i in items}
        assert ts["환율 급등"] > ts["코스피 하락"], "날짜 모르는 기사가 최신 기사를 밀어내면 안 된다"

    def test_기사가_0건이면_성공으로_세지_않는다(self, monkeypatch):
        """'14/14곳 성공'인데 화면에는 2곳만 뜨던 원인이 이 계측 오류였다.

        예전에는 소스에 'if items:' 라는 글자가 있는지를 봤다. 그 뒤에
        판정이 _parse_feed 안쪽으로 옮겨 가면서(0건이면 예외를 던진다)
        글자가 사라졌고, 검사는 동작과 무관하게 깨져 있었다.
        이제는 실제로 돌려 보고 무엇으로 세는지 확인한다."""
        남긴것 = []
        monkeypatch.setattr(news.health, "record_ok",
                            lambda 이름, *a, **kw: 남긴것.append((이름, a, kw)))
        monkeypatch.setattr(news.health, "record_fail", lambda *a, **kw: None)

        결과 = {"빈곳": news.피드실패("기사 40건 중 통과 0건"),
                "받은곳": [{"title": "코스피 상승"}]}

        def 가짜파싱(url, source, limit):
            r = 결과[source]
            if isinstance(r, Exception):
                raise r
            return r

        class 즉시실행기:
            def submit(self, fn, *a, **kw):
                from concurrent.futures import Future
                f = Future()
                try:
                    f.set_result(fn(*a, **kw))
                except Exception as e:                      # noqa: BLE001
                    f.set_exception(e)
                return f

        monkeypatch.setattr(news, "_parse_feed", 가짜파싱)
        monkeypatch.setattr(news, "_feed_executor", 즉시실행기())
        news._fetch_all_feeds([(n, f"https://x/{n}") for n in 결과], 5, batch=2)

        요약 = [x for x in 남긴것 if x[0] == "뉴스 수집"]
        assert 요약, "수집 결과를 안 남기면 화면에서 확인할 방법이 없다"
        말 = " ".join(str(v) for v in 요약[-1][1]) + " " + str(요약[-1][2])
        assert "1/2곳에서 기사 확보" in 말, 말
        assert "1곳은 0건" in 말, f"0건인 곳을 따로 안 세면 '전부 성공'으로 보인다: {말}"

    def test_수집_결과에_0건인_곳을_함께_보고한다(self):
        import inspect as _i
        src = _i.getsource(news._fetch_all_feeds)
        assert "곳은 0건" in src
