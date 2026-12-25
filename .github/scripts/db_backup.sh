#!/usr/bin/env bash
# DB 를 통째로 받아 gzip → gpg(AES256)로 암호화해 둔다 — .github/workflows/backup.yml 이 부른다.
#
#   DATABASE_URL       postgres:// · postgresql:// · postgresql+psycopg2:// 모두 받는다(앱의 설정 그대로)
#   BACKUP_PASSPHRASE  백업 파일을 여는 암호
#   $1                 쓸 파일(기본 db.sql.gz.gpg)
#
# 서버 판을 먼저 묻고, 그 판의 pg_dump 로 받는다(pg_client.sh).
# 다 받은 뒤에는 실제로 풀어 끝까지 읽히는지 본다 — 안 열리는 백업은 없는 것보다 나쁘다(있는 줄 안다).
set -euo pipefail
: "${DATABASE_URL:?DATABASE_URL 이 없어요}" "${BACKUP_PASSPHRASE:?BACKUP_PASSPHRASE 가 없어요}"
out="${1:-db.sql.gz.gpg}"

# shellcheck source=pg_client.sh
source "$(dirname "$0")/pg_client.sh"

url=$(pg_url "$DATABASE_URL")
if [ -n "${GITHUB_ACTIONS:-}" ]; then echo "::add-mask::$url"; fi

major=$(pg_major "$url") || { echo "서버 판을 못 읽었어요" >&2; exit 1; }
pg_client "$major"

pass() { printf '%s' "$BACKUP_PASSPHRASE"; }
"$PG_BIN/pg_dump" --no-owner --no-privileges "$url" \
  | gzip -9 \
  | gpg --batch --yes --quiet --pinentry-mode loopback --passphrase-file <(pass) \
        --symmetric --cipher-algo AES256 -o "$out"

tail_lines=$(gpg --batch --quiet --pinentry-mode loopback --passphrase-file <(pass) -d "$out" | gunzip | tail -n 5)
if ! grep -q "PostgreSQL database dump complete" <<< "$tail_lines"; then
  echo "백업 파일이 끝까지 안 읽혀요" >&2
  exit 1
fi
echo "백업 $(du -h "$out" | cut -f1) — PostgreSQL $major"
