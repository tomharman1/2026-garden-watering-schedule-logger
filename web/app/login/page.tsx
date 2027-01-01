import { SignIn } from "@/components/sign-in";

export default async function LoginPage({
  searchParams,
}: {
  searchParams: Promise<{ error?: string }>;
}) {
  const { error } = await searchParams;
  return (
    <main className="mx-auto max-w-sm py-24 text-center">
      <h1 className="text-2xl font-semibold">Garden watering</h1>
      <p className="mt-2 mb-8 text-muted">Sign in to see your water use.</p>
      <SignIn failed={error !== undefined} />
    </main>
  );
}
