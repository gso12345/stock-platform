"""
메모리가 한도에 붙어 있던 것 — 485/512MB (95%).

프로덕션 화면을 보고 알아낸 것 세 가지 —

  1) 485MB 중 245.6MB 는 이미 해제한 메모리였다. 실제로 쓰는 건 158.7MB.
     glibc 가 돌려주지 않고 들고 있었을 뿐이다.
  2) 정리(malloc_trim)는 잘 듣는다. 마지막 기록이 74.7MB 를 돌려받은 것이었다
     (505 → 430MB). 그런데 5분에 한 번뿐이라 그 사이에 95% 까지 올라갔다.
  3) 추이 그래프가 전부 '정리 전' 값이었다. 표본을 먼저 담고 그다음에
     정리하고 있어서, 실제 바닥이 430MB 인데 화면에는 461MB 로 나왔다.

여기서 못 박는 것은 그 셋이다.
"""

import pytest

from app.core import memory


@pytest.fixture
def 정리흔적(monkeypatch):
    """malloc_trim 을 부르는 대신 호출을 기록한다.

    실제 trim 을 부르면 이 테스트 프로세스의 RSS 에 따라 결과가 달라져
    검사가 흔들린다. 우리가 확인할 것은 '언제 부르는가' 다."""
    기록 = []

    def _가짜(label="주기 정리"):
        기록.append(label)
        return {"before_mb": 500.0, "after_mb": 430.0, "freed_mb": 70.0}

    monkeypatch.setattr(memory, "trim_native", _가짜)
    return 기록


class Test표본을_정리_뒤에_잰다:
    def test_정리하고_나서_기록한다(self, monkeypatch):
        """순서가 반대면 그래프가 계속 정리 전 값을 그린다 — 실제보다
        30MB 나쁘게 보였다."""
        순서 = []

        def _가짜정리(label="주기 정리"):
            순서.append("정리")
            return {"before_mb": 500.0, "after_mb": 430.0, "freed_mb": 70.0}

        def _가짜RSS():
            순서.append("기록")
            return 430.0

        monkeypatch.setattr(memory, "trim_native", _가짜정리)
        monkeypatch.setattr(memory, "rss_mb", _가짜RSS)
        monkeypatch.setattr(memory, "_samples", [])
        memory.record_sample()

        assert 순서[:2] == ["정리", "기록"], f"순서가 {순서} 다 — 정리가 먼저여야 한다"

    def test_그래프에_정리_뒤_값이_들어간다(self, monkeypatch, 정리흔적):
        """정리 전 500 이 아니라 정리 후 430 이 담겨야 한다."""
        monkeypatch.setattr(memory, "rss_mb", lambda: 430.0)
        monkeypatch.setattr(memory, "_samples", [])
        memory.record_sample()
        assert [m for _, m in memory._samples] == [430.0]


class Test한도에_다가가면_바로_정리한다:
    def test_여유가_있으면_아무_일도_안_한다(self, monkeypatch, 정리흔적):
        """평소에 몇 초마다 부르면 CPU 0.15개에서 그것대로 부담이다."""
        monkeypatch.setattr(memory, "usage_ratio", lambda: 0.50)
        monkeypatch.setattr(memory, "_last_trim_at", 0.0)
        assert memory.trim_if_tight() is None
        assert 정리흔적 == []

    def test_한도에_붙으면_정리한다(self, monkeypatch, 정리흔적):
        monkeypatch.setattr(memory, "usage_ratio", lambda: 0.95)
        monkeypatch.setattr(memory, "_last_trim_at", 0.0)
        assert memory.trim_if_tight() is not None
        assert len(정리흔적) == 1

    def test_연달아_불러도_한_번만_한다(self, monkeypatch, 정리흔적):
        """요청이 몰리면 이 함수도 같이 몰린다. 매번 정리하면 그게 부담이다."""
        monkeypatch.setattr(memory, "usage_ratio", lambda: 0.95)
        monkeypatch.setattr(memory, "_last_trim_at", 0.0)
        for _ in range(5):
            memory.trim_if_tight()
        assert len(정리흔적) == 1, f"{len(정리흔적)}번 정리했다"

    def test_정리하면_화면에_남는다(self, monkeypatch, 정리흔적):
        """즉시 정리한 결과가 안 남으면, 화면의 '마지막 정리'가 5분 전
        기록에 머물러 방금 무슨 일이 있었는지 알 수 없다."""
        monkeypatch.setattr(memory, "usage_ratio", lambda: 0.95)
        monkeypatch.setattr(memory, "_last_trim_at", 0.0)
        monkeypatch.setattr(memory, "_last_trim", None)
        memory.trim_if_tight()
        assert memory.last_trim() is not None

    def test_기준을_환경변수로_바꿀_수_있다(self):
        assert 0.5 < memory.TRIM_THRESHOLD < 1.0


