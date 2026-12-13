'use client';
// Style and rules (the follow-on to milestone 3 of docs/dashboard-flow-style-plan.md). The texts the owner keeps for this
// project, each stored word for word with every earlier version kept: the style lock, the acting bible, the project's rules
// (one per line), the who-speaks-and-listens table (filled by a Step 1 paste) and the opening message template (the same for
// every project). Each has Copy. The studio never writes or changes these texts; Copy gives back exactly what was saved.
import Link from 'next/link';
import {useState} from 'react';
import {api} from '@/lib/api';
import {useAction, useApi} from '@/lib/hooks';
import {useProject} from '@/components/ProjectFrame';
import {ErrorBox} from '@/components/ui';
import {CopyButton, Crumbs, Text} from '@/components/FromVideo';
import {Texts, openingMessage, projectHref, refsHref, styleLockFor} from '@/lib/fromVideo';

type Kind = keyof Texts;
const BOXES: {kind: Kind; title: string; note: string; rows: number; placeholder: string}[] = [
  {kind: 'style_lock', title: 'Style lock', rows: 4, note: 'Used in this project instead of the studio style lock on Characters, when it is not empty.',
    placeholder: 'Paste the style lock, word for word.'},
  {kind: 'acting_bible', title: 'Acting bible', rows: 8, note: 'Kept word for word. Paste the newest version over it; the older ones stay in History.',
    placeholder: 'Paste the acting bible, word for word.'},
  {kind: 'rules', title: 'Rules for this project', rows: 5, note: 'One rule per line, in plain words.',
    placeholder: 'One rule per line'},
  {kind: 'speakers', title: 'Who speaks and who listens', rows: 5, note: 'Filled in by a Step 1 paste in the chat; you can also paste it here.',
    placeholder: 'The who-speaks-and-listens table from the Step 1 answer'},
  {kind: 'opening_template', title: 'Opening message template', rows: 5, note: 'The same for every project. The opening message is this, then the style lock.',
    placeholder: 'The message you start every ChatGPT chat with'},
];

export default function FromVideoRules() {
  const {p, error} = useProject();
  const texts = useApi<Texts>(p ? `/from-video/projects/${p.id}/texts` : null);
  const studio = useApi<{text: string}>('/from-video/style-lock');
  if (!p) return <><Crumbs /><ErrorBox error={error} />{!error ? <p className="muted">Loading…</p> : null}</>;
  const t = texts.data;
  const opening = t ? openingMessage(t.opening_template.text, styleLockFor(t, studio.data?.text || '')) : '';
  return <>
    <Crumbs project={{id: p.id, title: p.title}} />
    <h1 style={{margin: 0}}>Style and rules</h1>
    <p className="sub">Your texts for this project, kept word for word. Every saved version stays in History.</p>
    <ErrorBox error={texts.error} />
    <div className="stack">
      <div className="card spread small"><span>Start a ChatGPT chat with your opening message, then the style lock{t && !t.opening_template.text.trim()
        ? ' (no opening message saved yet: only the style lock is copied)' : ''}.</span>
        <CopyButton text={opening} label="Copy opening message for ChatGPT" primary /></div>
      {t ? BOXES.map(b => <TextBox key={b.kind} pid={p.id} box={b} saved={t[b.kind]} onSaved={texts.reload}
        fallback={b.kind === 'style_lock' && !t.style_lock.text.trim() ? studio.data?.text || '' : ''} />) : <p className="muted">Loading…</p>}
      <div className="row"><Link className="btn" href={refsHref(p.id)}>Characters</Link><Link className="btn" href={projectHref(p.id)}>Back to the shot list</Link></div>
    </div>
  </>;
}

function TextBox({pid, box, saved, fallback, onSaved}: {pid: number; box: typeof BOXES[number]; saved: Texts[Kind]; fallback: string;
    onSaved: () => unknown}) {
  const [draft, setDraft] = useState<string | null>(null);
  const [showHistory, setShowHistory] = useState(false);
  const act = useAction(onSaved);
  const value = draft ?? saved.text;
  const changed = draft !== null && draft !== saved.text;
  const save = () => act.run('save', async () => {
    await api(`/from-video/projects/${pid}/texts/${box.kind}`, {method: 'PUT', body: {text: value}}); setDraft(null);
  });
  return <section className="card stack" aria-label={box.title}>
    <div className="spread"><h2 style={{margin: 0}}>{box.title}</h2>
      <span className="row"><span className="small muted">{saved.versions ? `${saved.versions} version${saved.versions === 1 ? '' : 's'}` : 'not saved yet'}</span>
        <CopyButton text={saved.text} label="Copy" /></span></div>
    <p className="small muted" style={{margin: 0}}>{box.note}</p>
    {fallback ? <p className="small muted" style={{margin: 0}}>Empty here, so the studio style lock is used: “{fallback}”</p> : null}
    <textarea className="mono" rows={box.rows} value={value} onChange={e => setDraft(e.target.value)} style={{width: '100%'}}
      aria-label={box.title} placeholder={box.placeholder} />
    <ErrorBox error={act.error} />
    <div className="row">
      <button className="btn sm primary" disabled={!changed || !!act.busy} onClick={save}>{act.busy ? 'Saving…' : 'Save · Free'}</button>
      {changed ? <button className="btn sm" onClick={() => setDraft(null)}>Cancel</button> : null}
      <button className="btn sm" disabled={!saved.versions} onClick={() => setShowHistory(v => !v)}>{showHistory ? 'Hide history' : 'History'}</button>
    </div>
    {showHistory ? <History pid={pid} kind={box.kind} versions={saved.versions} /> : null}
  </section>;
}

function History({pid, kind, versions}: {pid: number; kind: Kind; versions: number}) {
  const h = useApi<{id: number; text: string; source: string; at: string | null}[]>(`/from-video/projects/${pid}/texts/${kind}/history?v=${versions}`);
  if (!h.data) return <><ErrorBox error={h.error} />{!h.error ? <p className="small muted">Loading…</p> : null}</>;
  return <ol className="text-history small">{h.data.map((v, i) => <li key={v.id} className="stack">
    <div className="spread"><span className="muted">{i === 0 ? 'Now' : `Earlier`} · {v.at ? new Date(v.at).toLocaleString() : ''}{v.source && v.source !== 'typed' ? ` · from the ${v.source}` : ''}</span>
      <CopyButton text={v.text} label="Copy this version" /></div>
    <Text text={v.text} /></li>)}</ol>;
}
