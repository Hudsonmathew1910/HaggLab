# Haggi in Instagram DMs

Status: **MVP, tested offline, switched off.** It has never been connected to Meta and has never sent a real message.
Go-live needs the approvals listed under "Before go-live".

## How it works

```
DM to @hagglab.tech
  -> Meta webhook: POST /api/instagram/webhook/    signature checked, message stored, 200 returned at once
  -> background worker (apps/instagram/service.py)  safety checks, limits, lead questions, handoff
  -> assistant.answer() (apps/assistant)            the same Haggi, content and AI keys as the website
  -> safety.py                                      hides client names, plain links, splits long replies
  -> client.py                                      Meta Send API (dry run unless INSTAGRAM_SEND_LIVE is on)
```

### Why it calls `assistant.answer()` directly (option B)

| | A: call `/api/assistant/` | **B: shared function (chosen)** | C: separate service |
|---|---|---|---|
| Sessions | Built around browser cookies and CSRF | Each caller passes its own history | Needs its own store |
| Rate limit | Every DM would share the server's one IP | Per Instagram user | Two systems to keep in step |
| Server | Uses 2 of the 4 threads per message | One background thread | A second app in 256 MB of RAM |
| Security | No new secrets | No new secrets | A new internal API key to protect |
| Rollback | Easy | One switch | Two deployments |

`answer()` was already independent of the website. It gained two optional inputs, `extra_rules` and `clean`; the website
does not use them, so its behaviour is unchanged.

### What Haggi does in a DM

- Says it is an AI assistant in its first reply, and shows a "Talk to a human" button.
- Never sends passwords, codes or card numbers it recognises to the AI.
- Stops when: the visitor asks for a person, says "stop", someone replies from the Instagram app, or an admin uses
  **Take over**. To restart it: **Admin > Instagram DMs > Conversations > Give back to Haggi**.
- Names Hudson Mathew as founder and owner, only when asked who founded or owns HaggLab, or when someone asks to speak to
  the founder. This is Instagram only: the website's Haggi still names nobody.
- Keeps Fiverr visitors on Fiverr. They never see the direct form or the lead questions.
- After answering a buying question, offers 3 lead questions (problem, timeline, budget). The summary is saved under
  **Instagram leads** and emailed to `OWNER_EMAIL`.
- Replies only within 24 hours of the message. No message tag is ever sent.

### Limits

| Limit | Value | Where |
|---|---|---|
| AI calls for Instagram | 80 a day, inside the site's 300 | `INSTAGRAM_AI_DAILY_CAP` |
| Messages per Instagram user | 30 an hour | `INSTAGRAM_HOURLY_LIMIT` |
| Chat text kept | cleared after 24 quiet hours | `instagram_cleanup` |
| Chat record kept | 30 quiet days | `INSTAGRAM_CHAT_DAYS` |
| Leads kept | 180 days | `INSTAGRAM_LEAD_DAYS` |

Retention only happens if `instagram_cleanup` runs every day.

## Run and test locally (Git Bash, from `tenet/`)

```bash
export NEON_DB_HOST=                                   # use the local database, not live Neon
../venv/Scripts/python manage.py migrate
../venv/Scripts/python manage.py test apps.instagram   # offline, AI and Meta mocked
../venv/Scripts/python manage.py instagram_simulate "How much is a chatbot?" "Yes" "Too many repeat questions"
```

`instagram_simulate` uses the real AI keys in `.env`, but sends nothing to Instagram, emails nobody and saves nothing.

## Environment variables (names only)

`INSTAGRAM_SEND_LIVE`, `INSTAGRAM_APP_SECRET`, `INSTAGRAM_VERIFY_TOKEN`, `INSTAGRAM_ACCESS_TOKEN`,
`INSTAGRAM_ACCOUNT_ID`, `INSTAGRAM_API_VERSION`, `INSTAGRAM_AI_DAILY_CAP`

## Meta Developer setup checklist

Meta changes its screens often, so follow the current wording on developers.facebook.com where it differs.

