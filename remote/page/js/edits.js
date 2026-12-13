// What the user changed and the service does not show yet. A change
// is visible at once (the pages read through `coreValue` and the like), is sent a moment later
// together with the other changes of that moment, and is forgotten when the service has
// answered: then its state says the same, or the change failed and the old value is back.
// Same behaviour as the settings on the tablet (display/qml/app/settings/Edits.qml).
import { post } from "./api.js";
import { TIMING } from "./timing.js";

const CORE = "";
const SETTINGS = "/api/v2/settings";
const pluginPath = id => `/api/v2/plugins/${encodeURIComponent(id)}`;

// Sends one change. Resolves once the state shown includes its answer, or once it failed (told
// to `failed`).
function deliver({ connection, failed }, path, body, keepalive) {
  const asked = connection.ticket();
  return post(path, body, { keepalive }).then(
    // A state asked for after the change was sent came first. It may have been read before the
    // change was made. The change stays in view until a state asked for after its answer.
    state => (connection.accept(state, asked) ? null : connection.refresh()),
    error => failed(error),
  );
}

// Numbers the changes of each target (CORE or the id of a plugin), and keeps which one was last
// sent and last sent with `keepalive`: what is on its way is not sent again.
function createStamps() {
  const newest = {};
  const sent = {};
  const kept = {};
  let counter = 0;
  return {
    mark(target) {
      counter += 1;
      newest[target] = counter;
    },
    // Notes that the newest change of `target` goes out now. Returns its number.
    send(target, keepalive) {
      sent[target] = newest[target];
      if (keepalive) kept[target] = newest[target];
      return newest[target];
    },
    waiting: (target, leaving) => newest[target] !== (leaving ? kept : sent)[target],
    isNewest: (target, stamp) => newest[target] === stamp,
  };
}

// What the pages read: the waiting change where there is one, else what the state says.
function readers(waiting) {
  const plugin = (id, part) => (waiting.plugins[id] && waiting.plugins[id][part]) || {};
  return {
    coreValue: (key, stored) => (key in waiting.core ? waiting.core[key] : stored),
    pluginEnabled: entry => {
      const own = waiting.plugins[entry.id];
      return own && "enabled" in own ? own.enabled : entry.enabled === true;
    },
    pluginValue: (entry, key) => (key in plugin(entry.id, "settings") ? plugin(entry.id, "settings")[key] : entry.settings[key]),
    // Whether the plugin may do or get what `name` stands for (`allow` of the state).
    pluginAllowed: (entry, name) => (name in plugin(entry.id, "allow") ? plugin(entry.id, "allow")[name] : entry.allow[name] === true),
    pluginPart: plugin,
  };
}

const present = (waiting, target) => (target === CORE ? Object.keys(waiting.core).length > 0 : target in waiting.plugins);

// Counts the requests on their way, of all targets and of each: until they are answered a
// change may still be refused and come back.
function createLedger(changed) {
  let sending = 0;
  const onWay = {};
  return {
    started(target) {
      sending += 1;
      onWay[target] = (onWay[target] || 0) + 1;
    },
    ended(target) {
      sending -= 1;
      onWay[target] -= 1;
      changed();
    },
    onWay: target => onWay[target] > 0,
    busy: () => sending > 0,
  };
}

