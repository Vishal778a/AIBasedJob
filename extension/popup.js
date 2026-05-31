// JobPilot Autofill — popup logic.

const statusEl = document.getElementById("status");

document.getElementById("fill").addEventListener("click", async () => {
  const token = document.getElementById("token").value.trim();
  if (!token) {
    statusEl.textContent = "Please paste a token.";
    return;
  }

  chrome.runtime.sendMessage({ type: "JOBPILOT_DECODE", token }, (decoded) => {
    if (!decoded || !decoded.ok) {
      statusEl.textContent = "Token error: " + ((decoded && decoded.error) || "unknown");
      return;
    }
    chrome.tabs.query({ active: true, currentWindow: true }, (tabs) => {
      chrome.tabs.sendMessage(
        tabs[0].id,
        { type: "JOBPILOT_AUTOFILL", fields: decoded.fields },
        (resp) => {
          const n = resp ? resp.filled : 0;
          statusEl.textContent = `Filled ${n} field(s). Review and submit yourself.`;
        }
      );
    });
  });
});
