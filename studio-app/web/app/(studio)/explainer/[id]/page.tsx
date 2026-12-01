'use client';
// One Explainer Short, from the idea to the export. Each step is a section on this page:
// 1 Idea + ChatGPT prompt (Copy; the OpenAI API button stays off until a key is set) 2 Paste ChatGPT's answer
// 3 Review (beat table, flags, edits) 4 Cast and sets 5 Preview stills 6 Render 7 Music 8 Approve 9 Export.
import Link from 'next/link';
import {useParams, useSearchParams} from 'next/navigation';
import {useCallback, useEffect, useState} from 'react';
import {api} from '@/lib/api';
import {FLAG_LABEL, RISK_TONE, STATUS_LABEL, Short, editBeatSeconds, editCharacter, editPanelSet, editStep, flagFor,
  flagsByPlace, flowSteps, fmtSeconds, progressPct} from '@/lib/explainer';
import {CharacterEditor, SetPicker, Waveform} from '@/components/ExplainerParts';
import {ErrorBox} from '@/components/ui';
import {KitStory} from '@/components/KitStory';
import {copyText} from '@/lib/clipboard';
import {CopyFallback} from '@/components/CopyFallback';

function Section({n, title, children, done}: {n: number; title: string; children: React.ReactNode; done?: boolean}) {
  return <section className="card stack" id={`step-${n}`}>
    <h2 style={{margin: 0}}>{n}. {title} {done ? <span className="badge good">done</span> : null}</h2>{children}</section>;
}

