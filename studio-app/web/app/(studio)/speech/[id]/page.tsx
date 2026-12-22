'use client';
// Subtitle review for one clip: watch the clip, read its words against the sound, fix them, then approve.
// Nothing here is shown on a video until the owner presses Approve.
import Link from 'next/link';
import {useParams, useSearchParams} from 'next/navigation';
import {useCallback, useEffect, useRef, useState} from 'react';
import {api} from '@/lib/api';
import {useAction, usePoll} from '@/lib/hooks';
import {cueAt, seconds, STATE_TEXT, wordAt, type Cue, type Word} from '@/lib/speech';
import {Badge, Header, Problem, Progress} from '@/components/ui';

export default function SpeechReview() {
  const {id} = useParams<{id: string}>();
  const clipId = useSearchParams().get('clip') || 'clip1';
  const base = `/speech/stories/${id}/clips/${clipId}`;
  const [story, setStory] = useState<any>(null);      // the timeline view: the clip and its video
  const [state, setState] = useState<any>(null);      // where the subtitles stand
  const [t, setT] = useState<any>(null);              // the transcript, with its words, cues and checks
  const [now, setNow] = useState(0);
  const [selected, setSelected] = useState('');
  const [looked, setLooked] = useState(false);
  const [limits, setLimits] = useState({max_words: 4, max_chars: 28});
  const video = useRef<HTMLVideoElement>(null);
  const action = useAction();

  const load = useCallback(async () => {
    const s = await api(`${base}`);
    setState(s);
    if (s.transcript && ['review', 'approved'].includes(s.transcript.status)) {
      const full = await api(`/speech/transcripts/${s.transcript.id}`);
      setT(full); setLimits({max_words: full.settings.max_words, max_chars: full.settings.max_chars});
    } else setT(null);
  }, [base]);
  useEffect(() => { api(`/stories/${id}/timeline`).then(setStory).catch(() => {}); load().catch(() => {}); }, [id, load]);
  const waiting = ['pending'].includes(state?.state) || ['queued', 'running'].includes(state?.transcript?.status);
  usePoll(waiting, () => load().catch(() => {}), 2500);

  const clip = story?.clips?.find((c: any) => c.id === clipId);
  const asset = story?.footage?.find((a: any) => a.id === clip?.asset_id);
  useEffect(() => { if (video.current && t) video.current.currentTime = t.window[0]; }, [t?.id]);       // eslint-disable-line react-hooks/exhaustive-deps

  if (!state || !story) return <><Header title="Subtitles" /><Problem error={action.error} /></>;
  const words: Word[] = t?.words ?? [];
  const cues: Cue[] = t?.cues ?? [];
  const uncertain = new Set<string>(t?.qc?.review_words ?? []);
  const word = words.find(w => w.id === selected);
  const speaking = wordAt(words, now);
  const shown = cueAt(cues, now);
  const seek = (at: number) => { if (video.current) { video.current.currentTime = Math.max(at, 0); } };
  const send = (path: string, body: object, method = 'POST') => action.run(path, async () => { setT(await api(path, {method, body: {revision: t.revision, ...body}})); await load(); });
  const status = state.state as string;

  return (
    <>
      <Header title="Subtitles" sub={`${story.title} · ${clipId}`}>
        <Badge value={status} />
        <Link className="btn" href={`/timeline/${id}`}>Back to the editor</Link>
      </Header>
      <Problem error={action.error} />
      <p className="mb-4 text-sm text-muted" role="status">{STATE_TEXT[status]}</p>

      {waiting && <div className="card mb-4"><p className="mb-2 text-sm">Hearing the clip…</p><Progress value={state.transcript?.status === 'running' ? 50 : 5} /></div>}
      {state.transcript?.status === 'failed' && <div className="card mb-4"><p className="text-sm text-bad">{state.transcript.error}</p></div>}

      <div className="card mb-4 flex flex-wrap gap-2">
        <button className="btn btn-primary" disabled={!!action.busy || waiting}
          onClick={() => action.run('hear', async () => { await api(`${base}/transcribe`, {method: 'POST', body: {retry: !!state.transcript}}); await load(); })}>
          {state.transcript ? 'Hear it again' : 'Make checked subtitles'}</button>
        <button className="btn btn-danger" disabled={!!action.busy || status === 'disabled'}
          onClick={() => confirm('Show no subtitles on this clip? Its own sound is kept.') && action.run('off', async () => { await api(`${base}/disable`, {method: 'POST'}); await load(); })}>Turn subtitles off for this clip</button>
      </div>

      {t && <>
        <div className="mb-4 grid gap-4 lg:grid-cols-2">
          <div className="card">
            {asset ? <div className="relative">
              <video ref={video} src={asset.url} preload="metadata" playsInline controls className="max-h-96 w-full rounded-lg bg-black"
                onTimeUpdate={e => { const v = e.currentTarget; setNow(v.currentTime); if (v.currentTime >= t.window[1]) { v.pause(); v.currentTime = t.window[0]; } }} />
              {shown && !shown.unaligned && <p className="pointer-events-none absolute inset-x-0 bottom-12 text-center text-lg font-extrabold uppercase text-white [text-shadow:0_0_4px_#000]">
                {shown.words.map(wid => { const w = words.find(x => x.id === wid)!; return <span key={wid} className={w.id === speaking?.id ? 'text-yellow-300' : ''}>{w.text} </span>; })}</p>}
            </div> : <p className="text-sm text-muted">The video is not available here.</p>}
            <p className="mt-2 text-xs text-muted">This overlay shows the cues roughly. The finished look comes from the editor’s caption settings: preview the full video there after approving.</p>
            <p className="mt-2 text-sm text-muted">Language: {t.language || 'unknown'} · engine: {t.provider} {t.model} · {seconds(now)}</p>
          </div>

          <div className="card" aria-label="Checks">
            <div className="mb-2 flex items-center gap-2"><p className="h2">Checks</p><Badge value={t.qc.status} /></div>
            <p className="mb-2 text-sm text-muted">{t.qc.counts.words} words · {t.qc.counts.cues} subtitles · {t.qc.counts.words_to_review} to look at</p>
            {[...t.qc.errors.map((x: any) => ({...x, bad: true})), ...t.qc.warnings].length === 0 && <p className="text-sm">Nothing to fix.</p>}
            <ul className="max-h-56 space-y-1 overflow-auto text-sm">
              {[...t.qc.errors.map((x: any) => ({...x, bad: true})), ...t.qc.warnings].map((x: any, i: number) =>
                <li key={i}><button className={`text-left underline-offset-2 hover:underline ${x.bad ? 'text-bad' : ''}`} onClick={() => { if (x.at != null) seek(x.at); if (x.words[0]) setSelected(x.words[0]); }}>
                  {x.at != null ? `${seconds(x.at)} · ` : ''}{x.message}</button></li>)}
            </ul>
            {t.unaligned.length > 0 && <div className="mt-3 border-t border-line pt-3"><p className="mb-1 text-sm font-semibold">Heard, but not placed in time</p>
              {t.unaligned.map((u: any, i: number) => <p key={i} className="mb-1 text-sm">“{u.text}” <button className="link" onClick={() => send(`/speech/transcripts/${t.id}/words`, {edits: [{dismiss_unaligned: i}]}, 'PATCH')}>Remove</button></p>)}</div>}
          </div>
        </div>

        <div className="card mb-4">
          <p className="h2 mb-2">Words</p>
          <p className="mb-2 text-xs text-muted">Click a word to jump to it. Words with a coloured underline were heard with low confidence or odd timing.</p>
          <p className="leading-9">{words.map(w => (
            <button key={w.id} onClick={() => { setSelected(w.id); seek(w.start); }}
              className={`mr-1 rounded px-1 text-base ${w.id === selected ? 'bg-accent/20' : ''} ${w.id === speaking?.id ? 'font-bold text-accent' : ''} ${uncertain.has(w.id) ? 'underline decoration-amber-500 decoration-2 underline-offset-4' : ''} ${w.edited ? 'italic' : ''}`}>
              {w.text}</button>))}</p>
          {word && <WordEditor key={word.id + t.revision} word={word} now={now} send={(edits: object[]) => send(`/speech/transcripts/${t.id}/words`, {edits}, 'PATCH')} busy={!!action.busy} />}
        </div>

        <div className="card mb-4">
          <p className="h2 mb-2">Subtitles</p>
          <div className="mb-3 flex flex-wrap items-end gap-3">
            <label><span className="label">Words per subtitle</span><input className="input w-28" type="number" min={1} max={8} value={limits.max_words} onChange={e => setLimits({...limits, max_words: +e.target.value})} /></label>
            <label><span className="label">Letters per subtitle</span><input className="input w-28" type="number" min={8} max={60} value={limits.max_chars} onChange={e => setLimits({...limits, max_chars: +e.target.value})} /></label>
            <button className="btn" disabled={!!action.busy} onClick={() => send(`/speech/transcripts/${t.id}/cues/generate`, {settings: limits})}>Cut them again</button>
          </div>
          <ol className="space-y-1">{cues.map((c, i) => (
            <li key={c.id} className={`flex flex-wrap items-center gap-2 rounded px-2 py-1 ${shown?.id === c.id ? 'bg-accent/10' : ''}`}>
              <button className="w-24 text-left text-xs text-muted underline-offset-2 hover:underline" onClick={() => seek(c.start)}>{seconds(c.start)}</button>
              <span className="flex-1 text-sm">{c.unaligned ? <em className="text-bad">{c.text} (not timed)</em> : c.text}</span>
              {i + 1 < cues.length && !c.unaligned && <button className="btn min-h-8 px-2 py-0 text-xs" disabled={!!action.busy} onClick={() => send(`/speech/transcripts/${t.id}/cues/edit`, {op: 'merge', cue: c.id})}>Join next</button>}
              {word && c.words.includes(word.id) && c.words[0] !== word.id && <button className="btn min-h-8 px-2 py-0 text-xs" disabled={!!action.busy} onClick={() => send(`/speech/transcripts/${t.id}/cues/edit`, {op: 'split', cue: c.id, word: word.id})}>Split before “{word.text}”</button>}
            </li>))}</ol>
        </div>

        <div className="card mb-4">
          <label className="mb-3 flex items-start gap-2 text-sm"><input type="checkbox" className="mt-1" checked={looked} onChange={e => setLooked(e.target.checked)} />
            I watched the clip and read these subtitles against what is said.</label>
          <button className="btn btn-primary" disabled={!looked || !!action.busy || t.status !== 'review' || t.qc.status === 'failed' || t.unaligned.length > 0}
            onClick={() => send(`/speech/transcripts/${t.id}/approve`, {reviewed: true, timeline_version: state.timeline_version})}>
            {t.status === 'approved' ? 'Approved' : 'Approve these subtitles'}</button>
          {t.qc.status === 'failed' && <p className="mt-2 text-sm text-bad">These cannot be approved until the problems under “Checks” are fixed.</p>}
        </div>
      </>}
    </>
  );
}

