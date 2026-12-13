// Stub of next/navigation: the route of the page being rendered comes from globalThis.__route.
const r = () => globalThis.__route || {path: '/', params: {}, search: {}};
export const usePathname = () => r().path;
export const useParams = () => r().params;
export const useSearchParams = () => new URLSearchParams(r().search || {});
export const useRouter = () => ({push() {}, replace() {}, back() {}, refresh() {}});
export const redirect = () => {};
