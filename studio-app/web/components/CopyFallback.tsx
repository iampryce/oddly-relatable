'use client';
// Shown when copying failed: the whole text in a selectable box, with Select all (and a note to copy it by hand).
import {useRef} from 'react';

export function CopyFallback({text, label, onClose}: {text: string; label: string; onClose: () => void}) {
  const ref = useRef<HTMLTextAreaElement>(null);
  const selectAll = () => { const t = ref.current; if (t) { t.focus(); t.select(); t.setSelectionRange(0, text.length); } };
  return <div className="alert small stack" role="group" aria-label={label}>
    <span><b>Copy it by hand.</b> This browser did not allow copying: {label}.</span>
    <textarea ref={ref} className="mono small" readOnly value={text} style={{minHeight: 160}} onFocus={selectAll} />
    <span className="row"><button className="btn sm primary" onClick={selectAll}>Select all</button>
      <button className="btn sm" onClick={onClose}>Done</button></span>
  </div>;
}
