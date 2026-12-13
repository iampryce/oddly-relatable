'use client';
import {useEffect, useState} from 'react';
import Link from 'next/link';
import {ADVANCED} from '@/components/Shell';
import SetStaging from '@/components/SetStaging';
import {SpacingWarning} from '@/components/SetPanel';
import {BulkDelete, DeleteButton} from '@/components/BinButtons';
import {api, uploadFile} from '@/lib/api';
import {useAction, useApi} from '@/lib/hooks';
import {ErrorBox} from '@/components/ui';
import {stagingSummary} from '@/lib/setStaging';
import {gpuLine, sessionLine, allInPerClip} from '@/lib/gpuView';
import {usd} from '@/lib/stickPipeline';
import {ChannelsPanel} from '@/components/ChannelsPanel';
import {ProvidersPanel} from '@/components/Providers';

// Capabilities come from the server's provider registry (capabilities.py): which providers exist, what they need,
// whether they are integrated, configured and VERIFIED by a real worker test. Nothing here is assumed.
const CAP_ORDER = ['script', 'transcription', 'vision', 'image', 'voice', 'motion', 'lipsync', 'sound', 'storage', 'publishing'];
const CREDENTIALS: [string, string][] = [
  ['openai_api_key', 'OpenAI API key'], ['anthropic_api_key', 'Anthropic API key'], ['elevenlabs_api_key', 'ElevenLabs API key'],
  ['fish_api_key', 'Fish Audio API key'],
  ['aws_access_key_id', 'AWS access key ID (S3)'], ['aws_secret_access_key', 'AWS secret access key (S3)'],
  ['youtube_client_id', 'YouTube OAuth client ID'], ['youtube_client_secret', 'YouTube OAuth client secret'],
  ['youtube_refresh_token', 'YouTube refresh token (set by "Connect YouTube")'], ['comfyui_token', 'ComfyUI access token (optional)'],
  ['fal_key', 'fal.ai API key (hosted video models)'], ['wavespeed_api_key', 'WaveSpeed API key (talking shots; stick pipeline images and video)'], ['gemini_api_key', 'Gemini API key (video quality checks; use a billing-enabled project)'],
  ['runpod_api_key', 'RunPod API key (rented GPU sessions; stays on the studio)'], ['gpu_worker_token', 'GPU worker token (our own GPU machine)'],
];
const NEED_LABEL = (n: string) => n === 'tool:codex' ? 'Codex installed and signed in with ChatGPT on the server' : n.startsWith('tool:') ? `${n.slice(5)} installed on the worker` : n.startsWith('setting:') ? `${n.slice(8).replace('.', ' ')} set below` :
  (CREDENTIALS.find(([k]) => k === n)?.[1] || n.replace(/_/g, ' '));

function useSection(name: string, value: any) {
  const [v, setV] = useState<any>(value);
  const [dirty, setDirty] = useState(false);
  const [saved, setSaved] = useState(false);
  const {busy, error, run} = useAction();
  // keep unsaved edits while the page refreshes test results in the background
  useEffect(() => { if (!dirty) setV(value); }, [value, dirty]);
  const set = (k: string, x: any) => { setSaved(false); setDirty(true); setV((o: any) => ({...o, [k]: x})); };
  const save = async () => { if (await run('save', () => api(`/settings/${name}`, {method: 'PUT', body: v}))) { setSaved(true); setDirty(false); } };
  return {v, set, save, busy, error, saved};
}

function SaveRow({s}: {s: ReturnType<typeof useSection>}) {
  return <div className="row"><button className="btn primary" disabled={!!s.busy} onClick={s.save}>Save</button>{s.saved && <span className="badge good">saved</span>}</div>;
}

function Section({name, title, value, children}: {name: string; title: string; value: any; children: (v: any, set: (k: string, x: any) => void) => React.ReactNode}) {
  const s = useSection(name, value);
  return <div className="card stack"><h2>{title}</h2><ErrorBox error={s.error} />{children(s.v, s.set)}<SaveRow s={s} /></div>;
}

// Self-hosted GPU worker (docs/GPU-INFRASTRUCTURE.md §11): the mode and its one address, the rented-session limits,
// this month against the cap, the sessions (with a stop button) and, on request, the prepaid RunPod balance.
function GpuCard({value}: {value: any}) {
  const st = useApi<any>('/gpu', 5000);
  const {busy, error, run} = useAction(st.reload);
  const [balance, setBalance] = useState<string>('');
  const s = useSection('gpu', value);
  const v = s.v;
  const num = (k: string) => (e: any) => s.set(k, Number(e.target.value));
  return (
    <div className="card stack" id="gpu-worker"><h2>GPU worker (self-hosted video)</h2>
      <ErrorBox error={s.error || error || st.error} />
      <p className="muted small">The same worker image runs on a rented pod or on our own machine. Rented sessions are billed per second, launched only for clips you approve, and terminated when idle. Off by default.</p>
      <div className="grid cols-2">
        <div><label htmlFor="gpu-mode">Mode</label><select id="gpu-mode" value={v.mode} onChange={e => s.set('mode', e.target.value)}>
          <option value="off">Off</option><option value="rented">Rented (RunPod Secure Cloud)</option><option value="own">Our own machine</option></select></div>
        {v.mode === 'own' && <div><label htmlFor="gpu-url">Worker address</label><input id="gpu-url" value={v.worker_url} placeholder="https://…:8000" onChange={e => s.set('worker_url', e.target.value)} /></div>}
        {v.mode === 'rented' && <>
          <div><label htmlFor="gpu-type">GPU type</label><input id="gpu-type" value={v.gpu_type} onChange={e => s.set('gpu_type', e.target.value)} /></div>
          <div><label htmlFor="gpu-image">Worker image (pinned by digest)</label><input id="gpu-image" value={v.image} placeholder="registry/oddstudio-gpu-worker@sha256:…" onChange={e => s.set('image', e.target.value)} /></div>
          <div><label htmlFor="gpu-cap">Monthly cap (USD)</label><input id="gpu-cap" type="number" min={0} step={5} value={v.monthly_cap_usd} onChange={num('monthly_cap_usd')} /></div>
          <div><label htmlFor="gpu-warn">Warn at (share of the cap)</label><input id="gpu-warn" type="number" min={0.1} max={1} step={0.05} value={v.warn_at} onChange={num('warn_at')} /></div>
          <div><label htmlFor="gpu-idle">Terminate after idle (minutes)</label><input id="gpu-idle" type="number" min={1} max={60} value={v.idle_minutes} onChange={num('idle_minutes')} /></div>
          <div><label htmlFor="gpu-life">Maximum session length (minutes)</label><input id="gpu-life" type="number" min={15} max={480} value={v.max_lifetime_minutes} onChange={num('max_lifetime_minutes')} /></div>
          <label className="row small" style={{fontWeight: 400, color: 'inherit'}}>
            <input type="checkbox" style={{width: 'auto'}} checked={!!v.allow_expensive_gpus} onChange={e => s.set('allow_expensive_gpus', e.target.checked)} />
            Allow expensive GPUs for talking shots: try the A100 (about $2.09–2.19/h) when no L40S or RTX 6000 Ada (about $1.09/h) is free</label>
        </>}
      </div>
      <SaveRow s={s} />
      {st.data && <div className="stack small">
        <span className={st.data.ok ? '' : 'muted'}>{gpuLine(st.data)}</span>
        {(st.data.sessions || []).map((x: any) => <div key={x.id} className="row" style={{gap: 6}}>
          <span>{sessionLine(x)}{allInPerClip(x) !== null ? ` · all-in ${'$' + allInPerClip(x)!.toFixed(3)} per clip` : ''}</span>
          {x.status !== 'ended' && <button className="btn sm" disabled={!!busy} onClick={() => window.confirm('Terminate this GPU session now? A clip still running on it fails and can be retried.') &&
            run('stop', () => api(`/gpu/sessions/${x.id}/terminate`, {method: 'POST'}))}>Terminate now</button>}</div>)}
        {v.mode === 'rented' && <div><button className="btn sm" onClick={async () => { const b = await api('/gpu/balance'); setBalance(b.balance_usd === null ? 'not readable' : `$${b.balance_usd.toFixed(2)}`); }}>Show RunPod balance</button> {balance}</div>}
      </div>}
    </div>);
}

