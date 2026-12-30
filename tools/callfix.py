"""통화 중에 신고를 종료해도 AI가 다시 켜지는지 가짜 에이전트로 본다. Agora는 부르지 않는다.
  (set -a; . ./.env; set +a; .venv/bin/python -W ignore tools/callfix.py)"""
import asyncio, sys
sys.path.insert(0, ".")
import server as S

class Fake:
    greeting = "인사"
    def __init__(self): self.log = []; self.n = 0
    async def start(self, **kw): self.n += 1; self.log.append(("start", self.greeting)); return {"agent_id": f"a{self.n}"}
    async def stop(self, agent_id): self.log.append(("stop", agent_id))
    def has_sessions(self): return False
    async def say(self, t): self.log.append(("say", t))

async def noop(*a, **k): await asyncio.sleep(3600)
async def main():
    f = Fake(); S.voice_agent = f; S.get_voice_agent = lambda: f; S.talk_watch = noop; S.HANDOFF_S = 0.2
    start = {"channel_name": "c", "agent_uid": 1}
    # 1) 통화 중에 신고 종료 → AI가 평소 인사로 다시 켜진다
    S.voice = {"first_id": "a0", "agent_id": "a0", "start": start}
    S.desk.report("도와줘"); S.desk.operator(True); S.call = object()
    await S.stop_voice(); assert S.voice["agent_id"] is None
    S.desk.close(); await S.end_call("신고 종료")
    assert S.voice["agent_id"] == "a1" and f.log[-1] == ("start", "인사"), f.log
    # 2) 신고가 진행 중일 때 통화만 끊음 → "제가 계속 함께" 인사
    S.desk.report("도와줘"); S.desk.operator(True); S.call = object(); await S.stop_voice()
    await S.end_call("상담원이 끊음")
    assert S.voice["agent_id"] == "a2" and "계속 함께" in f.log[-1][1], f.log
    # 3) 연결을 기다리는 사이에 통화가 끝나면 AI를 끄지 않는다
    class Req:
        async def json(self): return {}
    f.has_sessions = lambda: True
    S.desk.report("도와줘"); n = len(f.log)
    t = asyncio.create_task(S.operator_join.__wrapped__(Req()))
    await asyncio.sleep(0.05); S.desk.close(); await S.end_call("신고 종료")
    try: await t; raise SystemExit("통화가 이어졌다")
    except ValueError as e: print("3)", e)
    assert S.voice["agent_id"] == "a2" and not [x for x in f.log[n:] if x[0] in ("stop", "start")], f.log[n:]
    print("OK", f.log)
asyncio.run(main())


async def photo_switch():
    """사진이 차례를 기다리는 사이에 신고가 바뀌면, 앞 신고 때 찍은 사진을 새 신고에 붙이지 않는다."""
    import pathlib, time
    jpeg = pathlib.Path("samples/B2_1.jpg").read_bytes()
    class Req:
        async def stream(self): yield jpeg
    real = S.signs.read
    S.signs.read = lambda j: (time.sleep(0.8), real(j))[1]
    S.desk.close(); S.desk.report("도와줘")
    first = asyncio.create_task(S.receive_photo.__wrapped__(Req()))
    await asyncio.sleep(0.3)
    second = asyncio.create_task(S.receive_photo.__wrapped__(Req()))  # 첫 사진을 읽는 동안 줄을 선다
    await asyncio.sleep(0.2)
    S.desk.close(); S.desk.report("새 신고")
    await first
    try: await second; raise SystemExit("앞 신고의 사진이 새 신고에 붙었다")
    except ValueError as e: print("사진:", e)
    assert S.desk.case["location"]["floor"] is None and not S.desk.case.get("photo"), S.desk.case
    S.desk.close(); S.signs.read = real
    print("OK 사진")
asyncio.run(photo_switch())
