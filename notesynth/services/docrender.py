"""
Download Centre files (11 Nov 2026): ONE list of blocks -> a PDF (PyMuPDF, already installed), a Word file
(python-docx) or Markdown (a ZIP with an images folder when there are pictures - a plain .md can't hold them).

Plain English: services/downloads.py decides WHAT goes in (and checks who may see it); this file only decides how it
looks in each format, so the three formats always carry exactly the same content.

Blocks:
  ("title", text, subtitle)  ("h1" | "h2" | "h3", text)  ("p", markdown-ish text)  ("li", text)
  ("img", jpeg bytes, caption)  ("dis", [(text, n students), ...])  ("answer", text[, important])  ("meta", text)
  ("private", text)  ("table", header, rows)
Text may use **bold** and *italic*; everything else is escaped (it can come from students).
"""
import html
import io
import re
import zipfile

# blocks: ("title", text, subtitle) ("h1"/"h2"/"h3", text) ("p", md) ("li", md) ("img", bytes, caption)
#         ("dis", [(text, n), (text, n)]) ("answer", text) ("meta", text) ("table", header, rows) ("private", md)

def _inline_html(t):
    t = html.escape(t)
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
    return re.sub(r"(?<!\*)\*(?!\s)(.+?)(?<!\s)\*(?!\*)", r"<i>\1</i>", t)

CSS = """
body{font-family:sans-serif;font-size:10.5pt;line-height:1.45;color:#1f2328}
h1{font-family:serif;font-size:20pt;margin:16pt 0 4pt;color:#1f2328}
h2{font-family:serif;font-size:15pt;margin:14pt 0 3pt;color:#2f6690}
h3{font-family:serif;font-size:12.5pt;margin:10pt 0 2pt}
p{margin:2pt 0}
li{margin:1pt 0}
.title{font-family:serif;font-size:26pt;font-weight:bold;margin:0}
.sub{color:#5d636b;font-size:10pt;margin:2pt 0 12pt}
.meta{color:#5d636b;font-size:9pt}
.dis{background-color:#fdf3c4;padding:4pt 6pt;margin:3pt 0}
.ans{background-color:#fff6dc;padding:5pt 7pt;margin:3pt 0 6pt 0}
.ans0{background-color:#f1f3f6;padding:5pt 7pt;margin:3pt 0 6pt 0}
.pv{color:#6b7280;font-style:italic}
.cap{color:#5d636b;font-size:9pt;font-style:italic}
table{border-collapse:collapse;margin:4pt 0}
td,th{border:1px solid #c9ced6;padding:3pt 6pt;font-size:9.5pt}
th{background-color:#eef1f5}
"""

def _label(important):
    """An answer marked important by the lecturer gets the star; others are plain answers."""
    return "★ Lecturer's answer (important)" if important else "Lecturer's answer"


def to_html(blocks, arch):
    out, in_list, n = [], False, 0
    for b in blocks:
        k = b[0]
        if k == "li":
            if not in_list: out.append("<ul>"); in_list = True
            out.append(f"<li>{_inline_html(b[1])}</li>"); continue
        if in_list: out.append("</ul>"); in_list = False
        if k == "title":
            out.append(f"<p class='title'>{html.escape(b[1])}</p><p class='sub'>{html.escape(b[2])}</p>")
        elif k in ("h1", "h2", "h3"):
            out.append(f"<{k}>{html.escape(b[1])}</{k}>")
        elif k == "p":
            out.append(f"<p>{_inline_html(b[1])}</p>")
        elif k == "private":
            out.append(f"<p class='pv'>[private] {_inline_html(b[1])}</p>")
        elif k == "meta":
            out.append(f"<p class='meta'>{_inline_html(b[1])}</p>")
        elif k == "img":
            n += 1; name = f"img{n}.jpg"; arch.add(b[1], name)
            out.append(f"<p><img src='{name}' width='300'/></p><p class='cap'>{html.escape(b[2])}</p>")
        elif k == "dis":
            out.append("<div class='dis'><b>Classmates disagree:</b><br/>" + "<br/>".join(
                f"• {html.escape(t)} <i>({c} student{'s' if c != 1 else ''})</i>" for t, c in b[1]) + "</div>")
        elif k == "answer":
            imp = len(b) > 2 and b[2]
            out.append(f"<div class='{'ans' if imp else 'ans0'}'><b>{_label(imp)}:</b> {_inline_html(b[1])}</div>")
        elif k == "table":
            out.append("<table><tr>" + "".join(f"<th>{html.escape(str(h))}</th>" for h in b[1]) + "</tr>" +
                       "".join("<tr>" + "".join(f"<td>{html.escape(str(c))}</td>" for c in r) + "</tr>" for r in b[2]) + "</table>")
    if in_list: out.append("</ul>")
    return "<html><body>" + "".join(out) + "</body></html>"

