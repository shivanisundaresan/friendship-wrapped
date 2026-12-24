import { test } from "node:test";
import assert from "node:assert/strict";
import { linkPhotos } from "../lib/photos.js";

const cards = () => [
  { type: "memory", photo_path: "me/a.jpg" }, { type: "memory", photo_path: "me/gone.jpg" }, { type: "letter", photo_path: null },
  { type: "top_stickers", stats: { items: [{ count: 2, photo_path: "me/s.webp" }] } }
];
const fake = reply => ({ storage: { from: bucket => { assert.equal(bucket, "photos"); return { createSignedUrls: async paths => reply(paths) }; } } });

test("photos and stickers get links, and one that's missing is left out", async () => {
  const out = await linkPhotos(fake(paths => ({ data: paths.map(p => p.includes("gone")
    ? { path: null, error: "not found", signedUrl: null } : { path: p, error: null, signedUrl: `https://x/${p}?token=t` }) })), cards());
  assert.deepEqual(out.map(c => c.photo_path), ["https://x/me/a.jpg?token=t", null, null, undefined]);
  assert.equal(out[3].stats.items[0].photo_path, "https://x/me/s.webp?token=t");
});

test("the page still opens if photo storage is down", async () => {
  const out = await linkPhotos(fake(() => ({ data: null, error: new Error("down") })), cards());
  assert.ok(out.every(c => !c.photo_path) && out[3].stats.items[0].photo_path === null);
});
