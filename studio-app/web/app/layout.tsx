import './globals.css';
import type {Metadata} from 'next';

export const metadata: Metadata = {title: 'Barnaby Blinks Studio', description: 'True stories from real footage', robots: {index: false}};

export default function RootLayout({children}: {children: React.ReactNode}) {
  return <html lang="en"><body>{children}</body></html>;
}
