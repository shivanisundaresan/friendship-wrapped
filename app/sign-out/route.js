import { redirect } from "next/navigation";
import { clearSession, supabase } from "../../lib/supabase";

export async function POST() {
  await (await supabase()).auth.signOut({ scope: "local" });
  await clearSession(); // even if Supabase couldn't be reached
  redirect("/");
}
