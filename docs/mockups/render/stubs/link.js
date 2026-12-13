// Stub of next/link for the static mockups: a plain <a>.
import {jsx} from 'react/jsx-runtime';
export default function Link({href, prefetch, replace, scroll, ...rest}) { return jsx('a', {href: String(href), ...rest}); }
