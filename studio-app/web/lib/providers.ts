// Providers (P1 of docs/production-dashboard-plan.md): plain links that open ChatGPT, Google Flow and Grok in a new browser
// tab. No login, no API, no stored credentials, no automation and no server call: the studio only shows a link, and the
// owner signs in on the site itself. Nothing is added to an address (no prompt, id, query string or fragment).
export type Provider = {id: 'chatgpt' | 'flow' | 'grok'; name: string; href: string};

export const PROVIDERS: readonly Provider[] = [
  {id: 'chatgpt', name: 'ChatGPT', href: 'https://chatgpt.com/'},
  {id: 'flow', name: 'Google Flow', href: 'https://labs.google/fx/tools/flow'},
  {id: 'grok', name: 'Grok', href: 'https://grok.com/'},
];

// What every Open button is: a plain link to a new tab. `noreferrer` keeps the studio page out of the site's logs.
export function providerLinkProps(p: Provider) {
  return {href: p.href, target: '_blank', rel: 'noopener noreferrer'} as const;
}

export const PROVIDERS_NOTE = 'Opens in a new tab. You sign in there; the studio stores nothing and sends nothing.';
