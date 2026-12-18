'use client';
import Link from 'next/link';
import {useState} from 'react';
import {api} from '@/lib/api';
import {useAction, useData} from '@/lib/hooks';
import {Header, Problem} from '@/components/ui';
import VoicePicker from '@/components/VoicePicker';

export default function Voiceovers() {
  const voices = useData<any>('/voices');
  const stories = useData<any[]>('/stories');
  const [value, setValue] = useState<any>({});
  const [text, setText] = useState("Hello, I'm Barnaby. Here is a small true story.");
  const [sample, setSample] = useState('');
  const action = useAction();
  return (
    <>
      <Header title="Voiceovers" sub="Pick and preview the narrator. Each story's audio is made on its story page." />
      <Problem error={action.error || voices.error || voices.data?.error} />
      {voices.data && (
        <div className="card mb-6 space-y-3">
          <VoicePicker voices={voices.data} value={value} onChange={setValue} />
          <input className="input" maxLength={200} value={text} onChange={e => setText(e.target.value)} aria-label="Preview text" />
          <div className="flex flex-wrap items-center gap-2">
            <button className="btn" disabled={!!action.busy} onClick={() => action.run('preview', async () => setSample((await api('/voices/preview', {body: {text, voice: value}})).url))}>{action.busy === 'preview' ? 'Generating…' : 'Preview'}</button>
            <button className="btn btn-primary" disabled={!!action.busy} onClick={() => action.run('save', async () => { await api('/settings/voice', {method: 'PUT', body: value}); setValue({}); await voices.reload(); })}>Save as default</button>
            {sample && <audio src={sample} controls autoPlay />}
          </div>
        </div>
      )}
      <div className="card"><h2 className="h2 mb-2">Stories with a script</h2>
        <ul className="space-y-1 text-sm">{stories.data?.filter(s => s.script_version).map(s => <li key={s.id}><Link className="link" href={`/stories/${s.id}`}>{s.title}</Link></li>)}</ul>
      </div>
    </>
  );
}
