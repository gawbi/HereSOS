"""병원 표지판처럼 그린 사진 24장을 만든다(그 자리의 층 16장, 가리키는 안내·층 없음 8장). 글꼴·색·기울기를 바꿔 글자 읽기의 실수까지 본다.
실행: .venv/bin/python tools/draw.py <만들 폴더>  그다음 .venv/bin/python eval_signs.py <만들 폴더>"""
import pathlib
import random
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

D = pathlib.Path(sys.argv[1]); D.mkdir(parents=True, exist_ok=True)
fonts = sorted(f for f in (l.split(":")[0] for l in subprocess.run(["fc-list", ":lang=ko", "file"], capture_output=True, text=True).stdout.splitlines()) if f.endswith((".ttc", ".ttf", ".otf")))[:6]
assert fonts, "한글 글꼴이 없습니다"
random.seed(7)
SIGNS = [(-2, ["B2", "대강당"]), (-2, ["지하 2층"]), (-2, ["B2F", "비상계단"]), (3, ["3F", "내과 외래"]), (5, ["5층", "수술실"]), (1, ["1F", "LOBBY"]), (7, ["7F"]), (2, ["2층", "남자화장실"]),
         (4, ["4F", "401  402  403"]), (6, ["소아청소년과", "6층"]), (-1, ["B1", "편의점 · 식당"]), (8, ["8F", "병동"]), (10, ["10F", "옥상정원"]), (3, ["3층 301호"]), (2, ["영상의학과 2F"]), (-3, ["지하 3층", "주차장"]),
         (None, ["↑ 3F 수술실", "↓ 1F 원무과"]), (None, ["3층에서 내리세요"]), (None, ["층별 안내", "5F 수술실", "4F 중환자실", "3F 내과"]), (None, ["화장실은 2층을", "이용해 주세요"]),
         (None, ["비상구", "EXIT"]), (None, ["응급실 → 1층"]), (None, ["엘리베이터", "1F ~ 10F"]), (None, ["금연", "NO SMOKING"])]
COLORS = [((20, 90, 60), (255, 255, 255)), ((255, 255, 255), (20, 20, 20)), ((30, 50, 110), (255, 255, 255)), ((240, 240, 230), (160, 30, 20)), ((60, 60, 60), (255, 220, 80))]
for i, (want, lines) in enumerate(SIGNS):
    (bg, fg), font = COLORS[i % len(COLORS)], fonts[i % len(fonts)]
    im = Image.new("RGB", (1200, 900), (150 + random.randint(-20, 20),) * 3); d = ImageDraw.Draw(im)
    w, h, x, y = random.randint(520, 760), random.randint(300, 460), random.randint(120, 380), random.randint(120, 360)
    d.rounded_rectangle((x, y, x + w, y + h), 18, fill=bg)
    size = min(150, int(h / (len(lines) + 0.6)))
    for j, t in enumerate(lines):
        d.text((x + 36, y + 24 + j * size * 1.3), t, font=ImageFont.truetype(font, size if j == 0 else int(size * 0.7)), fill=fg)
    name = "none" if want is None else f"B{-want}" if want < 0 else f"{want}F"
    im.rotate(random.uniform(-4, 4), fillcolor=(140, 140, 140)).save(D / f"{name}_d{i:02}.jpg", quality=80)
