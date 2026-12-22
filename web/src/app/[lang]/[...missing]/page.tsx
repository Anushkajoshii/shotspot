import { notFound } from "next/navigation";

/** Any other address under /en: our own "not found" page, with a real 404. */
export default function Missing() {
  notFound();
}
