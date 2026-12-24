"""Reads WhatsApp messages for text-stats.py, with the same rules as iMessage.

Works on private copies in data/messages/ (Git ignores them), made from WhatsApp for Mac:

    D="$HOME/Library/Group Containers/group.net.whatsapp.WhatsApp.shared"
    sqlite3 "file:$D/ChatStorage.sqlite?mode=ro" ".backup 'data/messages/whatsapp.sqlite'"
    sqlite3 "file:$D/LID.sqlite?mode=ro"         ".backup 'data/messages/whatsapp-LID.sqlite'"

Without those files everything still works, just without WhatsApp. Stickers and the "only you" stat
use iMessage only. Text is only read in memory, to count emoji.
"""
import re, sqlite3
from collections import Counter, defaultdict

FILES = ("whatsapp.sqlite", "whatsapp-LID.sqlite")
MIN_MESSAGES = 20   # a stray message or two isn't worth mixing in
IMAGE = 1
REAL = (0, IMAGE, 2, 3, 4, 5, 7, 8, 11, 15, 46)   # text, photo, video, voice, contact, place, link, file, gif, sticker, poll


class WhatsApp:
    def __init__(self, folder, start_ns, end_ns, max_group):
        self.db, ids = (sqlite3.connect(f"file:{folder / f}?mode=ro", uri=True) for f in FILES)
        self.window = (start_ns / 1e9, end_ns / 1e9)   # WhatsApp counts in seconds
        # groups often show a private ID ("...@lid") instead of a phone number; this list matches them up
        self.numbers = {self._user(i): self._last10(p) for i, p in ids.execute("SELECT ZIDENTIFIER, ZPHONENUMBER FROM ZWAZACCOUNT") if i and p}

        self.sender, members = {}, defaultdict(set)
        for pk, chat, jid, active in self.db.execute("SELECT Z_PK, ZCHATSESSION, ZMEMBERJID, ZISACTIVE FROM ZWAGROUPMEMBER"):
            self.sender[pk] = self._person(jid)
            if active:
                members[chat].add(self._person(jid))
        me = Counter(p for people in members.values() for p in people).most_common(1)[0][0] if members else None   # I'm in all of my groups
        self.solo, self.groups = {}, {}
        for pk, kind, jid in self.db.execute("SELECT Z_PK, ZSESSIONTYPE, ZCONTACTJID FROM ZWACHATSESSION"):
            if kind == 0:
                self.solo[pk] = self._person(jid)
            elif kind == 1 and members[pk] and len(members[pk] - {me}) + 1 <= max_group:
                self.groups[pk] = members[pk]

    @staticmethod
    def _user(jid):
        return (jid or "").split("@")[0].split(":")[0]

    @staticmethod
    def _last10(number):
        return re.sub(r"\D", "", number)[-10:]

    def _person(self, jid):
        """Last 10 digits of their number, or the private ID if the number isn't known."""
        user = self._user(jid)
        return self._last10(user) if (jid or "").endswith("@s.whatsapp.net") else self.numbers.get(user, user)

    def messages(self, wanted):
        """(sent_ns, from_me, one_on_one, pictures, text) for each message from me or this friend."""
        solo = {c for c, person in self.solo.items() if person in wanted}
        groups = {c for c, people in self.groups.items() if people & wanted}
        chats = [*solo, *groups]
        rows = self.db.execute(f"""
            SELECT m.ZMESSAGEDATE, m.ZISFROMME, m.ZCHATSESSION, m.ZGROUPMEMBER, m.ZMESSAGETYPE, m.ZTEXT, i.ZTITLE
            FROM ZWAMESSAGE m LEFT JOIN ZWAMEDIAITEM i ON i.Z_PK = m.ZMEDIAITEM
            WHERE m.ZMESSAGEDATE >= ? AND m.ZMESSAGEDATE < ?
              AND m.ZCHATSESSION IN ({",".join("?" * len(chats))}) AND m.ZMESSAGETYPE IN ({",".join(map(str, REAL))})""",
            [*self.window, *chats])
        found = [(int(sent * 1e9), bool(mine), chat in solo, int(kind == IMAGE), text or (caption if kind in (IMAGE, 2) else "") or "")
                 for sent, mine, chat, member, kind, text, caption in rows
                 if mine or chat in solo or self.sender.get(member) in wanted]
        return found if len(found) >= MIN_MESSAGES else []
