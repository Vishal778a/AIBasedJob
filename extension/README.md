# JobPilot Autofill (browser extension)

A Manifest V3 extension that powers **Tier 2 (assisted apply)** of the JobPilot
apply engine. When you apply to a job on an external board, JobPilot generates a
**signed, short-lived autofill token** containing the field values mapped from
your profile. This extension fills those values into the page's form.

## Key principle: you submit, not the bot

The extension **never submits** an application. It only fills detected inputs and
highlights them; you review the values and click the site's own submit button.
This keeps the flow compliant with external sites' terms of service
(Requirement 6.4).

## How it works

1. In JobPilot, apply to an external (Tier 2) job → you receive an autofill
   token (HMAC-signed by the server, with an expiry).
2. Open the extension popup on the application page and paste the token.
3. `background.js` decodes the token body (the signature is verified
   server-side; the extension never holds the secret) and checks the expiry.
4. `content.js` maps the fields to inputs on the page and fills them.

## Load it locally (Chrome/Edge)

1. Visit `chrome://extensions`, enable **Developer mode**.
2. **Load unpacked** → select this `extension/` folder.
3. Generate a token via the JobPilot API/CLI Tier-2 apply flow and paste it.

## Files

| File | Purpose |
|------|---------|
| `manifest.json` | MV3 manifest |
| `background.js` | decodes/validates the autofill token |
| `content.js` | fills form inputs (never submits) |
| `popup.html` / `popup.js` | paste a token and trigger fill |
