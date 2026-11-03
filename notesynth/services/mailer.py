"""
Sending email. One function, send(), and three modes (config.MAIL_MODE):

  outbox - no email server yet (this Mac): each email is saved as a .eml file in data/outbox. Double-click one to
           open it in Mail and follow its link. Nothing leaves the computer.
  smtp   - real email, for the deployed site. Set in .env:
               MAIL_MODE=smtp
               MAIL_FROM=NoteSynth <no-reply@your-domain>
               SMTP_HOST=mail.your-domain   SMTP_PORT=587   SMTP_SECURITY=starttls
               SMTP_USER=...                SMTP_PASSWORD=...
           Works with any provider that gives SMTP details (your cPanel hosting's email, Brevo, Mailgun, Gmail ...).
  off    - don't send (tests).
Emails have a plain-text and an HTML version (graphite look, matching the app).
"""
import html
import re
import smtplib
import ssl
import time
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

from .. import config

SENT = []          # (to, subject, text) of every email in this process - tests read it


def _html(title: str, body: str, button: str = "", link: str = "") -> str:
    btn = (f'<p style="margin:26px 0"><a href="{html.escape(link)}" style="background:#24272d;color:#ffffff;'
           f'text-decoration:none;padding:12px 22px;border-radius:8px;font-weight:600;display:inline-block">'
           f'{html.escape(button)}</a></p><p style="font-size:12px;color:#7b8089">Or paste this into your browser:<br>'
           f'<span style="word-break:break-all">{html.escape(link)}</span></p>') if link else ""
    paras = "".join(f'<p style="margin:0 0 12px">{html.escape(p)}</p>' for p in body.split("\n\n") if p.strip())
    return f"""<!doctype html><html><body style="margin:0;background:#eef0f2;font-family:-apple-system,Segoe UI,Helvetica,Arial,sans-serif;color:#24272d">
<div style="max-width:520px;margin:30px auto;background:#ffffff;border-radius:12px;overflow:hidden;border:1px solid #dfe2e6">
<div style="background:#24272d;color:#ffffff;padding:18px 26px;font-family:Georgia,serif;font-size:22px">NoteSynth</div>
<div style="padding:26px"><h2 style="margin:0 0 14px;font-family:Georgia,serif;font-weight:600">{html.escape(title)}</h2>
{paras}{btn}</div>
<div style="padding:14px 26px;background:#f6f7f8;font-size:12px;color:#7b8089">You're getting this because someone used this
email address on NoteSynth. If it wasn't you, you can ignore it.</div></div></body></html>"""


def send(to: str, subject: str, body: str, button: str = "", link: str = "") -> str:
    """Send one email. Returns where it went ('outbox:<file>', 'smtp', 'off')."""
    text = body + (f"\n\n{button}: {link}\n" if link else "\n")
    SENT.append((to, subject, text))
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = config.MAIL_FROM, to, subject
    msg["Date"], msg["Message-ID"] = formatdate(localtime=True), make_msgid(domain="notesynth")
    msg.set_content(text)
    msg.add_alternative(_html(subject, body, button, link), subtype="html")
    mode = config.MAIL_MODE
    if mode == "off":
        return "off"
    if mode == "smtp":
        if not config.SMTP_HOST:
            raise RuntimeError("MAIL_MODE is smtp but SMTP_HOST is not set in .env")
        if config.SMTP_SECURITY == "ssl":
            server = smtplib.SMTP_SSL(config.SMTP_HOST, config.SMTP_PORT, context=ssl.create_default_context(), timeout=20)
        else:
            server = smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=20)
            if config.SMTP_SECURITY == "starttls":
                server.starttls(context=ssl.create_default_context())
        with server:
            if config.SMTP_USER:
                server.login(config.SMTP_USER, config.SMTP_PASSWORD)
            server.send_message(msg)
        return "smtp"
    config.MAIL_OUTBOX.mkdir(parents=True, exist_ok=True)
    name = f"{time.strftime('%Y%m%d-%H%M%S')}-{re.sub(r'[^a-z0-9]+', '-', to.lower())[:40]}-{re.sub(r'[^a-z0-9]+', '-', subject.lower())[:30]}.eml"
    path = config.MAIL_OUTBOX / name
    path.write_bytes(bytes(msg))
    return f"outbox:{path}"
