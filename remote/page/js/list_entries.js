// How a day and an entry of a `list` setting of a plugin are written.
// The tablet writes the same strings (display/qml/Frame/Texts.qml, dateText, and
// display/qml/app/settings/SettingsHost.qml, entryTitle).
import { dayText as formattedDay, wholeNumber } from "./formats.js";
import { dayParts } from "./frame_time.js";
import { localized, T } from "./texts.js";

const PLACEHOLDER = /\{([^{}]*)\}/g;

// "24. Dezember 2027" for "2027-12-24", "24. Dezember" for "12-24", "" for a day not set.
export function dayText(value) {
  const parts = dayParts(value);
  return parts ? formattedDay(parts) : "";
}

// What the value of one field says in the row of a list entry: text as typed, number and day
// in the form of the page, the name of the chosen option, and for a switch the name of the
// field while it is on.
function fieldText(field, value, language) {
  if (field.type === "date") return dayText(value);
  if (field.type === "number") return typeof value === "number" ? wholeNumber(value) : "";
  if (field.type === "switch") return value === true ? localized(field.label, language) : "";
  if (field.type === "choice") {
    const option = (field.options || []).find(candidate => candidate.value === value);
    return option ? localized(option.label, language) : "";
  }
  return typeof value === "string" ? value : "";
}

// The row of an entry: the pattern `item` of the setting with every "{key}" replaced by what
// the field says. Separators an empty field leaves at an end are dropped. An entry in which
// nothing can be read is named by its place (`position`, from 1).
export function entryTitle(spec, entry, position, language) {
  const filled = (spec.item || "").replace(PLACEHOLDER, (whole, key) => {
    const field = (spec.fields || []).find(candidate => candidate.key === key);
    return field ? fieldText(field, (entry || {})[key], language) : whole;
  });
  let from = 0;
  let to = filled.length;
  while (from < to && T.entrySeparators.includes(filled[from])) from += 1;
  while (to > from && T.entrySeparators.includes(filled[to - 1])) to -= 1;
  return filled.slice(from, to) || T.entryNumber({ position });
}
