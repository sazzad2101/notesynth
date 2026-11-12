"""
Small stand-alone web pages served by the API (not Streamlit), for things a Streamlit page
can't do well:

  /present/{code}     the join code across the WHOLE screen (browser Fullscreen API) for the
                      classroom projector, with a QR code that opens NoteSynth's join screen
  /passkey/register   add a passkey (WebAuthn needs to run as a top-level page)
  /passkey/login      sign in with a passkey, then hand the sign-in back to the interface
  /export/{token}     10 Nov: the emailed "download my data" link - a page with a Download button (opening the link
                      doesn't use a download; email security scanners open links to check them)
"""
import html
import io
import json

BASE_CSS = """
:root{--bg:#f7f7f5;--fg:#1f2328;--muted:#6b7280;--card:#fff;--line:#e5e7eb;--pri:#2f6690}
@media (prefers-color-scheme: dark){:root{--bg:#15171a;--fg:#e8e8e6;--muted:#9aa0a6;--card:#1d2024;--line:#2e3238;--pri:#6aa6d4}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);
font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif}
.wrap{max-width:440px;margin:12vh auto;padding:28px;background:var(--card);border:1px solid var(--line);border-radius:14px}
h1{font-size:1.35rem;margin:0 0 6px}p{color:var(--muted);line-height:1.55}
button{background:var(--pri);color:#fff;border:0;border-radius:9px;padding:11px 18px;font-size:1rem;cursor:pointer;width:100%}
button:disabled{opacity:.6}input{width:100%;padding:10px;border:1px solid var(--line);border-radius:8px;
background:var(--bg);color:var(--fg);font-size:1rem;margin:4px 0 14px}
.msg{margin-top:14px;font-size:.95rem}.ok{color:#2e7d32}.err{color:#c62828}a{color:var(--pri)}
"""

B64_JS = """
const b64u = {
  toBuf: s => { s = s.replace(/-/g,'+').replace(/_/g,'/'); while (s.length % 4) s += '=';
                return Uint8Array.from(atob(s), c => c.charCodeAt(0)).buffer; },
  fromBuf: b => btoa(String.fromCharCode(...new Uint8Array(b))).replace(/\\+/g,'-').replace(/\\//g,'_').replace(/=+$/,'')
};
async function post(path, body) {
  const r = await fetch(path, {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(body)});
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.detail || ('Error ' + r.status));
  return j;
}
function say(text, cls) { const m = document.getElementById('msg'); m.className = 'msg ' + cls; m.innerHTML = text; }
if (!window.PublicKeyCredential) { window.addEventListener('load', () =>
  say('This browser does not support passkeys. Try Safari, Chrome or Edge.', 'err')); }
"""


