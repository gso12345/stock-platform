"""설명서가 코드와 어긋나지 않게 — README·CLAUDE.md·docs·환경변수 본보기·시작 명령.

설명서는 고치라고 알려 주는 것이 없어 조용히 낡는다. 실제로 환경변수 본보기에는 지운 열쇠가 남아 있고 새로 생긴 열쇠
열셋은 없었다. 이름과 길처럼 기계가 맞대어 볼 수 있는 것은 여기서 맞대어 본다.
"""
import json
import os
import re
from functools import lru_cache
from pathlib import Path

import pytest

from app.core.config import Settings

뿌리 = Path(__file__).resolve().parents[3]
문서들 = [뿌리 / "README.md", 뿌리 / "CLAUDE.md", *sorted((뿌리 / "docs").glob("*.md"))]
#: 문서에서 길을 줄여 적을 때의 기준 — 'services/market/…' 는 backend/app 아래, 'pages/…' 는 frontend/src 아래
기준들 = ["", "backend", "backend/app", "backend/app/services", "backend/app/services/market", "backend/app/services/listings",
        "backend/app/services/fundamentals", "backend/app/api", "backend/app/api/routes", "frontend", "frontend/src",
        ".github/workflows"]


@lru_cache
def 저장소_파일들() -> dict[str, str]:
    """파일 이름 → 길 하나"""
    모음 = {}
    for 자리, 폴더들, 파일들 in os.walk(뿌리):
        폴더들[:] = [d for d in 폴더들 if d not in {"node_modules", "dist", "venv", ".venv", ".git", "__pycache__"}]
        for f in 파일들:
            모음[f] = os.path.join(자리, f)
    return 모음


def 코드가_읽는_이름() -> set[str]:
    이름들 = set(Settings.model_fields)
    for p in (뿌리 / "backend" / "app").rglob("*.py"):
        이름들 |= set(re.findall(r"""os\.(?:getenv|environ\.get)\(\s*["']([A-Z][A-Z0-9_]+)["']""", p.read_text(encoding="utf-8")))
    return 이름들


def 화면이_읽는_이름() -> set[str]:
    글 = "".join(p.read_text(encoding="utf-8") for p in (뿌리 / "frontend" / "src").rglob("*.ts*")
                 if "__tests__" not in p.parts)
    글 += (뿌리 / "frontend" / "vite.config.ts").read_text(encoding="utf-8")
    return set(re.findall(r"\bVITE_[A-Z_]+\b", 글))


def 적힌_이름(글: str) -> set[str]:
    return set(re.findall(r"`([A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+)`", 글))


def 본보기_이름(길: str) -> set[str]:
    return set(re.findall(r"^#? ?([A-Z][A-Z0-9_]+)=", (뿌리 / 길).read_text(encoding="utf-8"), re.M))


class Test환경변수:
    글 = (뿌리 / "docs" / "configuration.md").read_text(encoding="utf-8")

    def test_코드가_읽는_것은_모두_설명서에_있다(self):
        빠진것 = (코드가_읽는_이름() | 화면이_읽는_이름()) - 적힌_이름(self.글)
        assert not 빠진것, f"docs/configuration.md 에 없다: {sorted(빠진것)}"

    def test_설명서에_적힌_것은_코드에_있다(self):
        남은것 = 적힌_이름(self.글) - 코드가_읽는_이름() - 화면이_읽는_이름()
        assert not 남은것, f"이제 안 쓰는 이름이 docs/configuration.md 에 남아 있다: {sorted(남은것)}"

    def test_본보기에는_설정이_모두_있고_없는_이름은_없다(self):
        assert 본보기_이름("backend/.env.example") == set(Settings.model_fields)
        assert 본보기_이름("frontend/.env.example") == 화면이_읽는_이름()

    @pytest.mark.parametrize("길", ["backend/.env.example", "frontend/.env.example"])
    def test_본보기를_그대로_복사해도_켜지는_것이_없다(self, 길):
        """예전에는 '발급받은_FINNHUB_KEY' 같은 글이 값으로 들어 있어, 복사만 하면 그 가짜 열쇠로 물으러 갔다."""
        켜진줄 = [l for l in (뿌리 / 길).read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")]
        assert 켜진줄 == []


class Test길:
    @pytest.mark.parametrize("문서", 문서들, ids=lambda p: p.name)
    def test_문서끼리_이은_곳이_있다(self, 문서):
        def 자리표(글):          # GitHub 이 제목에서 만드는 자리 이름
            return {re.sub(r"[^\w가-힣 -]", "", 제목.strip().lower()).replace(" ", "-")
                    for 제목 in re.findall(r"^#+ (.+)$", 글, re.M)}
        끊긴것 = []
        for 곳 in re.findall(r"\]\(([^)\s]+)\)", 문서.read_text(encoding="utf-8")):
            if 곳.startswith("http"):
                continue
            길, _, 자리 = 곳.partition("#")
            파일 = (문서.parent / 길).resolve() if 길 else 문서
            if not 파일.exists() or (자리 and 자리 not in 자리표(파일.read_text(encoding="utf-8"))):
                끊긴것.append(곳)
        assert not 끊긴것, f"{문서.name} 에서 이어지지 않는다: {끊긴것}"

    @pytest.mark.parametrize("문서", 문서들, ids=lambda p: p.name)
    def test_적힌_파일이_있다(self, 문서):
        없는것 = []
        for 글 in re.findall(r"`([\w./-]+\.(?:py|tsx?|mjs|ya?ml|json|css|html|sh|bat|md|js))`", 문서.read_text(encoding="utf-8")):
            있다 = any((뿌리 / 기준 / 글).exists() for 기준 in 기준들) if "/" in 글 else 글 in 저장소_파일들()
            if not 있다:
                없는것.append(글)
        assert not 없는것, f"{문서.name} 에 적힌 파일이 없다: {없는것}"

    @pytest.mark.parametrize("문서", 문서들, ids=lambda p: p.name)
    def test_적힌_폴더가_있다(self, 문서):
        없는것 = [글 for 글 in re.findall(r"`([\w.-]+(?:/[\w.-]+)*/)`", 문서.read_text(encoding="utf-8"))
                if 글 != "dist/" and not any((뿌리 / 기준 / 글).is_dir() for 기준 in 기준들)]
        assert not 없는것, f"{문서.name} 에 적힌 폴더가 없다: {없는것}"


def test_시작_명령이_어디서나_같다():
    """한 곳에만 고치면 다른 곳에 배포했을 때 접속 주소를 잘못 읽거나(--proxy-headers) 큰 메시지를 받는다."""
    render = re.search(r"startCommand: (.+)", (뿌리 / "render.yaml").read_text(encoding="utf-8"))[1].strip()
    procfile = (뿌리 / "backend" / "Procfile").read_text(encoding="utf-8").strip().removeprefix("web: ")
    railway = json.loads((뿌리 / "backend" / "railway.json").read_text(encoding="utf-8"))["deploy"]["startCommand"]
    배포문서 = (뿌리 / "docs" / "deploy.md").read_text(encoding="utf-8")
    assert render == procfile == railway
    assert render in 배포문서
