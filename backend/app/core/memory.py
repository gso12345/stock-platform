"""
프로세스 메모리 확인.

Render 무료 플랜은 512MB를 넘으면 프로세스를 강제 재시작한다. 재시작 중에는
서비스가 아예 응답하지 않으므로, 무거운 작업을 시작하기 전에 여유가 있는지
확인해서 없으면 건너뛰는 편이 낫다 — 캐시가 조금 비는 것과 서비스가 죽는 것은
비교할 문제가 아니다.

psutil 없이 /proc 으로 읽는다. 배포 대상이 리눅스 컨테이너이고, 이 하나를
위해 의존성을 늘릴 이유가 없다.
"""
from __future__ import annotations

import logging
import os
import threading
import time

log = logging.getLogger(__name__)

# 인스턴스 메모리 한도(MB). Render 무료 플랜 기준이며 환경변수로 조정한다.
MEMORY_LIMIT_MB = int(os.getenv("MEMORY_LIMIT_MB", 512))
# 이 비율을 넘으면 무거운 작업을 건너뛴다 — 얼마나 더 쓰는지 안 적은 일
HEAVY_WORK_THRESHOLD = float(os.getenv("MEMORY_HEAVY_THRESHOLD", 0.75))
# 잠깐 더 쓰는 몫을 적은 일(has_headroom 의 더쓸mb)은 '지금 쓰는 것 + 그 몫' 이 이 비율 아래면 한다.
# 나머지 10%(51MB)는 그동안 들어오는 요청이 쓸 자리다
WORK_CEILING = float(os.getenv("MEMORY_WORK_CEILING", 0.9))


# ── 힙을 여러 개로 나누지 않게 막는다 ────────────────────────
#
# render.yaml 에 MALLOC_ARENA_MAX=2 를 넣어 뒀는데, 프로덕션 화면에는
# '힙 나눔 상한: 제한 없음' 이 떴다. 즉 그 줄이 프로세스에 안 닿았다
# (render.yaml 은 Blueprint 로 만든 서비스에만 적용된다 — 대시보드에서
# 직접 만든 서비스는 이 파일을 읽지 않는다).
#
# 그래서 코드에서 직접 건다. 환경변수와 달리 이건 배포만 하면 반드시
# 걸리고, 어디에 걸렸는지 화면에서 확인할 수 있다.
#
# 왜 걸어야 하나 — 프로덕션 493.6MB 중 197.4MB 가 '해제했는데 OS 에 안
# 돌려준' 몫이었다. glibc 는 스레드가 malloc 을 부를 때 잠금 경합을
# 줄이려고 힙을 여러 개 만드는데, 힙이 나뉘면 빈 자리도 따로 논다.
# 한쪽에 남는 자리가 있어도 다른 쪽은 OS 에서 새로 받아 온다.
# 이 서버는 스레드가 12개인데 CPU 는 0.15개다. 애초에 동시에 돌 수가
# 없으니 경합을 줄여 봐야 얻는 것은 없고 조각만 늘어난다.
#
# mallopt 는 이미 만들어진 힙을 되돌리지는 못한다. 그래서 되도록 이른
# 시점에 — 스레드 풀이 생기기 전에 — 불러야 한다(app/main.py 맨 위).
_M_ARENA_MAX = -8          # glibc malloc.h
_힙나눔_결과: str | None = None


def 얼리기() -> int:
    """뜰 때 읽어 들인 것(모듈·클래스·함수 20만 개쯤)을 쓰레기 청소 대상에서 뺀다. 얼린 개수를 돌려준다.

    파이썬은 객체가 웬만큼 늘면 살아 있는 것을 모두 훑어 돌고 도는 쓰레기를 찾는다. 이 앱에서는 한 번 훑는 데 CPU
    95ms 였고, 그동안 모든 요청이 같이 선다 — 0.15 CPU 에서는 0.6초다. 그런데 그 대부분은 서버가 떠 있는 내내 살아 있는
    것들이라 훑을 까닭이 없다. 얼려 두면 새로 생긴 것만 본다(목록을 많이 만드는 일이 2.9초 → 1.0초).
    얼린 것도 아무도 안 쓰면 그때그때 치워진다(참조 수로) — 못 치우는 것은 서로 물고 도는 것뿐이라 먼저 한 번 청소한다."""
    import gc
    gc.collect()
    gc.freeze()
    return gc.get_freeze_count()


