// "Zeitzone", below "Datum und Uhrzeit" (display/qml/app/settings/TimeZonePage.qml): the regions
// of the world, then the places of one region with a check mark, like the choices of a plugin
// (choice.js). The place tapped becomes the time zone of the frame (`time_zone`) at once.
import { get } from "../api.js";
import { choiceGroup, choiceRow, group, note, row, status } from "../parts.js";
import { T } from "../texts.js";

// The names the service offers (`GET /api/v2/time-zones`), null until they are there. Asked
// anew whenever the list of regions is entered.
const local = { zones: null, problem: "" };

export const zonePlace = zone => zone.split("/").pop().replace(/_/g, " ");
const regionOf = zone => zone.split("/")[0];
// A region the texts name ("constructor" and the like are no region, whatever an address says).
const named = region => Object.prototype.hasOwnProperty.call(T.timeZoneRegions, region);
const regionName = region => (named(region) ? T.timeZoneRegions[region] : region);
const chosenZone = app => app.edits.coreValue("time_zone", app.state.device.time_zone || "");

async function load(app) {
  try {
    const answer = await get("/api/v2/time-zones");
    local.zones = Array.isArray(answer.zones) ? answer.zones.filter(zone => typeof zone === "string") : [];
  } catch (error) {
    local.problem = error.message;
  }
  app.render();
}

function enter(app, { region }) {
  if (region && local.zones !== null) return;
  local.zones = null;
  local.problem = "";
  load(app);
}

function regions(app) {
  const chosen = chosenZone(app);
  const names = [...new Set(local.zones.map(regionOf))];
  const value = name => (regionOf(chosen) === name ? zonePlace(chosen) : "");
  return group({ key: "regions" }, names.map(name => row({ key: name, title: regionName(name), value: value(name), href: app.href("general", "date-time", "time-zone", name), chevron: true })));
}

function places(app, region) {
  const chosen = chosenZone(app);
  const choose = zone => () => app.edits.change({ time_zone: zone }, true);
  const zones = local.zones.filter(zone => regionOf(zone) === region);
  return choiceGroup(regionName(region), zones.map(zone => choiceRow({ key: zone, title: zonePlace(zone), checked: zone === chosen, onclick: choose(zone) })));
}

function view(app, { region }) {
  if (local.zones === null) return [local.problem ? status({ text: local.problem, failed: true }) : status({ text: T.aboutLoading, waiting: true })];
  return [region ? places(app, region) : regions(app), note(local.problem, { failed: true })];
}

// The list of regions and the page of one region are the same page with another `region`.
const page = {
  title: (app, { region }) => (region ? regionName(region) : T.timeZone),
  enter,
  view,
  child: (app, name, { region }) => (!region && named(name) ? { page, params: { region: name } } : null),
};

export default page;
