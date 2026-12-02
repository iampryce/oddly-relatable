// Channel profiles (one per studio to start). A video shows only its own channel's handles.
export type Channel = {id: number; studio_id: string; slug: string; name: string; youtube: string; tiktok: string; facebook: string; end_card_text: string; caption_style: string};

// The handles a channel has set, labelled: what the badge and the end card show.
export function channelHandles(c: Pick<Channel, 'youtube' | 'tiktok' | 'facebook'>): string[] {
  return ([['YouTube', c.youtube], ['TikTok', c.tiktok], ['Facebook', c.facebook]] as const).filter(([, h]) => (h || '').trim()).map(([l, h]) => `${l} ${h.trim()}`);
}

export const noHandlesNote = (c: Channel) => channelHandles(c).length ? '' : `No handles are set for ${c.name} yet, so its end card shows only the name.`;

// The confirm for moving a video to another channel: it names the channel and says what happens.
export const moveConfirmText = (to: Channel) => `Move this video to ${to.name}? Its approval is cleared and it must be drawn again so the end card and caption use ${to.name}'s handles.`;
