#!/usr/bin/env python3
"""Search-engine post-processing for the built book. Run after `mdbook build`:

    python3 scripts/seo.py [book-dir]

mdBook gives every page the same meta description and no canonical URL,
social tags, structured data or sitemap. This script fixes that in place:

1. Per-page <title> (site name appended when it fits in ~60 characters)
   and meta description from seo/pages.json, falling back
   to the page's H1 and first paragraph.
2. Canonical URL, Open Graph and Twitter card tags, author.
3. JSON-LD: Book + WebSite on the landing page; TechArticle + BreadcrumbList
   on every chapter.
4. noindex on print.html (the whole book on one page, a duplicate of every
   chapter), 404.html and toc.html; print.html opens the print dialog only
   when reached from the book's own printer button.
5. sitemap.xml (lastmod from git history), sitemap.txt (the same URLs, one
   per line), robots.txt and llms.txt.

Standard library only, so it runs on the CI image and on Python 3.9 locally.
"""
import html
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone

BASE_URL = os.environ.get(
    "SEO_BASE_URL", "https://dnakhoa.github.io/everything-data-structures/"
)
SITE_NAME = "Everything Data Structures"
AUTHOR = {"@type": "Person", "name": "Ngoc Anh Khoa Doan", "url": "https://github.com/dnakhoa"}
LICENSE = "https://creativecommons.org/licenses/by/4.0/"
# Bump ?v= whenever og-card.png changes: social sites cache preview images by URL.
OG_IMAGE = BASE_URL + "images/og-card.png?v=2"
NOINDEX = {"print.html", "404.html", "toc.html"}
# Search-engine ownership files (src/google<hex>.html) must be served byte for byte.
VERIFICATION = re.compile(r"^google[0-9a-f]+\.html$")
# Google shows about 60 characters of a title; the site suffix is added only when it fits.
SERP_TITLE_MAX = 60
SUFFIX = f" | {SITE_NAME}"
VOLUMES = {
    "volume-1": "Volume I: Foundations and Fundamentals",
    "volume-2": "Volume II: Advanced Structures and Algorithms",
    "volume-3": "Volume III: Specialized and Modern Structures",
    "volume-4": "Volume IV: Competitive Programming and Research-Grade Structures",
    "volume-5": "Volume V: Network and System Design Data Structures",
    "volume-6": "Volume VI: AI Systems as Data Structure Composition",
    "appendices": "Appendices",
}

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def strip_tags(s):
    s = re.sub(r"<[^>]+>", "", s)
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def clip(s, n=158):
    if len(s) <= n:
        return s
    cut = s[:n].rsplit(" ", 1)[0].rstrip(",;:")
    return cut + "..."


def main_html(doc):
    m = re.search(r"<main>(.*?)</main>", doc, re.S)
    return m.group(1) if m else doc


def first_h1(doc):
    m = re.search(r"<h1[^>]*>(.*?)</h1>", main_html(doc), re.S)
    return strip_tags(m.group(1)) if m else None


def first_paragraph(doc):
    for m in re.finditer(r"<p>(.*?)</p>", main_html(doc), re.S):
        text = strip_tags(m.group(1))
        if len(text) > 60 and not text.startswith(("By ", "Five volumes", "Six volumes")):
            return text
    return None


def git_lastmod(rel_html):
    """Last commit date of the Markdown source behind an output page."""
    src = os.path.join("src", rel_html[:-5] + ".md")
    if not os.path.exists(os.path.join(ROOT, src)):
        return None
    try:
        out = subprocess.run(
            ["git", "-C", ROOT, "log", "-1", "--format=%cI", "--", src],
            capture_output=True, text=True, check=False,
        ).stdout.strip()
        return out or None
    except OSError:
        return None


def attr(s):
    return html.escape(s, quote=True)


