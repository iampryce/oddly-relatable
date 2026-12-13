'use client';
// Library › Sets (M4a of docs/production-dashboard-plan.md): the shared sets (rooms), each with its versions.
import {ItemList, LibraryTabs} from '@/components/LibraryViews';

export default function LibrarySets() {
  return <><LibraryTabs on="set" /><ItemList kind="set" /></>;
}
