import { test } from "node:test";
import assert from "node:assert/strict";
import { login } from "../lib/code.js";
import { makeCode } from "../scripts/codes.mjs";

test("a code works however it's typed", () => {
  const right = { email: "casey@friends.invalid", password: "CASEY7KQ4X9TM" };
  for (const typed of ["CASEY-7KQ4-X9TM", " casey 7kq4 x9tm ", "casey7kq4x9tm", "Casey–7KQ4–X9TM"]) assert.deepEqual(login(typed), right);
});

test("things that can't be a code are refused", () => {
  for (const bad of ["", "casey", "CASEY-7KQ4", "7KQ4-X9TM", "CASEY-7KQ4-X9T0", "CASEY-7KQ4-X9TM-22", "<script>", null]) assert.equal(login(bad), null);
});

test("new codes carry the friend's name, are always different, and work", () => {
  assert.match(makeCode("casey"), /^CASEY-.{4}-.{4}$/);
  assert.equal(new Set(Array.from({ length: 500 }, () => makeCode("casey"))).size, 500);
  assert.notEqual(login(makeCode("sam-a")).email, login(makeCode("sam-b")).email);
  assert.throws(() => makeCode("7"), /letters/);
});
