import { test } from "node:test";
import assert from "node:assert/strict";
import { cardsIn, publish } from "../scripts/publish.mjs";

const page = cards => `x /* @data-start */\nconst OWNER = "Riley", YEAR = 2026;\nconst REELS = ${JSON.stringify({ casey: { friend: {}, cards } })};\n/* @data-end */ y`;
const jpg = "data:image/jpeg;base64,/9j/2Q==";
const memory = { type: "memory", title: "Beach; day", body: "", photo_alt: "A beach", photo_path: jpg, happened_on: "" };

test("a finished preview is read back, with blanks as nulls", () => {
  const [m] = cardsIn(page([memory]), "casey");
  assert.deepEqual([m.title, m.body, m.happened_on, m.stats], ["Beach; day", null, null, null]);
});

test("an unfinished preview is refused", () => {
  for (const c of [{ type: "letter", body: "Casey, [your letter goes here]." }, { ...memory, title: "[memory 1 title]" }, { ...memory, photo_path: null }])
    assert.throws(() => cardsIn(page([c]), "casey"), /placeholders|missing/);
});

test("photos go in the friend's own folder, and ones no longer used are deleted", async () => {
  const log = [], yes = { data: null, error: null };
  const db = {
    storage: { from: () => ({ upload: async p => (log.push(["upload", p]), yes), list: async () => ({ data: [{ name: "old.jpg" }], error: null }), remove: async p => (log.push(["remove", ...p]), yes) }) },
    from: () => ({ delete: () => ({ eq: async (_, id) => (log.push(["clear", id]), yes) }), insert: async rows => (log.push(["insert", rows]), yes) })
  };
  assert.equal(await publish(db, "id-1", cardsIn(page([memory, { type: "top_stickers", stats: { items: [{ count: 1, photo_path: "data:image/webp;base64,UklGRg==" }] } }]), "casey")), 2);
  assert.deepEqual(log.map(l => l[0]), ["upload", "upload", "clear", "insert", "remove"]);
  assert.match(log[0][1], /^id-1\/\w{20}\.jpg$/); assert.match(log[1][1], /^id-1\/\w{20}\.webp$/);
  const rows = log[3][1];
  assert.equal(rows[0].photo_path, log[0][1]); assert.equal(rows[1].stats.items[0].photo_path, log[1][1]);
  assert.ok(rows.every((r, i) => r.friend_id === "id-1" && r.position === i));
  assert.deepEqual(log[4], ["remove", "id-1/old.jpg"]);
});
