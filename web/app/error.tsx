"use client";

export default function ErrorPage({ error }: { error: Error }) {
  return (
    <main className="py-16 text-center">
      <h1 className="text-xl font-semibold">Something went wrong</h1>
      <p className="mt-2 text-muted">{error.message}</p>
      <button className="mt-6 min-h-11 rounded-lg border border-line bg-card px-4" onClick={() => location.reload()}>
        Try again
      </button>
    </main>
  );
}
