'use client';
// One "From video" shot list (docs/UX-STANDARD.md: one step at a time; finished steps fold into one line).
//   1 Name and notes  ->  2 Paste ChatGPT's answer (once per batch)  ->  3 Shots (one status and Continue each)
import Link from 'next/link';
import {useParams, useRouter} from 'next/navigation';
import {useEffect, useState} from 'react';
import {api} from '@/lib/api';
import {useAction, useApi} from '@/lib/hooks';
import {ErrorBox} from '@/components/ui';
import {Crumbs, FlagList, RawFlag} from '@/components/FromVideo';
import {Project, pad2, pasteSummary, progressText, refsHref, shotHref, statusTone, timeText} from '@/lib/fromVideo';

export default function FromVideoProject() {
  const {id} = useParams<{id: string}>();
  const router = useRouter();
  const {data: p, error, reload, setData} = useApi<Project>(`/from-video/projects/${id}`);
  const act = useAction(reload);
  const [editSetup, setEditSetup] = useState(false);
  const [title, setTitle] = useState('');
  const [notes, setNotes] = useState('');
  const [answer, setAnswer] = useState('');
  const [pasteOpen, setPasteOpen] = useState(false);
  const [justPasted, setJustPasted] = useState(false);
  useEffect(() => { if (p) { setTitle(t => t || p.title); setNotes(n => n || p.notes); } }, [p]);
  if (!p) return <><Crumbs /><ErrorBox error={error} />
    {error ? <p className="muted">This shot list could not be opened. <Link href="/voiced/from-video">Go back to the list</Link> and open it again.</p>
      : <p className="muted">Loading…</p>}</>;

  const shots = p.shots || [];
  const setupOpen = p.step === 'setup' || editSetup;
  const showPaste = p.step !== 'setup' && (!shots.length || pasteOpen);
  const last = p.last_paste;
  const saveSetup = () => act.run('setup', async () => {
    const v = await api<Project>(`/from-video/projects/${p.id}`, {method: 'PUT', body: {title, notes, done_setup: true}});
    setData(v); setEditSetup(false);
  });
  const read = () => act.run('paste', async () => {
    const r = await api<any>(`/from-video/projects/${p.id}/paste`, {body: {text: answer}});
    setData(r.project); setAnswer(''); setPasteOpen(false); setJustPasted(true);
  });
  const archive = () => { if (confirm('Archive this shot list? It moves to the Archive page; nothing is deleted.'))
    act.run('archive', async () => { await api(`/from-video/projects/${p.id}/archive`, {method: 'POST'}); router.push('/voiced/from-video'); }); };

  return <>
    <Crumbs />
    <h1 style={{margin: 0}}>{p.title}</h1>
    <p className="sub"><span className={`ep-status ${p.status.tone}`}>{p.status.text}</span></p>
    <ErrorBox error={act.error} />
    {p.archived ? <div className="alert warn spread" role="status"><span>This shot list is archived: it is hidden from Home. Nothing was deleted.</span>
      <button className="btn sm primary" onClick={() => act.run('unarchive', () => api(`/from-video/projects/${p.id}/unarchive`, {method: 'POST'}))}>Unarchive</button></div> : null}
    <div className="stack">
      {/* 1. Name and notes */}
      {setupOpen ? <section className="card stack" aria-label="Name and notes">
        <h2 style={{margin: 0}}>1 · Name and notes</h2>
        <label className="field"><b>Name</b><input value={title} onChange={e => setTitle(e.target.value)} placeholder="e.g. The will reading" style={{width: '100%'}} /></label>
        <label className="field"><b>Your notes on the reference video</b>
          <textarea value={notes} onChange={e => setNotes(e.target.value)} rows={5} style={{width: '100%'}}
            placeholder="What happens, who is in it, how long it runs, anything you want to remember." /></label>
        <div className="row"><button className="btn primary" disabled={!title.trim() || !!act.busy} onClick={saveSetup}>{act.busy === 'setup' ? 'Saving…' : 'Continue'}</button>
          {editSetup ? <button className="btn" onClick={() => setEditSetup(false)}>Cancel</button> : null}</div>
      </section>
        : <div className="card spread small"><span>✓ Name and notes{p.notes ? <> · <span className="muted">{p.notes.slice(0, 90)}{p.notes.length > 90 ? '…' : ''}</span></> : null}</span>
          <button className="btn sm" onClick={() => setEditSetup(true)}>Change</button></div>}

      {/* 2. Paste ChatGPT's answer */}
      {p.step === 'setup' ? null : showPaste ? <section className="card stack" aria-label="Paste ChatGPT's answer">
        <h2 style={{margin: 0}}>2 · Paste ChatGPT&apos;s answer</h2>
        <p className="small muted" style={{margin: 0}}>Copy ChatGPT&apos;s whole answer (the shot table and the prompts) and paste it here as it is.
          {shots.length ? ' A later batch adds new shots and updates shots with the same number; pictures and clips you added are kept.' : ''}</p>
        <textarea aria-label="Paste ChatGPT's answer" value={answer} onChange={e => setAnswer(e.target.value)} rows={14}
          className="mono" style={{width: '100%', fontSize: 13}} placeholder="Paste ChatGPT's answer" />
        <div className="row"><button className="btn primary" disabled={!answer.trim() || !!act.busy} onClick={read}>{act.busy === 'paste' ? 'Reading…' : 'Read it · Free'}</button>
          {shots.length ? <button className="btn" onClick={() => { setPasteOpen(false); setAnswer(''); }}>Cancel</button> : null}</div>
      </section>
        : <div className="card stack small">
          <div className="spread"><span>✓ {shots.length} shot{shots.length === 1 ? '' : 's'} from {p.pastes} paste{p.pastes === 1 ? '' : 's'}</span>
            <button className="btn sm" onClick={() => setPasteOpen(true)}>Paste the next batch</button></div>
          {last && justPasted ? <div className="alert good" role="status" style={{margin: 0}}>{pasteSummary(last)}</div> : null}
        </div>}

      {last && last.flags.length && (justPasted || showPaste || !shots.length) ? <section className="card stack" aria-label="Not used from the last paste">
        <h3 style={{margin: 0}}>{last.flags.length} part{last.flags.length === 1 ? '' : 's'} of the last paste {last.flags.length === 1 ? 'was' : 'were'} not used</h3>
        <p className="small muted" style={{margin: 0}}>Nothing was guessed. If a part matters, ask ChatGPT to send it again in the shot format, then paste the answer.</p>
        {last.flags.map((f, i) => <RawFlag key={i} message={f.message} raw={f.raw} />)}
      </section> : null}

      {/* 3. Shots */}
      {shots.length ? <section className="card stack" aria-label="Shots">
        <div className="spread"><h2 style={{margin: 0}}>3 · Shots</h2><span className="small muted">{progressText(p.counts)}</span></div>
        <div className="small">References: {p.references?.length || 0} picture{p.references?.length === 1 ? '' : 's'}
          {p.missing_references?.length ? <span style={{color: 'var(--warn)'}}> · no picture yet: {p.missing_references.join(', ')}</span> : null}
          {' '}<Link className="btn sm" href={refsHref(p.id)}>{p.missing_references?.length ? 'Add pictures' : 'References'}</Link></div>
        <div className="home-list" style={{border: '1px solid var(--line)', borderRadius: 8}}>
          {shots.map(s => (
            <div className="home-row" key={s.number} style={{alignItems: 'flex-start'}}>
              <div className="home-row-text">
                <div className="home-row-title">Shot {pad2(s.number)} <span className="muted small">· {timeText(s)}</span></div>
                {s.line ? <div className="small" style={{overflowWrap: 'anywhere'}}>{s.speaker ? <b>{s.speaker}: </b> : null}{s.line.length > 110 ? s.line.slice(0, 110) + '…' : s.line}</div> : null}
                <div className="home-row-meta"><span className={`ep-status ${statusTone(s.status)}`}>{s.status_text}</span></div>
                <FlagList flags={s.flags} />
              </div>
              <Link className="btn primary sm" href={shotHref(p.id, s.number)}>Continue</Link>
            </div>))}
        </div>
      </section> : null}

      <details className="card small">
        <summary>Details</summary>
        <div className="stack" style={{marginTop: 10}}>
          <PasteHistory projectId={p.id} count={p.pastes || 0} />
          {p.archived_shots?.length ? <div className="stack"><b>Archived shots</b>{p.archived_shots.map(a => (
            <div className="spread" key={a.number}><span>Shot {pad2(a.number)} <span className="muted">{a.line.slice(0, 80)}</span></span>
              <button className="btn sm" onClick={() => act.run('un', () => api(`/from-video/projects/${p.id}/shots/${a.number}/unarchive`, {method: 'POST'}))}>Unarchive</button></div>))}</div> : null}
          {p.archived ? null : <div><button className="btn sm" disabled={!!act.busy} onClick={archive}>Archive this shot list</button>
            <span className="muted"> It moves to the Archive page; nothing is deleted.</span></div>}
        </div>
      </details>
    </div>
  </>;
}

