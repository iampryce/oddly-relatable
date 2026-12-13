'use client';
// M10a "Build full video · Free" and the M4d voice track, on the Shot list page. One main button whose words say what is
// missing (the server's words, the same as its refusal); one plain status per build; Open and Download for each file.
// The build runs in the worker with ffmpeg on this computer: free, no network.
import {useEffect, useState} from 'react';
import {api, uploadFile} from '@/lib/api';
import {useAction, useApi} from '@/lib/hooks';
import {ErrorBox} from '@/components/ui';
import {Assembly, buildButton, buildStatus, pieceText} from '@/lib/assemble';
import {voiceTrackText} from '@/lib/frames';

export function BuildFullVideo({projectId}: {projectId: number}) {
  const [poll, setPoll] = useState(0);
  const a = useApi<Assembly>(`/from-video/projects/${projectId}/assembly`, poll);     // every 3 s while a build runs
  const running = !!a.data?.running;
  useEffect(() => setPoll(running ? 3000 : 0), [running]);
  const act = useAction(a.reload);
  const [withTrack, setWithTrack] = useState(true);
  const pick = (f: File) => act.run('track', async () => { await uploadFile(`/from-video/projects/${projectId}/voice-track`, f, {name: f.name}); });
  if (!a.data) return <ErrorBox error={a.error} />;
  const d = a.data, b = buildButton(d, act.busy === 'build'), track = d.voice.track;
  const build = () => act.run('build', async () => { a.setData(await api<Assembly>(`/from-video/projects/${projectId}/assemble`, {body: {voice_track: !!track && withTrack}})); });
  return <section className="card stack" aria-label="Build full video">
    <h2 style={{margin: 0}}>4 · Build full video</h2>
    <ErrorBox error={act.error} />
    <div className="row"><button className={`btn${b.enabled ? ' primary' : ''}`} disabled={!b.enabled || !!act.busy} onClick={build}>{b.label}</button>
      {running ? <button className="btn sm" onClick={() => a.reload()}>Check again</button> : null}</div>
    {d.lines.length ? <ul className="small" style={{margin: 0, paddingLeft: 18}}>{d.lines.map(l => <li key={l}>{l}</li>)}</ul> : null}
    <p className="small muted" style={{margin: 0}}>{d.note}{d.seconds ? ` It will run ${d.seconds.toFixed(1)} s.` : ''}</p>
    <div className="stack small" aria-label="Voice track">
      <b>Voice track <span className="badge">optional</span></b>
      <div className="muted">{d.voice.label}.</div>
      <div>{voiceTrackText(d.voice)}</div>
      {track ? <audio src={track.url} controls preload="metadata" style={{width: '100%'}} aria-label="Voice track" /> : null}
      <div className="row">
        <label className="btn sm">{act.busy === 'track' ? 'Adding…' : track ? 'Replace the voice track' : 'Add a voice track'}
          <input type="file" accept="audio/mpeg,audio/wav,audio/mp4,audio/x-m4a,audio/ogg,audio/flac" hidden
            onChange={e => { const f = e.target.files?.[0]; if (f) pick(f); e.target.value = ''; }} /></label>
        {track ? <label className="row" style={{gap: 6}}><input type="checkbox" checked={withTrack} onChange={e => setWithTrack(e.target.checked)} />
          Lay it over the video (it replaces the clips&apos; own sound)</label> : null}
      </div>
    </div>
    {d.builds.length ? <div className="stack" aria-label="Builds"><b className="small">Builds (newest first; each one is a new file, none is overwritten)</b>
      {d.builds.map(x => { const st = buildStatus(x); return <details key={x.id} className="small" open={x === d.builds[0]}>
        <summary><b>Build {x.number}</b> · <span className={`ep-status ${st.tone}`}>{st.text}</span></summary>
        <div className="stack" style={{marginTop: 6}}>
          {x.file ? <div className="row"><a className="btn sm" href={x.file.url} target="_blank" rel="noreferrer">Open</a>
            <a className="btn sm" href={x.file.url} download={x.file.name}>Download</a>
            <span className="muted mono" style={{overflowWrap: 'anywhere', minWidth: 0}}>sha256 {x.sha256}</span></div> : null}
          {x.pieces.map(pc => <div key={pc.shot} className="muted" style={{overflowWrap: 'anywhere'}}>{pieceText(pc)}</div>)}
          {x.audio ? <div className="muted" style={{overflowWrap: 'anywhere'}}>Voice track: {x.audio.name}, sha256 {x.audio.sha256.slice(0, 12)}…</div> : null}
        </div>
      </details>; })}</div> : null}
  </section>;
}
