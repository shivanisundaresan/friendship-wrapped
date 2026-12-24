#!/usr/bin/env python3
"""Build a private preview page for each friend from the files in data/.

    python3 scripts/build-previews.py            # everyone in data/friends.csv
    python3 scripts/build-previews.py casey       # one or more friends by slug

For each friend it reads, from data/<slug>/:
  photos/        any format; copies are shrunk and stripped of location and other metadata
  memories.csv   photo,title,happened_on,story,photo_alt - made for you, with a row added for each
                 new photo (dated from the photo itself). Rows you've edited are never changed.
                 The date and story are optional; they go on the back of the photo with the title.
  letter.md      paragraphs separated by blank lines
  intro.txt      optional
and the results of the stats scripts in data/stats/. Anything missing shows as a [placeholder]
and is listed when the script finishes.

Writes data/<slug>/preview.html (one self-contained file) and data/previews.html, which links to
them all. Everything stays in data/, which Git ignores. Needs ImageMagick (`magick`).
"""
import base64, csv, html, importlib.util, json, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

_spec = importlib.util.spec_from_file_location("text_stats", Path(__file__).with_name("text-stats.py"))
ts = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(ts)
DATA = ts.ROOT / "data"
FIELDS = ["photo", "title", "happened_on", "story", "photo_alt"]
IMAGES = {".jpg", ".jpeg", ".png", ".heic", ".webp", ".gif"}
MAX_MEMORIES = 5
DATA_BLOCK = re.compile(r"/\* @data-start.*?/\* @data-end \*/", re.S)


def images_in(folder):
    return sorted(p for p in folder.glob("*") if p.suffix.lower() in IMAGES and not p.name.startswith("."))

def data_uri(path, mime):
    return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode()

def web_copy(src, out, size):
    if not out.exists() or out.stat().st_mtime < src.stat().st_mtime:
        out.parent.mkdir(exist_ok=True)
        subprocess.run(["magick", f"{src}[0]", "-auto-orient", "-strip", "-resize", f"{size}x{size}>", "-quality", "82", str(out)],
                       check=True, capture_output=True)
    return out

def taken_on(photo):
    r = subprocess.run(["magick", "identify", "-format", "%[EXIF:DateTimeOriginal]", f"{photo}[0]"], capture_output=True, text=True)
    m = re.match(r"(\d{4}):(\d\d):(\d\d)", r.stdout)
    return "-".join(m.groups()) if m else ""

def read(path):
    return path.read_text().strip() if path.exists() else ""

def memories(folder):
    """Rows from memories.csv, after adding one for every photo that isn't listed yet."""
    path = folder / "memories.csv"
    rows = list(csv.DictReader(path.open(newline="", encoding="utf-8-sig"))) if path.exists() else []
    listed = {r.get("photo") for r in rows}
    new = [{"photo": p.name, "title": "", "happened_on": taken_on(p), "story": "", "photo_alt": ""}
           for p in images_in(folder / "photos") if p.name not in listed]
    if new:
        rows += new
        with path.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore"); w.writeheader(); w.writerows(rows)
    return rows

