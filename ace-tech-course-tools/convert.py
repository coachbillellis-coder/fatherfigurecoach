"""Convert a lesson of an ACE Tech textbook PDF into Course-1-style HTML for HighLevel."""
import re, html, json, sys
from pdfparse import run_xml, parse, lines_of, Line, PAGE_BASE

E = lambda s: html.escape(s, quote=False)
BOX_LABELS = {"KEY TERM": "key", "WATCH OUT": "warn", "ON THE JOB": "job", "OTHER PLATFORMS": "plat"}


def base_left(page): return PAGE_BASE.get(page, 81)


class _S:  # whitespace segment
    text = " "; bold = False; ital = False; mono = False; left = 0; size = 0; fam = ""; top = 0; w = 0; brk = False
def _sp(): return _S()


# ---------- inline rendering ----------
def inline(segs, code_context=False):
    parts = []
    for s in segs:
        t = s.text
        if not t: continue
        parts.append((t, s.bold and not code_context, s.ital, s.mono))
    merged = []
    for t, b, i, m in parts:
        if merged and merged[-1][1:] == (b, i, m): merged[-1] = (merged[-1][0] + t, b, i, m)
        else: merged.append((t, b, i, m))
    out = []
    for t, b, i, m in merged:
        if not t.strip():
            out.append(" "); continue
        lead = " " if t[:1].isspace() else ""; trail = " " if t[-1:].isspace() else ""
        core = E(t.strip())
        if m: core = f"<code>{core}</code>"
        if b: core = f"<strong>{core}</strong>"
        if i: core = f"<em>{core}</em>"
        out.append(lead + core + trail)
    s = "".join(out)
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"_{4,}", "", s).strip()
    s = s.replace("</code> <code>", " ")
    return s


def plain(segs):
    return re.sub(r"\s+", " ", "".join(s.text for s in segs)).strip()


def line_groups(l):
    groups = []; cur = []; prev_end = None
    for s in l.segs:
        if not s.text.strip() and not cur: continue
        if cur and ((prev_end is not None and s.left - prev_end > 12) or getattr(s, "brk", False)) and s.text.strip():
            groups.append(cur); cur = []
        cur.append(s); prev_end = s.left + s.w
    if cur: groups.append(cur)
    return [g for g in groups if "".join(x.text for x in g).strip()]


def is_code(l):
    segs = [s for s in l.segs if s.text.strip()]
    return bool(segs) and all(s.mono for s in segs)


def txt_is_label(ln):
    return plain(ln.segs) in BOX_LABELS and ln.size == 16


# ---------- tables ----------
def _is_table_cand(l):
    if isinstance(l, tuple): return False
    if l.size < 14 or l.fam.startswith("Arial") or is_code(l): return False
    f0 = l.segs[0]
    if f0.text.strip() == "•" or re.fullmatch(r"\d+\.", f0.text.strip()): return False
    return len(line_groups(l)) >= 2


