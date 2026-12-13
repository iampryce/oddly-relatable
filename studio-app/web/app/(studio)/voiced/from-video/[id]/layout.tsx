'use client';
// Every page of one shot list sits in the project frame: menu, page, chat (components/ProjectFrame.tsx).
import {useParams} from 'next/navigation';
import {ProjectFrame} from '@/components/ProjectFrame';

export default function FromVideoProjectLayout({children}: {children: React.ReactNode}) {
  const {id} = useParams<{id: string}>();
  return <ProjectFrame id={id}>{children}</ProjectFrame>;
}
