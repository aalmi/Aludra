// Numbers, dates and times in the language and country of the frame, always through Intl: the
// page assembles none of them by hand (docs/translations.md). texts.js sets
// the language. A language with `numbering: "arab"` gets the digits ٠١٢٣٤٥٦٧٨٩, which modern
// browsers no longer give `ar` by themselves, and one with `clock: "24"` counts 24 hours in every
// country (Arabic, decision of the owner of 1.12.2026).

const kept = new Map();
let locale = "de";

// Sets what everything below is written in: `language` and `country` of the frame (context),
// `numbering` and `clock` from the meta of the texts.
export function setLocale(language, country, numbering, hours) {
  const own = `${language}${/^[A-Z]{2}$/.test(country || "") ? `-${country}` : ""}`;
  const extensions = [hours === "24" ? "hc-h23" : "", numbering === "arab" ? "nu-arab" : ""].filter(Boolean);
  const wanted = extensions.length ? `${own}-u-${extensions.join("-")}` : own;
  let usable;
  try {
    usable = Intl.NumberFormat.supportedLocalesOf([wanted]).length ? wanted : language;
  } catch {
    usable = language;
  }
  if (usable === locale) return;
  locale = usable;
  kept.clear();
}

// A formatter per kind and options, made once per locale.
function formatter(Kind, options) {
  const key = `${Kind.name} ${JSON.stringify(options)}`;
  if (!kept.has(key)) kept.set(key, new Kind(locale, options));
  return kept.get(key);
}

// A number in a sentence or a field: grouped as the language groups it ("1.048", "١٬٠٤٨").
export function count(value) {
  return formatter(Intl.NumberFormat, { maximumFractionDigits: 3 }).format(value);
}

// The value of a number setting: not grouped, every decimal it has ("1048,5").
export function number(value) {
  return formatter(Intl.NumberFormat, { useGrouping: false, maximumFractionDigits: 10 }).format(value);
}

// A whole number as the tablet writes it: grouped, negative ones with a real minus sign.
export function wholeNumber(value) {
  return formatter(Intl.NumberFormat, { maximumFractionDigits: 0 }).format(value).replace("-", "−");
}

// A number with exactly `places` decimals ("5,2").
export function decimal(value, places) {
  return formatter(Intl.NumberFormat, { minimumFractionDigits: places, maximumFractionDigits: places }).format(value);
}

// Digits of a clock or a date part, at least `digits` of them, never grouped ("07", "2026").
export function digits(value, least = 1) {
  return formatter(Intl.NumberFormat, { useGrouping: false, minimumIntegerDigits: least }).format(value);
}

export const twoDigits = value => digits(value, 2);

const utc = parts => new Date(Date.UTC(parts.year === undefined ? 2000 : parts.year, (parts.month || 1) - 1, parts.day || 1, parts.hour || 0, parts.minute || 0));

// "24. Dezember 2027", a day without a year (a leap year stands in for it) "24. Dezember".
export function dayText(parts) {
  const options = { day: "numeric", month: "long", timeZone: "UTC" };
  if (parts.year !== undefined) options.year = "numeric";
  return formatter(Intl.DateTimeFormat, options).format(utc(parts));
}

// "06.05.2024": a day in the short form of the language.
export function shortDate(parts) {
  return formatter(Intl.DateTimeFormat, { day: "2-digit", month: "2-digit", year: "numeric", timeZone: "UTC" }).format(utc(parts));
}

// "14:05": a time of day as the language and country write it.
export function clock(parts) {
  return formatter(Intl.DateTimeFormat, { hour: "2-digit", minute: "2-digit", timeZone: "UTC" }).format(utc(parts));
}

// "Dezember": the name of a month (1 to 12).
export function monthName(month) {
  return formatter(Intl.DateTimeFormat, { month: "long", timeZone: "UTC" }).format(utc({ month, day: 1 }));
}

// "2026-06-01" (the version of the software) in the short form of a day. Anything else as it is.
export function softwareDate(stamp) {
  const found = /^(\d{4})-(\d\d)-(\d\d)$/.exec(stamp);
  return found ? shortDate({ year: Number(found[1]), month: Number(found[2]), day: Number(found[3]) }) : stamp;
}