def 힙나눔_제한(최대: int = 2) -> str:
    """스레드마다 힙을 따로 만들지 않게 막고, 무엇을 했는지 돌려준다."""
    global _힙나눔_결과
    이미 = os.getenv("MALLOC_ARENA_MAX")
    if 이미:
        _힙나눔_결과 = f"{이미} (환경변수)"
        return _힙나눔_결과
    try:
        import ctypes
        # mallopt 는 성공하면 1 을 준다. 0 이면 안 먹은 것이므로
        # '걸었다' 고 적으면 안 된다 — 화면이 거짓말을 하게 된다.
        if ctypes.CDLL("libc.so.6").mallopt(_M_ARENA_MAX, 최대) == 1:
            _힙나눔_결과 = f"{최대} (코드)"
        else:
            _힙나눔_결과 = "제한 실패 (mallopt 거부)"
    except Exception as e:                       # glibc 가 아닌 환경(musl 등)
        _힙나눔_결과 = f"제한 못 함 ({type(e).__name__})"
    log.info("힙 나눔 상한: %s", _힙나눔_결과)
    return _힙나눔_결과


def rss_mb() -> float | None:
    """현재 프로세스가 실제로 쓰는 물리 메모리(MB). 못 읽으면 None."""
    try:
        with open("/proc/self/status", encoding="utf-8") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    return int(line.split()[1]) / 1024
    except Exception:
        pass
    # cgroup v2 (컨테이너에서 /proc/self/status 가 호스트 값을 줄 때 대비)
    try:
        with open("/sys/fs/cgroup/memory.current", encoding="utf-8") as f:
            return int(f.read().strip()) / 1024 / 1024
    except Exception:
        return None


def usage_ratio() -> float | None:
    mb = rss_mb()
    return None if mb is None else mb / MEMORY_LIMIT_MB


# RSS 표본 — 시간에 따라 늘고 있는지 보려고 남긴다.
# 순간값만 보면 '지금 85%'는 알아도 '계속 오르는 중인지 평탄한지'를 모른다.
# 파이썬은 한 번 받은 메모리를 잘 돌려주지 않으므로, 초반 상승 후 평탄하면
# 정상이고 계속 오르면 누수다. 그 둘을 구분하는 게 이 표본의 목적이다.
_MAX_SAMPLES = 48          # 5분 간격이면 4시간치
_samples: list[tuple[float, float]] = []      # (기록 시각, RSS MB)


def _지난응답_치우기() -> None:
    """시간이 지난 응답을 캐시에서 버린다(cache.만료_치우기) — 정리에 실패해도 하던 일은 이어 간다"""
    try:
        from app.core.cache import cache
        cache.만료_치우기()
    except Exception as e:
        log.debug("지난 응답 치우기 실패: %s", type(e).__name__)


def record_sample():
    """주기 작업이 부른다. /proc 한 줄 읽는 게 전부라 사실상 공짜다."""
    # 시간이 지난 응답부터 버린다 — 그래야 바로 아래 정리가 그 자리까지 돌려준다
    _지난응답_치우기()
    # 해제했지만 OS 에 안 돌려준 메모리를 먼저 돌려주고, 그다음에 잰다.
    #
    # 예전에는 순서가 반대였다. 그래서 추이 그래프가 전부 '정리 전' 값이었고,
    # 실제 바닥이 430MB 인데 화면에는 461MB 로 나왔다. 30MB 를 계속 부풀려
    # 보여준 셈이라, 남은 여유를 실제보다 적게 판단하게 만들었다.
    #
    # 정리는 몇 밀리초짜리 일이라 5분에 한 번이면 부담이 없다.
    global _last_trim
    _last_trim = trim_native()

    mb = rss_mb()
    if mb is None:
        return
    _samples.append((time.time(), round(mb, 1)))
    if len(_samples) > _MAX_SAMPLES:
        del _samples[0]
    _추적_표본()


