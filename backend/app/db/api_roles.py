"""표는 이 서버만 쓴다.

우리는 DB 에 직접 붙고 Supabase 의 Data API 를 쓰지 않는다. 그래서 그 API 의 역할(anon · authenticated)에는 표 권한을 두지
않는다. 서버가 뜬 뒤 한 번 보고(main._뒤늦은_손질), 거둘 것이 없으면(대개 그렇다) 묻기만 하고 끝난다."""
from sqlalchemy import text
from sqlalchemy.engine import Engine

# 표·번호표에 권한이 있거나, 앞으로 만들 것에 저절로 받게 돼 있는 역할
_가진역할 = text("""
    SELECT DISTINCT r.rolname FROM pg_roles r JOIN (
        SELECT (aclexplode(relacl)).grantee FROM pg_class
         WHERE relnamespace = 'public'::regnamespace AND relkind IN ('r', 'p', 'v', 'm', 'S')
        UNION
        SELECT (aclexplode(defaclacl)).grantee FROM pg_default_acl
         WHERE defaclnamespace = 'public'::regnamespace AND defaclobjtype IN ('r', 'S')
           AND defaclrole = (SELECT oid FROM pg_roles WHERE rolname = current_user)
    ) a ON a.grantee = r.oid
    WHERE r.rolname IN ('anon', 'authenticated') ORDER BY 1
""")


def 권한_거두기(engine: Engine) -> list[str]:
    """이미 있는 표와 앞으로 만들 표에서 모두 거둔다. 거둔 역할들을 돌려준다."""
    if engine.dialect.name != "postgresql":
        return []
    with engine.begin() as conn:
        역할들 = [r for (r,) in conn.execute(_가진역할)]
        if 역할들:
            누구 = ", ".join(역할들)
            for 것 in ("TABLES", "SEQUENCES"):
                conn.execute(text(f"REVOKE ALL ON ALL {것} IN SCHEMA public FROM {누구}"))
                conn.execute(text(f"ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON {것} FROM {누구}"))
    return 역할들
