"""HereSOS 신고 한 건의 흐름. 네트워크도 Agora도 없이 돌고, 시계를 바꿔 끼울 수 있어 테스트가 쉽다.

    넘어짐(/fall) ─ 10초 확인 ─ 응답 없음 ─┐
                   └ "괜찮아" → 취소       ├─▶ 상담원 확인(waiting) ─ 상담원 "출동 요청" ─▶ 출동(dispatched)
    "아파, 도와줘"(report_emergency) ──────┘                        └ 상담원 "종료" (오신고)

바로 119로 보내지 않고 상담원이 사진·대화를 보고 출동을 정한다. 오신고를 사람이 거른다.
"""

import os
import re
import time

CHECK_S = 10  # 넘어진 뒤 "괜찮으세요?"에 답을 기다리는 시간
ACTIVE = ("checking", "waiting", "dispatched")
# 휴대폰이 주변에 울리는 말(sounds/help.mp3). 마이크가 이것을 본인 말로 주워 올 수 있어 신고 내용에서 뺀다
ALARM_WORDS = re.compile(r"(도와\s?주세요[.!?\s]*)?여기\s?사람이\s?있습니다[.!?\s]*(도와\s?주세요[.!?]?)?")

# shortcut: 건물 이름은 시연용 고정값이다. 안경 앱이 GPS 값을 보내면 그것으로 바꾼다. 층은 사진에서 읽기 전까지 모른다(None).
LOCATION = {"building": os.environ.get("BUILDING", "샘플빌딩"), "floor": None, "floors": int(os.environ.get("FLOORS", 8)), "spot": "", "how": "건물만 앎 (시연용 값)", "by": None}  # by: 층을 누가 정했나 (photo, clash, operator)


def floor_name(floor: int) -> str:
    return f"지하 {-floor}층" if floor < 0 else f"{floor}층"



def toward(place: str) -> str:
    """"7층으로", "강의실로": 받침이 없거나 ㄹ이면 "로"."""
    last = ord(place[-1]) - 0xAC00
    return place + ("으로" if 0 <= last < 11172 and last % 28 not in (0, 8) else "로")


WORDS_MAX = 120  # 한 번에 적는 말의 길이. AI가 긴 문장을 통째로 넘겨도 관제 화면이 밀리지 않게


