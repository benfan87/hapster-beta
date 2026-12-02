#!/usr/bin/env python3
"""Discover and cache TDHCA 2018-2026 HTC source documents.

The four TDHCA program/archive pages are the source of record.  A normal run
downloads the pages plus the latest application/status log and award list for
each year.  ``--applications`` additionally mirrors every individually imaged
full application PDF; those files are very large, so interrupted downloads are
resumed and already verified files are skipped.

Examples:
  python tools/fetch_tx_lihtc.py
  python tools/fetch_tx_lihtc.py --applications
  python tools/fetch_tx_lihtc.py --applications --app-number 26001
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import time
from datetime import date
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup


ROOT = Path(__file__).resolve().parents[2] / "hud_src" / "lihtc" / "tx"
PAGES = {
    "9-current": "https://www.tdhca.texas.gov/competitive-9-housing-tax-credits",
    "9-archive": "https://www.tdhca.texas.gov/9-competitive-housing-tax-credits-archive",
    "4-current": "https://www.tdhca.texas.gov/non-competitive-4-housing-tax-credits",
    "4-archive": "https://www.tdhca.texas.gov/4-noncompetitive-housing-tax-credits-archive",
}
UA = "HAPster-TDHCA-research/1.0 (public records; contact via repository owner)"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def manifest(root: Path) -> dict:
    p = root / "manifest.json"
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return {"created": date.today().isoformat(), "files": []}


def record(m: dict, root: Path, path: Path, url: str) -> None:
    rel = path.relative_to(root).as_posix()
    row = {"path": rel, "url": url, "size": path.stat().st_size,
           "sha256": sha256(path), "download_date": date.today().isoformat()}
    old = next((x for x in m["files"] if x["path"] == rel), None)
    if old:
        old.update(row)
    else:
        m["files"].append(row)
    m["files"].sort(key=lambda x: x["path"])
    (root / "manifest.json").write_text(json.dumps(m, indent=2) + "\n", encoding="utf-8")


def fetch(session: requests.Session, m: dict, root: Path, url: str, path: Path,
          delay: float, resume: bool = False) -> bool:
    path.parent.mkdir(parents=True, exist_ok=True)
    entry = next((x for x in m["files"] if x["path"] == path.relative_to(root).as_posix()), None)
    if path.exists() and entry and path.stat().st_size == entry["size"] and sha256(path) == entry["sha256"]:
        print(f"cached {path.relative_to(root)} ({path.stat().st_size:,} bytes)")
        return True
    if path.exists() and not entry:
        try:
            h = session.head(url, timeout=(30, 60), allow_redirects=True)
            h.raise_for_status()
            expected = int(h.headers.get("Content-Length", "0"))
            if expected and path.stat().st_size == expected:
                record(m, root, path, url)
                print(f"adopted {path.relative_to(root)} ({expected:,} bytes)")
                time.sleep(delay)
                return True
        except (requests.RequestException, ValueError):
            pass
    tmp = path.with_suffix(path.suffix + ".part")
    headers = {}
    mode = "wb"
    if resume and tmp.exists() and tmp.stat().st_size:
        headers["Range"] = f"bytes={tmp.stat().st_size}-"
        mode = "ab"
    print(f"download {url} -> {path.relative_to(root)}", flush=True)
    try:
        with session.get(url, headers=headers, stream=True, timeout=(30, 300), allow_redirects=True) as r:
            if mode == "ab" and r.status_code != 206:
                mode = "wb"
            r.raise_for_status()
            with tmp.open(mode) as f:
                for block in r.iter_content(1024 * 1024):
                    if block:
                        f.write(block)
        os.replace(tmp, path)
        record(m, root, path, url)
        print(f"  saved {path.stat().st_size:,} bytes", flush=True)
        time.sleep(delay)
        return True
    except requests.RequestException as e:
        print(f"  BLOCKED {type(e).__name__}: {e}", flush=True)
        time.sleep(delay)
        return False


def app_container(a) -> bool:
    """True only for anchors in TDHCA's full/bond application list, not studies."""
    node = a
    while node is not None and getattr(node, "name", None) != "li":
        node = node.parent
    if node is None:
        return False
    text = node.get_text(" ", strip=True)
    return bool(re.search(r"Individually Imaged (?:Full |Bond )?Applications", text, re.I))


