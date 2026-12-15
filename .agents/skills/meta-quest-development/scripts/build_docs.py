"""Download Meta's published Quest / Horizon OS docs and API references into one Markdown file.

Usage: python build_docs.py [--self-check]
Writes ../references/meta-quest-docs.md. Line 1 onwards is an index: "<line> | <section> | <title> | <url>".
Pages already fetched are kept in the temp folder for a day, so an interrupted run carries on where it stopped.
"""
import datetime
import hashlib
import re
import sys
import tempfile
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urljoin

SITE = "https://developers.meta.com/vr/"
GUIDES = SITE + "llmstxt/llms.txt"
REFERENCES = ["unity", "unreal", "spatial-sdk", "platform", "platform-unity", "mruk", "interaction"]
OUT = Path(__file__).resolve().parent.parent / "references" / "meta-quest-docs.md"
CACHE = Path(tempfile.gettempdir()) / "meta-quest-docs-cache"
MISSING = "Sorry, this content isn't available"
LINK = re.compile(r"\[((?:[^\[\]]|\[[^\[\]]*\])+)\]\(([^)\s]+)\)")


def fetch(url):
    """(final url, text). Raises after five failed tries."""
    saved = CACHE / hashlib.sha256(url.encode()).hexdigest()
    if saved.is_file() and time.time() - saved.stat().st_mtime < 86400:
        final, text = saved.read_text(encoding="utf-8").split("\n", 1)
        return final, text
    for attempt in range(5):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(request, timeout=60) as reply:
                final, text = reply.url, reply.read().decode("utf-8", "replace").replace("\r\n", "\n")
                kind = reply.headers.get_content_type()
            if kind == "text/html" or text.startswith(MISSING):
                raise ValueError("no Markdown version")
            saved.write_text(f"{final}\n{text}", encoding="utf-8", newline="\n")
            return final, text
        except ValueError:
            raise
        except OSError:
            if attempt == 4:
                raise
            time.sleep(2 ** attempt)


def links(text, base):
    """(title, absolute url) of each Markdown page a Meta index links to, without #fragments."""
    for title, target in LINK.findall(text):
        url = urljoin(base, target).split("#")[0].rstrip("/")
        if url.startswith(SITE) and url.endswith(".md"):
            yield title, url


def bundle(pages, header):
    """One document: header, one index line per page, then the pages. Index numbers are 1-based line numbers."""
    top = header.split("\n") + [""]
    line = len(top) + len(pages) + 2
    index, body = [], []
    for section, title, url, text in pages:
        block = [f"<!-- PAGE {url} -->"] + text.rstrip("\n").split("\n") + [""]
        index.append(f"{line} | {section} | {title} | {url}")
        body += block
        line += len(block)
    return "\n".join(top + index + [""] + body) + "\n"


def self_check():
    out = bundle([("a", "One", "u1", "x\ny\n"), ("b", "Two", "u2", "z")], "h1\nh2").split("\n")
    for row in (r for r in out if " | " in r):
        number, _, _, url = row.split(" | ")
        assert out[int(number) - 1] == f"<!-- PAGE {url} -->", row
    found = list(links("[A [b]](x.md) [c](https://e.com/y.md) [d](z.md#part)", SITE + "reference/"))
    assert found == [("A [b]", SITE + "reference/x.md"), ("d", SITE + "reference/z.md")], found


def main():
    CACHE.mkdir(exist_ok=True)
    wanted = {}  # url -> (section, title); the first index to list a page names it
    sources = [("guide", GUIDES)] + [(f"api:{r}", f"{SITE}reference/{r}/latest/index.md") for r in REFERENCES]
    for section, url in sources:
        final, text = fetch(url)
        before = len(wanted)
        for title, page in links(text, final.rstrip("/")):
            wanted.setdefault(page, (section, title))
        print(f"{section}: {len(wanted) - before} pages ({final})", flush=True)
        if len(wanted) == before:
            sys.exit(f"No pages found in {url}: Meta may have changed its index format.")

    def get(url):
        try:
            return fetch(url)[1]
        except (OSError, ValueError) as error:
            return error

    with ThreadPoolExecutor(8) as pool:
        texts = []
        for count, text in enumerate(pool.map(get, wanted), 1):
            texts.append(text)
            if count % 500 == 0:
                print(f"{count}/{len(wanted)}", flush=True)
    pages = [(*wanted[u], u, t) for u, t in zip(wanted, texts) if isinstance(t, str)]
    failed = [(u, t) for u, t in zip(wanted, texts) if not isinstance(t, str)]
    if len(failed) > len(wanted) * 0.05:
        sys.exit(f"{len(failed)} of {len(wanted)} pages failed, first: {failed[0]}. Kept the old file. Run again later.")
    header = (f"# Meta Quest developer docs and API reference\n\nDownloaded {datetime.date.today()} from {SITE} by "
              f"scripts/build_docs.py. {len(pages)} pages. (c) Meta, for local use only, do not commit.\n"
              "Search the index, then read from that line. Index: line | section | title | url")
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(bundle(pages, header), encoding="utf-8", newline="\n")
    print(f"Wrote {len(pages)} pages, {OUT.stat().st_size / 1e6:.1f} MB to {OUT}")
    for url, error in failed:
        print(f"not included: {url} ({error})")


if __name__ == "__main__":
    self_check() if "--self-check" in sys.argv else main()
