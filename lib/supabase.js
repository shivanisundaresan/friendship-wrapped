import { createServerClient } from "@supabase/ssr";
import { cookies } from "next/headers";

const secure = process.env.NODE_ENV === "production";
const cookieOptions = { httpOnly: true, secure, sameSite: "lax", path: "/" };

/* A client for one request, acting as whoever is signed in. It only ever has the publishable key,
   so the database's own rules decide what it can read. Page scripts can't read the session cookie. */
export async function supabase() {
  const jar = await cookies();
  return createServerClient(process.env.SUPABASE_URL, process.env.SUPABASE_PUBLISHABLE_KEY, {
    cookieOptions,
    cookies: {
      getAll: () => jar.getAll(),
      setAll: list => list.forEach(({ name, value, options }) => jar.set(name, value, options))
    }
  });
}

const isSession = c => /^sb-.+-auth-token/.test(c.name);
export const hasSession = async () => (await cookies()).getAll().some(isSession);
export async function clearSession() {
  const jar = await cookies();
  jar.getAll().filter(isSession).forEach(c => jar.delete(c.name));
}
