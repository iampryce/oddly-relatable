'use client';
// Style and rules (follow-on to milestone 3; M4a of docs/production-dashboard-plan.md). The texts for this project, each
// stored word for word with every earlier version kept: the style lock, the project's rules (one per line; project-only rules
// such as family or solicitor framing go here), the who-speaks-and-listens table, and the opening message template (shared).
// M4a: the acting bible is shared and lives in Library › Acting bible; this project pins one approved version and moves to a
// newer one only on the owner's click. The two prompt prefixes are shared, locked and versioned; they are used only to warn
// when a prompt is missing them as a line of its own. The studio never writes, rewrites or prepends to any of these texts.
import Link from 'next/link';
import {useState} from 'react';
import {api} from '@/lib/api';
import {useAction, useApi} from '@/lib/hooks';
import {useProject} from '@/components/ProjectFrame';
import {ErrorBox} from '@/components/ui';
import {CopyButton, Crumbs, Text} from '@/components/FromVideo';
import {TextInfo, Texts, openingMessage, projectHref, refsHref, styleLockFor} from '@/lib/fromVideo';
import {bibleHref, bibleLabel} from '@/lib/library';

type Kind = 'style_lock' | 'rules' | 'speakers' | 'opening_template' | 'image_prefix' | 'video_prefix' | 'acting_bible';
type Box = {kind: Kind; title: string; note: string; rows: number; placeholder: string};
const BOXES: Box[] = [
  {kind: 'style_lock', title: 'Style lock', rows: 4, note: 'Used in this project instead of the studio style lock on Characters, when it is not empty.',
    placeholder: 'Paste the style lock, word for word.'},
  {kind: 'rules', title: 'Rules for this project', rows: 5,
    note: 'One rule per line, in plain words. Rules for this project only (for example family or solicitor framing) belong here, not in the shared acting bible.',
    placeholder: 'One rule per line'},
  {kind: 'speakers', title: 'Who speaks and who listens', rows: 5, note: 'Filled in by a Step 1 paste in the chat; you can also paste it here.',
    placeholder: 'The who-speaks-and-listens table from the Step 1 answer'},
  {kind: 'opening_template', title: 'Opening message template', rows: 5, note: 'The same for every project. The opening message is this, then the style lock.',
    placeholder: 'The message you start every ChatGPT chat with'},
];
const PREFIXES: Box[] = [
  {kind: 'image_prefix', title: 'Image prompt prefix', rows: 2, note: 'Every image prompt must contain this sentence as a line of its own (anywhere, usually after the style lock). A prompt missing it gets a warning on its shot card; the prompt is never changed.',
    placeholder: ''},
  {kind: 'video_prefix', title: 'Video prompt prefix', rows: 2, note: 'Every video prompt must contain this sentence as a line of its own (anywhere, usually after the style lock). A prompt missing it gets a warning on its shot card; the prompt is never changed.',
    placeholder: ''},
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
      {t ? <>
        <TextBox pid={p.id} box={BOXES[0]} saved={t.style_lock} onSaved={texts.reload}
          fallback={!t.style_lock.text.trim() ? studio.data?.text || '' : ''} />
        <BibleCard pid={p.id} info={t.acting_bible} onSaved={texts.reload} />
        {BOXES.slice(1).map(b => <TextBox key={b.kind} pid={p.id} box={b} saved={t[b.kind as 'rules']} onSaved={texts.reload} fallback="" />)}
        {PREFIXES.map(b => <PrefixBox key={b.kind} pid={p.id} box={b} saved={t[b.kind as 'image_prefix']} onSaved={texts.reload} />)}
      </> : <p className="muted">Loading…</p>}
      <div className="row"><Link className="btn" href={refsHref(p.id)}>Characters</Link><Link className="btn" href={projectHref(p.id)}>Back to the shot list</Link></div>
    </div>
  </>;
}

