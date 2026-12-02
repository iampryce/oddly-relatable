'use client';
// The cast step of the pose-sheet renderer (owner 2026-12-01): make a character's pose sheet ONCE (character name, pose count and the
// price on the button, a confirm first), review it on one sheet with the anchors the kit found (toggle), redo single poses (each with its
// price, counted inside the cap) and approve it. The approved sheet is reused for every later video with this character.
import {useEffect, useState} from 'react';
import {api, ApiError} from '@/lib/api';
import {Anchor, SheetView, overlayShapes, poseLabel, redoConfirmText, redoLabel, running, sheetButton, sheetConfirmText, sheetErrorText, sheetStatus} from '@/lib/posesheet';

function Overlay({a}: {a: Anchor | undefined}) {
  const size = a?.size || [848, 1264];
  const shapes = overlayShapes(a);
  if (!shapes.length) return null;
  return <svg viewBox={`0 0 ${size[0]} ${size[1]}`} style={{position: 'absolute', inset: 0, width: '100%', height: '100%', pointerEvents: 'none'}} aria-hidden>
    {shapes.map((s, i) => s.kind === 'circle' ? <circle key={i} cx={s.x} cy={s.y} r={s.r} fill="none" stroke="#19b5d6" strokeWidth={6} />
      : s.kind === 'line' ? <line key={i} x1={s.x} y1={s.y} x2={s.x + (s.w || 0)} y2={s.y} stroke="#e6a817" strokeWidth={8} />
      : s.kind === 'rect' ? <rect key={i} x={s.x} y={s.y} width={s.w} height={s.h} fill="none" stroke="#999" strokeWidth={3} strokeDasharray="14 10" />
      : <circle key={i} cx={s.x} cy={s.y} r={s.r} fill="#e5484d" stroke="#fff" strokeWidth={4} />)}
  </svg>;
}

export function PoseSheetPanel({savedId, onApproved}: {savedId: number; onApproved?: () => void}) {
  const [v, setV] = useState<SheetView | null>(null);
  const [confirming, setConfirming] = useState<string | null>(null);      // 'make' or a pose name
  const [anchors, setAnchors] = useState(false);
  const [raw, setRaw] = useState(false);
  const [err, setErr] = useState('');
  const base = `/explainer/characters/saved/${savedId}/posesheet`;
  const load = () => api(base).then(setV).catch(e => setErr(e.message));
  useEffect(() => { load(); }, [savedId]); // eslint-disable-line react-hooks/exhaustive-deps
  const approvedNow = !!v?.approved;
  useEffect(() => { if (approvedNow) onApproved?.(); }, [approvedNow]); // eslint-disable-line react-hooks/exhaustive-deps
  const busy = !!v && running(v);
  useEffect(() => {
    if (!busy) return;
    const t = setInterval(load, 3000);
    return () => clearInterval(t);
  }, [busy, savedId]); // eslint-disable-line react-hooks/exhaustive-deps
  if (!v) return err ? <div className="small" style={{color: 'var(--bad)'}}>{err}</div> : null;
  const btn = sheetButton(v);
  const act = async (path: string, body?: any) => {
    setErr(''); setConfirming(null);
    try { setV(await api(`${base}${path}`, body ? {body} : {method: 'POST'})); }
    catch (e) { setErr(sheetErrorText(e instanceof ApiError ? e.message : 'Could not do that')); }
  };
  const failed = v.job?.status === 'failed' ? sheetErrorText(v.job.error || 'The last try failed.') : '';
  const show = v.ready || v.have.length > 0;
  return <div className="card stack" style={{marginTop: 8}}>
    <div className="spread"><div><b>Pose sheet</b> <span className="small muted">{sheetStatus(v)}</span></div>
      {confirming === null ? (v.ready ? (!v.approved ? <button className="btn sm primary" onClick={() => act('/approve')}>{btn.label}</button> : null)
        : <button className="btn sm primary" disabled={btn.disabled} title={btn.why} onClick={() => setConfirming('make')}>{btn.label}</button>) : null}</div>
    {btn.why && btn.disabled && !busy && !v.ready ? <div className="small muted">{btn.why}</div> : null}
    {confirming === 'make' ? <div className="alert small stack"><span>{sheetConfirmText(v)}</span>
      <span className="row"><button className="btn sm primary" onClick={() => act('', {confirm_usd: v.price_usd})}>Yes, draw them · ${v.price_usd.toFixed(2)}</button>
        <button className="btn sm" onClick={() => setConfirming(null)}>Cancel</button></span></div> : null}
    {show ? <>
      <div className="row small" style={{gap: 16, flexWrap: 'wrap'}}>
        <label className="check"><input type="checkbox" checked={anchors} onChange={e => setAnchors(e.target.checked)} />Show the anchors</label>
        <label className="check"><input type="checkbox" checked={raw} onChange={e => setRaw(e.target.checked)} />Show raw cut-out</label>
      </div>
      <div className="small muted">{raw ? 'The plain cut-outs the kit starts from (blank heads).' : 'Each pose as the video will draw it: the v3 face (calm), the bun and the head angle for that pose.'}</div>
      <div style={{display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(92px, 1fr))', gap: 8}}>
        {v.poses.filter(p => v.images[p]).map(p => <figure key={p} style={{margin: 0, textAlign: 'center'}}>
          <div style={{position: 'relative', background: '#f2f2f2', borderRadius: 6, aspectRatio: '2 / 3'}}>
            <img src={raw ? `${v.images[p]}?raw=1` : v.images[p]} alt={`${poseLabel(p)} pose`} style={{width: '100%', height: '100%', objectFit: 'contain', display: 'block'}} />
            {anchors ? <Overlay a={v.anchors[p]} /> : null}
          </div>
          <figcaption className="small muted">{poseLabel(p)}{(v.attempts[p] || 0) > 1 ? ` · try ${v.attempts[p]}` : ''}</figcaption>
          {v.ready && !busy ? <button className="btn sm" onClick={() => setConfirming(p)}>{redoLabel(v, p)}</button> : null}
        </figure>)}
      </div></> : null}
    {confirming && confirming !== 'make' ? <div className="bsheet-backdrop" onClick={() => setConfirming(null)}>
      <div className="bsheet stack" role="dialog" aria-label={`Redo the ${poseLabel(confirming)} pose`} onClick={e => e.stopPropagation()}>
        <b>Redo the {poseLabel(confirming)} pose?</b>
        {v.images[confirming] ? <img src={v.images[confirming]} alt="" style={{height: 120, objectFit: 'contain', alignSelf: 'center'}} /> : null}
        <span className="small">{redoConfirmText(v, confirming)}</span>
        <span className="row"><button className="btn primary" onClick={() => act('/redo', {confirm_usd: v.redo_usd[confirming], pose: confirming})}>Yes, redo · ${(v.redo_usd[confirming] || 0).toFixed(2)}</button>
          <button className="btn" onClick={() => setConfirming(null)}>Cancel</button></span>
      </div></div> : null}
    {failed ? <div className="alert bad small">{failed}</div> : null}
    {err ? <div className="alert bad small">{err}</div> : null}
    <details><summary className="small muted">Details</summary>
      <div className="small muted">Made with {v.model}: {v.pose_count} blank-face poses, no props, mitten hands. Spent ${v.spent_usd.toFixed(2)} of the ${v.cap_usd.toFixed(2)} limit
        for this character (every redo counts). Identity detail drawn by the kit: {v.identity === 'bun' ? 'hair bun' : 'as drawn in the poses'}.</div></details>
  </div>;
}