1. Make sure @hagglab.tech is a **professional** account (Business or Creator).
2. In the Instagram app, allow access to messages for connected tools (Settings > Messages).
3. The app uses **API setup with Unified login** (checked in Meta's docs on 2026-12-15). Permissions: `instagram_basic`
   and `instagram_manage_messages`. API host: `graph.facebook.com`.
4. Add @hagglab.tech to the app and generate its token.
5. Put the **Meta app secret** (App settings > Basic; not an "Instagram app secret"), access token and Instagram
   professional account ID in the server's environment. Never paste them into a chat or an email.
6. Choose a long random verify token and add it too.
7. Set the webhook address to `https://hagglab.alwaysdata.net/api/instagram/webhook/` with that verify token.
8. Subscribe to `messages` and `messaging_postbacks`. Meta's field table says echoes, which tell Haggi that a person
   has replied, come inside `messages` on this route; confirm it in the dry-run test.
9. Add the privacy policy address: `https://hagglab.alwaysdata.net/privacy/`.
10. **Publish the app before relying on it for the public.** Meta: "Your app must be published, regardless of app review
    status, to receive webhooks." In practice a tester's DMs did arrive while it was unpublished (2026-12-15). Without App
    Review, Meta limits webhooks to people with a role on the app, so the public may need Advanced Access.
11. Check when the access token expires and set a reminder to renew it. This MVP does not renew it.

Replies go to `POST https://graph.facebook.com/<version>/<INSTAGRAM_ACCOUNT_ID>/messages`. Meta documents this address for
private replies on every login setup; its ordinary-message page only shows the Facebook Page form (`/me/messages`). The
controlled live test is what confirms it, and the reply buttons, for Unified login.

## No answer to a DM?

The site's log (`~/admin/logs/sites/`) has one line per delivery, without IDs or message text:

| Log line | Meaning |
|---|---|
| nothing at all | Meta did not call us: app not published, account not subscribed, or message access off |
| `signature=wrong` | `INSTAGRAM_APP_SECRET` is not this app's secret |
| `signature=missing` or `no_secret_set` | not a Meta request, or the site has no secret (restart after adding it) |
| `account_match=no` | `INSTAGRAM_ACCOUNT_ID` differs from Meta's `entry.id`. Meta's sample **Test** may also show this |
| `setting=missing`, `off` or `assistant_off` | a Site setting is off |
| `results={'stored': 1}` | received; the reply is made within seconds |
| `reply failed ... HTTP 400 code 190` | Meta refused the reply; the numbers are Meta's error code and subcode. Not retried |

`instagram_process` normally says **0 handled**, because the website answers new messages itself. Its second line shows
what arrived in the last 24 hours, for example `1 done (dry run)`.

## Before go-live

- [x] Privacy wording below approved (2026-12-14)
- [ ] Deploy approved; `migrate` run on the live database
- [ ] Two AlwaysData scheduled tasks: `instagram_process` every 5 minutes, `instagram_cleanup` daily
- [ ] `INSTAGRAM_*` values added on the server, with `INSTAGRAM_SEND_LIVE=False`
- [ ] Webhook verified; a test DM shows as "dry run"
- [ ] Dry-run chats deleted in **Admin > Conversations**. Otherwise Haggi believes those people already saw its "I'm an AI
      assistant" message, and leaves it out of the first real reply
- [ ] `INSTAGRAM_SEND_LIVE=True` in the site **and** the `instagram_process` task, site restarted, then tested from a personal Instagram account, including "Talk to a human", a manual
      reply from the app, and a Fiverr message
- [ ] Go-live approved

## Switch it off

- **At once, no deploy:** Admin > Site settings > `instagram_haggi_enabled` = `off` (or delete it). New DMs are not
  stored or answered, and waiting ones are dropped. The website's Haggi keeps working.
- **Everything:** `assistant_enabled` = `off` stops both.
- **Full rollback:** set `INSTAGRAM_SEND_LIVE=False`, remove the webhook in Meta, and revoke the access token.

## Privacy wording: approved 2026-12-14

Both texts are in `templates/pages/privacy.html`. The first shows once this branch is deployed. The Instagram section shows
only while `instagram_haggi_enabled` is on.

**Section 5, replace the Gemini and Heros item.** The current text says Haggi's messages are not in our database. They are:
website sessions are stored there.

> **Google Gemini** (Google) and **Heros**: produce the answers on the Try it pages and in Haggi, our AI chat assistant.
> They receive the text you type there. Haggi keeps your last few messages in your website session, which is stored in our
> database so the chat can continue as you move between pages. Sessions expire after 2 weeks, and we delete expired
> sessions regularly.

**New section, "Instagram messages":**

> If you message us on Instagram, Haggi, our AI assistant, may reply first. You can ask for a person at any time. Meta
> delivers the messages under its own terms. The text of your message is sent to our AI providers (Google Gemini and Heros)
> to write the reply. We store an Instagram ID for your account so we can reply, and your last few messages. We clear the
> message text after 24 hours without a new message, and delete the chat record after 30 days.
>
> If you ask for a person, or choose to share your project, we save a short summary with your Instagram username and your
> recent questions, and email it to our team. We keep it for up to 180 days. Please do not send passwords, payment details
> or ID numbers. To have your messages or summary deleted, ask us in the same chat or through the Start a project form.

**Schedule `instagram_cleanup` (which also runs `clearsessions`) on the same day this branch is deployed**: the first text
promises it, even while Instagram is off. The summary email stays
in the inbox until someone deletes it, so delete those on the same 180-day schedule.

## Known limits

- Comment replies are not built. Meta allows one private reply per comment within 7 days; it would be a new event type in
  `hook.py` and a separate switch.
- If both AI providers are slow, one message can hold up the next for a minute or more. Messages are answered one by one.
- Client names are blocked by pattern, plus a check for spaced-out spellings. Review the first real chats.
- Haggi's English trigger words ("human", "stop", "WhatsApp") do not cover other languages. The "Talk to a human" button
  always works.
- A reply that fails while sending is not retried, to avoid double replies. Check for `failed` in the server log.
