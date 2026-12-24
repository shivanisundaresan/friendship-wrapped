// Makes each friend's account and personal code. Run it on this computer only:
//   node scripts/codes.mjs test             two fake friends (Casey, Jordan) with full pages, for trying the site
//   node scripts/codes.mjs remove-test      deletes those two again
//   node scripts/codes.mjs friends          everyone in data/friends.csv; safe to rerun, existing codes don't change
//   node scripts/codes.mjs replace <slug>   a new code for one friend: the old one stops working and they're signed out
// Codes are saved in data/codes.csv (never in Git). Needs SUPABASE_SECRET_KEY in .env.admin, a file the site never reads.
import { randomInt } from "node:crypto";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { runInNewContext } from "node:vm";
import { createClient } from "@supabase/supabase-js";
import { LETTERS, login } from "../lib/code.js";

const at = path => new URL(`../${path}`, import.meta.url);
const CODES = at("data/codes.csv"), HEADER = "slug,display_name,code";
/* The name part comes from the slug, which is already different for friends who share a name: sam-a -> SAMA */
export function makeCode(slug) {
  const four = () => Array.from({ length: 4 }, () => LETTERS[randomInt(LETTERS.length)]).join("");
  const code = `${slug.toUpperCase().replace(/[^A-Z]/g, "")}-${four()}-${four()}`;
  if (!login(code)) throw new Error(`${slug}: the name part of a code needs 2 to 20 letters`);
  return code;
}

export function readCsv(url) {
  const text = readFileSync(url, "utf8").replace(/^\uFEFF/, "");
  if (text.includes('"')) throw new Error(`${url.pathname}: quoted cells aren't supported`);
  const [head, ...rows] = text.trim().split(/\r?\n/).map(line => line.split(","));
  return rows.map(row => Object.fromEntries(head.map((key, i) => [key.trim(), (row[i] ?? "").trim()])));
}

export function env(file, name) {
  const value = existsSync(at(file)) && readFileSync(at(file), "utf8").match(new RegExp(`^${name}=["']?([^"'\\s]+)`, "m"))?.[1];
  if (!value) throw new Error(`Add ${name}=... to ${file}`);
  return value;
}

export const ok = ({ data, error }, doing) => { if (error) throw new Error(`${doing}: ${error.message}`); return data; };

function fakeFriends() {
  const block = readFileSync(at("reel.html"), "utf8").match(/\/\* @data-start[\s\S]*?\/\* @data-end \*\//)[0];
  const reels = JSON.parse(runInNewContext(`${block}; JSON.stringify(REELS)`));
  return Object.entries(reels).map(([name, reel]) => ({ slug: `test-${name}`, ...reel.friend, cards: reel.cards }));
}

async function main([command, slug]) {
  if (!["test", "remove-test", "friends", "replace"].includes(command) || (command === "replace") !== Boolean(slug))
    throw new Error("Use one of: test | remove-test | friends | replace <slug>");

  const settings = await fetch(`${env(".env.local", "SUPABASE_URL")}/auth/v1/settings`, { headers: { apikey: env(".env.local", "SUPABASE_PUBLISHABLE_KEY") } }).then(r => r.json()).catch(() => ({}));
  if (settings.disable_signup === false) console.warn("Warning: public sign-ups are on. In Supabase, turn off Authentication > Sign In / Providers > Allow new users to sign up.");

  const db = createClient(env(".env.local", "SUPABASE_URL"), env(".env.admin", "SUPABASE_SECRET_KEY"), { auth: { persistSession: false, autoRefreshToken: false } });
  const codes = new Map((existsSync(CODES) ? readCsv(CODES) : []).map(row => [row.slug, row]));
  const save = () => writeFileSync(CODES, [HEADER, ...[...codes.values()].map(r => [r.slug, r.display_name, r.code].join(","))].join("\n") + "\n", { mode: 0o600 });
  const { users } = ok(await db.auth.admin.listUsers({ perPage: 1000 }), "Reading accounts");
  const accounts = new Map(users.filter(u => u.app_metadata.slug).map(u => [u.app_metadata.slug, u.id]));

  // the account is changed first, so a failure leaves the old code working and still on file
  const reset = async (id, who, name) => {
    const code = makeCode(who);
    ok(await db.auth.admin.updateUserById(id, { ...login(code), email_confirm: true }), `Changing ${who}'s code`);
    codes.set(who, { slug: who, display_name: name, code }); save();
  };

  if (command === "remove-test") {
    for (const { slug } of fakeFriends()) {
      if (accounts.has(slug)) ok(await db.auth.admin.deleteUser(accounts.get(slug)), `Deleting ${slug}`);
      codes.delete(slug); console.log(`${slug}: removed`);
    }
    return save();
  }

  if (command === "replace") {
    if (!accounts.has(slug)) throw new Error(`${slug} has no account yet`);
    await reset(accounts.get(slug), slug, codes.get(slug)?.display_name ?? slug);
    return console.log(`${slug}: new code saved in data/codes.csv, and the old one no longer works`);
  }

  const list = command === "test" ? fakeFriends() : readCsv(at("data/friends.csv"));
  const names = list.map(f => login(makeCode(f.slug)).email);
  if (new Set(names).size < names.length) throw new Error("Two friends' slugs have the same letters, so their codes would clash");
  for (const f of list) {
    let id = accounts.get(f.slug);
    if (!id) {
      if (!codes.has(f.slug)) { codes.set(f.slug, { slug: f.slug, display_name: f.display_name, code: makeCode(f.slug) }); save(); }
      id = ok(await db.auth.admin.createUser({ ...login(codes.get(f.slug).code), email_confirm: true, app_metadata: { slug: f.slug } }), `Adding ${f.slug}`).user.id;
    } else if (!codes.has(f.slug)) await reset(id, f.slug, f.display_name); // the file was lost
    ok(await db.from("friends").upsert({ user_id: id, display_name: f.display_name, accent_color: f.accent_color, theme: f.theme }), `Saving ${f.slug}`);
    if (f.cards) {
      ok(await db.from("cards").delete().eq("friend_id", id), `Clearing ${f.slug}'s page`);
      for (const [position, card] of f.cards.entries()) ok(await db.from("cards").insert({ ...card, friend_id: id, position }), `Saving ${f.slug}'s page`);
    }
    console.log(`${f.slug}: ready`);
  }
  console.log("Codes are in data/codes.csv");
}

if (process.argv[1] === import.meta.filename) main(process.argv.slice(2)).catch(e => { console.error(e.message); process.exitCode = 1; });
