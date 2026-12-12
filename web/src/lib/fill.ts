/** "{n} spots" with n = 3 → "3 spots". Missing names become empty. */
export const fill = (text: string, vars: Record<string, string | number>) =>
  text.replace(/\{(\w+)\}/g, (_, k) => String(vars[k] ?? ""));
