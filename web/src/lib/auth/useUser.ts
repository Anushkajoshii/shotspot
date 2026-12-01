"use client";

import { useEffect, useState } from "react";
import type { User } from "@supabase/supabase-js";
import { authConfigured, supabaseBrowser } from "./browser";

/** The signed-in user (undefined while checking, null when signed out). */
export function useUser(): User | null | undefined {
  const [user, setUser] = useState<User | null | undefined>(() => (authConfigured() ? undefined : null));
  useEffect(() => {
    if (!authConfigured()) return;
    const supabase = supabaseBrowser();
    let alive = true;
    supabase.auth.getUser().then(({ data }) => alive && setUser(data.user ?? null));
    const { data } = supabase.auth.onAuthStateChange((_event, session) => setUser(session?.user ?? null));
    return () => {
      alive = false;
      data.subscription.unsubscribe();
    };
  }, []);
  return user;
}
