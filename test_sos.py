"""sos.Desk 흐름 검사. 실행: python3 test_sos.py"""

from sos import CHECK_S, Desk, toward


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def desk():
    clock = Clock()
    return Desk(clock), clock


# 넘어짐 → 응답 없음 → 상담원 → 출동
d, c = desk()
assert "괜찮으세요" in d.fall() and d.case["stage"] == "checking"
c.t += CHECK_S - 1
assert d.snapshot()["case"]["stage"] == "checking"
c.t += 1
assert d.snapshot()["case"]["stage"] == "waiting"
assert d.dispatch() and d.case["stage"] == "dispatched"
assert d.dispatch() is None  # 두 번 출동시키지 않는다

# 넘어짐 → "괜찮아" → 취소, 취소 뒤에는 출동 불가
d, c = desk()
d.fall()
c.t += 3
assert "취소" in d.cancel() and d.case["stage"] == "cancelled"
c.t += 60
assert d.case["stage"] == "cancelled" and d.dispatch() is None

# 확인 중에 "도와줘" → 10초를 기다리지 않고 바로 상담원
d, c = desk()
d.fall()
c.t += 2
d.report("아파")
assert d.case["stage"] == "waiting" and d.case["words"] == "아파" and d.case["kind"] == "fall"

# 의식 있는 통증 호소 → 바로 상담원, 말은 이어 붙는다
d, c = desk()
assert "관제센터에 연결" in d.report("가슴이 아파") and d.case["kind"] == "pain"
d.report("도와줘")
assert d.case["words"] == "가슴이 아파 / 도와줘"

# 출동 뒤 "괜찮아"는 구조대를 돌리지 않는다
d.dispatch()
assert "이미 요청" in d.cancel() and d.case["stage"] == "dispatched" and d.case["note"]

# 종료하면 비고, 새 신고를 받을 수 있다
v = d.version
d.close()
assert d.case is None and d.version > v and not d.active()
assert "진행 중인 신고가 없습니다" in d.sentence() and d.fall()

# 상담원 통화: 신고가 없으면 거부, 확인 중이면 상담원 단계로 넘어간다
d, c = desk()
assert not d.operator(True)
d.fall()
assert d.operator(True) and d.case["operator"] and d.case["stage"] == "waiting"
assert d.operator(False) and not d.case["operator"] and d.dispatch()

# 사진: 신고가 있을 때만 받고, 읽은 층으로 위치를 고친다
d, c = desk()
assert not d.photo(1)
d.report("도와줘")
assert "표지판 쪽을 바라봐" in d.sentence() and "층 " not in d.where() and d.photo(1)
assert d.locate(["안내"], None, None) is None and d.case["location"]["floor"] is None
assert "3층 315호 앞" in d.locate(["3층", "315"], 3, "315") and "3층 315호 앞" in d.dispatch()
# 가리키는 안내판일 수 있으면 층은 두되 의심을 남긴다
d2, _ = desk()
d2.report("아파")
d2.locate(["응급실 1층"], 1, None, True)
assert d2.case["location"]["floor"] == 1 and "수 있음" in d2.case["location"]["how"] and d2.case["location"]["doubt"]

# 다음 사진이 다른 층으로 읽히면 어느 쪽도 믿지 않고 모른다고 둔다. 그 뒤 사진은 층을 바꾸지 못한다
assert "다르게" in d.locate(["B2"], -2, None) and d.case["location"]["floor"] is None and "315" not in d.where() and "3층" in d.case["location"]["how"]
assert d.locate(["3층"], 3, None) is None and d.case["location"]["floor"] is None
# 상담원이 층을 정하면 그 층을 쓰고, 그 뒤 사진은 층을 바꾸지 못한다
assert "지하 2층으로 확인" in d.set_floor(-2) and "지하 2층" in d.sentence() and d.case["location"]["how"] == "상담원이 정함"
assert d.locate(["7F"], 7, "702") is None and d.case["location"]["floor"] == -2 and d.case["signs"] == ["7F"]
for bad in (0, 1.5, "3", True, 500):
    try: d.set_floor(bad); raise AssertionError(bad)
    except ValueError: pass
d.close()
assert d.set_floor(3) is None

# 본인이 취소하면 사진도 놓는다
d, c = desk()
d.fall()
d.photo(1)
assert "취소" in d.cancel() and d.case["photo"] == 0

# 상담원에게 넘어간 신고는 AI가 "괜찮아"를 들었다고 해도 취소되지 않는다 (2026-12-17 시험에서 AI가 잘못 알아듣고 취소했다)
d, c = desk()
d.report("아파")
assert "상담원에게 전했습니다" in d.cancel() and d.case["stage"] == "waiting" and d.case["note"] and d.dispatch()
assert d.case["note"] == ""  # 출동을 정하면 그 전의 "괜찮다" 메모는 지운다

assert [toward(p) for p in ("빌딩 7층", "702호 앞", "강의실", "로비")] == ["빌딩 7층으로", "702호 앞으로", "강의실로", "로비로"]

# 휴대폰 알림 말이 마이크로 들어와도 신고 내용에 붙지 않는다
d, c = desk()
d.report("아파")
v = d.version
d.report("도와주세요. 여기 사람이 있습니다. 도와주세요.")
assert d.case["words"] == "아파" and d.version == v
d.report("도와주세요! 여기 사람이 있습니다 도와주세요 가슴이 아파요")
assert d.case["words"] == "아파 / 가슴이 아파요"

# 주변 알림 소리: 상담원에게 넘어간 뒤부터 울린다. 통화 중, 본인이 괜찮다고 함, 상담원이 끔, 신고 종료에서 멈춘다
d, c = desk()
assert not d.snapshot()["alarm"] and not d.hush(True)
d.fall()
assert not d.alarm()  # 10초 확인 중에는 조용하다
c.t += CHECK_S
assert d.snapshot()["alarm"]
d.operator(True)
assert not d.alarm()
d.operator(False)
assert d.alarm() and d.hush(True) and not d.alarm() and d.hush(False) and d.alarm()
d.dispatch()
assert d.alarm()
d.cancel()
assert not d.alarm() and d.case["stage"] == "dispatched"
d.close()
assert not d.snapshot()["alarm"]

# 가리키는 안내판일 수 있는 층은 "아는 위치"로 말하지 않는다. 상담원이 층을 정하면 평소 문장으로 돌아간다
d = Desk(); d.report("도와줘"); d.locate(["응급실 1층"], 1, None, True)
assert "확실하지 않아" in d.sentence() and "지금 아는 위치" not in d.sentence(), d.sentence()
d.set_floor(1); assert "지금 아는 위치는" in d.sentence() and "1층" in d.sentence(), d.sentence()
d = Desk(); d.report("도와줘"); d.locate(["B2"], -2, None); d.locate(["7F"], 7, None)  # 층이 다른 사진 두 장 뒤에는 둘러보라고 하지 않는다
assert "둘러봐" not in d.sentence() and "층은 상담원이 정합니다" in d.sentence(), d.sentence()
d = Desk(); d.report("도와줘"); d.report("도와줘"); d.report("가" * 500)  # 같은 말은 한 번만, 긴 말은 잘라 적는다
assert d.case["words"] == "도와줘 / " + "가" * 120, d.case["words"]
for i in range(20): d.report(f"말 {i}")
assert d.case["words"] == "도와줘 / … / 말 16 / 말 17 / 말 18 / 말 19", d.case["words"]

print("OK")
