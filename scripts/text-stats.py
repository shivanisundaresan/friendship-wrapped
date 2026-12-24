#!/usr/bin/env python3
"""Turn a copy of the Mac Messages database into per-friend text stats.

    python3 scripts/text-stats.py            # every friend in data/friends.csv that has handles
    python3 scripts/text-stats.py casey       # one or more friends by slug

Rules this script enforces:
  * One year only: the year in config.json. Every query is bounded to that year, in the
    time zone set there. Nothing outside that window is ever read.
  * Local only. It reads a COPY of chat.db (data/messages/chat.db, opened
    read-only) and writes data/stats/<slug>.json. It refuses to read or write any
    file in this repo that Git does not ignore, so neither can end up on GitHub.
  * Numbers only. Message text is decoded in memory just to count emoji. It is never
    printed or saved: the output holds counts and emoji, nothing else.

Python standard library only; no installs needed.
"""
import csv, json, re, sqlite3, subprocess, sys
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
FRIENDS = ROOT / "data" / "friends.csv"
DEFAULT_DB = ROOT / "data" / "messages" / "chat.db"
OUT_DIR = ROOT / "data" / "stats"
sys.path.insert(0, str(Path(__file__).parent))
import whatsapp

CONFIG = json.loads((ROOT / "config.json").read_text())
OWNER, YEAR = CONFIG["owner"], CONFIG["year"]
MAX_GROUP = CONFIG["max_group"]   # biggest group chat to count, including me; larger ones are ignored
TZ = ZoneInfo(CONFIG["timezone"])
APPLE_EPOCH = datetime(2001, 1, 1, tzinfo=timezone.utc)


# ---------- safety checks ----------

def inside_repo(p: Path) -> bool:
    try:
        p.resolve().relative_to(ROOT)
        return True
    except ValueError:
        return False

def require_ignored(p: Path, what: str):
    """Stop unless Git ignores this path, so it can never be committed or pushed."""
    if not inside_repo(p):
        return
    r = subprocess.run(["git", "-C", str(ROOT), "check-ignore", "-q", str(p.resolve())])
    if r.returncode != 0:
        sys.exit(f"Stopped: {what} ({p.relative_to(ROOT)}) is not ignored by Git, so it could be pushed to GitHub. "
                 "Keep it under data/.")


# ---------- the year's window ----------

def year_bounds_ns():
    """Apple timestamps (nanoseconds since 2001-01-01 UTC) for the start of the year and of the next one."""
    def ns(dt):
        return int((dt - APPLE_EPOCH) / timedelta(microseconds=1)) * 1000
    start = datetime(YEAR, 1, 1, tzinfo=TZ).astimezone(timezone.utc)
    end = datetime(YEAR + 1, 1, 1, tzinfo=TZ).astimezone(timezone.utc)
    return ns(start), ns(end)