class Test무거운_작업_전에_한_번_턴다:
    def test_턴_뒤_여유가_생기면_건너뛰지_않는다(self, monkeypatch):
        """붙들고만 있던 몫이 크면 정리만으로 여유가 생긴다. 그때까지
        갱신을 거르면, 고칠 수 있는 상황인데 기능을 껐던 셈이다."""
        상태 = {"비율": 0.90}
        monkeypatch.setattr(memory, "usage_ratio", lambda: 상태["비율"])

        def _가짜정리(label="주기 정리"):
            상태["비율"] = 0.55        # 정리로 여유가 생겼다
            return {"before_mb": 460.0, "after_mb": 285.0, "freed_mb": 175.0}

        monkeypatch.setattr(memory, "trim_native", _가짜정리)
        monkeypatch.setattr(memory, "_last_trim_at", 0.0)
        assert memory.has_headroom("테스트") is True

    def test_털어도_모자라면_건너뛴다(self, monkeypatch):
        monkeypatch.setattr(memory, "usage_ratio", lambda: 0.95)
        monkeypatch.setattr(memory, "trim_native",
                            lambda label="주기 정리": {"before_mb": 490.0, "after_mb": 488.0, "freed_mb": 2.0})
        monkeypatch.setattr(memory, "_last_trim_at", 0.0)
        assert memory.has_headroom("테스트") is False

    def test_잴_수_없으면_막지_않는다(self, monkeypatch):
        """로컬처럼 못 재는 환경에서 기능을 끄면 개발이 불편해진다."""
        monkeypatch.setattr(memory, "usage_ratio", lambda: None)
        assert memory.has_headroom("테스트") is True


