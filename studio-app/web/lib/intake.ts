// What the Home box was given (owner 2026-12-01): any starting point works. A short idea, a rough story in prose, or a story already in the
// pose-sheet schema. One plain line says what was detected, and the owner can switch it ("Not right? Treat it as...").
export type Intake = 'idea' | 'concept' | 'story';
export const INTAKE_LABEL: Record<Intake, string> = {idea: 'a short idea', concept: 'a rough story', story: 'a finished story'};
export const INTAKE_NEXT: Record<Intake, string> = {
  idea: 'Next: copy the story prompt for ChatGPT.',
  concept: 'Next: copy a prompt that turns your story into the video format without changing it.',
  story: 'Next: check the story and the cast.',
};

function tryJson(t: string): any {
  const s = t.replace(/^```(?:json)?\s*|\s*```$/g, '').trim();
  try { return JSON.parse(s); } catch { /* maybe text around it */ }
  const a = s.indexOf('{'), b = s.lastIndexOf('}');
  if (a >= 0 && b > a) { try { return JSON.parse(s.slice(a, b + 1)); } catch { return null; } }
  return null;
}

// A story already in the pose-sheet schema: JSON with schema "posekit-1", or beats that name a pose.
export function parseKitStory(text: string): any | null {
  const j = tryJson(text.trim());
  if (!j || typeof j !== 'object' || Array.isArray(j)) return null;
  if (j.schema === 'posekit-1') return j;
  if (Array.isArray(j.beats) && j.beats.some((b: any) => b && typeof b === 'object' && 'pose' in b)) return j;
  return null;
}

export function detectInput(text: string): Intake {
  const t = (text || '').trim();
  if (!t) return 'idea';
  if (parseKitStory(t)) return 'story';
  const words = t.split(/\s+/).length;
  const sentences = (t.match(/[.!?](\s|$)/g) || []).length;
  const lines = t.split(/\n+/).filter(l => l.trim()).length;
  return words > 45 || sentences >= 3 || lines >= 3 ? 'concept' : 'idea';
}

// A short title for the new item when the pasted text is a story.
export function titleFor(text: string, kind: Intake): string {
  if (kind === 'story') return String(parseKitStory(text)?.title || parseKitStory(text)?.idea || 'Story').slice(0, 120);
  return text.trim().slice(0, 4000);
}
