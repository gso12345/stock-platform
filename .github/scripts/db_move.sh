#!/usr/bin/env bash
# DB 를 새 DB 로 통째로 옮기고, 똑같이 옮겨졌는지 표마다 맞춰 본다 — .github/workflows/db-move.yml 이 부른다.
#
#   MOVE_FROM_DATABASE_URL  지금 쓰는 DB. 읽기만 한다
#   MOVE_TO_DATABASE_URL    새 DB
#   SERVER_STOPPED          true — 서버를 멈추고 진짜로 옮긴다(하나라도 다르면 실패). 아니면 연습이다
#
# 새 DB 는 비어 있거나, 새 서버를 켜 보기만 해서 회원이 하나도 없거나, 이 작업이 옮겨 둔 그대로일 때만 덮어쓴다.
# 주소 둘을 서로 바꿔 넣거나, 새 DB 로 갈아탄 뒤에 실수로 다시 눌러도 자료가 지워지지 않는다.
#
# 저장소를 볼 수 있는 사람은 이 기록도 본다 — 주소·줄 수·자료는 적지 않고, 도구가 낸 오류 글도 그대로 옮기지 않는다(자료가 섞일 수 있다).
set -euo pipefail
: "${MOVE_FROM_DATABASE_URL:?}" "${MOVE_TO_DATABASE_URL:?}"
# shellcheck source=pg_client.sh
source "$(dirname "$0")/pg_client.sh"
export LC_ALL=C.UTF-8 PGCONNECT_TIMEOUT=20 PGAPPNAME=db-move

work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
err="$work/err.txt"
say() { echo "$1"; if [ -n "${GITHUB_STEP_SUMMARY:-}" ]; then printf '%s\n\n' "$1" >> "$GITHUB_STEP_SUMMARY"; fi; }
stop() { if [ -n "${GITHUB_ACTIONS:-}" ]; then echo "::error title=옮기지 않았어요::$1"; fi; say "❌ $1"; exit 1; }

from=$(pg_url "$MOVE_FROM_DATABASE_URL"); to=$(pg_url "$MOVE_TO_DATABASE_URL")
if [ -n "${GITHUB_ACTIONS:-}" ]; then
  for url in "$from" "$to"; do
    echo "::add-mask::$url"
    rest=${url#postgresql://}; login=${rest%@*}; host=${rest##*@}
    for part in "$login" "${login%%:*}" "${login#*:}" "${host%%[:/?]*}"; do
      if [ -n "$part" ]; then echo "::add-mask::$part"; fi
    done
  done
fi

# 물음 하나의 답. 오류 글은 파일에만 남긴다
ask() { psql "$1" -X -q -tA -v ON_ERROR_STOP=1 -c "$2" 2> "$err"; }

# 왜 못 붙었나 — 아는 것만 우리 말로
why() {
  if grep -qiE 'password authentication failed|Wrong password' "$err"; then echo "비밀번호가 맞지 않아요"
  elif grep -qiE 'tenant.*not found' "$err"; then echo "주소의 사용자 이름이나 지역이 맞지 않아요"
  elif grep -qiE 'could not translate host name' "$err"; then echo "주소가 틀렸어요"
  elif grep -qiE 'Network is unreachable|timeout expired|timed out' "$err"; then echo "닿지 않아요 — 'Session pooler' 주소인지 봐 주세요"
  else echo "붙지 못했어요"; fi
}

# 표·번호표·칸·색인·묶음을 한 줄씩. 줄의 차례와 상관없이 안에 든 것이 같으면 같은 값이 나온다
fingerprint() {
  psql "$1" -X -q -tA -v ON_ERROR_STOP=1 2> "$err" <<'SQL' | sort > "$2"
BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;
SET LOCAL statement_timeout = 0;
SET LOCAL timezone = 'UTC';
SET LOCAL datestyle = 'ISO, YMD';
SET LOCAL intervalstyle = 'postgres';
SET LOCAL extra_float_digits = 1;
SET LOCAL bytea_output = 'hex';
SELECT format($$SELECT '표 ' || %L, count(*), coalesce(sum(('x' || substr(md5(t::text), 1, 16))::bit(64)::bigint), 0) FROM public.%I t$$,
              relname, relname)
  FROM pg_class WHERE relnamespace = 'public'::regnamespace AND relkind = 'r' ORDER BY relname \gexec
SELECT format($$SELECT '번호표 ' || %L, last_value, is_called FROM public.%I$$, relname, relname)
  FROM pg_class WHERE relnamespace = 'public'::regnamespace AND relkind = 'S' ORDER BY relname \gexec
SELECT '칸 ' || c.relname || '.' || a.attname, format_type(a.atttypid, a.atttypmod), a.attnotnull, a.atthasdef
  FROM pg_attribute a JOIN pg_class c ON c.oid = a.attrelid
 WHERE c.relnamespace = 'public'::regnamespace AND c.relkind = 'r' AND a.attnum > 0 AND NOT a.attisdropped;
SELECT '색인 ' || c.relname, i.indisvalid, i.indisunique
  FROM pg_index i JOIN pg_class c ON c.oid = i.indexrelid WHERE c.relnamespace = 'public'::regnamespace;
SELECT '묶음 ' || c.relname || ' ' || k.conname, k.contype
  FROM pg_constraint k JOIN pg_class c ON c.oid = k.conrelid
 WHERE k.connamespace = 'public'::regnamespace AND k.contype IN ('p', 'u', 'f', 'c');
COMMIT;
SQL
}
stamp() { sha256sum "$1" | cut -d' ' -f1; }
# 두 파일에서 다른 것의 이름만
differ() { comm -3 "$1" "$2" | tr -d '\t' | cut -d'|' -f1 | sort -u; }

# ── 1. 붙어 본다 ──────────────────────────────────────────────
if [ "$from" = "$to" ]; then stop "주소 둘이 같아요. MOVE_TO_DATABASE_URL 에는 새 DB 의 주소를 넣어 주세요"; fi
case "$from $to" in *:6543*) stop "Supabase 의 'Session pooler' 주소를 넣어 주세요 — 6543 으로는 옮길 수 없어요" ;; esac
from_major=$(pg_major "$from" 2> "$err") || stop "옛 DB(MOVE_FROM_DATABASE_URL): $(why)"
to_major=$(pg_major "$to" 2> "$err") || stop "새 DB(MOVE_TO_DATABASE_URL): $(why)"
if [ "$to_major" -lt "$from_major" ]; then stop "새 DB(PostgreSQL $to_major)가 옛 DB(PostgreSQL $from_major)보다 옛 판이에요. 새 프로젝트를 새 판으로 만들어 주세요"; fi
say "옛 DB PostgreSQL $from_major → 새 DB PostgreSQL $to_major"
pg_client "$to_major"

