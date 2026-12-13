// Which page a path of the address stands for. The six sections in their three groups.
// Every page names the pages below it itself (`child`).
import display from "./pages/display.js";
import general from "./pages/general.js";
import photos from "./pages/photos.js";
import slideshow from "./pages/slideshow.js";
import widgets from "./pages/widgets.js";
import wifi from "./pages/wifi.js";

export const SECTION_GROUPS = [
  [photos, slideshow],
  [display, widgets],
  [wifi, general],
];

const SECTIONS = new Map(SECTION_GROUPS.flat().map(section => [section.name, section]));

// Returns the pages along `path`, as far as they exist: [{page, params, path}]. A page is
// {title(app, params), view(app, params)} with optional `enter`, `leave` and
// `child(app, name, params)`, which returns {page, params} or null.
export function resolve(app, path) {
  const entries = [];
  let found = SECTIONS.has(path[0]) ? { page: SECTIONS.get(path[0]), params: {} } : null;
  for (let depth = 1; found; depth += 1) {
    entries.push({ ...found, path: path.slice(0, depth) });
    const { page, params } = found;
    found = depth < path.length && page.child ? page.child(app, path[depth], params) : null;
  }
  return entries;
}
