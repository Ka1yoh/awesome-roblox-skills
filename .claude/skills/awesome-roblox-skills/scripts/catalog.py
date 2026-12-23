#!/usr/bin/env python3
"""Search the Awesome Roblox Skills directory and fetch an entry. Stdlib only."""
import argparse, json, os, re, subprocess, sys, tempfile, urllib.request
from collections import Counter
from pathlib import Path

LIVE = "https://raw.githubusercontent.com/Ka1yoh/awesome-roblox-skills/HEAD/skills.json"
BUNDLED = Path(__file__).resolve().parent.parent / "references" / "catalog.json"
REPO = re.compile(r"[A-Za-z0-9-]+/(?!\.{1,2}$)[A-Za-z0-9._-]+")
STOP = set("a an and the for to of in on with my me i is it make making build create "
           "help need want some game games roblox skill skills".split())
SYNONYMS = {
    "gui": "ui", "menu": "ui", "hud": "ui", "interface": "ui", "ux": "ui",
    "effect": "vfx", "particle": "vfx", "sfx": "sound", "music": "sound", "audio": "sound",
    "lag": "performance", "fps": "performance", "optimize": "performance",
    "optimization": "performance", "model": "blender", "mesh": "blender", "3d": "blender",
    "texture": "blender", "animate": "animation", "anim": "animation",
    "monetization": "economy", "gamepass": "economy", "icon": "thumbnail",
    "terrain": "map", "world": "map", "script": "luau", "lua": "luau",
    "code": "luau", "tutorial": "onboarding",
}
RUNNABLE = {".py", ".sh", ".ps1", ".bat", ".cmd", ".js", ".mjs", ".cjs", ".ts", ".exe",
            ".rbxm", ".rbxmx", ".lua", ".luau"}


def valid(data):
    return isinstance(data, list) and data and all(
        isinstance(e, dict) and isinstance(e.get("name"), str) and REPO.fullmatch(e["name"])
        for e in data)


def load():
    try:
        with urllib.request.urlopen(LIVE, timeout=8) as r:
            data = json.load(r)
        if valid(data):
            return data, "live"
        why = "unexpected format"
    except Exception as e:
        why = str(e)
    print(f"note: live directory unavailable ({why}); using bundled copy", file=sys.stderr)
    return json.loads(BUNDLED.read_text(encoding="utf-8")), "bundled"


def words(text):
    out = set()
    for w in re.findall(r"\w+", str(text or "").lower().replace("_", " ")):
        out.add(w)
        if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
            out.add(w[:-1])
    return out


def score(entry, terms):
    fields = [(words(entry.get("name")), 3), (words(entry.get("category")), 3),
              (words(entry.get("topics")), 2), (words(entry.get("desc")), 2)]
    total = 0
    for t in terms:
        total += sum(w for f, w in fields if t in f)
        alt = SYNONYMS.get(t)
        if alt:
            total += sum(w for f, w in fields if alt in f) / 2
    return total


def search(a):
    data, src = load()
    if a.category:
        data = [e for e in data if a.category.lower() in str(e.get("category")).lower()]
    # Reduce plurals to one form so "menus" is not counted as two terms.
    raw = [w for w in re.findall(r"\w+", a.query.lower()) if w not in STOP]
    terms = {w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w
             for w in raw}
    ranked = [(score(e, terms) if terms else 1, e) for e in data]
    ranked = sorted((r for r in ranked if r[0] > 0),
                    key=lambda r: (-r[0], -(r[1].get("stars") or 0), r[1]["name"].lower()))
    print(f"{len(ranked)} matches ({src} directory), showing {min(a.limit, len(ranked))}")
    for _, e in ranked[:a.limit]:
        print(f"\n{e['name']}  [{e.get('category')}]  stars:{e.get('stars', 0)}\n"
              f"  {e.get('desc')}\n  https://github.com/{e['name']}")


def categories(_):
    data, src = load()
    print(f"{len(data)} entries ({src} directory)")
    for c, n in Counter(e.get("category") for e in data).most_common():
        print(f"{n:4}  {c}")


def fetch(a):
    data, _ = load()
    want = re.sub(r"^https?://github\.com/", "", a.repo).strip("/").removesuffix(".git").lower()
    entry = next((e for e in data if e["name"].lower() == want), None)
    if not entry:
        sys.exit(f"{a.repo} is not in the directory; search for the exact owner/repo")
    dest = Path(tempfile.mkdtemp(prefix="roblox-skill-")) / entry["name"].split("/")[1]
    # Symlinks become plain files so a repo cannot point reads outside its folder.
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_LFS_SKIP_SMUDGE": "1"}
    try:
        r = subprocess.run(["git", "clone", "-q", "--depth", "1", "-c", "core.symlinks=false",
                            f"https://github.com/{entry['name']}.git", str(dest)],
                           env=env, capture_output=True, text=True, timeout=180)
    except (OSError, subprocess.TimeoutExpired) as e:
        sys.exit(f"could not fetch {entry['name']}: {e}")
    if r.returncode:
        sys.exit(f"could not fetch {entry['name']}: {r.stderr.strip()}")
    files = sorted(p for p in dest.rglob("*")
                   if p.is_file() and ".git" not in p.relative_to(dest).parts)
    print(f"{entry['name']} -> {dest}\nUnvetted third-party content: read before using.")
    skills = [p for p in files if p.name.lower() == "skill.md"]
    print(f"\nSKILL.md files: {len(skills)}")
    for p in skills:
        print(f"  {p.relative_to(dest)}: {describe(p)}")
    if not skills:
        docs = [p for p in files if p.suffix.lower() == ".md"]
        print("  none; docs: " + (", ".join(str(p.relative_to(dest)) for p in docs[:20]) or "none"))
    lic = [str(p.relative_to(dest)) for p in files if re.match(r"(licen[sc]e|copying)", p.name, re.I)]
    print("\nLicence: " + (", ".join(lic) or "no licence file found"))
    run = [str(p.relative_to(dest)) for p in files if p.suffix.lower() in RUNNABLE]
    print(f"Files that can execute: {len(run)}")
    for p in run[:25]:
        print("  " + p)
    if len(run) > 25:
        print(f"  ... and {len(run) - 25} more")


def describe(path):
    m = re.search(r"^description:[ \t]*(.*(?:\n[ \t]+.*)*)",
                  path.read_text(encoding="utf-8", errors="replace"), re.M)
    text = " ".join(re.sub(r"^[>|][+-]?", "", m[1]).split()).strip("\"'") if m else ""
    return (text[:200] + "...") if len(text) > 200 else text or "(no description)"


def main():
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(required=True)
    s = sub.add_parser("search")
    s.add_argument("query")
    s.add_argument("--category")
    s.add_argument("--limit", type=int, default=8)
    s.set_defaults(run=search)
    sub.add_parser("categories").set_defaults(run=categories)
    f = sub.add_parser("fetch")
    f.add_argument("repo", help="owner/repo or GitHub URL")
    f.set_defaults(run=fetch)
    a = p.parse_args()
    a.run(a)


if __name__ == "__main__":
    try:
        main()
        sys.stdout.flush()
    except BrokenPipeError:  # output piped to something like head
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