def trend() -> dict:
    """RSS 추이 요약 — 늘고 있나, 멈췄나."""
    if len(_samples) < 2:
        return {"samples": len(_samples), "points": [], "per_hour_mb": None, "span_min": 0}
    t0, m0 = _samples[0]
    t1, m1 = _samples[-1]
    span_h = max((t1 - t0) / 3600, 1e-6)
    return {
        "samples": len(_samples),
        # 화면에 스파크라인으로 그릴 값
        "points": [m for _, m in _samples],
        "first_mb": m0,
        "last_mb": m1,
        "min_mb": min(m for _, m in _samples),
        "max_mb": max(m for _, m in _samples),
        "per_hour_mb": round((m1 - m0) / span_h, 1),
        "span_min": round((t1 - t0) / 60),
    }


# ── '무엇이' 늘고 있는지 ────────────────────────────────────
#
# RSS 가 오르는 건 보이는데 원인을 못 찾아 캐시·스레드·라이브러리를 하나씩
# 짚어가며 추측한 적이 있다. 파이썬은 자기가 어디서 무엇을 할당했는지
# 말해 줄 수 있다(tracemalloc). 다만 공짜가 아니라서 —
#
#   · 할당마다 기록을 남기므로 메모리를 10~25% 더 쓰고 CPU 도 더 쓴다
#   · 512MB / 0.15 CPU 짜리 인스턴스에서 상시로 켜 둘 것은 아니다
#
# 그래서 평소엔 꺼 두고, 원인을 찾아야 할 때만 MEM_TRACE=1 로 켠다.
# gc.get_objects() 로는 이걸 대신할 수 없다 — 숫자·문자열만 든 dict 은
# 순환참조가 불가능해서 GC 가 추적을 끊는다. 캐시에 담기는 값이 정확히
# 그 모양이라, 2만 개를 만들어도 '+2개' 로 보인다.
_TRACE = os.getenv("MEM_TRACE", "").strip() in ("1", "true", "yes")
_기준_스냅샷 = None
_기준_시각 = 0.0


def _추적_표본():
    """켜져 있을 때만 기준 스냅샷을 한 번 잡아 둔다."""
    global _기준_스냅샷, _기준_시각
    if not _TRACE or _기준_스냅샷 is not None or len(_samples) < 2:
        return
    try:
        import time as _t
        import tracemalloc
        if not tracemalloc.is_tracing():
            tracemalloc.start(1)
            return          # 켜자마자 찍으면 비어 있다. 다음 표본에서 잡는다
        _기준_스냅샷 = tracemalloc.take_snapshot()
        _기준_시각 = _t.time()
    except Exception as e:
        log.warning(f"메모리 추적 시작 실패: {type(e).__name__}: {e}")


def alloc_growth(top: int = 8) -> dict:
    """기준 시점 이후 어느 코드가 메모리를 늘렸는지.

    MEM_TRACE=1 이 아니면 꺼져 있다고만 알린다."""
    if not _TRACE:
        return {"enabled": False, "ready": False, "items": [], "span_min": 0}
    if _기준_스냅샷 is None:
        return {"enabled": True, "ready": False, "items": [], "span_min": 0}
    try:
        import time as _t
        import tracemalloc
        지금 = tracemalloc.take_snapshot()
        차이 = 지금.compare_to(_기준_스냅샷, "lineno")
        items = []
        for st in 차이[:top]:
            if st.size_diff <= 0:
                continue
            f = st.traceback[0]
            # 경로가 길어 화면을 넘치므로 app/ 아래만 남긴다
            where = f.filename
            if "/app/" in where:
                where = "app/" + where.split("/app/", 1)[1]
            items.append({
                "where": f"{where}:{f.lineno}",
                "grew_kb": round(st.size_diff / 1024),
                "now_kb": round(st.size / 1024),
                "count_diff": st.count_diff,
            })
        return {
            "enabled": True, "ready": True,
            "span_min": round((_t.time() - _기준_시각) / 60),
            "items": items,
        }
    except Exception as e:
        return {"enabled": True, "ready": False, "items": [], "span_min": 0,
                "error": f"{type(e).__name__}: {e}"}