function WordEditor({word, now, send, busy}: {word: Word; now: number; send: (edits: object[]) => unknown; busy: boolean}) {
  const [text, setText] = useState(word.text);
  const [start, setStart] = useState(String(word.start));
  const [end, setEnd] = useState(String(word.end));
  return (
    <div className="mt-3 flex flex-wrap items-end gap-3 border-t border-line pt-3">
      <label><span className="label">Word</span><input className="input w-40" value={text} onChange={e => setText(e.target.value)} /></label>
      <label><span className="label">Starts (s)</span><input className="input w-28" inputMode="decimal" value={start} onChange={e => setStart(e.target.value)} /></label>
      <label><span className="label">Ends (s)</span><input className="input w-28" inputMode="decimal" value={end} onChange={e => setEnd(e.target.value)} /></label>
      <button className="btn" onClick={() => setStart(now.toFixed(2))}>Starts here</button>
      <button className="btn" onClick={() => setEnd(now.toFixed(2))}>Ends here</button>
      <button className="btn btn-primary" disabled={busy} onClick={() => send([{id: word.id, text, start: +start, end: +end}])}>Save word</button>
      <button className="btn btn-danger" disabled={busy} onClick={() => send([{id: word.id, delete: true}])}>Delete word</button>
    </div>);
}
