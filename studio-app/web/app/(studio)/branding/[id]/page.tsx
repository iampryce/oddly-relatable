'use client';
// The branding kit editor. The preview is drawn by the video engine; nothing is saved until Save.
import Link from 'next/link';
import {useParams, useRouter} from 'next/navigation';
import {useEffect, useRef, useState} from 'react';
import {api} from '@/lib/api';
import {forShape, setIn, target, type Shape} from '@/lib/branding';
import {useAction} from '@/lib/hooks';
import {Header, Problem} from '@/components/ui';
import BrandPreview, {type Moment} from '@/components/BrandPreview';
import KitForm from '@/components/KitForm';

export default function KitEditor() {
  const {id} = useParams<{id: string}>();
  const router = useRouter();
  const fresh = id === 'new';
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [config, setConfig] = useState<any>(null);
  const [version, setVersion] = useState<number | undefined>();
  const [fonts, setFonts] = useState<Record<string, string>>({});
  const [edit, setEdit] = useState<Shape | 'all'>('all');
  const [view, setView] = useState<Shape>('9:16');
  const [moment, setMoment] = useState<Moment>('video');
  const [dirty, setDirty] = useState(false);
  const [problem, setProblem] = useState('');
  const action = useAction();
  useEffect(() => { api('/branding/kits').then(d => setFonts(d.fonts)).catch(e => setProblem(e.message)); }, []);
  useEffect(() => {
    (fresh ? api('/branding/defaults').then(d => ({name: '', description: '', config: d.config, version: undefined})) : api(`/branding/kits/${id}`))
      .then((k: any) => { setName(k.name); setDescription(k.description); setConfig(k.config); setVersion(k.version); }).catch(e => setProblem(e.message));
  }, [id, fresh]);
  useEffect(() => {
    if (!dirty) return;
    const warn = (e: BeforeUnloadEvent) => { e.preventDefault(); };
    window.addEventListener('beforeunload', warn);
    return () => window.removeEventListener('beforeunload', warn);
  }, [dirty]);
  const change = (c: any) => { setConfig(c); setDirty(true); };
  const shape = (s: Shape | 'all') => { setEdit(s); if (s !== 'all') setView(s); };
  if (!config) return <><Header title="Branding kit" /><Problem error={problem} /></>;
  const shown = forShape(config, view);
  const move = (path: string[], v: number) => change(setIn(config, target(edit === 'all' ? 'all' : edit, path), v));
  const save = () => action.run('save', async () => {
    const body = {name, description, config, version};
    const k = fresh ? await api('/branding/kits', {body}) : await api(`/branding/kits/${id}`, {method: 'PATCH', body});
    setDirty(false); setVersion(k.version); setConfig(k.config);
    if (fresh) router.replace(`/branding/${k.id}`);
  });
  return (
    <>
      <Header title={fresh ? 'New branding kit' : name || 'Branding kit'} sub={dirty ? 'Unsaved changes' : fresh ? '' : `Version ${version}`}>
        <Link className="btn" href="/branding">Back to kits</Link>
        <button className="btn btn-primary" disabled={!name.trim() || !!action.busy || (!dirty && !fresh)} onClick={save}>{action.busy ? 'Saving…' : 'Save kit'}</button>
      </Header>
      <Problem error={problem || action.error} />
      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_380px]">
        <div className="space-y-4">
          <section className="card grid gap-3 sm:grid-cols-2">
            <label><span className="label">Kit name</span><input className="input" maxLength={80} value={name} onChange={e => { setName(e.target.value); setDirty(true); }} /></label>
            <label><span className="label">Description</span><input className="input" maxLength={400} value={description} onChange={e => { setDescription(e.target.value); setDirty(true); }} /></label>
          </section>
          <section className="card">
            <h2 className="h2 mb-1">Which shape are you editing? <span className="text-sm font-normal text-muted">(6. Format settings)</span></h2>
            <p className="mb-2 text-sm text-muted">Choose which shape you are editing. Changes made for one shape stay in that shape; a layout that suits vertical video need not suit landscape. Logo, colours and font are shared.</p>
            <div className="flex flex-wrap gap-2" role="tablist" aria-label="Edit settings for">
              {([['all', 'All shapes'], ['9:16', 'Vertical 9:16'], ['16:9', 'Landscape 16:9'], ['1:1', 'Square 1:1']] as [Shape | 'all', string][]).map(([s, l]) =>
                <button key={s} role="tab" aria-selected={edit === s} className={`btn ${edit === s ? 'btn-primary' : ''}`} onClick={() => shape(s)}>{l}</button>)}
              {edit !== 'all' && <button className="btn" onClick={() => change(setIn(config, ['formats', edit], {}))}>Use the shared settings for {edit}</button>}
            </div>
          </section>
          <KitForm config={config} onChange={change} shape={edit} fonts={fonts} error={setProblem} />
        </div>
        <aside className="lg:sticky lg:top-6 lg:self-start">
          <div className="card"><h2 className="h2 mb-3">7. Preview and save</h2>
            <BrandPreview config={config} shape={view} setShape={s => { setView(s); if (edit !== 'all') setEdit(s); }} moment={moment} setMoment={setMoment} shown={shown} move={move} />
            <button className="btn btn-primary mt-4 w-full" disabled={!name.trim() || !!action.busy || (!dirty && !fresh)} onClick={save}>{action.busy ? 'Saving…' : 'Save kit'}</button>
          </div>
        </aside>
      </div>
    </>
  );
}