def find_tables(lines):
    n = len(lines); res = {}; used = set(); k = 0

    def ok_member(ln, in_region=False):
        if isinstance(ln, tuple): return False
        f0 = ln.segs[0]
        if ln.fam.startswith("Arial"): return False
        if is_code(ln) and not (in_region and (len(line_groups(ln)) >= 2)): return False
        if f0.text.strip() == "•" or re.fullmatch(r"\d+\.", f0.text.strip()): return False
        if ln.size == 16 and not is_code(ln): return False
        return True

    while k < n:
        l = lines[k]
        if k in used or not _is_table_cand(l): k += 1; continue
        lefts0 = [g[0].left for g in line_groups(l)]
        start = k
        while start - 1 >= 0 and (start - 1) not in used and ok_member(lines[start-1]):
            p = lines[start-1]
            if p.page == l.page and lines[start].top - p.top <= 21 and all(any(abs(g[0].left - c) <= 14 for c in lefts0) for g in line_groups(p)): start -= 1
            else: break
        end = k + 1

        def cols_hit(ln):
            hit = set()
            for sg in ln.segs:
                if not sg.text.strip(): continue
                for ci, c in enumerate(lefts0):
                    if abs(sg.left - c) <= 24: hit.add(ci)
            return len(hit)

        while end < n and not isinstance(lines[end], tuple) and (ok_member(lines[end], True) or (is_code(lines[end]) and cols_hit(lines[end]) >= 2)):
            ln = lines[end]; gap = ln.top - lines[end-1].top
            if ln.page != l.page or gap > 40: break
            if gap > 21 and len(line_groups(ln)) < 2 and cols_hit(ln) < 2: break
            end += 1
        seq = lines[start:end]
        pts = sorted(g[0].left for ln in seq if len(line_groups(ln)) >= 2 for g in line_groups(ln))
        cols = []
        for x in pts:
            if cols and x - cols[-1][-1] <= 12: cols[-1].append(x)
            else: cols.append([x])
        cols = [min(c) for c in cols]

        def col_of(left):
            ok = [c for c in cols if c <= left + 22]
            return max(ok) if ok else cols[0]

        rows = []; cur = None; prev = None
        for ln in seq:
            if prev is None or ln.top - prev.top > 21: cur = {c: [] for c in cols}; rows.append(cur)
            for sg in ln.segs: cur[col_of(sg.left)].append(sg)
            prev = ln
        table = [[r[c] for c in cols] for r in rows]
        if len(table) >= 4:
            for ci in range(len(cols) - 1, 0, -1):
                cnt = sum(1 for r in table if plain(r[ci]))
                if cnt <= 1:
                    for r in table:
                        if plain(r[ci]): r[ci - 1] = r[ci - 1] + [_sp()] + r[ci]; r[ci] = []
        keep = [ci for ci in range(len(cols)) if any(plain(r[ci]) for r in table)]
        table = [[r[ci] for ci in keep] for r in table]
        flat = [plain(c) for r in table for c in r]
        if len(table) <= 2 and len(table[0]) >= 5 and flat and max(len(x) for x in flat) <= 9:
            res[start] = (None, end)       # character-grid illustration; the figure already shows it
        else:
            res[start] = (table, end)
        used.update(range(start, end)); k = end
    return res


def merge_tables(blocks):
    out = []
    for b in blocks:
        if b["t"] == "table":
            k = len(out) - 1
            while k >= 0 and out[k]["t"] in ("img", "cap"): k -= 1
            if k >= 0 and out[k]["t"] == "table":
                A = out[k]
                hdrA = [plain(c) for c in A["rows"][0]]; hdrB = [plain(c) for c in b["rows"][0]]
                if hdrA == hdrB and len(hdrA) > 1:
                    A["rows"] = A["rows"] + b["rows"][1:]; continue
                if len(b["rows"]) == 1 and len(hdrA) == len(hdrB) and [h.lower() for h in hdrA] == [h.lower() for h in hdrB]: continue
                if len(b["rows"]) == 1 and len(hdrA) == len(hdrB) and out[k] is out[-1]:
                    A["rows"] = A["rows"] + b["rows"]; continue      # row continued across a page break
        out.append(b)
    return out