def pdf(blocks, footer):
    import pymupdf
    arch = pymupdf.Archive()
    story = pymupdf.Story(html=to_html(blocks, arch), user_css=CSS, archive=arch)
    buf = io.BytesIO(); w = pymupdf.DocumentWriter(buf)
    mb = pymupdf.paper_rect("a4"); where = mb + (54, 54, -54, -60)
    more = True
    while more:
        dev = w.begin_page(mb); more, _ = story.place(where); story.draw(dev); w.end_page()
    w.close()
    doc = pymupdf.open("pdf", buf.getvalue())
    for i, page in enumerate(doc):
        page.insert_text((54, mb.height - 30), f"{footer}   ·   page {i + 1} of {len(doc)}", fontsize=8, color=(.45, .47, .5))
    return doc.tobytes(deflate=True)

def _runs(par, md, italic=False, color=None):
    from docx.shared import RGBColor  # noqa: F401  (color objects come from word())
    for part in re.split(r"(\*\*.+?\*\*|(?<!\*)\*(?!\s).+?(?<!\s)\*(?!\*))", md):
        if not part: continue
        bold = part.startswith("**")
        it = part.startswith("*") and not bold
        r = par.add_run(part.strip("*") if (bold or it) else part)
        r.bold = bold or None; r.italic = it or italic or None
        if color: r.font.color.rgb = color

def word(blocks):
    import docx
    from docx.shared import Pt, Inches, RGBColor
    d = docx.Document()
    st = d.styles["Normal"]; st.font.name = "Calibri"; st.font.size = Pt(10.5)
    grey = RGBColor(0x5d, 0x63, 0x6b)
    for b in blocks:
        k = b[0]
        if k == "title":
            d.add_heading(b[1], 0); p = d.add_paragraph(); _runs(p, b[2], color=grey)
        elif k in ("h1", "h2", "h3"):
            d.add_heading(b[1], {"h1": 1, "h2": 2, "h3": 3}[k])
        elif k == "p":
            _runs(d.add_paragraph(), b[1])
        elif k == "li":
            _runs(d.add_paragraph(style="List Bullet"), b[1])
        elif k == "private":
            _runs(d.add_paragraph(), "[private] " + b[1], italic=True, color=grey)
        elif k == "meta":
            _runs(d.add_paragraph(), b[1], color=grey)
        elif k == "img":
            d.add_picture(io.BytesIO(b[1]), width=Inches(3.6)); p = d.add_paragraph(); _runs(p, b[2], italic=True, color=grey)
        elif k == "dis":
            p = d.add_paragraph(); r = p.add_run("Classmates disagree:"); r.bold = True
            for t, c in b[1]:
                q = d.add_paragraph(style="List Bullet"); _runs(q, f"{t} *({c} student{'s' if c != 1 else ''})*")
        elif k == "answer":
            imp = len(b) > 2 and b[2]
            p = d.add_paragraph(); r = p.add_run(_label(imp) + ": "); r.bold = True
            if imp:
                r.font.color.rgb = RGBColor(0x7a, 0x56, 0)
            _runs(p, b[1])
        elif k == "table":
            t = d.add_table(rows=1, cols=len(b[1])); t.style = "Light Grid Accent 1"
            for i, h in enumerate(b[1]): t.rows[0].cells[i].text = str(h)
            for r in b[2]:
                cells = t.add_row().cells
                for i, c in enumerate(r): cells[i].text = str(c)
    buf = io.BytesIO(); d.save(buf); return buf.getvalue()

def markdown(blocks, base):
    """Markdown text; with pictures, a ZIP of the .md and an images folder."""
    lines, imgs, n = [], {}, 0
    for b in blocks:
        k = b[0]
        if k == "title": lines += [f"# {b[1]}", f"*{b[2]}*", ""]
        elif k == "h1": lines += ["", f"# {b[1]}", ""]
        elif k == "h2": lines += ["", f"## {b[1]}", ""]
        elif k == "h3": lines += ["", f"### {b[1]}", ""]
        elif k == "p": lines += [b[1], ""]
        elif k == "li": lines.append(f"- {b[1]}")
        elif k == "private": lines += [f"> *[private]* {b[1]}", ""]
        elif k == "meta": lines += [f"*{b[1]}*", ""]
        elif k == "img":
            n += 1; name = f"images/picture-{n}.jpg"; imgs[name] = b[1]; lines += [f"![{b[2]}]({name})", f"*{b[2]}*", ""]
        elif k == "dis":
            lines.append("**Classmates disagree:**")
            lines += [f"- {t} *({c} student{'s' if c != 1 else ''})*" for t, c in b[1]]; lines.append("")
        elif k == "answer": lines += [f"> **{_label(len(b) > 2 and b[2])}:** {b[1]}", ""]
        elif k == "table":
            lines += ["| " + " | ".join(map(str, b[1])) + " |", "|" + "---|" * len(b[1])]
            lines += ["| " + " | ".join(map(str, r)) + " |" for r in b[2]]; lines.append("")
    md = "\n".join(lines).replace("\n\n\n", "\n\n")
    if not imgs:
        return md.encode(), f"{base}.md"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(f"{base}.md", md)
        for k, v in imgs.items(): z.writestr(k, v)
    return buf.getvalue(), f"{base} (Markdown).zip"
