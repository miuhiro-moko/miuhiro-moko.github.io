import html
import re
from pathlib import Path

ROOT = Path(__file__).parent
LATEST = 3
NAME = re.compile(r"(\d+)-(.+)")
BULLET = re.compile(r"(?:[-*]\s+|・)")
INLINE = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)|`([^`]+)`|(https?://[^\s<]+)")


def link(url, label):
    return f'<a href="{url}" target="_blank" rel="noopener">{label}</a>'


def inline(text):
    def repl(m):
        label, url, code, bare = m.groups()
        if code is not None:
            return f"<code>{code}</code>"
        return link(url or bare, label or bare)

    return INLINE.sub(repl, html.escape(text))


def parse(path):
    m = NAME.fullmatch(path.stem)
    if not m:
        raise SystemExit(f"{path.name}: ファイル名は「番号-名前.md」にしてください（例: 002-flash-attention.md）")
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
    return {
        "num": int(m.group(1)),
        "id": m.group(2),
        "title": lines[0][2:].strip(),
        "url": url,
        "meta": meta,
        "body": lines[i:],
    }


def body(lines):
    out, items = [], []

    def flush():
        if items:
            out.append("<ul>")
            out.extend(f"  <li>{item}</li>" for item in items)
            out.append("</ul>")
            items.clear()

    for raw in lines:
        line = raw.strip()
        bullet = BULLET.match(line)
        if bullet:
            items.append(inline(line[bullet.end():]))
            continue
        flush()
        if line.startswith("## "):
            out.append(f"<h3>{inline(line[3:])}</h3>")
        elif line:
            out.append(f"<p>{inline(line)}</p>")
    flush()
    return out


def article(note):
    title = html.escape(note["title"])
    if note["url"]:
        title = link(html.escape(note["url"]), title)
    out = [f'<article class="note" id="{note["id"]}">', f"  <h2>{title}</h2>"]
    if note["meta"]:
        out.append(f'  <p class="note-meta">{" · ".join(inline(m) for m in note["meta"])}</p>')
    out += [f"  {line}" for line in body(note["body"])]
    out.append("</article>")
    return out


def inject(path, name, lines):
    pattern = re.compile(rf"^([ \t]*)<!-- {name} -->\n.*?^[ \t]*<!-- /{name} -->", re.S | re.M)

    def repl(m):
        indent = m.group(1)
        inner = "".join(f"{indent}{line}\n" if line else "\n" for line in lines)
        return f"{indent}<!-- {name} -->\n{inner}{indent}<!-- /{name} -->"

    text, count = pattern.subn(repl, path.read_text(encoding="utf-8"))
    if count != 1:
        raise SystemExit(f"{path.name} に <!-- {name} --> と <!-- /{name} --> が見つかりません")
    path.write_text(text, encoding="utf-8")


def main():
    notes = sorted((parse(p) for p in (ROOT / "_notes").glob("*.md")), key=lambda n: n["num"], reverse=True)
    full = []
    for note in notes:
        if full:
            full.append("")
        full += article(note)
    latest = [f'<li><a href="notes.html#{n["id"]}">{html.escape(n["title"])}</a></li>' for n in notes[:LATEST]]
    inject(ROOT / "notes.html", "notes", full)
    inject(ROOT / "index.html", "latest-notes", latest)
    print(f"{len(notes)} 件のメモを書き出しました")


if __name__ == "__main__":
    main()
