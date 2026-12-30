// 걷기(walk.js)가 지나가지 않는 두 길: ① 넘어짐 → 괜찮아요로 취소 → 다시 넘어짐 ② 다른 곳을 가리킬 수 있는 안내판 사진
// 실행: tools/srv.sh node tools/more.js   (끝 줄이 "더 보기: OK"여야 한다)
const {chromium, devices} = require('playwright-core'); const fs = require('fs'), path = require('path');
const U = 'http://127.0.0.1:8011', T = process.env.MCP_TOKEN, sleep = ms => new Promise(r => setTimeout(r, ms));
const post = (p, body, type) => fetch(U + p, {method: 'POST', body, headers: {Authorization: 'Bearer ' + T, 'Content-Type': type || 'application/json'}}).then(r => r.json());
const bad = [], want = (what, ok, got) => { if (!ok) bad.push(`${what}: ${got}`); };
(async () => {
  const br = await chromium.launch({executablePath: '/usr/bin/google-chrome', headless: true, args: ['--mute-audio']});
  const p = await (await br.newContext({...devices['iPhone 13']})).newPage(), d = await br.newPage({viewport: {width: 1366, height: 640}});
  for (const x of [p, d]) x.on('pageerror', e => bad.push('화면 오류: ' + e.message));
  const text = id => p.textContent(id), off = () => p.$eval('#fall', e => e.disabled);
  await post('/close'); await p.goto(U + '/phone#k=' + T); await d.goto(U + '/119#token=' + T); await sleep(800);

  await p.tap('#fall'); await sleep(600);
  want('넘어짐 뒤 안내', (await text('#out')).includes('아래 “괜찮아요”를 누르세요'), await text('#out'));
  want('넘어짐 뒤 괜찮아요에 테두리', await p.$eval('#cancel', e => e.classList.contains('next')), false);
  want('괜찮아요가 화면 안에 있음', (await p.$eval('#cancel', e => e.getBoundingClientRect().bottom)) <= 664, '화면 밖');
  await p.tap('#cancel'); await sleep(1200);
  want('취소 뒤 넘어짐 다시 켜짐', !(await off()), '꺼져 있음');
  await p.tap('#fall'); await sleep(11500);
  want('10초 뒤 상담원에게 넘어감', (await text('#out')).startsWith('대답이 없어'), await text('#out'));
  want('알림 울림', (await text('#snd')).includes('울리는 중'), await text('#snd'));
  await post('/close'); await sleep(800);
  want('종료 뒤 넘어짐 다시 켜짐', !(await off()), '꺼져 있음');

  await p.tap('#help'); await sleep(700);
  await p.setInputFiles('#photo', path.join(__dirname, 'pharmacy_1F.jpg')); await sleep(2500);
  want('휴대폰: 의심 안내', (await text('#out')).includes('다른 곳을 가리키는 안내판일 수 있어'), await text('#out'));
  const step = () => d.$eval('#steps .now', e => e.textContent), edge = () => d.$$eval('.next', e => e.map(x => x.textContent.trim()).join(','));
  want('관제: 층 확인 단계에 머묾', (await step()) === '2 층 확인', await step());
  want('관제: 출동에 테두리 없음', (await edge()) === '', await edge());
  await d.click('#bld button[data-f="1"]'); await sleep(900);
  want('관제: 층을 누르면 출동 단계', (await step()) === '3 출동 요청' && (await edge()).includes('119 출동 요청'), (await step()) + ' / ' + (await edge()));
  await d.click('#dispatch'); await sleep(900);
  want('휴대폰: 출동 요청을 알림', (await text('#out')).startsWith('상담원이 확인하고 구조대 출동을 요청했습니다'), await text('#out'));
  const now = await post('/alarm/wait', '{}');  // sent를 보내지 않는 쪽(안경 앱)은 출동만으로 깨우지 않는다
  const quick = await Promise.race([post('/alarm/wait', JSON.stringify({on: now.alarm, open: now.open, active: now.active})).then(() => true), sleep(3000).then(() => false)]);
  want('옛 방식 기다리기는 바로 돌아오지 않음', !quick && now.sent == null, JSON.stringify(now));
  await post('/close'); await sleep(900);
  want('휴대폰: 종료를 알림', (await text('#out')).startsWith('상담원이 신고를 종료했습니다'), await text('#out'));
  await br.close();
  console.log(bad.length ? '더 보기: 실패\n  ' + bad.join('\n  ') : '더 보기: OK (15가지)');
})();
