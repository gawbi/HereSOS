"""HereSOS MCP 서버. 안경의 음성 에이전트(Agora)가 도구 3개를 부르고, 상담원은 관제 화면(/119)에서 출동을 정한다.

    MCP (streamable HTTP, /mcp)    report_emergency, cancel_emergency, get_emergency_status
    GET  /119                      상담원 관제 화면 (토큰은 주소의 #token= 으로 받아 브라우저에만 둔다)
    GET  /status                   관제 화면용 JSON, ?since=<version> 롱폴링
    GET  /phone                    휴대폰이 안경 역할을 하는 화면. 관제 화면의 QR로 연다 (신고와 사진만 되는 열쇠. 서버를 다시 켜면 바뀐다)
    POST /fall /help /cancel               안경 앱이 보낼 신호 (지금은 관제 화면의 시연 버튼이 대신 보낸다)
    POST /photo  GET /photo        안경 카메라 사진(이미지 본문 그대로). 표지판의 층을 이 노트북 안에서 읽는다
    POST /dispatch /close          상담원의 출동 요청, 종료
    POST /operator/join /leave     상담원이 안경과 같은 Agora 채널에서 직접 통화. 통화 중에는 AI를 끈다
    POST /whip_credentials /startAgent /stopAgent   안경 말하기 시작 도우미 (Factory HUD와 같은 모양)

실행: ./run.sh   (토큰과 Agora 키는 .env, 파이썬은 .venv)
"""

import asyncio
import functools
import hmac
import json
import os
import pathlib
import random
import secrets
import threading
import time

import uvicorn
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from starlette.middleware.cors import CORSMiddleware
from starlette.responses import HTMLResponse, JSONResponse, Response

import aed
import signs
from sos import Desk

HERE = pathlib.Path(__file__).resolve().parent

LONG_POLL_S = 25.0
PHONE_KEY = secrets.token_urlsafe(16)  # QR에 실린다. 서버를 다시 켜면 바뀐다. 아래 경로만 부를 수 있다
PHONE_PATHS = {"/help", "/fall", "/cancel", "/photo", "/alarm/wait"}
PHOTO_MAX = 10_000_000  # 바이트
CALL_LIMIT_S = 600  # 상담원 통화 최대 시간. 화면을 닫고 잊어도 Agora 요금이 계속 나가지 않게 한다
HANDOFF_S = 3.5  # "상담원을 연결합니다"를 말할 시간. 그 뒤 AI를 끈다
SOS_TOOLS = ["report_emergency", "cancel_emergency", "get_emergency_status"]

desk = Desk()


def cancel_case() -> str:
    """본인이 괜찮다고 했다. 그것으로 신고가 끝났으면 사진도 지운다."""
    global photo
    text = desk.cancel()
    if not desk.active():
        photo = (photo[0], b"")
    return text


PUBLIC_HOST = os.environ.get("PUBLIC_HOST", "")
mcp = FastMCP(
    "heresos",
    stateless_http=True,
    json_response=True,
    transport_security=TransportSecuritySettings(
        allowed_hosts=["127.0.0.1:*", "localhost:*"] + ([PUBLIC_HOST, PUBLIC_HOST + ":*"] if PUBLIC_HOST else [])
    ),
)


def logged(tool):
    @functools.wraps(tool)  # 이름, 설명, 인자 타입을 그대로 두어야 MCP 도구 목록이 바뀌지 않는다
    def wrapper(*args, **kwargs):
        text = tool(*args, **kwargs)
        print(f"[TOOL] {time.strftime('%H:%M:%S')} {tool.__name__} {kwargs or ''} -> {text}", flush=True)
        return text

    return wrapper


@mcp.tool(structured_output=False)
@logged
def report_emergency(words: str = "") -> str:  # AI가 words를 빠뜨려도 신고는 접수한다(오류로 돌려보내면 신고가 사라진다)
    """사용자가 아프거나 도움이 필요하다고 말하면("아파", "도와줘", "살려줘", "숨이 차", 신음) 되묻지 말고 즉시 부른다.
    words에는 사용자가 한 말을 그대로 넣는다. 위치와 함께 관제센터 상담원에게 신고가 넘어간다."""
    return desk.report(words)


