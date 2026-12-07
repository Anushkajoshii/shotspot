import { afterEach, describe, expect, it, vi } from "vitest";
import { act, render, screen } from "@testing-library/react";
import { SLOW_MS, UploadPanel } from "@/components/UploadPanel";
import en from "@/i18n/dictionaries/en.json";
import type { Dictionary } from "@/i18n/dictionaries";

const dict = en as unknown as Dictionary;
const noop = () => {};

function panel(step: "preparing" | "searching" | null, preview: string) {
  return (
    <UploadPanel dict={dict} busy step={step} preview={preview} useLocation={false}
                 onUseLocationChange={noop} keep={false} onKeepChange={noop} onFile={noop} />
  );
}

afterEach(() => vi.useRealTimers());

describe("a slow search", () => {
  it("says the free server may be waking up, and only for the slow search", () => {
    vi.useFakeTimers();
    const { rerender } = render(panel("searching", "blob:one"));
    expect(screen.getByRole("status").textContent).toBe(en.upload.searching);

    act(() => vi.advanceTimersByTime(SLOW_MS));
    expect(screen.getByRole("status").textContent).toBe(en.upload.slow);

    rerender(panel("searching", "blob:two"));
    expect(screen.getByRole("status").textContent).toBe(en.upload.searching);
  });
});
