"""Parse pdftohtml -xml output into logical lines with inline styling (ACE Tech textbook PDFs)."""
import re, html, subprocess, os, sys

PDF = os.environ.get("BOOK_PDF", "book.pdf")                 # the textbook PDF to convert
WORK = os.environ.get("BOOK_WORK", "/tmp/ace-book-work")      # scratch folder for pdftohtml output
os.makedirs(WORK, exist_ok=True)
PAGE_BASE = {}      # page number -> left margin of the page's body text


def run_xml(first, last, tag):
    out = f"{WORK}/{tag}"
    if not os.path.exists(out + ".xml"):
        subprocess.run(["pdftohtml", "-xml", "-f", str(first), "-l", str(last), "-nodrm", PDF, out], capture_output=True)
    return open(out + ".xml", encoding="utf-8").read()


class Seg:
    __slots__ = ("text", "bold", "ital", "mono", "left", "size", "fam", "top", "w", "brk")
    def __repr__(self): return f"Seg({self.text!r},{self.left},{self.size},{self.fam})"


class Line:
    def __init__(self, segs, top, page):
        self.segs = sorted(segs, key=lambda s: s.left)
        self.top = top; self.page = page
    @property
    def left(self): return self.segs[0].left if self.segs else 0
    @property
    def text(self): return "".join(s.text for s in self.segs)
    @property
    def fam(self): return self.segs[0].fam
    @property
    def size(self): return self.segs[0].size
    def __repr__(self): return f"L[{self.page}:{self.top} l={self.left} {self.fam}{self.size}] {self.text[:90]!r}"


_WORDS = {}
def bbox_words(first, last):
    key = (first, last)
    if key in _WORDS: return _WORDS[key]
    r = subprocess.run(["pdftotext", "-bbox", "-f", str(first), "-l", str(last), PDF, "-"], capture_output=True, text=True)
    pages = {}; cur = None
    for line in r.stdout.splitlines():
        m = re.match(r'\s*<page width="([\d.]+)" height="([\d.]+)"', line)
        if m: cur = []; pages[len(pages) + first] = (float(m.group(1)), cur); continue
        m = re.match(r'\s*<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(.*)</word>', line)
        if m and cur is not None:
            cur.append((float(m.group(1)), float(m.group(2)), float(m.group(3)), float(m.group(4)), html.unescape(m.group(5))))
    _WORDS[key] = pages
    return pages


def split_by_words(s, words, scale):
    """split a text run at real horizontal gaps (> 14 xml px) using pdftotext word boxes"""
    if s.mono or " " not in s.text.strip(): return [s]
    cand = [w for w in words if abs(w[1] * scale - s.top) < 10 and w[0] * scale >= s.left - 3 and w[2] * scale <= s.left + s.w + 3]
    cand.sort(key=lambda w: w[0])
    toks = s.text.split()
    if len(cand) != len(toks) or len(toks) < 2: return [s]
    cuts = [k for k in range(1, len(cand)) if (cand[k][0] - cand[k-1][2]) * scale > 14]
    if not cuts: return [s]
    pieces = []; prev = 0
    for k in cuts + [len(toks)]:
        pieces.append((prev, k)); prev = k
    out = []
    for idx, (a, b) in enumerate(pieces):
        n = Seg(); n.text = " ".join(toks[a:b]) + " "; n.bold = s.bold; n.ital = s.ital; n.mono = False
        n.size = s.size; n.fam = s.fam; n.top = s.top
        n.left = int(cand[a][0] * scale); n.w = int((cand[b-1][2] - cand[a][0]) * scale); n.brk = idx > 0
        out.append(n)
    return out


def split_cols(s):
    """pdftohtml merges table cells into one text run separated by 2+ spaces; split them again."""
    t = s.text
    if s.mono or not re.search(r"\S {2,}\S", t.strip(" ")): return [s]
    avg = s.w / max(len(t), 1)
    out = []
    for m in re.finditer(r"(\S(?:.*?\S)?)(?: {2,}|\s*$)", t):
        piece = m.group(1)
        n = Seg(); n.text = piece + " "; n.bold = s.bold; n.ital = s.ital; n.mono = False; n.size = s.size; n.fam = s.fam; n.top = s.top
        n.left = int(s.left + m.start(1) * avg); n.w = int(len(piece) * avg); n.brk = bool(out)
        out.append(n)
    return out or [s]


