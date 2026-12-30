"""Extract the figures of a textbook PDF and upload them to the HighLevel media library.

    BOOK_PDF=vol3.pdf HL_LOCATION_ID=... python3 upload_figures.py ranges.json figs.json

ranges.json maps lesson number -> [first_page, last_page], e.g. {"28": [14, 34], "29": [35, 52]}.
figs.json (output) maps each figure's pdftohtml image path -> uploaded URL; pass it to convert.py.
Duplicate images (the small copy in each "Lesson on a Page") are uploaded once and reused.
"""
import hashlib, json, os, subprocess, sys, tempfile
from PIL import Image
import pdfparse
from pdfparse import run_xml, parse
import hl_common

ranges = json.load(open(sys.argv[1])); out_path = sys.argv[2]
pages = [p for r in ranges.values() for p in r]; first, last = min(pages), max(pages)
tmp = tempfile.mkdtemp(prefix="ace-figs-")

# pdfimages lists real images and their soft masks; keep only the real ones, in page order
listing = subprocess.run(["pdfimages", "-list", "-f", str(first), "-l", str(last), pdfparse.PDF], capture_output=True, text=True).stdout.splitlines()[2:]
subprocess.run(["pdfimages", "-png", "-f", str(first), "-l", str(last), pdfparse.PDF, f"{tmp}/im"], capture_output=True)
files = sorted(os.listdir(tmp))
bypage = {}
for i, row in enumerate(listing):
    f = row.split()
    if f[2] == "image": bypage.setdefault(int(f[0]), []).append(files[i])

figs = json.load(open(out_path)) if os.path.exists(out_path) else {}
byhash = {}
for lesson in sorted(ranges, key=int):
    a, b = ranges[lesson]
    for pno, items, images in parse(run_xml(a, b, f"lesson{lesson}")):
        if images and len(images) != len(bypage.get(pno, [])):
            print("COUNT MISMATCH on page", pno, len(images), "vs", len(bypage.get(pno, []))); continue
        for k, im in enumerate(images):
            if im["src"] in figs: continue
            path = f"{tmp}/{bypage[pno][k]}"
            h = hashlib.md5(open(path, "rb").read()).hexdigest()
            if h not in byhash:
                img = Image.open(path).convert("RGB")
                if img.width > 1600: img = img.resize((1600, int(img.height * 1600 / img.width)), Image.LANCZOS)
                png = f"{tmp}/up-{h}.png"; img.save(png, optimize=True)
                byhash[h] = hl_common.upload_image(png, f"lesson{lesson}-p{pno}-{k+1}.png")
                print("uploaded lesson", lesson, "page", pno)
            figs[im["src"]] = byhash[h]
json.dump(figs, open(out_path, "w"), indent=1)
print(len(figs), "figure sources mapped;", len(set(figs.values())), "unique uploads")
