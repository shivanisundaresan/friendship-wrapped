import { redirect } from "next/navigation";
import { hasSession } from "../lib/supabase";
import CodeForm from "./code-form";

export default async function Home() {
  if (await hasSession()) redirect("/reel"); // which sends them back here if the session has ended
  return <CodeForm />;
}
