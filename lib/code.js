/* A personal code looks like CASEY-7KQ4-X9TM: the friend's name, then 8 random characters that keep it secret.
   No 0/O, 1/I/L or U, so it survives being read off a phone. */
export const LETTERS = "23456789ABCDEFGHJKMNPQRSTVWXYZ";
const SHAPE = new RegExp(`^([A-Z]{2,20})([${LETTERS}]{8})$`);

/* However it was typed (lowercase, spaces, no dashes) -> the Supabase login behind it, or null if it can't be a code.
   Each friend's account has a made-up address that can't receive mail; the code itself is the password. */
export function login(input) {
  const code = String(input ?? "").toUpperCase().replace(/[^A-Z0-9]/g, "");
  const [, name] = code.match(SHAPE) ?? [];
  return name ? { email: `${name.toLowerCase()}@friends.invalid`, password: code } : null;
}
