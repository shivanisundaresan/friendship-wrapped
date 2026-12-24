// Puts finished pages online, exactly as they look in data/<slug>/preview.html. Run it on this computer only:
//   node scripts/publish.mjs               everyone in data/friends.csv
//   node scripts/publish.mjs casey         one or more friends by slug
// Safe to rerun: it replaces that friend's page and deletes photos the page no longer uses.
// Run codes.mjs first, so each friend has an account. Needs SUPABASE_SECRET_KEY in .env.admin.
import { createHash } from "node:crypto";
import { existsSync, readFileSync } from "node:fs";
import { createClient } from "@supabase/supabase-js";
import { env, ok, readCsv } from "./codes.mjs";

const at = path => new URL(`../${path}`, import.meta.url);
const FIELDS = ["type", "title", "body", "photo_path", "photo_alt", "happened_on", "stats"];
const UNFINISHED = /\[your letter goes here\]|\[memory \d+ title\]/;

/* the cards inside a preview, or an error if it still has blanks to fill in */
export function cardsIn(page, slug) {
  const block = page.match(/\/\* @data-start[\s\S]*?\/\* @data-end \*\//)[0];
  const { cards } = JSON.parse(block.slice(block.indexOf("REELS = ") + 8, block.lastIndexOf(";")))[slug];
  if (cards.some(c => UNFINISHED.test(`${c.title} ${c.body}`))) throw new Error("the preview still has [placeholders] to fill in");
  if (cards.some(c => c.type === "memory" && !c.photo_path)) throw new Error("a photo listed in memories.csv is missing");
  return cards.map(c => Object.fromEntries(FIELDS.map(k => [k, c[k] === undefined || c[k] === "" ? null : c[k]])));
}

/* photos go into the private bucket first, then the page that points at them */
export async function publish(db, id, cards) {
  const photos = db.storage.from("photos"), used = new Set();
  for (const x of cards.flatMap(c => [c, ...(c.stats?.items ?? [])]).filter(x => x.photo_path)) {
    const [, mime, base64] = x.photo_path.match(/^data:(image\/(?:jpeg|webp));base64,(.+)$/);
    const bytes = Buffer.from(base64, "base64");
    const file = `${createHash("sha256").update(bytes).digest("hex").slice(0, 20)}.${mime === "image/webp" ? "webp" : "jpg"}`;
    ok(await photos.upload(`${id}/${file}`, bytes, { contentType: mime, upsert: true }), "Uploading a photo");
    x.photo_path = `${id}/${file}`; used.add(file);
  }
  ok(await db.from("cards").delete().eq("friend_id", id), "Clearing the old page");
  ok(await db.from("cards").insert(cards.map((c, position) => ({ ...c, friend_id: id, position }))), "Saving the page");
  const old = ok(await photos.list(id, { limit: 1000 }), "Listing photos").map(f => f.name).filter(name => !used.has(name));
  if (old.length) ok(await photos.remove(old.map(name => `${id}/${name}`)), "Deleting old photos");
  return used.size;
}

async function main(only) {
  const friends = readCsv(at("data/friends.csv")).map(f => f.slug), unknown = only.filter(s => !friends.includes(s));
  if (unknown.length) throw new Error(`Not in data/friends.csv: ${unknown.join(", ")}`);
  const db = createClient(env(".env.local", "SUPABASE_URL"), env(".env.admin", "SUPABASE_SECRET_KEY"), { auth: { persistSession: false, autoRefreshToken: false } });
  const bucket = ok(await db.storage.getBucket("photos"), "Finding the photo bucket (did you run both files in supabase/migrations?)");
  if (bucket.public) throw new Error("Stopped: the photos bucket is public. Make it private in Supabase first.");
  const { users } = ok(await db.auth.admin.listUsers({ perPage: 1000 }), "Reading accounts");
  const accounts = new Map(users.map(u => [u.app_metadata.slug, u.id]));
  for (const slug of only.length ? only : friends) {
    try {
      const preview = at(`data/${slug}/preview.html`);
      if (!existsSync(preview)) throw new Error("no preview yet, so run build-previews.py");
      if (!accounts.has(slug)) throw new Error("no account yet, so run codes.mjs friends");
      const photos = await publish(db, accounts.get(slug), cardsIn(readFileSync(preview, "utf8"), slug));
      console.log(`${slug}: online, with ${photos} photos and stickers`);
    } catch (e) { console.error(`${slug}: not published: ${e.message}`); process.exitCode = 1; }
  }
}

if (process.argv[1] === import.meta.filename) main(process.argv.slice(2)).catch(e => { console.error(e.message); process.exitCode = 1; });
