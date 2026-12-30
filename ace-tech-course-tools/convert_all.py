"""Convert every lesson in ranges.json to HTML files.

    BOOK_PDF=vol3.pdf python3 convert_all.py ranges.json figs.json out/

Writes out/week<N>.html for each lesson and prints a short quality report per lesson.
"""
import collections, json, os, sys
import convert

ranges = json.load(open(sys.argv[1])); figs = json.load(open(sys.argv[2])); out = sys.argv[3]
os.makedirs(out, exist_ok=True)
for lesson in sorted(ranges, key=int):
    a, b = ranges[lesson]
    html, blocks, report = convert.convert(int(lesson), a, b, figs)
    open(f"{out}/week{lesson}.html", "w").write(html)
    c = collections.Counter(x["t"] for x in blocks)
    print(f"lesson {lesson}: {len(html)} chars, tables {c['table']}, code {c['code']}, images {c['img']}, notes {report}")
