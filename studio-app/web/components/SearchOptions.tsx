import {PERIODS, RANKINGS, type SearchSettings} from '@/lib/recency';

export default function SearchOptions({value, onChange}: {value: SearchSettings; onChange: (change: Partial<SearchSettings>) => void}) {
  return (
    <div className="flex flex-col gap-2 sm:flex-row sm:flex-wrap">
      <label className="text-sm"><span className="label">Published</span>
        <select className="input" value={value.period} onChange={e => onChange({period: e.target.value})}>{PERIODS.map(([k, name]) => <option key={k} value={k}>{name}</option>)}</select></label>
      <label className="text-sm"><span className="label">Rank by</span>
        <select className="input" value={value.ranking} onChange={e => onChange({ranking: e.target.value})}>{RANKINGS.map(([k, name]) => <option key={k} value={k}>{name}</option>)}</select></label>
    </div>
  );
}