def head_tags(rel, title, desc, h1, lastmod):
    url = BASE_URL + ("" if rel == "index.html" else rel)
    is_home = rel == "index.html"
    tags = [
        f'<link rel="canonical" href="{attr(url)}">',
        f'<meta name="author" content="{attr(AUTHOR["name"])}">',
        f'<meta property="og:type" content="{"book" if is_home else "article"}">',
        f'<meta property="og:site_name" content="{SITE_NAME}">',
        f'<meta property="og:title" content="{attr(title)}">',
        f'<meta property="og:description" content="{attr(desc)}">',
        f'<meta property="og:url" content="{attr(url)}">',
        f'<meta property="og:image" content="{OG_IMAGE}">',
        '<meta property="og:image:width" content="1200">',
        '<meta property="og:image:height" content="630">',
        '<meta name="twitter:card" content="summary_large_image">',
        f'<meta name="twitter:title" content="{attr(title)}">',
        f'<meta name="twitter:description" content="{attr(desc)}">',
        f'<meta name="twitter:image" content="{OG_IMAGE}">',
    ]
    book = {
        "@type": "Book",
        "@id": BASE_URL + "#book",
        "name": SITE_NAME,
        "url": BASE_URL,
        "author": AUTHOR,
        "inLanguage": "en",
        "isAccessibleForFree": True,
        "license": LICENSE,
        "bookFormat": "https://schema.org/EBook",
        "genre": "Computer science",
        "image": OG_IMAGE,
        "identifier": {"@type": "PropertyValue", "propertyID": "DOI", "value": "10.5281/zenodo.25076884"},
        "sameAs": "https://doi.org/10.5281/zenodo.25076884",
    }
    if is_home:
        book["description"] = desc
        book["about"] = [
            "Data structures", "Algorithms", "System design",
            "Vector databases", "Retrieval-augmented generation",
            "Knowledge graphs", "LLM inference",
        ]
        graph = [
            book,
            {"@type": "WebSite", "@id": BASE_URL + "#site", "name": SITE_NAME,
             "url": BASE_URL, "inLanguage": "en"},
        ]
    else:
        section = rel.split("/")[0]
        crumbs = [{"@type": "ListItem", "position": 1, "name": SITE_NAME, "item": BASE_URL}]
        if section in VOLUMES and section != "appendices" and not rel.endswith("/index.html"):
            crumbs.append({"@type": "ListItem", "position": 2, "name": VOLUMES[section],
                           "item": BASE_URL + section + "/index.html"})
        crumbs.append({"@type": "ListItem", "position": len(crumbs) + 1,
                       "name": h1 or title, "item": url})
        article = {
            "@type": "TechArticle",
            "headline": clip(h1 or title, 110),
            "name": title,
            "description": desc,
            "url": url,
            "mainEntityOfPage": url,
            "author": AUTHOR,
            "inLanguage": "en",
            "isAccessibleForFree": True,
            "license": LICENSE,
            "image": OG_IMAGE,
            "isPartOf": {"@id": BASE_URL + "#book", "@type": "Book", "name": SITE_NAME, "url": BASE_URL},
        }
        if lastmod:
            article["dateModified"] = lastmod
        graph = [article, {"@type": "BreadcrumbList", "itemListElement": crumbs}]
    ld = json.dumps({"@context": "https://schema.org", "@graph": graph}, ensure_ascii=False)
    ld = ld.replace("</", "<\\/")  # a literal </script> inside JSON would end the tag
    tags.append(f'<script type="application/ld+json">{ld}</script>')
    return "\n        ".join(tags)


AUTOPRINT = "window.setTimeout(window.print, 100);"
# mdBook's print page opens the print dialog on every load. Keep that for the
# toolbar's printer button (the reader came from a page of this book) and skip
# it for anyone arriving from a search result, a bookmark or a shared link.
GATED_AUTOPRINT = (
    "var from = document.referrer && new URL(document.referrer);\n"
    "            var book = new URL('.', location.href);\n"
    "            if (from && from.origin === book.origin && from.pathname.indexOf(book.pathname) === 0) {\n"
    "                window.setTimeout(window.print, 100);\n"
    "            }"
)


def gate_autoprint(doc):
    if doc.count(AUTOPRINT) != 1:
        sys.exit("print.html: mdBook's auto-print call not found once; has the theme changed?")
    return doc.replace(AUTOPRINT, GATED_AUTOPRINT)


