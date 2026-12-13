'use client';
// Reference (M4c of docs/production-dashboard-plan.md). TEST ONLY, private: one reference video per project, its read-out,
// the extracted audio and its waveform, numbered contact sheets and an automatic shot-cut list (both analysis only: for
// ChatGPT, never for Flow, WaveSpeed or Grok), and the transcript pasted word for word. Every button is free (ffmpeg on this
// computer). Nothing here is ever offered as a character, set, angle or style picture, or as a picture or clip for a shot:
// the studio refuses these files there.
import {useState} from 'react';
import {api, uploadFile} from '@/lib/api';
import {useAction, useApi} from '@/lib/hooks';
import {useProject} from '@/components/ProjectFrame';
import {ErrorBox} from '@/components/ui';
import {CopyButton, Crumbs, FileSlot, Text} from '@/components/FromVideo';
import {ReferencePlayer} from '@/components/Reference';
import {REFERENCE_BUTTONS as B, ReferencePack, readOut, sheetRange} from '@/lib/reference';

export default function FromVideoReference() {
  const {p, error} = useProject();
  const pack = useApi<ReferencePack>(p ? `/from-video/projects/${p.id}/reference` : null);
  const history = useApi<{text: string; source: string; at: string | null}[]>(p ? `/from-video/projects/${p.id}/reference/transcript/history` : null);
  const act = useAction();
  const [draft, setDraft] = useState<string | null>(null);
  const r = pack.data;
  if (!p || !r) return <><Crumbs /><ErrorBox error={error || pack.error} /><p className="muted">Loading…</p></>;
  const base = `/from-video/projects/${p.id}/reference`;
  const set = (x: ReferencePack) => pack.setData(x);
  const post = (what: string) => act.run(what, async () => set(await api<ReferencePack>(`${base}/${what}`, {method: 'POST'})));
  const upload = (f: File) => act.run('video', async () => set(await uploadFile<ReferencePack>(`${base}/video`, f, {name: f.name})));
  const saveTranscript = () => act.run('transcript', async () => {
    set(await api<ReferencePack>(`${base}/transcript`, {method: 'PUT', body: {text: draft ?? ''}})); setDraft(null); await history.reload();
  });
  const busy = (k: string, label: string) => act.busy === k ? 'Working… (free, on this computer)' : label;
  const Private = () => <span className="badge warn">{r.label}</span>;

  return <>
    <Crumbs project={{id: p.id, title: p.title}} />
    <div className="spread"><h1 style={{margin: 0}}>Reference</h1><Private /></div>
    <p className="sub">The reference video is for study only: watch it, step through it, and give ChatGPT the contact sheets, the shot-cut list
      and the transcript. It is never used as a picture, clip, character, set or voice, and the studio refuses it there.</p>
    <ErrorBox error={act.error} />
    <div className="stack">
      <section className="card stack" aria-label="Reference video">
        <div className="spread"><h2 style={{margin: 0}}>Reference video</h2>{r.video ? <Private /> : null}</div>
        {r.video ? <>
          <p className="small" style={{margin: 0}}><b>{r.video.name}</b> · {readOut(r).join(' · ')}</p>
          <ReferencePlayer src={r.video.url} fps={r.fps} duration={r.duration_s} peaks={r.peaks} />
        </> : null}
        <FileSlot kind="clip" file={null} busy={act.busy === 'video'} onFile={upload}
          emptyText={r.video ? B.replace : B.video} />
        {r.video ? <p className="small muted" style={{margin: 0}}>A new video keeps the old one stored. Its audio, contact sheets and cuts are made again from the new one; the transcript stays.</p> : null}
      </section>

      <section className="card stack" aria-label="Audio">
        <div className="spread"><h2 style={{margin: 0}}>Audio</h2>{r.audio ? <Private /> : null}</div>
        {r.audio ? <audio src={r.audio.url} controls preload="metadata" style={{width: '100%'}} aria-label="Reference audio (test only, private)" /> : null}
        <div className="row"><button className={`btn${r.video && !r.audio ? ' primary' : ''}`} disabled={!r.video || !!act.busy} onClick={() => post('audio')}>
          {busy('audio', r.audio ? 'Extract the audio again · Free' : B.audio)}</button>
          <span className="small muted">{r.video ? 'ffmpeg takes the sound out of the video and computes the waveform once.' : 'Add the reference video first.'}</span></div>
      </section>

      <section className="card stack" aria-label="Contact sheets">
        <h2 style={{margin: 0}}>Contact sheets</h2>
        <div className="alert warn small" role="note"><b>{r.sheet_label}</b></div>
        <div className="row"><button className="btn" disabled={!r.video || !!act.busy} onClick={() => post('contact-sheets')}>
          {busy('contact-sheets', r.sheets.length ? B.sheetsAgain : B.sheets)}</button>
          <span className="small muted">One frame a second, 16 to a sheet, left to right and top to bottom, each frame stamped with its time.</span></div>
        <div className="grid" style={{gridTemplateColumns: 'repeat(auto-fill, minmax(240px, 1fr))', gap: 12}}>
          {r.sheets.map(s => <div key={s.id} className="stack small" style={{border: '1px solid var(--line)', borderRadius: 8, padding: 8}}>
            <b>Sheet {s.number} · {sheetRange(s)}</b>
            {s.file ? <><img src={s.file.url} alt={`Contact sheet ${s.number}, ${sheetRange(s)}`} style={{width: '100%', borderRadius: 6}} />
              <span className="muted">{r.sheet_label}</span>
              <span className="row"><a className="btn sm" href={s.file.url} target="_blank" rel="noreferrer">Open</a>
                <a className="btn sm" href={s.file.url} download={`contact-sheet-${String(s.number).padStart(2, '0')}.jpg`}>Download</a></span></> : null}
          </div>)}
        </div>
      </section>

      <section className="card stack" aria-label="Shot cuts">
        <div className="spread"><h2 style={{margin: 0}}>Shot cuts <span className="small muted" style={{fontWeight: 400}}>analysis only</span></h2>
          {r.cuts ? <CopyButton text={r.cuts.text} label="Copy the shot-cut list" /> : null}</div>
        <p className="small" style={{margin: 0, color: 'var(--warn)'}}>{r.cuts_label}</p>
        <div className="row"><button className="btn" disabled={!r.video || !!act.busy} onClick={() => post('cuts')}>{busy('cuts', r.cuts ? B.cutsAgain : B.cuts)}</button></div>
        {r.cuts ? <Text text={r.cuts.text} /> : null}
      </section>

      <section className="card stack" aria-label="Transcript">
        <div className="spread"><h2 style={{margin: 0}}>Transcript</h2>{r.transcript.text ? <CopyButton text={r.transcript.text} label="Copy the transcript" /> : null}</div>
        <p className="small muted" style={{margin: 0}}>Paste the transcript of the reference video. It is stored word for word; every saved version is kept. No speech-to-text runs here.</p>
        <textarea className="mono" rows={6} style={{width: '100%'}} value={draft ?? r.transcript.text} onChange={e => setDraft(e.target.value)} placeholder="Paste the transcript here" />
        <div className="row"><button className="btn" disabled={draft === null || draft === r.transcript.text || !!act.busy} onClick={saveTranscript}>{busy('transcript', B.transcript)}</button>
          <span className="small muted">{r.transcript.versions ? `${r.transcript.versions} version${r.transcript.versions === 1 ? '' : 's'} saved` : 'Nothing saved yet'}</span></div>
        {(history.data || []).length ? <details className="small"><summary>History</summary><div className="stack" style={{marginTop: 8}}>
          {(history.data || []).map((h, i) => <div key={i} className="stack" style={{borderLeft: '3px solid var(--line)', paddingLeft: 10}}>
            <span className="muted">{h.at ? new Date(h.at).toLocaleString() : ''}{i === 0 ? ' · in use' : ''}</span><Text text={h.text} /></div>)}
        </div></details> : null}
      </section>
    </div>
  </>;
}
