// The question for the language of the frame at its first start (`language.ask` of the state):
// asked before anything else once a page is open and the frame says so, with every language by
// its own name. The answer becomes the setting. The frame may ask on its own screen as well, and
// whichever is answered first decides (a question still open here then closes).
import { post } from "./api.js";
import { T } from "./texts.js";

const SETTINGS = "/api/v2/settings";
// `open`: the question stands here. `failedAt`: the state shown when an answer did not get
// through, asked again with a newer one.
const local = { open: false, failedAt: null };

const asking = app => Boolean(app.state && app.state.language && app.state.language.ask);

// The languages as the box offers them: each name in its own language and direction.
const languageOptions = app =>
  app.state.language.available.map(entry => ({ value: entry.code, label: entry.name, lang: entry.code, dir: entry.direction === "rtl" ? "rtl" : "ltr" }));

async function ask(app) {
  local.open = true;
  const chosen = await app.overlay.choose({ title: T.languageQuestion, text: T.languageQuestionText, options: languageOptions(app) });
  local.open = false;
  if (!chosen || !asking(app)) return;
  const ticket = app.connection.ticket();
  try {
    await app.connection.adopt(await post(SETTINGS, { language: chosen }), ticket);
  } catch (error) {
    local.failedAt = app.state;
    throw error;
  }
}

export function offerLanguage(app) {
  if (local.open && !asking(app)) app.overlay.close(false);
  const again = local.failedAt === null || local.failedAt !== app.state;
  if (!asking(app) || local.open || !again || app.overlay.isOpen()) return;
  local.failedAt = null;
  app.run("language-question", () => ask(app));
}
