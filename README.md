# Friendship wrapped

A private "year in review" page for each of your friends. You text each friend a personal code. It opens an envelope with a letter from you, your photos together, and stats from your texts: how many you sent, your top emoji and stickers, your busiest month, and one thing only they do.

**Using an AI assistant?** [Start here](#set-it-up-with-an-ai-assistant).

**See it first:** download the repo and open `reel.html` in a browser. It has two made-up friends, Casey and Jordan. The switch at the bottom of the full page changes between them.

## Set it up with an AI assistant

Use an assistant that can run commands on your Mac, like Claude Code, Codex or Cursor. Open it in an empty folder and paste this:

```text
Help me make my own friendship wrapped with
https://github.com/shivanisundaresan/friendship-wrapped

Clone it (don't fork it), then read README.md, starting with
"Instructions for AI assistants", and follow it one step at a time.
Do what you can yourself. When a step needs me, tell me exactly what
to click or type, then wait. Start by asking me the setup questions.
```

You'll still write the letters, choose the photos, and sign in to Supabase and Vercel yourself.

### Instructions for AI assistants

**Goal:** a private website where each friend enters a personal code and sees only their own page.

**Ask first, then start:**
1. What name should friends see, which year is it for, and what's your time zone?
2. Which friends? For each one: name, pink (`blush`) or blue (`sky`), and the phone numbers or emails they text from. The person can type those into `data/friends.csv` themselves if they'd rather not share them with you.
3. Should WhatsApp count too?

**Follow these steps in order.** The details are in the numbered sections below. Don't move on until the check passes.

| Step | You do | The person does | Check |
|---|---|---|---|
| 1. Set up | Install, copy the example friends file, fill in `config.json` | Answers your questions | `npm test` has no failures, and `git config core.hooksPath` prints `.githooks` |
| 2. Friends | Fill in `data/friends.csv` | Confirms the list | One row per friend, and every `slug` is different |
| 3. Texts | Give them the copy commands, then run the three stats scripts | Turns on Full Disk Access for their terminal, runs the copy commands, turns it off again | `data/stats/` has a `<slug>.json` for each friend |
| 4. Letters and photos | Run `build-previews.py`, and list what's missing | Writes the letters, adds photos and captions, looks at every preview | The script says `complete` for each friend, or the person is happy without photos |
| 5. Supabase | Tell them what to paste and click | Creates the project, runs the SQL, changes the two settings, fills in both `.env` files | The SQL editor says `ALL CHECKS PASSED` |
| 6. Codes and pages | Run `codes.mjs friends`, then `publish.mjs` | Says yes before anything is uploaded | Every friend says `online`, with no sign-up warning |
| 7. Launch | Help them push to a new **private** repo | Imports it to Vercel, adds two settings, tries a code on their phone, texts the codes | The code opens the right page, with its photos |

**Rules:**
- **Don't read private files.** Never open or print `data/messages/`, `data/codes.csv`, `.env.local` or `.env.admin`. The scripts read them for you, and anything you open may be sent to your AI provider. Open letters and photos only if the person asks.
- **Never ask for keys or passwords in chat.** The person puts keys straight into the `.env` files. `SUPABASE_SECRET_KEY` goes only in `.env.admin`, never on Vercel.
- **Keep their copy private.** Don't fork, because a fork of a public repo is public too. The clone still points at the public repo, so change `origin` before the first push. Never force anything in `data/` into Git or turn off the commit guard.
- **Don't invent anything.** Letters and captions should be the person's own words. If they ask for a draft, use only what they tell you, and have them check every memory and feeling in it.
- **Ask before** uploading pages, creating a repo, deploying, or deleting anything. Never text friends yourself.
- **If a check fails,** show the error and fix the cause. Don't loosen the database rules or edit the tests to get past it.
- **Before changing code,** read `AGENTS.md`. Most changes only need `config.json` and `data/`. The page's design is all in `reel.html`.

**When it's done:** remind them to delete `data/messages/`, and run `node scripts/codes.mjs remove-test` if you added the made-up friends.

## What you need

- A **Mac** with Messages, for the text stats. WhatsApp for Mac is optional.
- [Node.js](https://nodejs.org) 22 or newer, and Python 3.9 or newer
- [ImageMagick](https://imagemagick.org) and Pillow: `brew install imagemagick` and `pip3 install pillow`
- A [Supabase](https://supabase.com) project (database, sign-in and photos) and a [Vercel](https://vercel.com) account (the website)

## 1. Set up the project

```bash
git clone https://github.com/shivanisundaresan/friendship-wrapped.git friendship-wrapped
cd friendship-wrapped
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

1. Create an empty **private** repo on GitHub, then push your copy to it. Don't fork this one, because forks of a public repo are public too.

   ```bash
   git remote set-url origin <your private repo's address>
   git add config.json
   git commit -m "Add my settings"
   git push -u origin main
   ```

   Then import it at [vercel.com/new](https://vercel.com/new).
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
