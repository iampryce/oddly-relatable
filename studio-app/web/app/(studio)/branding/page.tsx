'use client';
// Branding kits: the saved looks, with a picture of each, and which kit a channel uses by default.
import Link from 'next/link';
import {useEffect, useState} from 'react';
import {Copy, Pencil, Plus, Star, Trash2} from 'lucide-react';
import {api} from '@/lib/api';
import {useAction, useData} from '@/lib/hooks';
import {Empty, Header, Problem} from '@/components/ui';

/** One kit drawn by the video engine, small. */
function Thumb({config, aspect = '9:16'}: {config: any; aspect?: string}) {
  const [url, setUrl] = useState('');
  useEffect(() => {
    let alive = true, made = '';
    fetch('/api/branding/preview', {method: 'POST', headers: {'Content-Type': 'application/json'}, credentials: 'same-origin', body: JSON.stringify({config, aspect, moment: 'video'})})
      .then(r => (r.ok ? r.blob() : null)).then(b => { if (b && alive) { made = URL.createObjectURL(b); setUrl(made); } }).catch(() => {});
    return () => { alive = false; if (made) URL.revokeObjectURL(made); };
  }, [JSON.stringify(config), aspect]);          // eslint-disable-line react-hooks/exhaustive-deps
  return url ? <img src={url} alt="" className="mx-auto h-56 rounded-lg" /> : <div className="mx-auto h-56 w-32 rounded-lg bg-panel2" />;
}

export default function Kits() {
  const kits = useData<any>('/branding/kits');
  const stories = useData<any>('/formats');
  const [message, setMessage] = useState('');
  const action = useAction(kits.reload);
  const [channel, setChannel] = useState('');
  const defaults: Record<string, number> = kits.data?.defaults ?? {};
  const channels: string[] = [...new Set<string>([...(stories.data?.channels ?? []), ...Object.keys(defaults)])];
  const list: any[] = kits.data?.kits ?? [];
  const nameOf = (id: number) => list.find(k => k.id === id)?.name ?? '';
  return (
    <>
      <Header title="Branding kits" sub="Reusable looks for your videos: logo, colours, text styles, watermark, intro and outro.">
        <Link className="btn btn-primary" href="/branding/new"><Plus size={16} aria-hidden />Create new kit</Link>
      </Header>
      <Problem error={kits.error || action.error} />
      {message && <p className="mb-3 text-sm" role="status">{message}</p>}
      {kits.data && !list.length && <Empty title="No kits yet">Create one to give your videos the same look every time. <Link className="link" href="/branding/new">Create a kit</Link></Empty>}
      <div className="mb-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {list.map(k => (
          <div key={k.id} className="card flex flex-col gap-3">
            <Thumb config={k.config} />
            <div>
              <p className="font-semibold">{k.name}</p>
              {k.description && <p className="text-sm text-muted">{k.description}</p>}
              <p className="mt-1 text-xs text-muted">Version {k.version} · {k.stories} {k.stories === 1 ? 'story' : 'stories'}</p>
              {k.channels.length > 0 && <p className="mt-1 flex flex-wrap items-center gap-1 text-xs"><Star size={14} className="text-accent" aria-hidden /><span className="font-semibold">Default for</span> {k.channels.join(', ')}</p>}
            </div>
            <div className="mt-auto flex flex-wrap gap-2">
              <Link className="btn" href={`/branding/${k.id}`}><Pencil size={16} aria-hidden />Edit</Link>
              <button className="btn" disabled={!!action.busy} onClick={() => action.run('dup', () => api(`/branding/kits/${k.id}/duplicate`, {method: 'POST'}))}><Copy size={16} aria-hidden />Duplicate</button>
              <button className="btn btn-danger" disabled={!!action.busy} onClick={() => confirm(`Delete “${k.name}”?${k.stories ? ` ${k.stories} video(s) use it, so it will be archived and they keep their branding.` : ''}`) &&
                action.run('del', async () => setMessage((await api(`/branding/kits/${k.id}`, {method: 'DELETE'})).message))}><Trash2 size={16} aria-hidden />Delete</button>
            </div>
          </div>))}
      </div>
      {list.length > 0 && <section className="card">
        <h2 className="h2 mb-1">Channels</h2>
        <p className="mb-3 text-sm text-muted">New videos for a channel are offered its default kit. It is only a suggestion: you choose when you start a video.</p>
        <div className="space-y-2">
          {channels.map(c => (
            <div key={c} className="flex flex-wrap items-center gap-3">
              <span className="w-48 font-medium">{c}</span>
              <select className="input w-64" aria-label={`Default kit for ${c}`} value={defaults[c] ?? ''}
                onChange={e => action.run('chan', () => api('/branding/channels', {method: 'PUT', body: {channel: c, kit_id: e.target.value ? Number(e.target.value) : null}}))}>
                <option value="">No default</option>{list.map(k => <option key={k.id} value={k.id}>{k.name}</option>)}</select>
              {defaults[c] && <span className="text-sm text-muted">{nameOf(defaults[c])}</span>}
            </div>))}
        </div>
        <form className="mt-3 flex flex-wrap gap-2" onSubmit={e => { e.preventDefault(); if (channel.trim()) action.run('chan', async () => { await api('/branding/channels', {method: 'PUT', body: {channel: channel.trim(), kit_id: list[0].id}}); setChannel(''); }); }}>
          <input className="input w-64" maxLength={80} placeholder="Another channel" aria-label="Another channel" value={channel} onChange={e => setChannel(e.target.value)} />
          <button className="btn" disabled={!channel.trim() || !!action.busy}>Add channel</button>
        </form>
      </section>}
    </>
  );
}
