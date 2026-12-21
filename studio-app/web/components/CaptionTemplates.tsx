'use client';
import {useEffect, useState} from 'react';
import {api} from '@/lib/api';
import {useAction, useData} from '@/lib/hooks';
import {Problem} from './ui';
import TextStyle from './TextStyle';

/** The reusable top captions: their words and how they look. */
export default function CaptionTemplates() {
  const {data, error, reload} = useData<any>('/clipper/templates');
  const [list, setList] = useState<any[] | null>(null);
  const [saved, setSaved] = useState(false);
  const action = useAction(reload);
  useEffect(() => { if (data) setList(data.templates); }, [data]);
  if (!list) return <Problem error={error} />;
  const set = (n: number, part: object) => { setSaved(false); setList(list.map((t, i) => i === n ? {...t, ...part} : t)); };
  return (
    <div className="space-y-3">
      <Problem error={action.error} />
      {list.map((t, n) => <div key={n} className="card space-y-3">
        <div className="grid gap-3 sm:grid-cols-[1fr_3fr]">
          <label><span className="label">Name</span><input className="input" maxLength={40} value={t.name} onChange={e => set(n, {name: e.target.value})} /></label>
          <label><span className="label">Caption</span><input className="input" maxLength={80} value={t.text} onChange={e => set(n, {text: e.target.value})} /></label>
        </div>
        <TextStyle value={t} onChange={part => set(n, part)} />
        <button className="btn btn-danger" onClick={() => { setSaved(false); setList(list.filter((_, i) => i !== n)); }}>Remove</button>
      </div>)}
      <div className="flex flex-wrap gap-2">
        <button className="btn" disabled={list.length >= 40} onClick={() => { setSaved(false); setList([...list, {name: 'New', text: '', font: 'sans', size: 68, color: '#FFFFFF', position: 0.12}]); }}>Add a template</button>
        <button className="btn btn-primary" disabled={!!action.busy || list.some(t => !t.name.trim() || !t.text.trim())}
          onClick={() => action.run('save', async () => { await api('/clipper/templates', {method: 'PUT', body: {templates: list}}); setSaved(true); })}>{saved ? 'Saved ✓' : 'Save templates'}</button>
      </div>
    </div>
  );
}
