'use client';
import {useState} from 'react';
import {api} from '@/lib/api';
import {useAction, useData} from '@/lib/hooks';
import {Badge, Problem} from '@/components/ui';

type Step = {name: string; ok: boolean; detail: string; needed: boolean};

/** Settings -> Storage. The access keys go to the encrypted secrets store and are never shown again. */
export default function StorageSettings() {
  const {data, error, reload} = useData<any>('/storage');
  const [form, setForm] = useState<Record<string, any>>({});
  const [keys, setKeys] = useState({id: '', secret: ''});
  const [result, setResult] = useState<{ok: boolean; steps: Step[]} | null>(null);
  const action = useAction(reload);
  if (!data) return <div className="card mb-4"><h2 className="h2">Storage</h2><Problem error={error} /></div>;
  const v = {...data, ...form};
  const set = (k: string, val: any) => { setForm({...form, [k]: val}); setResult(null); };
  const typedKeys = !!(keys.id && keys.secret);
  const fields = {bucket: v.bucket, endpoint: v.endpoint, region: v.region, prefix: v.prefix, path_style: v.path_style};

  const saveKeys = async () => {
    await api('/secrets', {method: 'PUT', body: {aws_access_key_id: keys.id, aws_secret_access_key: keys.secret}});
    setKeys({id: '', secret: ''});
  };
  return (
    <div className="card mb-4 space-y-3">
      <div className="flex items-center gap-3"><h2 className="h2">Storage</h2>
        <Badge value={data.kind === 's3' ? 'done' : 'awaiting'} label={data.kind === 's3' ? 'files go to the bucket' : 'files stay on this server'} /></div>
      <p className="sub">Where new files are kept. Switching never moves or deletes files that already exist; copy them with the move command in the deployment guide.</p>
      <label className="block"><span className="label">Endpoint</span>
        <input className="input" placeholder="https://eu2.contabostorage.com" value={v.endpoint} onChange={e => set('endpoint', e.target.value)} />
        <span className="text-xs text-muted">Copy it from your storage provider&apos;s dashboard. Leave empty for Amazon S3. If it ends with the bucket name, the bucket is picked out for you.</span></label>
      <label className="block"><span className="label">Bucket</span>
        <input className="input" value={v.bucket} onChange={e => set('bucket', e.target.value)} /></label>
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="block"><span className="label">Folder inside the bucket</span><input className="input" value={v.prefix} onChange={e => set('prefix', e.target.value)} /></label>
        <label className="block"><span className="label">Region (only if your provider asks)</span><input className="input" value={v.region} onChange={e => set('region', e.target.value)} /></label>
      </div>
      <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={!!v.path_style} onChange={e => set('path_style', e.target.checked)} /> Put the bucket in the address path (right for Contabo and most non-Amazon services)</label>
      <div className="grid items-center gap-2 sm:grid-cols-[16rem_8rem_1fr_1fr]">
        <span className="text-sm font-medium">Access keys</span>
        <Badge value={data.keys_set ? 'done' : 'awaiting'} label={data.keys_set ? 'keys saved' : 'awaiting keys'} />
        <input className="input" type="password" autoComplete="off" placeholder="Access key" aria-label="Access key" value={keys.id} onChange={e => { setKeys({...keys, id: e.target.value}); setResult(null); }} />
        <input className="input" type="password" autoComplete="off" placeholder="Secret key" aria-label="Secret key" value={keys.secret} onChange={e => { setKeys({...keys, secret: e.target.value}); setResult(null); }} />
      </div>
      <Problem error={action.error} />
      <div className="flex flex-wrap gap-2">
        <button className="btn" disabled={!typedKeys && !Object.keys(form).length}
          onClick={() => action.run('save', async () => { if (typedKeys) await saveKeys(); await api('/storage', {method: 'PUT', body: form}); setForm({}); setResult(null); })}>Save</button>
        <button className="btn" disabled={!v.bucket || (!data.keys_set && !typedKeys)}
          onClick={() => action.run('test', async () => { if (typedKeys) await saveKeys(); setResult(await api('/storage/test', {method: 'POST', body: fields})); })}>Test connection</button>
        <button className="btn btn-primary" disabled={data.kind === 's3' || !result?.ok}
          title={result?.ok ? '' : 'Run a passing connection test first'}
          onClick={() => { if (confirm('From now on new files are kept in the bucket. Existing files stay where they are. Continue?')) action.run('use', async () => { await api('/storage', {method: 'PUT', body: {...form, backend: 's3'}}); setForm({}); }); }}>Use this bucket for new files</button>
        {data.kind === 's3' && <button className="btn" onClick={() => { if (confirm('New files will be kept on this server again. Continue?')) action.run('local', () => api('/storage', {method: 'PUT', body: {backend: 'local'}})); }}>Go back to this server&apos;s disk</button>}
      </div>
      {result && <div className="space-y-1 text-sm" role="status">
        <p className="font-medium">{result.ok ? 'The bucket works.' : 'The bucket did not pass.'}</p>
        <ul>{result.steps.map(s => <li key={s.name}><Badge value={s.ok ? 'done' : s.needed ? 'failed' : 'awaiting'} label={s.ok ? 'ok' : s.needed ? 'failed' : 'optional'} /> {s.name}{s.detail && <span className="text-muted">: {s.detail}</span>}</li>)}</ul>
        {result.steps.some(s => !s.ok && !s.needed) && <p className="text-xs text-muted">Without the CORS rule, uploads still work but go through the studio instead of straight to the bucket.</p>}
      </div>}
    </div>
  );
}
