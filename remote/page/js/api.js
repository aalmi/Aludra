// Talking to the service (docs/architecture.md). Every request has a time limit. Whatever goes wrong
// becomes an ApiError whose message is a sentence for the user in the language of the page:
// chosen by the `code` the service sent and filled with the values beside it, or a general one
// by the status. The `message` of the service is a note for people
// reading the API and is shown only where it is the sentence of a plugin, which the service
// says in the language of the frame (`setup`, `faulty_plugin`).
import { T } from "./texts.js";
import { TIMING } from "./timing.js";

const STATUS_NOT_MODIFIED = 304;
const STATUS_UNPAIRED = 401;
const STATUS_REFUSED = 403;
const STATUS_TOO_LARGE = 413;
const STATUS_STORAGE_FULL = 507;
const STATUS_SERVER_ERROR = 500;

// Codes whose `message` is the sentence of a plugin in the language of the frame.
// The code of an error the page makes itself: the frame did not answer.
const UNREACHABLE = "unreachable";
const OWN_SENTENCE = new Set(["setup", "faulty_plugin", "entry_refused"]);

function generalSentence(status) {
  if (status === STATUS_REFUSED) return T.errorRefused;
  if (status === STATUS_TOO_LARGE) return T.errorTooLarge;
  if (status === STATUS_STORAGE_FULL) return T.errorStorageFull;
  return status >= STATUS_SERVER_ERROR ? T.errorInService : T.errorOther;
}

// The sentence to an error: by its code, if the page knows it and has every value it names.
function sentenceOf(status, code, values = {}) {
  if (code === UNREACHABLE) return T.errorUnreachable;
  if (OWN_SENTENCE.has(code) && typeof values.message === "string" && values.message) return values.message;
  const known = Object.prototype.hasOwnProperty.call(T.errors, code) ? T.errors[code] : null;
  if (typeof known === "string") return known;
  const complete = known && known.placeholders.every(name => values[name] !== undefined && values[name] !== null);
  return complete ? known(values) : generalSentence(status);
}

class ApiError extends Error {
  // `status` 0: the service did not answer. `values`: what the service sent beside the code
  // (`tries_left`, `retry_after_s`, `remaining_ms`, `max_mb` ...). The message is said when it
  // is read, in the language of that moment.
  constructor(status, code, values = {}) {
    super();
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.values = values;
    this.triesLeft = values.tries_left;
    this.retryAfter = values.retry_after_s;
    this.remainingMs = values.remaining_ms;
  }

  get message() {
    return sentenceOf(this.status, this.code, this.values);
  }
}

let unpaired = () => {};

// `handler()` is called whenever the frame answers that it does not know this browser.
export function whenUnpaired(handler) {
  unpaired = handler;
}

// Requests that do not go through `request` (an upload) hand their status in here.
export function noteStatus(status) {
  if (status === STATUS_UNPAIRED) unpaired();
}

function unreachable() {
  return new ApiError(0, UNREACHABLE);
}

// The error an answer with this status and (possibly unreadable) body stands for.
export function errorOf(status, body) {
  const error = body && typeof body === "object" && body.error && typeof body.error === "object" ? body.error : {};
  return new ApiError(status, typeof error.code === "string" ? error.code : "", error);
}

async function parsed(response, signal) {
  try {
    return await response.json();
  } catch {
    // The time ran out while the answer came in: the frame went away after its first lines.
    if (signal.aborted) throw unreachable();
    // No JSON (a proxy, a cut answer): the status alone decides what is said.
    return null;
  }
}

// The time limit covers the whole answer, not only its first lines: a frame that loses power
// or its network in between would otherwise leave the request waiting for good. `givenUp`: an
// AbortSignal of the caller, who no longer needs the answer (the request then ends as unreachable).
async function request(path, options, timeout, givenUp = null) {
  const control = new AbortController();
  const timer = setTimeout(() => control.abort(), timeout || TIMING.requestTimeout);
  const giveUp = () => control.abort();
  if (givenUp && givenUp.aborted) giveUp();
  else if (givenUp) givenUp.addEventListener("abort", giveUp, { once: true });
  try {
    let response;
    try {
      response = await fetch(path, { ...options, cache: "no-store", signal: control.signal });
    } catch {
      throw unreachable();
    }
    if (response.status === STATUS_NOT_MODIFIED) return null;
    noteStatus(response.status);
    const body = await parsed(response, control.signal);
    if (!response.ok || body === null) throw errorOf(response.ok ? 0 : response.status, body);
    return body;
  } finally {
    clearTimeout(timer);
    if (givenUp) givenUp.removeEventListener("abort", giveUp);
  }
}

// GET, null if the service answers "unchanged" (304). `givenUp`: see request.
export function get(path, timeout, givenUp = null) {
  return request(path, { method: "GET" }, timeout, givenUp);
}

// POST with a JSON body. `keepalive` lets the request outlive a page that is being left.
// `timeout`: for work that takes longer than looking something up (the check of an own feed).
export function post(path, body, { keepalive = false, timeout = 0 } = {}) {
  const headers = { "Content-Type": "application/json" };
  return request(path, { method: "POST", headers, body: JSON.stringify(body), keepalive }, timeout);
}
