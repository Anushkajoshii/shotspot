/** The public address of the website, e.g. https://shotspot-by-aj.vercel.app */
export const SITE_URL = (process.env.NEXT_PUBLIC_SITE_URL ?? "http://localhost:3000").replace(/\/$/, "");

export const REPO_URL = "https://github.com/Anushkajoshii/shotspot";
export const ISSUES_URL = `${REPO_URL}/issues`;

/**
 * The address shown for questions, grievances and takedowns, from
 * NEXT_PUBLIC_CONTACT_EMAIL. Empty (and the site points to GitHub issues)
 * until one is set or if it doesn't look like an address.
 */
export function contactEmail(value = process.env.NEXT_PUBLIC_CONTACT_EMAIL ?? ""): string {
  const v = value.trim();
  return /^[^\s@<>"']+@[^\s@<>"']+\.[a-z]{2,}$/i.test(v) ? v : "";
}
