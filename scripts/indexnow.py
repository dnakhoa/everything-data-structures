#!/usr/bin/env python3
"""Tell IndexNow search engines (Bing, Yandex, Seznam, Naver) which pages changed.

Run by the deploy workflow after the site is live:

    python3 scripts/indexnow.py [--since <commit>] [--all] [--dry-run]

With --since, only pages whose src/*.md changed between that commit and HEAD
are sent; a change to the page metadata or this script's key sends every page.
With no --since (a manual run), or --all, every page is sent.

The key is public by design: IndexNow checks it by fetching
<book>/<key>.txt, which mdBook copies from src/. Because the key file lives
under the book's path, keyLocation names it, and IndexNow then accepts only
URLs under that path. Standard library only.
"""
import glob
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request

BASE_URL = os.environ.get(
    "SEO_BASE_URL", "https://dnakhoa.github.io/everything-data-structures/"
)
ENDPOINT = "https://api.indexnow.org/indexnow"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Changes to these touch every page's tags, so every page is resubmitted.
SITEWIDE = {"seo/pages.json", "scripts/seo.py", "book.toml", "src/SUMMARY.md"}


def key():
    found = [p for p in glob.glob(os.path.join(ROOT, "src", "*.txt"))
             if re.fullmatch(r"[0-9a-f]{32}", os.path.basename(p)[:-4])]
    if len(found) != 1:
        sys.exit(f"indexnow: expected one src/<32-hex>.txt key file, found {len(found)}")
    k = os.path.basename(found[0])[:-4]
    if open(found[0], encoding="utf-8").read().strip() != k:
        sys.exit("indexnow: the key file must contain exactly its own name")
    return k


def page_url(src_rel):
    """src/volume-1/ch01-x.md -> the page's public URL, as in the sitemap."""
    rel = src_rel[len("src/"):-len(".md")]
    return BASE_URL if rel == "index" else BASE_URL + rel + ".html"


def all_pages():
    rels = sorted(os.path.relpath(p, ROOT).replace(os.sep, "/")
                  for p in glob.glob(os.path.join(ROOT, "src", "**", "*.md"), recursive=True))
    return [r for r in rels if r != "src/SUMMARY.md"]


def changed_pages(since, k):
    if not since or set(since) == {"0"}:
        return None
    try:
        out = subprocess.run(["git", "diff", "--name-only", since, "HEAD"], cwd=ROOT,
                             capture_output=True, text=True, check=True).stdout.split()
    except subprocess.CalledProcessError:
        return None  # unknown commit (force push, shallow clone): send everything
    if SITEWIDE & set(out) or f"src/{k}.txt" in out:
        return None
    return [f for f in out if f.startswith("src/") and f.endswith(".md") and f != "src/SUMMARY.md"]


def main():
    args = sys.argv[1:]
    since = args[args.index("--since") + 1] if "--since" in args else ""
    k = key()
    pages = None if "--all" in args else changed_pages(since, k)
    urls = [page_url(p) for p in (all_pages() if pages is None else pages)]
    if not urls:
        print("indexnow: no page changed; nothing to send")
        return
    host = re.match(r"https://([^/]+)/", BASE_URL).group(1)
    body = {"host": host, "key": k, "keyLocation": f"{BASE_URL}{k}.txt", "urlList": urls}
    if "--dry-run" in args:
        print(json.dumps(body, indent=2))
        return
    req = urllib.request.Request(ENDPOINT, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json; charset=utf-8"})
    try:
        status = urllib.request.urlopen(req, timeout=30).status
    except urllib.error.HTTPError as e:
        status = e.code
    # 200: accepted. 202: accepted, key check still pending (normal on the first run).
    print(f"indexnow: sent {len(urls)} URL(s), HTTP {status}")
    if status not in (200, 202):
        sys.exit(1)


if __name__ == "__main__":
    main()
