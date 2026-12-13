// "Softwareupdate", below "Allgemein" (docs/updates.md): the
// version, what runs, waits or came of the last look, when a new version starts, looking now,
// the automatic updates, a bundle on the card and the developer option, all from
// `device.update`. The same as on the tablet
// (display/qml/app/settings/UpdatePage.qml), without the question that only the frame asks.
// A device of the old layout takes no updates: the page says so and offers nothing.
import { post } from "../api.js";
import { count, dayText, softwareDate } from "../formats.js";
import { frameMoment, momentText } from "../frame_time.js";
import { choiceGroup, choiceRow, group, heading, note, row } from "../parts.js";
import { T } from "../texts.js";
import { awaitReturn } from "./general.js";
import updateChoice from "./update_choice.js";

const UPDATE = "/api/v2/update";
const FAULTS = ["refused", "install_failed", "invalid_channel", "channel_expired", "failed_before"];

const send = (app, action) =>
  app.run(`update:${action}`, async () => {
    await post(UPDATE, { action });
    await app.connection.refresh();
  });

// "Jetzt" restarts the frame when the update is written: asked first.
function installNow(app, update) {
  if (!update.waiting) return send(app, "now");
  return app.run("update:now", async () => {
    if (!(await app.overlay.ask({ title: T.update.nowTitle, text: T.update.nowText, confirm: T.update.install }))) return;
    await post(UPDATE, { action: "now" });
    app.overlay.announce(T.update.restarting);
    await awaitReturn(app);
  });
}

// What a file of an update on the card is: its version and how it compares.
function cardState(U, card) {
  const state = U.cardStates[card.result] || "";
  return card.version ? U.cardState({ version: card.version, state }) : state;
}

function summary(app, update) {
  const U = T.update;
  const { busy, waiting, available, check } = update;
  if (busy) return busy.what === "looking" ? U.looking : U.loading[busy.source === "card" ? "card" : "network"]({ version: busy.version || "" });
  if (waiting && waiting.when === "later" && waiting.later_until) return U.waiting({ version: waiting.version, when: U.laterUntil({ date: dayText(frameMoment(app, waiting.later_until)) }) });
  if (waiting) return U.waiting({ version: waiting.version, when: U.when[waiting.when] || U.when.tonight });
  if (available) return U.available[available.security ? "security" : "plain"]({ version: available.version });
  if (!check) return U.never;
  if (check.result === "failed_before") return U.failedBefore({ version: check.version });
  return U.results[check.result] || T.errorOther;
}

function lastNote(app, last) {
  if (!last) return null;
  const U = T.update;
  if (last.result === "updated") return note(U.updated({ version: last.version, date: dayText(frameMoment(app, last.at)) }));
  return note(last.result === "fell_back" ? U.fellBack({ version: last.version }) : U.tryAgain({ version: last.version }), { failed: last.result === "fell_back" });
}

function momentGroup(app, update) {
  const offered = update.waiting || update.available;
  if (!offered) return null;
  const when = update.waiting ? update.waiting.when : "";
  const U = T.update;
  const choice = (key, onclick) => choiceRow({ key, title: U[key], checked: when === key, onclick });
  return [
    heading(U.install),
    choiceGroup(U.install, choice("tonight", () => send(app, "tonight")), choice("now", () => installNow(app, update)), choice("later", () => send(app, "later"))),
    note(U.laterHint),
  ];
}

function settingsGroup(app, update) {
  const U = T.update;
  // Hidden until it is revealed on the frame (seven taps on the version), with Beta or the
  // developer option: the service says when (`channel_shown`).
  const hidden = !update.channel_shown;
  return [
    group(
      { key: "settings" },
      row({ title: U.automatic, value: U.modes[update.automatic], href: app.href("general", "update", "automatic"), chevron: true }),
      hidden ? null : row({ title: U.channel, value: U.channels[update.channel], href: app.href("general", "update", "channel"), chevron: true }),
    ),
    note(U.automaticHint),
  ];
}

function extras(app, update) {
  const U = T.update;
  const { card, own } = update;
  const cardLine = card && card.result ? cardState(U, card) : U.cardChecking;
  const busy = Boolean(update.busy) || app.busy("update:card");
  return [
    card ? [heading(U.card), group({ key: "card" }, row({ title: card.file, subtitle: cardLine }), card.result === "available" ? row({ title: U.fromCard, kind: "action", off: busy, onclick: () => send(app, "card") }) : null)] : null,
    note(U.cardHint),
    own ? [heading(U.own), group({ key: "own" }, own.source ? row({ title: U.ownSource, value: own.source }) : null, own.keys > 0 ? row({ title: U.ownKeys, value: count(own.keys) }) : null), note(U.ownHint)] : null,
  ];
}

function view(app) {
  const update = app.state.device.update || {};
  const { software } = app.state.device;
  const version = group({ key: "version" }, row({ title: update.version ? T.update.name({ version: update.version }) : T.update.product, value: software ? softwareDate(software) : null }));
  if (!update.installable) return [version, note(T.update.oldLayout)];
  const fault = !update.busy && !update.waiting && !update.available && update.check && FAULTS.indexOf(update.check.result) >= 0;
  const looking = Boolean(update.busy) || app.busy("update:look");
  const at = update.check && update.check.at;
  return [
    version,
    note(summary(app, update), { failed: Boolean(fault), live: true }),
    lastNote(app, update.last),
    momentGroup(app, update),
    group(
      { key: "look" },
      row({ title: T.update.lookNow, kind: "action", off: looking, onclick: () => send(app, "look") }),
      at ? row({ title: T.update.lastLook, value: momentText(frameMoment(app, at)) }) : null,
    ),
    settingsGroup(app, update),
    extras(app, update),
  ];
}

export default {
  title: () => T.softwareUpdate,
  view,
  child: (app, name) => (name === "automatic" || name === "channel" ? { page: updateChoice, params: { key: name } } : null),
};
