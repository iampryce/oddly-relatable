'use client';

export type Look = {font?: string; size?: number; color?: string; highlight?: string; position?: number};

/** Font, size, colour and height of a line of text on the video. */
export default function TextStyle({value, onChange, highlight, fixed}: {value: Look; onChange: (part: Look) => void; highlight?: boolean; fixed?: boolean}) {
  return (
    <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
      <label><span className="label">Font</span><select className="input" value={value.font || 'sans'} onChange={e => onChange({font: e.target.value})}>
        <option value="sans">Sans (bold)</option><option value="serif">Serif</option><option value="mono">Mono</option>
          <option value="poppins">Poppins (clean, bold)</option><option value="anton">Anton (tall, heavy)</option><option value="bebas">Bebas Neue (tall capitals)</option>
          <option value="archivo">Archivo Black (wide, heavy)</option><option value="bangers">Bangers (comic)</option><option value="typewriter">Courier Prime (typewriter)</option></select></label>
      <label><span className="label">Size: {value.size}</span><input type="range" className="w-full" min={36} max={140} step={2} value={value.size} onChange={e => onChange({size: Number(e.target.value)})} /></label>
      {fixed ? <p className="sub self-end text-sm">Sits on the black above the square.</p> : <label><span className="label">Height: {Math.round((value.position ?? 0) * 100)}% down</span><input type="range" className="w-full" min={0.02} max={0.85} step={0.01} value={value.position} onChange={e => onChange({position: Number(e.target.value)})} /></label>}
      <div className="flex gap-3">
        <label><span className="label">Colour</span><input type="color" className="h-10 w-16 cursor-pointer" value={value.color || '#FFFFFF'} onChange={e => onChange({color: e.target.value})} /></label>
        {highlight && <label><span className="label">Spoken word</span><input type="color" className="h-10 w-16 cursor-pointer" value={value.highlight || '#FFE426'} onChange={e => onChange({highlight: e.target.value})} /></label>}
      </div>
    </div>
  );
}