def native_breakdown() -> dict | None:
    """파이썬이 아니라 C 라이브러리(glibc)가 들고 있는 메모리.

    왜 필요한가 — 프로덕션에서 이런 상태를 봤다.

        파이썬 객체   348,456개 → 229,864개  (줄었다)
        메모리        530MB → 541MB          (늘었다)

    객체는 줄었는데 메모리는 늘었다. 그러면 파이썬 객체가 아니다.
    tracemalloc 도 파이썬 할당만 보므로 여기는 못 본다. 남는 후보는
    numpy·pandas 의 C 배열, HTTP 버퍼, 그리고 '해제는 했는데 OS 에
    안 돌려준 메모리' 다.

    실제로 무엇이 잡히는지 재봤다 (숫자는 직접 측정한 값) —

        파이썬 dict 2만 개  →  +0.2MB   거의 안 잡힌다
        numpy 64MB 배열     →  mmap +61MB
        200KB 짜리 200개    →  사용중 +40.9MB

    파이썬의 작은 객체는 여기 안 잡힌다. CPython 이 자체 할당기로
    따로 관리하기 때문이다. 그래서 이 계기판은 정확히 '파이썬 객체가
    아닌 메모리' 만 보여준다 — 지금 찾고 있는 게 바로 그것이다.

        중간 크기(uordblks)  HTTP 응답·압축·파싱 버퍼가 여기 들어간다
        큰 배열(hblkhd)      numpy·pandas. 놓으면 바로 OS 로 돌아간다
        비었지만 붙들고 있음  free() 했는데 OS 에 안 돌려준 것.
        (fordblks)          크면 단편화이고 malloc_trim 으로 준다"""
    try:
        import ctypes

        class _MallInfo2(ctypes.Structure):
            _fields_ = [(n, ctypes.c_size_t) for n in (
                "arena", "ordblks", "smblks", "hblks", "hblkhd", "usmblks",
                "fsmblks", "uordblks", "fordblks", "keepcost")]

        libc = ctypes.CDLL("libc.so.6")
        libc.mallinfo2.restype = _MallInfo2
        mi = libc.mallinfo2()
        mb = lambda v: round(v / 1024 / 1024, 1)   # noqa: E731
        return {
            "arena_mb":     mb(mi.arena),      # 힙에서 확보한 총량
            "mmap_mb":      mb(mi.hblkhd),     # 큰 할당(직접 mmap) — 보통 numpy·pandas
            "in_use_mb":    mb(mi.uordblks),   # 중간 크기 할당 (버퍼류)
            "freed_kept_mb": mb(mi.fordblks),  # 해제했지만 OS 에 안 돌려준 것
            # 힙을 몇 개까지 나눠 쓰게 뒀는지. 이걸 안 보여주면 배포 뒤에
            # '설정이 걸리긴 한 건가'를 확인할 방법이 없어, 효과가 있었는지
            # 없었는지도 판단할 수 없다.
            #
            # 환경변수만 보던 것을 실제 적용 결과로 바꿨다. 프로덕션에서
            # '제한 없음' 이 떠서 환경변수가 안 닿은 것을 알았는데,
            # 코드에서 걸고 나면 환경변수는 여전히 비어 있으므로 그것만
            # 봐서는 걸렸는지 알 수 없다.
            #
            # 환경변수를 먼저 본다. glibc 는 프로세스가 뜰 때 이 값을 읽으므로,
            # 걸려 있다면 그게 실제로 적용된 값이다. 코드에서 건 결과는
            # 환경변수가 없을 때만 의미가 있다.
            "arena_max":    os.getenv("MALLOC_ARENA_MAX") or _힙나눔_결과 or None,
        }
    except Exception:
        return None


def trim_native(label: str = "주기 정리") -> dict | None:
    """해제했지만 OS 에 안 돌려준 메모리를 돌려준다.

    glibc 는 free() 한 메모리를 바로 OS 에 반납하지 않는다. 다음 할당에
    쓰려고 들고 있는 것인데, 조각조각 흩어지면 영영 안 돌아간다.
    malloc_trim(0) 은 그중 돌려줄 수 있는 것을 돌려달라고 요청한다.

    비용은 몇 밀리초다. 5분에 한 번이면 없는 것이나 같고, 단편화가
    원인이라면 이것만으로 해결된다. 효과가 없으면 숫자가 0으로 나오므로
    '아니었다'는 것도 바로 알 수 있다."""
    before = rss_mb()
    try:
        import ctypes
        ctypes.CDLL("libc.so.6").malloc_trim(0)
    except Exception:
        return None
    after = rss_mb()
    if before is None or after is None:
        return None
    freed = round(before - after, 1)
    if freed >= 1:
        log.info(f"{label}: {freed}MB 를 OS 에 돌려줬습니다 ({before:.0f} → {after:.0f}MB)")
    return {"before_mb": round(before, 1), "after_mb": round(after, 1), "freed_mb": freed}


