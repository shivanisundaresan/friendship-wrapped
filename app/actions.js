"use server";
import { redirect } from "next/navigation";
import { login } from "../lib/code";
import { supabase } from "../lib/supabase";

export async function openWithCode(_previous, form) {
  const typed = String(form.get("code") ?? "").slice(0, 40); // put back so a typo can be fixed, not retyped
  const who = login(typed);
  if (!who) return { error: "That doesn't look like a full code.", typed };

  const { error } = await (await supabase()).auth.signInWithPassword(who);
  if (!error) redirect("/reel");
  console.warn("code refused:", error.code ?? error.name); // never the code itself
  if (error.status === 429) return { error: "Too many tries. Wait a few minutes.", typed };
  if (error.code === "invalid_credentials") return { error: "That code didn't work. Check it for typos.", typed };
  return { error: "Something went wrong on our end. Try again in a minute.", typed };
}
