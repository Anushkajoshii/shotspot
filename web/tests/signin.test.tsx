import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import en from "@/i18n/dictionaries/en.json";

const exchange = vi.fn();
const setCookie = vi.fn();
vi.mock("next/headers", () => ({ cookies: async () => ({ getAll: () => [], set: setCookie }) }));
vi.mock("@supabase/ssr", () => ({
  createServerClient: () => ({ auth: { exchangeCodeForSession: exchange } }),
  createBrowserClient: () => browserClient,
}));
const browserClient = {
  auth: {
    signInWithOtp: vi.fn(),
    signInWithOAuth: vi.fn(),
    getUser: vi.fn().mockResolvedValue({ data: { user: null } }),
    onAuthStateChange: vi.fn(() => ({ data: { subscription: { unsubscribe: vi.fn() } } })),
  },
};

import { GET } from "@/app/auth/callback/route";
import { safeNext } from "@/lib/auth/browser";
import { SignInForm } from "@/components/SignInForm";

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

describe("where people go after signing in", () => {
  it("only ever to a page on ShotSpot", () => {
    expect(safeNext("/hi/place/3-x")).toBe("/hi/place/3-x");
    for (const bad of ["https://evil.example", "//evil.example", "/\\evil.example", "", null, undefined]) {
      expect(safeNext(bad)).toBe("/en/me");
    }
  });
});

describe("GET /auth/callback", () => {
  const call = (qs: string) => GET(new Request(`https://shotspot.test/auth/callback?${qs}`));

  it("exchanges the one-time code and continues to the page", async () => {
    exchange.mockResolvedValue({ error: null });
    const res = await call("code=abc&next=%2Fhi%2Fme");
    expect(exchange).toHaveBeenCalledWith("abc");
    expect(res.headers.get("location")).toBe("https://shotspot.test/hi/me");
  });

  it("never redirects to another site", async () => {
    exchange.mockResolvedValue({ error: null });
    const res = await call("code=abc&next=https%3A%2F%2Fevil.example");
    expect(res.headers.get("location")).toBe("https://shotspot.test/en/me");
  });

  it("a missing or expired code goes back to sign-in with a message", async () => {
    expect((await call("next=%2Fen%2Fme")).headers.get("location")).toBe("https://shotspot.test/en/signin?error=link");
    exchange.mockResolvedValue({ error: { message: "expired" } });
    expect((await call("code=old&next=%2Fhi%2Fme")).headers.get("location")).toBe("https://shotspot.test/hi/signin?error=link");
  });
});

describe("sign-in form", () => {
  it("emails a one-time link that comes back through /auth/callback", async () => {
    browserClient.auth.signInWithOtp.mockResolvedValue({ error: null });
    render(<SignInForm text={en.signin} next="/en/place/1-x" linkError={false} google={false} />);
    fireEvent.change(screen.getByLabelText(en.signin.email), { target: { value: " me@example.com " } });
    fireEvent.submit(screen.getByRole("button", { name: en.signin.sendLink }));
    expect(await screen.findByText(en.signin.sent)).toBeTruthy();
    const arg = browserClient.auth.signInWithOtp.mock.calls[0][0];
    expect(arg.email).toBe("me@example.com");
    expect(arg.options.emailRedirectTo).toBe(`${window.location.origin}/auth/callback?next=%2Fen%2Fplace%2F1-x`);
  });

  it("explains too many requests, and hides Google until it's switched on", async () => {
    browserClient.auth.signInWithOtp.mockResolvedValue({ error: { status: 429 } });
    render(<SignInForm text={en.signin} next="/en/me" linkError={false} google={false} />);
    expect(screen.queryByRole("button", { name: en.signin.google })).toBeNull();
    fireEvent.change(screen.getByLabelText(en.signin.email), { target: { value: "me@example.com" } });
    fireEvent.submit(screen.getByRole("button", { name: en.signin.sendLink }));
    expect((await screen.findByRole("alert")).textContent).toBe(en.signin.tooMany);
  });

  it("Google sign-in returns through /auth/callback too", async () => {
    browserClient.auth.signInWithOAuth.mockResolvedValue({ error: null });
    render(<SignInForm text={en.signin} next="/en/me" linkError={false} google />);
    fireEvent.click(screen.getByRole("button", { name: en.signin.google }));
    await Promise.resolve();
    const arg = browserClient.auth.signInWithOAuth.mock.calls[0][0];
    expect(arg.provider).toBe("google");
    expect(arg.options.redirectTo).toContain("/auth/callback?next=%2Fen%2Fme");
  });

  it("shows when a link didn't work", () => {
    render(<SignInForm text={en.signin} next="/en/me" linkError google={false} />);
    expect(screen.getByRole("alert").textContent).toBe(en.signin.linkError);
  });
});