def present_page(code: str, class_name: str, ui_url: str) -> str:
    import segno
    join_url = f"{ui_url}/?join={code}"
    buf = io.BytesIO()
    segno.make(join_url, error="m").save(buf, kind="svg", scale=10, border=2, dark="#111", light="#fff", xmldecl=False, omitsize=True)
    qr = buf.getvalue().decode()
    c, n, u = html.escape(code), html.escape(class_name), html.escape(ui_url)
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Join {c} · NoteSynth</title>
<style>
html,body{{margin:0;height:100%;background:#0f1215;color:#f4f4f2;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif}}
.stage{{height:100vh;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:3vh;text-align:center;padding:2vh 4vw}}
.cls{{font-size:clamp(18px,3.4vw,44px);color:#b8c4ce}}
.code{{font-family:"IBM Plex Mono",ui-monospace,Menlo,Consolas,monospace;font-weight:600;letter-spacing:.06em;
font-size:min(17vw,30vh);line-height:1}}
.row{{display:flex;align-items:center;gap:4vw;flex-wrap:wrap;justify-content:center}}
.qr svg{{display:block;width:min(24vh,30vw);height:min(24vh,30vw);border-radius:10px;background:#fff}}
.how{{font-size:clamp(14px,1.8vw,24px);color:#b8c4ce;text-align:left;line-height:1.6;max-width:36ch}}
.how b{{color:#f4f4f2}}
#fs{{position:fixed;top:16px;right:16px;background:#2f6690;color:#fff;border:0;border-radius:9px;padding:10px 16px;
font-size:15px;cursor:pointer}}
:fullscreen #fs{{display:none}}
</style></head><body>
<button id="fs" title="Full screen (F)">⛶ Full screen</button>
<div class="stage">
  <div class="cls">{n}</div>
  <div class="code">{c}</div>
  <div class="row">
    <div class="qr" aria-label="QR code to join">{qr}</div>
    <div class="how">Scan the QR code, or open <b>{u}</b> and choose <b>Join a class</b>, then enter the code.</div>
  </div>
</div>
<script>
const toggle = () => document.fullscreenElement ? document.exitFullscreen()
                                                 : document.documentElement.requestFullscreen().catch(()=>{{}});
document.getElementById('fs').onclick = toggle;
document.addEventListener('keydown', e => {{ if (e.key === 'f' || e.key === 'F') toggle(); }});
</script></body></html>"""


def passkey_register_page(code: str, ui_url: str) -> str:
    js_code = json.dumps(code).replace("</", "<\\/")
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Add a passkey · NoteSynth</title>
<style>{BASE_CSS}</style></head><body><div class="wrap">
<h1>Add a passkey</h1>
<p>Use Touch ID, your phone, or a security key to sign in to NoteSynth without a password.
Only a public key is stored on NoteSynth - nothing secret.</p>
<label for="name">Name for this passkey</label>
<input id="name" value="This Mac" maxlength="100">
<button id="go">Create passkey</button>
<div id="msg" class="msg"></div>
</div><script>{B64_JS}
const CODE = {js_code};
document.getElementById('go').onclick = async () => {{
  const btn = document.getElementById('go'); btn.disabled = true; say('Follow your browser\\'s prompt…', '');
  try {{
    const o = await post('/passkey/register/options', {{code: CODE}});
    const pk = o.options;
    pk.challenge = b64u.toBuf(pk.challenge);
    pk.user.id = b64u.toBuf(pk.user.id);
    (pk.excludeCredentials || []).forEach(c => c.id = b64u.toBuf(c.id));
    const cred = await navigator.credentials.create({{publicKey: pk}});
    const r = cred.response;
    const credential = {{id: cred.id, rawId: b64u.fromBuf(cred.rawId), type: cred.type,
      authenticatorAttachment: cred.authenticatorAttachment || undefined,
      clientExtensionResults: cred.getClientExtensionResults ? cred.getClientExtensionResults() : {{}},
      response: {{clientDataJSON: b64u.fromBuf(r.clientDataJSON), attestationObject: b64u.fromBuf(r.attestationObject),
                 transports: r.getTransports ? r.getTransports() : []}}}};
    await post('/passkey/register/verify', {{code: CODE, challenge_id: o.challenge_id, credential,
                                            name: document.getElementById('name').value}});
    say('✓ Passkey added. You can close this tab and go back to <a href="{html.escape(ui_url)}">NoteSynth</a>.', 'ok');
  }} catch (e) {{
    btn.disabled = false;
    say(e.name === 'NotAllowedError' ? 'Cancelled or timed out. Try again.' : e.message, 'err');
  }}
}};
</script></body></html>"""


def passkey_login_page(ui_url: str) -> str:
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Sign in with a passkey · NoteSynth</title>
<style>{BASE_CSS}</style></head><body><div class="wrap">
<h1>Sign in with a passkey</h1>
<p>Use the passkey you added in NoteSynth (Touch ID, your phone, or a security key).</p>
<button id="go">Use my passkey</button>
<div id="msg" class="msg"></div>
<p style="margin-top:18px;font-size:.9rem"><a href="{html.escape(ui_url)}">← Back to password sign-in</a></p>
</div><script>{B64_JS}
async function run() {{
  const btn = document.getElementById('go'); btn.disabled = true; say('Follow your browser\\'s prompt…', '');
  try {{
    const o = await post('/passkey/login/options', {{}});
    const pk = o.options;
    pk.challenge = b64u.toBuf(pk.challenge);
    (pk.allowCredentials || []).forEach(c => c.id = b64u.toBuf(c.id));
    const cred = await navigator.credentials.get({{publicKey: pk}});
    const r = cred.response;
    const credential = {{id: cred.id, rawId: b64u.fromBuf(cred.rawId), type: cred.type,
      authenticatorAttachment: cred.authenticatorAttachment || undefined,
      clientExtensionResults: cred.getClientExtensionResults ? cred.getClientExtensionResults() : {{}},
      response: {{clientDataJSON: b64u.fromBuf(r.clientDataJSON), authenticatorData: b64u.fromBuf(r.authenticatorData),
                 signature: b64u.fromBuf(r.signature), userHandle: r.userHandle ? b64u.fromBuf(r.userHandle) : null}}}};
    const res = await post('/passkey/login/verify', {{challenge_id: o.challenge_id, credential, tz: (Intl.DateTimeFormat().resolvedOptions().timeZone || '')}});
    say('✓ Signed in. Opening NoteSynth…', 'ok');
    location.href = res.redirect;
  }} catch (e) {{
    btn.disabled = false;
    say(e.name === 'NotAllowedError' ? 'Cancelled or timed out. Try again.' : e.message, 'err');
  }}
}}
document.getElementById('go').onclick = run;
</script></body></html>"""


def live_screen_page(token: str) -> str:
    """Live questions on the projector: the questions with their 'me too' counts, refreshed every 3 s.
    Nothing about who asked. Opens from the lecturer's Live questions page."""
    t = json.dumps(token).replace("</", "<\\/")      # (5 Nov) a crafted address can't close the script
    return """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Live questions · NoteSynth</title>
<style>
html,body{margin:0;min-height:100%;background:#0f1215;color:#f4f4f2;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif}
.top{display:flex;align-items:baseline;gap:18px;padding:3vh 4vw 1vh}
.cls{font-size:clamp(18px,2.6vw,34px);color:#b8c4ce}.live{font-size:clamp(14px,1.6vw,20px);color:#ff6b6b;font-weight:600}
.live:before{content:"";display:inline-block;width:.6em;height:.6em;border-radius:50%;background:#ff6b6b;margin-right:.45em;
  animation:p 1.6s infinite}@keyframes p{50%{opacity:.35}}
ol{list-style:none;margin:0;padding:1vh 4vw 6vh}
li{display:flex;gap:2.2vw;align-items:flex-start;padding:2.1vh 0;border-bottom:1px solid #262b31;
  font-size:clamp(20px,2.6vw,40px);line-height:1.35}
.n{flex:none;min-width:3.2em;text-align:center;font-weight:700;color:#0f1215;background:#e8ebee;border-radius:12px;
  padding:.15em .3em;font-size:.8em}
.n small{display:block;font-size:.45em;font-weight:600;letter-spacing:.04em;color:#4a515c}
.hid{color:#7f8792;font-style:italic}
li.done{opacity:.55}.ans{font-style:normal;font-size:.55em;color:#5fd3a6;vertical-align:middle}
#pulse{margin:0 4vw 1vh;padding:1.6vh 1.6vw;background:#1b2026;border-radius:12px;font-size:clamp(16px,1.8vw,26px)}
#pulse .bar{height:14px;border-radius:7px;background:#eb6834;overflow:hidden;margin:1vh 0}#pulse .bar i{display:block;height:100%;background:#3987e5}
.empty{padding:10vh 4vw;color:#8e96a0;font-size:clamp(18px,2.4vw,32px)}
#fs{position:fixed;top:16px;right:16px;background:#2f6690;color:#fff;border:0;border-radius:9px;padding:10px 16px;
  font-size:15px;cursor:pointer}:fullscreen #fs{display:none}
@media (prefers-reduced-motion:reduce){.live:before{animation:none}}
</style></head><body>
<button id="fs" title="Full screen (F)">&#x26F6; Full screen</button>
<div class="top"><div class="cls" id="cls">Live questions</div><div class="live" id="live">Live</div></div>
<div id="pulse" style="display:none"></div><ol id="list"></ol><div class="empty" id="empty">Questions will appear here. Students: open NoteSynth &rarr; Live questions.</div>
<script>
const TOKEN = """ + t + """;
const esc = s => s.replace(/[&<>]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
async function load() {
  try {
    const r = await fetch('/live-screen/' + encodeURIComponent(TOKEN) + '/data');
    if (!r.ok) throw 0;
    const d = await r.json();
    document.getElementById('cls').textContent = d.code + ' · ' + d.name;
    document.getElementById('live').style.display = d.live ? '' : 'none';
    const qs = d.questions || [];
    document.getElementById('empty').textContent = d.live
      ? 'Questions will appear here. Students: open NoteSynth → Live questions.'
      : 'This live session has ended. Its questions have been deleted.';
    document.getElementById('empty').style.display = qs.length ? 'none' : '';
    document.getElementById('list').innerHTML = qs.map(q =>
      '<li' + (q.answered ? ' class="done"' : '') + '><span class="n">' + q.votes + '<small>ME TOO</small></span>' + (q.flagged
        ? '<span class="hid">Hidden &middot; may contain inappropriate words</span>'
        : '<span>' + esc(q.text) + (q.answered ? ' <em class="ans">&#10003; answered</em>' : '') + '</span>') + '</li>').join('');
    const p = d.pulse, pe = document.getElementById('pulse');
    if (p) { const t = p.got + p.lost, g = t ? Math.round(100 * p.got / t) : 0;
      pe.style.display = ''; pe.innerHTML = '<b>' + esc(p.prompt) + '</b><div class="bar"><i style="width:' + g +
        '%"></i></div><span>' + p.got + ' got it &middot; ' + p.lost + ' lost</span>'; }
    else pe.style.display = 'none';
  } catch (e) {}
}
load(); setInterval(load, 3000);
const toggle = () => document.fullscreenElement ? document.exitFullscreen()
                                                 : document.documentElement.requestFullscreen().catch(()=>{});
document.getElementById('fs').onclick = toggle;
document.addEventListener('keydown', e => { if (e.key === 'f' || e.key === 'F') toggle(); });
</script></body></html>"""


def export_page(info: dict | None, error: str, ui_url: str) -> str:
    """The page behind the emailed data-download link."""
    if not info or not info.get("ok"):
        msg = error or ("This link has been used 3 times or is more than 7 days old." if info else "")
        body = (f"<h1>This download link doesn't work any more</h1><p>{html.escape(msg)}</p>"
                f"<p>You can ask for a new copy of your data in NoteSynth: Profile &amp; security &rarr; Download my "
                f"data.</p><p><a href=\"{html.escape(ui_url, quote=True)}\">Open NoteSynth</a></p>")
    else:
        left = info["downloads_left"]
        body = (f"<h1>Your NoteSynth data</h1><p>A ZIP file ({html.escape(info['size'])}) with your notes, photos, "
                f"files, personal notes, chats, questions, your classes' notes and your account details. Open "
                f"<b>Open me.html</b> inside it to read everything in your browser.</p>"
                f"<p>{left} download{'s' if left != 1 else ''} left on this link.</p>"
                f"<form method=\"post\"><button type=\"submit\">Download my data</button></form>"
                f"<p class=\"msg\">Keep this link to yourself - anyone with it can download your data.</p>")
    return (f"<!doctype html><html><head><meta charset=\"utf-8\"><meta name=\"viewport\" "
            f"content=\"width=device-width,initial-scale=1\"><meta name=\"robots\" content=\"noindex\">"
            f"<meta name=\"referrer\" content=\"no-referrer\"><title>Your NoteSynth data</title>"
            f"<style>{BASE_CSS}</style></head><body><div class=\"wrap\">{body}</div></body></html>")
