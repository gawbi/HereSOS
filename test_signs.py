import io
"""표지판 읽기 검사. 실행: .venv/bin/python test_signs.py"""

import pathlib

import signs

for texts, want in [
    (["7F 비상구", "702호"], (7, "702")),
    (["7F비상구"], (7, None)),
    (["3층", "315"], (3, "315")),
    (["B2"], (-2, None)),
    (["지하 1층"], (-1, None)),
    (["1203호"], (12, "1203")),
    (["119", "315"], (None, None)),  # 숫자만으로는 층을 정하지 않는다
    (["1F 접수", "2F 내과", "3F 병동"], (None, None)),  # 층별 안내판
    (["WIFI 5GHz", "2026"], (None, None)),
    (["7층", "315호"], (7, None)),  # 층과 맞지 않는 호수는 버린다
    (["B201호"], (None, None)),  # 지하 호수를 2층으로 읽지 않는다
    (["B2", "B201호"], (-2, None)),
    (["3~5층"], (None, None)),  # 여러 층을 묶은 안내
    (["1,2층 외래"], (None, None)),
    (["B1~3"], (None, None)),
    (["본관 - 7층"], (7, None)),
    (["→ 응급실 1층"], (None, None)),  # 다른 층을 가리키는 안내판
    (["주차장 방면 B2"], (None, None)),
    (["7F", "층별 안내"], (None, None)),
    (["수술실 가는 길", "3층"], (None, None)),
    ([], (None, None)),
]:
    assert signs.parse(texts) == want, (texts, signs.parse(texts), want)

for texts, want in [(["응급실 1층"], True), (["주차장 B2"], True), (["본관 - 7층"], False), (["B2 주차장"], True), (["3F수술실"], True), (["3층 301호"], False), (["5층"], False), (["지하 2층 비상구"], False), (["7F 비상구", "702호"], False), (["별관 3층"], False)]:
    assert signs.doubtful(texts) == want, (texts, want)

# 검사증·문서 번호("제1234호")는 호수가 아니다. 층을 짐작하지 않는다
for texts, want in [(["제1234호"], (None, None)), (["안전검사 제2024-307호"], (None, None)), (["702호"], (7, "702"))]:
    assert signs.parse(texts) == want, (texts, signs.parse(texts), want)
# 영어 장소 이름 뒤의 층도 가리키는 안내판일 수 있다
for texts, want in [(["Pharmacy 1F"], True), (["Cafe B1"], True), (["B2"], False)]:
    assert signs.doubtful(texts) == want, (texts, want)

# 병원에서 볼 법한 글자 70여 가지를 넣어 보고 찾은 것
for texts, want in [(["1.5층"], None), (["3층으로 가세요"], None), (["2F / 2층"], 2), (["2F / 3층"], None), (["B1 / 1층"], None), (["3~5층"], None), (["2026.12.19", "4F"], 4)]:
    assert signs.parse(texts)[0] == want, (texts, signs.parse(texts), want)
assert signs.parse(["81F"]) == (None, None) and signs.parse(["8101호"]) == (None, None) and signs.parse(["12층"])[0] == 12 and signs.parse(["2301호"]) == (23, "2301")
assert not signs.doubtful(["이화의료원 B2F"]) and not signs.doubtful(["이대서울병원 지하 2층"]) and signs.doubtful(["응급실 1층"])

samples = pathlib.Path(__file__).parent / "samples"
for name, want in [("7F_702.jpg", (7, "702")), ("3F_315.jpg", (3, "315")), ("none_1.jpg", (None, None))]:
    assert signs.parse(signs.read(signs.clean((samples / name).read_bytes()))) == want, name
# 가까이서 크게 찍힌 표지판: 큰 사진 그대로는 글자를 못 찾아, 절반 크기로 다시 읽어야 한다
from PIL import Image
big = Image.open(samples / "B2_1.jpg"); big = big.resize((big.width * 3, big.height * 3)); buf = io.BytesIO(); big.save(buf, "JPEG")
assert signs.parse(signs.read(signs.clean(buf.getvalue())))[0] == -2
try:
    signs.clean(b"not a photo")
    raise SystemExit("사진이 아닌 파일을 받아들였다")