class Test더_쓸_몫을_적은_일:
    """예전에는 모든 일을 75% 한 줄로 막았다. 이 서버는 사람이 좀 쓰면 평소에도 그 위라, 운영에서 스크리닝 원천·공모주 목록이
    여섯 시간 넘게 하나도 안 채워졌다. 일마다 잠깐 더 쓰는 것은 많아야 27MB 인데 128MB 를 비워 둬야 시작했다"""

    @pytest.fixture(autouse=True)
    def _메모리(self, monkeypatch):
        self.비율 = 0.80
        self.턺 = 0
        monkeypatch.setattr(memory, "MEMORY_LIMIT_MB", 500)
        monkeypatch.setattr(memory, "usage_ratio", lambda: self.비율)
        monkeypatch.setattr(memory, "_곧쓸것", {})
        monkeypatch.setattr(memory, "_last_trim_at", 0.0)
        monkeypatch.setattr(memory, "_일기록", {"started": 0, "skipped": 0, "last": None, "at": None})

        def 턺(label=""):
            self.턺 += 1
            return {"before_mb": 1.0, "after_mb": 1.0, "freed_mb": 0.0}
        monkeypatch.setattr(memory, "trim_native", 턺)

    def test_더_써도_천장_아래면_한다(self):
        assert memory.has_headroom("무거운 일") is False, "얼마나 쓸지 안 적은 일은 예전처럼 75%"
        assert memory.has_headroom("공모주 자료", 더쓸mb=20) is True
        self.비율 = 0.87                                  # 435MB + 20 > 450MB
        assert memory.has_headroom("공모주 자료", 더쓸mb=20) is False
        assert memory.has_headroom("공모주 자료", 더쓸mb=10) is True

    def test_막기_전에_85퍼센트가_안_돼도_턴다(self):
        """막기 전에 한 번 턴다고 적어 놓고, 실제로는 85%(TRIM_THRESHOLD) 아래에서는 안 털고 막기만 했다"""
        assert memory.has_headroom("무거운 일") is False and self.턺 == 1
        assert memory.has_headroom("무거운 일") is False and self.턺 == 1, "30초에 한 번만"

    def test_방금_시작한_다른_일의_몫도_센다(self, monkeypatch):
        지금 = [1000.0]
        monkeypatch.setattr(memory.time, "time", lambda: 지금[0])
        assert memory.has_headroom("투자 대가 자료", 더쓸mb=40) is True          # 400 + 40
        assert memory.has_headroom("스크리닝 표(US) 미리 짓기", 더쓸mb=25) is False, "둘이 같이 돌면 465MB 다"
        지금[0] += memory._곧쓸초 + 1
        assert memory.has_headroom("스크리닝 표(US) 미리 짓기", 더쓸mb=25) is True, "그 뒤로는 실제로 쓴 것이 재진다"

    def test_한_줄로_도는_일은_몫을_겹쳐_세지_않는다(self):
        """원천은 일꾼 하나가 차례로 받는다 — 겹쳐 세면 네댓 개 받고 다시 막힌다"""
        assert all(memory.has_headroom(f"스크리닝 원천({칸})", 더쓸mb=15) for 칸 in ("us_q", "us_fh", "us_px", "us_fin", "etf_fee"))

    def test_메모리가_80퍼센트여도_스크리닝_원천을_실제로_받는다(self, monkeypatch):
        from app.services.screening import service as S
        받음: list = []
        monkeypatch.setattr(S, "_받기", lambda 칸, 빈것만=False: 받음.append(칸))

        def 맡기고_기다리기():
            S._일_맡기기("us_fh")
            S._원천일꾼.submit(lambda: None).result(timeout=10)
        맡기고_기다리기()
        assert 받음 == ["us_fh"], "예전에는 여기서 '메모리 여유 부족' 으로 건너뛰었다"
        self.비율 = 0.89
        맡기고_기다리기()
        assert 받음 == ["us_fh"] and memory.일_상태()["skipped"] == 1, "천장을 넘기면서까지 받지는 않는다"

    def test_건너뛴_것이_밖에서_보인다(self):
        from fastapi.testclient import TestClient

        from app.core import health
        from app.main import app
        assert memory.has_headroom("공모주 자료", 더쓸mb=20) is True
        self.비율 = 0.95
        assert memory.has_headroom("스크리닝 원천(us_fh)", 더쓸mb=15) is False
        일 = TestClient(app).get("/health").json()["jobs"]
        assert (일["started"], 일["skipped"], 일["last"]) == (1, 1, "스크리닝 원천(us_fh)") and 일["ago"] < 60
        줄 = next(z for z in health.snapshot() if z["name"] == memory._일이름)
        assert "스크리닝 원천(us_fh)" in 줄["last_error"] and 줄["streak"] >= 1
        self.비율 = 0.5
        assert memory.has_headroom("공모주 자료", 더쓸mb=20) is True
        assert next(z for z in health.snapshot() if z["name"] == memory._일이름)["streak"] == 0, "다시 돌면 고장 표시를 지운다"

    def test_자료_받는_일은_모두_더_쓸_몫을_적는다(self):
        """안 적은 일은 75% 에서 막힌다 — 새 일을 붙이며 빠뜨리면 그 자료만 다시 조용히 멈춘다"""
        import re
        from pathlib import Path
        안적음 = {m for p in (Path(__file__).parents[2] / "app").rglob("*.py")
               for m in re.findall(r'has_headroom\(f?"([^"]+)"\)', p.read_text(encoding="utf-8"))}
        assert 안적음 == {"시작 시 미국 순위표", "일일 펀더멘털 갱신"}


