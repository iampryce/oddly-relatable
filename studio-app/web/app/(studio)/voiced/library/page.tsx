'use client';
// Library › Characters (M4a of docs/production-dashboard-plan.md): the shared characters, each with its versions.
import {ItemList, LibraryTabs} from '@/components/LibraryViews';

export default function LibraryCharacters() {
  return <><LibraryTabs on="character" /><ItemList kind="character" /></>;
}
