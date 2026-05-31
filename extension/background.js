// JobPilot Autofill — background service worker.
//
// Decodes the field map from a signed autofill token issued by the JobPilot
// app. The HMAC signature is verified server-side; the extension only reads the
// (base64) body to obtain the field values to fill. It does not hold the secret
// and cannot mint tokens.

function decodeTokenBody(token) {
  try {
    const body = token.split(".")[0];
    const padded = body.replace(/-/g, "+").replace(/_/g, "/");
    const json = atob(padded + "=".repeat((4 - (padded.length % 4)) % 4));
    return JSON.parse(json);
  } catch (e) {
    return null;
  }
}

chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (msg.type === "JOBPILOT_DECODE") {
    const payload = decodeTokenBody(msg.token);
    if (!payload || (payload.exp && payload.exp * 1000 < Date.now())) {
      sendResponse({ ok: false, error: "invalid or expired token" });
    } else {
      sendResponse({ ok: true, fields: payload.fields || {}, applyUrl: payload.apply_url });
    }
  }
  return true;
});
