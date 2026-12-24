import { redirect } from "next/navigation";
import { hasSession } from "../../lib/supabase";
import config from "../../config.json" with { type: "json" };

/* where /reel sends a signed-in friend when there's no page to show them yet, or it couldn't be loaded */
export default async function Waiting({ searchParams }) {
  if (!await hasSession()) redirect("/");
  const trouble = "trouble" in await searchParams;
  return (
    <>
      <div className="envelope">
        <div className="flap" aria-hidden="true" />
        <div className="seal" aria-hidden="true">{config.owner[0]}</div>
        <p className="address note">{trouble ? "stuck in the mail" : "still being wrapped"}</p>
      </div>
      <p className="message" role="status">{trouble ? "Your page can't load right now. Try again in a minute." : "Your page isn't ready yet. Check back soon!"}</p>
      <a className="go" href="/reel">check again</a>
      <form className="small" method="post" action="/sign-out"><button className="link">use a different code</button></form>
    </>
  );
}