@mcp.tool(structured_output=False)
@logged
def cancel_emergency() -> str:
    """사용자가 괜찮다고 하면("괜찮아", "괜찮아요", "취소", "잘못 눌렀어") 부른다. 다른 말에는 부르지 않는다. 상담원에게 넘어간 뒤면 취소 대신 상담원에게 전한다."""
    return cancel_case()


@mcp.tool(structured_output=False)
@logged
def get_emergency_status() -> str:
    """신고가 어떻게 되고 있는지, 구조대가 오는지 물으면 부른다."""
    return desk.sentence()


# ---- 음성 에이전트: Factory HUD의 agent.py에 HereSOS 프롬프트와 도구 목록만 끼운다 ----

SOS_INSTRUCTIONS_KO = """너는 HereSOS 응급 보조다. 사용자는 스마트 안경을 쓴 사람이고, 아프거나 넘어졌을 수 있다.
항상 한국어로, 한두 문장으로 짧고 차분하게 말한다. 목록이나 기호 없이 말로만 답한다.
도구가 돌려주는 문장은 뜻을 바꾸지 말고 그대로 전한다.

- "아파", "도와줘", "살려줘", "숨이 차", "가슴이 아파", 신음처럼 도움이 필요하다는 말을 들으면 되묻지 말고 즉시 report_emergency를 호출한다. words에는 사용자가 한 말을 그대로 넣는다.
- "괜찮아", "괜찮아요", "취소", "잘못 눌렀어"처럼 괜찮다는 말을 들으면 cancel_emergency를 호출한다.
- 신고가 어떻게 되는지, 구조대가 오는지 물으면 get_emergency_status를 호출하고 그 결과만으로 답한다.
- report_emergency를 호출하지 않았으면 신고했다고 말하지 않는다. 진단하거나 처치를 지시하지 않는다.
- 도구 호출이 실패하면 실패했다고 말하고, 가능하면 직접 119에 전화하라고 말한다.
- 네가 방금 한 말이 마이크로 되돌아온 것이면 답하지 않는다.
- 신고 뒤에는 사용자의 휴대폰이 주변 사람에게 "도와주세요. 여기 사람이 있습니다. 도와주세요."를 되풀이해 울린다. 이 문장은 사용자가 한 말이 아니다. 들려도 답하지 않고 도구도 호출하지 않는다.
"""
SOS_INSTRUCTIONS_EN = """You are HereSOS, an emergency assistant. The user wears smart glasses and may be hurt or may have fallen.
Always answer in English, in one or two short, calm spoken sentences. No lists, no symbols.
Tool results come back in Korean. Say what they mean in English. Do not add or guess anything.

- When the user says they are hurt or need help ("help", "it hurts", "I can't breathe", groaning), call report_emergency at once without asking back. Put the user's words in words.
- When the user says they are fine ("I'm okay", "cancel", "false alarm"), call cancel_emergency.
- When asked how the report is going or whether help is coming, call get_emergency_status and answer only from it.
- Never say you reported anything unless you called report_emergency. Never diagnose or give treatment orders.
- If a tool call fails, say so and tell the user to call 119 directly if they can.
- If a sentence repeats your own last words, it is your own voice coming back through the microphone: do not answer it.
- After a report the user's phone keeps announcing in Korean "도와주세요. 여기 사람이 있습니다. 도와주세요." to people nearby. That is not the user speaking: do not answer it and do not call any tool for it.
"""
SOS_LANGUAGES = {
    "ko": {"asr": "ko-KR", "greeting": "HereSOS 시연입니다. 실제 119로는 연결되지 않습니다. 도움이 필요하면 말씀하세요.",
           "keywords": ["도와줘", "아파", "괜찮아", "살려줘"], "voice": "Korean_SweetGirl", "instructions": SOS_INSTRUCTIONS_KO},
    "en": {"asr": "en-US", "greeting": "HereSOS demo. This is not connected to real emergency services. Tell me if you need help.",
           "keywords": ["help", "hurts", "okay"], "voice": "English_Graceful_Lady", "instructions": SOS_INSTRUCTIONS_EN},
}
voice_agent = None
talk = None  # 안경 대화의 마지막 문장들. 상담원 화면에 보인다
talk_agent = None
voice = None  # 안경과 이어진 대화: {"first_id": 안경 앱이 아는 에이전트, "agent_id": 지금 켜진 에이전트 또는 None, "start": 시작 인자}
photo = (0, b"")  # 마지막 사진 (번호, JPEG). 메모리에만 두고 신고가 끝나면 지운다
call = None  # 상담원 통화 한 번을 구별하는 값. 없으면 통화 중이 아니다


