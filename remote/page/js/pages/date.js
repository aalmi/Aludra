// The page for a `date` setting of a plugin: the day part by part and "Sichern". A day that was
// never set starts at today (the today of the frame). The value is sent when asked for, and what
// the service says against it stands below the rows. A stored day can be taken back ("Datum
// entfernen") (display/qml/app/settings/DatePage.qml).
import { post } from "../api.js";
import { dayValue, frameNow } from "../frame_time.js";
import { dayFrom, dayPartsShown, momentRows } from "../moment_rows.js";
import { group, note, primaryButton, row } from "../parts.js";
import { pluginOf } from "../plugin_setting.js";
import { localized, T } from "../texts.js";

// `moment`: the parts of the day being set. `left`: the page is on its way back, a second tap
// does nothing.
const local = { moment: null, entered: null, problem: "", left: false };

const stored = (app, { id, spec }) => app.edits.pluginValue(pluginOf(app, id), spec.key);

function enter(app, params) {
  local.moment = dayFrom(stored(app, params), params.spec.year !== false, frameNow(app));
  local.entered = local.moment;
  local.problem = "";
  local.left = false;
}

function save(app, { id, spec }) {
  const here = app.here();
  return app.run("save-setting", async () => {
    local.problem = "";
    try {
      await app.edits.alone(id, async () => {
        const asked = app.connection.ticket();
        const state = await post(`/api/v2/plugins/${encodeURIComponent(id)}`, { settings: { [spec.key]: dayValue(local.moment) } });
        await app.connection.adopt(state, asked);
      });
    } catch (error) {
      // Stands below the rows, where the user can change the day.
      local.problem = error.message;
      return;
    }
    app.backFrom(here);
  });
}

function clear(app, { id, spec }) {
  if (local.left) return;
  local.left = true;
  app.edits.changePlugin(id, { [spec.key]: "" }, true);
  app.back();
}

function view(app, params) {
  const { spec } = params;
  const onstep = next => {
    local.moment = next;
    app.render();
  };
  return [
    group({ key: "day" }, momentRows({ moment: local.moment, parts: dayPartsShown(spec.year !== false), onstep })),
    note(localized(spec.hint, app.language)),
    note(local.problem, { failed: true }),
    primaryButton({ text: T.save, off: app.busy("save-setting"), onclick: () => save(app, params) }),
    stored(app, params) ? group({ key: "clear" }, row({ kind: "destructive", title: T.removeDate, onclick: () => clear(app, params) })) : null,
  ];
}

export default {
  title: (app, { spec }) => localized(spec.label, app.language),
  enter,
  // A day stepped to and not saved yet is not lost to a reload of the page.
  unsaved: () => local.moment !== local.entered,
  view,
};
