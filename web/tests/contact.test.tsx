import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { ContactLine } from "@/components/ContactLine";

const text = { email: "Write to", issues: "Open an issue on GitHub:" };

describe("ContactLine", () => {
  afterEach(cleanup);
  it("points to GitHub issues until an address is set", () => {
    render(<ContactLine text={text} email="" />);
    expect(screen.getByRole("link").getAttribute("href")).toBe("https://github.com/Anushkajoshii/shotspot/issues");
  });

  it("shows the published address once there is one", () => {
    render(<ContactLine text={text} email="hello@shotspot.in" />);
    expect(screen.getByRole("link").getAttribute("href")).toBe("mailto:hello@shotspot.in");
  });
});
