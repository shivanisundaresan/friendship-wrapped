#!/usr/bin/env python3
"""Find one stat per friend where they beat every other friend (or come closest, if they lead nothing).

    python3 scripts/unique-stats.py          # compare everyone, write the results
    python3 scripts/unique-stats.py --list   # also show each friend's strongest options

Measures the same texting habits for every friend, then gives each one a different stat that
they lead. To choose one yourself, add a line `slug,habit` to data/unique-picks.csv (habit names
are shown by --list). A pick is always kept, even if someone else is slightly ahead: the wording
never says "the most".

Same rules as text-stats.py (shared code): one year only, no big group chats, private folders only.
Text is read in memory to count things and is never printed or saved; the output is numbers
plus the fixed wording below. Run it for everyone at once, since the comparison needs them all.
"""
import csv, importlib.util, json, re, sqlite3, sys
from collections import Counter
from multiprocessing import Pool
from pathlib import Path

_spec = importlib.util.spec_from_file_location("text_stats", Path(__file__).with_name("text-stats.py"))
ts = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(ts)
PICKS = ts.ROOT / "data" / "unique-picks.csv"
MIN_TEXTS = 100   # too few texts from them and a percentage means nothing

# habit: (kind, headline, sentence). kind "count" shows a number, "rate" shows "1 in N" of
# their texts, "percent" shows a percentage.
HABITS = {
    "days":       ("count", "days we texted, just us", "Most of the year, basically."),
    "streak":     ("count", "days in a row", "Our longest run of texting every single day."),
    "just_us":    ("percent", "of our texts are just us", "No group chat needed."),
    "big_day":    ("count", "texts in one day", "We had a lot to talk about."),
    "caps":       ("count", "texts in ALL CAPS", "YOU HAVE FEELINGS AND WE HEAR THEM."),
    "reactions":  ("count", "reactions sent", "No message goes unnoticed when you're around."),
    "emoji_kinds":("count", "different emoji", "There's one for every feeling, and you've found it."),
    "yay":        ("count", "yays and woos", "My most reliable hype person."),
    "haha":       ("count", "hahas", "You make everyone feel funny."),
    "bro":        ("count", "times you said bro", "Or bruh. Or dude."),
    "night_owl":  ("percent", "of your texts came after midnight", "Go to bed. (Don't, though.)"),
    "nine_to_five":("percent", "of your texts came during work hours", "Weekdays, nine to five. I won't tell."),
    "prime_time": ("percent", "of your texts came between 7 and 11pm", "Right on schedule."),
    "weekend":    ("percent", "of your texts came on a weekend", "My weekend person."),
    "weekday":    ("percent", "of your texts came on a weekday", "You get me through the week."),
    "words":      ("count", "words per text, on average", "Full thoughts, fully typed."),
    "exclaim":    ("rate", "texts has an exclamation point", "Everything's better when you're excited about it!"),
    "question":   ("rate", "texts is a question", "You always ask."),
    "thanks":     ("rate", "texts says thank you", "Impeccable manners."),
    "food":       ("rate", "texts is about food", "You always know where we're eating."),
    "plans":      ("rate", "texts is about making plans", "The reason we leave the house."),
    "drinks":     ("rate", "texts is about drinks", "Cheers to that."),
    "cute":       ("rate", "texts calls something cute", "Or pretty, or gorgeous. You notice the nice things."),
    "excited":    ("rate", "texts says you're excited or can't wait", "Always looking forward to something."),
    "calls":      ("rate", "texts is about a call", "You'd rather just talk, and I like that."),
    "sports":     ("rate", "texts is about working out or a game", "The active one."),
    "yes":        ("rate", "texts is a yes", "Always in."),
    "sounds_good":("rate", "texts says good, great or nice", "Good vibes only."),
    "here":       ("rate", "texts says you're on your way or here", "You actually show up."),
    "stretched":  ("rate", "texts streeeetches a word", "Whyyyy use fewer letters."),
    "songs":      ("count", "songs sent", "My personal DJ."),
    "insta":      ("count", "Instagram links sent", "Thank you for your service."),
    "photos":     ("count", "photos sent", "I practically lived your year with you."),
    "hearts":     ("percent", "of your reactions are hearts", "You love everything, and it shows."),
}
WORDS = {
    "yay": r"\bya+y+\b|\bwoo+\b", "haha": r"\b(?:ha){2,}h?\b|\bhehe", "bro": r"\bbro+\b|\bbruh+\b|\bdude\b",
    "thanks": r"\b(?:thanks|thank you|ty|tysm)\b",
    "food": r"\b(?:food|dinner|lunch|brunch|breakfast|coffee|boba|matcha|pizza|eat|eating|hungry)\b",
    "plans": r"\b(?:tonight|tomorrow|this weekend|free (?:on|at|this|to)|what time|meet (?:at|up)|reservations?)\b",
    "drinks": r"\b(?:drinks?|beers?|bar|wine|margs?|cocktails?)\b",
    "cute": r"\b(?:cute|pretty (?!much|sure|good|bad)|gorgeous|beautiful|stunning)\b",
    "excited": r"\b(?:excited|can'?t wait|cant wait|can’t wait)\b", "calls": r"\b(?:call|facetime|ft|phone)\b",
    "sports": r"\b(?:gym|running|(?:a|my|go for a) run|workout|lift|climb(?:ing)?|tennis|soccer|basketball|pickleball)\b",
    "yes": r"^\W*(?:yes+|yea+h?|yeah+|yep|yup|down|i'?m down)\b", "stretched": r"([a-z])\1{3,}",
    "sounds_good": r"\b(?:good|great|nice|awesome|amazing|perfect)\b", "here": r"\bomw\b|\bon (?:my|the) way\b|\bi'?m here\b|^here\W*$",
    "songs": r"spotify\.com|music\.apple", "insta": r"instagram\.com",
}

