// Writes the names of countries and languages in every language of the frame, from the data of
// Unicode CLDR that Node.js carries (Intl.DisplayNames):
//   service/frame_service/countries.json       every country of ISO 3166-1 alpha-2
//   service/frame_service/language_names.json  every language of ISO 639-1
// The tablet cannot form these names in foreign languages itself, so the service hands them out.
// Run it again after a new language in languages.json or a new Node.js:
//   node build/cldr-names.mjs
// The codes of the countries come from iso3166.tab of the time zone database (public domain), the
// codes of the languages from the list below. A name that is to differ from CLDR goes into
// OVERRIDES, then the files are written again. THIRD-PARTY.md names version and licence.
import { readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const REPO = join(dirname(fileURLToPath(import.meta.url)), "..");
const SERVICE = join(REPO, "service/frame_service");
const ZONE_TABLES = ["/usr/share/zoneinfo/iso3166.tab", "/usr/share/zoneinfo.default/iso3166.tab"];

// ISO 639-1, the two-letter codes as the standard lists them.
const LANGUAGES = `aa ab ae af ak am an ar as av ay az ba be bg bi bm bn bo br bs ca ce ch co cr cs cu
cv cy da de dv dz ee el en eo es et eu fa ff fi fj fo fr fy ga gd gl gn gu gv ha he hi ho hr ht hu hy
hz ia id ie ig ii ik io is it iu ja jv ka kg ki kj kk kl km kn ko kr ks ku kv kw ky la lb lg li ln lo
lt lu lv mg mh mi mk ml mn mr ms mt my na nb nd ne ng nl nn no nr nv ny oc oj om or os pa pi pl ps pt
qu rm rn ro ru rw sa sc sd se sg si sk sl sm sn so sq sr ss st su sv sw ta te tg th ti tk tl tn to tr
ts tt tw ty ug uk ur uz ve vi vo wa wo xh yi yo za zh zu`.split(/\s+/);

// Names that differ from CLDR: {"countries": {"XY": {"de": "…"}}, "languages": {"xy": {"de": "…"}}}.
// Empty: every name is the one of CLDR.
const OVERRIDES = { countries: {}, languages: {} };

function countryCodes() {
  for (const path of ZONE_TABLES) {
    let text;
    try {
      text = readFileSync(path, "utf8");
    } catch (error) {
      if (error.code === "ENOENT") continue;
      throw error;
    }
    return text.split("\n").filter(line => /^[A-Z]{2}\t/.test(line)).map(line => line.slice(0, 2));
  }
  throw new Error("iso3166.tab not found");
}

function names(codes, type, frameLanguages, overrides) {
  const display = Object.fromEntries(frameLanguages.map(language => [language, new Intl.DisplayNames([language], { type, fallback: "none" })]));
  return codes.map(code => {
    const entry = Object.fromEntries(frameLanguages.map(language => [language, display[language].of(code)]));
    const missing = frameLanguages.filter(language => !entry[language] || entry[language] === code);
    if (missing.length > 0) throw new Error(`no ${type} name for ${code} in ${missing.join(", ")}`);
    return [code, { ...entry, ...(overrides[code] ?? {}) }];
  });
}

// One entry per line: short enough to read, and a changed name shows as one changed line.
function write(file, entries) {
  const lines = entries.map(([code, entry]) => `  ${JSON.stringify(code)}: ${JSON.stringify(entry)}`);
  writeFileSync(join(SERVICE, file), `{\n${lines.join(",\n")}\n}\n`);
}

const frameLanguages = JSON.parse(readFileSync(join(SERVICE, "languages.json"), "utf8")).map(entry => entry.code);
write("countries.json", names(countryCodes(), "region", frameLanguages, OVERRIDES.countries));
write("language_names.json", names(LANGUAGES, "language", frameLanguages, OVERRIDES.languages));
console.log(`CLDR ${process.versions.cldr}, ICU ${process.versions.icu}`);
