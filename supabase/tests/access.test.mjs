// Can one friend see another's page? Runs the real migration on an in-memory Postgres with two fake friends.
//   npm test
// Sign-in is a stand-in (stub-auth.sql), so repeat these checks on the real Supabase project too.
import { test, before, after } from "node:test";
import assert from "node:assert/strict";
import { readFile, readdir } from "node:fs/promises";
import { runInNewContext } from "node:vm";
import { PGlite } from "@electric-sql/pglite";

const here = new URL(".", import.meta.url);
const A = "aaaaaaaa-0000-4000-8000-000000000001", B = "bbbbbbbb-0000-4000-8000-000000000002";
const TABLES = ["friends", "cards"];
let db, REELS;

/* the fake friends from the prototype page, so the tables are tested with the page's own data */
async function fakeReels() {
  const page = await readFile(new URL("../../reel.html", here), "utf8");
  const block = page.match(/\/\* @data-start[\s\S]*?\/\* @data-end \*\//)[0];
  return JSON.parse(runInNewContext(`${block}; JSON.stringify(REELS)`));
}

/* run as a signed-in friend, a signed-out visitor or the server; everything is undone afterwards */
async function as(role, userId, work) {
  let result;
  await db.transaction(async tx => {
    await tx.query("select set_config('request.jwt.claims', $1, true)", [userId ? JSON.stringify({ sub: userId }) : ""]);
    await tx.exec(`set local role ${role}`);
    result = await work((sql, args) => tx.query(sql, args).then(r => r.rows));
    await tx.rollback();
  });
  return result;
}
const denied = (role, userId, sql) =>
  assert.rejects(as(role, userId, q => q(sql)), /permission denied/, `${role} should not be able to: ${sql}`);
const seesOnly = async (userId, other) => as("authenticated", userId, async q => {
  const cards = await q("select friend_id from cards");
  assert.ok(cards.length > 0, "sees their own cards");
  assert.ok(cards.every(c => c.friend_id === userId), "sees nobody else's cards");
  assert.deepEqual((await q("select user_id from friends")).map(f => f.user_id), [userId]);
  assert.equal((await q("select 1 from cards where friend_id = $1", [other])).length, 0);
  assert.equal((await q("select 1 from friends where user_id = $1", [other])).length, 0);
});

before(async () => {
  db = await PGlite.create();
  await db.exec(await readFile(new URL("stub-auth.sql", here), "utf8"));
  const folder = new URL("../migrations/", here);
  for (const f of (await readdir(folder)).filter(f => f.endsWith(".sql")).sort()) await db.exec(await readFile(new URL(f, folder), "utf8"));
  REELS = await fakeReels();
  // loaded as the server, the way the real import will do it
  await db.exec("set role service_role");
  for (const [id, { friend, cards }] of [[A, REELS.casey], [B, REELS.jordan]]) {
    await db.query("insert into auth.users values ($1)", [id]);
    await db.query("insert into friends values ($1, $2, $3, $4)", [id, friend.display_name, friend.accent_color, friend.theme]);
    for (const [i, c] of cards.entries())
      await db.query(`insert into cards (friend_id, position, type, title, body, photo_path, photo_alt, happened_on, stats)
        values ($1, $2, $3, $4, $5, $6, $7, $8, $9)`,
        [id, i, c.type, c.title, c.body, c.photo_path, c.photo_alt, c.happened_on, c.stats]);
  }
  for (const id of [A, B]) await db.query("insert into storage.objects (bucket_id, name) values ('photos', $1)", [`${id}/photo.jpg`]);
  await db.exec("reset role");
});
after(() => db.close());

test("the server sees both friends' pages", () => as("service_role", null, async q => {
  for (const [id, reel] of [[A, REELS.casey], [B, REELS.jordan]])
    assert.equal((await q("select 1 from cards where friend_id = $1", [id])).length, reel.cards.length);
}));

test("each friend sees only their own page", async () => { await seesOnly(A, B); await seesOnly(B, A); });

test("friends can't change anything, even their own page", async () => {
  for (const t of TABLES) {
    const key = t === "friends" ? "user_id" : "friend_id";
    await denied("authenticated", A, `delete from ${t} where ${key} = '${A}'`);
    await denied("authenticated", A, `update ${t} set ${key} = '${B}'`);
    await denied("authenticated", A, `truncate ${t} cascade`);
  }
  await denied("authenticated", A, `insert into cards (friend_id, position, type) values ('${A}', 99, 'letter')`);
  await denied("authenticated", A, `insert into friends values ('${A}', 'x', '#000000', 'sky')`);
});

test("each friend can open only their own photos, and nobody can change them", async () => {
  const names = (role, id) => as(role, id, q => q("select name from storage.objects")).then(r => r.map(o => o.name));
  assert.deepEqual(await names("authenticated", A), [`${A}/photo.jpg`]);
  assert.deepEqual(await names("authenticated", B), [`${B}/photo.jpg`]);
  assert.deepEqual(await names("authenticated", null), []);
  assert.deepEqual(await names("anon", null), []);
  assert.deepEqual((await db.query("select public from storage.buckets")).rows, [{ public: false }]);
  await assert.rejects(as("authenticated", A, q => q(`insert into storage.objects (bucket_id, name) values ('photos', '${A}/x.jpg')`)), /row-level security/);
  assert.equal((await as("authenticated", A, q => q("delete from storage.objects returning 1"))).length, 0);
  assert.equal((await as("authenticated", A, q => q("update storage.objects set name = 'x' returning 1"))).length, 0);
});

test("a signed-out visitor is refused", async () => {
  for (const t of TABLES) for (const sql of [`select * from ${t}`, `delete from ${t}`, `truncate ${t} cascade`]) await denied("anon", null, sql);
});

test("a session with no user, or an unknown one, sees nothing", async () => {
  for (const id of [null, "cccccccc-0000-4000-8000-000000000003"]) for (const t of TABLES)
    assert.equal((await as("authenticated", id, q => q(`select 1 from ${t}`))).length, 0);
});

test("deleting a friend's account deletes their page and nobody else's", () => as("service_role", null, async q => {
  await q("delete from auth.users where id = $1", [A]);
  assert.equal((await q("select 1 from cards where friend_id = $1", [A])).length, 0);
  assert.deepEqual((await q("select user_id from friends")).map(f => f.user_id), [B]);
}));

test("bad data is refused", async () => {
  const bad = sql => assert.rejects(as("service_role", null, q => q(sql)), /violates check constraint/, sql);
  await bad(`insert into cards (friend_id, position, type) values ('${A}', 99, 'parties')`);
  await bad(`insert into cards (friend_id, position, type, photo_path) values ('${A}', 99, 'memory', 'a/b.jpg')`);
  await bad(`update friends set theme = 'green'`);
  await bad(`update friends set accent_color = 'red; }'`);
});

test("these checks would notice if a table's rules were switched off", async () => {
  for (const t of TABLES) {
    await db.exec(`alter table ${t} disable row level security`);
    try { await assert.rejects(seesOnly(A, B), assert.AssertionError); }
    finally { await db.exec(`alter table ${t} enable row level security`); }
  }
  await seesOnly(A, B);
});
