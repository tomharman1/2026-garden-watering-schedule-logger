// Next.js only inlines NEXT_PUBLIC_ values that are written out in full.
const url = process.env.NEXT_PUBLIC_SUPABASE_URL;
const key = process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY;

export function supabaseEnv() {
  if (!url || !key) {
    throw new Error("Supabase settings are missing. Copy .env.example to .env.local and fill it in.");
  }
  if (key.startsWith("sb_secret_")) {
    throw new Error("Use the publishable key here. The secret key must never be in a website.");
  }
  return { url, key };
}