export default function ExplainerShortPage() {
  const {id} = useParams<{id: string}>();
  const from = useSearchParams().get('from');
  const [s, setS] = useState<Short | null>(null);
  const [cat, setCat] = useState<any>(null);
  const [saved, setSaved] = useState<any[]>([]);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState('');
  const [idea, setIdea] = useState('');
  const [answer, setAnswer] = useState('');
  const [draft, setDraft] = useState<any>(null);          // the story with unsaved review edits
  const [stills, setStills] = useState<any[]>([]);
  const [copied, setCopied] = useState('');
  const [music, setMusic] = useState<any>(null);
  const [page, setPage] = useState(0);
  const [preview, setPreview] = useState<Record<number, string>>({});

  const load = useCallback(async () => {
    const v = await api<Short>(`/explainer/shorts/${id}`);
    setS(v); setDraft(null);
    return v;
  }, [id]);
  useEffect(() => {
    load().then(v => setIdea(v.idea)).catch(e => setError(e.message));
    api('/explainer/catalog').then(setCat).catch(() => {});
    api('/explainer/characters/saved').then(setSaved).catch(() => {});
  }, [load]);
  // poll while a job runs
  const running = s && [s.render.job?.status, s.final.job?.status].some(x => x === 'queued' || x === 'running');
  useEffect(() => { if (!running) return; const t = setInterval(() => load().catch(() => {}), 2000); return () => clearInterval(t); }, [running, load]);

  const act = async (label: string, fn: () => Promise<any>) => {
    setBusy(label); setError('');
    try { const r = await fn(); if (r && r.id && r.flags) setS(r); return r; }
    catch (e: any) { setError(e.message); } finally { setBusy(''); }
  };
  const saveStory = (story: any) => act('save', () => api(`/explainer/shorts/${id}/story`, {method: 'PUT', body: {story}}).then(r => { setDraft(null); setStills([]); return r; }));
  const [manual, setManual] = useState<{text: string; label: string} | null>(null);
  const copy = async (text: string, what: string) => {
    if (await copyText(text)) { setManual(null); setCopied(what); setTimeout(() => setCopied(''), 2000); } else setManual({text, label: what.replace(/ copied\.?.*$/, '')});
  };
  const loadMusic = async (p = page) => { const r = await act('music', () => api(`/explainer/shorts/${id}/music/suggest?page=${p}`)); if (r) setMusic(r); };

  if (!s) return <>
    <div className="spread"><h1>Explainer short</h1><Link href="/explainer" className="btn sm">All shorts</Link></div>
    <ErrorBox error={error} />{error ? <p className="muted">This short could not be opened. Go back to the list and open it again, or start a new one.</p> : <p className="muted">Loading…</p>}</>;
  const story = draft || s.story;
  const steps = flowSteps(s);
  const clean = !!s.story && !s.flags.length && !draft;
  const actions: string[] = (cat?.actions || []).map((a: any) => a.name);
  const emotions: string[] = cat?.emotions || [];
  const pct = progressPct(s.render.job);

  return (
    <>
      <div className="spread"><h1>{s.title}</h1><Link href="/explainer" className="btn sm">All shorts</Link></div>
      <p className="sub"><span className="badge">{STATUS_LABEL[s.status] || s.status}</span>
        {s.seconds ? <> · {fmtSeconds(s.seconds)} · style {s.style}</> : null}</p>
      <div className="steps">{steps.map((st, i) => <a key={st.key} href={`#step-${i + 1}`} className={`step ${st.done ? 'done' : ''}`}>{i + 1}. {st.label}</a>)}</div>
      <ErrorBox error={error} />
      <div className="stack">
        <Section n={1} title="Idea and ChatGPT prompt" done={!!s.story}>
          <label className="field"><b>Idea</b><textarea value={idea} onChange={e => setIdea(e.target.value)} /></label>
          <div className="row"><button className="btn sm" disabled={idea === s.idea || !!busy}
            onClick={() => act('idea', () => api(`/explainer/shorts/${id}/idea`, {method: 'PUT', body: {idea}}))}>Update the prompt</button></div>
          <label className="field"><b>Prompt for ChatGPT</b> <span className="muted small">(built from the template in the Library)</span>
            <textarea className="mono small" readOnly value={s.prompt} style={{minHeight: 180}} /></label>
          <div className="row">
            <button className="btn primary" onClick={() => copy(s.prompt, 'Prompt copied. Paste it into ChatGPT.')}>Copy prompt</button>
            <button className="btn" disabled title={s.openai_key ? 'Not built yet (no paid calls in this build)' : 'Set an OpenAI API key under Settings first'}>Generate with OpenAI API</button>
            {copied ? <span className="small muted">{copied}</span> : null}
          </div>
          {manual ? <CopyFallback text={manual.text} label={manual.label} onClose={() => setManual(null)} /> : null}
        </Section>

        <section className="card stack" id="step-kit">
          <details open={!!from}><summary><b>{from ? 'Make it with the pose-sheet renderer' : 'Or make it with the pose-sheet renderer'}</b> <span className="muted small">one copy, one paste, free to preview</span></summary>
            <div style={{marginTop: 12}}><KitStory idea={idea || s.idea} intake={from} shortId={id} /></div></details>
        </section>

        <Section n={2} title="Paste ChatGPT's answer" done={!!s.story}>
          <textarea className="mono small" value={answer} onChange={e => setAnswer(e.target.value)} style={{minHeight: 140}}
            placeholder="Paste the whole answer here (the JSON; text or ``` fences around it are fine)" />
          <div className="row"><button className="btn primary" disabled={!answer.trim() || !!busy}
            onClick={() => act('story', () => api(`/explainer/shorts/${id}/story`, {method: 'PUT', body: {text: answer}})).then(r => { if (r) { setAnswer(''); setStills([]); } })}>
            Use this answer</button>
            {s.story ? <span className="small muted">A story is saved; pasting a new answer replaces it.</span> : null}</div>
        </Section>

        {s.story ? <Section n={3} title="Review the story" done={clean}>
          {s.flags.length ? <div className="alert bad"><b>{s.flags.length} item(s) to fix before rendering</b> (nothing is guessed):
            {flagsByPlace(s.flags).map(([place, fl]) => <div key={place} className="small"><b>{place}</b>
              <ul>{fl.map((f, i) => <li key={i}>{FLAG_LABEL[f.kind] || f.kind}: {f.message}</li>)}</ul></div>)}</div>
            : <div className="alert good small">No flags: everything is in the engine's vocabulary.</div>}
          <div className="table-wrap"><table>
            <thead><tr><th>Beat</th><th>Seconds</th><th>Panel</th><th>Who</th><th>Action</th><th>Emotion</th><th>Target</th><th>Note</th></tr></thead>
            <tbody>{(story.beats || []).map((b: any, bi: number) => {
              const rows: any[] = [];
              const entries = Object.entries(b.steps || {}) as [string, any[]][];
              entries.forEach(([panel, list]) => (list || []).forEach((st, si) => rows.push({panel, st, si})));
              if (!rows.length) rows.push({panel: '', st: null, si: -1});
              return rows.map((r, ri) => {
                const f = r.st ? flagFor(s.flags, bi, r.panel, r.si) : undefined;
                return <tr key={`${bi}-${ri}`} style={f ? {background: 'color-mix(in srgb, var(--bad) 12%, transparent)'} : undefined} title={f?.message}>
                  <td>{ri === 0 ? b.beat ?? bi + 1 : ''}</td>
                  <td>{ri === 0 ? <input type="number" min={0.5} step={0.5} value={b.seconds} style={{width: 64}}
                    onChange={e => setDraft(editBeatSeconds(story, bi, Number(e.target.value)))} /> : ''}</td>
                  <td className="small">{r.panel}</td><td className="small">{r.st?.who}</td>
                  <td>{r.st ? <select value={r.st.action} onChange={e => setDraft(editStep(story, bi, r.panel, r.si, {action: e.target.value}))}>
                    {!actions.includes(r.st.action) ? <option value={r.st.action}>{r.st.action} (new action needed)</option> : null}
                    {actions.map(a => <option key={a}>{a}</option>)}</select> : null}</td>
                  <td>{r.st ? <select value={r.st.emotion || 'calm'} onChange={e => setDraft(editStep(story, bi, r.panel, r.si, {emotion: e.target.value}))}>
                    {r.st.emotion && !emotions.includes(r.st.emotion) ? <option value={r.st.emotion}>{r.st.emotion} (unknown)</option> : null}
                    {emotions.map(m => <option key={m}>{m}</option>)}</select> : null}</td>
                  <td>{r.st ? <input value={r.st.target || ''} style={{width: 90}} onChange={e => setDraft(editStep(story, bi, r.panel, r.si, {target: e.target.value || undefined}))} /> : null}</td>
                  <td className="small muted">{r.st?.detail}</td></tr>;
              });
            })}</tbody></table></div>
          <div className="row">
            <button className="btn primary" disabled={!draft || !!busy} onClick={() => saveStory(draft)}>Save changes and check again</button>
            {draft ? <button className="btn" onClick={() => setDraft(null)}>Discard changes</button> : null}
            {story.end_card ? <span className="small muted">End card: {(story.end_card.lines || []).join(' / ')}</span> : <span className="small muted">No end card</span>}
          </div>
          <details><summary className="small">Edit the whole story JSON</summary>
            <RawStory story={s.story} onSave={saveStory} /></details>
        </Section> : null}

        {s.story ? <Section n={4} title="Cast and sets" done={clean}>
          <p className="small muted">Designed by ChatGPT for this story. Edit a character's spec and click "Use these changes", or swap in a saved one.</p>
          {Object.entries(story.characters || {}).map(([cid, spec]: [string, any]) => (
            <div key={cid} className="stack">
              <CharacterEditor id={cid} spec={spec} set={(story.panels || []).find((p: any) => (p.cast || []).includes(cid))?.set || story.set || 'plain'}
                onChange={sp => saveStory(editCharacter(story, cid, sp))} />
              {saved.length ? <div className="row small">Use a saved character instead:
                <select defaultValue="" onChange={e => e.target.value && act('saved', () => api(`/explainer/shorts/${id}/use-saved-character`, {body: {character: cid, saved_id: Number(e.target.value)}}))}>
                  <option value="">choose…</option>{saved.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}</select></div> : null}
            </div>))}
          {cat ? (story.panels || []).map((p: any) => (
            <div key={p.id} className="row"><b style={{minWidth: 120}}>Panel {p.label || p.id}</b>
              <SetPicker value={p.set || story.set || 'plain'} sets={cat.sets} onChange={v => saveStory(editPanelSet(story, p.id, v))} /></div>)) : null}
        </Section> : null}

        {s.story ? <Section n={5} title="Preview stills" done={!!stills.length}>
          <div className="row"><button className="btn" disabled={!clean || !!busy}
            onClick={() => act('stills', () => api(`/explainer/shorts/${id}/stills`, {method: 'POST'})).then(r => r && setStills(r.stills))}>
            {busy === 'stills' ? 'Drawing…' : 'Make one still per beat'}</button>{!clean ? <span className="small muted">{draft ? 'Save your changes first (step 3).' : 'Fix the flags in step 3 first.'}</span> : null}</div>
          {stills.length ? <div className="grid cols-4">{stills.map(st => <figure key={st.index} style={{margin: 0}}>
            <img src={st.url} alt={st.label} style={{width: '100%', borderRadius: 6}} /><figcaption className="small muted">{st.label} · {st.t}s</figcaption></figure>)}</div> : null}
        </Section> : null}

        {s.story ? <Section n={6} title="Render" done={!!s.render.url && !s.render.stale}>
          <div className="row">
            <button className="btn primary" disabled={!clean || !!running || !!busy}
              onClick={() => act('render', () => api(`/explainer/shorts/${id}/render`, {method: 'POST'}))}>
              {s.render.url ? 'Render again' : 'Render the short ($0, the studio\'s CPU)'}</button>
            {!clean ? <span className="small muted">{draft ? 'Save your changes first (step 3).' : 'Fix the flags in step 3 first.'}</span> : null}
            {s.render.job ? <span className="small">Job {s.render.job.id}: {s.render.job.status}{pct != null && s.render.job.status === 'running' ? ` · ${pct}%` : ''}</span> : null}
          </div>
          {s.render.job?.status === 'running' && pct != null ? <div className="progress"><div style={{width: `${pct}%`}} /></div> : null}
          {s.render.job?.error ? <div className="alert bad small">{s.render.job.error}</div> : null}
          {s.render.stale ? <div className="alert warn small">The story changed after this render: render again before approving.</div> : null}
          {s.render.url ? <video src={s.render.url} controls style={{width: 270, borderRadius: 8}} /> : null}
        </Section> : null}

        {s.render.url ? <Section n={7} title="Music" done={!!s.music.track}>
          <p className="small">Mood from the story: <b>{s.music_mood || 'none'}</b>. Suggestions skip claimed tracks and tracks used in the last 5 shorts.
            Current: <b>{s.music.track ? `${s.music.track.title} (from ${s.music.offset.toFixed(1)} s)` : 'no music'}</b></p>
          {s.platform_warnings.map((w, i) => <div key={i} className="alert warn small">{w}</div>)}
          <div className="row"><button className="btn" onClick={() => loadMusic(page)}>Try music</button>
            <button className="btn" disabled={!music} onClick={() => { const p = page + 1; setPage(p); loadMusic(p); }}>Shuffle</button>
            <button className="btn" onClick={() => act('nomusic', () => api(`/explainer/shorts/${id}/music`, {method: 'PUT', body: {track_id: null}}))}>No music</button>
            <Link className="small" href="/explainer/library?tab=music">Music library</Link></div>
          {music && !music.picks.length ? <div className="alert warn small">No usable tracks ({music.library_size} in the library). Upload some in the Music library.</div> : null}
          {music?.picks.map((t: any) => (
            <div key={t.id} className="card row" style={{alignItems: 'center'}}>
              <div style={{minWidth: 200}}><b>{t.title}</b> <span className="muted small">{t.artist}</span><br />
                <span className="small">{t.source_label} · <span className={`badge ${RISK_TONE[t.risk]}`}>risk {t.risk}</span>
                  {t.content_id ? <span className="badge warn">Content ID</span> : null} {t.mood_match ? <span className="badge good">mood match</span> : null}</span><br />
                <span className="small muted">{t.moods.join(', ')} · {fmtSeconds(t.duration)} · {t.platforms.join(', ')}</span>
                {(t.warnings || []).map((w: string, i: number) => <div key={i} className="small" style={{color: 'var(--warn)'}}>{w}</div>)}</div>
              <Waveform peaks={t.waveform} w={160} />
              <div className="stack">
                <button className="btn sm" onClick={async () => { const r = await act('pv', () => api(`/explainer/shorts/${id}/music/preview/${t.id}`, {method: 'POST'})); if (r) setPreview(p => ({...p, [t.id]: r.url})); }}>
                  {busy === 'pv' ? 'Mixing…' : 'Preview with the video'}</button>
                <button className="btn sm primary" onClick={() => act('use', () => api(`/explainer/shorts/${id}/music`, {method: 'PUT', body: {track_id: t.id}}))}>Use this track</button></div>
              {preview[t.id] ? <video src={preview[t.id]} controls autoPlay style={{width: 180, borderRadius: 6}} /> : null}
            </div>))}
        </Section> : null}

        {s.render.url ? <Section n={8} title="Approve" done={!!s.approved_at}>
          <div className="row"><button className="btn good" disabled={!!s.approved_at || s.render.stale || !!busy}
            onClick={() => act('approve', () => api(`/explainer/shorts/${id}/approve`, {method: 'POST'}))}>
            {s.approved_at ? `Approved ${new Date(s.approved_at).toLocaleString()}` : 'Approve this short'}</button>
            <span className="small muted">{s.render.stale ? 'The story changed after the render: render again (step 6) first.' : 'Changing the story or the music after approval needs a new approval.'}</span></div>
        </Section> : null}

        {s.approved_at ? <Section n={9} title="Export" done={!!s.final.url}>
          <div className="row"><button className="btn primary" disabled={!!running || !!busy}
            onClick={() => act('export', () => api(`/explainer/shorts/${id}/export`, {method: 'POST'}))}>
            {s.final.url ? 'Export again' : 'Export: final video, thumbnail, caption'}</button>
            {s.final.job ? <span className="small">Job {s.final.job.id}: {s.final.job.status}</span> : null}</div>
          {s.final.job?.error ? <div className="alert bad small">{s.final.job.error}</div> : null}
          {s.final.url ? <div className="row" style={{alignItems: 'flex-start'}}>
            <div className="stack"><video src={s.final.url} controls style={{width: 240, borderRadius: 8}} /><a className="btn sm" href={s.final.url} download>Download MP4</a></div>
            {s.final.thumbnail ? <div className="stack"><img src={s.final.thumbnail} alt="thumbnail" style={{width: 180, borderRadius: 8}} /><a className="btn sm" href={s.final.thumbnail} download>Download thumbnail</a></div> : null}
            <div className="stack" style={{flex: 1, minWidth: 240}}><textarea readOnly value={s.final.caption} style={{minHeight: 120}} />
              <div className="row"><button className="btn sm" onClick={() => copy(s.final.caption, 'Caption copied.')}>Copy caption</button>
                <a className="btn sm" href={`/api/explainer/shorts/${id}/caption.txt`}>Download caption</a></div></div>
          </div> : null}
        </Section> : null}
      </div>
    </>
  );
}

function RawStory({story, onSave}: {story: any; onSave: (s: any) => void}) {
  const [text, setText] = useState(JSON.stringify(story, null, 1));
  useEffect(() => setText(JSON.stringify(story, null, 1)), [story]);
  let ok = true;
  try { JSON.parse(text); } catch { ok = false; }
  return <div className="stack"><textarea className="mono small" style={{minHeight: 300, width: '100%'}} value={text} onChange={e => setText(e.target.value)} />
    <div className="row"><button className="btn sm" disabled={!ok} onClick={() => onSave(JSON.parse(text))}>Save JSON and check</button>
      {!ok ? <span className="small" style={{color: 'var(--bad)'}}>Not valid JSON</span> : null}</div></div>;
}