function TestResult({t}: {t: any}) {
  if (!t) return <span className="muted small">not tested</span>;
  if (t.status === 'queued' || t.status === 'running') return <span className="badge busy">{t.status === 'queued' && t.error ? 'retrying' : 'testing'}…</span>;
  if (t.status === 'failed') return <span className="stack"><span className="badge bad">test failed</span><span className="small">{t.error}</span></span>;
  const r = t.result || {}, ct = t.content_type || '';
  const facts = [r.seconds_taken !== undefined && `${r.seconds_taken} s`, r.channel && `channel ${r.channel}`, r.bucket && `bucket ${r.bucket}`,
    r.voice && `voice ${r.voice}`, r.answer?.joke && `“${r.answer.joke}”`, r.transcript && `heard “${r.transcript}” (${r.words_matched} of words, ${r.word_timestamps} word timings)`,
    r.answer?.figures !== undefined && `saw ${r.answer.figures} figures, ${r.answer.raising} raising an arm`, r.mouth_shapes && `${r.cues} mouth cues (${r.mouth_shapes})`,
    r.devices && r.devices.join(', '), r.render_seconds && `rendered in ${r.render_seconds} s`].filter(Boolean).join(' · ');
  return (
    <span className="stack">
      <span><span className="badge good">test passed</span> <span className="muted small">{facts}</span></span>
      {t.url && ct.startsWith('audio') && <audio controls src={t.url} style={{maxWidth: '100%'}} />}
      {t.url && ct.startsWith('image') && <img src={t.url} alt="test result" style={{maxWidth: 160, background: '#eee', borderRadius: 6}} />}
      {t.url && ct.startsWith('video') && <video controls src={t.url} style={{maxWidth: 220, borderRadius: 6}} />}
    </span>);
}

function ProviderRows({cap, reload}: {cap: any; reload: () => unknown}) {
  const {busy, error, run} = useAction(reload);
  return (
    <div className="stack">
      <ErrorBox error={error} />
      <div className="table-wrap"><table>
        <thead><tr><th>Provider</th><th>Status</th><th>Real worker test</th></tr></thead>
        <tbody>{Object.entries(cap.providers).map(([pid, p]: [string, any]) => (
          <tr key={pid}>
            <td><strong>{p.label}</strong>{p.default_model && <div className="muted small">default model {p.default_model}</div>}{p.cost_label && <div className="small"><span className="badge good">{p.cost_label}</span></div>}{p.note && <div className="muted small">{p.note}</div>}</td>
            <td className="small">
              {!p.implemented ? <span className="badge">not integrated</span> : p.verified ? <span className="badge good">verified</span> :
                p.configured ? <span className="badge warn">configured, not verified</span> : <span className="badge bad">not configured</span>}
              {p.implemented && p.missing.length > 0 && <div className="muted">needs: {p.missing.map(NEED_LABEL).join(', ')}</div>}
            </td>
            <td className="small">
              {(p.implemented || p.note?.includes('connection')) && !p.note?.includes('paid per clip') &&
                <button className="btn sm" disabled={!!busy || ['queued', 'running'].includes(p.last_test?.status)}
                  onClick={() => run(pid, () => api('/settings/test', {method: 'POST', body: {target: p.test_target}}))}>Test</button>}{' '}
              <TestResult t={p.last_test} />
            </td>
          </tr>))}
        </tbody></table></div>
    </div>);
}

// Provider choice (primary, fallback, model) for capabilities that have a selectable provider.
function Selection({cap, s}: {cap: any; s: ReturnType<typeof useSection>}) {
  const ids = Object.entries(cap.providers).filter(([, p]: [string, any]) => p.implemented);
  const opts = (none: string) => [<option key="none" value="none">{none}</option>, ...ids.map(([k, p]: [string, any]) => <option key={k} value={k}>{p.label}</option>)];
  const sec = cap.section;
  return (
    <div className="grid cols-2">
      <div><label htmlFor={`${sec}-provider`}>Primary provider</label><select id={`${sec}-provider`} value={s.v.provider ?? 'none'} onChange={e => s.set('provider', e.target.value)}>{opts('Off')}</select></div>
      {'fallback' in s.v && <div><label htmlFor={`${sec}-fallback`}>Fallback provider</label><select id={`${sec}-fallback`} value={s.v.fallback || 'none'} onChange={e => s.set('fallback', e.target.value)}>{opts('No fallback')}</select></div>}
      {'model' in s.v && <div><label htmlFor={`${sec}-model`}>Model (empty: the provider default)</label><input id={`${sec}-model`} value={s.v.model} onChange={e => s.set('model', e.target.value)} /></div>}
    </div>);
}

