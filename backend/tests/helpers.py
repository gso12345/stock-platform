"""시험끼리 같이 쓰는 작은 도구 — 여러 파일로 나눈 꾸러미(폴더)를 한 덩어리로 다루기, 화면 쪽 글 읽기.

큰 파일은 주제별 조각으로 나눠 폴더에 담아 둔다(routes/stocks · routes/community …). 시험이 거기서 하는 일은 둘이다.

  원문(길)   그 꾸러미의 모든 .py 를 이어 붙인 글. "여기서 ThreadPoolExecutor 를 만들지 않는다" 같은 것을 볼 때 쓴다.
            inspect.getsource(꾸러미) 는 __init__.py 만 준다 — 그대로 두면 시험은 계속 통과하면서 정작 아무것도
            안 지키게 된다. 조각이 늘어도 저절로 딸려 들어온다.

  한몸(길)   꾸러미를 한 모듈처럼. 이름을 찾을 때는 조각들을 훑고, 바꿔 끼울 때(monkeypatch.setattr)는 그 이름을 가진
            조각 **모두**에 끼운다. 조각 하나에만 끼우면, 그 이름을 들여다 쓰는 다른 조각은 진짜를 계속 부른다.

  화면글(길…) 화면(frontend/src)의 파일이나 폴더를 이어 붙인 글. 서버와 화면이 서로 맞는지 볼 때 쓴다.
"""
import importlib
import pathlib
import pkgutil

_앱 = pathlib.Path(__file__).resolve().parents[1]


def 원문(길: str) -> str:
    """'app.api.routes.stocks' 처럼 점으로 적은 꾸러미(또는 파일 하나)의 글 전부."""
    자리 = _앱.joinpath(*길.split("."))
    조각들 = sorted(자리.rglob("*.py")) if 자리.is_dir() else [자리.with_suffix(".py")]
    assert 조각들, f"파일을 못 찾았다: {자리}"
    return "\n".join(p.read_text(encoding="utf-8") for p in 조각들)


def 화면글(*길들: str) -> str:
    """화면글("hooks/portfolio", "pages/Portfolio.tsx") — 폴더면 그 안의 .ts·.tsx 모두(시험은 뺀다)."""
    뿌리 = _앱.parent / "frontend" / "src"
    글 = []
    for 길 in 길들:
        자리 = 뿌리 / 길
        조각들 = sorted(p for p in 자리.rglob("*.ts*") if "__tests__" not in p.parts) if 자리.is_dir() else [자리]
        assert 조각들, f"화면 파일을 못 찾았다: {자리}"
        글 += [p.read_text(encoding="utf-8") for p in 조각들]
    return "\n".join(글)


class 한몸:
    """나눈 꾸러미를 한 모듈처럼 읽고 바꿔 끼운다."""

    def __init__(self, 길: str):
        꾸러미 = importlib.import_module(길)
        조각들 = [importlib.import_module(f"{길}.{m.name}") for m in pkgutil.iter_modules(꾸러미.__path__)]
        self.__dict__["_조각들"] = [꾸러미, *조각들]

    def __getattr__(self, 이름):
        for 조각 in self.__dict__["_조각들"]:
            if 이름 in vars(조각):
                return vars(조각)[이름]
        raise AttributeError(f"{self.__dict__['_조각들'][0].__name__} 의 어느 조각에도 없다: {이름}")

    def __setattr__(self, 이름, 값):
        가진것 = [조각 for 조각 in self.__dict__["_조각들"] if 이름 in vars(조각)]
        for 조각 in 가진것 or self.__dict__["_조각들"][:1]:
            setattr(조각, 이름, 값)

    def __delattr__(self, 이름):
        for 조각 in self.__dict__["_조각들"]:
            vars(조각).pop(이름, None)


#: 가입 화면의 두 확인란(만 14세 이상 · 약관 동의)에 표시한 것 — 없으면 서버가 가입을 받지 않는다
가입동의 = {"over_14": True, "agree_terms": True}
