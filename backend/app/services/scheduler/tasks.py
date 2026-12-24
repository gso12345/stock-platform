"""백그라운드 일 띄우기 — 참조를 잡아 두고, 끝나거나 죽으면 반드시 로그를 남긴다."""
import asyncio
import logging

log = logging.getLogger(__name__)


# 실행 중인 백그라운드 태스크 참조.
# create_task 가 돌려준 Task 를 아무도 잡고 있지 않으면 가비지 컬렉션 대상이
# 되어 도중에 조용히 사라질 수 있다(파이썬 공식 문서의 경고). 실제로 시세
# 갱신 루프가 그렇게 사라져 실시간이 동작하지 않았다.
_tasks: set = set()


def _spawn(coro, name: str):
    task = asyncio.get_running_loop().create_task(coro, name=name)
    _tasks.add(task)
    task.add_done_callback(lambda t: (_tasks.discard(t), _on_task_done(t, name)))
    return task


def _on_task_done(task, name: str):
    """백그라운드 루프가 끝나면 반드시 흔적을 남긴다.

    예전에는 태스크가 예외로 죽어도 아무 로그가 없어, 시세가 갱신되지 않는데도
    서버는 정상으로 보였다."""
    if task.cancelled():
        log.warning(f"백그라운드 작업 취소됨: {name}")
        return
    exc = task.exception()
    if exc:
        log.error(f"백그라운드 작업 중단: {name}: {type(exc).__name__}: {exc}", exc_info=exc)
    else:
        log.warning(f"백그라운드 작업 종료: {name}")
