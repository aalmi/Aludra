// Compares two pictures in the browser (no image library needed): how many points differ, where,
// and a picture that shows reference, new picture and the differing points side by side.

// Channels may differ by this much before a point counts as different (edges of letters).
const TOLERANCE = 40;

// Runs in a page. `one` and `other` are data addresses of PNG pictures.
const IN_PAGE = `async (one, other, tolerance) => {
  const load = source => new Promise((resolve, reject) => { const image = new Image(); image.onload = () => resolve(image); image.onerror = reject; image.src = source; });
  const [first, second] = await Promise.all([load(one), load(other)]);
  const width = Math.max(first.width, second.width), height = Math.max(first.height, second.height);
  const pixels = image => { const canvas = document.createElement("canvas"); canvas.width = width; canvas.height = height;
    const context = canvas.getContext("2d"); context.drawImage(image, 0, 0); return context.getImageData(0, 0, width, height); };
  const a = pixels(first), b = pixels(second), sheet = document.createElement("canvas");
  sheet.width = width * 3; sheet.height = height;
  const drawing = sheet.getContext("2d"), marks = drawing.createImageData(width, height);
  let different = 0, top = height, bottom = -1;
  for (let index = 0; index < a.data.length; index += 4) {
    const apart = Math.max(Math.abs(a.data[index] - b.data[index]), Math.abs(a.data[index + 1] - b.data[index + 1]), Math.abs(a.data[index + 2] - b.data[index + 2]));
    const row = Math.floor(index / 4 / width);
    if (apart > tolerance) { different += 1; top = Math.min(top, row); bottom = Math.max(bottom, row); }
    marks.data[index] = apart > tolerance ? 255 : b.data[index] / 4;
    marks.data[index + 1] = apart > tolerance ? 40 : b.data[index + 1] / 4;
    marks.data[index + 2] = apart > tolerance ? 40 : b.data[index + 2] / 4;
    marks.data[index + 3] = 255;
  }
  drawing.drawImage(first, 0, 0); drawing.drawImage(second, width, 0); drawing.putImageData(marks, width * 2, 0);
  return { sameSize: first.width === second.width && first.height === second.height, share: different / (width * height), top, bottom, sheet: sheet.toDataURL("image/png") };
}`;

const address = png => `data:image/png;base64,${png.toString("base64")}`;

// Compares `reference` and `shot` (PNG buffers) in `page` (a tab on about:blank). Returns
// {sameSize, share (of differing points, 0 to 1), top, bottom (rows that differ), sheet (PNG)}.
export async function compare(page, reference, shot) {
  const result = await page.js(`(${IN_PAGE})(${JSON.stringify(address(reference))}, ${JSON.stringify(address(shot))}, ${TOLERANCE})`);
  return { ...result, sheet: Buffer.from(result.sheet.split(",")[1], "base64") };
}
