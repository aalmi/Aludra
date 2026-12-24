// The page for a `text` or `secret` setting of a plugin: a field and "Sichern". The value is
// sent when asked for, and what the service says against it stands below the field. A secret is
// never shown. The page only says whether one is stored, and if the plugin makes it visible
// in what it shows (`reveals`), that it does. A stored secret can be removed after a question
// ("Entfernen"). Without `id` it is a text setting of the frame itself. `stored()` then gives
// its value (display/qml/app/settings/TextEntryPage.qml).
import { post } from "../api.js";
import { field, group, note, primaryButton, row, switchRow } from "../parts.js";
import { pluginOf } from "../plugin_setting.js";
import { h } from "../render.js";
import { localized, T } from "../texts.js";

// `left`: the page is on its way back after "Entfernen", another confirmation does nothing.
const local = { text: "", problem: "", revealed: false, left: false };

const SETTINGS = "/api/v2/settings";

function enter(app, { id, spec, stored: ofFrame }) {
  const stored = id ? pluginOf(app, id).settings[spec.key] : ofFrame();
  local.text = spec.type !== "secret" && typeof stored === "string" ? stored : "";
  local.problem = "";
  local.revealed = false;
  local.left = false;
}

// A secret of a plugin that is stored, and so can be removed.
const removable = (app, { id, spec }) => spec.type === "secret" && Boolean(id) && pluginOf(app, id).settings[spec.key] === true;

// After the question, "" deletes the secret in the service. The row then
// says "Fehlt".
async function remove(app, { id, spec }) {
  const here = app.here();
  if (!(await app.overlay.ask({ title: T.removeSecretTitle, text: T.removeSecretText, confirm: T.remove }))) return;
  if (local.left) return;
  local.left = true;
  app.edits.changePlugin(id, { [spec.key]: "" }, true);
  app.backFrom(here);
}

function save(app, { id, spec }) {
  const here = app.here();
  // An empty field changes no secret: the stored one stays, nothing is sent (as on the frame).
  if (spec.type === "secret" && local.text.trim() === "") return app.backFrom(here);
  return app.run("save-setting", async () => {
    local.problem = "";
    try {
      await app.edits.alone(id || null, async () => {
        const asked = app.connection.ticket();
        const value = { [spec.key]: local.text.trim() };
        const state = id ? await post(`/api/v2/plugins/${encodeURIComponent(id)}`, { settings: value }) : await post(SETTINGS, value);
        await app.connection.adopt(state, asked);
      });
    } catch (error) {
      // Stands below the field, where the user can correct the text.
      local.problem = error.message;
      return;
    }
    if (spec.type === "secret") app.overlay.notify(T.secretStored);
    app.backFrom(here);
  });
}

function view(app, params) {
  const { spec } = params;
  const secret = spec.type === "secret";
  const label = localized(spec.label, app.language);
  const submit = event => {
    event.preventDefault();
    save(app, params);
  };
  const input = {
    value: local.text,
    type: secret && !local.revealed ? "password" : "text",
    placeholder: label,
    "aria-label": label,
    maxlength: "200",
    enterkeyhint: "done",
    "data-autofocus": "true",
    oninput: event => {
      local.text = event.target.value;
    },
  };
  const reveal = next => {
    local.revealed = next;
    app.render();
  };
  return [
    h(
      "form",
      { onsubmit: submit },
      group({ key: "field" }, h("div", { class: "row has-field" }, field(input)), secret ? switchRow({ title: T.showSecret, on: local.revealed, onchange: reveal }) : null),
      note(local.problem, { failed: true }),
      note(removable(app, params) ? T.secretStoredHint : ""),
      note(localized(spec.hint, app.language)),
      note(spec.reveals ? T.secretRevealed : ""),
      primaryButton({ text: T.save, type: "submit", off: app.busy("save-setting") }),
    ),
    removable(app, params) ? group({ key: "remove" }, row({ kind: "destructive", title: T.remove, onclick: () => remove(app, params) })) : null,
  ];
}

export default {
  title: (app, { spec }) => localized(spec.label, app.language),
  enter,
  view,
};
