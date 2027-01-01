"""비밀값과 개인정보가 저장소에 들어오지 않게 — 한 번 올린 것은 나중에 지워도 이력에 남는다.

비밀값은 배포하는 곳의 설정 화면에만 넣는다(docs/configuration.md). 여기서는 모양으로 알아볼 수 있는 것을 본다:
열쇠처럼 생긴 글, 진짜 사람의 것일 수 있는 메일, 내 컴퓨터의 폴더 길, 저장소 주인의 아이디, 진짜 서버 주소, 올리면 안 되는 파일.
"""
import os
import re
import subprocess
from functools import lru_cache
from pathlib import Path

import pytest

from app.core.config import _PLACEHOLDER, Settings

뿌리 = Path(__file__).resolve().parents[3]
안볼폴더 = {"node_modules", "dist", "build", "venv", ".venv", ".git", ".gradle", ".kotlin", "__pycache__"}
#: .gitignore 가 막는 것 — 내 컴퓨터에는 있어도 되고, 저장소에는 없어야 한다
올리면_안되는것 = re.compile(r"(^|/)(\.env(\.(?!example$)[\w.]+)?|local\.properties|.+\.(db|sqlite3?|log|jks|keystore|p12|pem|apk|aab))$")
글이_아닌것 = (".png", ".jpg", ".jpeg", ".webp", ".ico", ".jar", ".woff", ".woff2", ".ttf", ".gz", "package-lock.json")


@lru_cache
def 올린_파일들() -> tuple[str, ...]:
    """git 에 올린 파일의 길. git 이 없는 복사본이면 비어 있다"""
    try:
        r = subprocess.run(["git", "ls-files", "-z"], cwd=뿌리, capture_output=True, timeout=30)
    except OSError:
        return ()
    return tuple(f for f in r.stdout.decode("utf-8").split("\0") if f) if r.returncode == 0 else ()


@lru_cache
def 볼_글들() -> dict[str, str]:
    """길 → 글. 아직 안 올린 새 파일도 본다 — 올린 뒤에 알면 늦다"""
    모음 = {}
    for 자리, 폴더들, 파일들 in os.walk(뿌리):
        폴더들[:] = [d for d in 폴더들 if d not in 안볼폴더 and not (d.startswith(".") and d.endswith("_cache"))]
        for f in 파일들:
            길 = (Path(자리) / f).relative_to(뿌리).as_posix()
            if f.endswith(글이_아닌것) or 올리면_안되는것.search(길):
                continue
            모음[길] = (뿌리 / 길).read_text(encoding="utf-8", errors="ignore")
    return 모음


def 찾기(무늬: str, 괜찮은=lambda 글: False, 어디="") -> list[str]:
    """무늬에 맞는 곳 — '파일:줄' 만 돌려준다. 찾은 글을 그대로 적으면 시험 기록(공개)에 비밀값이 남는다"""
    곳들 = []
    for 길, 글 in 볼_글들().items():
        if 길.startswith(어디):
            곳들 += [f"{길}:{글.count(chr(10), 0, m.start()) + 1}" for m in re.finditer(무늬, 글) if not 괜찮은(m[0])]
    return 곳들


def 지어낸_메일(메일: str) -> bool:
    """누구의 것도 아닌 것이 확실한 메일인가"""
    이름, 도메인 = 메일.lower().rsplit("@", 1)
    if re.search(r"(^|\.)example\.(com|org|net)$|\.(example|test|invalid|local|localhost)$", 도메인):
        return True                                          # 본보기·시험용으로 비워 둔 도메인
    if any(칸[2:4] == "--" for 칸 in 도메인.split(".")) or "--" in 이름:
        return True                                          # 도메인도 GitHub 아이디도 이렇게는 못 만든다
    if 도메인 == "gmail.com":                                 # 지메일 이름은 (점 빼고) 여섯 글자부터, '-' 는 못 쓴다
        return "-" in 이름 or len(이름.partition("+")[0].replace(".", "")) < 6
    return False


#: 개인정보 처리방침에 적는, 자료를 맡긴 회사가 내건 연락처
회사_연락처 = {"privacy@render.com", "privacy@supabase.com", "privacy@vercel.com"}


