'use client';
import {Suspense, useState} from 'react';
import {useRouter, useSearchParams} from 'next/navigation';
import {api} from '@/lib/api';

function LoginForm() {
  const router = useRouter();
  const next = useSearchParams().get('next') || '/';
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const submit = async (e: React.FormEvent) => {
    e.preventDefault(); setBusy(true); setError('');
    try {
      await api('/auth/login', {body: {email, password}});
      // Only same-site paths: never redirect to another origin after sign-in.
      router.replace(next.startsWith('/') && !next.startsWith('//') ? next : '/');
    } catch (err: any) { setError(err.message); } finally { setBusy(false); }
  };
  return (
    <form className="card w-full max-w-sm space-y-4" onSubmit={submit}>
      <div><h1 className="h1">Barnaby Blinks</h1><p className="sub">Sign in to the studio</p></div>
      {error && <div className="text-sm text-bad" role="alert">{error}</div>}
      <label className="block"><span className="label">Username</span><input className="input" autoComplete="username" autoCapitalize="none" spellCheck={false} value={email} onChange={e => setEmail(e.target.value)} required /></label>
      <label className="block"><span className="label">Password</span><input className="input" type="password" autoComplete="current-password" value={password} onChange={e => setPassword(e.target.value)} required /></label>
      <button className="btn btn-primary w-full" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</button>
    </form>
  );
}

export default function Login() {
  return <div className="grid min-h-screen place-items-center p-4"><Suspense><LoginForm /></Suspense></div>;
}