class Test지난_응답은_주기마다_치운다:
    """get 은 물어본 열쇠만 치운다 — 한 번 열어 본 종목의 차트·재무는 시간이 지나도 상한(80MB)이 찰 때까지 쌓였다"""

    def _캐시(self):
        from app.core.cache import TTLCache
        c = TTLCache()
        c.set("fund:A", {"per": 1.0}, -1)                 # 이미 지난 것
        c.set("feed:new", [1], -1)
        c.set("fund:B", {"per": 2.0}, 600)
        return c

    def test_지난_것만_버리고_지난_값_보관함은_둔다(self):
        c = self._캐시()
        앞 = c.bytes_used()
        assert 0 < c.만료_치우기() < 앞
        assert c.size() == 1 and c.get("fund:B") == {"per": 2.0}
        assert c.get("fund:A") is None and c.get_stale("fund:A") == {"per": 1.0}, "바깥이 막혔을 때 쓸 값은 남는다"
        assert c.만료_치우기() == 0

    def test_지우라면_지난_값_보관함에만_남은_것도_지운다(self):
        """탈퇴·글 삭제 뒤 피드를 지울 때, 신선 캐시에서 이미 빠진 옛 피드가 보관함에 남으면 안 된다"""
        c = self._캐시()
        c.만료_치우기()
        assert c.delete_pattern("feed:") == 1 and c.get_stale("feed:new") is None
        assert c.get_stale("fund:A") is not None

    def test_주기_정리_앞에_치운다(self, monkeypatch):
        """치운 뒤에 털어야 그 자리까지 돌려받는다"""
        from app.core import cache as C
        순서: list = []
        monkeypatch.setattr(C.cache, "만료_치우기", lambda: 순서.append("치움") or 0, raising=False)
        monkeypatch.setattr(memory, "trim_native", lambda label="": 순서.append("턺"))
        monkeypatch.setattr(memory, "_samples", [])
        memory.record_sample()
        assert 순서 == ["치움", "턺"]


class Test힙_나눔_상한:
    def test_설정값을_화면에_내보낸다(self, monkeypatch):
        """배포한 뒤 '설정이 걸리긴 한 건가'를 확인할 방법이 있어야,
        효과가 있었는지 없었는지도 판단할 수 있다."""
        monkeypatch.setenv("MALLOC_ARENA_MAX", "2")
        # 환경변수가 걸려 있으면 그게 실제로 적용된 값이다 — glibc 는
        # 프로세스가 뜰 때 읽는다. 코드에서 건 결과보다 먼저 봐야 한다.
        monkeypatch.setattr(memory, "_힙나눔_결과", "8 (코드)")
        n = memory.native_breakdown()
        if n is None:
            pytest.skip("이 환경에서는 mallinfo2 를 못 읽는다")
        assert n["arena_max"] == "2"

    def test_아무_상한도_안_걸렸으면_없다고_알려준다(self, monkeypatch):
        """없는 상한을 걸렸다고 적으면 '설정했는데 왜 안 줄지' 를 영영 못 찾는다."""
        monkeypatch.delenv("MALLOC_ARENA_MAX", raising=False)
        monkeypatch.setattr(memory, "_힙나눔_결과", None)
        n = memory.native_breakdown()
        if n is None:
            pytest.skip("이 환경에서는 mallinfo2 를 못 읽는다")
        assert n["arena_max"] is None

    def test_코드에서_걸었으면_그렇게_적는다(self, monkeypatch):
        """render.yaml 은 Blueprint 로 만든 서비스에만 적용된다. 프로덕션에서
        환경변수가 안 닿아 '제한 없음' 이 떴고, 그래서 코드에서 직접 걸게
        됐다. 그러면 환경변수는 여전히 비어 있으므로 그것만 봐서는 걸렸는지
        알 수 없다 — 실제 적용 결과를 내보내야 한다."""
        monkeypatch.delenv("MALLOC_ARENA_MAX", raising=False)
        monkeypatch.setattr(memory, "_힙나눔_결과", "2 (코드)")
        n = memory.native_breakdown()
        if n is None:
            pytest.skip("이 환경에서는 mallinfo2 를 못 읽는다")
        assert n["arena_max"] == "2 (코드)"

    def test_배포_설정에_들어_있다(self):
        """render.yaml 에서 빠지면 프로덕션에는 안 걸린다."""
        from pathlib import Path
        y = Path(__file__).resolve().parents[3] / "render.yaml"
        if not y.exists():
            pytest.skip("render.yaml 이 없다")
        본문 = y.read_text(encoding="utf-8")
        assert "MALLOC_ARENA_MAX" in 본문, "배포 설정에 힙 나눔 상한이 없다"
