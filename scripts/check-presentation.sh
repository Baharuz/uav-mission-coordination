#!/usr/bin/env bash
# Presentation smoke test. No mission changes, message publication or flight commands.
set -euo pipefail
cd "$(dirname "$0")/.."
runtime="${RUNTIME_DIR:-$PWD/../runtime}"
if [[ -x "$runtime/node/bin/node" ]]; then export PATH="$runtime/node/bin:$PATH"; fi
if [[ -x "$runtime/pg/usr/lib/postgresql/16/bin/psql" ]]; then
  export PATH="$runtime/pg/usr/lib/postgresql/16/bin:$PATH"
  export LD_LIBRARY_PATH="$runtime/pg/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
fi
port=5173
if [[ -s .px4-run/stack/atlas-port ]]; then
  port="$(cat .px4-run/stack/atlas-port)"
fi
[[ "$port" =~ ^[0-9]{1,5}$ ]] || { echo 'ATLAS portu geçersiz.' >&2; exit 1; }
export FRONTEND_URL="http://localhost:$port"

# Pass credentials only through the environment, not through command-line arguments.
node --env-file=services/api-gateway/.env - <<'NODE'
const {execFileSync} = require('node:child_process');
const env = {...process.env, FLEET_API_KEY: process.env.VIEWER_API_KEY};
const check = (args) => execFileSync('python3', args, {env, stdio:'inherit', timeout:90000});
check(['scripts/verify-demo-health.py']);
check(['services/fleet-soap/client.py', 'call']);
check(['services/fleet-soap/client.py', 'call', '--invalid']);
check(['scripts/verify-architecture.py', '--presentation']);
NODE

node --env-file=services/mission-service/.env - <<'NODE'
const {execFileSync} = require('node:child_process');
const db = new URL(process.env.DATABASE_URL);
if (!['localhost', '127.0.0.1', '[::1]'].includes(db.hostname)) {
  throw Error('Sunum şeması denetimi yalnızca yerel PostgreSQL içindir.');
}
const env = {...process.env, PGHOST:db.hostname, PGPORT:db.port || '5432',
  PGDATABASE:decodeURIComponent(db.pathname.slice(1)), PGUSER:decodeURIComponent(db.username),
  PGPASSWORD:decodeURIComponent(db.password), PGCONNECT_TIMEOUT:'5'};
const psql = (...args) => execFileSync('psql', ['-X','-v','ON_ERROR_STOP=1',...args],
  {env, stdio:'inherit', timeout:20000});
psql('-f','database/006_design_checks.sql');
NODE
echo "ATLAS sunum kontrolü geçti: $FRONTEND_URL"
