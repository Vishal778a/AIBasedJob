// JobPilot Autofill — content script.
//
// Fills detected form inputs from a field map provided by the JobPilot app.
// IMPORTANT: this script never submits the form. The user reviews the filled
// values and clicks the site's own submit button (Requirement 6.4).

const FIELD_ALIASES = {
  full_name: ["name", "full_name", "fullname", "your-name", "candidate_name"],
  first_name: ["first_name", "firstname", "given-name"],
  last_name: ["last_name", "lastname", "surname", "family-name"],
  email: ["email", "email_address", "e-mail"],
  phone: ["phone", "phone_number", "mobile", "tel"],
  location: ["location", "city", "current_location", "address"],
  linkedin: ["linkedin", "linkedin_url"],
  cover_letter: ["cover_letter", "coverletter", "message", "letter"],
};

function findInput(canonicalKey) {
  const aliases = FIELD_ALIASES[canonicalKey] || [canonicalKey];
  for (const alias of aliases) {
    const el =
      document.querySelector(`input[name*="${alias}" i]`) ||
      document.querySelector(`textarea[name*="${alias}" i]`) ||
      document.querySelector(`input[id*="${alias}" i]`) ||
      document.querySelector(`textarea[id*="${alias}" i]`);
    if (el) return el;
  }
  return null;
}

function fillFields(fields) {
  let filled = 0;
  for (const [key, value] of Object.entries(fields)) {
    const el = findInput(key);
    if (el) {
      el.value = value;
      el.dispatchEvent(new Event("input", { bubbles: true }));
      el.style.outline = "2px solid #4f8cff";
      filled += 1;
    }
  }
  return filled;
}

chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (msg.type === "JOBPILOT_AUTOFILL") {
    const filled = fillFields(msg.fields || {});
    sendResponse({ filled });
  }
  return true;
});