class Desk:
    """신고 한 건(case)을 들고 있는 관제 데스크. 문장을 돌려주는 메서드는 음성 에이전트가 그대로 읽는다."""

    def __init__(self, clock=time.time):
        self.clock = clock
        self.case = None
        self.version = 0  # 상태가 바뀔 때마다 오른다. 관제 화면이 롱폴링으로 이 값의 변화를 기다린다

    def _update(self, **fields):
        self.case = {**(self.case or {}), **fields}
        self.version += 1

    def _open(self, kind, stage, words, state):
        self.case = None
        self._update(kind=kind, stage=stage, started=self.clock(), words=words, state=state, location=LOCATION, note="", operator=False,
                     photo=0, signs=[], quiet=False)

    def where(self) -> str:
        loc = self.case["location"]
        return " ".join(filter(None, [loc["building"], loc["floor"] and floor_name(loc["floor"]), loc["spot"]]))

    def ask_floor(self) -> str:
        """층을 아직 모르면 표지판을 보여 달라고 한다. 모르는 층을 아는 것처럼 말하지 않는다."""
        loc = self.case["location"]
        if loc["by"] == "clash":  # 사진을 더 찍어도 층은 상담원이 정한다. 또 둘러보라고 하지 않는다
            return " 사진마다 층이 다르게 보여 층은 상담원이 정합니다."
        return "" if loc["floor"] else " 몸은 움직이지 마세요. 무리가 없으면 층이 적힌 표지판 쪽을 바라봐 주세요."  # 넘어진 사람에게 둘러보라고 시키지 않는다

    def alarm(self) -> bool:
        """주변 사람에게 알리는 소리를 휴대폰이 낼 때인가. 상담원에게 넘어간 뒤부터 울리고, 통화 중이거나 껐으면 쉰다."""
        c = self.case
        return bool(c) and c["stage"] in ("waiting", "dispatched") and not c["quiet"] and not c["operator"]

    def hush(self, quiet: bool) -> bool:
        """상담원이 주변 알림 소리를 끄거나 다시 켰다. 진행 중인 신고가 없으면 False."""
        if not self.active():
            return False
        self._update(quiet=quiet)
        return True

    def active(self) -> bool:
        return bool(self.case) and self.case["stage"] in ACTIVE

    def tick(self) -> bool:
        """확인 시간이 지나도 답이 없으면 상담원에게 넘긴다. 넘겼으면 True."""
        c = self.case
        if c and c["stage"] == "checking" and self.clock() - c["started"] >= CHECK_S:
            self._update(stage="waiting", state=f"넘어진 뒤 {CHECK_S}초 동안 응답 없음")
            return True
        return False

    def fall(self) -> str:
        """안경 움직임 센서가 넘어짐을 잡았다."""
        self.tick()
        if self.active():
            return "이미 신고가 진행 중입니다. 상담원이 종료한 뒤에 새로 신고할 수 있습니다."
        self._open("fall", "checking", "", "넘어짐 감지, 응답 확인 중")
        # 짧게: 이 문장을 말하는 동안에도 10초가 흐른다. 길면 대답할 시간이 남지 않는다
        return f"괜찮으세요? {CHECK_S}초 안에 대답이 없으면 관제센터에 알립니다."

    def report(self, words: str) -> str:
        """본인이 도움을 청했다("아파", "도와줘"). 확인 없이 바로 상담원에게 넘긴다."""
        self.tick()
        c = self.case
        handed = bool(c) and c["stage"] in ("waiting", "dispatched")
        if handed:
            words = ALARM_WORDS.sub("", words)
            if not words.strip():  # 알림 소리만 들렸다
                return self.sentence()
        words = words.strip()[:WORDS_MAX] or "도와줘"
        if handed:  # 이미 넘어간 신고에 말을 보탠다. 같은 말을 되풀이하면 한 번만 적고, 길어지면 처음 말과 최근 말을 남긴다
            said = c["words"].split(" / ") if c["words"] else []
            if not said or said[-1] != words:
                said.append(words)
            if len(said) > 6:
                said = [said[0], "…"] + said[-4:]
            self._update(words=" / ".join(said))
            return self.sentence()
        if c and c["stage"] == "checking":  # 넘어진 뒤 확인 중에 도와 달라고 했다: 10초를 기다리지 않는다
            self._update(stage="waiting", words=words, state="넘어진 뒤 도움을 요청함")
        else:
            self._open("pain", "waiting", words, "말로 도움을 요청함")
        return f"관제센터에 연결했습니다. 상담원이 곧 확인합니다.{self.ask_floor()}"

    def cancel(self) -> str:
        """본인이 괜찮다고 했다. 10초 확인 중일 때만 취소한다. AI가 잘못 들었을 수 있어, 상담원에게 넘어간 신고는 사람만 끝낸다."""
        self.tick()
        c = self.case
        if not self.active():
            return "진행 중인 신고가 없습니다."
        if c["stage"] == "dispatched":  # 구조대는 사람이 확인할 때까지 돌리지 않는다
            self._update(note="출동 뒤 본인이 괜찮다고 말함", quiet=True)
            return "구조대 출동이 이미 요청됐습니다. 괜찮다고 하신 것을 상담원에게 전했습니다. 구조대가 확인할 때까지 그대로 계세요."
        if c["stage"] == "waiting":
            self._update(note="본인이 괜찮다고 말함. 확인 후 종료해 주세요", quiet=True)
            return "괜찮다고 하신 것을 상담원에게 전했습니다. 상담원이 확인할 때까지 잠시 그대로 계세요."
        self._update(stage="cancelled", photo=0, note="본인이 괜찮다고 응답해 취소")
        return "괜찮으시군요. 신고를 취소했습니다. 도움이 필요하면 다시 말씀해 주세요."

    def dispatch(self) -> str | None:
        """상담원이 출동을 요청했다. 상담원 확인 단계가 아니면 None."""
        self.tick()
        if not self.case or self.case["stage"] != "waiting":
            return None
        self._update(stage="dispatched", dispatched=self.clock(), note="")  # 상담원이 판단했으니 그 전의 "괜찮다" 메모는 지운다
        # 우리가 아는 것은 상담원이 요청했다는 것까지다. 구조대가 떠났는지는 모른다
        return f"상담원이 확인하고 구조대 출동을 요청했습니다. 알린 위치는 {self.where()}입니다. 그대로 계세요.{self.ask_floor()}"

    def photo(self, number: int) -> bool:
        """안경 카메라 사진이 왔다. 진행 중인 신고가 없으면 False(평소 사진은 받지 않는다)."""
        self.tick()
        if not self.active():
            return False
        self._update(photo=number, signs=[])
        return True

    def street(self, road: str | None) -> None:
        """사진에서 읽은 도로명(길에서). 층과 따로 적어 두고 직원 화면에 보인다."""
        if road and self.active():
            self._update(location={**self.case["location"], "road": road})

    def locate(self, texts: list[str], floor: int | None, room: str | None, doubt: bool = False) -> str | None:
        """사진에서 읽은 글자와 층. 층을 알아냈으면 위치를 고치고 안경에 말할 문장을 돌려준다."""
        if not self.active():
            return None
        if floor is None:
            self._update(signs=texts)
            return None
        old = self.case["location"]
        if old["by"] in ("operator", "clash"):  # 사람이 정했거나 사람이 정해야 하는 층은 사진이 바꾸지 않는다
            self._update(signs=texts)
            return None
        if old["floor"] and floor != old["floor"]:  # 사진마다 층이 다르면 어느 쪽도 믿지 않는다. 틀린 층은 모르는 것보다 나쁘다
            how = f"사진마다 층이 다름 ({floor_name(old['floor'])}, {floor_name(floor)}). 상담원이 정해 주세요"
            self._update(signs=texts, location={**old, "floor": None, "spot": "", "how": how, "by": "clash", "doubt": False})
            return "사진마다 층이 다르게 보입니다. 상담원이 확인합니다."
        spot = f"{room}호 앞" if room else old["spot"]
        self._update(signs=texts, location={**old, "floor": floor, "spot": spot, "how": "사진 속 표지판을 읽음" + (". 다른 곳을 가리키는 안내판일 수 있음" if doubt else ""), "by": "photo", "doubt": doubt})
        return f"사진에서 {toward(self.where())} 읽었습니다. 상담원이 확인합니다."  # 사람이 보기 전에는 확정처럼 말하지 않는다

    def set_floor(self, floor: int) -> str | None:
        """상담원이 사진이나 통화로 층을 직접 정했다. 진행 중인 신고가 없으면 None."""
        if not self.active():
            return None
        if not isinstance(floor, int) or isinstance(floor, bool) or floor == 0 or not -9 <= floor <= 199:
            raise ValueError("층은 0이 아닌 정수여야 합니다")
        old = self.case["location"]
        self._update(location={**old, "floor": floor, "spot": old["spot"] if floor == old["floor"] else "", "how": "상담원이 정함", "by": "operator", "doubt": False})
        return f"상담원이 위치를 {toward(self.where())} 확인했습니다."

    def operator(self, on: bool) -> bool:
        """상담원이 안경과 직접 통화를 시작하거나 끝냈다. 진행 중인 신고가 없으면 False."""
        self.tick()
        if not self.active():
            return False
        # 확인 10초를 기다리는 중에 상담원이 말을 걸면 이미 사람이 맡은 것이다
        stage = "waiting" if on and self.case["stage"] == "checking" else self.case["stage"]
        self._update(operator=on, stage=stage)
        return True

    def close(self) -> None:
        """상담원이 신고를 끝냈다(오신고, 처리 완료)."""
        self.case = None
        self.version += 1

    def sentence(self) -> str:
        self.tick()
        if not self.active():
            return "진행 중인 신고가 없습니다. 도움이 필요하면 말씀해 주세요."
        stage = self.case["stage"]
        if stage == "checking":
            left = max(1, round(CHECK_S - (self.clock() - self.case["started"])))
            return f"응답을 확인하는 중입니다. {left}초 뒤 관제센터에 알립니다."
        if stage == "waiting" and self.case["location"].get("doubt"):  # 가리키는 안내판일 수 있는 층을 아는 위치처럼 말하지 않는다
            return f"관제센터 상담원이 확인하고 있습니다. 사진에서 {toward(self.where())} 읽었지만 확실하지 않아 상담원이 사진을 보고 있습니다."
        if stage == "waiting":
            return f"관제센터 상담원이 확인하고 있습니다. 지금 아는 위치는 {self.where()}입니다.{self.ask_floor()}"
        return f"구조대 출동이 요청됐습니다. 알린 위치는 {self.where()}입니다. 그대로 계세요.{self.ask_floor()}"

    def snapshot(self) -> dict:
        self.tick()
        return {"version": str(self.version), "case": self.case, "alarm": self.alarm(), "check_s": CHECK_S, "now": self.clock()}
