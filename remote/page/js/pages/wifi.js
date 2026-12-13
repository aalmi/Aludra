// Section "WLAN": the network of the frame, the networks in reach
// (searched when the page is entered and on request), connecting (a known network without its
// password), the known networks and forgetting.
import { get, post } from "../api.js";
import { count as countText } from "../formats.js";
import { icon, spinner } from "../icons.js";
import { group, heading, isolated, note, row, signalBars, status } from "../parts.js";
import { h } from "../render.js";
import { T } from "../texts.js";
import { TIMING } from "../timing.js";
import { attempt, connect, resetAttempt } from "../wifi_connection.js";
import known from "./wifi_known.js";
import password from "./wifi_password.js";

const NETWORK_PREFIX = "n:";
const KNOWN = "known";
// `found`: all networks the last search found ({ssid, signal, secured, known}). `scanned`: a search
// has answered since the page was entered. `notice`: a sentence below the frame's network.
const local = { scanning: false, scanned: false, problem: "", found: [], number: 0, notice: "" };

async function scan(app) {
  if (!app.state.device.wifi.present) return;
  local.number += 1;
  const number = local.number;
  Object.assign(local, { scanning: true, problem: "" });
  app.render();
  let found = [];
  let problem = "";
  try {
    found = (await get("/api/v2/wifi/networks", TIMING.scanTimeout)).networks;
  } catch (error) {
    // Stands in place of the networks.
    problem = error.message;
  }
  if (number !== local.number) return;
  Object.assign(local, { scanning: false, scanned: true, problem, found });
  app.render();
}

function forget(app, ssid) {
  return app.run("forget-wifi", async () => {
    if (!(await app.overlay.ask({ title: T.forgetWifiTitle, text: T.forgetWifiText({ network: ssid }), confirm: T.forget }))) return;
    await post("/api/v2/wifi/forget", { ssid });
    local.notice = T.wifiRemoved;
    await app.connection.refresh();
    scan(app);
  });
}

// An open or a known network: at once (a known one with what the frame stored, `null`).
async function join(app, network) {
  local.notice = "";
  if (await connect(app, network.ssid, network.known ? null : "")) scan(app);
}

function currentRow(wifi) {
  const end = wifi.connected ? signalBars(wifi.signal || 0) : h("span", { class: "row-value" }, T.notConnected);
  return h(
    "div",
    // A name for screen readers needs a role: on a plain div they leave it out.
    { class: wifi.connected ? "row is-checked" : "row", role: wifi.connected ? "group" : null, "aria-label": wifi.connected ? T.connectedNetwork({ name: wifi.ssid }) : null },
    icon("check", "check"),
    h("span", { class: "row-name" }, isolated(wifi.ssid)),
    end,
  );
}

function networkMark(network) {
  if (network.known) return h("span", { class: "row-value" }, T.knownNetwork);
  return network.secured ? icon("lock", "lock") : h("span", { class: "row-value" }, T.openNetwork);
}

function networkRow(app, network) {
  const asks = network.secured && !network.known;
  return row({
    key: network.ssid,
    title: network.ssid,
    label: T.networkLabels[network.known ? "known" : network.secured ? "secured" : "open"]({ name: network.ssid }),
    off: attempt.target !== "",
    trailing: [networkMark(network), signalBars(network.signal)],
    href: asks ? app.href("wifi", NETWORK_PREFIX + network.ssid) : null,
    onclick: asks ? null : () => join(app, network),
  });
}

function knownRow(app, count) {
  return row({ title: T.knownNetworks, value: countText(count), href: app.href("wifi", KNOWN), chevron: true });
}

function statusText(present, others) {
  if (!present) return T.noWifiAdapter;
  if (local.problem) return local.problem;
  if (!local.scanned || others.length > 0) return "";
  return local.found.length > 0 ? T.noOtherNetworks : T.noNetworks;
}

function view(app) {
  const { wifi } = app.state.device;
  // The network the frame is connected to stands at the top only.
  const others = local.found.filter(network => !(wifi.connected && network.ssid === wifi.ssid));
  return [
    wifi.ssid ? group({ key: "current" }, currentRow(wifi)) : null,
    note(attempt.message || local.notice, { failed: attempt.failed, live: true }),
    wifi.present ? heading(T.networks, local.scanning ? spinner() : null) : null,
    group({ key: "networks" }, others.map(network => networkRow(app, network))),
    status({ text: statusText(wifi.present, others), failed: Boolean(local.problem) }),
    wifi.present ? group({ key: "scan" }, row({ title: T.scanAgain, kind: "action", off: local.scanning, onclick: () => scan(app) })) : null,
    wifi.known.length > 0 ? group({ key: KNOWN }, knownRow(app, wifi.known.length)) : null,
    wifi.ssid ? group({ key: "forget" }, row({ title: T.forgetWifi, kind: "destructive", onclick: () => forget(app, wifi.ssid) })) : null,
  ];
}

function sidebarValue(app) {
  const { wifi } = app.state.device;
  if (!wifi.present) return T.wifiNotPresent;
  if (!wifi.ssid) return T.wifiNotSetUp;
  return wifi.connected ? wifi.ssid : T.notConnected;
}

function enter(app) {
  Object.assign(local, { scanned: false, found: [], notice: "", problem: "" });
  resetAttempt();
  scan(app);
}

function child(app, name) {
  if (name === KNOWN) return { page: known, params: {} };
  return name.startsWith(NETWORK_PREFIX) ? { page: password, params: { ssid: name.slice(NETWORK_PREFIX.length) } } : null;
}

export default {
  name: "wifi",
  title: () => T.sectionWifi,
  value: sidebarValue,
  enter,
  view,
  child,
};
