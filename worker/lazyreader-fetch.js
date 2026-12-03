/**
 * Lazy Reader page fetcher (Cloudflare Worker, free plan).
 *
 * Many websites (news sites especially) don't allow other web pages to read them, so the browser
 * version of Lazy Reader can't open their links. This tiny service fetches ONE public page on the
 * reader's request and hands the HTML back to the Lazy Reader web app, nothing else:
 *  - only Lazy Reader's own website may use it (CORS allow-list),
 *  - GET only, public http(s) pages only (no private/internal addresses), no cookies or logins sent,
 *  - web pages only (HTML / plain text), at most 3 MB, 15-second limit,
 *  - nothing is stored or logged by this code.
 */
const ALLOWED_ORIGINS = ['https://lazyreader.thestreamic.in', 'http://localhost:4173', 'http://localhost:4175', 'http://localhost:5173'];
const MAX_BYTES = 3 * 1024 * 1024;

function cors(origin) {
  return {
    'Access-Control-Allow-Origin': origin,
    'Access-Control-Allow-Methods': 'GET, OPTIONS',
    'Access-Control-Max-Age': '86400',
    'Vary': 'Origin',
  };
}

function reply(status, body, origin, extra = {}) {
  return new Response(body, { status, headers: { ...cors(origin), 'Content-Type': 'text/plain; charset=utf-8', 'Cache-Control': 'no-store', ...extra } });
}

function isPrivateHost(host) {
  const h = host.toLowerCase().replace(/^\[|\]$/g, '');
  if (h === 'localhost' || h.endsWith('.localhost') || h.endsWith('.local') || h.endsWith('.internal')) return true;
  if (/^(0|10|127)\./.test(h) || /^169\.254\./.test(h) || /^192\.168\./.test(h) || /^172\.(1[6-9]|2\d|3[01])\./.test(h)) return true;
  if (/^100\.(6[4-9]|[7-9]\d|1[01]\d|12[0-7])\./.test(h)) return true;
  if (h === '::1' || h.startsWith('fc') || h.startsWith('fd') || h.startsWith('fe80')) return true;
  return !h.includes('.') && !h.includes(':');
}

export default {
  async fetch(request) {
    const origin = request.headers.get('Origin') || '';
    if (!ALLOWED_ORIGINS.includes(origin)) return new Response('Not allowed', { status: 403 });
    if (request.method === 'OPTIONS') return new Response(null, { status: 204, headers: cors(origin) });
    if (request.method !== 'GET') return reply(405, 'GET only', origin);

    let target;
    try { target = new URL(new URL(request.url).searchParams.get('url') || ''); } catch { return reply(400, 'Bad address', origin); }
    if (!/^https?:$/.test(target.protocol) || target.username || target.password || isPrivateHost(target.hostname)) {
      return reply(400, 'Only public web pages can be read', origin);
    }

    let res;
    try {
      res = await fetch(target.href, {
        method: 'GET',
        redirect: 'follow',
        headers: {
          'User-Agent': 'Mozilla/5.0 (compatible; LazyReader/1.0; +https://lazyreader.thestreamic.in)',
          'Accept': 'text/html,application/xhtml+xml,text/plain;q=0.9',
          'Accept-Language': 'en,hi;q=0.9,gu;q=0.9',
        },
        signal: AbortSignal.timeout(15000),
      });
    } catch {
      return reply(504, 'The website took too long to answer', origin);
    }
    if (!res.ok) return reply(502, `The website answered with an error (${res.status})`, origin);
    const finalHost = new URL(res.url || target.href).hostname;
    if (isPrivateHost(finalHost)) return reply(400, 'Only public web pages can be read', origin);
    const type = res.headers.get('content-type') || '';
    if (type && !/text\/html|application\/xhtml|text\/plain/i.test(type)) return reply(415, 'That link is not a web page', origin);
    const len = Number(res.headers.get('content-length') || 0);
    if (len > MAX_BYTES) return reply(413, 'That page is too large to read', origin);

    const reader = res.body.getReader();
    const chunks = [];
    let size = 0;
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      size += value.length;
      if (size > MAX_BYTES) { reader.cancel(); return reply(413, 'That page is too large to read', origin); }
      chunks.push(value);
    }
    return new Response(new Blob(chunks), {
      status: 200,
      headers: { ...cors(origin), 'Content-Type': type || 'text/html; charset=utf-8', 'Cache-Control': 'no-store',
        'X-Final-Url': res.url || target.href, 'Access-Control-Expose-Headers': 'X-Final-Url' },
    });
  },
};
