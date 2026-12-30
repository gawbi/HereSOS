"""사진 속 표지판에서 층과 호수를 읽는다. 글자 읽기는 이 노트북 안에서 돈다. 사진을 다른 AI 서비스에 보내지 않는다."""

import functools
import io
import re

FLOOR = re.compile(r"(?<![0-9A-Za-z.])(?:(?P<b>B|지하)\s*(?P<bn>\d{1,2})\s*(?:F|층)?|(?P<n>\d{1,2})\s*(?:F|층))(?![0-9A-Za-z])", re.I)
# "3~5층", "1,2층", "B1~3": 여러 층을 묶어 적은 안내다. 마지막 숫자만 읽으면 틀린 층이 된다
RANGE = re.compile(r"\d\s*(?:F|층)?\s*[~∼〜,·/–-]\s*(?:B|지하)?\s*\d{1,2}\s*(?:F|층)|(?:B|지하)\s*\d\s*[~∼〜]\s*\d", re.I)
# 화살표나 "방면", "가는 길"이 같이 적힌 층은 지금 있는 층이 아니라 가리키는 층이다 ("→ 응급실 1층")
POINTS = re.compile(r"[→←↑↓↗↖↘↙➜➔➡⬅⬆⬇▶◀▲▼]|방면|방향|가는\s?(?:길|곳)|오시는|층별|안내도|으?로\s?(?:가|오|이동)|올라가|내려가|(?:층|F)\s?(?:(?:은|는|을|를|행)(?![가-힣])|에서|에는|까지|부터|이상|이하|규모|건물|전용)|총\s?\d{1,2}\s?층|[가-힣]{2,}[은는]\s+(?:(?:B|지하)\s?\d|\d{1,2}\s?(?:F|층))", re.I)
NOTICE = re.compile(r"(?:니다|세요|시오|에서|이용|운행)[.!]?\s*$")  # 층이 든 글이 문장으로 끝나면 안내문이다. 층 없는 안내문("손을 씻으세요")은 상관없다
ROOM = re.compile(r"(?<![0-9A-Za-z제-])(?<!제\s)(\d{3,4})\s*호")  # B201호는 2층이 아니다. "제1234호", "2024-307호"는 검사증·문서 번호다
# "짓한3층": "지하"를 잘못 읽은 글자가 숫자에 붙어 있으면 지하인지 지상인지 알 수 없다. 한글이 숫자에 바로 붙은 층은 믿지 않는다
GLUED = re.compile(r"(?<!지하)(?<=[가-힣])\d{1,2}\s*(?:F|층)", re.I)
MAX_SIDE = 1600


def _several(span: str) -> bool:
    """묶어 적은 층이 정말 여러 층인가. "2F / 2층"처럼 같은 층을 두 말로 적은 것은 아니다."""
    # "~"는 늘 범위다: "1F ~ 10F"를 "1F~1F"로 잘못 읽어도 한 층으로 보지 않는다
    return len(set(map(int, re.findall(r"\d+", span)))) > 1 or bool(re.search(r"B|지하|[~∼〜]", span, re.I))


