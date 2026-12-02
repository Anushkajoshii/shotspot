import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import en from "@/i18n/dictionaries/en.json";

vi.mock("@/lib/image", () => ({ prepareImage: async (f: File) => f }));
vi.mock("@/lib/exif", () => ({ readPhotoLocation: async () => null }));
vi.mock("@/lib/api", async (orig) => ({
  ...(await orig<typeof import("@/lib/api")>()),
  recognise: vi.fn(() => new Promise((resolve) => setTimeout(() => resolve({ status: "not_known", upload_id: "u" }), 20))),
}));

import { Recognise } from "@/components/Recognise";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("searching a photo", () => {
  it("shows that it is working, then brings the answer into view and focus", async () => {
    URL.createObjectURL = vi.fn(() => "blob:x");
    URL.revokeObjectURL = vi.fn();
    const scroll = vi.fn();
    Element.prototype.scrollIntoView = scroll;
    const { container } = render(<Recognise dict={en} />);

    const input = container.querySelector<HTMLInputElement>('input[type="file"]')!;
    fireEvent.change(input, { target: { files: [new File(["x"], "a.jpg", { type: "image/jpeg" })] } });

    // While it works the panel says so, and can't be used twice.
    expect(container.querySelector('section[aria-busy="true"]')).toBeTruthy();
    expect(await screen.findByText(en.upload.searching)).toBeTruthy();

    await waitFor(() => expect(scroll).toHaveBeenCalled());
    const answer = scroll.mock.contexts[0] as HTMLElement;
    expect(document.activeElement).toBe(answer);
    expect(answer.textContent).toContain(en.notKnown.title);
  });
});
