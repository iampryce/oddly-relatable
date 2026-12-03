'use client';
// Publishing packs: bring in a finished video, then fill in and approve each platform. Nothing is posted from here.
import Link from 'next/link';
import {useRouter} from 'next/navigation';
import {useRef} from 'react';
import {uploadFile} from '@/lib/api';
import {useAction, useApi} from '@/lib/hooks';
import {Empty, ErrorBox} from '@/components/ui';

export default function PackList() {
  const router = useRouter();
  const pick = useRef<HTMLInputElement>(null);
  const list = useApi<{packs: any[]}>('/publish-packs');
  const {busy, error, run} = useAction();
  const add = (file: File) => run('add', async () => { const p = await uploadFile('/publish-packs/import', file, {name: file.name}); router.push(`/packs/${p.id}`); });
  const rows = list.data?.packs;
  return (
    <div className="stack" style={{maxWidth: 760, margin: '0 auto'}}>
      <h1>Publishing pack</h1>
      <p className="sub">The text, cover picture and checklist for each platform. You upload them yourself: nothing is posted from here.</p>
      <div className="row"><button className="btn primary" disabled={!!busy} onClick={() => pick.current?.click()}>{busy ? 'Uploading…' : 'Add a finished video'}</button>
        <span className="small muted">Free. MP4 or MOV, up to 250 MB.</span></div>
      <input ref={pick} type="file" accept="video/*" hidden onChange={e => { const f = e.target.files?.[0]; if (f) add(f); e.target.value = ''; }} />
      <ErrorBox error={error || list.error} />
      {!rows && !list.error ? <p className="muted">Loading…</p> : null}
      {rows && !rows.length ? <Empty>No videos yet. Add a finished video above.</Empty> : null}
      {rows && rows.length ? <div className="card home-list">{rows.map(p => (
        <div className="home-row" key={p.id}>
          <div className="home-row-text"><div className="home-row-title">{p.name}</div>
            <div className="home-row-meta"><span className="muted">{p.cuts.join(' and ')}</span> · <span className={`ep-status ${p.approved ? 'good' : 'warn'}`}>{p.approved} of {p.platforms} platforms approved</span></div></div>
          <Link className="btn primary sm" href={`/packs/${p.id}`}>Continue</Link>
        </div>))}</div> : null}
    </div>
  );
}
