'use client';
// Library › Acting bible (M4a of docs/production-dashboard-plan.md): one shared, versioned text; approved only by the owner's click.
import {BiblePage, LibraryTabs} from '@/components/LibraryViews';

export default function LibraryActingBible() {
  return <><LibraryTabs on="bible" /><BiblePage /></>;
}
