'use client';
// A story's branding: which kit it uses, what changed since, and this story's own changes. Applying a kit takes a copy of it;
// nothing done here changes the kit.
import Link from 'next/link';
import {useState} from 'react';
import {api} from '@/lib/api';
import {diff, forShape, type Shape} from '@/lib/branding';
import {useAction, useData} from '@/lib/hooks';
import {Problem} from '@/components/ui';
import BrandPreview, {type Moment} from '@/components/BrandPreview';
import KitForm from '@/components/KitForm';

export default function StoryBranding({s, reload}: {s: any; reload: () => void}) {
  const kits = useData<any>('/branding/kits');
  const view = s.branding;                                 // the server's reading of this story's branding
  const [pick, setPick] = useState<string>('');            // a kit being looked at, not yet applied
  const [moment, setMoment] = useState<Moment>('video');
  const [draft, setDraft] = useState<any>(null);           // the effective settings being edited as this story's own
  const action = useAction(async () => { setPick(''); setDraft(null); await reload(); });
  const list: any[] = kits.data?.kits ?? [];
  const shape = (s.aspect || '9:16') as Shape;
  const chosen = list.find(k => String(k.id) === pick);
  const suggested = view.suggested_kit_id && !view.kit ? list.find(k => k.id === view.suggested_kit_id) : null;
  const locked = ['rendering'].includes(s.status);
  return (
    <details className="card mb-5">
      <summary className="min-h-11 cursor-pointer py-2 font-semibold md:min-h-8 md:py-0.5">
        Branding{view.kit ? ` · ${view.kit.name}` : ' · none'}
      </summary>
      <div className="mt-3 space-y-4">
        <Problem error={action.error || kits.error} />
        {view.kit ? (
          <p className="text-sm">
            Using <span className="font-semibold">{view.kit.name}</span> (version {view.kit.version}).
            {view.kit.archived && ' This kit was deleted; the video keeps its branding.'}
            {view.kit.newer && !view.kit.archived && ' The kit has changed since it was applied: apply it again to take the changes.'}
            {Object.keys(view.overrides).length > 0 && ' This video has its own changes.'}
          </p>
        ) : <p className="text-sm text-muted">No branding kit. The video uses the studio’s ordinary look.</p>}
        {suggested && <p className="text-sm">This channel’s default kit is <span className="font-semibold">{suggested.name}</span>. <button className="link" onClick={() => setPick(String(suggested.id))}>Look at it</button></p>}
        <div className="flex flex-wrap items-end gap-3">
          <label><span className="label">Kit</span>
            <select className="input w-64" value={pick || String(view.kit?.id ?? '')} onChange={e => setPick(e.target.value)}>
              <option value="">No kit</option>{list.map(k => <option key={k.id} value={k.id}>{k.name}</option>)}</select></label>
          <button className="btn btn-primary" disabled={!!action.busy || locked || (pick || String(view.kit?.id ?? '')) === String(view.kit?.id ?? '') && !view.kit?.newer}
            onClick={() => action.run('apply', () => api(`/branding/stories/${s.id}`, {method: 'PUT', body: {kit_id: (pick || String(view.kit?.id ?? '')) ? Number(pick || view.kit.id) : null}}))}>
            {view.kit && (pick || String(view.kit.id)) === String(view.kit.id) ? 'Apply the latest version' : 'Apply'}</button>
          <Link className="link text-sm" href="/branding">Manage kits</Link>
        </div>
        {(chosen || view.kit) && <div className="max-w-md">
          <BrandPreview config={chosen ? chosen.config : view.effective} shape={shape} setShape={() => {}} moment={moment} setMoment={setMoment}
            shown={chosen ? forShape(chosen.config, shape) : view.resolved} />
          <p className="mt-1 text-center text-xs text-muted">{chosen ? `Preview of ${chosen.name}. Nothing changes until you apply it.` : 'Preview of this video’s branding.'}</p>
        </div>}
        {view.kit && !chosen && (
          <div>
            {!draft ? <button className="btn" onClick={() => setDraft(view.effective)}>Change branding for this video only</button> : (
              <div className="space-y-3">
                <p className="text-sm">These changes belong to this video. The kit “{view.kit.name}” is not changed.</p>
                <KitForm config={draft} onChange={setDraft} shape={shape} fonts={kits.data?.fonts ?? {}} images={false} />
                <div className="flex flex-wrap gap-2">
                  <button className="btn btn-primary" disabled={!!action.busy}
                    onClick={() => action.run('over', () => api(`/branding/stories/${s.id}/overrides`, {method: 'PUT', body: {overrides: diff(view.snapshot, draft)}}))}>Save for this video</button>
                  <button className="btn" onClick={() => setDraft(null)}>Cancel</button>
                </div>
              </div>)}
            {Object.keys(view.overrides).length > 0 && !draft && <button className="btn ml-2" disabled={!!action.busy}
              onClick={() => action.run('clear', () => api(`/branding/stories/${s.id}/overrides`, {method: 'PUT', body: {overrides: {}}}))}>Go back to the kit’s settings</button>}
          </div>)}
      </div>
    </details>
  );
}