function CapabilityCard({id, cap, sections, data, reload}: {id: string; cap: any; sections: any; data: any; reload: () => unknown}) {
  const s = useSection(cap.section, sections[cap.section]);
  const i = data.integrations;
  const selectable = !['storage', 'publishing'].includes(id);
  return (
    <div className="card stack">
      <h2>{cap.label}</h2>
      <ErrorBox error={s.error} />
      {selectable && <Selection cap={cap} s={s} />}
      {id === 'image' && <div><label htmlFor="image-size">Size</label><select id="image-size" value={s.v.size} onChange={e => s.set('size', e.target.value)}><option>1024x1536</option><option>1024x1024</option></select></div>}
      {id === 'voice' && <div className="grid cols-2">
        <div><label htmlFor="voice-default">Default voice</label><input id="voice-default" value={s.v.default_voice} onChange={e => s.set('default_voice', e.target.value)} placeholder="alloy, an ElevenLabs voice id, or a Piper model file" /></div>
        <div><label htmlFor="voice-gain">Voice level (0.2–2)</label><input id="voice-gain" type="number" step="0.1" min={0.2} max={2} value={s.v.gain ?? 1} onChange={e => s.set('gain', Number(e.target.value))} /></div>
        <div><label htmlFor="voice-fish-default">Fish Audio default voice (used when Fish is the fallback, and by its test if no character has a Fish voice)</label><input id="voice-fish-default" value={s.v.fish_default_voice ?? ''} onChange={e => s.set('fish_default_voice', e.target.value)} placeholder="Fish voice id" /></div>
        <div style={{gridColumn: '1 / -1'}}><label htmlFor="voice-library">Fish voice library (auto-casting). One voice per line: voice id or fish.audio link | label | him/her/neutral | how it sounds. New characters get the best match; each can be changed.</label>
          <textarea id="voice-library" rows={6} value={s.v.library ?? ''} onChange={e => s.set('library', e.target.value)} placeholder={'e3cd384158934cc9a01029cd7d278634 | Warm advisor | her | calm, warm, reassuring'} /></div></div>}
      {id === 'voice' && <VoiceCompare />}
      {id === 'vision' && <div><label htmlFor="vision-notes-cap">Video notes: most one episode may cost (USD; shown before every upload)</label>
        <input id="vision-notes-cap" type="number" min={0.01} max={10} step={0.05} value={s.v.notes_cap_usd ?? 0.5} onChange={e => s.set('notes_cap_usd', Number(e.target.value))} /></div>}
      {id === 'transcription' && <div><label htmlFor="tr-lang">Language (empty: detect)</label><input id="tr-lang" value={s.v.language} onChange={e => s.set('language', e.target.value)} placeholder="en" /></div>}
      {id === 'motion' && <>
        <p className="muted small">The studio 2D rig animator performs the script&apos;s acting on the CPU and keeps the approved characters exact. Hosted video models (fal.ai) are paid per clip and capped by the budget below.</p>
        <div><label htmlFor="motion-budget">Experimental budget for paid generation (USD)</label><input id="motion-budget" type="number" min={0} step={1} value={s.v.budget_usd ?? 25} onChange={e => s.set('budget_usd', Number(e.target.value))} /></div>
        <div><label htmlFor="motion-talking">Talking-shot provider (shot comparison)</label>
          <select id="motion-talking" value={s.v.talking_provider || 'wavespeed-infinitetalk-fast'} onChange={e => s.set('talking_provider', e.target.value)}>
            <option value="wavespeed-infinitetalk-fast">WaveSpeed InfiniteTalk fast ($0.015/s of audio, 3 s minimum)</option>
            <option value="wavespeed-kling-v1-avatar-standard">WaveSpeed Kling v1 Avatar Standard ($0.05/s, 3 s minimum; fallback only)</option></select></div>
        <div><label htmlFor="motion-plan-cap">Hard cap per shot plan for talking shots (USD, every run of the plan)</label><input id="motion-plan-cap" type="number" min={0.05} max={10} step={0.05} value={s.v.talking_plan_cap_usd ?? 0.5} onChange={e => s.set('talking_plan_cap_usd', Number(e.target.value))} /></div>
        <p className="small">The hosted model comparison runs from <a href="/production#motion-comparison">Production › Motion Model Comparison</a>.</p></>}
      {id === 'storage' && <><div className="grid cols-2">
        <div><label htmlFor="storage-backend">Store new media in</label><select id="storage-backend" value={s.v.backend || i.storage} onChange={e => s.set('backend', e.target.value)}><option value="local">Server volume</option><option value="s3">AWS S3</option></select></div>
        <div><label htmlFor="storage-bucket">S3 bucket</label><input id="storage-bucket" value={s.v.bucket} onChange={e => s.set('bucket', e.target.value)} /></div>
        <div><label htmlFor="storage-region">S3 region</label><input id="storage-region" value={s.v.region} onChange={e => s.set('region', e.target.value)} placeholder="eu-central-1" /></div>
        <div><label htmlFor="storage-prefix">Key prefix</label><input id="storage-prefix" value={s.v.prefix} onChange={e => s.set('prefix', e.target.value)} /></div></div>
        <p className="muted small">The database and job queue stay on the server; S3 holds media only. Media saved before switching stays on the server volume and keeps working.</p></>}
      {id === 'publishing' && <><div className="grid cols-2">
        <div><label htmlFor="yt-privacy">Default visibility</label><select id="yt-privacy" value={s.v.default_privacy} onChange={e => s.set('default_privacy', e.target.value)}><option value="private">Private</option><option value="unlisted">Unlisted</option><option value="public">Public</option></select></div>
        <div><label htmlFor="yt-tags">Default tags (comma separated)</label><input id="yt-tags" value={(s.v.default_tags || []).join(', ')} onChange={e => s.set('default_tags', e.target.value.split(',').map((x: string) => x.trim()).filter(Boolean))} /></div></div>
        <div className="row"><a className="btn" href="/api/youtube/connect">Connect YouTube channel</a><span className={`badge ${i.youtube ? 'good' : ''}`}>{i.youtube ? 'connected' : 'not connected'}</span></div>
        <p className="muted small">Save the OAuth client ID and secret under Credentials first. Every video still needs your publish approval.</p></>}
      <SaveRow s={s} />
      <ProviderRows cap={cap} reload={reload} />
    </div>);
}

