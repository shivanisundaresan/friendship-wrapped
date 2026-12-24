"use client";
import { useActionState } from "react";
import { openWithCode } from "./actions";
import config from "../config.json" with { type: "json" };

/* a sealed envelope: the friend's personal code breaks the seal */
export default function CodeForm() {
  const [state, action, busy] = useActionState(openWithCode, {});
  return (
    <form action={action} noValidate>
      <div className="envelope">
        <div className="flap" aria-hidden="true" />
        <div className="seal" aria-hidden="true">{config.owner[0]}</div>
        <label className="address">
          <span>your secret code</span>
          <input name="code" autoComplete="off" autoCapitalize="characters" autoCorrect="off" spellCheck={false} maxLength={40}
            placeholder="NAME-XXXX-XXXX" defaultValue={state.typed} key={state.typed} required aria-describedby="message" />
        </label>
      </div>
      <p className="message" id="message" role="status">{state.error}</p>
      <button className="go" disabled={busy}>{busy ? "one sec…" : "open it"}</button>
      <p className="small">You have mail. Your code is in the text from {config.owner}.</p>
    </form>
  );
}