# ---------- block parsing ----------
def parse_blocks(lines, report):
    blocks = []; i = 0; n = len(lines)
    tbl = find_tables(lines)
    while i < n:
        if i in tbl:
            rows, j = tbl[i]
            if rows is not None: blocks.append(dict(t="table", rows=rows))
            i = j; continue
        l = lines[i]
        if isinstance(l, tuple):
            blocks.append(dict(t="img", im=l[2], page=l[1])); i += 1; continue
        base = base_left(l.page); ind = l.left - base
        txt = plain(l.segs); first = l.segs[0]
        if l.fam.startswith("Arial") and l.size >= 30: i += 1; continue
        if l.fam.startswith("Arial") and l.size >= 22 and txt:
            blocks.append(dict(t="h2", text=txt)); i += 1; continue
        if l.fam.startswith("Arial") and l.size >= 18:
            j = i + 1; t = txt
            while j < n and not isinstance(lines[j], tuple) and lines[j].fam.startswith("Arial") and lines[j].size >= 18 and lines[j].top - lines[j-1].top < 30 and lines[j].page == l.page:
                t += " " + plain(lines[j].segs); j += 1
            blocks.append(dict(t="h3", text=t)); i = j; continue
        if l.fam.startswith("Arial") and l.size <= 15:
            j = i + 1; t = txt
            while j < n and not isinstance(lines[j], tuple) and lines[j].fam.startswith("Arial") and lines[j].size <= 15 and lines[j].top - lines[j-1].top < 28 and lines[j].page == l.page:
                t += " " + plain(lines[j].segs); j += 1
            blocks.append(dict(t="cap", text=t)); i = j; continue
        if txt in BOX_LABELS and l.size == 16:
            kind = BOX_LABELS[txt]; j = i + 1; body = []
            while j < n and not isinstance(lines[j], tuple) and lines[j].size == 16 and lines[j].fam.startswith("Georgia") and not txt_is_label(lines[j]):
                body.append(dict(line=lines[j], gap=(lines[j].top - lines[j-1].top) if not isinstance(lines[j-1], tuple) else 99)); j += 1
            paras = []; cur = []
            for b in body:
                if cur and b["gap"] > 24: paras.append(cur); cur = []
                cur.append(b["line"])
            if cur: paras.append(cur)
            blocks.append(dict(t="box", kind=kind, paras=[[s for ln in p for s in (ln.segs + [_sp()])] for p in paras]))
            i = j; continue
        if l.size == 16 and first.bold and txt.isupper() and txt not in BOX_LABELS and len(txt) < 40:
            report.append(f"UNKNOWN BOX LABEL: {txt}")
        if is_code(l):
            j = i; code = []; prev_top = None
            while j < n and not isinstance(lines[j], tuple) and is_code(lines[j]):
                ln = lines[j]
                if prev_top is not None and ln.top - prev_top > 27 and ln.page == lines[j-1].page: code.append("")
                code.append("".join(s.text for s in ln.segs).rstrip())
                prev_top = ln.top; j += 1
            blocks.append(dict(t="code", text="\n".join(code))); i = j; continue
        bullet_seg = first.text.strip() == "•" or re.fullmatch(r"\d+\.", first.text.strip())
        if bullet_seg and ind < 45:
            kind = "ul" if first.text.strip() == "•" else "ol"
            items = []; j = i
            while j < n and not isinstance(lines[j], tuple):
                ln = lines[j]; b2 = base_left(ln.page); f0 = ln.segs[0]
                if (f0.text.strip() == "•" or re.fullmatch(r"\d+\.", f0.text.strip())) and ln.left - b2 < 45:
                    items.append(list(ln.segs[1:])); j += 1
                elif items and ln.left - b2 >= 45 and not is_code(ln) and ln.top - lines[j-1].top < 26 and not ln.fam.startswith("Arial"):
                    items[-1] += [_sp()] + list(ln.segs); j += 1
                elif items and ln.left - b2 >= 45 and is_code(ln) and ln.top - lines[j-1].top < 26:
                    items[-1] += [_sp()] + list(ln.segs); j += 1
                else: break
            blocks.append(dict(t=kind, items=items)); i = j; continue
        # paragraph
        j = i + 1; segs = list(l.segs)
        while j < n and not isinstance(lines[j], tuple):
            ln = lines[j]; prev = lines[j-1]
            same_page = ln.page == prev.page
            if not same_page:
                endp = plain(prev.segs)[-1:] in ".:?!”)"
                if ln.top > 140 or endp or abs(ln.left - base_left(ln.page) - (l.left - base_left(l.page))) > 4: break
            if ln.fam.startswith("Arial") or is_code(ln): break
            if ln.size == 16 and l.size != 16: break
            if same_page and ln.top - prev.top > 25: break
            if _is_table_cand(ln): break
            bl = ln.segs[0]
            if (bl.text.strip() in ("•",) or re.fullmatch(r"\d+\.", bl.text.strip())) and (ln.left - base_left(ln.page)) < 45: break
            if txt_is_label(ln): break
            segs += [_sp()] + list(ln.segs); j += 1
        blocks.append(dict(t="p", segs=segs)); i = j
    return merge_tables(blocks)


# ---------- rendering ----------
def split_term(segs):
    name = []; k = 0
    while k < len(segs) and (segs[k].bold or not segs[k].text.strip()):
        name.append(segs[k]); k += 1
    nm = plain(name).rstrip(":").strip()
    return nm, segs[k:]


