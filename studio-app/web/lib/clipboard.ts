// Copy text, with a fallback: try the Clipboard API, then the old execCommand route, and report whether it worked. When it did not (a phone
// browser that blocks it, an insecure page), the screen shows the full text in a selectable box with "Select all" instead of a dead button.
export async function copyText(text: string): Promise<boolean> {
  try {
    if (typeof navigator !== 'undefined' && navigator.clipboard?.writeText) { await navigator.clipboard.writeText(text); return true; }
  } catch { /* fall through to the legacy route */ }
  try {
    if (typeof document === 'undefined') return false;
    const t = document.createElement('textarea');
    t.value = text; t.setAttribute('readonly', ''); t.style.position = 'fixed'; t.style.opacity = '0'; t.style.top = '0';
    document.body.appendChild(t); t.select(); t.setSelectionRange(0, text.length);
    const ok = document.execCommand('copy');
    document.body.removeChild(t);
    return ok;
  } catch { return false; }
}
