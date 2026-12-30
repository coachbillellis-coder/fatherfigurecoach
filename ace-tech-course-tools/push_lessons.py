"""Create (or update) HighLevel course lessons from the converted HTML.

    HL_LOCATION_ID=... python3 push_lessons.py lessons.json out/

lessons.json: {"product": "<course id>", "lessons": {"28": "<lesson id>", ...}}
Each lesson's description is replaced with out/week<N>.html, then read back to check that the number of
tables, code blocks, images, boxes and questions survived. Lessons stay as they are (drafts stay drafts).
"""
import json, sys
import hl_common

cfg = json.load(open(sys.argv[1])); folder = sys.argv[2]; P = cfg["product"]


def stats(h):
    return dict(pre=h.count("<pre>"), tbl=h.count("<table>"), img=h.count("<img"), q=h.count('class="question"'),
                h2=h.count("<h2>"), box=h.count('class="panel"') + h.count('class="warning"') + h.count('class="success"'))


for n, lesson_id in cfg["lessons"].items():
    html = open(f"{folder}/week{n}.html").read()
    code, out = hl_common.call("PUT", f"/courses/products/{P}/lessons/{lesson_id}", {"description": html})
    if code != 200: print(n, "PUT FAILED", code, out[:200]); continue
    code, out = hl_common.call("GET", f"/courses/products/{P}/lessons/{lesson_id}")
    lesson = json.loads(out); lesson = lesson.get("lesson", lesson)
    print(n, "ok", "| status:", lesson["visibility"], "| structure kept:", stats(html) == stats(lesson["description"]))
