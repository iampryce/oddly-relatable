'use client';
// Kit studio: the story brief, the characters' shape and how they act. Saved as a new story version before a preview.
import {ACTING_DEFAULT, ACTING_SLIDERS, BRIEF, type Character, EXAGGERATION, HAIR, characterLine, fromHex, toHex} from '@/lib/kit';

export type Look = {characters: Record<string, Character>; brief: Record<string, string>};

export function Brief({look, onChange}: {look: Look; onChange: (l: Look) => void}) {
  const filled = Object.values(look.brief).filter(v => v.trim()).length;
  const set = (key: string, value: string) => {
    const characters = {...look.characters};
    if (key === 'exaggeration' && EXAGGERATION[value]) {
      for (const [id, c] of Object.entries(characters)) if (c.acting) characters[id] = {...c, acting: {...c.acting, ex: EXAGGERATION[value]}};
    }
    onChange({characters, brief: {...look.brief, [key]: value}});
  };
  return (
    <details className="card"><summary><b>Story brief</b> <span className="muted small">{filled} of {BRIEF.length} answered</span></summary>
      <div className="stack" style={{marginTop: 10}}>
        <p className="small muted" style={{margin: 0}}>Saved with the video. Exaggeration sets the slider below; the other answers do not change the picture yet
          (writing a story from them is not built).</p>
        {BRIEF.map(([key, label, hint]) => <label className="field" key={key}><b>{label}</b>
          {key === 'exaggeration'
            ? <select value={look.brief[key] || ''} onChange={e => set(key, e.target.value)}><option value="">Not chosen</option>
                <option value="low">Low</option><option value="medium">Medium</option><option value="high">High</option></select>
            : <input value={look.brief[key] || ''} maxLength={400} placeholder={hint} onChange={e => set(key, e.target.value)} />}</label>)}
      </div>
    </details>
  );
}

export function Characters({actors, chosen, onChoose, look, onChange}: {actors: {id: string; label: string}[]; chosen: string; onChoose: (id: string) => void;
  look: Look; onChange: (l: Look) => void}) {
  const c = look.characters[chosen];
  if (!c) return null;
  const set = (patch: Partial<Character>) => onChange({...look, characters: {...look.characters, [chosen]: {...c, ...patch}}});
  const slider = (label: string, hint: string, value: number, min: number, max: number, onValue: (v: number) => void) => (
    <label className="field" key={label}><span className="spread"><b>{label}</b><span className="small muted">{value.toFixed(2)}</span></span>
      <input type="range" min={min} max={max} step={0.05} value={value} onChange={e => onValue(Number(e.target.value))} />
      {hint ? <span className="small muted" style={{fontWeight: 400}}>{hint}</span> : null}</label>);
  const colour = (label: string, value: number[] | null, onValue: (v: number[]) => void) => (
    <label className="row small" style={{margin: 0}} key={label}>{label}<input type="color" value={toHex(value)} onChange={e => onValue(fromHex(e.target.value))} style={{width: 48, height: 32, padding: 2}} /></label>);
  return (
    <details className="card"><summary><b>Characters and acting</b> <span className="muted small">{actors.map(a => `${a.label}: ${characterLine(look.characters[a.id])}`).join(' · ')}</span></summary>
      <div className="stack" style={{marginTop: 10}}>
        <div role="tablist" aria-label="Character" className="row">{actors.map(a => <button key={a.id} type="button" role="tab" aria-selected={a.id === chosen}
          className={`btn sm${a.id === chosen ? ' primary' : ''}`} style={{borderRadius: 999}} onClick={() => onChoose(a.id)}>{a.label}</button>)}</div>
        <div className="grid cols-2">
          <div className="stack">
            <b>Shape</b>
            <div role="radiogroup" aria-label="Body" className="row">{(['stick', 'round'] as const).map(s => <button key={s} type="button" role="radio" aria-checked={c.style === s}
              className={`btn sm${c.style === s ? ' primary' : ''}`} onClick={() => set({style: s})}>{s === 'stick' ? 'Stick' : 'Round'}</button>)}</div>
            <label className="field"><b>Hair</b><select value={c.hair?.style || ''} onChange={e => set({hair: e.target.value ? {style: e.target.value, colour: c.hair?.colour || [62, 40, 30]} : null})}>
              {HAIR.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></label>
            {slider('Head size', '', c.head_scale, 0.6, 1.3, v => set({head_scale: v}))}
            {slider('Body width', '', c.torso, 0.5, 1.8, v => set({torso: v}))}
            <div className="row">{colour('Shirt', c.shirt, v => set({shirt: v}))}{c.hair ? colour('Hair', c.hair.colour, v => set({hair: {style: c.hair!.style, colour: v}})) : null}
              {c.style === 'round' ? <>{colour('Skin', c.skin, v => set({skin: v}))}{colour('Shoes', c.shoe, v => set({shoe: v}))}</> : null}</div>
          </div>
          <div className="stack">
            <label className="check"><input type="checkbox" checked={!!c.acting} onChange={e => set({acting: e.target.checked ? {...ACTING_DEFAULT} : null})} /><b>Acting</b></label>
            {c.acting ? <>
              {ACTING_SLIDERS.map(([key, label, hint, max]) => slider(label, hint, c.acting![key] as number, 0, max, v => set({acting: {...c.acting!, [key]: v}})))}
              <label className="check"><input type="checkbox" checked={c.acting.hop > 0} onChange={e => set({acting: {...c.acting!, hop: e.target.checked ? ACTING_DEFAULT.hop : 0}})} />
                Joy hop at the proud pose</label>
            </> : <p className="small muted" style={{margin: 0}}>Off: the moves play as they are.</p>}
            <p className="small muted" style={{margin: 0}}>Acting changes how the same moves are performed. It does not add new moves or a new walk.</p>
          </div>
        </div>
      </div>
    </details>
  );
}
