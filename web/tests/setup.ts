import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

// Unmount what a test rendered, so React isn't still working on it when the
// test browser closes ("window is not defined").
afterEach(cleanup);