# 마지막 정리 결과 — 화면에서 '효과가 있었나'를 보려고 남긴다
_last_trim: dict | None = None


def last_trim() -> dict | None:
    return _last_trim


# ── 한도에 다가가면 5분을 기다리지 않는다 ────────────────────
#
# 주기 정리는 5분에 한 번이다. 평소에는 충분한데, 그 5분 사이에 95% 까지
# 올라간 것을 실제로 봤다 — 485/512MB. 그때 마지막 정리 기록은 74.7MB 를
# 돌려받은 것이었다(505 → 430MB). 즉 정리는 잘 듣는데 주기가 못 따라갔다.
#
# 그래서 무거운 일을 시작하기 전에 한 번 더 본다. 이미 여유가 없으면 그
# 자리에서 정리하고, 그러고도 모자라면 그 일을 건너뛴다. 몇 밀리초를 써서
# 강제 재시작을 피하는 쪽이 낫다.
TRIM_THRESHOLD = float(os.getenv("MEMORY_TRIM_THRESHOLD", 0.85))
# 너무 자주 부르면 CPU 0.15개에서 그것대로 부담이다
_TRIM_MIN_INTERVAL_SEC = int(os.getenv("MEMORY_TRIM_MIN_INTERVAL", 30))
_last_trim_at = 0.0


def trim_if_tight() -> dict | None:
    """여유가 없으면 그 자리에서 정리한다. 아니면 아무 일도 안 한다.

    돌려주는 값은 실제로 정리했을 때만 있다 — 부르는 쪽이 '했는지' 를
    알 수 있어야 화면에 남길지 판단할 수 있다."""
    비율 = usage_ratio()
    return None if 비율 is None or 비율 < TRIM_THRESHOLD else _바로_정리(비율)


def _바로_정리(비율: float) -> dict | None:
    """시간이 지난 응답을 버리고, 놓았는데 OS 에 안 돌려준 메모리를 돌려준다. _TRIM_MIN_INTERVAL_SEC 에 한 번만"""
    global _last_trim, _last_trim_at
    지금 = time.time()
    if 지금 - _last_trim_at < _TRIM_MIN_INTERVAL_SEC:
        return None
    _last_trim_at = 지금
    _지난응답_치우기()
    결과 = trim_native(label=f"여유 부족({비율:.0%}) 즉시 정리")
    if 결과:
        _last_trim = 결과
    return 결과


def proc_breakdown() -> dict | None:
    """RSS 를 '코드'와 '데이터'로 나눈다.

    관리자 화면의 '파이썬 자체·기타'가 프로덕션에서 281MB로 찍혔는데, 그게
    무엇인지 알 방법이 없었다. 커널이 이미 답을 들고 있다 —

      Shared_Clean   라이브러리 코드(.so). 디스크에서 매핑된 것이라 줄일 수
                     없고, 다른 프로세스와 공유한다
      Private_Dirty  이 프로세스만의 실제 메모리. 파이썬 객체가 여기 있다
      Pss            공유분을 나눠 가진 '공정 분담분'

    smaps_rollup 은 리눅스 4.14+ 에서만 있다. 없으면 None."""
    try:
        d: dict[str, float] = {}
        with open("/proc/self/smaps_rollup", encoding="utf-8") as f:
            for line in f:
                k, _, v = line.partition(":")
                if "kB" in v:
                    d[k.strip()] = int(v.split()[0]) / 1024
        if not d:
            return None
        return {
            "rss_mb":           round(d.get("Rss", 0), 1),
            "pss_mb":           round(d.get("Pss", 0), 1),
            "code_shared_mb":   round(d.get("Shared_Clean", 0), 1),
            "private_dirty_mb": round(d.get("Private_Dirty", 0), 1),
            "private_clean_mb": round(d.get("Private_Clean", 0), 1),
        }
    except Exception:
        return None


