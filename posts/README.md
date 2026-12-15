# Dispatch

How Project Genesis posts to X. Rules are in [decision D8 and D13](../research/decisions.md); voice and limits are in the [style guide](STYLE.md), which is also exactly what the drafting model is told.

## How it works

1. **Events** come from committed files: new decision-log entries, new bias-register entries, milestone tags (`m1-…`), and operator notes.
2. **Drafting** (can run unattended): Claude drafts post bodies as structured JSON. The system adds the label in front and one link to the exact commit at the end, so the model never writes links. An operator can instead write a post word for word (`note --verbatim`); it is marked as operator-written and goes through the same checks and approval.
3. **Review**: drafts sit in `posts/drafts/` as JSON and can be edited by hand. Automatic checks block hype words, hashtags, mentions, emoji, URLs in the text, the inhabitant's private name, and anything over 280 characters as X counts them. Mind or result language is flagged for the reviewer.
4. **Approval** (human only): `approve` shows the exact text and asks for confirmation. Editing a draft afterward voids the approval.
5. **Publishing** (human only): `publish` re-checks everything, refuses if the linked commit isn't pushed, and requires typing `post`. Run on a draft that isn't approved yet, it asks for approval first, so approving and posting in one sitting takes one command and still two confirmations. `approve` on its own is for approving ahead of time. Threads are posted as replies; a failure mid-thread resumes without double-posting.
6. **Archive**: every published post is copied into `posts/published/`, so the record survives independently of X.

## One-time setup

1. Create the project's X account. In the X developer console ([console.x.com](https://console.x.com)), create an app and set up **user authentication (OAuth 2.0)**:
   - permissions: **Read and write**;
   - type of app: **Web App, Automated App or Bot** (this gives you a client secret; **Native App** also works, without one);
   - callback URL: `http://127.0.0.1:48217/callback` (must match `x_redirect_uri` in [config.json](config.json));
   - website URL: the repository.
2. Store the app's OAuth 2.0 **Client ID** and **Client Secret** in the macOS Keychain (input is hidden):
   ```bash
   uv run genesis-dispatch credentials set x
   ```
3. Authorize the project account once. The command prints a link; open it in a browser logged in to X as the project account (a private window logged in only to that account is safest) and approve. The browser returns to `127.0.0.1` on this Mac, the tool checks which account was authorized, and stores only a refresh token in Keychain. If it was the wrong account, the token is revoked and nothing is stored.
   ```bash
   uv run genesis-dispatch credentials authorize x
   ```
   If the callback port is taken, change `x_redirect_uri` in config.json and in the app's settings to match. A non-loopback callback URL also works: the tool then asks you to paste the URL the browser ended up on.
4. Store an Anthropic API key, or export `ANTHROPIC_API_KEY` instead:
   ```bash
   uv run genesis-dispatch credentials set anthropic
   ```
5. Set `repo_url` and `x_handle` in [config.json](config.json). Before every publish, the tool confirms the authorized account is `x_handle` and refuses to post otherwise.
6. Profile photo and header are [profile.png](../observatory/brand/profile.png) and [header.png](../observatory/brand/header.png), drawn from the rung-0 tape by [make_images.py](../observatory/brand/make_images.py): a uniform tape, because nothing has happened yet. If the header is ever redrawn from a real run, announce it in a post with the run ID.

## Commands

```bash
uv run genesis-dispatch scan                  # events not yet drafted
uv run genesis-dispatch draft --all           # draft every pending event
uv run genesis-dispatch draft decision:D12    # draft one event
uv run genesis-dispatch note "text"           # draft from an operator note
uv run genesis-dispatch note --path substrate/ "text"      # link to that code instead of the README
uv run genesis-dispatch note --verbatim "hello, world"     # post exactly this text, no drafting model
uv run genesis-dispatch list                  # all drafts and their status
uv run genesis-dispatch show <draft-id>       # exact text, character counts, checks
uv run genesis-dispatch approve <draft-id>
uv run genesis-dispatch reject <draft-id>
uv run genesis-dispatch publish <draft-id>     # approves first if needed, then asks you to type 'post'
uv run genesis-dispatch credentials authorize x
uv run genesis-dispatch credentials status
```

## Costs

- Drafting: one Claude Opus 5.5 call per event.
- Posting: X's API is pay-per-use. Each publish also makes one account check (`users/me`) before posting. At the time of writing, third-party sources put it at about $0.015 per post, or $0.20 for a post containing a link; check X's own pricing page. Each thread carries one link, on its last post.

## Post ideas

Topics waiting for their moment are kept in [ideas.md](ideas.md).
