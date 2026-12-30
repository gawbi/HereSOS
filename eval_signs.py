"""표지판 사진으로 층 읽기를 채점한다. 실행: .venv/bin/python eval_signs.py <사진 폴더>

파일 이름 맨 앞이 정답이다: B2_1.jpg(지하 2층), 7F_복도.jpg(7층), none_1.jpg(층을 알 수 없는 사진).
    맞음: 정답 층을 말함 (none은 모른다고 함)    모름: 층이 있는데 모른다고 함    틀림: 다른 층을 말함 (가장 나쁘다)
"""

import pathlib
import re
import sys

import signs


def label(name: str) -> int | None:
    m = re.match(r"(?:(none)|(B)?(\d{1,2})F?)(?=[_.])", name, re.I)
    if not m:
        raise ValueError(name)
    return None if m[1] else int(m[3]) * (-1 if m[2] else 1)


def main(folder: str):
    if not pathlib.Path(folder).is_dir():
        raise SystemExit(f"폴더가 없습니다: {folder}")
    every = sorted(p for p in pathlib.Path(folder).iterdir() if p.is_file())
    files = [p for p in every if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")]
    # 아이폰 사진(.HEIC)은 열지 못한다. 말없이 빼면 사진이 줄어든 것을 모른다
    other = [p.name for p in every if p not in files and not p.name.startswith(".")]
    if other:
        print(f"건너뜀 {len(other)}개(jpg·png만 읽습니다. 아이폰 HEIC는 JPG로 바꿔 넣으세요): {', '.join(other[:5])}{' …' if len(other) > 5 else ''}\n")
    if not files:
        raise SystemExit("사진이 없습니다")
    wants, bad = [], []  # 이름이 잘못됐으면 읽기 전에, 한 번에 모두 알린다
    for p in files:
        try:
            wants.append(label(p.name))
        except ValueError:
            bad.append(p.name)
    if bad:
        raise SystemExit(f"파일 이름 맨 앞에 정답이 없는 사진 {len(bad)}장: {', '.join(bad)}\n이름을 B2_1.jpg, 7F_2.jpg, none_3.jpg처럼 바꾼 뒤 다시 돌리세요")
    count = {"맞음": 0, "모름": 0, "틀림": 0}
    for p, want in zip(files, wants):
        texts = signs.read(signs.clean(p.read_bytes()))
        got = signs.parse(texts)[0]
        result = "맞음" if got == want else "모름" if got is None else "틀림"
        count[result] += 1
        print(f"{result}  {p.name}  답={want} 읽음={got}  {texts}")
    print(f"\n사진 {len(files)}장: " + ", ".join(f"{k} {v}" for k, v in count.items()))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "samples")
