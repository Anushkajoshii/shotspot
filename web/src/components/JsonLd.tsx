import { jsonLdText } from "@/lib/structuredData";

/** schema.org data. A data block, never run as a script, so CSP doesn't apply. */
export function JsonLd({ data }: { data: Record<string, unknown> }) {
  return <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: jsonLdText(data) }} />;
}