def parse(xml):
    fonts = {}
    for m in re.finditer(r'<fontspec id="(\d+)" size="(\d+)" family="([^"]*)"', xml):
        fonts[m.group(1)] = (int(m.group(2)), m.group(3).split("+")[-1])
    pages = []
    pnums = [int(x) for x in re.findall(r'<page number="(\d+)"', xml)]
    bw = bbox_words(min(pnums), max(pnums)) if pnums else {}
    for pm in re.finditer(r'<page number="(\d+)"[^>]*height="(\d+)" width="(\d+)">(.*?)</page>', xml, re.S):
        pno = int(pm.group(1)); body = pm.group(4)
        pw = bw.get(pno); scale = (int(pm.group(3)) / pw[0]) if pw else 1.0; pwords = pw[1] if pw else []
        items = []; images = []
        for im in re.finditer(r'<image top="(-?\d+)" left="(-?\d+)" width="(\d+)" height="(\d+)" src="([^"]+)"', body):
            images.append(dict(top=int(im.group(1)), left=int(im.group(2)), w=int(im.group(3)), h=int(im.group(4)), src=im.group(5)))
        for m in re.finditer(r'<text top="(-?\d+)" left="(-?\d+)" width="(\d+)" height="(\d+)" font="(\d+)">(.*?)</text>', body, re.S):
            top, left, w, h, fid, inner = int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4)), m.group(5), m.group(6)
            size, fam = fonts[fid]
            bold = "<b>" in inner or "Bold" in fam
            ital = "<i>" in inner
            raw = html.unescape(re.sub(r"<[^>]+>", "", inner)).replace("\u00a0", " ").replace("\u2002", " ").replace("\u2003", " ").replace("\u2009", " ")
            s = Seg(); s.text = raw; s.bold = bold; s.ital = ital; s.mono = fam.startswith("Consolas")
            s.left = left; s.size = size; s.fam = fam.replace("MT", ""); s.top = top; s.w = w; s.brk = False
            for piece in split_cols(s):
                items.extend(split_by_words(piece, pwords, scale) if not piece.brk else [piece])
        for sg in items:   # correct run lefts using true word positions
            toks = sg.text.split()
            if not toks: continue
            c = [w for w in pwords if w[4] == toks[0] and abs(w[1] * scale - sg.top) < 10 and abs(w[0] * scale - sg.left) <= 40]
            if c:
                best = min(c, key=lambda w: abs(w[0] * scale - sg.left))
                sg.left = int(best[0] * scale)
        pages.append((pno, items, images))
    return pages


def lines_of(pages):
    """Cluster segments of every page into lines (top proximity); drop running header/footer."""
    out = []
    for pno, items, images in pages:
        items = [s for s in items if s.text != ""]
        keep = []
        for s in items:
            if s.text.strip().startswith("ACE Tech Developer Academy") and s.top < 120: continue
            if re.fullmatch(r"\s*\d{1,3}\s*", s.text) and s.top > 960: continue
            keep.append(s)
        body = [s.left for s in keep if s.size in (16, 17, 19, 23) and s.text.strip()]
        if body:
            # margin = most common of the smaller lefts (body text starts at the margin)
            lo = sorted(body)[: max(5, len(body) // 4)]
            PAGE_BASE[pno] = max(set(lo), key=lo.count)
        keep.sort(key=lambda s: (s.top, s.left))
        cur = []; cur_top = None; grouped = []
        for s in keep:
            if cur and abs(s.top - cur_top) <= 9: cur.append(s)
            else:
                if cur: grouped.append((cur_top, cur))
                cur = [s]; cur_top = s.top
        if cur: grouped.append((cur_top, cur))
        for top, segs in grouped:
            if not "".join(x.text for x in segs).strip(): continue
            out.append(Line(segs, top, pno))
        for im in images: out.append(("IMG", pno, im))
    return out
