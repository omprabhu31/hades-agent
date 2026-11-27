"""Download the Hades Wiki's article source (wikitext) for offline study.

Uses the MediaWiki API: list every main-namespace article (redirects skipped),
then fetch page source 50 titles per request with a pause between requests.
Output goes to runtime/wiki/<site>/ (git-ignored; wiki text is CC BY-SA and
is not redistributed here). Only the standard library is used.

    python -m scripts.crawl_wiki                      # hades.fandom.com
    python -m scripts.crawl_wiki --api https://hades.wiki.gg/api.php
"""
import argparse
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
USER_AGENT = "hades-agent-wiki-reader/0.1 (hobby research; low request rate)"


def api_get(api: str, params: dict, retries: int = 4) -> dict:
    url = api + "?" + urllib.parse.urlencode({**params, "format": "json", "formatversion": "2"})
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=60) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as error:  # network hiccup or rate limit: back off
            if attempt == retries - 1:
                raise
            print("retry after", repr(error), flush=True)
            time.sleep(5 * (attempt + 1))
    raise RuntimeError("unreachable")


def all_titles(api: str, pause: float) -> list[str]:
    titles, cont = [], {}
    while True:
        data = api_get(api, {"action": "query", "list": "allpages", "apnamespace": 0,
                             "apfilterredir": "nonredirects", "aplimit": 500, **cont})
        titles += [p["title"] for p in data["query"]["allpages"]]
        if "continue" not in data:
            return titles
        cont = data["continue"]
        time.sleep(pause)


def safe_name(title: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", title).strip("_")[:150] or "page"


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--api", default="https://hades.fandom.com/api.php")
    p.add_argument("--pause", type=float, default=1.0, help="seconds between requests")
    a = p.parse_args(argv)
    site = urllib.parse.urlparse(a.api).netloc
    out = ROOT / "runtime" / "wiki" / site
    (out / "pages").mkdir(parents=True, exist_ok=True)

    titles = all_titles(a.api, a.pause)
    print(len(titles), "articles", flush=True)
    index = {}
    for start in range(0, len(titles), 50):
        batch = titles[start:start + 50]
        data = api_get(a.api, {"action": "query", "prop": "revisions|categories", "rvprop": "content|timestamp",
                               "rvslots": "main", "cllimit": "max", "titles": "|".join(batch)})
        for page in data["query"]["pages"]:
            revs = page.get("revisions") or []
            if not revs:
                continue
            text = revs[0]["slots"]["main"]["content"]
            name = safe_name(page["title"]) + ".wiki"
            (out / "pages" / name).write_text(text, encoding="utf-8")
            index[page["title"]] = {"file": name, "bytes": len(text.encode()), "timestamp": revs[0]["timestamp"],
                                    "categories": [c["title"] for c in page.get("categories") or []]}
        print(f"{min(start + 50, len(titles))}/{len(titles)}", flush=True)
        time.sleep(a.pause)
    (out / "index.json").write_text(json.dumps(index, indent=1, sort_keys=True), encoding="utf-8")
    print("wrote", len(index), "pages to", out.relative_to(ROOT), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
