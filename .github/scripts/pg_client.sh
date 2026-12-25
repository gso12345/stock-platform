# DB 도구(pg_dump · pg_restore · psql)를 다루는 공통 부분 — db_backup.sh 와 db_move.sh 가 불러 쓴다(source).

# 앱의 주소(postgres:// · postgresql+psycopg2:// …)를 도구가 아는 꼴로. Supabase 의 6543(Transaction pooler)으로는 통째로
# 받을 수 없어, 같은 곳의 5432(Session pooler)로 붙는다
pg_url() {
  printf '%s' "$1" | tr -d '[:space:]' \
    | sed -E 's#^postgres(ql)?(\+[A-Za-z0-9]+)?://#postgresql://#; s#(\.pooler\.supabase\.com):6543#\1:5432#'
}

# 서버의 큰 판 번호(15 · 17 …). 못 읽으면 1 을 돌려준다
pg_major() {
  local major
  major=$(psql "$1" -tAc 'SHOW server_version_num' | tr -d '[:space:]' | cut -c1-2)
  case "$major" in ''|*[!0-9]*) return 1 ;; esac
  printf '%s' "$major"
}

# 그 판의 도구를 PG_BIN 에 둔다. 없으면 깐다 — pg_dump 는 서버보다 옛 판이면 받기를 거절한다
pg_client() {
  PG_BIN="/usr/lib/postgresql/$1/bin"
  if [ ! -x "$PG_BIN/pg_dump" ]; then
    echo "PostgreSQL $1 의 도구를 깝니다"
    sudo apt-get update -qq
    sudo apt-get install -y -qq postgresql-common > /dev/null
    sudo /usr/share/postgresql-common/pgdg/apt.postgresql.org.sh -y > /dev/null
    sudo apt-get install -y -qq "postgresql-client-$1" > /dev/null
  fi
}
