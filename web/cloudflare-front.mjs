// What the Worker checks before the site sees a request (cloudflare-worker.mjs).
// An address with broken %-encoding (/en/place/%E0%A4%A) can't be decoded by
// the adapter, which would answer with a bare "Internal Server Error". Next's
// own server answers 400 to these, so we do too.

const PAGE = `<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Broken link \u00b7 ShotSpot</title><h1>That link is broken.</h1><p><a href="/en">Back to ShotSpot</a></p></html>`;

function readable(url) {
  try {
    decodeURIComponent(new URL(url).pathname);
    return true;
  } catch {
    return false;
  }
}

function brokenLink() {
  return new Response(PAGE, {
    status: 400,
    headers: {
      "Content-Type": "text/html; charset=utf-8",
      "Content-Security-Policy": "default-src 'none'; base-uri 'none'; frame-ancestors 'none'",
      "Strict-Transport-Security": "max-age=63072000; includeSubDomains; preload",
      "X-Content-Type-Options": "nosniff",
      "X-Frame-Options": "DENY",
      "Referrer-Policy": "strict-origin-when-cross-origin",
      "Cache-Control": "no-store",
    },
  });
}

/** The site, behind that check. */
export function frontDoor(site) {
  return {
    fetch(request, env, ctx) {
      return readable(request.url) ? site.fetch(request, env, ctx) : brokenLink();
    },
  };
}
