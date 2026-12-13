// "Gerade am Rahmen", below the page of a plugin: links to what the plugin shows on the frame
// (`links` of the plugin in the state), each opening on the site of its source. Only here: the
// tablet has no browser. Which entries there are, the service decides. The page only hides an
// entry past its `until`, by the clock of the frame, as the display drops it by itself.
import { clock } from "../formats.js";
import { frameMoment, frameSeconds, momentText } from "../frame_time.js";
import { group, note, row, status } from "../parts.js";
import { pluginOf } from "../plugin_setting.js";
import { h } from "../render.js";
import { T } from "../texts.js";

const SAFE_ADDRESS = "https://";

// The links of a plugin that are still current, null if it offers none (off, no data part).
export function currentLinks(app, entry) {
  if (!entry || !Array.isArray(entry.links)) return null;
  const now = frameSeconds(app);
  return entry.links.filter(link => link.until === null || link.until > now);
}

// "14:05 Uhr" for today on the frame's clock, otherwise with the day.
function when(app, seconds) {
  const moment = frameMoment(app, seconds);
  const today = frameMoment(app, frameSeconds(app));
  const sameDay = moment.year === today.year && moment.month === today.month && moment.day === today.day;
  return sameDay ? T.timeOfDay({ time: clock(moment) }) : momentText(moment);
}

// The headline in its own direction and language. The line below it is a sentence of the page
// and runs its way: the name of the source in it stands in isolates (texts.js), so that in an
// Arabic frame the source is read first, also when its name is Latin.
function linkRow(app, link, index) {
  const title = h("bdi", { lang: link.language }, link.title);
  const subtitle = link.time === null ? link.source : h("span", null, T.linkLine({ source: link.source, when: when(app, link.time) }));
  // The service lets only https through. Anything else would stay a row without a link.
  const href = link.url.startsWith(SAFE_ADDRESS) ? link.url : null;
  return row({ key: `${index}:${link.url}`, title, subtitle, href, external: true, chevron: Boolean(href) });
}

function view(app, { id }) {
  const entry = pluginOf(app, id);
  const links = currentLinks(app, entry);
  if (links === null || links.length === 0) return [status({ text: T.pluginLinksEmpty })];
  return [
    group({ key: "links" }, links.map((link, index) => linkRow(app, link, index))),
    note(entry.status === "stale" ? T.pluginLinksStale : ""),
    note(T.pluginLinksHint),
  ];
}

export default {
  title: () => T.pluginLinks,
  view,
};
