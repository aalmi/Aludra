// Which photos in the device are selected: shared by the grid page and the page that captions
// the selection.
import { photoKey } from "./photo_grid.js";

// Keys of the selected photos (the lasting part of their ids).
export const selected = new Set();

export function toggle(key) {
  if (!selected.delete(key)) selected.add(key);
}

// The selected photos that still exist, in the order of the list. Forgets the others.
export function chosenPhotos(app) {
  const chosen = app.photoList.photos.filter(photo => selected.has(photoKey(photo)));
  if (app.photoList.loaded && chosen.length < selected.size) {
    selected.clear();
    for (const photo of chosen) selected.add(photoKey(photo));
  }
  return chosen;
}
