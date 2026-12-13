// Invented example data for the pictures of the page (shots.mjs): the names and places of the
// example photos, the Wi-Fi networks in range, the results of a place search, the links of the
// news and the clock.
// Nothing of it is real. The photos themselves are the drawn landscapes of
// display/tests/mock_photos.py.

export const PHOTOS = [
  { name: "01-morgen-3x2", place: "Berlin" },
  { name: "02-see-hoch-2x3", place: "Berlin" },
  { name: "03-abend-16x9", place: "Hamburg" },
  { name: "04-wueste-4x3", place: "" },
  { name: "05-nacht-hoch-3x4", place: "München" },
  { name: "06-wald-quadrat", place: "Dresden" },
  { name: "07-schnee-3x2", place: "Garmisch-Partenkirchen" },
  { name: "08-kueste-3x2", place: "Rügen" },
];

// Wednesday 24 June 2026, 10:09:36 on the clock of the frame.
export const CLOCK_MS = Date.UTC(2026, 5, 24, 10, 9, 36);

export const NETWORKS = [
  { ssid: "Guests", signal: -52, secured: true },
  { ssid: "Workshop", signal: -64, secured: true },
  { ssid: "Reading Corner", signal: -71, secured: false },
  { ssid: "Garden Shed", signal: -83, secured: true },
];

export const PLACES = [
  { name: "Berlin", region: "Berlin, Deutschland", lat: 52.52437, lon: 13.41053 },
  { name: "Bern", region: "Bern, Schweiz", lat: 46.94809, lon: 7.44744 },
  { name: "Bergen", region: "Vestland, Norwegen", lat: 60.39299, lon: 5.32415 },
  { name: "Bergamo", region: "Lombardei, Italien", lat: 45.69601, lon: 9.66721 },
];

// The links of the news (`links` of the plugin): minutes before the clock, null for an entry
// whose feed names no time. Headlines and addresses are invented (`.example`).
const LINK_ENTRIES = [
  ["Stadtbibliothek öffnet künftig auch am Sonntag", "tagesschau", "de", 14],
  ["Haushalt: Beispielstadt einigt sich auf Etat für 2027", "heise online", "de", 38],
  ["المكتبة العامة تمدد ساعات العمل في عطلة نهاية الأسبوع", "BBC Arabic", "ar", 52],
  ["Neue Radwege entlang des Flussufers geplant", "Stadtblog", "de", null],
  ["Beispielstadt stellt Fahrpläne als offene Daten bereit", "heise online", "de", 26 * 60],
];
// `now`: the Unix seconds of the clock of the example.
export const newsLinks = now =>
  LINK_ENTRIES.map(([title, source, language, minutes], index) => ({
    title,
    source,
    url: `https://nachrichten.example/meldung-${index + 1}.html`,
    language,
    time: minutes === null ? null : now - minutes * 60,
    until: now + 3600,
  }));
