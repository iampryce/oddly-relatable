'use client';
export default function VoicePicker({voices, value, onChange}: {voices: any; value: any; onChange: (v: any) => void}) {
  const cfg = {...voices.settings, ...value};
  const set = (k: string, v: unknown) => onChange({...value, [k]: v});
  return (
    <div className="grid gap-3 sm:grid-cols-3">
      <label><span className="label">Provider</span><select className="input" value={cfg.provider} onChange={e => set('provider', e.target.value)}>
        <option value="piper">Piper (free, on this server)</option><option value="elevenlabs">ElevenLabs (paid){voices.elevenlabs_configured ? '' : ' — awaiting key'}</option></select></label>
      {cfg.provider === 'piper'
        ? <label><span className="label">Voice</span><select className="input" value={cfg.piper_voice} onChange={e => set('piper_voice', e.target.value)}>{voices.piper.map((v: string) => <option key={v}>{v}</option>)}</select></label>
        : <label><span className="label">Voice</span><select className="input" value={cfg.elevenlabs_voice_id} onChange={e => set('elevenlabs_voice_id', e.target.value)}><option value="">Choose…</option>{voices.elevenlabs.map((v: any) => <option key={v.id} value={v.id}>{v.name}</option>)}</select></label>}
      <label><span className="label">Speed {Number(cfg.speed).toFixed(2)}×</span><input type="range" className="w-full" min={0.7} max={1.2} step={0.05} value={cfg.speed} onChange={e => set('speed', Number(e.target.value))} /></label>
    </div>
  );
}
