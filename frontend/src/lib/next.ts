/**
 * Accepts only a path inside this application. Anything that a browser could read as another
 * origin ("//host", "/\host", "https:...") becomes the start page.
 */
export function safeNext(next: string | null): string {
  if (!next || !next.startsWith("/") || /[\\\s\p{Cc}]/u.test(next)) return "/";
  const url = new URL(next, "http://internal.invalid");
  if (url.origin !== "http://internal.invalid" || next.startsWith("//")) return "/";
  return url.pathname.startsWith("/login") ? "/" : url.pathname + url.search;
}

export const ADMIN_PATHS = ["/rules", "/sensors", "/audit", "/users", "/settings"];

export function isAdminPath(path: string): boolean {
  return ADMIN_PATHS.some((p) => path === p || path.startsWith(`${p}/`) || path.startsWith(`${p}?`));
}
