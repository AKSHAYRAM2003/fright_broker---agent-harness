#!/bin/sh
# Brings all data back from the copies in the other place, onto a server that has none. Run it from the project folder:
#   sh deploy/restore-copies.sh
# It never writes over data that is there. deploy/.env needs the COPIES_ settings and the same DATA_KEY as before.
set -eu
compose() { docker compose -f deploy/compose.yml --env-file deploy/.env --profile offsite "$@"; }
restore() { compose run --rm --no-deps -T --entrypoint sh copies -c 'litestream restore -o "/app/data/$1" "s3://$COPIES_BUCKET/happyfreight/$1?endpoint=$COPIES_ENDPOINT&region=$COPIES_REGION&forcePathStyle=true"' restore "$1" </dev/null; }
api() { compose run --rm --no-deps -T api "$@" </dev/null; }

compose stop api copies
if ! api python -c "import os, sys; sys.exit(os.path.exists('/app/data/accounts.db'))"; then
  echo "There is data on this server already, so nothing was restored. To go back to an older backup see docs/RUNBOOK.md." >&2
  exit 1
fi
restore accounts.db
api mkdir -p /app/data/brokers
for id in $(api python -c "import sqlite3; print(*(r[0] for r in sqlite3.connect('/app/data/accounts.db').execute('SELECT id FROM brokers')))"); do
  restore "brokers/$id.db"
done
api python -c "
import glob, sqlite3
for f in ['/app/data/accounts.db', *glob.glob('/app/data/brokers/*.db')]:
    assert sqlite3.connect(f).execute('PRAGMA integrity_check').fetchone()[0] == 'ok', f + ' is damaged'
db = sqlite3.connect('/app/data/accounts.db')
with db:
    for t in ('sessions', 'links', 'invites'): db.execute('DELETE FROM ' + t)
print('Everything is back and undamaged. Everybody has to sign in again.')"
echo "Now start: docker compose -f deploy/compose.yml --env-file deploy/.env --profile offsite up -d"