class Test비밀값:
    @pytest.mark.parametrize("무늬", [
        r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
        r"\b(?:gh[pousr]_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{50,})",
        r"\bAIza[\w-]{35}|\bGOCSPX-[\w-]{20,}",
        r"\bAKIA[0-9A-Z]{16}\b",
        r"\bsk-[\w-]{24,}|\bsb[ps]_[a-z0-9]{40}|\bsb_secret_[\w-]{20,}",
        r"\beyJ[\w-]{10,}\.eyJ[\w-]{10,}\.[\w-]{10,}",
        r"hooks\.slack\.com/services/T\w+|discord(?:app)?\.com/api/webhooks/\d+",
    ], ids=["개인 열쇠", "GitHub", "구글", "AWS", "Supabase 등", "로그인 토큰", "웹훅"])
    def test_열쇠처럼_생긴_글이_없다(self, 무늬):
        assert not 찾기(무늬)

    def test_설정의_기본값에_비밀값이_없다(self):
        괜찮은것 = {"", "sample", _PLACEHOLDER}                 # sample 은 한국은행이 누구에게나 주는 맛보기 열쇠
        적힌것 = [이름 for 이름, 칸 in Settings.model_fields.items()
                if re.search(r"KEY|SECRET|_PW$|_ID$|USERNAME|USER_AGENT", 이름) and 칸.default not in 괜찮은것]
        assert not 적힌것

    def test_비밀값_이름에_긴_값을_적지_않는다(self):
        """FINNHUB_API_KEY = "…" 처럼. 값은 배포하는 곳의 설정 화면에 넣는다"""
        이름들 = "|".join(n for n in Settings.model_fields if re.search(r"KEY|SECRET|_PW$", n))
        assert not 찾기(rf"""\b(?:{이름들}|BACKUP_PASSPHRASE)\b["'\])]*\s*(?:[:=]\s*["']?|,\s*["'])[\w+/=-]{{16,}}""",
                      괜찮은=lambda 글: "your-secret-key" in 글 or "_PLACEHOLDER" in 글)


class Test개인정보:
    def test_진짜_사람의_것일_수_있는_메일이_없다(self):
        남은것 = 찾기(r"(?<![\w.%+/-])[A-Za-z0-9._%+-]+@(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,}\b",
                  괜찮은=lambda 글: 글.lower() in 회사_연락처 or 지어낸_메일(글))
        assert not 남은것, f"시험에는 name@example.com 을 쓴다: {남은것}"

    @pytest.mark.parametrize("이름, 도메인, 지어냈나", [
        ("a", "example.com", True), ("a", "x.example.org", True), ("a", "site.test", True), ("ab.cd", "gmail.com", True),
        ("no-reply", "gmail.com", True), ("a", "my--shop.co.kr", True), ("a--b", "users.noreply.github.com", True),
        ("abcdef", "gmail.com", False), ("abc.def+x", "gmail.com", False), ("a", "notexample.com", False),
        ("a", "corp.com", False), ("ab", "users.noreply.github.com", False),
    ])
    def test_지어낸_메일을_가린다(self, 이름, 도메인, 지어냈나):
        assert 지어낸_메일(f"{이름}@{도메인}") is 지어냈나

    def test_내_컴퓨터의_폴더_길이_없다(self):
        """폴더 길에는 컴퓨터 사용자 이름이 들어 있다"""
        assert not 찾기(r"[A-Za-z]:[\\/]+Users[\\/]+\w|(?<![\w.])/(?:Users|home)/\w+/")

    def test_코드에_저장소_주인의_아이디가_없다(self):
        """주인의 아이디가 든 주소를 코드에 적으면, 저장소를 옮긴 뒤에도 옛 주인의 파일을 받는다"""
        주인 = os.environ.get("GITHUB_REPOSITORY_OWNER", "")
        if not 주인 and 올린_파일들():
            주소 = subprocess.run(["git", "remote", "get-url", "origin"], cwd=뿌리, capture_output=True, text=True, timeout=30).stdout
            주인 = m[1] if (m := re.search(r"[/:]([\w.-]+)/[\w.-]+$", 주소.strip())) else ""
        if not 주인:
            pytest.skip("저장소 주인을 알 수 없다")
        무늬 = rf"(?i)github(?:usercontent)?\.com/{re.escape(주인)}/"
        assert not [곳 for 폴더 in ("backend/app/", "frontend/src/", "android/app/src/") for 곳 in 찾기(무늬, 어디=폴더)]

    def test_진짜_서버와_화면의_주소를_적지_않는다(self):
        """주소는 배포하는 곳의 설정에만 적는다. 코드에 기본값으로 적어 두면, 계정을 옮기거나 베껴 간 뒤에 설정을 빠뜨려도
        겉으로는 멀쩡해 보인 채 옛 서버를 두드리고 옛 사이트를 본디 주소라고 알린다. 설명서(.md)에는 적어도 된다."""
        본보기 = {"example", "app", "new", "x", "b", "이름"}
        assert not [곳 for 곳 in 찾기(r"(?<![\w.-])[\w-]+\.(?:onrender\.com|vercel\.app)\b", 괜찮은=lambda 글: 글.split(".")[0] in 본보기)
                    if ".md:" not in 곳]


def test_올리면_안_되는_파일이_없다():
    if not 올린_파일들():
        pytest.skip("git 이 없는 복사본")
    assert not [f for f in 올린_파일들() if 올리면_안되는것.search(f)]
    assert not [f for f in 올린_파일들() if 안볼폴더 & set(f.split("/")[:-1])]
