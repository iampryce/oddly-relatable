// Providers (P1): plain Open links only, from lib/providers.ts. This file must stay free of click handlers, requests and
// storage (lib/providers.test.ts checks it).
import {PROVIDERS, PROVIDERS_NOTE, providerLinkProps} from '@/lib/providers';

export function ProviderLinks({small}: {small?: boolean}) {
  return <span className="row">{PROVIDERS.map(p =>
    <a key={p.id} className={`btn${small ? ' sm' : ''}`} {...providerLinkProps(p)}>Open {p.name} ↗</a>)}</span>;
}

export function ProvidersPanel() {
  return <section className="card stack" id="providers" aria-label="Providers">
    <h2 style={{margin: 0}}>Providers</h2>
    <p className="small muted" style={{margin: 0}}>The sites you paste prompts into and save pictures and clips from. Copying and uploading stay by hand.</p>
    <ProviderLinks />
    <p className="small muted" style={{margin: 0}}>{PROVIDERS_NOTE}</p>
  </section>;
}
