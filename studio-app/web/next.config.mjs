// The dashboard talks only to its own origin: /api/* is forwarded to the FastAPI service on the private network, so
// the browser never needs the API's address or any credentials. API_URL is read at build time (Docker build arg).
const API_URL = process.env.API_URL || 'http://127.0.0.1:8000';

// Search previews and thumbnails come straight from the footage sources.
const SOURCES = ['https://upload.wikimedia.org', 'https://thumb.wikimedia.org', 'https://archive.org', 'https://*.archive.org', 'https://images.pexels.com',
  'https://videos.pexels.com', 'https://cdn.pixabay.com', 'https://cdn.coverr.co', 'https://storage.coverr.co', 'https://i.ytimg.com', 'https://*.dmcdn.net'].join(' ');
// Web video is previewed in the source's own player.
// S3-compatible storage other than AWS (Contabo); presigned files are shown from, and uploaded to, its address.
const STORAGE = 'https://*.amazonaws.com https://*.contabostorage.com';
const PLAYERS = 'https://www.youtube-nocookie.com https://archive.org';

/** @type {import('next').NextConfig} */
export default {
  output: 'standalone',
  poweredByHeader: false,
  reactStrictMode: true,
  async rewrites() {
    return [{source: '/api/:path*', destination: `${API_URL}/api/:path*`}];
  },
  async headers() {
    // Content-Security-Policy: same-origin only, plus S3 presigned media (img/audio/video). Next.js App Router emits
    // inline bootstrap scripts without a nonce, hence 'unsafe-inline' for scripts; no external scripts are allowed.
    // React's development build needs eval() (callstack reconstruction); without it the dev overlay shows "1 Issue". Production never uses eval.
    const dev = process.env.NODE_ENV !== 'production';
    const csp = ["default-src 'self'", `script-src 'self' 'unsafe-inline'${dev ? " 'unsafe-eval'" : ''}`, "style-src 'self' 'unsafe-inline'",
      `img-src 'self' data: blob: ${STORAGE} ${SOURCES}`, `media-src 'self' blob: ${STORAGE} ${SOURCES}`,
      `connect-src 'self' ${STORAGE}`, `frame-src ${PLAYERS}`, "frame-ancestors 'none'", "base-uri 'self'", "form-action 'self'", "object-src 'none'"].join('; ');
    return [{source: '/:path*', headers: [
      {key: 'Content-Security-Policy', value: csp},
      {key: 'X-Frame-Options', value: 'DENY'},
      {key: 'X-Content-Type-Options', value: 'nosniff'},
      {key: 'Referrer-Policy', value: 'same-origin'},
    ]}];
  },
};
