#!/usr/bin/env python3
"""Rank the stickers sent with each friend, from a copy of the Mac Messages data.

    python3 scripts/stickers.py            # every friend in data/friends.csv that has handles
    python3 scripts/stickers.py casey       # one or more friends by slug

Needs data/messages/chat.db and a copy of ~/Library/Messages/StickerCache in data/messages/.
Same rules as text-stats.py (shared code): one year only, only messages from me or that friend,
no big group chats, and it won't write anywhere Git doesn't ignore.

Writes, for each friend:
  data/<slug>/stickers/01.webp ...   every sticker, most used first
  data/stats/<slug>-stickers.json    the top 10, in the shape the page reads
  data/<slug>/stickers.html          a private page showing all of them, to look through

To leave stickers out of the top 10, list their IDs (shown on that page), one per line,
in data/<slug>/stickers-skip.txt and run this again.

Needs ImageMagick (`magick`) and Pillow.
"""
import base64, html, importlib.util, json, plistlib, shutil, sqlite3, subprocess, sys, tempfile
from collections import Counter
from pathlib import Path
from PIL import Image

_spec = importlib.util.spec_from_file_location("text_stats", Path(__file__).with_name("text-stats.py"))
ts = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(ts)

DATA = ts.ROOT / "data"
CACHE = DATA / "messages" / "StickerCache"
TOP = 10
SAME_PICTURE = 8   # average colour difference (0-255) under which two images count as one sticker


def sticker_rows(con, handles, start, end):
    wanted = {ts.norm_handle(h) for h in handles if h.strip()}
    ids = [r for r, h in con.execute("SELECT ROWID, id FROM handle") if ts.norm_handle(h) in wanted]
    if not ids:
        return []
    q = ",".join("?" * len(ids))
    return con.execute(f"""
        SELECT DISTINCT m.ROWID, a.ROWID, m.is_from_me, a.filename, a.sticker_user_info
        FROM message m
        JOIN message_attachment_join aj ON aj.message_id = m.ROWID
        JOIN attachment a ON a.ROWID = aj.attachment_id
        JOIN chat_message_join j ON j.message_id = m.ROWID
        WHERE a.is_sticker = 1 AND m.date >= ? AND m.date < ?
          AND (m.is_from_me = 1 OR m.handle_id IN ({q}))
          AND j.chat_id IN (SELECT chat_id FROM chat_handle_join GROUP BY chat_id
                            HAVING COUNT(*) + 1 <= ? AND SUM(handle_id IN ({q})) > 0)""",
        [start, end, *ids, ts.MAX_GROUP, *ids]).fetchall()

def to_webp(src, out):
    """First frame only, metadata stripped, transparency kept."""
    subprocess.run(["magick", f"{src}[0]", "-auto-orient", "-strip", "-trim", "+repage",
                    "-resize", "480x480>", "-quality", "88", str(out)], capture_output=True)
    return out.exists()

def signature(path):
    im = Image.open(path).convert("RGBA")
    bg = Image.new("RGBA", im.size, "white"); bg.alpha_composite(im)
    return im.width / im.height, bg.convert("RGB").resize((24, 24)).tobytes()

def difference(a, b):
    if abs(a[0] / b[0] - 1) > .06:
        return 999
    return sum(abs(x - y) for x, y in zip(a[1], b[1])) / len(a[1])

def rank(rows, tmp):
    """Count sends per sticker. Each person's copy has its own ID, so identical pictures are merged."""
    counts, files, from_photo, no_image = {}, {}, {}, 0
    for _m, _a, mine, name, info in rows:
        src = CACHE / name.split("StickerCache/")[1] if name and "StickerCache/" in name else None
        if not src or not src.exists():
            no_image += 1
            continue
        key = src.relative_to(CACHE).parts[0]
        counts.setdefault(key, Counter())["me" if mine else "them"] += 1
        files[key] = src
        try: from_photo[key] = "UserGenerated" in plistlib.loads(info).get("pid", "")
        except Exception: from_photo[key] = False
    kept = []
    for key in sorted(counts, key=lambda k: (-sum(counts[k].values()), k)):
        img = tmp / f"{key}.webp"
        if not to_webp(files[key], img):
            no_image += sum(counts[key].values())
            continue
        sig = signature(img)
        same = next((s for s in kept if difference(sig, s["sig"]) < SAME_PICTURE), None)
        if same:
            same["n"] += counts[key]; same["photo"] |= from_photo[key]; same["ids"].append(key)
        else:
            kept.append({"ids": [key], "n": counts[key], "sig": sig, "img": img, "photo": from_photo[key]})
    kept.sort(key=lambda s: (-sum(s["n"].values()), not s["photo"], s["ids"][0]))
    return kept, no_image

