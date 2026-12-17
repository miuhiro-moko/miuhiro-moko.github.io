import html
import re
from pathlib import Path

ROOT = Path(__file__).parent
SRC = ROOT / "_notes"
OUT = ROOT / "notes"
TEMPLATES = ROOT / "_templates"
LATEST = 3
NAME = re.compile(r"(\d+)-([a-z0-9]+(?:-[a-z0-9]+)*)")
BULLET = re.compile(r"(?:[-*]\s+|・)")
INLINE = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)|`([^`]+)`|(https?://[^\s<]+)")
LINK_ONLY = re.compile(r"\[[^\]]+\]\(https?://[^)\s]+\)")
SLOT = re.compile(r"^([ \t]*)\{\{(\w+)\}\}\n|\{\{(\w+)\}\}", re.M)


def link(url, label):
    return f'<a href="{url}" target="_blank" rel="noopener">{label}</a>'


def inline(text):
    def repl(m):
        label, url, code, bare = m.groups()
        if code is not None:
            return f"<code>{code}</code>"
        return link(url or bare, label or bare)

    return INLINE.sub(repl, html.escape(text))


def plain(text):
    return html.escape(INLINE.sub(lambda m: m.group(1) or m.group(3) or m.group(4), text))


def parse(path):
    m = NAME.fullmatch(path.stem)
    if not m or m.group(2) == "index":
        raise SystemExit(f"{path.name}: ファイル名は「番号-英小文字の名前.md」にしてください（例: 003-flash-attention.md）")
    lines = path.read_text(encoding="utf-8").splitlines()
    if not lines or not lines[0].startswith("# "):
        raise SystemExit(f"{path.name}: 1行目は「# タイトル」にしてください")
    url, meta, i = None, [], 1
    while i < len(lines) and lines[i].strip():
        line = lines[i].strip()
        if url is None and line.startswith(("http://", "https://")):
            url = line
        else:
            meta.append(line)
        i += 1
    body = [line.strip() for line in lines[i:]]
    summary = next((line for line in body if line and not line.startswith("#") and not BULLET.match(line)), "")
    return {
        "num": int(m.group(1)),
        "slug": m.group(2),
        "title": lines[0][2:].strip(),
        "url": url,
        "meta": meta,
        "body": body,
        "summary": summary,
    }


def render_body(lines):
    out, items = [], []

    def flush():
        if items:
            out.append("<ul>")
            out.extend(f"  <li>{item}</li>" for item in items)
            out.append("</ul>")
            items.clear()

    for line in lines:
        bullet = BULLET.match(line)
        if bullet:
            items.append(inline(line[bullet.end():]))
            continue
        flush()
        if line.startswith("## "):
            out.append(f"<h2>{inline(line[3:])}</h2>")
        elif line:
            out.append(f"<p>{inline(line)}</p>")
    flush()
    return out


def fill(template, values):
    def repl(m):
        indent, block, key = m.groups()
        if block:
            return "".join(f"{indent}{line}\n" if line else "\n" for line in values[block])
        return values[key]

    return SLOT.sub(repl, template)


def note_page(note, older, newer, template):
    title = html.escape(note["title"])
    article = [f"<h1>{link(html.escape(note['url']), title) if note['url'] else title}</h1>"]
    if note["meta"]:
        article.append(f'<p class="note-meta">{" · ".join(inline(m) for m in note["meta"])}</p>')
    article += render_body(note["body"])
    pager = []
    if older or newer:
        pager.append('<nav class="note-pager">')
        if older:
            pager.append(f'  <a class="older" href="{older["slug"]}.html"><span>← 前のメモ</span>{html.escape(older["title"])}</a>')
        if newer:
            pager.append(f'  <a class="newer" href="{newer["slug"]}.html"><span>次のメモ →</span>{html.escape(newer["title"])}</a>')
        pager.append("</nav>")
    return fill(template, {"title": title, "description": plain(note["summary"]), "article": article, "pager": pager})


def index_item(note):
    parts = [f'<span class="title">{html.escape(note["title"])}</span>']
    if note["summary"]:
        parts.append(f'<span class="desc">{plain(note["summary"])}</span>')
    meta = [plain(m) for m in note["meta"] if not LINK_ONLY.fullmatch(m)]
    if meta:
        parts.append(f'<span class="where">{" · ".join(meta)}</span>')
    return [f'<li><a href="{note["slug"]}.html">', *(f"  {p}" for p in parts), "</a></li>"]


def inject(path, name, lines):
    pattern = re.compile(rf"^([ \t]*)<!-- {name} -->\n.*?^[ \t]*<!-- /{name} -->", re.S | re.M)

    def repl(m):
        indent = m.group(1)
        inner = "".join(f"{indent}{line}\n" for line in lines)
        return f"{indent}<!-- {name} -->\n{inner}{indent}<!-- /{name} -->"

    text, count = pattern.subn(repl, path.read_text(encoding="utf-8"))
    if count != 1:
        raise SystemExit(f"{path.name} に <!-- {name} --> と <!-- /{name} --> が見つかりません")
    path.write_text(text, encoding="utf-8")


def main():
    notes = sorted((parse(p) for p in SRC.glob("*.md")), key=lambda n: (n["num"], n["slug"]), reverse=True)
    slugs = [n["slug"] for n in notes]
    dup = sorted({s for s in slugs if slugs.count(s) > 1})
    if dup:
        raise SystemExit(f"同じ名前のメモが複数あります: {', '.join(dup)}")

    note_tpl = (TEMPLATES / "note.html").read_text(encoding="utf-8")
    index_tpl = (TEMPLATES / "notes-index.html").read_text(encoding="utf-8")
    pages = {"index.html": fill(index_tpl, {"items": [line for n in notes for line in index_item(n)]})}
    for i, note in enumerate(notes):
        newer = notes[i - 1] if i > 0 else None
        older = notes[i + 1] if i + 1 < len(notes) else None
        pages[f"{note['slug']}.html"] = note_page(note, older, newer, note_tpl)

    OUT.mkdir(exist_ok=True)
    for old in OUT.glob("*.html"):
        if old.name not in pages:
            old.unlink()
    for name, text in pages.items():
        (OUT / name).write_text(text, encoding="utf-8")

    latest = [f'<li><a href="notes/{n["slug"]}.html">{html.escape(n["title"])}</a></li>' for n in notes[:LATEST]]
    inject(ROOT / "index.html", "latest-notes", latest)
    print(f"{len(notes)} 件のメモを notes/ に書き出しました")


if __name__ == "__main__":
    main()
