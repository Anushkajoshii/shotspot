/**
 * Cloudflare Turnstile: a "not a bot" token for the writes strangers can make
 * (suggest a spot, name a frame's film, ask). Off until
 * NEXT_PUBLIC_TURNSTILE_SITE_KEY is set; then Cloudflare's script loads only
 * when one of those is sent, never on page load. Usually nobody sees anything;
 * if Cloudflare wants a click, a small box appears in the corner (ADR-033).
 */

export const TURNSTILE_HEADER = "X-Turnstile-Token";
export const TURNSTILE_ORIGIN = "https://challenges.cloudflare.com";
const SCRIPT = `${TURNSTILE_ORIGIN}/turnstile/v0/api.js?render=explicit`;

export const turnstileSiteKey = () => process.env.NEXT_PUBLIC_TURNSTILE_SITE_KEY ?? "";

type Options = {
  sitekey: string;
  appearance: "interaction-only";
  callback: (token: string) => void;
  "error-callback": () => void;
  "timeout-callback": () => void;
};
export type TurnstileApi = { render: (el: HTMLElement, o: Options) => string; remove: (id: string) => void };

let loading: Promise<TurnstileApi> | null = null;

function load(): Promise<TurnstileApi> {
  const w = window as unknown as { turnstile?: TurnstileApi };
  if (w.turnstile) return Promise.resolve(w.turnstile);
  loading ??= new Promise((resolve, reject) => {
    const s = document.createElement("script");
    s.src = SCRIPT;
    s.async = true;
    s.onload = () => (w.turnstile ? resolve(w.turnstile) : reject(new Error("no turnstile")));
    s.onerror = () => {
      loading = null;
      reject(new Error("turnstile script failed"));
    };
    document.head.append(s);
  });
  return loading;
}

/**
 * Headers to add to a write. {} when Turnstile is off, or when no token came
 * (the API then refuses the write, and the form shows its usual error).
 */
export async function turnstileHeaders(
  siteKey = turnstileSiteKey(),
  loadApi: () => Promise<TurnstileApi> = load,
  timeoutMs = 30_000,
): Promise<Record<string, string>> {
  if (!siteKey || typeof window === "undefined") return {};
  let api: TurnstileApi;
  try {
    api = await loadApi();
  } catch {
    return {};
  }
  const box = document.createElement("div");
  box.style.cssText = "position:fixed;right:16px;bottom:16px;z-index:60";
  document.body.append(box);
  let id = "";
  try {
    const token = await new Promise<string>((resolve, reject) => {
      const timer = setTimeout(() => reject(new Error("timeout")), timeoutMs);
      const done = (fn: () => void) => () => {
        clearTimeout(timer);
        fn();
      };
      id = api.render(box, {
        sitekey: siteKey,
        appearance: "interaction-only",
        callback: (t) => done(() => resolve(t))(),
        "error-callback": done(() => reject(new Error("error"))),
        "timeout-callback": done(() => reject(new Error("timeout"))),
      });
    });
    return { [TURNSTILE_HEADER]: token };
  } catch {
    return {};
  } finally {
    if (id) api.remove(id);
    box.remove();
  }
}