def parse(texts: list[str]) -> tuple[int | None, str | None]:
    """(층, 호수). 지하 2층은 -2. 서로 다른 층이 보이면(층별 안내판 등) 고르지 않고 None: 틀린 층은 모르는 것보다 나쁘다."""
    if any(POINTS.search(t) or (NOTICE.search(t) and FLOOR.search(t)) or GLUED.search(t) or any(_several(m[0]) for m in RANGE.finditer(t)) for t in texts):
        return None, None
    # 홀로 적힌 작은 숫자가 셋 넘게 보이면 엘리베이터 숫자판이다. "B1 1 2 3 4"에서 B1만 층처럼 보여도 지금 있는 층이 아니다
    if len({w for t in texts for w in t.split() if re.fullmatch(r"\d{1,2}", w)}) >= 3:
        return None, None
    floors = {-int(m["bn"]) if m["b"] else int(m["n"]) for t in texts for m in FLOOR.finditer(t)} - {0}
    rooms = {r for t in texts for r in ROOM.findall(t)}
    if not floors:
        floors = {int(r) // 100 for r in rooms}  # 702호 -> 7층
    if len(floors) != 1:
        return None, None
    floor = floors.pop()
    if not -9 <= floor <= 40:  # "B1F"를 "81F"로 잘못 읽은 것일 수 있다. 병원 건물에 없을 층은 말하지 않는다
        return None, None
    # "호" 없이 숫자만 적힌 문패(315)는 층 표지판과 맞을 때만 믿는다
    rooms |= {w for t in texts for w in t.split() if re.fullmatch(r"\d{3,4}", w)}  # 같은 줄의 "3층 315"도 본다
    rooms = {r for r in rooms if int(r) // 100 == floor}
    return floor, rooms.pop() if len(rooms) == 1 else None


# 길에서는 층 대신 도로명판을 읽는다. "바로", "통로", "가는 길" 같은 보통 말을 길 이름으로 읽지 않게 두 꼴만 받는다:
# 숫자 길이 붙은 이름("동호로 47길", "판교로228번길"), 또는 로마자 표기("-ro", "-gil")가 함께 적힌 판의 한 줄짜리 이름("동호로")
# shortcut: 실제 도로명판 사진으로 재 본 적이 없다(그린 글자로만 확인). 길에서 쓰기 전에 사진으로 잰다
ROAD_NUM = re.compile(r"(?<![가-힣])[가-힣]{2,8}(?:대로|로)\s?\d{1,3}(?:번|가)?길")
ROAD_LINE = re.compile(r"[가-힣]{2,8}(?:대로|로|길)")
ROMAN = re.compile(r"-\s?(?:daero|ro|gil)\b", re.I)


def road(texts: list[str]) -> str | None:
    """도로명. 서로 다른 길 이름이 보이면 고르지 않고 None(층과 같은 원칙)."""
    found = {m[0].replace(" ", "") for t in texts for m in ROAD_NUM.finditer(t)}
    if not found and any(ROMAN.search(t) for t in texts):
        found = {t.strip() for t in texts if ROAD_LINE.fullmatch(t.strip())}
    return found.pop() if len(found) == 1 else None


# "응급실 1층"처럼 장소 이름 뒤에 층이 오면 그 장소가 있는 층을 알리는 안내판일 수 있다. "본관 7층"은 건물 이름이라 뺀다
PLACE_THEN_FLOOR = re.compile(r"(?P<w>[가-힣]{2,}|(?<![A-Za-z])[A-Za-z]{3,}(?=\s))\s*[-:]?\s*(?:(?:B|지하)\s*\d{1,2}\s*(?:F|층)?|\d{1,2}\s*(?:F|층))(?![0-9A-Za-z])", re.I)


# "↑ 3F 수술실"의 화살표는 그림이라 안 읽히고 "3F수술실"만 온다. 층 바로 뒤에 장소 이름이 붙은 글도 가리키는 안내판일 수 있다
FLOOR_THEN_PLACE = re.compile(r"(?<![0-9A-Za-z.])(?:(?:B|지하)\s*\d{1,2}\s*(?:F|층)?|\d{1,2}\s*(?:F|층))\s*(?P<w>[가-힣]{2,})", re.I)


def doubtful(texts: list[str]) -> bool:
    """읽은 층이 지금 있는 층이 아니라 다른 곳을 가리키는 층일 수 있는가. 층은 그대로 두고 상담원에게 의심만 알린다."""
    if any(not m["w"].endswith(("관", "동", "빌딩", "타워", "지하", "병원", "의료원")) for t in texts for m in PLACE_THEN_FLOOR.finditer(t)):
        return True
    if parse(texts)[1]:  # 같은 층의 호수("702호")가 같이 보이면 그 층에 있는 것이다
        return False
    # 비상구·계단 표시는 그 층에 붙어 있다
    return any(not m["w"].startswith(("비상", "계단")) for t in texts for m in FLOOR_THEN_PLACE.finditer(t))


def clean(data: bytes) -> bytes:
    """사진인지 확인하고, 휴대폰 사진의 회전을 바로잡고, 촬영 위치 같은 숨은 정보를 지운 JPEG로 다시 만든다."""
    from PIL import Image, ImageOps

    try:
        img = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
    except Exception as e:
        raise ValueError("사진 파일이 아닙니다") from e
    img.thumbnail((MAX_SIDE, MAX_SIDE))
    out = io.BytesIO()
    img.save(out, "JPEG", quality=85)
    return out.getvalue()


@functools.cache
def engine():
    from rapidocr import LangRec, ModelType, OCRVersion, RapidOCR

    return RapidOCR(params={"Rec.lang_type": LangRec.KOREAN, "Rec.ocr_version": OCRVersion.PPOCRV5,
                            "Rec.model_type": ModelType.MOBILE, "Global.log_level": "error"})


def _lines(result) -> list[str]:
    """믿을 만한 글자만 고르고, 같은 줄에 나란히 있는 조각은 왼쪽부터 한 글로 잇는다.
    "응급실 [화살표 그림] 1층"은 화살표가 안 읽혀 "응급실", "1층" 두 조각으로 온다. 이으면 "응급실 1층"이 되어 가리키는 안내판일 수 있다는 의심이 붙는다."""
    parts = []  # (가운데 y, 왼쪽 x, 오른쪽 x, 높이, 글)
    for box, t, score in zip(result.boxes if result.boxes is not None else [], result.txts or [], result.scores or []):
        if score >= 0.7:
            xs, ys = [float(q[0]) for q in box], [float(q[1]) for q in box]
            parts.append(((min(ys) + max(ys)) / 2, min(xs), max(xs), max(ys) - min(ys), t))
    lines = []  # [가운데 y, 오른쪽 x, 높이, 글]
    for y, x0, x1, h, t in sorted(parts, key=lambda q: q[1]):
        for line in lines:
            # 글자 크기가 비슷하고 가까울 때만: 큰 층 표지판과 옆의 작은 안내문("손을 씻으세요")은 다른 표지판이다
            if abs(line[0] - y) < 0.4 * min(line[2], h) and max(line[2], h) < 1.6 * min(line[2], h) and 0 <= x0 - line[1] < 2.5 * min(line[2], h):
                line[1], line[3] = x1, f"{line[3]} {t}"
                break
        else:
            lines.append([y, x1, h, t])
    return [line[3] for line in sorted(lines, key=lambda q: q[0])]


def read(jpeg: bytes) -> list[str]:
    texts = _lines(engine()(jpeg))
    if texts:
        return texts
    # 가까이서 찍어 글자가 화면을 가득 채우면 큰 사진에서는 글자를 못 찾는다. 아무것도 못 읽었을 때만 절반 크기로 한 번 더 본다
    from PIL import Image

    img = Image.open(io.BytesIO(jpeg))
    img.thumbnail((MAX_SIDE // 2, MAX_SIDE // 2))
    out = io.BytesIO()
    img.save(out, "JPEG", quality=85)
    return _lines(engine()(out.getvalue()))
