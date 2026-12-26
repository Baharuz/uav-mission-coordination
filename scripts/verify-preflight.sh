#!/usr/bin/env bash
# Disposable PostgreSQL cluster for end-to-end activation and authorization checks.
set -euo pipefail
cd "$(dirname "$0")/.."
pgbin=${PG_BIN:-$(pg_config --bindir)}
# Refuse to contact a service already bound by another local project.
python3 - <<'PYPORTS'
import socket
with socket.socket() as gateway, socket.socket() as mission:
    gateway.bind(('0.0.0.0', 36100))
    mission.bind(('127.0.0.1', 36101))
PYPORTS
temp=$(mktemp -d /tmp/atlas-preflight.XXXXXX)
"$pgbin/initdb" -D "$temp/data" -A trust --locale=C.UTF-8 -U postgres >"$temp/initdb.log"
"$pgbin/pg_ctl" -D "$temp/data" -o "-k $temp -c listen_addresses='' -p 56419" -l "$temp/pg.log" -w start
cleanup() {
  if [[ -n "${g:-}" ]]; then kill "$g" "$m" 2>/dev/null || true; fi
  "$pgbin/pg_ctl" -D "$temp/data" -m fast -w stop >/dev/null
  rm -rf "$temp"
}
trap cleanup EXIT
db=("$pgbin/psql" -h "$temp" -p 56419 -U postgres -v ON_ERROR_STOP=1 -q -d postgres)
"${db[@]}" -c 'CREATE ROLE uav_app LOGIN; CREATE ROLE uav_viewer LOGIN;'
for file in 001_schema 002_logic 003_seed 004_permissions 007_mission_status_history; do "${db[@]}" -f "database/$file.sql"; done
"${db[@]}" <<'SQL'
INSERT INTO missions(name, created_by) VALUES ('Mixed fleet', 1), ('Manisa fallback', 1), ('Offline fallback', 1);
INSERT INTO waypoints (mission_id, sequence_no, latitude, longitude, target_altitude_m)
VALUES (2, 2, 42, 28, 10), (2, 1, 39.15, 27.15, 120), (4, 1, 41.12, 29.99, 80);
INSERT INTO mission_assignments (mission_id, drone_id, operator_id)
VALUES (2, 2, 2), (2, 3, 2), (4, 3, 2);
SQL
export DATABASE_URL="postgresql://uav_app@localhost/postgres?host=$temp&port=56419" MISSION_PORT=36101 PORT=36100
export API_GATEWAY_URL=http://127.0.0.1:36100 MISSION_SERVICE_URL=http://127.0.0.1:36101
export VIEWER_API_KEY=preflight-smoke-read OPERATOR_API_KEY=preflight-smoke-write ADMIN_API_KEY=preflight-smoke-admin
node -r "$PWD/scripts/fixtures/preflight-weather.cjs" services/mission-service/server.js > "$temp/mission.log" 2>&1 &
m=$!
node -r "$PWD/scripts/fixtures/preflight-weather.cjs" services/api-gateway/server.js > "$temp/gateway.log" 2>&1 &
g=$!
for i in $(seq 1 25); do if curl -fsS -o /dev/null http://127.0.0.1:36100/api/health 2>/dev/null; then break; fi; sleep .2; done
cat > "$temp/verify.py" <<'PY'
import urllib.request as req,json,urllib.error,subprocess,sys
def check(path,code,key='read',body=None,port=36100):
 url=f'http://127.0.0.1:{port}'+('/api' if port==36100 else '')+path
 request=req.Request(url,method='GET' if body is None else 'PATCH',data=None if body is None else json.dumps(body).encode(),headers={'Content-Type':'application/json','x-api-key':'preflight-smoke-'+key,'x-role':'admin'})
 try: response=req.urlopen(request,timeout=9)
 except urllib.error.HTTPError as e: response=e
 data=json.load(response)
 print(request.method,path,key,response.status,data.get('decision',data.get('status',data.get('error'))))
 assert response.status==code,(code,response.status,data)
 return data
def sql(query):
 return subprocess.check_output(sys.argv[1:]+['-Atc',query],text=True).strip()
health=check('/system/status',200)
assert health['summary']['total']==7
assert next(c for c in health['components'] if c['id']=='open-meteo')['status']=='online'
assert next(f for f in health['flows'] if f['id']=='mission-preflight')['status']=='online'
card=check('/weather',200)
assert card['location']=='Manisa' and card['windSpeedKmh']==12
assert [level['windSpeedKmh'] for level in card['flightOutlook']]==[12,30,42]
assert [level['quadcopter']['decision'] for level in card['flightOutlook']]==['go','caution','no_go']
assert [level['fixedWing']['decision'] for level in card['flightOutlook']]==['go','go','caution']
d=check('/missions/2/preflight',200)
drones_before=d['vehicles']
print('point',d['point'],'decisions',[(v['serialNumber'],v['decision']) for v in d['vehicles']])
assert d['point']['latitude']==39.15 and d['weather']['windHeightM']==120 and d['weather']['windSpeedKmh']==42
assert {v['serialNumber']:v['decision'] for v in d['vehicles']}=={'UAV-002':'no_go','UAV-003':'caution'}
d=check('/missions/3/preflight',200)
assert d['point']['source']=='manisa' and d['vehicles']==[]
assert check('/missions/4/preflight',200)['weatherStatus']=='weather_unavailable'
check('/missions/99/preflight',404)
check('/missions/0/preflight',400)
patch={'status':'active','overrideWeather':True,'role':'admin'}
check('/missions/2/status',403,'read',patch)
check('/missions/2/status',403,'read',patch,36101)
check('/missions/2/status',400,'write',{'status':'active','overrideWeather':'true'})
assert sql('select count(*) from alerts where mission_id=2')=='0'
denied=check('/missions/2/status',409,'write',{'status':'active'})
assert denied['preflight']['decision']=='no_go'
assert sorted(denied['preflight']['vehicles'],key=lambda d:d['droneId'])==sorted(drones_before,key=lambda d:d['droneId'])
assert sql('select status from missions where id=2')=='planned'
assert sql('select severity,drone_id from alerts where mission_id=2')=='critical|2'
assert sql('select count(*) from mission_status_history where mission_id=2')=='1'
assert sql('select count(*) from drones where id in (2,3) and status=\'idle\'')=='2'
assert check('/missions/4/status',200,'write',{'status':'active'})['preflight']['weatherStatus']=='weather_unavailable'
check('/missions/4/status',200,'write',{'status':'cancelled'})
assert check('/missions/2/status',200,'write',patch)['weatherOverridden']
assert sql('select count(*) from drones where id in (2,3) and status=\'active\'')=='2'
assert sql('select count(*) from mission_status_history where mission_id=2')=='2'
print(sql('select severity, drone_id, mission_id, message from alerts where mission_id=2 order by id'))
assert sql('select count(*) from alerts where mission_id=2 and severity=\'warning\' and drone_id=2')=='1'
check('/missions/2/status',409,'admin',patch)
print('PASS: gateway, PostgreSQL, read-only check, blocked activation, offline fallback, authorized override and history')
PY
python3 "$temp/verify.py" "${db[@]}" || { tail -7 "$temp/mission.log"; tail -7 "$temp/gateway.log"; exit 1; }
