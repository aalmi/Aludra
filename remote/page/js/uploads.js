// Adding photos: the chosen files go to the service one after the other
// (`POST /api/v2/photos`), with progress and a way to stop.
import { errorOf, noteStatus } from "./api.js";
import { T } from "./texts.js";
import { TIMING } from "./timing.js";

const PATH = "/api/v2/photos";
const BODY_TYPE = "application/octet-stream";
const STATUS_UNPAIRED = 401;
const STATUS_STORAGE_FULL = 507;
// The share of a file's progress that sending makes up. The rest is the frame shrinking it.
const SENDING_SHARE = 0.9;
const MEBIBYTE = 1024 * 1024;

function readable(text) {
  try {
    return JSON.parse(text);
  } catch {
    // No JSON (a cut answer): the status alone decides what is said.
    return null;
  }
}

// The frame is out of reach (switched off, gone from the network).
class ConnectionLost extends Error {
  constructor() {
    super(T.uploadConnectionLost);
    this.name = "ConnectionLost";
  }
}

// After such a failure every file behind would fail the same way: the frame does not answer, its
// storage is full, or it no longer knows this browser (forgotten on the frame meanwhile). The
// run stops instead of trying each of them for half a minute.
const endsTheRun = error => error instanceof ConnectionLost || [STATUS_STORAGE_FULL, STATUS_UNPAIRED].includes(error.status);

// Sends one file. Resolves when the frame has stored it. `progress(share)` reports 0 to 1.
// A frame that goes silent (switched off, out of reach) is given up: while the file is sent
// after a pause without progress, afterwards when the answer takes longer than shrinking may.
function send(file, progress, hold) {
  return new Promise((resolve, reject) => {
    const request = new XMLHttpRequest();
    const query = new URLSearchParams({ name: file.name });
    let silence = 0;
    const lost = () => reject(new ConnectionLost());
    const expectWithin = limit => {
      clearTimeout(silence);
      silence = setTimeout(() => {
        request.onabort = lost;
        request.abort();
      }, limit);
    };
    request.open("POST", `${PATH}?${query}`);
    request.setRequestHeader("Content-Type", BODY_TYPE);
    request.upload.onprogress = event => {
      expectWithin(TIMING.uploadStall);
      if (event.lengthComputable) progress(event.loaded / event.total);
    };
    request.upload.onload = () => expectWithin(TIMING.uploadAnswer);
    request.onload = () => {
      noteStatus(request.status);
      if (request.status >= 200 && request.status < 300) resolve();
      else reject(errorOf(request.status, readable(request.responseText)));
    };
    request.onerror = lost;
    request.onabort = () => reject(new Error(T.uploadCancelled));
    request.onloadend = () => clearTimeout(silence);
    hold(request);
    expectWithin(TIMING.uploadStall);
    request.send(file);
  });
}


// A file larger than the room the frame leaves for uploads is refused there before it is read,
// and the browser, still sending, reports a broken connection instead of the refusal: it is not
// sent. The room is free_mb less what stays free and what is still arriving (upload_room_mb),
// free_mb only while the frame does not name it. The state follows every stored photo. Only this
// file is left out: smaller ones behind it may still fit, so the run goes on.
function checkRoom(state, file) {
  // No state: the frame forgot this browser a moment ago, and the request will be told so.
  if (!state) return;
  const limit = state.device.storage.upload_max_mb;
  if (file.size > limit * MEBIBYTE) throw new Error(T.errors.too_large({ max_mb: limit }));
  if (!fits(state, file)) throw new Error(T.fileNoRoom);
}

// Whether the room the state names takes the file (true while it names none).
function fits(state, file) {
  const { upload_room_mb: room, free_mb: free } = state.device.storage;
  const space = typeof room === "number" ? room : free;
  return typeof space !== "number" || file.size <= space * MEBIBYTE;
}

// Sends one file. Resolves with null once it is stored, otherwise with what went wrong.
async function sendOne(state, file, progress, hold) {
  try {
    checkRoom(state, file);
    await send(file, progress, hold);
    return null;
  } catch (error) {
    return error;
  }
}

// Sends `files` one after the other with `sendFile(file, number)` (resolves with null or what
// went wrong) until `cancelled()`. The result: how many were added, the files that were refused
// and why, and (if the run stopped early) at which file, why, and how many were not sent.
async function sendAll(files, sendFile, cancelled) {
  const result = { added: 0, failures: [], cancelled: false, stopped: null };
  for (let index = 0; index < files.length && !cancelled() && result.stopped === null; index += 1) {
    const error = await sendFile(files[index], index + 1);
    const rest = files.length - index - 1;
    if (error === null) result.added += 1;
    else if (cancelled()) break;
    else if (endsTheRun(error) && rest > 0) result.stopped = { name: files[index].name, reason: error.message, rest };
    else result.failures.push(T.uploadFailure({ name: files[index].name, reason: error.message }));
  }
  return result;
}

// The state to check the room of `file` against. The room it names may be seconds old (a photo
// deleted meanwhile, an upload of another device ended): before a file is refused for want of
// room, the state is read anew.
async function stateFor(app, file) {
  if (app.state && !fits(app.state, file)) await app.connection.refresh({ whole: true });
  return app.state;
}

// Asks the browser to warn before the page is left while photos are on their way.
function holdPage(event) {
  event.preventDefault();
  event.returnValue = "";
}

export function createUploads(app) {
  const uploads = { running: null, result: null, start, cancel };
  let current = null;
  let cancelled = false;

  function report(number, total, share) {
    uploads.running = { number, total, done: (number - 1 + share) / total };
    app.render();
  }

  async function sendFile(file, number, total) {
    report(number, total, 0);
    const error = await sendOne(await stateFor(app, file), file, share => report(number, total, share * SENDING_SHARE), request => (current = request));
    current = null;
    return error;
  }

  // Sends `files`. While a run is under way nothing new starts.
  async function start(files) {
    if (uploads.running || files.length === 0) return;
    cancelled = false;
    uploads.result = null;
    window.addEventListener("beforeunload", holdPage);
    const result = await sendAll(files, (file, number) => sendFile(file, number, files.length), () => cancelled);
    // "Fotos hinzufügen" is free again.
    window.removeEventListener("beforeunload", holdPage);
    Object.assign(uploads, { running: null, result: { ...result, cancelled } });
    app.render();
    await app.connection.refresh();
  }

  // Stops the run: the file on its way is dropped, what is stored stays.
  function cancel() {
    if (!uploads.running) return;
    cancelled = true;
    if (current) current.abort();
  }

  return uploads;
}
