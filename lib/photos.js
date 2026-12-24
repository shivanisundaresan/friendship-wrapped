const BUCKET = "photos", HOURS = 24;

/* Swaps each private photo path for a link that stops working after a day. The links are made as the
   signed-in friend, so the bucket's own rule decides which files they can open. A photo that can't be
   linked is left out, and the page shows its stand-in. */
export async function linkPhotos(db, cards) {
  const holders = cards.flatMap(c => [c, ...(c.stats?.items ?? [])]).filter(x => x.photo_path);
  if (!holders.length) return cards;
  const { data, error } = await db.storage.from(BUCKET).createSignedUrls(holders.map(x => x.photo_path), HOURS * 3600);
  if (error) console.error("photos not linked:", error.name);
  const links = new Map((data ?? []).filter(d => d.signedUrl && !d.error).map(d => [d.path, d.signedUrl]));
  if (!error && links.size < new Set(holders.map(x => x.photo_path)).size) console.error("some photos not linked");
  for (const x of holders) x.photo_path = links.get(x.photo_path) ?? null;
  return cards;
}