def object_stats(top: int = 8) -> dict:
    """파이썬이 들고 있는 객체 종류별 개수.

    전체 순회지만 20ms 안팎이라 관리자 화면 갱신 주기(15초)에는 부담이 없다.
    '무엇이 많은가'를 알면 어디를 들여다볼지 정할 수 있다."""
    import gc
    import sys as _sys
    import threading as _th
    from collections import Counter
    try:
        objs = gc.get_objects()
        c = Counter(type(o).__name__ for o in objs)
        total = len(objs)
        del objs
        return {
            "total": total,
            "blocks": _sys.getallocatedblocks(),
            "threads": _th.active_count(),
            "gc_counts": list(gc.get_count()),
            "top": [{"name": n, "count": v} for n, v in c.most_common(top)],
        }
    except Exception:
        return {"total": 0, "blocks": 0, "threads": 0, "gc_counts": [], "top": []}


def data_stores() -> list[dict]:
    """메모리에 상주하는 '데이터' 목록 — 무엇이 몇 건 들어 있는지.

    라이브러리와 달리 이쪽은 우리가 직접 올려둔 것이라 줄일 수 있다.
    관리자 화면에서 크기와 함께 '무슨 데이터인지'를 보여줘야, 예를 들어
    국내 종목 DB 를 PostgreSQL 로 옮길지 같은 판단을 할 수 있다.

    크기는 근사값이다. 같은 모양의 dict 수천 개라 앞쪽 표본으로 곱해도
    자릿수는 정확하다."""
    from app.core.cache import _rough_size, cache

    rows: list[dict] = []

    def add(name: str, obj, count: int, what: str, movable: bool = True):
        try:
            n = _rough_size(obj)
        except Exception:
            n = 0
        rows.append({
            "name": name, "items": count, "bytes": n,
            "mb": round(n / 1024 / 1024, 2), "what": what, "movable": movable,
        })

    try:
        from app.services.listings.ticker_service import builtin as 내장
        from app.services.listings.ticker_service import kr as 국내
        from app.services.listings.ticker_service import us as 미국
        kr = 국내.kr_status()
        add("국내 종목 DB", 국내._kr_db, len(국내._kr_db),
            f"KRX 상장 종목 — 출처 {kr['source']}"
            + (f" · 내장 폴백 {kr['builtin_count']}개로 축소 동작 중" if kr["degraded"]
               else " · 종목코드·이름·시장(KOSPI/KOSDAQ)"))
        add("국내 시세 스냅샷", 국내._fdr_price_cache, len(국내._fdr_price_cache),
            "종목별 현재가·등락·거래량·시가총액·시가/고가/저가")
        add("미국 종목 DB", 미국._us_db, len(미국._us_db),
            "미국 상장 종목·ETF 목록 — 심볼·이름·거래소")
        add("국내 종목 내장 목록", 내장.KR_TICKERS_BUILTIN, len(내장.KR_TICKERS_BUILTIN),
            "외부 조회가 모두 실패했을 때 쓰는 기본 종목", movable=False)
        add("미국 종목 한글명", 내장.KO_NAME_MAP, len(내장.KO_NAME_MAP),
            "'AAPL → 애플' 같은 검색·표시용 별칭", movable=False)
    except Exception:
        pass

    st = cache.stats()
    rows.append({
        "name": "응답 캐시", "items": st["items"], "bytes": st["bytes"],
        "mb": st["mb"], "movable": True,
        "what": "시세·차트·뉴스·재무 등 API 응답 (한도 초과 시 자동 정리)",
    })
    return sorted(rows, key=lambda r: -r["bytes"])