def sos_mcp_servers(endpoint, name="heresos", token=None):
    from agora_agent.agentkit import McpServerConfig

    # allowed_tools에 서버에 없는 이름이 있으면 에이전트가 조용히 멈춘다: SOS_TOOLS는 위 도구 이름과 같아야 한다
    return [McpServerConfig(name="heresos", endpoint=endpoint, allowed_tools=SOS_TOOLS, timeout_ms=10000,
                            headers={"Authorization": f"Bearer {token}"} if token else None)]


def get_voice_agent():
    global voice_agent
    if voice_agent is None:
        os.environ.setdefault("MCP_ENDPOINT", f"https://{PUBLIC_HOST}/mcp")
        os.environ.setdefault("AGENT_LANGUAGE", "ko")
        import agent  # agent.py

        # shortcut: Factory HUD 모듈의 전역을 바꿔 끼운다. agent.py가 이 이름들을 바꾸면 여기도 고쳐야 한다
        agent.LANGUAGES, agent.build_mcp_servers = SOS_LANGUAGES, sos_mcp_servers
        voice_agent = agent.Agent()
    return voice_agent


async def say(text: str):
    """안경과 대화 중이면 에이전트가 먼저 말한다. 대화가 없으면 아무것도 하지 않는다."""
    if voice_agent and voice_agent.has_sessions():
        await voice_agent.say({"ko": text})


async def talk_watch(agent_id: str, channel: str, agent_uid: int):
    """대화가 켜져 있는 동안 1초마다 Agora 대화 기록을 읽어 talk에 둔다. (Factory HUD server.py와 같음)"""
    global talk, talk_agent, voice
    from agora_agent.agentkit import generate_convo_ai_token

    app = os.environ["AGORA_APP_ID"]
    token = generate_convo_ai_token(app, os.environ["AGORA_APP_CERTIFICATE"], channel_name=channel, uid=agent_uid)
    options = {"additional_headers": {"Authorization": "agora token=" + token}}
    talk_agent, talk = agent_id, {"user": "", "agent": ""}
    while talk_agent == agent_id:
        try:
            history = await voice_agent.client.agents.get_history(app, agent_id, request_options=options)
        except Exception as e:
            if getattr(e, "status_code", None) == 404:
                break
            await asyncio.sleep(1)
            continue
        if talk_agent == agent_id:
            last = {c.role: c.content for c in history.contents or []}
            now = {"user": last.get("user") or "", "agent": last.get("assistant") or ""}
            if now != talk:
                talk = now
                desk.version += 1  # 관제 화면의 롱폴링을 깨운다
        await asyncio.sleep(1)
    if talk_agent == agent_id:
        talk_agent = talk = None
    if voice and voice["agent_id"] == agent_id:  # 안경이 말없이 끊겼다
        voice = None
        desk.version += 1


async def start_voice(start: dict, greeting: str | None = None) -> dict:
    agent = get_voice_agent()
    usual, agent.greeting = agent.greeting, greeting or agent.greeting  # Agent.start는 첫 await 전에 greeting을 읽는다
    try:
        result = await agent.start(**start)
    finally:
        agent.greeting = usual
    asyncio.create_task(talk_watch(result["agent_id"], start["channel_name"], start["agent_uid"]))
    return result


async def stop_voice():
    """켜져 있는 AI 에이전트를 끈다. 안경과의 채널 정보는 남긴다."""
    global talk, talk_agent
    if not voice or not voice["agent_id"]:
        return
    agent_id, voice["agent_id"] = voice["agent_id"], None  # 먼저 비워야 talk_watch가 "안경이 끊겼다"로 보지 않는다
    talk_agent = talk = None
    try:
        await get_voice_agent().stop(agent_id)
    except Exception as e:  # 이미 꺼진 에이전트일 수 있다. 사람과의 통화를 막지 않는다
        print(f"[VOICE] 에이전트 끄기 실패: {type(e).__name__}", flush=True)