def process(book, meta):
    pages = []
    for dirpath, _, files in os.walk(book):
        for f in files:
            if f.endswith(".html"):
                pages.append(os.path.relpath(os.path.join(dirpath, f), book).replace(os.sep, "/"))
    indexed = []
    for rel in sorted(pages):
        if VERIFICATION.match(rel):
            continue
        path = os.path.join(book, rel)
        doc = open(path, encoding="utf-8").read()
        if 'rel="canonical"' in doc:
            sys.exit(f"{rel} already processed; rebuild with mdbook first")
        if rel in NOINDEX or rel.startswith(("theme/", "fonts/")):
            doc = doc.replace("<head>", '<head>\n        <meta name="robots" content="noindex, follow">', 1)
            if rel == "print.html":
                doc = gate_autoprint(doc)
            open(path, "w", encoding="utf-8").write(doc)
            continue
        m = meta.get(rel, {})
        h1 = first_h1(doc)
        title = m.get("title") or h1 or SITE_NAME
        fits = len(title) + len(SUFFIX) <= SERP_TITLE_MAX
        full_title = title if m.get("no_suffix") or not fits else title + SUFFIX
        desc = clip(m.get("description") or first_paragraph(doc) or title)
        if rel not in meta:
            print(f"note: {rel} has no entry in seo/pages.json; using H1 and first paragraph")
        lastmod = git_lastmod(rel)
        doc = re.sub(r"<title>.*?</title>", f"<title>{html.escape(full_title)}</title>", doc, count=1, flags=re.S)
        doc, n = re.subn(
            r'<meta name="description" content="[^"]*">',
            lambda _: f'<meta name="description" content="{attr(desc)}">\n        '
            + head_tags(rel, title, desc, h1, lastmod),
            doc, count=1,
        )
        if n != 1:
            sys.exit(f"{rel}: no meta description tag found; has the mdBook theme changed?")
        open(path, "w", encoding="utf-8").write(doc)
        indexed.append((rel, title, desc, lastmod))
    return indexed


def write_sitemap(book, indexed):
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    rows, urls = [], []
    for rel, _, _, lastmod in indexed:
        url = BASE_URL + ("" if rel == "index.html" else rel)
        urls.append(url)
        prio = "1.0" if rel == "index.html" else ("0.8" if "/ch" in rel else "0.6")
        rows.append(
            f"  <url><loc>{html.escape(url)}</loc><lastmod>{(lastmod or today)[:10]}</lastmod>"
            f"<priority>{prio}</priority></url>"
        )
    xml = ('<?xml version="1.0" encoding="UTF-8"?>\n'
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
           + "\n".join(rows) + "\n</urlset>\n")
    open(os.path.join(book, "sitemap.xml"), "w", encoding="utf-8").write(xml)
    # The same list as plain text, which Google also accepts as a sitemap: a
    # second, simpler submission if Search Console fails to read the XML one.
    open(os.path.join(book, "sitemap.txt"), "w", encoding="utf-8").write("\n".join(urls) + "\n")
    # Crawlers only read robots.txt at the host root. On a GitHub project site
    # this file is inert unless the book moves to its own domain; submit the
    # sitemap URL in Google Search Console and Bing Webmaster Tools instead.
    open(os.path.join(book, "robots.txt"), "w", encoding="utf-8").write(
        f"User-agent: *\nAllow: /\nDisallow: /print.html\n\n"
        f"Sitemap: {BASE_URL}sitemap.xml\nSitemap: {BASE_URL}sitemap.txt\n"
    )


def write_llms_txt(book, indexed, home_desc):
    """llms.txt: a plain-text map of the book for LLM-based search and agents."""
    lines = [f"# {SITE_NAME}", "", f"> {home_desc}", "",
             "Free online book. Prose CC BY 4.0, code MIT. Author: Ngoc Anh Khoa Doan.", ""]
    groups = {}
    for rel, title, desc, _ in indexed:
        key = rel.split("/")[0] if "/" in rel else "_front"
        groups.setdefault(key, []).append((rel, title, desc))
    order = ["_front"] + list(VOLUMES)
    for key in order:
        if key not in groups:
            continue
        lines.append(f"## {'Front matter' if key == '_front' else VOLUMES[key]}")
        lines.append("")
        for rel, title, desc in groups[key]:
            url = BASE_URL + ("" if rel == "index.html" else rel)
            lines.append(f"- [{title}]({url}): {desc}")
        lines.append("")
    open(os.path.join(book, "llms.txt"), "w", encoding="utf-8").write("\n".join(lines))


def main():
    book = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "book")
    meta = json.load(open(os.path.join(ROOT, "seo", "pages.json"), encoding="utf-8"))
    meta.pop("_comment", None)
    indexed = process(book, meta)
    write_sitemap(book, indexed)
    write_llms_txt(book, indexed, meta.get("index.html", {}).get("description", ""))
    print(f"seo: {len(indexed)} pages tagged, sitemap.xml, sitemap.txt, robots.txt and llms.txt written")


if __name__ == "__main__":
    main()