function VoiceCompare() {
  const {data, reload} = useApi<any>('/voice/compare', 5000);
  const {busy, error, run} = useAction(reload);
  const job = data?.job, res = data?.result;
  const active = job && ['queued', 'running'].includes(job.status);
  const cell = (x: any) => !x ? '—' : (<div className="stack small"><audio controls src={x.url} style={{maxWidth: 220}} />
    <span className="muted">{x.voice} · {x.audio_seconds} s audio · made in {x.generation_seconds} s (×{x.real_time_factor} real time) · CPU {x.cpu_seconds} s{x.peak_worker_mb ? ` · peak ${x.peak_worker_mb} MB` : ''}</span></div>);
  return (
    <div className="stack">
      <h3>Kokoro vs Piper (identical lines)</h3>
      <ErrorBox error={error || (job?.status === 'failed' ? job.error : '')} />
      <div className="row"><button className="btn" disabled={!!busy || active} onClick={() => run('cmp', () => api('/voice/compare', {method: 'POST'}))}>{active ? 'Comparing…' : 'Run voice comparison'}</button>
        <span className="muted small">Free: both engines run on the worker&apos;s CPU. Does not change any character&apos;s voice.</span></div>
      {res?.rows && <div className="table-wrap"><table>
        <thead><tr><th>Line</th><th>Piper</th><th>Kokoro</th></tr></thead>
        <tbody>{res.rows.map((r: any) => <tr key={r.character}><td className="small"><strong>{r.name}</strong><div>“{r.text}”</div></td><td>{cell(r.piper)}</td><td>{cell(r.kokoro)}</td></tr>)}</tbody>
      </table></div>}
      {res && <span className="muted small">Kokoro model load: {res.kokoro_load_seconds} s (once per worker start).</span>}
    </div>);
}

function SetCandidate({set: x, reload, minHead}: {set: any; reload: () => unknown; minHead: number}) {
  const [b, setB] = useState<any>(x.blocking);
  const [editing, setEditing] = useState(false);
  const [checked, setChecked] = useState<any[] | null>(null);
  const {busy, error, run} = useAction(reload);
  const saveStaging = () => run('staging', async () => { const r: any = await api(`/sets/${x.id}/staging`, {method: 'PUT', body: {blocking: b}}); setChecked(r.episodes); setEditing(false); });
  const field = (k: string, label: string) => <div><label htmlFor={`${x.id}-${k}`}>{label}</label><input id={`${x.id}-${k}`} type="number" value={b[k]} onChange={e => setB((o: any) => ({...o, [k]: Number(e.target.value)}))} /></div>;
  return (
    <div className="stack small" style={{borderTop: '1px solid var(--line, #ddd)', paddingTop: 8}}>
      <div className="row" style={{gap: 8}}><strong>{x.label}</strong><span className={`badge ${x.status === 'approved' ? 'good' : x.status === 'rejected' ? 'bad' : 'warn'}`}>{x.status}</span>{x.view && <span className="badge">{x.view}{x.room && x.room !== x.id ? ` · pair of ${x.room}` : ''}</span>}<span className="muted">{x.width}×{x.height}</span></div>
      <ErrorBox error={error} />
      <div className="row" style={{alignItems: 'flex-start', gap: 12, flexWrap: 'wrap'}}>
        {x.url && <a href={x.url} target="_blank" rel="noreferrer"><img src={x.url} alt={x.label} style={{width: 150, borderRadius: 6}} /></a>}
        {x.preview_url && <div className="stack"><img src={x.preview_url} alt="staging" style={{width: 150, borderRadius: 6}} /><span className="muted">red: floor line · blue: standing area</span></div>}
      </div>
      {x.status === 'candidate' && <>
        {x.seats_wanted > (b.seats || (b.seat ? [b.seat] : [])).length && <span className="alert warn">Made for at least {x.seats_wanted} seated people: mark {x.seats_wanted} seat(s) ("Add a seat") before approving, or the extra people will stand.</span>}
        <div className="grid cols-2">{field('floor_y', 'Floor line (px from top)')}{field('stand_min_x', 'Standing area from x')}{field('stand_max_x', 'Standing area to x')}</div>
        {x.url && <SetStaging url={x.url} width={x.width} height={x.height} blocking={b} onChange={setB} />}
        {x.suggested && <span className="small">Suggested by the vision model: {x.suggested.summary}</span>}
        <SpacingWarning seats={b.seats || (b.seat ? [b.seat] : [])} need={minHead} />
        <div className="row"><button className="btn primary" disabled={!!busy} onClick={() => run('ok', () => api(`/sets/${x.id}/decide`, {method: 'POST', body: {decision: 'approve', blocking: b}}))}>Approve set</button>
          <button className="btn" disabled={!!busy} onClick={() => run('no', () => api(`/sets/${x.id}/decide`, {method: 'POST', body: {decision: 'reject'}}))}>Reject</button></div></>}
      {x.status !== 'rejected' && <label className="small row" style={{gap: 4}}><input type="checkbox" checked={!!x.kept} disabled={!!busy}
        onChange={e => run('keep', () => api(`/sets/${x.id}/keep`, {method: 'POST', body: {keep: e.target.checked}}))} />
        Keep this set for future episodes (otherwise only {x.episode_id ? 'its own episode' : 'episodes that already use it'} can use it)</label>}
      {x.prompt && <details><summary className="small">The exact request sent to the image API</summary><pre className="small" style={{whiteSpace: 'pre-wrap'}}>{x.request ? `endpoint: ${x.request.endpoint}\nmodel: ${x.request.model}\nsize: ${x.request.size}\nreference image: ${x.request.reference_image}\nprompt:\n${x.request.prompt}` : x.prompt}</pre></details>}
      <div><DeleteButton kind="set" id={x.id} label={`the set ${x.label} (${x.status})`} onDone={reload} /></div>
    </div>);
}

