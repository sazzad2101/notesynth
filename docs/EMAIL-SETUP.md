# Email setup (confirm your email, forgot password)

NoteSynth sends two kinds of email:

| Email | When | Link works for |
|---|---|---|
| Confirm your email | right after creating an account (and "Send again") | 3 days |
| Reset your password | "Forgot password?" on the sign-in page | 1 hour, once |

Setting a new password (reset, or **Profile & security → Change password**) signs the account out on every
other device. Only a SHA-256 hash of each link is stored, at most 3 emails of each kind per account per hour,
and "Forgot password?" gives the same reply whether or not the address has an account.

## On this Mac (now) - no email server

Nothing to set. Each email is saved as a file in `data/outbox/` (double-click to open it in Mail).
START-NOTESYNTH also shows the link on the page (yellow "Testing on this computer" box) so you can test the
whole flow. SHARE-WITH-A-FRIEND turns that box off on purpose: while others can reach the app, showing the link
would let anyone reset anyone's password.

## On the real server - connect an email account

1. Create a mailbox for the domain, e.g. `no-reply@your-domain.com`. Your Namecheap cPanel plan can do this
   (cPanel → Email Accounts), or use a sending service (Brevo, Mailgun, Amazon SES).
2. Find its SMTP details. In cPanel: Email Accounts → Connect Devices → "Outgoing Server" (usually
   `mail.your-domain.com`, port 465 with SSL).
3. Put these in the server's `.env`:

```
MAIL_MODE=smtp
MAIL_FROM=NoteSynth <no-reply@your-domain.com>
SMTP_HOST=mail.your-domain.com
SMTP_PORT=465
SMTP_SECURITY=ssl          # or: SMTP_PORT=587 + SMTP_SECURITY=starttls
SMTP_USER=no-reply@your-domain.com
SMTP_PASSWORD=the-mailbox-password
REQUIRE_EMAIL_VERIFICATION=true
UI_URL=https://your-domain.com
```

4. Do **not** set `NOTESYNTH_DEV_EMAIL_LINKS` on the server.
5. Add SPF and DKIM records for the domain (cPanel → Email Deliverability → "Repair"), or the emails land in spam.

`REQUIRE_EMAIL_VERIFICATION=true` means a new account can't sign in until it clicks the confirmation link
(sign-in then offers "Send the confirmation link again"). Accounts that existed before stay confirmed.
`UI_URL` is the address the links in the emails point to.

## Where it lives in the code

- `notesynth/services/mailer.py` - sends (outbox / smtp / off), plain text + graphite HTML version
- `notesynth/services/accountmail.py` - the links: issue, check, use; change password
- `notesynth/services/avatars.py` - profile pictures (cropped to 256 x 256, EXIF dropped)
- `notesynth/ui/account.py` - Forgot password, Choose a new password, Check your email, the "Confirm your email" banner
- `notesynth/ui/landing.py` + `ui/components/landing/index.html` - the home page
- `tests/test_accountmail.py` - the tests
