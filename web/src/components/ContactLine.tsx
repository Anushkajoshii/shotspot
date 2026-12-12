import { contactEmail, ISSUES_URL } from "@/lib/site";

type ContactText = { email: string; issues: string };

/** Where to write: the published address once one is set, GitHub issues until then. */
export function ContactLine({ text, email = contactEmail() }: { text: ContactText; email?: string }) {
  if (email) {
    return (
      <>
        {text.email}{" "}
        <a href={`mailto:${email}`} className="font-semibold text-accent underline-offset-4 hover:underline">
          {email}
        </a>
      </>
    );
  }
  return (
    <>
      {text.issues}{" "}
      <a href={ISSUES_URL} rel="noopener noreferrer" className="font-semibold text-accent underline-offset-4 hover:underline">
        github.com/Anushkajoshii/shotspot/issues
      </a>
    </>
  );
}
