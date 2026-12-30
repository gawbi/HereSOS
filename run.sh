#!/usr/bin/env bash
# HereSOS 서버와 ngrok 터널을 켜고 관제 화면을 연다. Ctrl-C 한 번으로 전부 끈다.
#   ./run.sh               공개 URL까지 (안경의 Agora 음성이 이 서버를 부를 수 있다)
#   NO_TUNNEL=1 ./run.sh   터널 없이 이 노트북 안에서만
# Factory HUD(../run.sh)와 같은 8000번 포트, 같은 ngrok 주소를 쓴다. 둘 중 하나만 켠다.
set -eo pipefail
cd "$(dirname "$0")"
mkdir -p logs
set -a; . ./.env; set +a # MCP_TOKEN, Agora 키는 Factory HUD와 같이 쓴다

[ -x .venv/bin/python ] || { echo "처음 한 번: python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt"; exit 1; }
if ss -ltn | grep -q ':8000\b'; then echo "8000번 포트를 이미 쓰고 있습니다(Factory HUD가 켜져 있나요?)."; exit 1; fi

PIDS=()
cleanup() {
  local code=$?
  trap - EXIT INT TERM
  echo; echo "끄는 중..."
  kill "${PIDS[@]}" 2>/dev/null || true
  exit "$code"
}
trap cleanup EXIT INT TERM

wait_for() { # wait_for <이름> <pid> <준비됐는지 확인하는 명령...>
  local name=$1 pid=$2 n=0
  shift 2
  until "$@" >/dev/null 2>&1; do
    kill -0 "$pid" 2>/dev/null || { echo "$name 이(가) 뜨지 못했습니다. logs/ 를 확인하세요."; exit 1; }
    # 인터넷이 없거나 맥북에서 같은 ngrok 주소를 쓰고 있으면 ngrok은 죽지 않고 계속 다시 시도한다. 말없이 멈춰 있지 않게 한다
    [ $((n += 1)) -lt 60 ] || { echo "$name 이(가) 30초 안에 준비되지 않았습니다. logs/ 를 확인하세요."; echo "  ngrok이면: 인터넷 연결, 맥북에서 ngrok이 켜져 있는지(ERR_NGROK_334) 확인. 급하면 NO_TUNNEL=1 ./run.sh 로 이 노트북 안에서만 시연한다."; exit 1; }
    sleep 0.5
  done
}

if [ -z "${NO_TUNNEL:-}" ]; then
  echo "[1/2] ngrok 터널"
  ngrok http 8000 --log stdout >logs/ngrok.log 2>&1 &
  PIDS+=($!)
  tunnel_url() { curl -s http://127.0.0.1:4040/api/tunnels | python3 -c 'import sys, json; print(json.load(sys.stdin)["tunnels"][0]["public_url"])'; }
  wait_for "ngrok" $! tunnel_url
  PUBLIC_URL=$(tunnel_url)
  export PUBLIC_HOST=${PUBLIC_URL#https://} # 서버가 이 Host를 허용 목록에 넣는다(없으면 421)
fi

echo "[2/2] HereSOS 서버"
.venv/bin/python server.py >logs/server.log 2>&1 &
PIDS+=($!)
wait_for "HereSOS 서버" $! curl -sf -H "Authorization: Bearer $MCP_TOKEN" http://127.0.0.1:8000/status

# 토큰은 주소의 # 뒤에 실어 브라우저에만 넘긴다(# 뒤는 서버로 가지 않는다). 화면에는 찍지 않는다.
xdg-open "http://127.0.0.1:8000/119#token=$MCP_TOKEN" >/dev/null 2>&1 || true
echo
echo "켜졌습니다."
echo "  관제 화면: http://127.0.0.1:8000/119  (토큰을 물으면 .env 의 MCP_TOKEN)"
[ -n "${PUBLIC_URL:-}" ] && echo "  공개 주소: $PUBLIC_URL/mcp  (안경 앱은 Factory HUD 때와 같은 주소로 붙는다)"
echo "  도구 호출: ./call.sh report_emergency '{\"words\":\"아파\"}'"
echo "  로그:      tail -f logs/server.log"
echo "끄려면 Ctrl-C"
wait
