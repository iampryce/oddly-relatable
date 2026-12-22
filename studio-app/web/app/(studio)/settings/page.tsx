'use client';
import {useState} from 'react';
import {api} from '@/lib/api';
import {useAction, useData} from '@/lib/hooks';
import {when} from '@/lib/format';
import {Badge, Header, Problem} from '@/components/ui';
import Brand from '@/components/Brand';
import StorageSettings from '@/components/StorageSettings';

const KEYS = [['elevenlabs_api_key', 'ElevenLabs', 'Premium voices. Paid.'],
  ['pexels_api_key', 'Pexels', 'Stock footage. Pexels has paused new keys.'], ['pixabay_api_key', 'Pixabay', 'Stock footage. Free key.'],
  ['coverr_api_key', 'Coverr', 'Stock footage. Free key, 50 searches an hour.'],
  ['youtube_api_key', 'YouTube search', 'Discovery only. Free quota.'], ['youtube_client_id', 'YouTube upload: client ID', ''],
  ['youtube_client_secret', 'YouTube upload: client secret', ''], ['youtube_refresh_token', 'YouTube upload: refresh token', '']];

function Section({name, values, fields, onSaved}: {name: string; values: any; fields: [string, string, string[]?][]; onSaved: () => void}) {
  const [draft, setDraft] = useState<any>({});
  const action = useAction(onSaved);
  const v = {...values, ...draft};
  return (
    <div className="card space-y-3">
      <h2 className="h2 capitalize">{name}</h2>
      {fields.map(([k, label, choices]) => (
        <label key={k} className="block"><span className="label">{label}</span>
          {typeof values[k] === 'boolean' ? <input type="checkbox" checked={v[k]} onChange={e => setDraft({...draft, [k]: e.target.checked})} />
            : choices ? <select className="input" value={v[k]} onChange={e => setDraft({...draft, [k]: e.target.value})}>{choices.map(c => <option key={c}>{c}</option>)}</select>
            : <input className="input" value={v[k]} onChange={e => setDraft({...draft, [k]: e.target.value})} />}
        </label>
      ))}
      <Problem error={action.error} />
      <button className="btn" disabled={!Object.keys(draft).length} onClick={() => action.run('s', async () => { await api(`/settings/${name}`, {method: 'PUT', body: draft}); setDraft({}); })}>Save</button>
    </div>
  );
}

export default function Settings() {
  const {data, error, reload} = useData<any>('/settings');
  const [keys, setKeys] = useState<Record<string, string>>({});
  const action = useAction(reload);
  if (!data) return <><Header title="Settings" /><Problem error={error} /></>;
  const o = data.options;
  return (
    <>
      <Header title="Settings" sub={`Paid API spend this month: $${data.spend.toFixed(2)} of $${o.spending.monthly_limit_usd}`} />
      <div className="card mb-4 space-y-3">
        <h2 className="h2">Connections</h2>
        <p className="sub">Keys are stored encrypted and never shown again.</p>
        {KEYS.map(([k, label, note]) => (
          <div key={k} className="grid items-center gap-2 sm:grid-cols-[16rem_8rem_1fr]">
            <span className="flex items-center gap-3 text-sm"><Brand name={k.split('_')[0]} size={20} /><span className="font-medium">{label}<span className="block text-xs font-normal text-muted">{note}</span></span></span>
            <span><Badge value={data.secrets[k].set ? 'done' : 'awaiting'} label={data.secrets[k].set ? 'key saved' : 'awaiting key'} /></span>
            <input className="input" type="password" autoComplete="off" placeholder={data.secrets[k].set ? 'Enter a new key to replace' : 'Paste key'} value={keys[k] || ''} onChange={e => setKeys({...keys, [k]: e.target.value})} aria-label={label} />
          </div>
        ))}
        <Problem error={action.error} />
        <button className="btn btn-primary" disabled={!Object.values(keys).some(Boolean)} onClick={() => action.run('k', async () => { await api('/secrets', {method: 'PUT', body: Object.fromEntries(Object.entries(keys).filter(([, v]) => v))}); setKeys({}); })}>Save keys</button>
        <p className="text-xs text-muted">A saved key shows it is present, not that it works. Wikimedia Commons and Internet Archive need none.</p>
      </div>
      <StorageSettings />
      <div className="grid gap-4 md:grid-cols-2">
        <Section name="brand" values={o.brand} onSaved={reload} fields={[['name', 'Brand name'], ['tone', 'Narration voice'], ['intro_text', 'Default intro title'], ['outro_text', 'Outro text'], ['show_credits', 'Show credit on the video']]} />
        <Section name="spending" values={o.spending} onSaved={reload} fields={[['monthly_limit_usd', 'Monthly limit for paid services (USD)']]} />
        <Section name="youtube" values={o.youtube} onSaved={reload} fields={[['category_id', 'Category ID'], ['made_for_kids', 'Made for kids']]} />
        <Section name="edit" values={o.edit} onSaved={reload} fields={[['fit', 'Default framing', ['blur', 'crop']], ['max_seconds', 'Longest video (seconds)'], ['captions', 'Captions']]} />
      </div>
      {!!data.usage.length && <div className="card mt-4"><h2 className="h2 mb-2">Recent paid calls</h2>
        <ul className="text-sm">{data.usage.map((u: any) => <li key={u.id}><span className="text-muted">{when(u.created_at)}</span> {u.service} {u.purpose}: ${u.cost_usd.toFixed(4)}</li>)}</ul></div>}
    </>
  );
}