def write_page(friend, stickers, folder):
    figs = "".join(
        f'<figure><div><img alt="Sticker {i}" src="data:image/webp;base64,{base64.b64encode((folder / s["file"]).read_bytes()).decode()}"></div>'
        f'<figcaption><b>{i}</b> used {sum(s["n"].values())}×{" · skipped" if s["skip"] else ""}<br>me {s["n"]["me"]}× · them {s["n"]["them"]}×<br><small>{s["ids"][0][:8]}</small></figcaption></figure>'
        for i, s in enumerate(stickers, 1))
    css = ("body{font:15px system-ui;background:#f1ebe1;color:#2a2728;max-width:900px;margin:0 auto;padding:24px}"
           "section{display:grid;grid-template-columns:repeat(auto-fill,minmax(130px,1fr));gap:12px}figure{margin:0}"
           "figure div{background:#fff;border-radius:10px;height:130px;display:grid;place-items:center}img{max-width:114px;max-height:114px}figcaption{font-size:12px}")
    (folder.parent / "stickers.html").write_text(
        f'<!DOCTYPE html><html lang="en"><meta charset="utf-8"><title>Stickers</title><style>{css}</style>'
        f'<h1>{html.escape(friend["display_name"])}: stickers, most used first</h1><section>{figs}</section></html>')

def main():
    if not ts.DEFAULT_DB.exists() or not CACHE.exists():
        sys.exit("Copy chat.db* and the StickerCache folder from ~/Library/Messages into data/messages/ first.")
    for p in (ts.DEFAULT_DB, CACHE, ts.OUT_DIR):
        ts.require_ignored(p, "a private folder")
    friends = [f for f in ts.load_friends() if not sys.argv[1:] or f["slug"] in sys.argv[1:]]
    con = sqlite3.connect(f"file:{ts.DEFAULT_DB}?mode=ro", uri=True)
    start, end = ts.year_bounds_ns()
    ts.OUT_DIR.mkdir(parents=True, exist_ok=True)
    for f in friends:
        slug, handles = f["slug"], (f.get("handles") or "").split("|")
        if not any(h.strip() for h in handles):
            print(f"  {slug}: skipped, no phone number or email in friends.csv")
            continue
        folder = DATA / slug / "stickers"
        ts.require_ignored(folder, "the stickers folder")
        skip_file = DATA / slug / "stickers-skip.txt"
        skip = [l.strip() for l in skip_file.read_text().splitlines() if l.strip()] if skip_file.exists() else []
        with tempfile.TemporaryDirectory() as t:
            stickers, no_image = rank(sticker_rows(con, handles, start, end), Path(t))
            if folder.exists():
                shutil.rmtree(folder)   # only ever holds this script's own output
            folder.mkdir(parents=True)
            for i, s in enumerate(stickers, 1):
                s["file"] = f"{i:02}.webp"
                s["skip"] = any(k.startswith(x) for k in s["ids"] for x in skip)
                shutil.copy(s["img"], folder / s["file"])
        top = [s for s in stickers if not s["skip"]][:TOP]
        out = {"top_stickers": {"items": [{"photo_path": f"stickers/{s['file']}", "count": sum(s["n"].values())} for s in top]}}
        (ts.OUT_DIR / f"{slug}-stickers.json").write_text(json.dumps(out, indent=2) + "\n")
        write_page(f, stickers, folder)
        print(f"  {slug}: {len(stickers)} different stickers, top counts {[i['count'] for i in out['top_stickers']['items']]}, {no_image} sends had no saved image")

if __name__ == "__main__":
    main()
