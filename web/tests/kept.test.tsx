import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { KeptNote } from "@/components/KeptNote";
import { recognise } from "@/lib/api";
import en from "@/i18n/dictionaries/en.json";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("photos people give us", () => {
  it("are only sent for keeping when the box is ticked", async () => {
    const ok = { ok: true, json: async () => ({ status: "not_known", upload_id: "u" }) };
    const fetchImpl = vi.fn().mockResolvedValue(ok);
    await recognise(new Blob(["x"]), null, fetchImpl as unknown as typeof fetch);
    expect((fetchImpl.mock.calls[0][1].body as FormData).has("keep")).toBe(false);
    await recognise(new Blob(["x"]), null, fetchImpl as unknown as typeof fetch, true);
    expect((fetchImpl.mock.calls[1][1].body as FormData).get("keep")).toBe("true");
  });

  it("can be labelled and deleted from the result", async () => {
    const fetchMock = vi.fn().mockResolvedValue({ status: 204 });
    vi.stubGlobal("fetch", fetchMock);
    render(<KeptNote uploadId="u1" text={en.kept} />);

    fireEvent.change(screen.getByLabelText(en.kept.hintLabel), { target: { value: "Marine Drive" } });
    fireEvent.click(screen.getByRole("button", { name: en.kept.hintSend }));
    await screen.findByText(en.kept.hintThanks);
    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({ upload_id: "u1", place: "Marine Drive" });

    fireEvent.click(screen.getByRole("button", { name: en.kept.remove }));
    await waitFor(() => expect(screen.getByText(en.kept.removed)).toBeTruthy());
    expect(fetchMock.mock.calls[1][0]).toMatch(/\/forget$/);
  });
});