def render_box(b):
    kind = b["kind"]; paras = b["paras"]
    if kind == "key":
        segs = paras[0] if paras else []
        nm, rest = split_term(segs)
        extra = "".join(f"<p>{inline(p)}</p>" for p in paras[1:])
        return f'<div class="panel"><p><strong>Key term: {E(nm)}</strong></p><p>{inline(rest)}</p>{extra}</div>'
    body = "".join(f"<p>{inline(p)}</p>" for p in paras)
    if kind == "warn": return f'<div class="warning"><h3>Watch Out</h3>{body}</div>'
    if kind == "job": return f'<div class="success"><h3>On the Job</h3>{body}</div>'
    if kind == "plat": return f'<div class="panel"><h3>Other Platforms</h3>{body}</div>'
    return f'<div class="panel">{body}</div>'


def VIDEO_COMPANION():
    return ('<h3>Video Companion</h3>'
            '<p><strong>Before watching:</strong> Read the Week Outcome and the Stack &amp; Sip problem above. What do you already know about this topic?</p>'
            '<p><strong>While watching:</strong> Follow along with the code in the lesson, and note anything that surprises you.</p>'
            '<p><strong>After watching:</strong> Explain the big idea of this week in your own words.</p>')


def render_simple(blocks, ctx):
    out = []
    for b in blocks:
        t = b["t"]
        if t == "p": out.append(f"<p>{inline(b['segs'])}</p>")
        elif t in ("ul", "ol"): out.append(f"<{t}>" + "".join(f"<li><p>{inline(it)}</p></li>" for it in b["items"]) + f"</{t}>")
        elif t == "code": out.append(f"<pre><code>{E(b['text'])}</code></pre>")
        elif t == "box": out.append(render_box(b))
        elif t == "h3": out.append(f"<h3>{E(b['text'])}</h3>")
    return "".join(out)