function SetsCard() {
  const {data, reload} = useApi<any>('/sets', 5000);
  const [label, setLabel] = useState(''), [desc, setDesc] = useState('');
  const {busy, error, run} = useAction(reload);
  const active = (data?.jobs || []).filter((j: any) => ['queued', 'running'].includes(j.status) && !j.payload?.episode_id);
  // feat/episode-workspace: only the library here (sets kept for reuse, and sets made on this page); an episode's own
  // candidates are approved, staged and kept on that episode's page (its Set section)
  const library = (data?.sets || []).filter((x: any) => x.kept || !x.episode_id);
  const elsewhere = (data?.sets || []).length - library.length;
  return (
    <div className="card stack" id="sets">
      <div className="spread"><h2>Sets library (kept for reuse)</h2><BulkDelete what="sets" label="Delete unused candidates" onDone={reload} /></div>
      <p className="muted small">The sets kept for future episodes, and library sets made here. Each episode makes, approves and stages its own set on its own page (Set section); keep one there to see it here and offer it to other episodes.{elsewhere > 0 ? ` ${elsewhere} set(s) belong to a single episode and are managed on that episode's page.` : ''}</p>
      <ErrorBox error={error} />
      {library.map((x: any) => <SetCandidate key={`${x.id}-${x.status}-${x.created}`} set={x} reload={reload} minHead={data?.min_head_px || 0} />)}
      {!library.length && <p className="muted small">No set kept for reuse yet.</p>}
      {active.length > 0 && <span className="badge busy">generating {active.length} candidate(s)…</span>}
      {(data?.jobs || []).filter((j: any) => j.status === 'failed' && !j.payload?.episode_id).slice(0, 2).map((j: any) => <div key={j.id} className="small" style={{color: 'var(--bad)'}}>{j.error}</div>)}
      <div className="grid cols-2">
        <div><label htmlFor="set-label">New set name</label><input id="set-label" value={label} onChange={e => setLabel(e.target.value)} placeholder="Office" /></div>
        <div><label htmlFor="set-desc">Description</label><input id="set-desc" value={desc} onChange={e => setDesc(e.target.value)} placeholder="a small open-plan office…" /></div>
      </div>
      <div className="row"><button className="btn" disabled={!!busy || label.length < 2 || desc.length < 10} onClick={() => run('gen', async () => { await api('/sets/generate', {method: 'POST', body: {label, description: desc}}); setLabel(''); setDesc(''); })}>Generate candidate</button>
        <span className="muted small">A library set (kept for reuse). Uses the OpenAI key (about $0.05–0.20 per image, plus a vision call of about $0.01 for the suggested seats).</span></div>
    </div>);
}

function Credentials({creds, reload}: {creds: any; reload: () => unknown}) {
  const [vals, setVals] = useState<Record<string, string>>({});
  const {busy, error, run} = useAction(reload);
  const save = (k: string, v: string | null) => run(k, async () => { await api('/settings/credentials', {method: 'PUT', body: {values: {[k]: v}}}); setVals(o => ({...o, [k]: ''})); });
  return (
    <div className="card stack">
      <h2>Credentials</h2>
      <p className="muted small">Encrypted on the server and never shown again. Server environment variables are used when nothing is saved here.</p>
      <ErrorBox error={error} />
      {CREDENTIALS.map(([k, label]) => (
        <div key={k}>
          <label htmlFor={`cred-${k}`}>{label} <span className={`badge ${creds[k]?.set ? 'good' : ''}`}>{creds[k]?.set ? `set (${creds[k].source})` : 'not set'}</span></label>
          <div className="row">
            <input id={`cred-${k}`} type="password" autoComplete="off" value={vals[k] || ''} placeholder={creds[k]?.set ? '•••••••• (enter to replace)' : ''} onChange={e => setVals(o => ({...o, [k]: e.target.value}))} />
            <button className="btn" disabled={!!busy || !vals[k]} onClick={() => save(k, vals[k])}>Save</button>
            {creds[k]?.source === 'settings' && <button className="btn" disabled={!!busy} onClick={() => save(k, null)}>Clear</button>}
          </div>
        </div>))}
    </div>);
}

// Codex on the ChatGPT plan: sign the server's Codex CLI in with a device code, without a terminal. The login itself
// stays on the server (never shown); this card only shows the state, the link and the one-time code.
function CodexCard({reload}: {reload: () => unknown}) {
  const {data, reload: again} = useApi<any>('/settings/codex', 3000);
  const {busy, error, run} = useAction(async () => { await again(); await reload(); });
  const [started, setStarted] = useState<any>(null);
  const pending = data?.pending || started;
  useEffect(() => { if (data && !data.pending) setStarted(null); }, [data]);
  const login = data?.login;
  const mins = pending ? Math.max(0, Math.round((pending.expires_at * 1000 - Date.now()) / 60000)) : 0;
  return (
    <div className="card stack" id="codex">
      <h2>Codex (ChatGPT plan)</h2>
      <p className="small" style={{color: 'var(--warn)'}}><b>Not used by the Explainer path.</b> The story box works by copying a prompt into ChatGPT and pasting its answer back; nothing here powers it.</p>
      <p className="muted small">Images and text through your ChatGPT subscription: $0 per call (plan allowance), no API credits.
        Turn on device code login in ChatGPT &gt; Settings &gt; Security first.</p>
      <ErrorBox error={error} />
      <div>{!data ? <span className="muted">Checking…</span> :
        !data.installed ? <span className="badge bad">Codex is not installed on the server</span> :
        login === 'chatgpt' ? <span className="badge good">Signed in with ChatGPT</span> :
        login === 'api-key' ? <span className="badge bad">Signed in with an API key (refused: it would bill the API). Sign out, then sign in with ChatGPT.</span> :
        <span className="badge warn">Not signed in</span>}</div>
      {pending && login !== 'chatgpt' && (
        <div className="stack">
          <div>1. Open <a href={pending.url} target="_blank" rel="noopener noreferrer">{pending.url}</a> and sign in to ChatGPT.</div>
          <div>2. Enter this code: <strong style={{fontSize: '1.4em', letterSpacing: 2}}>{pending.code}</strong> <span className="muted small">(expires in about {mins} min)</span></div>
          <div className="muted small">Only enter this code if you pressed Sign in here. This page updates by itself when you are signed in.</div>
        </div>)}
      {data?.last?.result === 'not signed in' && !pending && login !== 'chatgpt' &&
        <div className="muted small">The last sign-in did not complete (cancelled or the code expired).</div>}
      <div className="row">
        {data?.installed && login !== 'chatgpt' && !pending &&
          <button className="btn" disabled={!!busy} onClick={() => run('login', async () => setStarted(await api('/settings/codex/login', {method: 'POST'})))}>Sign in with ChatGPT</button>}
        {pending && login !== 'chatgpt' &&
          <button className="btn" disabled={!!busy} onClick={() => run('cancel', () => api('/settings/codex/cancel', {method: 'POST'}))}>Cancel</button>}
        {(login === 'chatgpt' || login === 'api-key') &&
          <button className="btn" disabled={!!busy} onClick={() => { if (confirm('Sign the server out of Codex? Codex images and text stop until you sign in again.')) run('logout', () => api('/settings/codex/logout', {method: 'POST'})); }}>Sign out</button>}
      </div>
    </div>);
}

