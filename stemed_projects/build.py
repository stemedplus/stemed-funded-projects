"""Fetch the awards of every program in config/programs.yml and write the website.

    python -m stemed_projects --out output --previous https://<owner>.github.io/<repo>
    python -m stemed_projects --out output --offline --previous output/projects.json   # no network

Output (static, served by GitHub Pages):
    index.html          searchable list (a plain list of the newest awards is written in for search engines)
    projects.json       every award, the programs with their counts, and notes for maintainers
    feeds/new.xml       RSS of awards first seen most recently
"""
import argparse
import hashlib
import datetime as dt
import json
import re
import shutil
import sys
from pathlib import Path
from typing import Dict, List, Optional
from urllib.request import Request, urlopen

import yaml

from . import feeds, plain_list, sources, stemed_tagging

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ("projects.js", "stemedplus-commons-logo.png", "stemedplus-commons-logo-white.png",
          "stemedplus-theme.css", "manrope.woff")
STEM = re.compile(r"\b(STEM|science|scientific|math|mathematics|mathematical|engineering|engineer|computer|computing|"
                  r"computational|coding|technology|data science|biology|biological|chemistry|physics|geoscience|"
                  r"earth science|environmental|statistics|algebra|fractions?)\b", re.I)


def load_site() -> dict:
    return json.loads((ROOT / "config" / "site.json").read_text(encoding="utf-8"))


def load_programs() -> dict:
    return yaml.safe_load((ROOT / "config" / "programs.yml").read_text(encoding="utf-8"))