def discover(html_by_page: dict[str, str]) -> dict:
    docs = []
    seen = set()
    for page_key, html in html_by_page.items():
        soup = BeautifulSoup(html, "html.parser")
        credit = page_key[0]
        for a in soup.find_all("a", href=True):
            text = re.sub(r"\s+", " ", a.get_text(" ", strip=True))
            href = urljoin(PAGES[page_key], a["href"])
            ym = re.search(r"\b(201[89]|202[0-6])\b", text)
            if ym and re.search(r"(?:Full )?Application Log|Bond Status Log", text, re.I) and "Pre-Application" not in text:
                kind = "application_log" if credit == "9" else "status_log"
            elif ym and re.search(r"Award(?: and Waiting)? List", text, re.I) and credit == "9" and "Tentative" not in text:
                kind = "award_list"
            elif (re.fullmatch(r"\d{5}", text) and "/imaged/" in href and
                  (app_container(a) or re.search(r"(?:TEBApps|(?:9-)?challenges)/\d{5}\.pdf$", href, re.I))):
                year = 2000 + int(text[:2])
                if not 2018 <= year <= 2026:
                    continue
                kind, ym = "application", re.match(str(year), str(year))
            else:
                continue
            year = int(ym.group(0))
            key = (kind, year, credit, href)
            if key in seen:
                continue
            seen.add(key)
            docs.append({"kind": kind, "year": year, "credit": f"{credit}%", "label": text,
                         "url": href, "app_number": text if kind == "application" else None,
                         "page": PAGES[page_key]})

    # TDHCA lists newest revisions first. Keep all URLs in the index, mark the first
    # log/award per year and credit as selected for parsing.
    selected = set()
    for d in docs:
        group = (d["kind"], d["year"], d["credit"])
        d["selected"] = d["kind"] == "application" or group not in selected
        selected.add(group)
    return {"discovered": date.today().isoformat(), "source_pages": list(PAGES.values()), "documents": docs}


def local_path(d: dict) -> Path:
    y, c = str(d["year"]), d["credit"].replace("%", "")
    ext = Path(urlparse(d["url"]).path).suffix.lower() or ".bin"
    if d["kind"] == "application":
        return Path(y) / c / "applications" / f"{d['app_number']}{ext}"
    return Path(y) / c / d["kind"] / Path(urlparse(d["url"]).path).name


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", type=Path, default=ROOT)
    ap.add_argument("--applications", action="store_true", help="also mirror the large full-application PDFs")
    ap.add_argument("--app-number", action="append", default=[], help="limit application downloads; repeatable")
    ap.add_argument("--app-limit", type=int, help="limit application downloads after discovery (for parser tests)")
    ap.add_argument("--delay", type=float, default=1.0, help="seconds between TDHCA requests")
    args = ap.parse_args()
    args.root.mkdir(parents=True, exist_ok=True)
    m = manifest(args.root)
    s = requests.Session()
    s.headers.update({"User-Agent": UA})

    html = {}
    for key, url in PAGES.items():
        path = args.root / "pages" / f"{key}.html"
        if fetch(s, m, args.root, url, path, args.delay):
            html[key] = path.read_text(encoding="utf-8")
    index = discover(html)
    (args.root / "source_index.json").write_text(json.dumps(index, indent=2) + "\n", encoding="utf-8")
    record(m, args.root, args.root / "source_index.json", "derived from TDHCA source pages listed in file")
    counts = {}
    for d in index["documents"]:
        k = (d["year"], d["credit"], d["kind"])
        counts[k] = counts.get(k, 0) + 1
    print(f"discovered {len(index['documents']):,} document links")
    for k in sorted(counts):
        print(f"  {k[0]} {k[1]} {k[2]}: {counts[k]}")

    todo = [d for d in index["documents"] if d["selected"] and d["kind"] != "application"]
    if args.applications:
        apps = [d for d in index["documents"] if d["kind"] == "application"]
        if args.app_number:
            wanted = set(args.app_number)
            apps = [d for d in apps if d["app_number"] in wanted]
        if args.app_limit is not None:
            apps = apps[:args.app_limit]
        todo += apps
    for i, d in enumerate(todo, 1):
        print(f"[{i}/{len(todo)}] {d['year']} {d['credit']} {d['kind']}")
        fetch(s, m, args.root, d["url"], args.root / local_path(d), args.delay,
              resume=d["kind"] == "application")


if __name__ == "__main__":
    main()
