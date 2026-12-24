// The copy of the service's state and the ways it is kept current: the event stream tells of a
// change at once, a request with `since` is the fallback and the
// sign that the frame still answers. While the page is not visible, and while the frame does
// not know this browser (`unpaired`), nothing is asked.
import { get } from "./api.js";
import { TIMING } from "./timing.js";

const STATE = "/api/v2/state";
const EVENTS = "/api/v2/events";
const PAIRING = "/api/v2/pairing";

// Numbers the requests that are answered with a state, in the order they are sent, and tells
// whether an answer may be older than the state shown.
function createTickets() {
  let sent = 0;
  let oldestValid = 0;
  return {
    ticket: () => (sent += 1),
    isOutdated: asked => asked < oldestValid,
    shown: asked => (oldestValid = asked),
    // Every answer asked for until now may be older than what the page knows.
    outdate: () => (oldestValid = sent + 1),
  };
}

// Takes the states the service sends, in the order they were asked for. `changed()` is called
// whenever `state` or `offline` of the connection is another one. `back()` when the frame
// answers again after it was offline, `answeredAgain()` after any question that went unanswered.
function createAnswers(connection, tickets, { changed, back, answeredAgain }) {
  let failures = 0;

  // Takes a state the service sent (null: unchanged). An answer that may be older than the state
  // shown is left out by its ticket: revisions only tell "same or not".
  // Returns whether the state is the one shown now.
  function accept(state, asked) {
    if (failures > 0) answeredAgain();
    failures = 0;
    connection.answering = true;
    const returned = connection.offline;
    connection.offline = false;
    const fresh = state && state.revision !== undefined && !tickets.isOutdated(asked);
    if (fresh) {
      tickets.shown(asked);
      connection.state = state;
      connection.stateAt = Date.now();
    }
    if (fresh || returned) changed();
    if (returned) back();
    return fresh;
  }

  function failed() {
    failures += 1;
    connection.answering = false;
    if (failures >= TIMING.failuresUntilNotice && !connection.offline) {
      connection.offline = true;
      changed();
    }
  }

  return { accept, failed };
}

// Asks for the state, one request at a time, now (`refresh`) or at a pace (`plan`): rarely while
// the event stream stands (`streaming()`) and the frame answers. A stream can stand long after the
// frame has gone (nothing closes it), so one unanswered question is enough for the short pace.
function createAsking(connection, tickets, answers, streaming) {
  let asking = null;
  let again = false;
  let againWhole = false;
  let pollTimer = 0;

  function plan() {
    clearTimeout(pollTimer);
    if (document.hidden || connection.unpaired) return;
    const calm = streaming() && connection.answering;
    pollTimer = setTimeout(() => refresh(), calm ? TIMING.pollWithStream : TIMING.pollWithoutStream);
  }

  // Resolves when it is answered, also by a failure. `whole`: without `since`, for a change the
  // revision does not count (the clock of the frame).
  function refresh({ whole = false } = {}) {
    if (asking) {
      // The answer on its way may be older than what made someone ask: ask once more after it.
      [again, againWhole] = [true, againWhole || whole];
      return asking;
    }
    const since = connection.state && !whole ? `?since=${connection.state.revision}` : "";
    const asked = tickets.ticket();
    asking = get(STATE + since, TIMING.stateTimeout)
      .then(state => answers.accept(state, asked), answers.failed)
      .then(() => {
        asking = null;
        plan();
        // Outdated: a change was answered meanwhile, this answer does not count.
        if (!again && (connection.unpaired || !tickets.isOutdated(asked))) return null;
        const next = { whole: againWhole };
        again = false;
        againWhole = false;
        return refresh(next);
      });
    return asking;
  }

  return { refresh, plan, unplan: () => clearTimeout(pollTimer) };
}

// The event stream: it tells of a change at once. `reopened()` is told when it stands again
// after it broke.
function createStream(connection, asking, reopened) {
  let stream = null;
  let streamBroke = false;
  let retryTimer = 0;

  function close() {
    clearTimeout(retryTimer);
    if (stream) stream.close();
    stream = null;
    connection.streaming = false;
  }

  function open() {
    close();
    if (document.hidden || connection.unpaired || typeof EventSource === "undefined") return;
    stream = new EventSource(EVENTS);
    stream.onopen = () => {
      connection.streaming = true;
      if (streamBroke) reopened();
      streamBroke = false;
      asking.refresh();
    };
    stream.addEventListener("state", () => asking.refresh());
    stream.onerror = () => {
      connection.streaming = false;
      streamBroke = true;
      asking.plan();
      // The browser connects again by itself unless the service refused (too many listeners).
      if (stream && stream.readyState === EventSource.CLOSED) retryTimer = setTimeout(open, TIMING.streamRetry);
    };
  }

  return { open, close };
}

// Takes the state the frame answered a change with (`asked`: the ticket taken when it was sent).
// Resolves once the state shown knows of the change, or once it cannot be read. An answer that
// was on its way meanwhile may have been read before the change was made, whichever was sent
// first: it is left out when it comes, and if it came first, the state is asked for anew.
function adopter(connection, tickets, answers, asking) {
  return async (state, asked) => {
    if (answers.accept(state, asked)) tickets.outdate();
    else if (!connection.unpaired) await asking.refresh();
  };
}

// While the page is shown and the frame knows this browser: the stream stands and the state is
// asked for. Otherwise nothing is asked.
function resumer(connection, asking, stream) {
  return () => {
    if (connection.unpaired) return;
    if (document.hidden) {
      asking.unplan();
      stream.close();
      return;
    }
    stream.open();
    asking.refresh();
  };
}

// `changed()` is called whenever `state` or `offline` is another one. `answeredAgain()` when the
// frame answers after a question went unanswered or the event stream broke (a restart of the
// service, short or long). `stateAt`: when the state arrived, by the clock of the browser.
// `answering`: the last request was answered. `streaming`: the event stream stands.
export function createConnection(changed, answeredAgain = () => {}) {
  const connection = { state: null, stateAt: 0, offline: false, answering: false, unpaired: false, streaming: false };
  const tickets = createTickets();
  // A stream from before may still stand although its frame went away (lost power: nothing
  // closed it) and will never tell anything again. A new one replaces it when the frame is back.
  const answers = createAnswers(connection, tickets, { changed, back: () => stream.open(), answeredAgain });
  const asking = createAsking(connection, tickets, answers, () => connection.streaming);
  const stream = createStream(connection, asking, answeredAgain);
  const resume = resumer(connection, asking, stream);
  return Object.assign(connection, {
    refresh: asking.refresh,
    ticket: tickets.ticket,
    adopt: adopter(connection, tickets, answers, asking),
    // The frame does not know this browser: what the page knew of it goes, the questions stop.
    // Returns false if that was so already.
    forgotten() {
      if (connection.unpaired) return false;
      Object.assign(connection, { unpaired: true, state: null, offline: false });
      tickets.outdate();
      asking.unplan();
      stream.close();
      changed();
      return true;
    },
    // The browser has just been paired: ask as at the start. Resolves with the first answer.
    paired() {
      connection.unpaired = false;
      stream.open();
      return asking.refresh();
    },
    // Asked once per visit: the frame hands a paired browser its cookie anew (browsers keep one
    // 400 days at most). Whether the frame answers is told by the state, asked right away.
    start() {
      document.addEventListener("visibilitychange", resume);
      window.addEventListener("online", resume);
      get(PAIRING).catch(() => null);
      resume();
    },
  });
}
