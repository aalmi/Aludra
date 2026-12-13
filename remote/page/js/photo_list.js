// The photos kept in the device, read from `GET /api/v2/photos` page by page. The list of the
// service begins with them, so reading stops at the first photo of
// the card. It is read again when `slideshow.photos.revision` is another one.
import { get } from "./api.js";
import { TIMING } from "./timing.js";

const INTERNAL = "internal";

// Reads the photos kept in the device. `expected`: how many the state says it holds.
async function read(expected) {
  const photos = [];
  for (let offset = 0; ; offset += TIMING.photoPageSize) {
    const page = await get(`/api/v2/photos?offset=${offset}&limit=${TIMING.photoPageSize}`);
    const own = page.photos.filter(photo => photo.source === INTERNAL);
    photos.push(...own);
    const last = own.length < page.photos.length || offset + TIMING.photoPageSize >= page.total;
    if (last || photos.length >= expected) return photos;
  }
}

export function createPhotoList(app) {
  // `photos`: [{id, taken, place}]. `error`: why the last reading failed, or null.
  const list = { photos: [], loaded: false, error: null, sync };
  let readRevision = null;
  let reading = false;
  let retryAt = 0;

  // Reads the list if the state names a revision that has not been read yet.
  async function sync() {
    if (!app.state) return;
    const wanted = app.state.slideshow.photos.revision;
    if (reading || wanted === readRevision || Date.now() < retryAt) return;
    reading = true;
    try {
      list.photos = await read(app.state.slideshow.photos.internal);
      list.error = null;
      list.loaded = true;
      readRevision = wanted;
    } catch (error) {
      // Shown on the page, which is drawn again after a pause and then asks once more.
      list.error = error.message;
      retryAt = Date.now() + TIMING.pollWithoutStream;
      setTimeout(app.render, TIMING.pollWithoutStream);
    }
    reading = false;
    app.render();
    // The list may have changed while it was read.
    if (list.error === null && app.state && app.state.slideshow.photos.revision !== readRevision) sync();
  }

  return list;
}
