// "Automatische Updates" or "Kanal", below "Softwareupdate": the options with a check mark. A
// choice is sent at once (`POST /api/v2/update/settings`), and the check mark follows the state
// (display/qml/app/settings/UpdateChoicePage.qml).
import { post } from "../api.js";
import { choiceGroup, choiceRow, note } from "../parts.js";
import { T } from "../texts.js";

const options = key => (key === "automatic" ? T.update.modes : T.update.channels);
const titleOf = key => (key === "automatic" ? T.update.automatic : T.update.channel);

function choose(app, key, value) {
  return app.run("update:settings", async () => {
    await post("/api/v2/update/settings", { [key]: value });
    await app.connection.refresh();
  });
}

function view(app, { key }) {
  const chosen = (app.state.device.update || {})[key];
  const listed = options(key);
  const rows = Object.keys(listed).map(value => choiceRow({ key: value, title: listed[value], checked: value === chosen, onclick: () => choose(app, key, value) }));
  return [choiceGroup(titleOf(key), rows), key === "automatic" ? note(T.update.automaticHint) : null];
}

export default {
  title: (app, { key }) => titleOf(key),
  view,
};
