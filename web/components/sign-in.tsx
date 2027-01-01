"use client";

import { useState } from "react";
import { createClient } from "@/lib/supabase/client";

export function SignIn({ failed }: { failed: boolean }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(failed);

  async function signIn() {
    setBusy(true);
    const { error } = await createClient().auth.signInWithOAuth({
      provider: "google",
      options: { redirectTo: `${location.origin}/auth/callback` },
    });
    if (error) {
      setError(true);
      setBusy(false);
    }
  }

  return (
    <>
      <button
        onClick={signIn}
        disabled={busy}
        className="min-h-11 w-full rounded-lg border border-line bg-card px-4 font-medium disabled:opacity-60"
      >
        {busy ? "Opening Google…" : "Sign in with Google"}
      </button>
      {error && <p role="alert" className="mt-4 text-sm">Sign-in didn’t work. Please try again.</p>}
    </>
  );
}
