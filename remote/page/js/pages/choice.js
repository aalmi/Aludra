// The options of a `choice` setting of a plugin as a list with a check mark, for choices with
// too many options for the page of the plugin (display/qml/app/settings/ChoicePage.qml).
import { choiceGroup, choiceRow, note } from "../parts.js";
import { optionsOf, pluginOf } from "../plugin_setting.js";
import { localized } from "../texts.js";

function view(app, { id, spec }) {
  const chosen = app.edits.pluginValue(pluginOf(app, id), spec.key);
  const choose = value => () => app.edits.changePlugin(id, { [spec.key]: value });
  const rows = optionsOf(app, spec).map(option => choiceRow({ key: option.value, title: option.label, checked: option.value === chosen, onclick: choose(option.value) }));
  return [choiceGroup(localized(spec.label, app.language), rows), note(localized(spec.hint, app.language))];
}

export default {
  title: (app, { spec }) => localized(spec.label, app.language),
  view,
};