def build(friend):
    slug, name = friend["slug"], friend["display_name"]
    folder, missing = DATA / slug, []
    ts.require_ignored(folder, "a friend's folder")
    (folder / "photos").mkdir(parents=True, exist_ok=True)
    if not (ts.OUT_DIR / f"{slug}.json").exists():   # the page can't work without text stats
        (folder / "preview.html").unlink(missing_ok=True)
        return friend, None
    intro = read(folder / "intro.txt")
    cards = [{"type": "intro", "body": intro}] if intro else []
    for suffix in ("", "-stickers", "-unique"):
        p = ts.OUT_DIR / f"{slug}{suffix}.json"
        for kind, stats in (json.loads(p.read_text()) if p.exists() else {}).items():
            if kind == "top_stickers":
                for item in stats["items"]:
                    item["photo_path"] = data_uri(folder / item["photo_path"], "image/webp")
            cards.append({"type": kind, "stats": stats})
        if not p.exists():
            missing.append(p.name)

    rows = memories(folder)
    if len(rows) > MAX_MEMORIES:
        missing.append(f"room for {len(rows) - MAX_MEMORIES} of its photos (only the first {MAX_MEMORIES} rows are used)")
    blanks = set()
    for i, r in enumerate(rows[:MAX_MEMORIES], 1):
        photo = folder / "photos" / (r.get("photo") or "-")
        if not photo.exists():
            missing.append(f"photo {photo.name}")
        blanks |= {k for k in ("title", "photo_alt") if not (r.get(k) or "").strip()}
        date = (r.get("happened_on") or "").strip()
        if date and not date.startswith(f"{ts.YEAR}-"):
            missing.append(f"a {ts.YEAR} date for {photo.name} (it says {date})")
        cards.append({"type": "memory", "title": r.get("title") or f"[memory {i} title]", "happened_on": date,
                      "body": r.get("story") or "", "photo_alt": r.get("photo_alt") or f"Photo {i}",
                      "photo_path": data_uri(web_copy(photo, folder / "web" / f"{photo.stem}.jpg", 1200), "image/jpeg") if photo.exists() else None})
    if not rows:
        missing.append("photos")
    missing += [f"memory {k}" for k in FIELDS if k in blanks]

    letter = read(folder / "letter.md")
    if not letter:
        missing.append("letter")
    cards.append({"type": "letter", "body": letter or f"{name}, [your letter goes here].\n\n[A few short paragraphs.]"})

    reels = {slug: {"friend": {"display_name": name, "accent_color": friend["accent_color"], "theme": friend["theme"]}, "cards": cards}}
    block = (f"/* @data-start (private: built by scripts/build-previews.py) */\nconst OWNER = {json.dumps(ts.OWNER)}, YEAR = {ts.YEAR};\nconst REELS = "
             + json.dumps(reels, ensure_ascii=False, indent=1).replace("</", "<\\/") + ";\n/* @data-end */")
    page, n = DATA_BLOCK.subn(lambda _: block, (ts.ROOT / "reel.html").read_text())
    assert n == 1, "reel.html's data block has changed"
    (folder / "preview.html").write_text(page)
    return friend, missing

def main():
    everyone = ts.load_friends()
    friends = [f for f in everyone if not sys.argv[1:] or f["slug"] in sys.argv[1:]]
    with ThreadPoolExecutor(4) as pool:
        for friend, missing in pool.map(build, friends):
            if missing is None:
                print(f"  {friend['slug']}: no page yet; needs text stats (add their number, then run text-stats.py)")
                continue
            print(f"  {friend['slug']}: built" + (f"; still needs {', '.join(missing)}" if missing else "; complete"))
    names = [f["display_name"] for f in everyone]   # two friends with one name are told apart by slug
    label = lambda f: f["slug"].replace("-", " ").title() if names.count(f["display_name"]) > 1 else f["display_name"]
    links = "".join(f'<li><a style="background:{html.escape(f["accent_color"])}" href="{f["slug"]}/preview.html">{html.escape(label(f))}</a></li>'
                    for f in everyone if (DATA / f["slug"] / "preview.html").exists())
    (DATA / "previews.html").write_text(
        '<!DOCTYPE html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>All previews</title>'
        "<style>body{font:16px 'Courier New',monospace;background:#aba8a4;color:#222;max-width:640px;margin:0 auto;padding:32px 20px}"
        "ul{list-style:none;padding:0;display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:12px}"
        "a{display:block;padding:22px 12px;text-align:center;color:#222;font-weight:700;text-decoration:none;border:4px solid #fff;border-radius:14px}</style>"
        f"<h1>{ts.YEAR} friendship wrapped</h1><p>Private previews. Nothing here is on GitHub.</p><ul>{links}</ul></html>")

if __name__ == "__main__":
    main()
