import Link from "next/link";
import { Logo } from "@/components/Logo";

export default function NotFound() {
  return (
    <main className="mx-auto flex min-h-dvh max-w-xl flex-col items-center justify-center gap-4 px-4 text-center">
      <Logo className="h-12 w-12" />
      <h1 className="font-display text-3xl font-semibold">This page wasn&apos;t shot anywhere we know.</h1>
      <p className="text-muted">यह पेज हमें नहीं मिला।</p>
      <Link href="/" className="rounded-xl bg-accent px-5 py-3 font-semibold text-accent-ink hover:bg-accent-strong">
        Back to ShotSpot
      </Link>
    </main>
  );
}
