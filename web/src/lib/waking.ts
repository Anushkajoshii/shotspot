/**
 * The API sleeps on its free server and takes 30 seconds or more to wake
 * (up to about two minutes), so a question or suggestion waits that long too.
 */
export const WAKE_TIMEOUT_MS = 120_000;
/** After this long, say that the server may be waking up. */
export const WAKE_NOTE_MS = 6_000;
