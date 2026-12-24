import { randomBytes } from "node:crypto";
import { redirect } from "next/navigation";
import { linkPhotos } from "../../lib/photos";
import { reelPage } from "../../lib/reel-page";
import { clearSession, supabase } from "../../lib/supabase";

export const dynamic = "force-dynamic";
const CARD = "type, title, body, photo_path, photo_alt, happened_on, stats";

export async function GET() {
  const db = await supabase();
  const { data: { user }, error } = await db.auth.getUser(); // asks Supabase, rather than trusting the cookie
  if (!user) {
    if (error && (!error.status || error.status >= 500) && error.name !== "AuthSessionMissingError")
      redirect("/waiting?trouble");
    await clearSession();
    redirect("/");
  }

  // the database's rules already limit this to their own rows; asking for them by ID is a second lock
  const [friend, cards] = await Promise.all([
    db.from("friends").select("display_name, accent_color, theme").eq("user_id", user.id).maybeSingle(),
    db.from("cards").select(CARD).eq("friend_id", user.id).order("position")
  ]);
  if (friend.error || cards.error) {
    console.error("page not loaded:", (friend.error ?? cards.error).code);
    redirect("/waiting?trouble");
  }
  if (!friend.data || !cards.data.length) redirect("/waiting");

  const nonce = randomBytes(16).toString("base64");
  return new Response(await reelPage(friend.data, await linkPhotos(db, cards.data), nonce), {
    headers: {
      "Cache-Control": "private, no-store",
      "Content-Type": "text/html; charset=utf-8",
      "Content-Security-Policy": [
        "default-src 'none'", `script-src 'nonce-${nonce}'`,
        "style-src 'unsafe-inline' https://fonts.googleapis.com", "font-src https://fonts.gstatic.com",
        `img-src 'self' data: ${new URL(process.env.SUPABASE_URL).origin}`,
        "form-action 'self'", "base-uri 'none'", "frame-ancestors 'none'"
      ].join("; ")
    }
  });
}
