# Friendship reel

A private "year in review" page for each of your friends. You text each friend a personal code. It opens an envelope with a letter from you, your photos together, and stats from your texts: how many you sent, your top emoji and stickers, your busiest month, and one thing only they do.

**See it first:** download the repo and open `reel.html` in a browser. It has two made-up friends, Casey and Jordan. The switch at the bottom of the full page changes between them.

## What you need

- A **Mac** with Messages, for the text stats. WhatsApp for Mac is optional.
- [Node.js](https://nodejs.org) 22 or newer, and Python 3.9 or newer
- [ImageMagick](https://imagemagick.org) and Pillow: `brew install imagemagick` and `pip3 install pillow`
- A [Supabase](https://supabase.com) project (database, sign-in and photos) and a [Vercel](https://vercel.com) account (the website)

## 1. Set up the project

```bash
git clone <this repo's address> friendship-reel
cd friendship-reel
npm install
npm test
mkdir -p data
cp examples/friends.csv data/friends.csv
```

`npm install` also turns on a commit guard that blocks private files from being committed. Check it with `git config core.hooksPath`, which should print `.githooks`.

Then edit `config.json`:

| Setting | What it is |
|---|---|
| `owner` | Your name, as friends will see it |
| `year` | The year to look back on |
| `timezone` | Your time zone, like `America/Los_Angeles` |
| `max_group` | The biggest group chat to count, including you |

## 2. Add your friends

Everything about your friends goes in `data/`, which Git ignores.

In `data/friends.csv`, replace the examples with your friends. Don't use commas or quotes inside a cell.

| Column | What it is |
|---|---|
| `slug` | A short ID like `casey`, used for their folder and code. Two friends with the same name need different ones: `sam-a`, `sam-b` |
| `display_name` | The name on their page |
| `theme` | `blush` (pink) or `sky` (blue) |
| `accent_color` | A color like `#F2B9C8` |
| `handles` | The phone numbers and emails they text from, separated by `\|`. These are never uploaded |

## 3. Count your texts

The scripts read a copy of your messages on your own computer. They save only numbers, dates, emoji and sticker pictures, never what anyone wrote.

Your terminal needs **Full Disk Access** to make the copy (System Settings → Privacy & Security). Turn it off again afterwards.

```bash
mkdir -p data/messages
cp ~/Library/Messages/chat.db* data/messages/
cp -R ~/Library/Messages/StickerCache data/messages/
python3 scripts/text-stats.py
python3 scripts/stickers.py
python3 scripts/unique-stats.py
```

- **WhatsApp:** the commands for copying it are at the top of `scripts/whatsapp.py`. Do that before running `text-stats.py`.
- **Leave out a sticker:** each friend's `data/<slug>/stickers.html` shows them all. List IDs to skip in `data/<slug>/stickers-skip.txt`.
- **Choose a different standout stat:** run `unique-stats.py --list`, then add a line like `casey,night_owl` to `data/unique-picks.csv`.

Look through the results yourself, and **delete `data/messages/` when you're done**. It's a full copy of your messages.

## 4. Add letters and photos

For each friend, in `data/<slug>/`:

1. Write `letter.md`, with a blank line between paragraphs. The page signs it for you.
2. Put up to 5 photos in `photos/`.
3. Run `python3 scripts/build-previews.py`. It adds a row to `memories.csv` for each photo.
4. Fill in `title` (the caption) and `photo_alt` (a description for screen readers). The date and story are optional.
5. Run it again and open `data/previews.html` to see every page.

Photos are shrunk, and their location data is removed.

## 5. Set up Supabase

1. In the SQL Editor, run both files in `supabase/migrations/`, in order.
2. Run `supabase/tests/check-live.sql` there too. It should say **ALL CHECKS PASSED**.
3. Under **Authentication → Sign In / Providers**, turn **off** "Allow new users to sign up". Leave the Email provider on: codes use it, though no email is ever sent.
4. Under **Authentication → Rate Limits**, raise sign-ins to about 150 per 5 minutes. Friends may share one limit, because they all sign in through your website.
5. Copy `.env.example` to `.env.local` and fill in the project URL and publishable key.
6. Create `.env.admin` with one line: `SUPABASE_SECRET_KEY=` followed by your secret key. That key can read everything, so it never goes in Git or on Vercel.

## 6. Make codes and put the pages online

```bash
node scripts/codes.mjs friends
node scripts/publish.mjs
```

Codes are saved in `data/codes.csv`. To see a page on your own computer, run `npm run dev` and open http://localhost:3000.

| Command | What it does |
|---|---|
| `node scripts/codes.mjs friends` | Makes a code for everyone. Existing codes don't change |
| `node scripts/codes.mjs replace <slug>` | Gives one friend a new code, if theirs got shared |
| `node scripts/codes.mjs test` | Adds the two made-up friends, for trying things out |
| `node scripts/codes.mjs remove-test` | Removes them |
| `node scripts/publish.mjs [slug]` | Puts pages online, or updates them. Codes stay the same |

## 7. Launch

1. Push your copy to a **private** GitHub repo and import it at [vercel.com/new](https://vercel.com/new).
2. Add two environment variables: `SUPABASE_URL` and `SUPABASE_PUBLISHABLE_KEY`. Nothing from `.env.admin`.
3. Deploy, then try a code on your phone.
4. Text each friend the link and their code.

## How it stays private

- **A code opens one page.** Behind each code is a Supabase account with a made-up address, and the code is its password. The random part has about 656 billion possibilities, and Supabase limits wrong guesses. Anyone who has a code can open that page, so send it to the right person.
- **The database decides who sees what.** Its rules let a signed-in friend read only their own page and photos, and change nothing. `npm test` tries to break them.
- **Photos have no public address.** They open through links that expire after a day.
- **Your messages stay on your computer.** So do phone numbers, codes and the secret key.

**To delete a friend's data:** in Supabase, delete their account under Authentication, which deletes their page, and delete their folder in the `photos` bucket. The folder is named after their user ID.

**Please be kind with it.** Ask before you quote someone or include a sensitive story, and leave out anything they told you in confidence.

## How it's built

| Where | What |
|---|---|
| `reel.html` | The whole page. Each object is defined in `PIECES`, placed by `LAYOUT` and styled by `THEMES`. The playthrough order is `SCENES` |
| `app/`, `lib/` | The Next.js site: the envelope, sign-in and `/reel`, which puts the friend's data into `reel.html` |
| `scripts/` | Everything you run on your own computer |
| `supabase/` | Tables, privacy rules and their tests |

Anything a friend has no data for is left off their page.

## License

[MIT](LICENSE)