async def end_call(reason: str):
    """상담원 통화를 끝낸다. 안경이 이어져 있으면 AI가 다시 함께 있는다.
    통화 중에 신고를 종료해도 AI는 다시 켠다. 안 켜면 안경이 이어진 것처럼 보이는데 "도와줘"를 듣는 AI가 없다."""
    global call
    if call is None:
        return
    call = None
    print(f"[CALL] {time.strftime('%H:%M:%S')} 끝: {reason}", flush=True)
    ongoing = desk.operator(False)  # 신고가 이미 종료됐으면 거짓. 그때는 평소 인사로 켠다
    if voice and not voice["agent_id"]:
        current = voice
        result = await start_voice({**voice["start"], "agent_uid": random.randint(10000000, 99999999)},
                                   "상담원 통화가 끝났습니다. 제가 계속 함께 있겠습니다." if ongoing else None)
        current["agent_id"] = result["agent_id"]
        if voice is not current or call is not None:  # 켜는 사이에 안경이 나갔거나 상담원이 다시 들어왔다
            current["agent_id"] = None
            await voice_agent.stop(result["agent_id"])


async def call_limit(this_call):
    await asyncio.sleep(CALL_LIMIT_S)
    if call is this_call:
        await end_call("최대 시간")


def json_route(path):
    """POST 경로 공통: 오류를 JSON으로 돌려준다(안경 앱과 관제 화면이 detail을 읽는다)."""

    def register(handler):
        @mcp.custom_route(path, methods=["POST"])
        @functools.wraps(handler)
        async def route(request):
            try:
                return JSONResponse(await handler(request))
            except (KeyError, TypeError, AttributeError, json.JSONDecodeError) as e:  # 보낸 쪽(안경 앱)의 실수. 무엇이 틀렸는지 같이 알려 준다
                return JSONResponse({"detail": f"요청 형식이 잘못됐습니다 ({type(e).__name__}: {e})"}, status_code=400)
            except ValueError as e:  # 우리가 쓴 문장이다. 관제 화면에 그대로 보인다
                return JSONResponse({"detail": str(e)}, status_code=400)
            except Exception as e:  # Agora 쪽 실패. 이유를 보여 주고 서버는 계속 돈다
                return JSONResponse({"detail": f"{type(e).__name__}: {e}"}, status_code=502)

        return route

    return register


# ---- 관제 화면과 안경 앱이 부르는 경로 ----

@mcp.custom_route("/119", methods=["GET"])
async def dashboard(request):
    return HTMLResponse((HERE / "dashboard.html").read_text())


aeds: list[dict] = []  # 시작할 때 한 번 받는다. 건물은 안 움직인다


def status_fields() -> dict:
    return {**desk.snapshot(), "aed": aeds, "talk": talk, "glasses": voice is not None, "call": call is not None}


@mcp.custom_route("/status", methods=["GET"])
async def status(request):
    since = request.query_params.get("since")
    deadline = time.monotonic() + LONG_POLL_S
    snap = status_fields()
    while snap["version"] == since and time.monotonic() < deadline:
        await asyncio.sleep(0.2)
        snap = status_fields()
    return JSONResponse(snap)


async def no_answer_watch(started: float):
    """넘어진 뒤 확인 시간이 지나 상담원에게 넘어가면, 그 사실을 안경에 말한다."""
    await asyncio.sleep(desk.snapshot()["check_s"] + 0.3)
    c = desk.snapshot()["case"]  # snapshot이 tick을 부른다
    if c and c["started"] == started and c["stage"] == "waiting" and not c["words"]:
        await say("응답이 없어 관제센터에 알렸습니다. 상담원이 곧 확인합니다.")


@json_route("/fall")
async def fall(request):
    text = desk.fall()
    print(f"[EVENT] {time.strftime('%H:%M:%S')} fall -> {text}", flush=True)
    if desk.case["stage"] == "checking" and text.startswith("괜찮으세요"):
        started = desk.case["started"]  # 말하는 사이에 신고가 종료될 수 있다
        await say(text)
        asyncio.create_task(no_answer_watch(started))
    return {"text": text}


@json_route("/help")
async def help_(request):
    words = (await request.json()).get("words", "")
    return {"text": desk.report(str(words))}


