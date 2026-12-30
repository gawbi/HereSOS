#!/bin/bash
# 고친 뒤 한 번에 돌리는 점검. 실행: NODE_PATH=<playwright-core가 있는 node_modules> tools/check.sh <캡처를 둘 폴더>
cd "$(dirname "$0")/.." || exit 1
O=${1:?캡처를 둘 폴더}; mkdir -p "$O"
echo "신고 흐름:      $(python3 test_sos.py 2>&1 | tail -1)"
echo "층 읽기:        $(.venv/bin/python test_signs.py 2>&1 | tail -1)"
echo "예시 사진:      $(.venv/bin/python eval_signs.py samples 2>&1 | tail -1)"
.venv/bin/python tools/vary.py "$O/vary" && echo "바꾼 사진:      $(.venv/bin/python eval_signs.py "$O/vary" 2>&1 | tail -1)"
.venv/bin/python tools/draw.py "$O/drawn" && echo "그린 표지판:    $(.venv/bin/python eval_signs.py "$O/drawn" 2>&1 | tail -1)"
echo "두 화면 걷기:   $(tools/srv.sh node tools/walk.js "$O" 2>&1 | tail -1)"
echo "취소·의심 사진: $(tools/srv.sh node tools/more.js 2>&1 | tail -3 | tr "\n" " ")"
echo "깨진 요청:      $(tools/srv.sh node tools/fuzz.js 2>&1 | tail -1)"
echo "휴대폰 실수:"; tools/srv.sh node tools/edge.js "$PWD/samples" "$O/edge.png" 2>&1 | sed 's/^/  /'
echo "휴대폰 알림 소리(스피커로는 안 남, 4초쯤 울리고 8초쯤 쉬어야 한다):"; tools/srv.sh node tools/snd.js 2>&1 | sed 's/^/  /'