def render(blocks, ctx):
    H = []; a = H.append
    i = 0; n = len(blocks); section = ""
    figs = ctx["figs"]
    while i < n and not (blocks[i]["t"] == "h2" and blocks[i]["text"] == "Lesson Opener"): i += 1
    while i < n:
        b = blocks[i]; t = b["t"]
        if t == "h2":
            txt = b["text"]
            if txt.startswith("Answers"): break
            section = txt
            if txt == "Lesson Opener":
                a("<h2>Week Outcome</h2>"); i += 1
                j = i
                while j < n and blocks[j]["t"] != "h2": j += 1
                seg = blocks[i:j]; why = None; extra = []
                for x in seg:
                    if x["t"] == "p":
                        s = plain(x["segs"])
                        if s.startswith("Why this matters"): why = x
                        elif s.startswith("You will be able to"): a("<p>By the end of this week, you should be able to:</p>")
                        elif s.startswith("Key terms in this lesson"): pass
                        else: extra.append(x)
                    elif x["t"] in ("ol", "ul"):
                        a("<ul>" + "".join(f"<li><p>{inline(it)}</p></li>" for it in x["items"]) + "</ul>")
                if why: a(f"<p>{inline(why['segs'])}</p>")
                for x in extra: a(f"<p>{inline(x['segs'])}</p>")
                i = j; continue
            if txt.startswith("The Stack"):
                a(f"<h2>{E(txt)}</h2>"); i += 1; j = i
                while j < n and blocks[j]["t"] != "h2": j += 1
                seg = blocks[i:j]; inner = []; q = None
                for x in seg:
                    if x["t"] == "p" and plain(x["segs"]).startswith("The question this lesson answers"):
                        q = x; continue
                    inner.append(x)
                a('<div class="panel scenario"><p>Business Scenario</p>' + render_simple(inner, ctx) + "</div>")
                if q:
                    s = inline(q["segs"]); s = re.sub(r"^<strong>The question this lesson answers:?</strong>:?\s*", "", s)
                    s = re.sub(r"^The question this lesson answers:?\s*", "", s)
                    a(f'<div class="success"><h3>The question this lesson answers</h3><p>{s}</p></div>')
                a(VIDEO_COMPANION()); i = j; continue
            a(f"<h2>{E(txt)}</h2>"); i += 1; continue
        if t == "h3":
            txt = b["text"]
            if txt.startswith("Check Yourself"):
                a(f"<h3>{E(txt)}</h3>"); i += 1; qn = 0
                while i < n and blocks[i]["t"] in ("ol",):
                    for it in blocks[i]["items"]:
                        qn += 1
                        a(f'<div class="question"><h3>Question {qn}</h3><p>{inline(it)}</p><div class="answer-space"></div></div>')
                    i += 1
                continue
            txt = re.sub(r"^TRY THIS", "Try This", txt)
            a(f"<h3>{E(txt)}</h3>"); i += 1; continue
        if t == "p":
            s = inline(b["segs"]); raw = plain(b["segs"])
            had_blank = "____" in raw
            if section.startswith("Lesson on a Page") and raw.startswith("The big idea"):
                s2 = re.sub(r"^<strong>The big idea:?</strong>:?\s*", "", s); s2 = re.sub(r"^The big idea:?\s*", "", s2)
                a(f'<div class="success"><h3>The big idea</h3><p>{s2}</p></div>'); i += 1; continue
            if section.startswith("Lesson on a Page") and raw.startswith("Remember"):
                s2 = re.sub(r"^<strong>Remember:?</strong>:?\s*", "", s); s2 = re.sub(r"^Remember:?\s*", "", s2)
                a(f'<div class="warning"><h3>Remember</h3><p>{s2}</p></div>'); i += 1; continue
            if s: a(f"<p>{s}</p>")
            if had_blank: a('<div class="question"><div class="answer-space"></div></div>')
            i += 1; continue
        if t in ("ul", "ol"):
            a(f"<{t}>" + "".join(f"<li><p>{inline(it)}</p></li>" for it in b["items"]) + f"</{t}>"); i += 1; continue
        if t == "code":
            a(f"<pre><code>{E(b['text'])}</code></pre>"); i += 1; continue
        if t == "table":
            def cell(c, th):
                return (f'<th colspan="1" rowspan="1" scope="col"><p>{inline(c)}</p></th>' if th else f'<td colspan="1" rowspan="1"><p>{inline(c)}</p></td>')
            a("<table><tbody>" + "".join("<tr>" + "".join(cell(c, ri == 0) for c in r) + "</tr>" for ri, r in enumerate(b["rows"])) + "</tbody></table>"); i += 1; continue
        if t == "box":
            a(render_box(b)); i += 1; continue
        if t == "img":
            nxt = blocks[i+1] if i + 1 < n else None
            cap = nxt["text"] if nxt and nxt["t"] == "cap" else "Figure"
            url = figs.get(b["im"]["src"])
            if url: a(f'<p><img src="{url}" alt="{E(cap)}" title="{E(cap)}" style="height:auto;width:100%;max-width:900px" /></p>')
            else: ctx["report"].append(f"image without URL on page {b['page']}")
            i += 1; continue
        if t == "cap":
            a(f"<p>{E(b['text'])}</p>"); i += 1; continue
        i += 1
    return "".join(H)


def convert(lesson, first, last, figs):
    xml = run_xml(first, last, f"lesson{lesson}")
    lines = lines_of(parse(xml))
    ordered = []; imgs = {}
    for it in lines:
        if isinstance(it, tuple): imgs.setdefault(it[1], []).append(it)
    for l in [x for x in lines if not isinstance(x, tuple)]:
        for im in sorted(imgs.get(l.page, []), key=lambda x: x[2]["top"]):
            if im[2]["top"] <= l.top and not im[2].get("_placed"):
                im[2]["_placed"] = True; ordered.append(im)
        ordered.append(l)
    for p, lst in imgs.items():
        for im in lst:
            if not im[2].get("_placed"): ordered.append(im)
    report = []
    blocks = parse_blocks(ordered, report)
    return render(blocks, dict(figs=figs, report=report)), blocks, report


if __name__ == "__main__":
    lesson, first, last = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3])
    figs = json.load(open(sys.argv[5])) if len(sys.argv) > 5 else {}
    h, blocks, report = convert(lesson, first, last, figs)
    open(sys.argv[4], "w").write(h)
    print(len(h), "chars;", len(blocks), "blocks;", "report:", report)
