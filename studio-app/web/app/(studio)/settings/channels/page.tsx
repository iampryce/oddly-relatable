'use client';
// Channel profiles: one per studio to start (Stick Man Studio posts to Mister Archibald). A video's end card and caption use ONLY its own
// channel's handles, so these fields are the single source for them.
import Link from 'next/link';
import {useEffect, useState} from 'react';
import {api} from '@/lib/api';
import {Channel, channelHandles} from '@/lib/channels';
import {ErrorBox} from '@/components/ui';

function ChannelForm({c, onSaved}: {c: Channel; onSaved: () => void}) {
  const [v, setV] = useState(c);
  const [msg, setMsg] = useState('');
  const [err, setErr] = useState('');
  const set = (k: keyof Channel, x: string) => { setMsg(''); setV({...v, [k]: x}); };
  const save = async () => {
    setErr('');
    try { await api(`/explainer/channels/${c.id}`, {method: 'PUT', body: {name: v.name, youtube: v.youtube, tiktok: v.tiktok, facebook: v.facebook, end_card_text: v.end_card_text, caption_style: v.caption_style}}); setMsg('Saved. New previews use it.'); onSaved(); }
    catch (e: any) { setErr(e.message); }
  };
  return <section className="card stack">
    <h2 style={{margin: 0}}>{c.name} <span className="muted small">· files start with "{c.slug}-"</span></h2>
    <label className="field small"><b>Channel name</b><input value={v.name} onChange={e => set('name', e.target.value)} /></label>
    <label className="field small"><b>YouTube handle or URL</b><input value={v.youtube} onChange={e => set('youtube', e.target.value)} placeholder="@handle" /></label>
    <label className="field small"><b>TikTok handle</b><input value={v.tiktok} onChange={e => set('tiktok', e.target.value)} placeholder="@handle" /></label>
    <label className="field small"><b>Facebook page or URL</b><input value={v.facebook} onChange={e => set('facebook', e.target.value)} placeholder="facebook.com/page" /></label>
    <label className="field small"><b>End-card text</b><input value={v.end_card_text} onChange={e => set('end_card_text', e.target.value)} /></label>
    <label className="field small"><b>Caption style</b><select value={v.caption_style} onChange={e => set('caption_style', e.target.value)}>
      <option value="plain">Plain: title and handles</option><option value="hashtags">Title, handles and a channel hashtag</option></select></label>
    <div className="muted small">The end card will say: {[v.end_card_text || `Follow ${v.name}`, ...channelHandles(v)].join(' · ')}</div>
    <div className="row"><button className="btn primary" onClick={save}>Save channel</button>{msg ? <span className="small muted">{msg}</span> : null}</div>
    {err ? <div className="alert bad small">{err}</div> : null}
  </section>;
}

export default function ChannelsPage() {
  const [list, setList] = useState<Channel[] | null>(null);
  const [error, setError] = useState('');
  const load = () => api('/explainer/channels').then(setList).catch(e => setError(e.message));
  useEffect(() => { load(); }, []);
  return <>
    <div className="spread"><h1>Channels</h1><Link className="btn sm" href="/settings">Settings</Link></div>
    <p className="sub">Each video belongs to one channel, chosen when it is made. Its end card and caption show only that channel's handles, and it can only ever post to that channel's own accounts.</p>
    <ErrorBox error={error} />
    <div className="stack">{list === null ? <p className="muted small">Loading…</p> : list.map(c => <ChannelForm key={c.id} c={c} onSaved={load} />)}</div>
  </>;
}
