// Pre-launch lock for an edition (Vercel Routing Middleware — runs on the server, before the files are served).
// Until OPEN, /archive/adwaaha-2026/* answers with a "coming soon" page — unless the visitor holds the preview key.
// Invite link: /adwaaha/2026?k=<key>  → sets a cookie, then the edition works normally on that browser.
// Only the SHA-256 of the key lives here (the repo is public). After OPEN this file does nothing.
export const config = { matcher: ['/archive/adwaaha-2026/:path*', '/adwaaha/2026', '/adwaaha/2026/'] };

const OPEN = Date.parse('2099-01-01T00:00:00+03:00');   // private until further notice — set the real launch time here to open it
const KEY_SHA256 = '6d00d3e825c4453be226f0bb2d6a4f9afc3dff7eaed9845f7c2b6ea4df02c60c';
const COOKIE = 'adwaa_pv';

async function sha(s) {
  const b = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(s));
  return [...new Uint8Array(b)].map(x => x.toString(16).padStart(2, '0')).join('');
}
const getCookie = (req, n) => ((req.headers.get('cookie') || '').match(new RegExp('(?:^|; )' + n + '=([^;]*)')) || [])[1];

export default async function middleware(req) {
  if (Date.now() >= OPEN) return;                       // launched: everyone in
  const url = new URL(req.url);
  const k = url.searchParams.get('k');
  if (k && await sha(k) === KEY_SHA256) {               // invite link → remember this browser, drop the key from the URL
    url.searchParams.delete('k');
    const age = Math.max(60, Math.ceil((OPEN - Date.now()) / 1000) + 86400);
    const h = new Headers({ Location: url.pathname + url.search, 'Cache-Control': 'no-store' });
    h.append('Set-Cookie', `${COOKIE}=${encodeURIComponent(k)}; Path=/; Max-Age=${age}; HttpOnly; Secure; SameSite=Lax`);
    h.append('Set-Cookie', `adwaa_pvf=1; Path=/; Max-Age=${age}; Secure; SameSite=Lax`);
    return new Response(null, { status: 302, headers: h });
  }
  const c = getCookie(req, COOKIE);
  if (c && await sha(decodeURIComponent(c)) === KEY_SHA256) {
    return;                                             // invited reader
  }
  const html = (req.headers.get('accept') || '').includes('text/html');
  if (!html) return new Response('Not found', { status: 404, headers: { 'Cache-Control': 'no-store' } });
  return new Response(SOON, { status: 200, headers: { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store', 'X-Robots-Tag': 'noindex' } });
}

const SOON = `<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>أضواؤها 2026 · قريباً</title><meta name="robots" content="noindex">
<style>@font-face{font-family:Ruqaa;src:url(/fonts/ruqaa-700.woff2) format("woff2");font-weight:700}
html,body{margin:0;height:100%}body{display:grid;place-items:center;background:radial-gradient(120% 90% at 50% 0%,#1c2c52 0%,#0b1430 60%,#070d20 100%);color:#f4ead2;font-family:system-ui,-apple-system,"Segoe UI",Tahoma,sans-serif;text-align:center}
main{padding:32px}.k{letter-spacing:.3em;font-size:12px;color:#d9b45a;opacity:.85}h1{font-family:Ruqaa,serif;font-weight:700;font-size:clamp(44px,11vw,92px);margin:.15em 0;color:#e9c46a;text-shadow:0 0 40px rgba(233,196,106,.35)}
p{margin:.4em 0;font-size:18px;opacity:.9}.d{display:inline-block;margin-top:18px;padding:10px 22px;border:1px solid rgba(233,196,106,.5);border-radius:999px;color:#e9c46a;font-size:16px}
a{display:block;margin-top:28px;color:#f4ead2;opacity:.65;font-size:14px;text-decoration:none}a:hover{opacity:1}</style></head>
<body><main><div class="k">إصدار خاص · يوم المرأة البحرينية</div><h1>أضواؤها ٢٠٢٦</h1><p>العدد يُطلق قريباً</p><span class="d">ترقّبوه قريباً</span><a href="/?shelf=adwaaha">← مكتبة أضواء</a></main></body></html>`;
