// "Große Fläche": what the large area shows for good, the photos or one of the widgets that
// have a large view (display/qml/app/settings/MainAreaPage.qml).
import { choiceGroup, choiceRow, note } from "../parts.js";
import { T } from "../texts.js";

const PHOTOS = "photos";

function view(app) {
  const chosen = app.edits.coreValue("main", app.state.layout.main);
  const widgets = app.state.plugins.filter(entry => entry.has_detail === true).map(entry => ({ value: entry.id, label: entry.name }));
  const choices = [{ value: PHOTOS, label: T.sectionPhotos }, ...widgets];
  const rows = choices.map(choice =>
    choiceRow({ key: choice.value, title: choice.label, checked: choice.value === chosen, onclick: () => app.edits.change({ main: choice.value }) }),
  );
  return [choiceGroup(T.mainArea, rows), note(T.mainAreaHint)];
}

export default {
  title: () => T.mainArea,
  view,
};