// Settings › Advanced: every page that left the main menu, still at its own address (nothing was removed).
// The stick pipeline (2026-11-25): the studio style prompt every character master starts from, the owner's style
// reference image, and the hosted image and video providers (prices: per image, and per SECOND of video).
function StudioStyleCard({value}: {value: any}) {
  const s = useSection('stick', value);
  const {data: cfg, reload} = useApi<any>('/stick/config');
  const act = useAction(reload);
  const [bal, setBal] = useState<string>('');
  const ref = s.v.style_reference;
  const imgs = cfg?.image_providers || {}, vids = cfg?.video_providers || {};
  const vp = vids[s.v.video_provider];
  // an upload is chosen at once on the server; the form follows so a later Save keeps it
  const upload = (f?: File) => f && act.run('upload', async () => {
    const r: any = await uploadFile('/stick/style-reference/upload', f);
    if (r?.style_reference) s.set('style_reference', {kind: r.style_reference.kind, id: r.style_reference.id});
  });
  const chosen = (cfg?.options || []).find((o: any) => ref && ref.kind === o.kind && ref.id === o.id);
  return (
    <div className="card stack" id="studio-style" style={{gridColumn: '1 / -1'}}>
      <h2>Studio style (stick pipeline) <span className="badge">archived</span></h2>
      <p className="small" style={{color: 'var(--warn)'}}><b>Not used by the Explainer path.</b> Pose sheets are drawn from the standard pose prompt (no props, mitten hands) and the stickman style lock, not from this master prompt.</p>
      <ErrorBox error={s.error || act.error} />
      <div><label htmlFor="stick-style">Studio style: the master prompt every new character master starts from (the character&apos;s own lines are added after it)</label>
        <textarea id="stick-style" style={{minHeight: 220}} value={s.v.style_prompt} onChange={e => s.set('style_prompt', e.target.value)} /></div>
      <div className="grid cols-2">
        <div><label htmlFor="stick-image">Image provider (masters, sheets, shot stills)</label>
          <select id="stick-image" value={s.v.image_provider} onChange={e => s.set('image_provider', e.target.value)}>
            <option value="none">Off</option>
            {Object.entries(imgs).map(([k, p]: [string, any]) => <option key={k} value={k}>{p.label} · {usd(p.usd_per_image)} per image</option>)}</select></div>
        <div><label htmlFor="stick-video">Video provider (animating approved stills)</label>
          <select id="stick-video" value={s.v.video_provider} onChange={e => s.set('video_provider', e.target.value)}>
            <option value="none">Off</option>
            {Object.entries(vids).map(([k, p]: [string, any]) => <option key={k} value={k} disabled={!p.implemented}>{p.label}{p.implemented ? ` · ${usd(p.usd_per_second)} per second of video` : ''}</option>)}</select></div>
        <div><label htmlFor="stick-cands">Master candidates per click</label>
          <input id="stick-cands" type="number" min={1} max={4} value={s.v.master_candidates} onChange={e => s.set('master_candidates', Number(e.target.value))} /></div>
        <div><label htmlFor="stick-secs">Clip length</label>
          <select id="stick-secs" value={s.v.video_seconds} onChange={e => s.set('video_seconds', Number(e.target.value))}>
            {(vp?.durations || [5, 8]).map((d: number) => <option key={d} value={d}>{d} s{vp?.implemented ? ` (${usd(d * vp.usd_per_second)} per clip)` : ''}</option>)}</select></div>
      </div>
      <div className="stack">
        <strong className="small">Style reference image</strong>
        <span className="muted small">Given to the image model as reference 1 when a character master is drawn (for the drawing style only). Choose one of the approved images or upload your style example.</span>
        {chosen ? <img src={chosen.url} alt="Chosen style reference" style={{maxWidth: 160, borderRadius: 6}} /> : <span className="small bad">None chosen yet.</span>}
        <span className="muted small">Pick one below, then Save (an upload is chosen at once).</span>
        <div className="row" style={{gap: 6, flexWrap: 'wrap'}}>
          {(cfg?.options || []).slice(0, 24).map((o: any) => {
            const on = ref && ref.kind === o.kind && ref.id === o.id;
            return <button key={`${o.kind}-${o.id}`} type="button" className={`btn sm ${on ? 'primary' : ''}`} title={o.label} disabled={!!act.busy}
              onClick={() => s.set('style_reference', {kind: o.kind, id: o.id})}>
              <img src={o.url} alt="" style={{width: 36, height: 48, objectFit: 'contain', verticalAlign: 'middle'}} /> {o.label}</button>;
          })}
        </div>
        <label className="btn sm" style={{display: 'inline-block', margin: 0, width: 'fit-content'}}>Upload style example (PNG or JPEG)
          <input type="file" accept="image/png,image/jpeg" hidden onChange={e => upload(e.target.files?.[0])} /></label>
      </div>
      <SaveRow s={s} />
      <div className="row small" style={{gap: 6}}>
        <button className="btn sm" onClick={() => api('/stick/balance').then(r => setBal(`WaveSpeed balance: ${usd(r.usd)}`), e => setBal(e.message))}>Check WaveSpeed balance (free)</button>
        {bal && <span>{bal}</span>}</div>
      <p className="muted small">Paid steps (masters, sheets, stills, clips) show their price on the button and ask before they start; they count against the experimental budget in Motion and are never retried by themselves.</p>
    </div>);
}


// WaveSpeed: the one key the pose sheets use, and the free balance check.
function WaveSpeedCard({set, source, reload}: {set: boolean; source?: string; reload: () => unknown}) {
  const [val, setVal] = useState('');
  const [bal, setBal] = useState('');
  const {busy, error, run} = useAction(reload);
  const save = (v: string | null) => run('ws', async () => { await api('/settings/credentials', {method: 'PUT', body: {values: {wavespeed_api_key: v}}}); setVal(''); });
  return <section className="card stack" id="wavespeed">
    <h2 style={{margin: 0}}>WaveSpeed <span className={`badge ${set ? 'good' : ''}`}>{set ? `key set (${source})` : 'key not set'}</span></h2>
    <p className="muted small" style={{margin: 0}}>Draws the pose sheets (blank-face poses, no props, mitten hands). The key is encrypted on the server and never shown again.</p>
    <ErrorBox error={error} />
    <div className="row"><input type="password" autoComplete="off" aria-label="WaveSpeed API key" value={val} placeholder={set ? '•••••••• (enter to replace)' : 'WaveSpeed API key'} onChange={e => setVal(e.target.value)} />
      <button className="btn" disabled={!!busy || !val} onClick={() => save(val)}>Save</button></div>
    <div className="row small"><button className="btn sm" onClick={() => api('/stick/balance').then(r => setBal(`Balance: ${usd(r.usd)}`), e => setBal(e.message))}>Check balance (free)</button>{bal && <span>{bal}</span>}</div>
  </section>;
}

function MusicCard() {
  const d = useApi<any>('/explainer/music');
  const n = d.data?.tracks?.length;
  return <section className="card stack" id="music">
    <h2 style={{margin: 0}}>Music library</h2>
    <p className="muted small" style={{margin: 0}}>{n == null ? '…' : `${n} track${n === 1 ? '' : 's'}`}. Each track keeps its licence page and the platforms it is allowed on; the studio picks by the story's mood.</p>
    <div className="row"><Link className="btn sm" href="/explainer/library?tab=music">Open the music library</Link></div>
  </section>;
}