def load_previous(previous: Optional[str]) -> dict:
    if not previous:
        return {}
    try:
        if previous.startswith(("http://", "https://")):
            req = Request(previous.rstrip("/") + "/projects.json", headers={"User-Agent": sources.USER_AGENT})
            with urlopen(req, timeout=120) as resp:
                return json.load(resp)
        return json.loads(Path(previous).read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001 - a fresh start
        print(f"Note: nothing carried over from {previous} ({exc}).")
        return {}


def listings_of(p: dict, config: dict) -> List[str]:
    """The NSF assistance listings a program's rule applies to."""
    every = [str(x) for x in config.get("nsf_listings", [])]
    c = str(p["cfda"])
    if c == "all":
        return every
    if c == "others":
        return [x for x in every if x != "47.076"]
    return [x.strip() for x in c.split(",")]


def nsf_program_for(name: str, programs: List[dict], cfda: str, title: str = "", config: Optional[dict] = None) -> Optional[dict]:
    """The program an NSF award belongs to: a title rule first (CAREER), then the first program-name match."""
    config = config or {}
    mine = [p for p in programs if cfda in listings_of(p, config)]
    for p in mine:
        if p.get("title") and re.search(p["title"], title or "", re.I):
            return p
    for p in mine:
        if re.search(p["names"], name or "", re.I):
            return p
    return None


def is_stem(item: dict) -> bool:
    text = f"{item['title']} {item['summary']}"
    return bool(STEM.search(text) or stemed_tagging.discipline_labels_for(text))


def nsf_rules_key(programs: List[dict], _listings: Optional[list] = None) -> str:
    """Changes whenever an NSF selection rule changes, so the next build re-reads every year."""
    rules = [[p["id"], p["cfda"], p.get("names"), p.get("title")] for p in programs if p["source"] == "nsf"]
    rules.append(sorted(str(x) for x in (_listings or [])))
    return hashlib.sha1(json.dumps(rules).encode()).hexdigest()[:12]


def nsf_years_to_read(config: dict, today: dt.date, prev: dict, full: bool) -> set:
    """Fiscal years of NSF awards to read today: all of them on a first run, a forced run, or after a
    rule change; otherwise the current and previous year, any never read, and one older year in turn."""
    years = [fy for fy, _, _ in sources.fiscal_years(config["since"], today)]
    read_before = {int(k) for k in (prev.get("nsf_read") or {})}
    if full or prev.get("nsf_rules") != nsf_rules_key(config["programs"], config.get("nsf_listings")) or not read_before:
        return set(years)
    current = sources.fiscal_year(today.isoformat())
    older = [fy for fy in years if fy < current - 1]
    fresh = {fy for fy in years if fy >= current - 1} | (set(years) - read_before)
    if older:
        fresh.add(older[today.toordinal() % len(older)])
    return fresh


def fetch_all(config: dict, today: dt.date, opener=urlopen, prev: Optional[dict] = None,
              full: bool = False) -> Dict[str, object]:
    """{program id: [awards]} for every program that could be fetched, or the SourceError it raised;
    '_unmatched': {NSF program name: count} for NSF STEM Education awards no program claimed;
    '_nsf_read': {fiscal year: date read}."""
    prev = prev or {}
    since, programs = config["since"], config["programs"]
    out: Dict[str, object] = {p["id"]: [] for p in programs}
    unmatched: Dict[str, int] = {}

    nsf = [p for p in programs if p["source"] == "nsf"]
    fresh = nsf_years_to_read(config, today, prev, full)
    windows = [w for fy, a, b in sources.fiscal_years(since, today) if fy in fresh for w in sources.halves(a, b)]
    carried = [i for i in prev.get("items", []) if i["id"].startswith("nsf:") and i.get("listing")
               and i.get("start") and sources.fiscal_year(i["start"]) not in fresh]
    nsf_read = {k: v for k, v in (prev.get("nsf_read") or {}).items() if int(k) not in fresh}
    failed_cfda = False
    for cfda in sorted({c for p in nsf for c in listings_of(p, config)}):
        mine = [p for p in nsf if cfda in listings_of(p, config)]
        try:
            awards = sources.nsf_awards(cfda, windows, opener)
        except sources.SourceError as exc:
            failed_cfda = True
            for p in mine:
                out[p["id"]] = exc
            continue
        awards += [i for i in carried if i["listing"] == cfda]
        for a in awards:
            p = nsf_program_for(a["funder_program"], mine, cfda, a["title"], config)
            if p is None:
                continue
            if p.get("catch_all"):   # listed for maintainers: names that may deserve a program of their own
                name = a["funder_program"] or "(none)"
                unmatched[name] = unmatched.get(name, 0) + 1
            if not isinstance(out[p["id"]], Exception):
                out[p["id"]].append(a)
    if not failed_cfda:
        nsf_read.update({str(fy): today.isoformat() for fy in fresh})
    # A failed listing keeps the old rule key, so the next build re-reads every year.
    out["_nsf_rules"] = prev.get("nsf_rules") if failed_cfda else nsf_rules_key(programs, config.get("nsf_listings"))

    claimed = set()
    for p in sorted((p for p in programs if p["source"] == "nih"), key=lambda p: not p.get("opportunities")):
        try:
            got = sources.nih_projects(p["activity"], since, today, p.get("opportunities") or None, opener)
        except sources.SourceError as exc:
            out[p["id"]] = exc
            continue
        out[p["id"]] = [a for a in got if a["id"] not in claimed]
        claimed.update(a["id"] for a in got)

    cache: Dict[str, object] = {}
    for p in (p for p in programs if p["source"] == "usaspending"):
        key = json.dumps([p["listings"], p.get("keywords")])
        if key not in cache:
            try:
                cache[key] = sources.usaspending_awards(p["listings"], since, today, p.get("keywords"), opener)
            except sources.SourceError as exc:
                cache[key] = exc
        got = cache[key]
        if isinstance(got, Exception):
            out[p["id"]] = got
            continue
        keep = []
        for a in got:
            if p.get("match") and not re.search(p["match"], f"{a['title']} {a['summary']}", re.I):
                continue
            if p.get("award_ids") and not re.match(rf"(?:{p['award_ids']})", a["funder_program"], re.I):
                continue
            keep.append(a)
        out[p["id"]] = keep

    for p in programs:
        if p.get("stem_only") and isinstance(out[p["id"]], list):
            out[p["id"]] = [a for a in out[p["id"]] if is_stem(a)]
    out["_unmatched"] = unmatched
    out["_nsf_read"] = nsf_read
    return out


def finish(a: dict, p: dict, today: dt.date, first_seen: Dict[str, str]) -> dict:
    text = f"{a['title']} {a['summary']}"
    a = dict(a)
    a.update({
        "program_id": p["id"], "program": p["name"], "agency": p["agency"],
        "training": bool(p.get("training")),
        "status": "Active" if (a["end"] and a["end"] >= today.isoformat()) else ("Ended" if a["end"] else "Active"),
        "disciplines": stemed_tagging.discipline_labels_for(text),
        "topics": stemed_tagging.topic_ids_for(text),
        "first_seen": first_seen.get(a["id"], today.isoformat()),
    })
    return a


def run(out: Path, previous: Optional[str], today: dt.date, opener=urlopen, offline: bool = False,
        full: bool = False) -> dict:
    site, config = load_site(), load_programs()
    prev = load_previous(previous)
    prev_by_program: Dict[str, List[dict]] = {}
    for i in prev.get("items", []):
        prev_by_program.setdefault(i["program_id"], []).append(i)
    first_seen = {i["id"]: i.get("first_seen", today.isoformat()) for i in prev.get("items", [])}

    fetched = {} if offline else fetch_all(config, today, opener, prev, full)
    review, items, seen = [], [], set()
    programs_out = []
    for p in config["programs"]:
        got = fetched.get(p["id"])
        if offline or isinstance(got, Exception) or got is None:
            if isinstance(got, Exception):
                review.append(f"{p['name']}: could not be fetched today ({str(got)[:160]}); showing the last good copy.")
            awards = [dict(i) for i in prev_by_program.get(p["id"], [])]
            updated = (prev.get("programs_updated") or {}).get(p["id"], "")
        else:
            awards = [finish(a, p, today, first_seen) for a in got]
            updated = today.isoformat()
        kept = 0
        for a in awards:
            if a["id"] in seen:
                continue
            seen.add(a["id"])
            items.append(a)
            kept += 1
        if kept == 0 and not offline:
            review.append(f"{p['name']}: no awards found. {p.get('check', 'Check its selection rule in config/programs.yml.')}")
        elif p.get("check"):
            review.append(f"{p['name']}: {p['check']}")
        programs_out.append({"id": p["id"], "agency": p["agency"], "name": p["name"], "count": kept,
                             "training": bool(p.get("training")), "updated": updated})

    unmatched = fetched.get("_unmatched") if not offline else prev.get("unmatched_nsf_programs", {})
    items.sort(key=lambda i: (i["start"] or "", i["id"]), reverse=True)
    payload = {
        "generated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "today": today.isoformat(),
        "since": config["since"],
        "site": site,
        "disciplines": [d["label"] for d in stemed_tagging.disciplines()],
        "topics": [{"id": t["id"], "label": t["label"]} for t in stemed_tagging.topics()],
        "programs": programs_out,
        "programs_updated": {p["id"]: p["updated"] for p in programs_out},
        "review": review,
        "nsf_rules": prev.get("nsf_rules") if offline else fetched.get("_nsf_rules"),
        "nsf_read": prev.get("nsf_read", {}) if offline else fetched.get("_nsf_read", {}),
        "unmatched_nsf_programs": dict(sorted((unmatched or {}).items(), key=lambda kv: -kv[1])[:60]),
        "items": items,
    }
    out.mkdir(parents=True, exist_ok=True)
    (out / "projects.json").write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n",
                                       encoding="utf-8")
    index_html = (ROOT / "site" / "index.html").read_text(encoding="utf-8")
    newest = [{"title": i["title"], "url": i["url"], "sponsor": f"{i['agency']} {i['program']}"} for i in items[:300]]
    (out / "index.html").write_text(plain_list.fill(index_html, newest), encoding="utf-8")
    for name in ASSETS:
        shutil.copyfile(ROOT / "site" / name, out / name)
    feeds.write_rss(out / "feeds" / "new.xml", items, site, dt.datetime.now(dt.timezone.utc))
    print(f"Wrote {len(items)} awards from {sum(1 for p in programs_out if p['count'])} of {len(programs_out)} programs.")
    for p in programs_out:
        print(f"  {p['count']:6d}  {p['agency']:12s} {p['name']}")
    for r in review:
        print("  REVIEW:", r)
    if payload["unmatched_nsf_programs"]:
        print("  NSF program names caught only by a catch-all:", payload["unmatched_nsf_programs"])
    return payload


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=Path("output"))
    ap.add_argument("--previous", help="URL of the published site, or a local projects.json")
    ap.add_argument("--offline", action="store_true", help="no network: rebuild from --previous")
    ap.add_argument("--full", action="store_true", help="re-read every year of NSF awards")
    args = ap.parse_args(argv)
    run(args.out, args.previous, dt.date.today(), offline=args.offline, full=args.full)
    return 0


if __name__ == "__main__":
    sys.exit(main())
