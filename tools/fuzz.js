// 깨진 요청(틀린 JSON, 없는 층, 사진이 아닌 파일, 너무 큰 사진, 틀린 토큰)을 보내 서버가 4xx로 답하고 죽지 않는지 본다. 실행: tools/srv.sh node tools/fuzz.js
const U = 'http://127.0.0.1:8011', T = process.env.MCP_TOKEN;
const req = (m, p, body, type, auth) => fetch(U + p, {method: m, body, headers: {...(auth === false ? {} : {Authorization: 'Bearer ' + (auth || T)}), ...(type ? {'Content-Type': type} : {})}}).then(async r => r.status + ' ' + (await r.text()).slice(0, 70).replace(/\s+/g, ' ')).catch(e => 'ERR ' + e.message);
(async () => {
  const big = Buffer.alloc(11 * 1024 * 1024, 1), junk = Buffer.from('이건 사진이 아닙니다');
  await req('POST', '/close', '{}'); await req('POST', '/help', '{"words":"도와줘"}', 'application/json');
  const cases = [
    ['본문이 깨진 JSON', 'POST', '/help', '{"words":', 'application/json'], ['본문 없음', 'POST', '/help', undefined], ['words가 숫자', 'POST', '/help', '{"words":123}', 'application/json'], ['words가 아주 김', 'POST', '/help', JSON.stringify({words: '가'.repeat(20000)}), 'application/json'],
    ['words에 태그', 'POST', '/help', '{"words":"<img src=x onerror=alert(1)>"}', 'application/json'],
    ['층이 글자', 'POST', '/floor', '{"floor":"삼"}', 'application/json'], ['층이 0', 'POST', '/floor', '{"floor":0}', 'application/json'], ['층이 1000', 'POST', '/floor', '{"floor":1000}', 'application/json'], ['층이 소수', 'POST', '/floor', '{"floor":2.5}', 'application/json'], ['층 없음', 'POST', '/floor', '{}', 'application/json'], ['층이 배열', 'POST', '/floor', '[1]', 'application/json'],
    ['사진이 글자', 'POST', '/photo', junk, 'image/jpeg'], ['사진이 빈 것', 'POST', '/photo', Buffer.alloc(0), 'image/jpeg'], ['사진이 11MB', 'POST', '/photo', big, 'image/jpeg'],
    ['알림 on이 글자', 'POST', '/alarm', '{"on":"yes"}', 'application/json'], ['알림 본문 깨짐', 'POST', '/alarm', 'x', 'application/json'],
    ['기다리기 본문 깨짐', 'POST', '/alarm/wait', '{', 'application/json'], ['status since가 글자', 'GET', '/status?since=abc'], ['없는 주소', 'GET', '/nope'], ['GET으로 신고', 'GET', '/help'],
    ['토큰 없음', 'POST', '/dispatch', '{}', 'application/json', false], ['틀린 토큰', 'POST', '/close', '{}', 'application/json', 'wrong'],
  ];
  let bad = 0;
  for (const [name, ...a] of cases) { const r = await req(...a); if (/^(5|ERR)/.test(r)) bad++; console.log(name.padEnd(16), '→', r); }
  const s = await fetch(U + '/status', {headers: {Authorization: 'Bearer ' + T}}).then(r => r.json());
  console.log('끝난 뒤 신고:', s.case ? `${s.case.stage} 한 말="${String(s.case.words).slice(0, 40)}"(${String(s.case.words).length}자) 층=${s.case.location.floor}` : '없음');
  await req('POST', '/close', '{}');
  console.log(`깨진 요청 ${cases.length}가지: 서버 오류 ${bad}`);
})();