# ── 2. 옮겨도 되나 ────────────────────────────────────────────
if [ "$(ask "$from" 'SELECT EXISTS (SELECT 1 FROM public.users)' || true)" != t ]; then stop "옛 DB 에 회원이 없어요. 주소 둘을 서로 바꿔 넣지 않았는지 봐 주세요"; fi

fingerprint "$from" "$work/from_before" || stop "옛 DB 를 읽다가 멈췄어요. 잠시 뒤 다시 돌려 주세요"
only_booted=""
if [ "$(ask "$to" "SELECT count(*) FROM pg_class WHERE relnamespace = 'public'::regnamespace AND relkind = 'r'")" != 0 ]; then
  mark=$(ask "$to" "SELECT stamp FROM db_move.done" || true)
  fingerprint "$to" "$work/to_old" || stop "새 DB 를 읽다가 멈췄어요. 잠시 뒤 다시 돌려 주세요"
  # 새 서버를 이 DB 로 한 번 켜 봤으면 표만 있고 회원은 없다. 회원 표가 아예 없는 DB 는 다른 데 쓰는 것이다 — 건드리지 않는다
  if [ "$(ask "$to" 'SELECT NOT EXISTS (SELECT 1 FROM public.users)' || true)" = t ]; then only_booted=1
  elif [ -z "$mark" ] || { [ "$mark" != moving ] && [ "$mark" != "$(stamp "$work/to_old")" ]; }; then
    stop "새 DB 가 비어 있지 않아요 — 이미 쓰고 있는 DB 일 수 있어 덮어쓰지 않았어요. 새 프로젝트를 만들어 그 주소를 넣어 주세요"
  fi
fi

# ── 3. 옮긴다 ─────────────────────────────────────────────────
ask "$to" "CREATE SCHEMA IF NOT EXISTS db_move;
  CREATE TABLE IF NOT EXISTS db_move.done (one boolean PRIMARY KEY DEFAULT true CHECK (one), stamp text NOT NULL, at timestamptz NOT NULL DEFAULT now());
  INSERT INTO db_move.done (stamp) VALUES ('moving') ON CONFLICT (one) DO UPDATE SET stamp = 'moving', at = now()" || stop "새 DB 에 쓸 수 없어요. 주소의 사용자가 postgres 인지 봐 주세요"
# 켜 보기만 한 서버가 만든 표는 먼저 치운다 — 옛 DB 에 없는 표나 칸이 섞여 있으면 똑같아지지 않는다
if [ -n "$only_booted" ]; then
  ask "$to" "SELECT format('DROP TABLE IF EXISTS public.%I CASCADE;', relname) FROM pg_class WHERE relnamespace = 'public'::regnamespace AND relkind = 'r'" > "$work/drop.sql"
  psql "$to" -X -q -v ON_ERROR_STOP=1 --single-transaction -f "$work/drop.sql" > /dev/null 2> "$err" || stop "새 DB 의 빈 표를 치우지 못했어요. 새 서버가 이 DB 에 붙어 있으면 멈춘 뒤 다시 돌려 주세요"
