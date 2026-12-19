// The publication period and ranking of a search. The server holds the same defaults (api/oddstudio/recency.py).
export type SearchSettings = {period: string; ranking: string};
export const DEFAULT_SEARCH: SearchSettings = {period: '10y', ranking: 'popularity'};
export const PERIODS: [string, string][] = [['1y', 'Last 1 year'], ['5y', 'Last 5 years'], ['10y', 'Last 10 years'], ['any', 'Any time']];
export const RANKINGS: [string, string][] = [['popularity', 'Popularity'], ['relevance', 'Best match']];

const label = (list: [string, string][], key: string) => list.find(([k]) => k === key)?.[1] ?? key;

export function describe(s: SearchSettings): string {
  const period = s.period === 'any' ? 'published any time' : `published in the ${label(PERIODS, s.period).toLowerCase()}`;
  return `Videos ${period}, ranked by ${s.ranking === 'popularity' ? 'popularity among equally good matches' : 'best match'}.`;
}

// Results older than the period are put away, except ones you have already chosen or decided on.
export const inView = (c: {in_period?: boolean; status: string; id: number}, picked: number[] = []) =>
  c.in_period !== false || c.status !== 'found' || picked.includes(c.id);

const short = (n: number) => n >= 1e6 ? `${(n / 1e6).toFixed(1).replace(/\.0$/, '')}M` : n >= 1e3 ? `${(n / 1e3).toFixed(1).replace(/\.0$/, '')}K` : String(n);
const COUNTS: [string, string][] = [['views', 'views'], ['page_views_60d', 'page views in 60 days'], ['downloads', 'downloads'],
  ['likes', 'likes'], ['comments', 'comments'], ['reviews', 'reviews']];

export function popularityText(stats: Record<string, number> | null | undefined): string {
  const parts = COUNTS.filter(([k]) => stats?.[k] !== undefined).map(([k, name]) => `${short(stats![k])} ${name}`);
  return parts.length ? parts.join(' · ') : 'Popularity not reported';
}

const day = (stamp: string) => new Date(stamp).toLocaleDateString('en-GB', {day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC'});

export function dateText(c: {published_at?: string; original_date?: string}): string {
  const published = c.published_at ? `Published ${day(c.published_at)}` : 'Publication date not stated';
  const own = c.original_date?.slice(0, 4);
  return own && own !== c.published_at?.slice(0, 4) ? `${published} · source dates the work ${own}` : published;
}
