// Start of the page for phone and computer: settings of the frame and its photos, all through
// API version 2 of the service (docs/architecture.md). Layout of the code: remote/README.md.
import { createApp } from "./app.js";
import { pairByLink } from "./pairing.js";
import { rememberedLanguage, SOURCE, useLanguage } from "./texts.js";

// The page starts in the language it showed last (the frame's, as far as this browser knows),
// German the first time. The state or the pairing tell the language of the frame (language.js).
function start() {
  const root = document.getElementById("app");
  const tokens = getComputedStyle(document.documentElement);
  const metric = name => parseFloat(tokens.getPropertyValue(name));
  const app = createApp(root, { narrowBelow: metric("--narrow-below"), largeTitleScrolled: metric("--large-title-scrolled") });
  listen(app);
  // Tells guard.js that the scripts run, and the tests when a state has been drawn.
  window.aludra = app;
  app.render();
  // Opened by the QR code of the frame, the page is paired first: asking for the state before
  // would make the frame show a code nobody needs.
  pairByLink(app, app.linkToken).then(() => app.connection.start());
}

function listen(app) {
  // Without a listener for touches Safari on iOS shows no pressed state (:active).
  document.addEventListener("touchstart", () => {}, { passive: true });
  // Escape goes one page back. In a question it stands for "Abbrechen".
  document.addEventListener("keydown", event => {
    if (event.key !== "Escape") return;
    if (app.overlay.isOpen()) {
      if (app.overlay.isQuestion()) app.overlay.close(false);
    } else if (app.navigation.path.length > (app.narrow ? 0 : 1)) {
      app.back();
    }
  });
  // What was measured with the stand-in font (the label of the back button) is measured again.
  if (document.fonts) document.fonts.addEventListener("loadingdone", app.render);
}

// Without its texts the page cannot say anything: the frame is out of reach, and guard.js says so
// and loads the page anew once it answers.
useLanguage(rememberedLanguage() || SOURCE)
  .catch(() => useLanguage(SOURCE))
  .then(start, () => window.aludraUnreachable());