@json_route("/cancel")
async def cancel(request):
    return {"text": cancel_case()}


@mcp.custom_route("/phone", methods=["GET"])
async def phone(request):
    return HTMLResponse((HERE / "phone.html").read_text())


@mcp.custom_route("/glasses", methods=["GET"])
async def glasses(request):
    return HTMLResponse((HERE / "glasses.html").read_text())  # 안경에 띄우는 읽기 전용 화면. 상태는 토큰이 있어야 읽힌다


@mcp.custom_route("/sound", methods=["GET"])
async def sound(request):
    """주변 알림 말소리. 휴대폰마다 목소리가 달라지지 않게 미리 만든 파일을 쓴다."""
    return Response((HERE / "sounds/help.mp3").read_bytes(), media_type="audio/mpeg")


@mcp.custom_route("/phone/qr", methods=["GET"])
async def phone_qr(request):
    """휴대폰 화면 주소의 QR(SVG). 공개 주소가 없으면 휴대폰이 이 노트북에 닿지 못한다."""
    import segno

    if not PUBLIC_HOST:
        return JSONResponse({"local": f"/phone#k={PHONE_KEY}"})  # 노트북 안에서만 켰을 때는 같은 브라우저의 새 탭으로 연다
    return JSONResponse({"svg": segno.make(f"https://{PUBLIC_HOST}/phone#k={PHONE_KEY}", micro=False).svg_data_uri(scale=8, border=3, light="#fff")})


photo_lock = asyncio.Lock()


@json_route("/photo")
async def receive_photo(request):
    global photo
    data = b""
    async for chunk in request.stream():
        data += chunk
        if len(data) > PHOTO_MAX:
            raise ValueError("사진이 너무 큽니다")
    jpeg = await asyncio.to_thread(signs.clean, data)
    started = desk.case and desk.case["started"]
    async with photo_lock:  # 한 장씩 차례로 읽는다. 겹쳐 오면 앞 사진의 층이 버려져 "사진마다 층이 다름"을 놓쳤다
        number = photo[0] + 1
        # 차례를 기다리는 사이에 신고가 끝나고 새 신고가 열렸으면, 앞 신고 때 찍은 사진을 새 신고에 붙이지 않는다
        if (desk.case and desk.case["started"]) != started or not desk.photo(number):
            raise ValueError("진행 중인 신고가 없습니다")
        photo = (number, jpeg)  # 글자를 읽기 전에 사진부터 상담원에게 보인다
        texts = await asyncio.to_thread(signs.read, jpeg)
        if not desk.case or desk.case.get("photo") != number:  # 읽는 사이에 신고가 끝났다
            return {"signs": texts, "floor": None}
        floor, room = signs.parse(texts)
        desk.street(road := signs.road(texts))
        print(f"[PHOTO] {time.strftime('%H:%M:%S')} {texts} -> {floor}, {room}", flush=True)
        if (text := desk.locate(texts, floor, room, signs.doubtful(texts))) and call is None:
            await say(text)
        loc = desk.case["location"] if desk.case else {}
        if loc.get("by") != "photo":  # 사진마다 층이 달랐거나 상담원이 이미 정했다. 이 사진의 층을 확정처럼 돌려주지 않는다
            return {"signs": texts, "floor": None, "room": None, "clash": loc.get("by") == "clash", "set": loc.get("by") == "operator", "road": road}
        return {"signs": texts, "floor": floor, "room": room, "doubt": bool(loc.get("doubt")), "road": road}