except ValueError:
    pass
# 안내문은 다른 층을 말한다
for words in (["3층에서 내리세요"], ["2층은 계단을 이용하세요"], ["3층 강당에서 열립니다"], ["오후 2시 3층 강당에서"], ["행사는 3층까지 이어집니다"], ["12F 까지 운행"], ["8층 규모"], ["총 8층"], ["화장실은 2층을 이용"], ["2층 화장실 이용"], ["진료는 2층", "외래에서 받으세요"], ["1층 전용"], ["5층 이상 화재시"], ["3층 건물"], ["주차장은 B3"], ["3층행"], ["3층에서내리시"], ["1F~1F"], ["짓한3층", "주차장"]):
    assert signs.parse(words) == (None, None), words
for words, want in ((["3층 강당"], 3), (["지하2층 대강당"], -2), (["1층 응급의료센터"], 1), (["B2F", "비상계단"], -2), (["3F", "손을 씻으세요"], 3), (["3층 은행"], 3), (["2층 행정실"], 2), (["2F 편의점 OPEN"], 2), (["소아청소년과 2층"], 2), (["3F."], 3), (["지하3층", "주차장"], -3), (["2F / 2층"], 2), (["B2", "마스크를 착용해 주시기 바랍니다"], -2)):
    assert signs.parse(words)[0] == want, words

# 같은 줄에 나란히 있는 조각은 잇는다: 화살표가 그림이라 안 읽힌 "응급실 [→] 1층"에 의심이 붙는다
from types import SimpleNamespace as _R
_box = lambda x, y, w, h=40: [[x, y], [x + w, y], [x + w, y + h], [x, y + h]]
_same = signs._lines(_R(boxes=[_box(300, 100, 80), _box(100, 102, 120)], txts=["1층", "응급실"], scores=[0.9, 0.9]))
assert _same == ["응급실 1층"] and signs.doubtful(_same), _same
_two = signs._lines(_R(boxes=[_box(100, 200, 80), _box(100, 100, 200), _box(100, 300, 90)], txts=["6층", "소아청소년과", "흐림"], scores=[0.9, 0.9, 0.3]))
assert _two == ["소아청소년과", "6층"] and not signs.doubtful(_two), _two  # 줄이 다르면 잇지 않는다. 점수 낮은 글은 버린다
_far = signs._lines(_R(boxes=[_box(100, 100, 200, 160), _box(700, 160, 400, 60)], txts=["B2", "손을 씻으세요"], scores=[0.9, 0.9]))
assert signs.parse(_far)[0] == -2, _far  # 크기가 다른 옆 안내문은 잇지 않는다
assert signs._lines(_R(boxes=None, txts=None, scores=None)) == []

# 엘리베이터 숫자판: 지하가 한 층뿐이면 "B1"만 층처럼 보인다 (실제 사진에서 본 모양)
for words in (["B1", "1", "2", "3", "4", "5"], ["B1 1", "2 3", "4 5"], ["1F", "2", "3", "4", "5"]):
    assert signs.parse(words) == (None, None), words
assert signs.parse(["B2", "주차장", "12", "34"])[0] == -2 and signs.parse(["7층", "702호", "1", "2"]) == (7, "702")
print("OK")

for texts, want in [  # 도로명판
    (["동호로 47길"], "동호로47길"), (["판교로228번길", "Pangyo-ro 228beon-gil"], "판교로228번길"),
    (["동호로", "Dongho-ro", "1 → 100"], "동호로"), (["세종대로", "Sejong-daero"], "세종대로"),
    (["바로 1층", "비상통로", "가는 길"], None), (["동호로"], None),  # 로마자 없는 한 줄은 보통 말일 수 있다
    (["동호로 47길", "동호로 49길"], None), (["7F 비상구", "702호"], None),
]:
    assert signs.road(texts) == want, (texts, signs.road(texts))
print("도로명 OK")
