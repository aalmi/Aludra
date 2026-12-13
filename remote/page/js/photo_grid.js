// The grid of the photos in the device. It looks after its own elements: with thousands of
// photos a tap must only touch the tile it means, and a thumbnail is fetched when its tile
// comes near the visible part (the service makes thumbnails on demand).
import { icon } from "./icons.js";
import { patch } from "./render.js";
import { TIMING } from "./timing.js";

const KEY_LENGTH = 16;

// The part of a photo's id that stays while the file stays.
export const photoKey = photo => photo.id.slice(0, KEY_LENGTH);

const thumbnail = photo => `/api/v2/photos/${photo.id}/image?size=thumb`;

function load(entries, observer) {
  for (const entry of entries) {
    if (!entry.isIntersecting) continue;
    entry.target.src = entry.target.wanted;
    observer.unobserve(entry.target);
  }
}

function createTile(grid, photo) {
  const button = document.createElement("button");
  const image = document.createElement("img");
  button.type = "button";
  button.className = "photo";
  button.photoKey = photoKey(photo);
  button.onclick = () => grid.ontoggle(button.photoKey);
  image.alt = "";
  image.decoding = "async";
  button.appendChild(image);
  button.appendChild(grid.check.cloneNode(true));
  button.image = image;
  return button;
}

// Points a tile at a photo. The picture is fetched once the tile is near the visible part.
function showPhoto(grid, button, photo, name) {
  button.setAttribute("aria-label", name);
  if (button.photoId === photo.id) return;
  button.photoId = photo.id;
  button.image.wanted = thumbnail(photo);
  if (button.image.hasAttribute("src")) button.image.src = button.image.wanted;
  else grid.observer.observe(button.image);
}

function prepare(scroller) {
  const holder = document.createElement("span");
  patch(holder, [icon("photoCheck")]);
  const observer = new IntersectionObserver(load, { root: scroller, rootMargin: TIMING.lazyMargin });
  return { scroller, tiles: new Map(), shown: null, check: holder.firstChild, observer, ontoggle: null };
}

// The grid shown last. Its tiles are used again when the page comes back (from captioning the
// selection): made anew, every picture would be fetched and drawn once more and the grid flash.
let last = null;

// The grid for a new element of the page: the one before, to be arranged in this element.
function gridFor(node) {
  const scroller = node.closest(".scroll");
  if (last === null || last.scroller !== scroller) last = prepare(scroller);
  last.shown = null;
  return last;
}

// Puts the tiles in the order of `photos`. Tiles of photos that stay are kept, and those
// already in their place are not touched (a moved tile leaves the document for a moment and
// Safari draws its picture anew).
function arrange(node, grid, photos, label) {
  if (photos === grid.shown) return;
  grid.shown = photos;
  const kept = new Map();
  for (const photo of photos) kept.set(photoKey(photo), grid.tiles.get(photoKey(photo)) || createTile(grid, photo));
  for (const [key, button] of grid.tiles) {
    if (kept.get(key) === button) continue;
    grid.observer.unobserve(button.image);
    button.remove();
  }
  let cursor = node.firstChild;
  photos.forEach((photo, index) => {
    const button = kept.get(photoKey(photo));
    showPhoto(grid, button, photo, label(photo, index));
    if (button === cursor) cursor = cursor.nextSibling;
    else node.insertBefore(button, cursor);
  });
  grid.tiles = kept;
}

// Makes the grid in `node` show `photos` (drawn anew only for another list). `selected` holds
// the keys of the chosen ones, `label(photo, index)` names a photo for screen readers,
// `ontoggle(key)` is told a tap.
export function syncGrid(node, { photos, selected, label, ontoggle }) {
  if (!node.grid) node.grid = gridFor(node);
  const grid = node.grid;
  grid.ontoggle = ontoggle;
  arrange(node, grid, photos, label);
  for (const [key, button] of grid.tiles) {
    const pressed = selected.has(key);
    if (button.pressed === pressed) continue;
    button.pressed = pressed;
    button.setAttribute("aria-pressed", String(pressed));
  }
}