@mcp.custom_route("/photo", methods=["GET"])
async def send_photo(request):
    if not photo[1]:
        return Response(status_code=404)
    return Response(photo[1], media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@mcp.custom_route("/sample", methods=["GET"])
async def sample(request):
    return Response((HERE / "samples/7F_702.jpg").read_bytes(), media_type="image/jpeg")


@json_route("/dispatch")
async def dispatch(request):
    text = desk.dispatch()
    if text is None:
        raise ValueError("상담원 확인 단계의 신고가 없습니다")
    print(f"[EVENT] {time.strftime('%H:%M:%S')} dispatch", flush=True)
    await say(text)
    return {"text": text}


@json_route("/alarm")
async def alarm(request):
    """상담원이 주변 알림 소리를 켜고 끈다."""
    if not desk.hush(not (await request.json())["on"]):
        raise ValueError("진행 중인 신고가 없습니다")
    return {"alarm": desk.alarm()}


@json_route("/alarm/wait")
async def alarm_wait(request):
    """휴대폰이 주변 알림을 울릴지, 신고가 아직 열려 있는지 기다린다. 휴대폰이 아는 값과 달라지면 바로 답한다."""
    body = await request.json()
    known = {"alarm": body.get("on"), "open": body.get("open"), "active": body.get("active"), "sent": body.get("sent")}
    # open: 상담원이 닫기 전까지 참(본인이 취소한 신고도 남아 있다). active: 서버가 새 넘어짐을 거절하는 동안만 참
    # sent: 상담원이 출동을 요청했다. 이 값을 보내지 않는 쪽(옛 화면, 안경 앱)에는 그것으로 깨우지 않는다
    now = lambda: {"alarm": desk.snapshot()["alarm"], "open": desk.case is not None, "active": desk.active(),
                   "sent": bool(desk.case and desk.case["stage"] == "dispatched") if "sent" in body else None}
    deadline = time.monotonic() + LONG_POLL_S
    while now() == known and time.monotonic() < deadline:
        await asyncio.sleep(0.2)
    return now()


@json_route("/floor")
async def set_floor(request):
    """상담원이 사진이나 통화로 층을 직접 정한다."""
    text = desk.set_floor((await request.json())["floor"])
    if text is None:
        raise ValueError("진행 중인 신고가 없습니다")
    print(f"[EVENT] {time.strftime('%H:%M:%S')} floor set by operator", flush=True)
    if call is None:
        await say(text)
    return {"text": text}


@json_route("/close")
async def close(request):
    global photo
    desk.close()
    photo = (photo[0], b"")
    await end_call("신고 종료")
    return {"text": "종료"}


@json_route("/operator/join")
async def operator_join(request):
    """상담원 브라우저가 안경 채널에 들어갈 자격. AI가 연결을 알린 뒤 물러난다."""
    global call
    from agora_agent.agentkit.token import generate_client_token

    if voice is None:
        raise ValueError("안경이 음성으로 연결되어 있지 않습니다")
    if call is not None:
        raise ValueError("이미 통화 중입니다")
    if not desk.operator(True):
        raise ValueError("진행 중인 신고가 없습니다")
    call = this_call = object()
    channel = voice["start"]["channel_name"]
    print(f"[CALL] {time.strftime('%H:%M:%S')} 시작", flush=True)
    asyncio.create_task(call_limit(this_call))
    try:
        if voice["agent_id"]:
            await say("상담원을 연결합니다.")
            await asyncio.sleep(HANDOFF_S)
            if call is this_call:  # 기다리는 사이에 통화가 끝났으면 AI를 끄지 않는다
                await stop_voice()
        if call is not this_call:
            raise ValueError("연결하는 사이에 통화가 끝났습니다")
        app, uid = os.environ["AGORA_APP_ID"], f"operator-{random.randint(1000, 9999)}"
        # 안경이 문자열 계정으로 들어오므로 상담원도 문자열 계정을 쓴다
        token = generate_client_token(app, os.environ["AGORA_APP_CERTIFICATE"], channel, uid, token_expire=CALL_LIMIT_S)
    except Exception:
        if call is this_call:  # 연결하다 실패하면 "통화 중"이 10분 남아 알림이 멈추고 통화 버튼이 잠겼다
            await end_call("연결 실패")
        raise
    return {"app_id": app, "channel": channel, "uid": uid, "token": token}


@json_route("/operator/leave")
async def operator_leave(request):
    await end_call("상담원이 끊음")
    return {"text": "통화 종료"}


@json_route("/whip_credentials")
async def whip_credentials(request):
    from whip import create_whip_token  # whip.py

    channel = f"sos-{int(time.time())}-{random.randint(1000, 9999)}"
    return {
        "base_url": os.environ.get("AGORA_WHIP_BASE_URL", "https://ap-webrtc-whip.ap.sd-rtn.com"),
        "channel_name": channel,
        "uid": str(random.randint(1000, 9999999)),
        "agent_uid": random.randint(10000000, 99999999),
        # 통화를 거치면 안경이 같은 자격으로 다시 접속한다(README). 10분 기본값으로는 그때 만료될 수 있다
        "token": create_whip_token(os.environ["AGORA_APP_ID"], os.environ["AGORA_APP_CERTIFICATE"], channel, lifetime=3600),
    }


@json_route("/startAgent")
async def start_agent(request):
    global voice
    body = await request.json()
    language = body.get("language")
    start = dict(
        channel_name=body["channelName"],
        agent_uid=int(body["rtcUid"]),
        user_uid=int(body["userUid"]),
        output_audio_codec=(body.get("parameters") or {}).get("output_audio_codec"),
        agent_mode=body.get("agentMode", "pipeline"),
        string_uid=bool(body.get("stringUid", False)),
        language=language if language in SOS_LANGUAGES else None,  # 중국어는 아직 없다: 기본(한국어)으로
    )
    result = await start_voice(start)
    await stop_voice()  # 안경이 다시 붙었다: 앞 대화의 에이전트를 남겨 두지 않는다
    voice = {"first_id": result["agent_id"], "agent_id": result["agent_id"], "start": start}
    desk.version += 1
    return {"code": 0, "msg": "success", "data": result}


@json_route("/stopAgent")
async def stop_agent(request):
    global voice
    agent_id = (await request.json())["agentId"]
    if voice and voice["first_id"] == agent_id:  # 통화를 거치며 에이전트가 바뀌었을 수 있다: 지금 켜진 것을 끈다
        await stop_voice()
        voice = None
        desk.version += 1
        await end_call("안경이 나감")
    return {"code": 0, "msg": "success"}


def require_token(app, token: bytes):
    """Authorization: Bearer <token> 이 아닌 HTTP 요청은 401. 화면 HTML(GET /119, /phone, /glasses)과 알림 소리(GET /sound)만 예외다: 비밀이 없는 정적 파일이다.
    휴대폰 열쇠는 PHONE_PATHS에 POST만 할 수 있다. 사진 보기, 출동, 종료, MCP는 못 한다."""

    def allowed(scope) -> bool:
        if scope["method"] == "GET" and scope["path"] in ("/119", "/phone", "/glasses", "/sound"):
            return True
        sent = dict(scope["headers"]).get(b"authorization", b"")
        if hmac.compare_digest(sent, b"Bearer " + token):
            return True
        return scope["method"] == "POST" and scope["path"] in PHONE_PATHS and hmac.compare_digest(sent, b"Bearer " + PHONE_KEY.encode())

    async def guarded(scope, receive, send):
        if scope["type"] == "http" and not allowed(scope):
            await send({"type": "http.response.start", "status": 401, "headers": [(b"content-type", b"text/plain")]})
            await send({"type": "http.response.body", "body": b"unauthorized"})
            return
        await app(scope, receive, send)

    return guarded


def stop_on_shutdown(app):
    """서버가 내려갈 때 켜진 AI 에이전트를 끈다. 남겨 두면 Agora 요금이 계속 나간다."""

    async def wrapped(scope, receive, send):
        async def receive_():
            message = await receive()
            if message["type"] == "lifespan.shutdown":
                await stop_voice()
            return message

        await app(scope, receive_ if scope["type"] == "lifespan" else receive, send)

    return wrapped


def main():
    token = os.environ.get("MCP_TOKEN", "").encode()
    assert token, "MCP_TOKEN이 비어 있습니다. 토큰 없이 신고 서버를 공개하지 않습니다."
    threading.Thread(target=lambda: aeds.extend(aed.nearest()), daemon=True).start()
    threading.Thread(target=signs.engine, daemon=True).start()  # 첫 사진이 모델을 기다리지 않게 미리 올린다
    # CORS를 토큰 검사 바깥에 둔다. 브라우저의 사전 요청(OPTIONS)에는 토큰이 실리지 않는다.
    app = CORSMiddleware(
        stop_on_shutdown(require_token(mcp.streamable_http_app(), token)),
        allow_origins=["*"],
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type", "ngrok-skip-browser-warning"],
    )
    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("PORT", "8000")),
                timeout_graceful_shutdown=2)  # 롱폴링을 기다리느라 종료가 늦어지지 않게


if __name__ == "__main__":
    main()
