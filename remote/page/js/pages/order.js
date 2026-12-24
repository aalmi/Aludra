// "Reihenfolge": the plugins in the order of the user. The two fields of a row move it up or
// down (display/qml/app/settings/WidgetOrderPage.qml).
import { post } from "../api.js";
import { group, note, row, stepper } from "../parts.js";
import { T } from "../texts.js";

// Moves a plugin by one place. Looks up where it stands when called.
function move(app, id, direction) {
  return app.run("move-plugin", async () => {
    try {
      await app.edits.alone(id, async () => {
        const position = app.state.plugins.findIndex(entry => entry.id === id) + direction;
        if (position < 0 || position >= app.state.plugins.length) return;
        const asked = app.connection.ticket();
        await app.connection.adopt(await post(`/api/v2/plugins/${encodeURIComponent(id)}`, { position }), asked);
      });
    } catch (error) {
      throw new Error(T.notSaved({ reason: error.message }), { cause: error });
    }
  });
}

function view(app) {
  const { plugins } = app.state;
  const rows = plugins.map((entry, index) =>
    row({
      key: entry.id,
      title: entry.name,
      trailing: stepper({
        label: entry.name,
        less: { glyph: T.glyphUp, label: T.moveUp({ name: entry.name }), step: () => move(app, entry.id, -1), off: index === 0 },
        more: { glyph: T.glyphDown, label: T.moveDown({ name: entry.name }), step: () => move(app, entry.id, +1), off: index === plugins.length - 1 },
      }),
    }),
  );
  return [group({ key: "order" }, rows), note(T.orderHint)];
}

export default {
  title: () => T.order,
  view,
};