// Every paste, oldest first; the text opens exactly as it was pasted.
function PasteHistory({projectId, count}: {projectId: number; count: number}) {
  const {data} = useApi<any[]>(count ? `/from-video/projects/${projectId}/pastes?n=${count}` : null);
  const [open, setOpen] = useState<{id: number; text: string} | null>(null);
  const show = async (pid: number) => { const r = await api<any>(`/from-video/projects/${projectId}/pastes/${pid}`); setOpen({id: pid, text: r.text}); };
  if (!count) return <span className="muted">No pastes yet.</span>;
  return <div className="stack"><b>Your pastes (kept exactly as pasted)</b>
    {(data || []).map((r, i) => <div key={r.id} className="stack">
      <div className="spread"><span>Paste {i + 1} · {r.at ? new Date(r.at).toLocaleString() : ''} · {r.chars} characters
        {r.added.length ? ` · added ${r.added.map(pad2).join(', ')}` : ''}{r.updated.length ? ` · updated ${r.updated.map(pad2).join(', ')}` : ''}
        {r.flags ? ` · ${r.flags} not used` : ''}</span>
        <button className="btn sm" onClick={() => open?.id === r.id ? setOpen(null) : show(r.id)}>{open?.id === r.id ? 'Hide' : 'Show the text'}</button></div>
      {open && open.id === r.id ? <pre className="mono" style={{whiteSpace: 'pre-wrap', overflowWrap: 'anywhere', maxHeight: 320, overflow: 'auto',
        background: 'var(--panel-2)', padding: 8, borderRadius: 6, margin: 0}}>{open.text}</pre> : null}
    </div>)}
  </div>;
}
