// 휴대폰 화면의 소리를 스피커 없이 받아, 0.1초마다의 크기로 울림/쉼 길이를 잰다
const {chromium, devices} = require('playwright-core');
const U = 'http://127.0.0.1:8011', T = process.env.MCP_TOKEN, sleep = ms => new Promise(r => setTimeout(r, ms));
const post = (p, b) => fetch(U + p, {method: 'POST', headers: {Authorization: 'Bearer ' + T, 'Content-Type': 'application/json'}, body: JSON.stringify(b || {})});
(async () => {
  const br = await chromium.launch({executablePath: '/usr/bin/google-chrome', headless: true, args: ['--autoplay-policy=no-user-gesture-required', '--mute-audio']});
  const ctx = await br.newContext({...devices['iPhone 13']}); const p = await ctx.newPage(); const errs = []; p.on('pageerror', e => errs.push(e.message));
  await p.addInitScript(() => {
    window.__env = []; const orig = AudioNode.prototype.connect;
    AudioNode.prototype.connect = function (dst, ...a) {
      if (dst instanceof AudioDestinationNode && !dst.context.__tap) {
        const c = dst.context, sp = c.createScriptProcessor(4096, 1, 1); c.__tap = sp; let acc = 0, n = 0, t0 = performance.now();
        sp.onaudioprocess = e => { const d = e.inputBuffer.getChannelData(0); let pk = 0; for (const v of d) pk = Math.max(pk, Math.abs(v)); window.__env.push([Math.round(performance.now() - t0), +pk.toFixed(3)]); };
        orig.call(sp, dst); 
      }
      if (dst instanceof AudioDestinationNode) orig.call(this, dst.context.__tap);
      return orig.call(this, dst, ...a);
    };
  });
  await post('/close'); await p.goto(U + '/phone#k=' + T); await sleep(800); await p.tap('h1'); 
  await p.tap('#help'); await sleep(27000);
  const t1 = await p.evaluate(() => window.__env.length ? window.__env[window.__env.length - 1][0] : 0);
  await p.tap('#cancel'); await sleep(5000);
  const env = await p.evaluate(() => window.__env);
  // 울림 구간 찾기
  const on = env.map(([t, pk]) => [t, pk > 0.02]); const segs = []; let s = null, last = 0;
  for (const [t, o] of on) { if (o) { if (s === null) s = t; last = t; } else if (s !== null && t - last > 600) { segs.push([s, last]); s = null; } }
  if (s !== null) segs.push([s, last]);
  console.log('울린 구간(초):', segs.map(([a, b]) => `${(a / 1000).toFixed(1)}~${(b / 1000).toFixed(1)}`).join(', '));
  console.log('가장 큰 값:', Math.max(...env.map(e => e[1])), '| 괜찮아요 누른 때:', (t1 / 1000).toFixed(1), '| 그 뒤 마지막 소리:', (Math.max(0, ...env.filter(e => e[1] > 0.02).map(e => e[0])) / 1000).toFixed(1));
  console.log('알림 문구:', await p.textContent('#snd'), '| 오류:', JSON.stringify(errs));
  await post('/close'); await br.close();
})();