fi
# 색인이 쓰는 확장(글 찾기의 pg_trgm)은 표와 함께 옮겨지지 않는다 — 옛 DB 와 같은 자리에 먼저 켠다
ask "$from" "SELECT format('CREATE EXTENSION IF NOT EXISTS %I WITH SCHEMA %I;', e.extname, n.nspname) FROM pg_extension e JOIN pg_namespace n ON n.oid = e.extnamespace
             WHERE n.nspname = 'public' OR e.extname = 'pg_trgm'" > "$work/ext.sql"
psql "$to" -X -q -v ON_ERROR_STOP=1 -f "$work/ext.sql" > /dev/null 2> "$err" || stop "새 DB 에 확장을 켜지 못했어요"

"$PG_BIN/pg_dump" -Fc --schema=public --no-owner --no-privileges --no-publications --no-subscriptions --no-security-labels \
  -f "$work/db.dump" "$from" 2> "$err" || stop "옛 DB 를 받다가 멈췄어요. 잠시 뒤 다시 돌려 주세요"
# public 이라는 자리는 새 DB 에 이미 있다 — 그 안에 든 것만 옮긴다
"$PG_BIN/pg_restore" -l "$work/db.dump" | grep -vE '^[0-9]+; [0-9]+ [0-9]+ (SCHEMA - public|COMMENT - SCHEMA public|EXTENSION) ' > "$work/list"
if ! "$PG_BIN/pg_restore" --no-owner --no-privileges --clean --if-exists --single-transaction --exit-on-error \
     -L "$work/list" -d "$to" "$work/db.dump" 2> "$err"; then
  # 어느 표에서 멈췄나 — 이름만 골라 적는다
  where=$(grep -E '^Command was: |error: COPY failed for table ' "$err" | grep -oE 'public\.[A-Za-z0-9_]+|table "[A-Za-z0-9_]+"' | head -1 || true)
  stop "새 DB 에 담다가 멈췄어요${where:+ ($where)}. 새 DB 는 담기 전 그대로예요"
fi
ask "$to" "SELECT format('ANALYZE public.%I;', relname) FROM pg_class WHERE relnamespace = 'public'::regnamespace AND relkind = 'r'" > "$work/analyze.sql"
psql "$to" -X -q -f "$work/analyze.sql" > /dev/null 2> "$err" || true        # 빨리 찾기 위한 셈일 뿐이다 — 못 해도 저절로 다시 한다

# ── 4. 맞춰 본다 ──────────────────────────────────────────────
fingerprint "$to" "$work/to" || stop "새 DB 를 읽다가 멈췄어요. 다시 돌려 주세요"
ask "$to" "UPDATE db_move.done SET stamp = '$(stamp "$work/to")', at = now()" || stop "새 DB 에 표시를 남기지 못했어요. 다시 돌려 주세요"
fingerprint "$from" "$work/from_after" || stop "옛 DB 를 읽다가 멈췄어요. 다시 돌려 주세요"

differ "$work/from_before" "$work/from_after" > "$work/changed"        # 옮기는 동안 옛 DB 에서 바뀐 것
differ "$work/from_after" "$work/to" > "$work/different"               # 새 DB 가 옛 DB 와 다른 것
tables=$(grep -c '^표 ' "$work/to" || true)
if [ ! -s "$work/different" ]; then
  if [ "${SERVER_STOPPED:-}" = true ]; then
    say "✅ 표 ${tables}개가 모두 같아요. 이제 Render 의 DATABASE_URL 을 새 주소로 바꾸고 서버를 켜 주세요."
  else
    say "✅ 연습이 잘 됐어요 — 표 ${tables}개가 모두 같아요. 서버를 멈춘 뒤 '서버를 멈췄어요' 를 켜고 한 번 더 돌려 주세요."
  fi
  exit 0
fi

broken=$(comm -23 "$work/different" "$work/changed")
if [ -n "$broken" ]; then
  stop "새 DB 가 옛 DB 와 달라요. 아직 갈아타지 마세요. 새 서버가 이 DB 에 벌써 붙어 있으면 멈춘 뒤 다시 돌려 주세요 — 다른 것: $(paste -sd, <<< "$broken" | sed 's/,/, /g')"
fi
names=$(paste -sd, "$work/different" | sed 's/,/, /g')
if [ "${SERVER_STOPPED:-}" = true ]; then
  stop "옮기는 동안 옛 DB 에 쓴 것이 있어요. 서버가 정말 멈췄는지 보고 다시 돌려 주세요 — 바뀐 것: $names"
fi
say "✅ 연습이 잘 됐어요 — 표 ${tables}개를 옮겼어요. 서버가 켜져 있어서 그사이 바뀐 것만 달라요: $names"
say "서버를 멈춘 뒤 '서버를 멈췄어요' 를 켜고 한 번 더 돌리면 그것까지 똑같아져요."
