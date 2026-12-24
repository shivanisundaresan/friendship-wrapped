import { readFile } from "node:fs/promises";
import { join } from "node:path";
import config from "../config.json" with { type: "json" };

const template = readFile(join(process.cwd(), "reel.html"), "utf8");
const DATA_BLOCK = /\/\* @data-start[\s\S]*?\/\* @data-end \*\//;

/* reel.html with its fake friends swapped for this one, so the previews and the real page are the same code */
export async function reelPage(friend, cards, nonce) {
  const page = await template;
  if (!DATA_BLOCK.test(page) || !page.includes("<script>")) throw new Error("reel.html's data block has changed");
  const safe = value => JSON.stringify(value).replace(/</g, "\\u003c"); // text can't close the script tag
  return page
    .replace(DATA_BLOCK, () => `const OWNER = ${safe(config.owner)}, YEAR = ${safe(config.year)};\nconst REELS = ${safe({ friend: { friend, cards } })};`)
    .replace("<script>", `<script nonce="${nonce}">`)
    .replace('<html lang="en">', '<html lang="en" data-live>');
}
