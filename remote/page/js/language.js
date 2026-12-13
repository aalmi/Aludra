// The page speaks the language of the frame (`context.language` of the state. Before there is
// a state, the one GET /api/v2/pairing names), not that of the phone. A change is followed
// while the page is open: the texts are loaded and the page is drawn anew.
import { languageWanted, useCountry, useLanguage } from "./texts.js";
import { TIMING } from "./timing.js";

const last = { code: "", at: 0 };

// Follows the frame to `code` and `country` (either may be missing).
export function followLanguage(app, code, country) {
  if (typeof country === "string") useCountry(country);
  if (typeof code !== "string" || !code || code === languageWanted()) return;
  if (last.code === code && Date.now() - last.at < TIMING.textsRetry) return;
  Object.assign(last, { code, at: Date.now() });
  useLanguage(code).then(app.render, app.render);
}
