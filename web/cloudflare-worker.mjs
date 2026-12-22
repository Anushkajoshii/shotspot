// The Worker's entry (wrangler.jsonc "main"): the built site behind a small check.
import site from "./.open-next/worker.js";
import { frontDoor } from "./cloudflare-front.mjs";

const worker = frontDoor(site);
export default worker;