def to_local(apple_ns: int) -> datetime:
    return (APPLE_EPOCH + timedelta(microseconds=apple_ns // 1000)).astimezone(TZ)


# ---------- reading message text (in memory only) ----------

def text_from_attributed_body(blob):
    """Newer Macs often leave `text` empty and keep it in attributedBody (an NSArchiver stream)."""
    if not blob or b"NSString" not in blob:
        return ""
    s = blob.split(b"NSString", 1)[1][5:]
    if not s:
        return ""
    if s[0] == 0x81:
        n, start = int.from_bytes(s[1:3], "little"), 3
    elif s[0] == 0x82:
        n, start = int.from_bytes(s[1:5], "little"), 5
    else:
        n, start = s[0], 1
    return s[start:start + n].decode("utf-8", "ignore")

# Emoji: a pictographic base, then optional skin tone / variation selector, joined by ZWJ.
_BASE = ("[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U00002B50\U00002B55\U00002B1B\U00002B1C"
         "\U00002934\U00002935\U00002190-\U000021FF\U0000231A\U0000231B\U000023E9-\U000023FA"
         "\U0001F000-\U0001F2FF\U00003030\U0000303D\U00003297\U00003299]")
_MOD = "[\U0001F3FB-\U0001F3FF\uFE0F\u20E3]*"
EMOJI = re.compile(f"(?:[\U0001F1E6-\U0001F1FF]{{2}}|{_BASE}{_MOD}(?:\u200D{_BASE}{_MOD})*)")

def emoji_in(text):
    return [m.group(0) for m in EMOJI.finditer(text or "")]


# ---------- matching friends ----------

def norm_handle(h: str) -> str:
    h = h.strip().lower()
    if "@" in h:
        return h
    digits = re.sub(r"\D", "", h)
    return digits[-10:]   # US numbers: compare the last 10 digits

def load_friends():
    if not FRIENDS.exists():
        sys.exit("No data/friends.csv yet. Copy examples/friends.csv to data/friends.csv and fill it in.")
    with open(FRIENDS, newline="") as f:
        return list(csv.DictReader(f))


# ---------- stats ----------

def counted_through(con):
    """Last day the database copy covers, so the page can say so when the year isn't over yet."""
    latest = con.execute("SELECT MAX(date) FROM message").fetchone()[0]
    return min(to_local(latest).date(), date(YEAR, 12, 31)).isoformat()

def stats_for(con, handles, start_ns, end_ns, wa):
    wanted = {norm_handle(h) for h in handles if h.strip()}
    handle_ids = [rid for rid, hid in con.execute("SELECT ROWID, id FROM handle") if norm_handle(hid) in wanted]
    if not handle_ids:
        return None
    q = ",".join("?" * len(handle_ids))

    # chats this friend is in, and how many other people are in each
    chats = {}
    for chat_id, people in con.execute(f"""
        SELECT chj.chat_id, (SELECT COUNT(*) FROM chat_handle_join x WHERE x.chat_id = chj.chat_id)
        FROM chat_handle_join chj WHERE chj.handle_id IN ({q}) GROUP BY chj.chat_id""", handle_ids):
        if people + 1 <= MAX_GROUP:   # `people` leaves me out
            chats[chat_id] = people
    if not chats:
        return None
    cq = ",".join("?" * len(chats))

    # that year's messages in those chats, sent by me or by this friend; no reactions or system events
    rows = con.execute(f"""
        SELECT MIN(cmj.chat_id), m.date, m.text, m.attributedBody, m.is_from_me,
               (SELECT COUNT(*) FROM message_attachment_join x JOIN attachment a ON a.ROWID = x.attachment_id
                WHERE x.message_id = m.ROWID AND a.mime_type LIKE 'image/%' AND COALESCE(a.is_sticker, 0) = 0)
        FROM message m JOIN chat_message_join cmj ON cmj.message_id = m.ROWID
        WHERE m.date >= ? AND m.date < ?
          AND cmj.chat_id IN ({cq})
          AND (m.is_from_me = 1 OR m.handle_id IN ({q}))
          AND COALESCE(m.associated_message_type, 0) = 0
          AND COALESCE(m.item_type, 0) = 0
        GROUP BY m.ROWID""",
        [start_ns, end_ns, *chats, *handle_ids])

    one_on_one = group = texts_me = solo_me = pics_me = pics_them = 0
    by_month, month_1on1 = [0] * 12, [0] * 12
    by_day = Counter()
    emoji = Counter()
    every = [(sent, from_me, chats[chat_id] == 1, pics, text or text_from_attributed_body(body))
             for chat_id, sent, text, body, from_me, pics in rows]
    from_whatsapp = wa.messages(wanted) if wa else []
    for sent, from_me, just_us, pics, text in every + from_whatsapp:
        local = to_local(sent)
        assert local.year == YEAR, "a message outside the year got through"
        by_month[local.month - 1] += 1
        by_day[local.date().isoformat()] += 1
        if from_me:
            texts_me += 1
            pics_me += pics
        else:
            pics_them += pics
        if not just_us:
            group += 1
        else:
            one_on_one += 1
            solo_me += bool(from_me)
            month_1on1[local.month - 1] += 1
        for e in emoji_in(text):
            emoji[e.replace("\uFE0F", "")] += 1
    total = one_on_one + group
    if not total:
        return None
    assert sum(by_month) == total and sum(month_1on1) == one_on_one, "monthly counts don't add up"
    best_day = min(by_day, key=lambda d: (-by_day[d], d))

    # put back the "show as emoji" marker on single symbols like ❤ so they don't render as plain text
    show = lambda e: e + "\uFE0F" if len(e) == 1 and ord(e) < 0x1F000 else e
    top = [(show(e), n) for e, n in emoji.most_common(5)]
    out = {
        "total_texts": {"total": total, "one_on_one": one_on_one, "group_chats": group,
                        "from_me": texts_me, "from_them": total - texts_me, "one_on_one_from_me": solo_me,
                        "through": counted_through(con)},
        "pictures": {"total": pics_me + pics_them, "from_me": pics_me, "from_them": pics_them},
        "busiest_month": {"by_month": by_month, "one_on_one": month_1on1,
                          "busiest_day": {"date": best_day, "count": by_day[best_day]}},
    }
    if from_whatsapp:
        out["total_texts"]["whatsapp"] = len(from_whatsapp)   # already part of the total
    if top:
        out["top_emoji"] = {"emoji": top[0][0], "count": top[0][1], "runners_up": [e for e, _ in top[1:]]}
    return out

def check_numbers_only(stats):
    """Belt and braces: refuse to save anything that isn't a number, a date or a short emoji string."""
    def walk(v):
        if isinstance(v, dict):
            for x in v.values(): walk(x)
        elif isinstance(v, list):
            for x in v: walk(x)
        elif isinstance(v, str):
            if re.fullmatch(r"\d{4}-\d\d-\d\d", v):
                return
            if len(v) > 12 or EMOJI.fullmatch(v) is None:
                sys.exit("Stopped: stats contained something other than numbers, dates and emoji.")
        elif not isinstance(v, int):
            sys.exit("Stopped: unexpected value in stats.")
    walk(stats)


def main():
    args = sys.argv[1:]
    if not DEFAULT_DB.exists():
        sys.exit(f"No database copy at {DEFAULT_DB}. Copy chat.db, chat.db-wal and chat.db-shm from ~/Library/Messages into data/messages/.")
    require_ignored(DEFAULT_DB, "the database copy")
    require_ignored(OUT_DIR, "the stats folder")

    friends = load_friends()
    if args:
        friends = [f for f in friends if f["slug"] in args]
        missing = set(args) - {f["slug"] for f in friends}
        if missing:
            sys.exit(f"Not in data/friends.csv: {', '.join(sorted(missing))}")

    con = sqlite3.connect(f"file:{DEFAULT_DB}?mode=ro", uri=True)
    start_ns, end_ns = year_bounds_ns()
    whole_year = con.execute("SELECT COUNT(*) FROM message WHERE date >= ? AND date < ?",
                           (start_ns, end_ns)).fetchone()[0]
    print(f"All messages in {YEAR} (everyone): {whole_year:,}")

    wa, folder = None, DEFAULT_DB.parent
    if all((folder / name).exists() for name in whatsapp.FILES):
        for name in whatsapp.FILES:
            require_ignored(folder / name, "the WhatsApp copy")
        wa = whatsapp.WhatsApp(folder, start_ns, end_ns, MAX_GROUP)
    print("WhatsApp: " + ("included" if wa else "no copy in data/messages/, so not included"))

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for f in friends:
        handles = (f.get("handles") or "").split("|")
        if not any(h.strip() for h in handles):
            print(f"  {f['slug']}: skipped, no phone number or email in friends.csv")
            continue
        stats = stats_for(con, handles, start_ns, end_ns, wa)
        if not stats:
            print(f"  {f['slug']}: no chats found for those handles")
            continue
        check_numbers_only(stats)
        path = OUT_DIR / f"{f['slug']}.json"
        require_ignored(path, "the stats file")
        path.write_text(json.dumps(stats, ensure_ascii=False, indent=2) + "\n")
        t, e = stats["total_texts"], stats.get("top_emoji")
        print(f"  {f['slug']}: {t['total']:,} texts ({t['one_on_one']:,} one-on-one, {t['group_chats']:,} group)"
              + (f", {t['whatsapp']:,} from WhatsApp" if "whatsapp" in t else "")
              + (f", top emoji {e['emoji']} x{e['count']}" if e else "") + f" -> {path.relative_to(ROOT)}")

if __name__ == "__main__":
    main()
