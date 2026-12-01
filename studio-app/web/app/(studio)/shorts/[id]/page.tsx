'use client';
// The narrated-short wizard is hidden from the studio (owner 2026-12-01). Its data stays in the database; nothing is deleted.
import {useEffect} from 'react';
import {useRouter} from 'next/navigation';

export default function Hidden() {
  const router = useRouter();
  useEffect(() => { router.replace('/'); }, [router]);
  return <p className="muted">Taking you Home…</p>;
}
