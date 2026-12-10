import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import en from "@/i18n/dictionaries/en.json";

vi.mock("@/lib/image", () => ({ prepareImage: async (f: File) => f }));
vi.mock("@/lib/exif", () => ({ readPhotoLocation: async () => null }));
vi.mock("@/lib/api", async (orig) => ({
  ...(await orig<typeof import("@/lib/api")>()),
  recognise: vi.fn(async () => ({ status: "not_known", upload_id: "u" })),
}));

import { Recognise } from "@/components/Recognise";
import { recognise } from "@/lib/api";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("sample photos", () => {
  it("are searched like an upload, and credited", async () => {
    URL.createObjectURL = vi.fn(() => "blob:x");
    URL.revokeObjectURL = vi.fn();
    Element.prototype.scrollIntoView = vi.fn();
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, blob: async () => new Blob(["x"], { type: "image/jpeg" }) });
    vi.stubGlobal("fetch", fetchMock);
    render(<Recognise dict={en} />);

    expect(screen.getByRole("link", { name: "Dhobi Ghat" }).getAttribute("href")).toMatch(/^https:\/\/commons\.wikimedia\.org\//);
    fireEvent.click(screen.getByRole("button", { name: /David Sassoon Library/ }));
    await waitFor(() => expect(recognise).toHaveBeenCalled());
    expect(fetchMock).toHaveBeenCalledWith("/samples/david-sassoon-library.jpg");
  });
});
