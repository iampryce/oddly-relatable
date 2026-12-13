// MOCKUP WRAPPER: the real Settings page needs the whole settings API; this shows its heading and the real Providers
// section (components/Providers.tsx, unchanged). The other Settings sections are left out of the picture only.
import {ProvidersPanel} from '@/components/Providers';

export default function SettingsProviders() {
  return <>
    <h1>Settings</h1>
    <p className="sub">Channels, providers, the WaveSpeed key, the music library and costs. (Mockup: only the Providers section is shown.)</p>
    <div className="stack"><ProvidersPanel /></div>
  </>;
}
