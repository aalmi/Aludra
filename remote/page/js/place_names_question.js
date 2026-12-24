// The question whether positions of photos may go to the map service for place names
// (`slideshow.place_names.ask` of the state): asked once a page is open and the frame says
// so. Either answer is a decision the frame keeps. A tap beside the box counts as "no". The
// frame may ask on its own screen as well: whichever is answered first decides, and a question
// still open here closes when the frame no longer asks.
import { post } from "./api.js";
import { T } from "./texts.js";

const SETTINGS = "/api/v2/settings";
// `open`: the question stands here. `answered`: the frame took an answer from this page.
// `failedAt`: the state shown when an answer did not get through, asked again with a newer one.
const local = { open: false, answered: false, failedAt: null };

const asking = app => Boolean(app.state && app.state.slideshow.place_names.ask);

async function ask(app) {
  const question = { title: T.placeNamesQuestion, text: T.placeNamesQuestionText, confirm: T.placeNamesAllow, cancel: T.placeNamesDeny, destructive: false };
  local.open = true;
  const allowed = await app.overlay.ask(question);
  local.open = false;
  // Decided at the frame meanwhile (the box was closed for that, or the state telling it is
  // still on its way): the decision stands.
  if (asking(app)) await app.connection.refresh();
  if (!asking(app)) return;
  const ticket = app.connection.ticket();
  try {
    await app.connection.adopt(await post(SETTINGS, { place_names: allowed }), ticket);
    local.answered = true;
  } catch (error) {
    local.failedAt = app.state;
    throw error;
  }
}

export function offerPlaceNames(app) {
  if (local.open && !asking(app)) app.overlay.close(false);
  const again = local.failedAt === null || local.failedAt !== app.state;
  if (!asking(app) || local.open || local.answered || !again || app.overlay.isOpen()) return;
  local.failedAt = null;
  app.run("place-names-question", () => ask(app));
}
