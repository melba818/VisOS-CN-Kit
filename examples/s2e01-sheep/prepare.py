import hashlib, shutil, urllib.request
from pathlib import Path
import cv2

base = "https://github.com/melba818/VisOS-CN-Kit/releases/download/s2e01-sheep/"
root = Path(__file__).resolve().parent
for line in (root / "SHA256SUMS").read_text().splitlines():
    expected, name = line.split()
    path = root / "research_b" / name
    path.parent.mkdir(exist_ok=True)
    temp = path.with_suffix(".part")
    if not path.exists():
        urllib.request.urlretrieve(base + name, temp)
    src = path if path.exists() else temp
    if hashlib.sha256(src.read_bytes()).hexdigest() != expected:
        raise ValueError(f"SHA256 mismatch: {src}")
    if src == temp:
        temp.replace(path)

dest = root / "training/visos_snapshot"
if dest.exists():
    raise FileExistsError("Protecting existing labels. Back up and rename " + str(dest))
cap = cv2.VideoCapture(str(root / "research_b/video3.mp4"))
(dest / "images").mkdir(parents=True)
for i in range(151):
    ok, image = cap.read()
    if not ok:
        raise ValueError(i)
    if i % 30 == 0:
        file = dest / "images" / f"frame_{i:08d}.jpg"
        if not cv2.imwrite(str(file), image):
            raise IOError(file)
cap.release()
shutil.copytree(root / "reference", dest / "labels")
(dest / "data.yaml").write_text("train: images\nval: images\nnames: [sheep]\n")
print(dest)
