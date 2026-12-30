"""예시 사진을 9가지로 바꿔(어둡게, 흐리게, 작게, 크게, 기울임, 옆으로, 거꾸로, 낮은 화질, 회전 정보) 폴더에 만든다.
실행: .venv/bin/python tools/vary.py <만들 폴더>  그다음 .venv/bin/python eval_signs.py <만들 폴더>"""
import pathlib
import sys

from PIL import Image, ImageEnhance, ImageFilter

D = pathlib.Path(sys.argv[1]); D.mkdir(parents=True, exist_ok=True)
for p in sorted((pathlib.Path(__file__).parent.parent / "samples").glob("*.jpg")):
    im = Image.open(p).convert("RGB"); n = p.stem.split("_")[0]
    v = {"dark": ImageEnhance.Brightness(im).enhance(.25), "blur": im.filter(ImageFilter.GaussianBlur(2.5)),
         "small": im.resize((im.width // 3, im.height // 3)), "big": im.resize((im.width * 3, im.height * 3)),
         "tilt": im.rotate(15, expand=True, fillcolor=(90, 90, 90)), "side": im.rotate(90, expand=True), "flip": im.rotate(180), "lowq": im}
    for k, x in v.items():
        x.save(D / f"{n}_{p.stem}-{k}.jpg", quality=12 if k == "lowq" else 88)
    ex = Image.Exif(); ex[0x0112] = 6  # 휴대폰을 세로로 들고 찍었을 때처럼 회전 정보만 넣는다
    im.rotate(90, expand=True).save(D / f"{n}_{p.stem}-exif.jpg", exif=ex)