def measure(friend):
    con = sqlite3.connect(f"file:{ts.DEFAULT_DB}?mode=ro", uri=True)
    start, end = ts.year_bounds_ns()
    wanted = {ts.norm_handle(h) for h in friend["handles"].split("|") if h.strip()}
    ids = [r for r, h in con.execute("SELECT ROWID, id FROM handle") if ts.norm_handle(h) in wanted]
    if not ids:
        return friend["slug"], None
    q = ",".join(map(str, ids))
    size = dict(con.execute(f"""SELECT chat_id, (SELECT COUNT(*) FROM chat_handle_join x WHERE x.chat_id = c.chat_id) n
        FROM chat_handle_join c WHERE handle_id IN ({q}) GROUP BY chat_id HAVING n + 1 <= {ts.MAX_GROUP}"""))
    rows = con.execute(f"""
        SELECT m.date, m.is_from_me, m.text, m.attributedBody, COALESCE(m.associated_message_type, 0), COALESCE(m.item_type, 0), MIN(j.chat_id),
               (SELECT COUNT(*) FROM message_attachment_join x JOIN attachment a ON a.ROWID = x.attachment_id
                WHERE x.message_id = m.ROWID AND COALESCE(a.is_sticker, 0) = 0 AND a.mime_type LIKE 'image/%')
        FROM message m JOIN chat_message_join j ON j.message_id = m.ROWID
        WHERE j.chat_id IN ({",".join(map(str, size)) or "-1"}) AND m.date >= ? AND m.date < ? AND (m.is_from_me = 1 OR m.handle_id IN ({q}))
        GROUP BY m.ROWID""", (start, end)).fetchall()
    texts = [r for r in rows if r[4] == 0 and r[5] == 0]
    theirs = [r for r in texts if not r[1]]
    if len(theirs) < MIN_TEXTS:
        return friend["slug"], None
    words = [r[2] or ts.text_from_attributed_body(r[3]) or "" for r in theirs]
    low = [w.lower() for w in words]
    when = [ts.to_local(r[0]) for r in theirs]
    share = lambda hits: 100 * hits / len(theirs)
    letters = lambda w: re.sub(r"[^A-Za-z]", "", w)
    lengths = [len(w.split()) for w in words if w.strip("\ufffc \n")]
    reactions = Counter(r[4] for r in rows if not r[1] and 2000 <= r[4] <= 2007)
    days = sorted({ts.to_local(r[0]).date() for r in texts if size[r[6]] == 1})
    streak = best = 0
    for i, d in enumerate(days):
        streak = streak + 1 if i and (d - days[i - 1]).days == 1 else 1
        best = max(best, streak)
    m = {"days": len(days), "streak": best, "just_us": 100 * sum(size[r[6]] == 1 for r in texts) / len(texts),
         "big_day": max(Counter(ts.to_local(r[0]).date() for r in texts).values()),
         "caps": sum(len(letters(w)) >= 4 and w == w.upper() for w in words), "reactions": sum(reactions.values()),
         "emoji_kinds": len({e for w in words for e in ts.emoji_in(w)}),
         "night_owl": share(sum(d.hour < 5 for d in when)), "weekend": share(sum(d.weekday() > 4 for d in when)), "weekday": share(sum(d.weekday() < 5 for d in when)),
         "prime_time": share(sum(19 <= d.hour < 23 for d in when)),
         "nine_to_five": share(sum(9 <= d.hour < 17 and d.weekday() < 5 for d in when)),
         "words": sum(lengths) / len(lengths), "exclaim": share(sum("!" in w for w in words)),
         "question": share(sum("?" in w and "http" not in w for w in words)), "photos": sum(r[7] for r in theirs),
         "hearts": 100 * reactions[2000] / sum(reactions.values()) if sum(reactions.values()) >= 30 else 0}
    for k, pattern in WORDS.items():
        hits = sum(bool(re.search(pattern, w)) for w in low)
        m[k] = share(hits) if HABITS[k][0] == "rate" else hits
        if HABITS[k][0] == "rate" and hits < 5:
            m[k] = 0   # a handful of texts isn't a habit
    return friend["slug"], m

