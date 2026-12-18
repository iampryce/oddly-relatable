'use client';
import {api} from '@/lib/api';
import {useAction, useData} from '@/lib/hooks';
import {Empty, Header, Jobs, Problem} from '@/components/ui';

export default function Queue() {
  const {data, error, reload} = useData<any[]>('/jobs', 2000);
  const action = useAction(reload);
  return (
    <>
      <Header title="Render Queue" sub="Downloads, analysis, voiceovers, renders and uploads. Updates live." />
      <Problem error={error || action.error} />
      {data && !data.length ? <Empty title="The queue is empty" /> : <div className="card"><Jobs jobs={data || []} retry={id => action.run('retry', () => api(`/jobs/${id}/retry`, {method: 'POST'}))} /></div>}
    </>
  );
}
