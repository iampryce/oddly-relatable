'use client';
// One library character or set with every version (M4a of docs/production-dashboard-plan.md).
import {useParams} from 'next/navigation';
import {ItemPage} from '@/components/LibraryViews';

export default function LibraryItem() {
  const {gid} = useParams<{gid: string}>();
  return <ItemPage gid={gid} />;
}