function CostsCard() {
  return <section className="card stack" id="costs">
    <h2 style={{margin: 0}}>Costs</h2>
    <p className="small" style={{margin: 0}}>A character's pose sheet is drawn once: <b>$0.71</b> for all 18 poses; one redo or extra pose is <b>$0.04</b>.</p>
    <p className="small" style={{margin: 0}}>Limit per character: <b>$1.50</b>, every redo counted. Nothing is sent until you confirm the price on the button; videos themselves cost $0.</p>
  </section>;
}

function AdvancedCard() {
  return (
    <details className="card advanced" id="advanced">
      <summary><strong>Advanced</strong> <span className="muted small">Overview, Ideas, Scripts, Storyboards, Production, Lab, Video Library, Publishing, Bin</span></summary>
      <div className="advanced-links">
        {ADVANCED.map(([href, label, note]) => <Link key={href} href={href} className="advanced-link"><strong>{label}</strong><span className="muted small">{note}</span></Link>)}
      </div>
    </details>);
}

export default function Settings() {
  const {data, error, reload} = useApi<any>('/settings', 4000);
  const [notice, setNotice] = useState('');
  useEffect(() => {
    const y = new URLSearchParams(window.location.search).get('youtube');
    if (y) setNotice(y === 'connected' ? 'YouTube connected. Run the YouTube test to confirm.' : 'YouTube connection failed or was cancelled. Try again.');
  }, []);
  if (!data) return <ErrorBox error={error} />;
  const caps = data.capabilities || {}, s = data.sections;
  const verified = Object.values(caps).flatMap((c: any) => Object.values(c.providers)).filter((p: any) => p.verified).length;
  return (
    <>
      <h1>Settings</h1>
      <p className="sub">Channels, providers, the WaveSpeed key, the music library and costs. Everything from the older pipelines is under Legacy at the bottom.</p>
      {notice && <div className="card"><span className="badge">{notice}</span></div>}
      <div className="stack">
        <ChannelsPanel />
        <ProvidersPanel />
        <WaveSpeedCard set={!!data.credentials?.wavespeed_api_key?.set} source={data.credentials?.wavespeed_api_key?.source} reload={reload} />
        <MusicCard />
        <CostsCard />
        <details className="card advanced" id="legacy">
          <summary><strong>Legacy</strong> <span className="muted small">Story pipeline, voices, lip sync, GPU, old sets, Codex, YouTube publishing and the other pipelines. Hidden, nothing deleted.</span></summary>
          <p className="muted small">Providers by production capability. A provider counts as verified only after a real job on the worker succeeds ({verified} verified). None of this is used by the Explainer path.</p>
          <AdvancedCard />
      <div className="grid cols-2">
        <Credentials creds={data.credentials || {}} reload={reload} />
        <CodexCard reload={reload} />
        {CAP_ORDER.filter(id => caps[id]).map(id => <CapabilityCard key={id} id={id} cap={caps[id]} sections={s} data={data} reload={reload} />)}
        <StudioStyleCard value={s.stick} />
        <Section name="chat" title="Chat" value={s.chat}>{(v, set) => (
          <div className="grid cols-2">
            <div><label htmlFor="chat-provider">Answered by</label>
              <select id="chat-provider" value={v.provider} onChange={e => set('provider', e.target.value)}>
                <option value="auto">Automatic: Anthropic if its key is saved, else OpenAI</option>
                <option value="anthropic">Anthropic (Claude Opus 5.5)</option><option value="openai">OpenAI (GPT-4.1 mini)</option></select></div>
            <div><label htmlFor="chat-max">Longest answer (tokens; caps what one message can cost)</label>
              <input id="chat-max" type="number" min={256} max={16000} step={256} value={v.max_tokens} onChange={e => set('max_tokens', Number(e.target.value))} /></div>
          </div>)}</Section>
        <Section name="guide" title="Guided generation" value={s.guide}>{(v, set) => (
          <div className="stack">
            <p className="muted small">Prompt writing uses OpenAI; the acting analysis uses Gemini. Prices are per million tokens and set the cost shown before each run: check them on the providers&apos; pricing pages.</p>
            <div className="grid cols-2">
              <div><label htmlFor="gd-pmodel">Prompt writer model (OpenAI)</label>
                <input id="gd-pmodel" value={v.prompt_model} onChange={e => set('prompt_model', e.target.value)} /></div>
              <div><label htmlFor="gd-pmax">Longest prompt answer (tokens)</label>
                <input id="gd-pmax" type="number" min={256} max={32000} step={256} value={v.prompt_max_tokens} onChange={e => set('prompt_max_tokens', Number(e.target.value))} /></div>
              <div><label htmlFor="gd-pin">Prompt writer: input price ($ per million tokens)</label>
                <input id="gd-pin" type="number" min={0} step={0.01} value={v.prompt_usd_in} onChange={e => set('prompt_usd_in', Number(e.target.value))} /></div>
              <div><label htmlFor="gd-pout">Prompt writer: output price ($ per million tokens)</label>
                <input id="gd-pout" type="number" min={0} step={0.01} value={v.prompt_usd_out} onChange={e => set('prompt_usd_out', Number(e.target.value))} /></div>
              <div><label htmlFor="gd-amodel">Acting analysis model (Gemini, paid tier)</label>
                <input id="gd-amodel" value={v.acting_model} onChange={e => set('acting_model', e.target.value)} /></div>
              <div><label htmlFor="gd-afree">Free-tier models, used only when ticked for a run (comma separated)</label>
                <input id="gd-afree" value={(v.acting_free_models || []).join(', ')} onChange={e => set('acting_free_models', e.target.value.split(',').map((x: string) => x.trim()).filter(Boolean))} /></div>
              <div><label htmlFor="gd-ain">Acting analysis: input price ($ per million tokens)</label>
                <input id="gd-ain" type="number" min={0} step={0.01} value={v.acting_usd_in} onChange={e => set('acting_usd_in', Number(e.target.value))} /></div>
              <div><label htmlFor="gd-aout">Acting analysis: output price ($ per million tokens)</label>
                <input id="gd-aout" type="number" min={0} step={0.01} value={v.acting_usd_out} onChange={e => set('acting_usd_out', Number(e.target.value))} /></div>
            </div>
          </div>)}</Section>
        <Section name="shot_chat" title="Chat under each shot" value={s.shot_chat}>{(v, set) => (
          <div className="stack">
            <p className="muted small">The chat box under each master, still, clip, acting note and prompt. Each message shows its cost before it is sent; changes it proposes run only when you click Apply.</p>
            <div className="grid cols-2">
              <div><label htmlFor="sc-provider">Assistant for shot chat</label>
                <select id="sc-provider" value={v.provider} onChange={e => set('provider', e.target.value)}>
                  <option value="openai">OpenAI (the model below)</option>
                  <option value="anthropic">Anthropic (Claude Opus 5.5, as in the studio chat)</option></select></div>
              <div><label htmlFor="sc-max">Longest answer (tokens; caps what one message can cost)</label>
                <input id="sc-max" type="number" min={256} max={16000} step={256} value={v.max_tokens} onChange={e => set('max_tokens', Number(e.target.value))} /></div>
              {v.provider === 'openai' && <>
                <div><label htmlFor="sc-model">OpenAI model</label>
                  <input id="sc-model" value={v.model} onChange={e => set('model', e.target.value)} /></div>
                <div><label htmlFor="sc-in">Input price ($ per million tokens)</label>
                  <input id="sc-in" type="number" min={0} step={0.01} value={v.usd_in} onChange={e => set('usd_in', Number(e.target.value))} /></div>
                <div><label htmlFor="sc-out">Output price ($ per million tokens)</label>
                  <input id="sc-out" type="number" min={0} step={0.01} value={v.usd_out} onChange={e => set('usd_out', Number(e.target.value))} /></div>
              </>}
            </div>
          </div>)}</Section>
        <Section name="quality" title="Quality check and autopilot" value={s.quality}>{(v, set) => (
          <div className="stack">
            <p className="muted small">Gemini watches each finished clip and lists problems (changed characters, a nose or teeth, camera moves, a mouth moving while silent). Each check shows its cost first. The autopilot may redo a shot by itself, within your budget, only for problems the check is sure about.</p>
            <label className="row small" style={{fontWeight: 400, color: 'inherit'}}>
              <input type="checkbox" style={{width: 'auto'}} checked={!!v.qa_paid_tier} onChange={e => set('qa_paid_tier', e.target.checked)} />
              My Gemini key is on a paid tier (the check then uses the model below).</label>
            <label className="row small" style={{fontWeight: 400, color: 'inherit'}}>
              <input type="checkbox" style={{width: 'auto'}} checked={!!v.qa_use_free_tier} onChange={e => set('qa_use_free_tier', e.target.checked)} />
              Otherwise use the free tier. The free tier may let Google use the clips to train its models.</label>
            <div className="grid cols-2">
              <div><label htmlFor="qa-model">Check model (paid tier)</label>
                <input id="qa-model" value={v.qa_model} onChange={e => set('qa_model', e.target.value)} /></div>
              <div><label htmlFor="qa-free">Check model (free tier)</label>
                <input id="qa-free" value={v.qa_free_model} onChange={e => set('qa_free_model', e.target.value)} /></div>
              <div><label htmlFor="qa-in">Input price ($ per million tokens)</label>
                <input id="qa-in" type="number" min={0} step={0.01} value={v.qa_usd_in} onChange={e => set('qa_usd_in', Number(e.target.value))} /></div>
              <div><label htmlFor="qa-out">Output price ($ per million tokens)</label>
                <input id="qa-out" type="number" min={0} step={0.01} value={v.qa_usd_out} onChange={e => set('qa_usd_out', Number(e.target.value))} /></div>
              <div><label htmlFor="qa-mb">Send the whole clip when it is at most (MB)</label>
                <input id="qa-mb" type="number" min={0} max={14} step={1} value={v.qa_inline_mb} onChange={e => set('qa_inline_mb', Number(e.target.value))} /></div>
              <div><label htmlFor="qa-redo">Automatic redos per shot (autopilot)</label>
                <input id="qa-redo" type="number" min={0} max={3} step={1} value={v.max_redos_per_shot} onChange={e => set('max_redos_per_shot', Number(e.target.value))} /></div>
            </div>
          </div>)}</Section>
        <SetsCard />
        <Section name="comfyui" title="ComfyUI server (GPU)" value={s.comfyui}>{(v, set) => (
          <div><label htmlFor="comfyui-url">ComfyUI server URL</label><input id="comfyui-url" value={v.url} onChange={e => set('url', e.target.value)} placeholder="https://…" /></div>)}</Section>
        <GpuCard value={s.gpu} />
        <Section name="production" title="Production" value={s.production}>{(v, set) => (
          <div className="grid cols-2">
            <div><label htmlFor="prod-set">Default set</label><select id="prod-set" value={v.environment} onChange={e => set('environment', e.target.value)}>{data.environments.map((x: string) => <option key={x}>{x}</option>)}</select></div>
            <div><label htmlFor="prod-max">Maximum length (seconds)</label><input id="prod-max" type="number" min={10} max={180} value={v.max_seconds} onChange={e => set('max_seconds', Number(e.target.value))} /></div>
            <div><label htmlFor="prod-dialogue">Dialogue on screen (new episodes)</label>
              <select id="prod-dialogue" value={v.dialogue_display || 'none'} onChange={e => set('dialogue_display', e.target.value)}>
                <option value="none">None (the audio carries the dialogue)</option><option value="captions">Captions</option><option value="bubbles">Speech bubbles</option></select></div>
          </div>)}</Section>
        <Section name="creative" title="House comedy style (given to the AI writer)" value={s.creative}>{(v, set) => (<>
          <textarea style={{minHeight: 160}} value={v.house_style} onChange={e => set('house_style', e.target.value)} />
          <div style={{marginTop: 12}}><label htmlFor="style-version">Art style for new character and set images</label>
            <select id="style-version" value={v.style_version || 'v1'} onChange={e => set('style_version', e.target.value)}>
              <option value="v1">v1: original style (rollback)</option>
              <option value="v2">v2: adult minimal stick-figure style, cinematic sets</option></select>
            <p className="muted small">Applies to new pose sheets, restyles and set candidates. Approved art is never changed by switching.</p></div>
          <div style={{marginTop: 12}}><label className="row small" style={{gap: 6}}>
            <input type="checkbox" checked={!!v.auto_approve_face_expressions} onChange={e => set('auto_approve_face_expressions', e.target.checked)} />
            Approve face expressions automatically</label>
            <p className="muted small">Face expressions are drawn by code on a character&apos;s approved neutral (only the brows, eyelids and mouth change), so the character cannot drift. On: they are approved as they are made. The neutral drawing itself always needs your approval.</p></div>
        </>)}</Section>
      </div>
        </details>
      </div>
    </>);
}