# ── 뒤에서 도는 일을 시작해도 되나 ───────────────────────────
#
# 예전에는 모든 일을 75%(384MB) 한 줄로 막았다. 그런데 이 서버는 사람이 좀 쓰면 평소에도 그 위에 있어서, 막힌 채로 몇 시간이
# 갔다 — 운영에서 스크리닝 원천·공모주 목록이 여섯 시간 넘게 하나도 안 채워졌고, 그것이 로그에만 남아 밖에서는 알 수 없었다.
# 운영 크기의 자료로 재 보니 일마다 잠깐 더 쓰는 것은 많아야 27MB 다(미국 SEC 재무 전부. 나스닥 목록 19MB, 스크리닝 표 22MB,
# 13F 공시 한 건 15MB, 미국 시세 1,500종목 12MB). 128MB 를 비워 둘 까닭이 없었다.
#
# 그래서 일마다 더 쓸 몫을 적고, 그만큼 더 써도 천장(WORK_CEILING) 아래인지로 본다. 여러 일이 한꺼번에 시작하면 저마다
# '나 하나는 괜찮다' 고 보므로, 방금 시작한 다른 일이 곧 쓸 몫도 셈에 넣는다. 이름이 괄호 앞까지 같은 일(스크리닝 원천(us_q) ·
# 스크리닝 원천(us_px))은 한 줄로 서서 하나씩 도니 몫을 겹쳐 세지 않는다.
_곧쓸초 = 30.0
_곧쓸것: dict[str, tuple[float, float]] = {}       # 일 → (시작한 때, 더 쓸 MB)
_자리잠금 = threading.Lock()
#: 뒤에서 도는 일을 몇 번 시작했고 몇 번 건너뛰었나 — /health 와 관리자 화면에 남긴다
_일기록: dict = {"started": 0, "skipped": 0, "last": None, "at": None}
_일이름 = "뒤에서 도는 일(메모리 여유)"


def _자리있나(비율: float, label: str, 더쓸mb: float | None) -> bool:
    if 더쓸mb is None:
        return 비율 < HEAVY_WORK_THRESHOLD
    일, 지금 = label.split("(")[0].strip(), time.time()
    with _자리잠금:
        남의몫 = sum(mb for k, (때, mb) in _곧쓸것.items() if k != 일 and 지금 - 때 < _곧쓸초)
        있나 = 비율 + (더쓸mb + 남의몫) / MEMORY_LIMIT_MB < WORK_CEILING
        if 있나:
            _곧쓸것[일] = (지금, 더쓸mb)
    return 있나


def has_headroom(label: str = "작업", 더쓸mb: float | None = None) -> bool:
    """뒤에서 도는 일을 시작해도 되는지.

    더쓸mb — 그 일이 도는 동안 잠깐 더 쓰는 메모리(잰 값). 안 적으면 얼마나 쓸지 모르는 무거운 일로 보고
    HEAVY_WORK_THRESHOLD 로 막는다.

    측정할 수 없는 환경(로컬 등)에서는 막지 않는다 — 알 수 없다는 이유로
    기능을 끄면 개발이 불편해진다."""
    r = usage_ratio()
    if r is None:
        return True
    됨 = _자리있나(r, label, 더쓸mb)
    if not 됨 and _바로_정리(r):
        # 막기 전에 한 번 털어 본다. 붙들고만 있던 몫이 크면 이것만으로
        # 여유가 생겨, 굳이 갱신을 거를 이유가 없어진다.
        # (프로덕션에서 한 번에 74.7MB 를 돌려받은 적이 있다)
        r = usage_ratio() or r
        됨 = _자리있나(r, label, 더쓸mb)
    from app.core import health
    if 됨:
        _일기록["started"] += 1
        health.record_ok(_일이름, None, f"마지막: {label}")
        return True
    _일기록.update(skipped=_일기록["skipped"] + 1, last=label, at=time.time())
    글 = f"메모리 여유 부족으로 {label} 건너뜀 ({r * MEMORY_LIMIT_MB:.0f}MB / {MEMORY_LIMIT_MB}MB, {r:.0%})"
    log.warning(글)
    health.record_fail(_일이름, 글)
    return False


def 일_상태() -> dict:
    """뒤에서 도는 일이 메모리 때문에 멈춰 있나 — 밖에서 본다(/health). 얼마나 쓰는지는 관리자 화면에서만"""
    때 = _일기록["at"]
    return {"started": _일기록["started"], "skipped": _일기록["skipped"], "last": _일기록["last"],
            "ago": None if 때 is None else round(time.time() - 때)}
