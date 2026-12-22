/**
 * Shown the moment a link is clicked, while the next page is built.
 *
 * Every page renders per request (the CSP nonce needs it, see layout.tsx), so
 * without this a click showed nothing until the server answered, which on a
 * phone could be a second or two and felt like a dead link. It also lets
 * Next.js prefetch this shell for links on screen, so the switch is instant.
 *
 * Only for the pages in (browse), which always exist. Place, title, star and
 * city pages can be missing, and must be able to answer 404 (see ListLink).
 */
export default function Loading() {
  return (
    <div role="status" aria-live="polite" aria-busy="true" className="flex min-h-dvh flex-col">
      <span className="sr-only">Loading…</span>
      <div className="h-0.5 w-full overflow-hidden bg-surface-2" aria-hidden="true">
        <div className="loading-bar h-full w-1/3 bg-accent" />
      </div>
      <div className="mx-auto flex w-full max-w-6xl items-center justify-between px-4 py-5 sm:px-6" aria-hidden="true">
        <div className="h-8 w-32 animate-pulse rounded-lg bg-surface-2" />
        <div className="h-8 w-40 animate-pulse rounded-lg bg-surface-2" />
      </div>
      <div className="mx-auto w-full max-w-6xl flex-1 px-4 sm:px-6" aria-hidden="true">
        <div className="mt-6 h-10 w-2/3 max-w-md animate-pulse rounded-xl bg-surface-2" />
        <div className="mt-3 h-4 w-1/2 max-w-sm animate-pulse rounded bg-surface-2" />
        <div className="mt-8 grid grid-cols-1 gap-4 sm:grid-cols-3">
          <div className="h-40 animate-pulse rounded-2xl bg-surface-2 sm:col-span-2" />
          <div className="h-40 animate-pulse rounded-2xl bg-surface-2" />
        </div>
      </div>
    </div>
  );
}
