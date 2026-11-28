/** ShotSpot mark: a map pin with a film-strip notch. */
export function Logo({ className = "h-7 w-7" }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden="true">
      <path
        d="M16 2C9.9 2 5 6.8 5 12.8 5 20.6 16 30 16 30s11-9.4 11-17.2C27 6.8 22.1 2 16 2Z"
        fill="var(--accent)"
      />
      <rect x="10" y="8.5" width="12" height="8.5" rx="1.6" fill="var(--accent-ink)" />
      <path d="M14.4 10.6v4.3l3.7-2.15-3.7-2.15Z" fill="var(--accent)" />
    </svg>
  );
}
