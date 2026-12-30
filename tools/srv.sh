#!/usr/bin/env bash
# 시험 서버를 8011에 켜고, 준 명령을 돌린 뒤 끈다. Agora·터널은 켜지 않는다. 토큰은 찍지 않는다.
#   tools/srv.sh node tools/walk.js /tmp/out
set -eo pipefail
cd "$(dirname "$0")/.."
set -a; . ./.env; set +a; export PORT=8011
while ss -ltn | grep -q ":8011\b"; do sleep 0.3; done  # 앞서 켠 시험 서버가 다 꺼질 때까지 기다린다
.venv/bin/python -W ignore server.py > "${SRV_LOG:-/dev/null}" 2>&1 & P=$!
trap 'kill $P 2>/dev/null; wait $P 2>/dev/null || true' EXIT
for i in $(seq 40); do curl -sf -o /dev/null -H "Authorization: Bearer $MCP_TOKEN" http://127.0.0.1:8011/status && break; sleep 0.3; done
"$@"