// Sends what waits for a target (CORE or the id of a plugin), one request per target at a time:
// the frame works on every request by itself, so of two on their way the later one may be
// carried out first, and the older change would stand.
function createRequests(options, waiting, stamps) {
  const ledger = createLedger(options.changed);
  // The last request sent for each target, and the targets whose newest change waits for the
  // answer to one on its way.
  const last = {};
  const held = new Set();

  function ended(target) {
    ledger.ended(target);
    return held.delete(target) ? sendWaiting(target, false) : null;
  }

  function send(target, keepalive) {
    const stamp = stamps.send(target, keepalive);
    const core = target === CORE;
    ledger.started(target);
    last[target] = deliver(options, core ? SETTINGS : pluginPath(target), { ...(core ? waiting.core : waiting.plugins[target]) }, keepalive).then(() => {
      // Only what was not changed again meanwhile is forgotten.
      if (stamps.isNewest(target, stamp) && core) waiting.core = {};
      else if (stamps.isNewest(target, stamp)) delete waiting.plugins[target];
      return ended(target);
    });
    return last[target];
  }

  // Sends what waits for `target` and is not on its way already. After the answer to what is
  // on its way, if there is such a request. A page being left (`leaving`) cannot wait for an
  // answer: its requests must outlive it, and what is on its way without `keepalive` is sent
  // again with it, as the browser may cancel that request when the page goes.
  function sendWaiting(target, leaving) {
    if (!present(waiting, target) || !stamps.waiting(target, leaving)) return null;
    if (ledger.onWay(target) && !leaving) {
      held.add(target);
      return null;
    }
    return send(target, leaving);
  }

  return { ...ledger, ended, sendWaiting, last: target => last[target] };
}

// Runs `request` (a page that sends a value of `target` itself and waits for the answer) once
// nothing of the target waits or is on its way, and holds changes of it back until it is done.
async function alone(requests, waiting, target, request) {
  while (requests.onWay(target) || present(waiting, target)) {
    const sent = requests.sendWaiting(target, false);
    if (!sent && !requests.onWay(target)) break;
    await (sent || requests.last(target));
  }
  requests.started(target);
  try {
    return await request();
  } finally {
    requests.ended(target);
  }
}

// Sends the waiting changes: a moment after the last one, or at once.
function createSender(options, waiting, stamps) {
  const requests = createRequests(options, waiting, stamps);
  let timer = 0;

  // Sends what waits. `leaving`: the page is being left (see `sendWaiting`).
  function flush(leaving = false) {
    clearTimeout(timer);
    timer = 0;
    return Promise.all([CORE, ...Object.keys(waiting.plugins)].map(target => requests.sendWaiting(target, leaving)));
  }

  function plan(now) {
    options.changed();
    clearTimeout(timer);
    if (now) return flush();
    timer = setTimeout(flush, TIMING.saveDelay);
    return null;
  }

  return { flush, plan, alone: (target, request) => alone(requests, waiting, target, request), pending: () => timer !== 0 || requests.busy() };
}

// `connection` takes the state a change was answered with, `failed(error)` is told when a
// change was not stored, `changed()` whenever what the pages should show is different.
export function createEdits(options) {
  const waiting = { core: {}, plugins: {} };
  const stamps = createStamps();
  const sender = createSender(options, waiting, stamps);
  const read = readers(waiting);

  function mergePlugin(id, part, now) {
    waiting.plugins[id] = { ...waiting.plugins[id], ...part };
    stamps.mark(id);
    return sender.plan(now);
  }

  return {
    flush: sender.flush,
    // A change waits to be sent or is on its way.
    pending: sender.pending,
    coreValue: read.coreValue,
    pluginEnabled: read.pluginEnabled,
    pluginValue: read.pluginValue,
    pluginAllowed: read.pluginAllowed,
    // Changes core settings. `now` sends without the usual pause.
    change(changes, now = false) {
      waiting.core = { ...waiting.core, ...changes };
      stamps.mark(CORE);
      return sender.plan(now);
    },
    enablePlugin: (id, enabled) => mergePlugin(id, { enabled }, false),
    changePlugin: (id, settings, now = false) => mergePlugin(id, { settings: { ...read.pluginPart(id, "settings"), ...settings } }, now),
    allowPlugin: (id, name, allowed) => mergePlugin(id, { allow: { ...read.pluginPart(id, "allow"), [name]: allowed } }, false),
    // A page that sends a value itself (and shows what the service says against it) does so
    // through here, for a plugin (`id`) or the core settings (`null`): in order with the changes
    // above, so that an older one cannot be carried out after it.
    alone: (id, request) => sender.alone(id === null ? CORE : id, request),
  };
}
