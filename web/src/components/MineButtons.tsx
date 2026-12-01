"use client";

import { useEffect, useState } from "react";
import { usePathname } from "next/navigation";
import { ListLink } from "./ListLink";
import { useUser } from "@/lib/auth/useUser";
import { follow, followId, isSaved, save, unfollow, unsave, type FollowTarget } from "@/lib/auth/mine";

export interface MineText {
  save: string;
  saved: string;
  follow: string;
  following: string;
  signInToSave: string;
  failed: string;
}

const base = "inline-flex items-center gap-1.5 rounded-full border px-4 py-2 text-sm font-medium disabled:opacity-60";
const on = "border-accent bg-accent-soft text-text";
const off = "border-line hover:border-accent";

function SignInFirst({ label, lang }: { label: string; lang: string }) {
  const here = usePathname() ?? `/${lang}`;
  return (
    <ListLink href={`/${lang}/signin?next=${encodeURIComponent(here)}`} className={`${base} ${off}`}>
      {label}
    </ListLink>
  );
}

/** "Save to bucket list" on a place page. */
export function SaveButton({ placeId, text, lang }: { placeId: number; text: MineText; lang: string }) {
  const user = useUser();
  const [saved, setSaved] = useState<boolean | null>(null);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    if (!user) return;
    let alive = true;
    isSaved(placeId).then((s) => alive && setSaved(s), () => alive && setSaved(false));
    return () => {
      alive = false;
    };
  }, [user, placeId]);

  if (user === undefined) return null;
  if (user === null) return <SignInFirst label={`☆ ${text.save}`} lang={lang} />;
  async function toggle() {
    setBusy(true);
    setFailed(false);
    try {
      if (saved) await unsave(placeId);
      else await save(placeId);
      setSaved(!saved);
    } catch {
      setFailed(true);
    }
    setBusy(false);
  }
  return (
    <span className="inline-flex items-center gap-2">
      <button type="button" aria-pressed={Boolean(saved)} disabled={busy || saved === null} onClick={() => void toggle()} className={`${base} ${saved ? on : off}`}>
        {saved ? `★ ${text.saved}` : `☆ ${text.save}`}
      </button>
      {failed && <span role="status" className="text-xs text-muted">{text.failed}</span>}
    </span>
  );
}

/** "Follow" on a title, star or city page. */
export function FollowButton({ target, text, lang }: { target: FollowTarget; text: MineText; lang: string }) {
  const user = useUser();
  const [id, setId] = useState<number | null | undefined>(undefined);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const key = JSON.stringify(target);

  useEffect(() => {
    if (!user) return;
    let alive = true;
    followId(JSON.parse(key) as FollowTarget).then((f) => alive && setId(f), () => alive && setId(null));
    return () => {
      alive = false;
    };
  }, [user, key]);

  if (user === undefined) return null;
  if (user === null) return <SignInFirst label={`+ ${text.follow}`} lang={lang} />;
  async function toggle() {
    setBusy(true);
    setFailed(false);
    try {
      if (id) {
        await unfollow(id);
        setId(null);
      } else {
        await follow(target);
        setId(await followId(target));
      }
    } catch {
      setFailed(true);
    }
    setBusy(false);
  }
  return (
    <span className="inline-flex items-center gap-2">
      <button type="button" aria-pressed={Boolean(id)} disabled={busy || id === undefined} onClick={() => void toggle()} className={`${base} ${id ? on : off}`}>
        {id ? `✓ ${text.following}` : `+ ${text.follow}`}
      </button>
      {failed && <span role="status" className="text-xs text-muted">{text.failed}</span>}
    </span>
  );
}