// The shared acting bible: this project's pinned version, read-only, and a newer approved version to adopt by click.
function BibleCard({pid, info, onSaved}: {pid: number; info: Texts['acting_bible']; onSaved: () => unknown}) {
  const [showOld, setShowOld] = useState(false);
  const act = useAction(onSaved);
  const pinned = info.pinned;
  const newer = info.approved.filter(a => !pinned || a.number > pinned.number);
  const use = (id: number) => act.run(`use${id}`, () => api(`/from-video/projects/${pid}/acting-bible`, {method: 'PUT', body: {text_id: id}}));
  return <section className="card stack" aria-label="Acting bible">
    <div className="spread"><h2 style={{margin: 0}}>Acting bible</h2>
      <span className="row"><Link className="btn sm" href={bibleHref}>Library › Acting bible</Link>{pinned ? <CopyButton text={pinned.text} label="Copy" /> : null}</span></div>
    <p className="small muted" style={{margin: 0}}>Shared by every project and kept in the Library. This project uses the version you choose here; a newer version
      changes nothing until you press Use.</p>
    <div className="small"><b>{bibleLabel(pinned)}</b></div>
    {pinned ? <Text text={pinned.text} /> : null}
    {newer.length ? <div className="row">{newer.map(a => <button key={a.id} className={`btn sm${pinned ? '' : ' primary'}`} disabled={!!act.busy}
      onClick={() => use(a.id)}>Use version {a.number} · Free</button>)}</div>
      : !pinned ? <p className="small muted" style={{margin: 0}}>No approved version yet. Paste the acting bible in the Library and approve it there.</p> : null}
    <ErrorBox error={act.error} />
    {info.versions ? <>
      <div><button className="btn sm" onClick={() => setShowOld(v => !v)}>{showOld ? 'Hide' : 'Show'} this project&apos;s older acting bible ({info.versions} version{info.versions === 1 ? '' : 's'}, read-only)</button></div>
      {showOld ? <History pid={pid} kind="acting_bible" versions={info.versions} /> : null}
    </> : null}
  </section>;
}

function TextBox({pid, box, saved, fallback, onSaved}: {pid: number; box: Box; saved: TextInfo; fallback: string; onSaved: () => unknown}) {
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

// A locked, versioned prefix: read-only; "Change the prefix" opens a box, and saving asks to confirm a new version.
function PrefixBox({pid, box, saved, onSaved}: {pid: number; box: Box; saved: TextInfo; onSaved: () => unknown}) {
  const [draft, setDraft] = useState<string | null>(null);
  const [showHistory, setShowHistory] = useState(false);
  const act = useAction(onSaved);
  const save = () => {
    if (draft === null || draft === saved.text) return;
    if (!confirm(`Save this as version ${saved.versions + 1} of the ${box.title.toLowerCase()}? Version ${saved.versions} stays in History.`)) return;
    act.run('save', async () => {
      await api(`/from-video/projects/${pid}/texts/${box.kind}`, {method: 'PUT', body: {text: draft, confirm: true}}); setDraft(null);
    });
  };
  return <section className="card stack" aria-label={box.title}>
    <div className="spread"><h2 style={{margin: 0}}>{box.title} <span className="badge good" style={{marginLeft: 6}}>🔒 Locked</span></h2>
      <span className="row"><span className="small muted">version {saved.versions || 1} · the same for every project</span>
        <CopyButton text={saved.text} label="Copy" /></span></div>
    <p className="small muted" style={{margin: 0}}>{box.note}</p>
    <Text text={saved.text} />
    {draft !== null ? <>
      <textarea className="mono" rows={box.rows} value={draft} onChange={e => setDraft(e.target.value)} style={{width: '100%'}}
        aria-label={`New ${box.title.toLowerCase()}`} />
      <p className="small muted" style={{margin: 0}}>Saved exactly as pasted, as a new version. Prompts already pasted are not changed.</p></> : null}
    <ErrorBox error={act.error} />
    <div className="row">
      {draft === null ? <button className="btn sm" onClick={() => setDraft(saved.text)}>Change the prefix</button> : <>
        <button className="btn sm primary" disabled={draft === saved.text || !draft.trim() || !!act.busy} onClick={save}>
          {act.busy ? 'Saving…' : 'Save as a new version · Free'}</button>
        <button className="btn sm" onClick={() => setDraft(null)}>Cancel</button></>}
      <button className="btn sm" disabled={!saved.versions} onClick={() => setShowHistory(v => !v)}>{showHistory ? 'Hide history' : 'History'}</button>
    </div>
    {showHistory ? <History pid={pid} kind={box.kind} versions={saved.versions} /> : null}
  </section>;
}

function History({pid, kind, versions}: {pid: number; kind: Kind; versions: number}) {
  const h = useApi<{id: number; text: string; source: string; at: string | null}[]>(`/from-video/projects/${pid}/texts/${kind}/history?v=${versions}`);
  if (!h.data) return <><ErrorBox error={h.error} />{!h.error ? <p className="small muted">Loading…</p> : null}</>;
  return <ol className="text-history small">{h.data.map((v, i) => <li key={v.id} className="stack">
    <div className="spread"><span className="muted">{i === 0 && kind !== 'acting_bible' ? 'Now' : 'Earlier'} · {v.at ? new Date(v.at).toLocaleString() : ''}{v.source && v.source !== 'typed' ? ` · from the ${v.source}` : ''}</span>
      <CopyButton text={v.text} label="Copy this version" /></div>
    <Text text={v.text} /></li>)}</ol>;
}
