// 처음 쓰는 사람처럼 휴대폰 화면과 상담원 화면을 차례로 눌러 보고, 단계마다 화면에 뭐라고 나오는지 적는다.
//   NODE_PATH=<playwright-core가 있는 node_modules> tools/srv.sh node tools/walk.js <캡처를 둘 폴더>
const {chromium} = require('playwright-core');
const U = 'http://127.0.0.1:8011', T = process.env.MCP_TOKEN, dir = process.argv[2] || '.';
const sleep = ms => new Promise(r => setTimeout(r, ms));
(async () => {
  const br = await chromium.launch({executablePath: '/usr/bin/google-chrome', headless: true});
  const errs = [], watch = (pg, name) => { pg.on('pageerror', e => errs.push(name + ': ' + e.message)); pg.on('console', m => m.type() === 'error' && errs.push(name + ' console: ' + m.text())); };
  await fetch(U + '/close', {method: 'POST', headers: {Authorization: 'Bearer ' + T}});
  const d = await br.newPage({viewport: {width: 1280, height: 900}}); watch(d, '상담원');
  const p = await br.newPage({viewport: {width: 390, height: 844}}); watch(p, '휴대폰');
  await d.goto(U + '/119#token=' + T); await p.goto(U + '/phone#k=' + T); await sleep(900);
  let n = 0;
  const see = async what => {
    n++;
    console.log(`${n}. ${what}\n   상담원 테두리 버튼: ${await d.$$eval('.next', e => e.map(x => x.textContent).join(','))}\n   상담원 [${await d.$eval('#steps .now', e => e.textContent).catch(() => '?')}] ${await d.textContent('#todo')}\n   상담원 배지: ${await d.textContent('#badge')} | 위치: ${await d.textContent('#where')} | 오류: ${await d.textContent('#err') || '-'}\n   휴대폰: ${(await p.textContent('#out')).trim()}`);
    await d.screenshot({path: `${dir}/d${n}.png`}); await p.screenshot({path: `${dir}/p${n}.png`});
  };
  await see('처음 열었을 때');
  await p.click('#fall'); await sleep(700); await see('휴대폰: 넘어짐');
  await p.click('#cancel'); await sleep(700); await see('휴대폰: 괜찮아요 (10초 안)');
  await d.click('#close'); await p.click('#fall'); await sleep(11500); await see('휴대폰: 넘어짐 뒤 10초 동안 아무것도 안 함');
  await d.click('#close'); await sleep(700);
  await p.click('#help'); await sleep(700); await see('휴대폰: 도와주세요');
  console.log('   신고 중 휴대폰 넘어짐 버튼 꺼짐:', await p.$eval('#fall', e => e.disabled)); await see('휴대폰: 신고 중');
  await p.click('#cancel'); await sleep(700); await see('휴대폰: 상담원에게 넘어간 뒤 괜찮아요');
  console.log('   상담원 넘어짐 버튼 꺼짐:', await d.$eval('#fall', e => e.disabled));
  await p.setInputFiles('#photo', __dirname + '/../samples/7F_702.jpg'); await sleep(7000); await see('휴대폰: 표지판 찍기');
  await p.setInputFiles('#photo', __dirname + '/../samples/3F_315.jpg'); await sleep(5000); await see('휴대폰: 다른 층(3층) 표지판을 또 찍음');
  await d.click('#bld button[data-f="7"]'); await sleep(700); await see('상담원: 건물 그림에서 7층을 누름');
  await p.setInputFiles('#photo', __dirname + '/../samples/3F_315.jpg'); await sleep(5000); await see('휴대폰: 상담원이 정한 뒤 3층 사진');
  await d.click('#dispatch'); await sleep(700); await see('상담원: 119 출동 요청');
  await p.click('#cancel'); await sleep(700); await see('휴대폰: 출동 뒤 괜찮아요');
  await d.click('#close'); await sleep(700); await see('상담원: 종료');
  console.log('오류:', JSON.stringify(errs));
  await br.close();
})();
