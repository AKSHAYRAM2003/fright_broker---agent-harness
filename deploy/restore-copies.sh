#!/bin/sh
# Brings all data back from the copies in the other place, onto a server that has none. Run it from the project folder:
#   sh deploy/restore-copies.sh
# It never writes over data that is there. If it stops half way, the app will not start until it is run again and finishes.
# deploy/.env needs the COPIES_ settings and the same DATA_KEY as before.
set -eu
compose() { docker compose -f deploy/compose.yml --env-file deploy/.env --profile offsite "$@"; }
restore() { compose run --rm --no-deps -T --entrypoint sh copies -c 'litestream restore -o "/app/data/$1" "s3://$COPIES_BUCKET/happyfreight/$1?endpoint=$COPIES_ENDPOINT&region=$COPIES_REGION&forcePathStyle=true"' restore "$1" </dev/null; }
api() { compose run --rm --no-deps -T api "$@" </dev/null; }

compose stop api copies
# The mark is made before anything is brought, and taken away only at the end. While it is there the app refuses to start,
# and a second run knows that what is on the server came from the first, so it may clear it and begin again.
if ! api python -c "
import glob, os, sys
data = '/app/data'
mark = data + '/restore.unfinished'
ours = os.path.exists(mark) and open(mark).read() == 'copies'
if not ours and (os.path.exists(mark) or os.path.exists(data + '/accounts.db') or glob.glob(data + '/brokers/*.db')):
    sys.exit(1)
os.makedirs(data + '/brokers', exist_ok=True)
open(mark, 'w').write('copies')
for f in glob.glob(data + '/accounts.db*') + glob.glob(data + '/brokers/*'):
    os.remove(f)
"; then
  echo "There is data on this server already, so nothing was restored. To go back to an older backup see docs/RUNBOOK.md." >&2
  exit 1
fi
trap 'test $? -eq 0 || echo "The restore did not finish. The app will not start on half of it. Run this again." >&2' EXIT
restore accounts.db
# On its own line, so that a failure here stops the script. Inside `for` it would be taken as "there are no brokers".
ids=$(api python -c "import sqlite3; print(*(r[0] for r in sqlite3.connect('/app/data/accounts.db').execute('SELECT id FROM brokers')))")
for id in $ids; do
  restore "brokers/$id.db"
done
api python -c "
import glob, os, sqlite3
for f in ['/app/data/accounts.db', *glob.glob('/app/data/brokers/*.db')]:
    assert sqlite3.connect(f).execute('PRAGMA integrity_check').fetchone()[0] == 'ok', f + ' is damaged'
db = sqlite3.connect('/app/data/accounts.db')
with db:
    for t in ('sessions', 'links', 'invites'): db.execute('DELETE FROM ' + t)
os.remove('/app/data/restore.unfinished')
print('Everything is back and undamaged. Everybody has to sign in again.')"
echo "Now start: docker compose -f deploy/compose.yml --env-file deploy/.env --profile offsite up -d"
