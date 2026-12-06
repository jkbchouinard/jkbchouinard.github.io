#!/usr/bin/env python3
"""Static site builder: content/ + templates/ + static/ + root/ -> _site/

  python build.py                 build
  python build.py --drafts        build, including drafts
  python build.py serve           build, then serve at localhost:8000 (add --drafts for drafts)
  python build.py new post "T"    start a blog post
  python build.py new page "T"    start a page
"""
import datetime as dt
import functools
import hashlib
import html
import http.server
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT, CONTENT = ROOT / "_site", ROOT / "content"
KINDS = ("technical", "non-technical")      # every post is one of these


def slugify(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def new(kind, title):
    today = dt.date.today().isoformat()
    tpl = (ROOT / "templates/new" / f"{kind}.md").read_text()
    name = f"blog/{today}-{slugify(title)}.md" if kind == "post" else f"{slugify(title)}.md"
    path = CONTENT / name
    if path.exists():
        sys.exit(f"{path} already exists")
    path.write_text(tpl.replace("__TITLE__", json.dumps(title)).replace("__DATE__", today))
    print(path)


# ---------------------------------------------------------------- markdown

def make_markdown():
    from latex2mathml.converter import convert
    from markdown_it import MarkdownIt
    from mdit_py_plugins.dollarmath import dollarmath_plugin
    from mdit_py_plugins.footnote import footnote_plugin

    def math(src, opts):
        return convert(src, display="block" if opts["display_mode"] else "inline")

    # typographer: curly quotes, -- and --- as en and em dashes, ... as an ellipsis (never inside code)
    md = MarkdownIt("commonmark", {"html": True, "typographer": True})
    md.enable(["table", "strikethrough", "replacements", "smartquotes"])
    md.use(dollarmath_plugin, renderer=math, double_inline=True).use(footnote_plugin)
    plain = md.renderer.rules.get("fence", md.renderer.fence)

    def fence(tokens, i, options, env):
        tok = tokens[i]
        m = re.match(r"python\s*\{(.*)\}\s*$", tok.info.strip())
        words = re.findall(r'(\w+)(?:=(?:"([^"]*)"|(\S+)))?', m.group(1)) if m else []
        attrs = {k: (a or b or True) for k, a, b in words}
        if "live" not in attrs:
            return plain(tokens, i, options, env)
        n = env["cells"] = env.get("cells", -1) + 1
        cols, rows = int(attrs.get("cols", 80)), int(attrs.get("rows", 24))
        detail = float(attrs.get("detail", 0))      # 0: let the plot decide
        setup = "setup" in attrs
        alt = html.escape(str(attrs.get("alt", "Plot drawn with text characters")), quote=True)
        plot = "" if setup else (
            f'<pre class="plot" role="img" aria-label="{alt}"></pre><div class="controls"></div>')
        view = "" if setup else '<button class="view" type="button" hidden></button>'
        return (
            f'<figure class="cell" data-cell="{n}" data-setup="{int(setup)}" data-cols="{cols}" '
            f'data-rows="{rows}" data-detail="{detail}" style="--cols:{cols};--rows:{rows}">{plot}'
            f'<pre class="error" role="alert" hidden></pre>'
            f'{view}<details><summary>[{"Setup" if setup else "Source"}]</summary>'
            f'<pre class="src"><code>{html.escape(tok.content)}</code></pre></details></figure>\n')

    md.renderer.rules["fence"] = fence
    return md


def read_page(path, md):
    import yaml
    text = path.read_text()
    meta = {}
    if m := re.match(r"---\n(.*?)\n---\n", text, re.S):
        meta, text = yaml.safe_load(m.group(1)) or {}, text[m.end():]
    env = {}
    page = {"title": path.stem, **meta, "body": md.render(text, env)}
    page["live"] = "cells" in env
    # Titles and descriptions may use inline Markdown (*Trolls*): HTML for headings and lists,
    # plain text for <title>, meta tags and the feed.
    page["title_html"] = md.renderInline(str(page["title"]))
    page["title"] = plain(page["title_html"])
    if "description" in page:
        page["description"] = plain(md.renderInline(str(page["description"])))
    return page


def plain(fragment):
    return html.unescape(re.sub(r"<[^>]+>", "", fragment))


# ------------------------------------------------------------ publications

SYMBOLS = {r"\textdagger": "†", r"\dagger": "†", r"\&": "&amp;", r"\%": "%", r"\_": "_", r"\#": "#"}


def tex(s):
    """The small LaTeX subset used in the .bib file -> HTML."""
    arg = r"\{((?:[^{}]|\{[^{}]*\})*)\}"   # one level of nesting; the loop unwinds the rest
    s = html.escape(s.replace(r"\&", "&"), quote=False)
    s = re.sub(r"\\noop\s*\{[^{}]*\}", "", s)
    s = re.sub(r"\\href\s*\{[^{}]*\}", "", s)
    for k, v in SYMBOLS.items():
        s = s.replace(k, v)
    for cmd, tag in [("textbf", "b"), ("textsuperscript", "sup"), ("emph", "em"), ("textit", "em")]:
        prev = None
        while prev != s:
            prev, s = s, re.sub(rf"\\{cmd}\s*{arg}", rf"<{tag}>\1</{tag}>", s)
    s = re.sub(r"[{}]", "", s).replace("---", "—").replace("--", "–").replace("~", " ")
    return re.sub(r"</b><b>", "", s).strip()


def split_top(s, sep):
    """Split on a regex, ignoring matches inside braces."""
    parts, last = [], 0
    for m in re.finditer(sep, s):
        if s[:m.start()].count("{") == s[:m.start()].count("}"):
            parts.append(s[last:m.start()])
            last = m.end()
    return [p.strip() for p in parts + [s[last:]]]


def author(name):
    """'Last, First' -> 'First Last', keeping bold and moving */† marks to the end."""
    bits = [b for b in split_top(name, ",") if b]
    out = tex(" ".join(bits[1:] + bits[:1]))
    sup = re.findall(r"<sup>(.*?)</sup>", out)
    star = "*" if "*" in out else ""
    out = re.sub(r"<sup>.*?</sup>", "", out).replace("*", "").replace("<b></b>", "")
    out = re.sub(r"</b>(\s*)<b>", r"\1", out).strip()
    marks = star + "".join(sup)
    return out + (f"<sup>{marks}</sup>" if marks else "")


def tidy_keywords(kws, site):
    """Trim, fix spellings from site.yml, drop repeats, sort."""
    aliases = {k.lower(): v for k, v in (site.get("keyword_aliases") or {}).items()}
    return sorted({aliases.get(k.lower(), k) for k in (str(k).strip() for k in kws) if k}, key=str.lower)


def load_publications(path, site):
    import bibtexparser
    parser = bibtexparser.bparser.BibTexParser(common_strings=True, ignore_nonstandard_types=False)
    entries = bibtexparser.loads(path.read_text(), parser).entries
    raw = {e["ID"]: e for e in entries}
    pubs = []
    for e in entries:
        date = (e.get("date") or e.get("year") or "").strip("{} ")
        year = date[:4]
        href = re.search(r"\\href\s*\{([^{}]*)\}", e.get("title", ""))
        link = href.group(1) if href else e.get("url") or (
            "https://doi.org/" + e["doi"] if "doi" in e else "")
        noop = re.search(r"\\noop\s*\{(\w+)\}", e.get("author", ""))
        venue = e.get("booktitle") or e.get("journal") or e.get("institution") or ""
        detail = [tex(venue)] if venue else []
        if e.get("volume"):
            detail.append("vol. " + tex(e["volume"]))
        if e.get("number"):
            detail.append(("" if e["ENTRYTYPE"] == "techreport" else "no. ") + tex(e["number"]))
        if e.get("pages"):
            detail.append("pp. " + tex(e["pages"]))
        kws = re.split(r"[,;]", e.get("keywords") or e.get("keyword") or "")
        pubs.append({
            "id": e["ID"], "year": year, "title": tex(e["title"]), "link": link,
            "authors": ", ".join(author(a) for a in split_top(re.sub(r"\s+", " ", e["author"]), r"\s+and\s+")),
            "detail": ", ".join(detail), "note": tex(e.get("note", "")),
            "keywords": tidy_keywords(kws, site),
            "abstract": tex(e.get("abstract", "")), "bibtex": clean_bibtex(raw[e["ID"]], link),
            "sort": (-int(year or 0), noop.group(1) if noop else "~"),
        })
    return sorted(pubs, key=lambda p: p["sort"])


def clean_bibtex(e, link):
    """BibTeX for readers to copy, without the CV formatting commands."""
    def plain(s):
        return html.unescape(re.sub(r"<[^>]+>", "", tex(s))).replace("*", "").replace("†", "").replace("–", "--")
    def names(s):
        people = split_top(re.sub(r"\s+", " ", s), r"\s+and\s+")
        return " and ".join(", ".join(plain(b) for b in split_top(p, ",") if b) for p in people)
    skip = {"ID", "ENTRYTYPE", "keywords", "keyword", "abstract"}
    f = {k: names(v) if k == "author" else plain(v) for k, v in e.items() if k not in skip}
    if link and "url" not in f:
        f["url"] = link
    order = ["author", "title"] + sorted(k for k in f if k not in ("author", "title"))
    body = ",\n".join(f"  {k} = {{{f[k]}}}" for k in order if k in f)
    return f"@{e['ENTRYTYPE']}{{{e['ID']},\n{body}\n}}"


# ------------------------------------------------------------------- build

def build(drafts=False):
    import yaml
    from jinja2 import Environment, FileSystemLoader, StrictUndefined
    site = yaml.safe_load((ROOT / "site.yml").read_text())
    md = make_markdown()
    j2 = Environment(loader=FileSystemLoader(ROOT / "templates"), undefined=StrictUndefined,
                     autoescape=True, trim_blocks=True, lstrip_blocks=True)
    if OUT.exists():
        shutil.rmtree(OUT)
    shutil.copytree(ROOT / "static", OUT / "static", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(ROOT / "root", OUT, dirs_exist_ok=True)     # robots.txt, .well-known/, ... as is

    # Added to asset URLs as ?v=..., so browsers fetch new files as soon as any of them changes.
    digest = hashlib.sha256()
    for f in sorted((ROOT / "static").rglob("*")):
        if f.suffix in (".css", ".js", ".py", ".bin"):
            digest.update(f.read_bytes())
    version = digest.hexdigest()[:10]

    posts = []
    for p in sorted(CONTENT.glob("blog/*.md")):
        post = read_page(p, md)
        if post.get("draft") and not drafts:
            continue
        m = re.match(r"(\d{4}-\d\d-\d\d)-(.+)", p.stem)
        post["date"] = str(post.get("date") or (m and m.group(1)) or sys.exit(f"{p}: no date"))
        post["url"] = f"/blog/{m.group(2) if m else p.stem}/"
        post.setdefault("template", "post.html")
        if post.get("kind") not in KINDS:
            sys.exit(f"{p}: set 'kind' to one of: {', '.join(KINDS)}")
        post["keywords"] = tidy_keywords(post.get("keywords") or [], site)
        posts.append(post)
    posts.sort(key=lambda p: p["date"], reverse=True)

    cv = CONTENT / "cv" / "cv.pdf"
    cv_pages = []
    if cv.exists():
        (OUT / "cv").mkdir()
        shutil.copy(cv, OUT / "cv" / "cv.pdf")
        info = subprocess.run(["pdfinfo", cv], capture_output=True, text=True, check=True).stdout
        for n in range(1, int(re.search(r"Pages:\s+(\d+)", info).group(1)) + 1):
            subprocess.run(["pdftocairo", "-svg", "-f", str(n), "-l", str(n), cv,
                            OUT / "cv" / f"page-{n}.svg"], check=True)
            cv_pages.append(f"/cv/page-{n}.svg")

    pages = []
    for p in sorted(CONTENT.glob("*.md")):
        page = read_page(p, md)
        if page.get("draft") and not drafts:
            continue
        if page.get("template") == "cv.html" and not cv_pages:
            print("note: content/cv/cv.pdf not found, leaving out the CV page")
            continue
        page["url"] = "/" if p.stem == "index" else "/404.html" if p.stem == "404" else f"/{p.stem}/"
        page.setdefault("template", "page.html")
        pages.append(page)

    pubs = load_publications(CONTENT / "publications.bib", site)
    photo = next(iter(sorted((ROOT / "static").glob("photo.*"))), None)
    ctx = dict(v=version, site=site, posts=posts, pubs=pubs, cv_pages=cv_pages,
               keywords=sorted({k for p in pubs for k in p["keywords"]}),
               kinds=KINDS, post_keywords=sorted({k for p in posts for k in p["keywords"]}, key=str.lower),
               photo=f"/static/{photo.name}" if photo else "",
               nav=sorted((p for p in pages if p.get("nav")), key=lambda p: p["nav"]),
               year=dt.date.today().year)
    for page in pages + posts:
        want = page.get("packages") or []
        if bad := [w for w in want if w not in site["packages"]]:
            sys.exit(f"{page['url']}: add {bad} to packages in site.yml")
        page["config"] = {"v": version, "pyodide": site["pyodide"], "packages": [site["packages"][w] for w in want]}
        path = OUT / page["url"].strip("/")
        path = path if path.suffix == ".html" else path / "index.html"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(j2.get_template(page["template"]).render(page=page, **ctx))
    (OUT / "feed.xml").write_text(j2.get_template("feed.xml").render(**ctx))
    (OUT / ".nojekyll").touch()
    print(f"built {len(pages)} pages, {len(posts)} posts, {len(pubs)} publications")


if __name__ == "__main__":
    args = sys.argv[1:]
    if args[:1] == ["new"] and len(args) == 3 and args[1] in ("post", "page"):
        new(args[1], args[2])
    elif args in (["serve"], ["serve", "--drafts"], ["--drafts", "serve"]):
        build(drafts="--drafts" in args)
        handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(OUT))
        print("http://localhost:8000")
        http.server.ThreadingHTTPServer(("127.0.0.1", 8000), handler).serve_forever()
    elif args in ([], ["--drafts"]):
        build(drafts=bool(args))
    else:
        sys.exit(__doc__)