def lead(everyone, slug, habit):
    """How far ahead of the runner-up they are (1.5 = 50% more), or 0 if they don't lead."""
    mine = everyone[slug][habit]
    rest = max((m[habit] for s, m in everyone.items() if s != slug), default=0)
    return mine / rest if mine > rest > 0 else (9 if mine > rest else 0)

def show(kind, value):
    if kind == "rate":
        return f"1 in {round(100 / value)}"
    if kind == "percent":
        return f"{round(value)}%"
    return f"{value:,.1f}" if isinstance(value, float) else f"{value:,}"

def main():
    ts.require_ignored(ts.DEFAULT_DB, "the database copy"); ts.require_ignored(ts.OUT_DIR, "the stats folder")
    friends = [f for f in ts.load_friends() if (f.get("handles") or "").strip()]
    with Pool(4) as pool:
        everyone = {s: m for s, m in pool.map(measure, friends, chunksize=1) if m}
    picks = dict(r[:2] for r in csv.reader(PICKS.open()) if len(r) >= 2) if PICKS.exists() else {}
    leads = {s: sorted(((lead(everyone, s, h), h) for h in HABITS if lead(everyone, s, h)), reverse=True) for s in everyone}
    chosen = {}
    for s, h in picks.items():
        if s in everyone and everyone[s].get(h):
            chosen[s] = h
        else:
            print(f"  pick ignored: {s} has nothing for '{h}'")
    # friends with the fewest options choose first, each taking their biggest lead
    for s in sorted((s for s in everyone if s not in chosen), key=lambda s: len(leads[s])):
        chosen[s] = next((h for _, h in leads[s] if h not in chosen.values()), None)
    for s in (s for s in chosen if not chosen[s]):   # leads nothing: use the unused habit where they come closest
        top = {h: max(m[h] for m in everyone.values()) for h in HABITS}
        chosen[s] = max((h for h in HABITS if h not in chosen.values() and top[h]), key=lambda h: everyone[s][h] / top[h])
    for f in friends:
        s = f["slug"]
        if s not in everyone:
            print(f"  {s}: not enough texts")
            continue
        if "--list" in sys.argv:
            print(f"  {s} options: " + (", ".join(f"{h} {show(HABITS[h][0], everyone[s][h])} (x{l:.1f})" for l, h in leads[s]) or "none"))
        path = ts.OUT_DIR / f"{s}-unique.json"
        kind, title, note = HABITS[chosen[s]]
        path.write_text(json.dumps({"unique": {"value": show(kind, everyone[s][chosen[s]]), "title": title, "note": note}}, indent=2) + "\n")
        print(f"  {s}: {show(kind, everyone[s][chosen[s]])} {title}" + ("" if lead(everyone, s, chosen[s]) else "  (closest: someone else is slightly ahead)"))

if __name__ == "__main__":
    main()
