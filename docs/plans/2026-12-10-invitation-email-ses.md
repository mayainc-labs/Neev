# Plan: invitation email from Neev's own domain (Amazon SES)

Status: approved 2026-12-10. Part 1 done. Gmail SMTP until there is a domain (decided 2026-12-10).
Date: 2026-12-10
Follows: `2026-12-09-platform-onboarding.md` ("Not ready yet": email from Neev's own domain)

## Problem

Today the backend asks Clerk to send its invitation email (`invitations.send_email`). This has four problems:

1. The email comes from Clerk. It does not say which business invited the person, who invited them, or the role.
2. Clerk refuses an invitation for an email that already has an account. A person who is already in one business
   gets no email when a second business invites them.
3. A failure is only written to the log. The director does not know that the email did not go.
4. Later work also needs email (approvals, reports, password-free notices). Clerk cannot send these.

## What we know about the AWS account (checked 2026-12-10)

- No domain and no Route 53 hosted zone. The dev site uses `52-62-5-124.sslip.io`.
- SES in `ap-southeast-2` is in the **sandbox**: 200 emails each day, 1 each second, and only to verified addresses.
- No SES identities.

## Design

### Two parts of an invitation

- **Clerk still controls who can sign up.** Sign-up is "Restricted", so a new person needs a Clerk invitation.
  The backend creates it with `notify: false`. Clerk then sends nothing and returns the invitation `url`.
- **Neev sends the email through SES**, with Neev's words and the right link:
  - a person without an account gets the Clerk invitation `url` (sign up, then `/welcome`);
  - a person with an account gets `https://<app>/welcome`.

### Email port (`app/core/email.py`)

- `Mailer` protocol with `send(to, subject, text, html)`.
- `SesMailer`: `boto3` `sesv2.send_email`, with a configuration set. It uses the server's IAM role, not keys.
- `LogMailer`: for local development and tests. It writes the email to the log and keeps it in memory for tests.
- Settings: `EMAIL_BACKEND` (`log` | `ses`), `EMAIL_FROM` (for example `Neev <no-reply@mail.<domain>>`),
  `EMAIL_REPLY_TO`, `SES_CONFIGURATION_SET`.
- The platform module uses the port. No other module calls SES.

### When the email goes

- The email goes **after the commit**, in the same request. If the database transaction fails, no email goes.
  (Changed during part 1: not a background task. The director sees the result at once, and a test can check it.)
- New columns on `plat_invitations`: `email_status` (`not_sent` | `sent` | `failed`), `email_at` (the last try),
  `email_error` (short text). A new migration adds them.
- The Team and Platform screens show the status. "Send again" is a new action (`POST /invitations/{id}/send`),
  limited to 1 time each minute for each invitation.
- The link in the screen ("Copy link") stays, for WhatsApp.

### Templates

- Plain text and simple HTML, in English. Kept in `app/modules/platform/email_templates.py`.
- Team invitation: "Pankaj Nehra invited you to BricksPrime Khushi as Accountant", the button, the expiry date,
  and "If you did not expect this email, ignore it."
- Director invitation: "You are invited to register your business on Neev."
- No tracking pixels and no link tracking.

### SES and DNS

- Send from a subdomain, for example `mail.<domain>`, so that the main domain's reputation stays apart.
- Easy DKIM (3 CNAME records), custom MAIL FROM (`bounce.mail.<domain>`: MX and SPF records), and DMARC
  (`_dmarc.<domain>` TXT, start with `p=none`).
- A configuration set `neev-dev` that sends bounce and complaint events to CloudWatch. The SES account-level
  suppression list stays on.
- Ask AWS for **production access** (leave the sandbox). AWS reviews the request, usually in about one day.
- `infra/aws/dev.yaml` gets the `AWS::SES::EmailIdentity`, the configuration set, and an IAM statement for the
  server role: `ses:SendEmail` on that identity only, with the condition `ses:FromAddress`.
- If the domain is in Route 53, the stack also makes the DNS records. If not, the plan lists the records to add
  at the registrar.

## Tests

- An invitation sends one email after the commit, with the right link for a new person and for a person with an
  account.
- A rolled-back invitation sends no email.
- A mailer failure sets `email_status = failed`, and the API call still succeeds.
- "Send again" works, and a second request in the same minute is refused.
- The Clerk call uses `notify: false`, and its `url` goes into the email.
- Frontend: the status and "Send again" in the Team and Platform screens.

## Parts and their order

1. Email port, `LogMailer`, settings, templates, the migration, background sending, "Send again", tests.
   This part needs no domain. Local development shows the emails in the log.
2. Domain and SES identity, DNS records, configuration set, IAM: needs the domain decision.
3. SES production access request (manual, in the AWS console, by the account owner).
4. Deploy with `EMAIL_BACKEND=ses` and `EMAIL_FROM`, then a real test: invite a new person and a person with an
   account.

## The sender until there is a domain (decided 2026-12-10)

There is no domain yet, so Neev sends through **Gmail SMTP** with an app password (`EMAIL_BACKEND=smtp`). It is
free, Google allows about 500 emails each day, and the emails usually reach the inbox because Google sends them.

- `SmtpMailer` in `app/core/email.py`: STARTTLS on port 587, then sign-in, then one message with text and HTML.
  A refused sign-in gives a short error without the password or the server's full answer.
- Limits: the sender is a Gmail address, and Google can stop an account that sends much automated email.
  Parts 2–4 (SES and a domain) stay the plan for production.

Steps for dev (the account owner does steps 1–3; a person, not Claude, handles the password):

1. Make a Gmail account for Neev, and turn on 2-Step Verification.
2. Make an app password (Google account → Security → App passwords).
3. Add the SSM parameter `/neev/dev/SMTP_PASSWORD` as a **SecureString** with the app password.
4. Add `/neev/dev/EMAIL_BACKEND` = `smtp` and `/neev/dev/SMTP_USER` = the Gmail address.
5. Merge and deploy. Then invite a test address, and check the inbox and the status on the screen.

## Decision needed

**Which domain?** SES cannot send from `sslip.io`.

- Buy a domain in Route 53 (for example a `.in` or `.com` name, about USD 10–15 each year). The stack can then make
  every DNS record.
- Use a domain that you already have at another registrar. You add about 6 DNS records there.

## Cost

SES: USD 0.10 for each 1,000 emails. The domain: about USD 10–15 each year.

## Not in this plan

- Email for approvals, reports, and other notices (they will use the same port).
- Hindi and other languages.
- An inbox for replies (`EMAIL_REPLY_TO` can point to a person's address).
