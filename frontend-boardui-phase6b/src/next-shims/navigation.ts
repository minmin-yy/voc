export function usePathname() { return typeof window === "undefined" ? "/" : window.location.hash.replace(/^#/, "") || "/"; }
export function useRouter() { return { push: (u: string) => { window.location.hash = u; }, replace: (u: string) => { window.location.hash = u; }, back: () => history.back(), prefetch: () => {} }; }
export function useSearchParams() { return new URLSearchParams(window.location.search); }
