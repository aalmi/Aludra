// The rules of the project that can be read off the files of the page (CONTRIBUTING.md): design
// values in one place, texts in one place, nothing a browser of the lower bound named in
// remote/README.md does not know, no file nobody loads and no export nobody uses.
import { readdirSync, readFileSync } from "node:fs";
import { dirname, join, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { check, finish, ok } from "../../tests/lib/checks.mjs";

const PAGE = resolve(dirname(fileURLToPath(import.meta.url)), "../page");
const files = (directory, ending) =>
  readdirSync(directory, { withFileTypes: true }).flatMap(entry => (entry.isDirectory() ? files(join(directory, entry.name), ending) : entry.name.endsWith(ending) ? [join(directory, entry.name)] : []));
const read = path => readFileSync(path, "utf-8");
const name = path => relative(PAGE, path);
const withoutComments = text => text.replace(/\/\*[\s\S]*?\*\//g, "").replace(/^\s*\/\/.*$/gm, "");
const found = (paths, pattern, clean = withoutComments) =>
  paths.flatMap(path => clean(read(path)).split("\n").filter(line => pattern.test(line)).map(line => `${name(path)}: ${line.trim()}`));

const styles = files(join(PAGE, "css"), ".css");
const scripts = files(join(PAGE, "js"), ".js");
const components = styles.filter(path => !path.endsWith("tokens.css"));

// ----- design values stand in tokens.css and nowhere else -----
await check("no colour outside tokens.css", found(components, /#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(/), list => list.length === 0);
await check("no size, radius or duration outside tokens.css", found(components, /\d(px|ms|s|em|rem|vh|vw|pt)\b/), list => list.length === 0);
await check("no colour and no size in the scripts", found(scripts.filter(path => !path.endsWith("icons.js")), /#[0-9a-fA-F]{6}\b|rgba?\(|\d(px|em|rem)\b/).filter(line => !line.includes("lazyMargin")), list => list.length === 0);
const tokens = new Set([...read(join(PAGE, "css/tokens.css")).matchAll(/^\s*(--[a-z0-9-]+):/gm)].map(match => match[1]));
const used = new Set([...styles, ...scripts].flatMap(path => [...read(path).matchAll(/var\((--[a-z0-9-]+)|"(--[a-z0-9-]+)"/g)].map(match => match[1] || match[2])));
// Set by the scripts on single elements, not design values.
const LOCAL = new Set(["--fill", "--done", "--count", "--index", "--tile-color"]);
await check("every value the style sheets refer to is defined", [...used].filter(token => !tokens.has(token) && !LOCAL.has(token)), list => list.length === 0);
await check("every defined value is used", [...tokens].filter(token => !used.has(token)), list => list.length === 0);

// ----- texts stand in js/texts/<language>.json and nowhere else -----
const german = JSON.parse(read(join(PAGE, "js/texts/de.json")));
const keys = Object.keys(german);
const code = scripts.filter(path => !path.includes("/texts/") && !path.endsWith("guard.js")).map(read).join("\n");
const asked = new Set([...code.matchAll(/\bT\.([a-zA-Z]+)/g)].map(match => match[1]));
await ok("the texts are found", keys.length > 150, keys.length);
await check("every text that is asked for exists", [...asked].filter(key => !keys.includes(key)), list => list.length === 0);
await check("every text is used", keys.filter(key => key !== "meta" && !asked.has(key)), list => list.length === 0);
await check("no sentence for the user outside the texts", found(scripts.filter(path => !path.includes("/texts/")), /["'`][^"'`]*([äöüÄÖÜß…„“]|[a-z]{3,}[.!?])["'`]/), list => list.length === 0);
const document = read(join(PAGE, "index.html"));
await check("the document holds only the three sentences that must be readable without scripts", [...withoutComments(document.replace(/<!--[\s\S]*?-->/g, "")).matchAll(/>([^<>]*[a-zA-Z][^<>]*)</g)].map(match => match[1].trim()), texts => texts.join("|") === "Aludra|Aludra wird geladen …|Diese Seite braucht JavaScript.");
// index.html says in German what js/guard.js says in the language shown last.
const attribute = key => (new RegExp(`${key}="([^"]*)"`).exec(document) || [])[1];
const before = german.beforeScripts;
await check("the sentences of the document are those of beforeScripts", [attribute("data-outdated") === before.outdated, attribute("data-unreachable") === before.unreachable, document.includes(`>${before.loading}<`)], list => list.every(Boolean));

// ----- the files of the languages (docs/translations.md) -----
const CATEGORIES = ["zero", "one", "two", "few", "many", "other"];
const isPlural = value => value && typeof value === "object" && !Array.isArray(value) && "other" in value && Object.keys(value).every(key => CATEGORIES.includes(key));
const leaves = (value, path = []) => (typeof value === "string" ? [[path.join("."), value]] : isPlural(value) ? [[path.join("."), Object.values(value).join(" ")]] : value && typeof value === "object" ? Object.keys(value).flatMap(key => leaves(value[key], [...path, key])) : []);
const SHAPE = { direction: ["ltr", "rtl"], numbering: ["latn", "arab"], plural: ["one_other", "one_below_two", "arabic"], clock: ["country", "24"] };
await check("German names its direction, digits, plural rule and clock", Object.keys(SHAPE).filter(key => !SHAPE[key].includes(german.meta[key])), list => list.length === 0);
await check("a placeholder is a name in braces, nothing else in braces", leaves(german).filter(([, text]) => /\{(?![A-Za-z_]+\})|(?<!\{[A-Za-z_]*)\}/.test(text)).map(([key]) => key), list => list.length === 0);
const objects = value => (value && typeof value === "object" && !Array.isArray(value) ? [value, ...Object.values(value).flatMap(objects)] : []);
await check("a counted text has the form other (one/other in German)", objects(german).filter(value => "one" in value && !isPlural(value)).length, 0);
await check("no text glued from pieces in the code (a + of strings and texts)", found(scripts.filter(path => !path.includes("/texts/")), /\bT\.[A-Za-z.[\]"]+\s*\+\s*["'`]|["'`]\s*\+\s*T\./), list => list.length === 0);

// ----- nothing an old browser does not know (lower bound: iOS 12.2, see remote/README.md) -----
const TOO_NEW_SCRIPT = /\?\.[a-zA-Z_([]|\?\?|\.at\(|replaceChildren|structuredClone|\.replaceAll\(|Object\.hasOwn|\|\|=|&&=|\bimport\(|\.matchAll\(|allSettled|#[a-z]+\s*[=(;]/;
await check("scripts: no syntax or function newer than the lower bound", found(scripts, TOO_NEW_SCRIPT), list => list.length === 0);
// Logical properties: the long forms of margin, padding and border are old enough, the short ones,
// those of a position (inset-inline-start) and of a corner (border-start-start-radius) are not.
const TOO_NEW_STYLE = /(^|[\s;{])(gap|inset(-inline|-block)?(-start|-end)?|(margin|padding|border)-(inline|block))\s*:|border-(start|end)-(start|end)-radius|aspect-ratio|:has\(|:is\(|:where\(|\d(dvh|svh|lvh)\b|color-mix|@container|@layer|^\s*&/;
await check("styles: no property or selector newer than the lower bound", found(styles, TOO_NEW_STYLE), list => list.length === 0);
// A browser that does not know a selector drops the whole rule: :focus-visible (Safari 15.4)
// stands in rules of its own, so that the other selectors of a list still hold there.
const selectorLists = path => [...withoutComments(read(path)).matchAll(/([^{}]+)\{/g)].map(match => match[1].trim());
const mixed = path => selectorLists(path).filter(list => list.includes(":focus-visible") && list.split(",").some(one => !one.includes(":focus-visible")));
await check("styles: :focus-visible only beside selectors that name it too", styles.flatMap(path => mixed(path).map(list => `${name(path)}: ${list}`)), list => list.length === 0);
await check("the guard for old browsers is written for them (no arrow functions, no const)", found([join(PAGE, "js/guard.js")], /=>|\bconst\b|\blet\b|`/), list => list.length === 0);

// ----- every file is loaded, every import leads to a file -----
const reached = new Set();
const follow = path => {
  if (reached.has(path)) return;
  reached.add(path);
  for (const match of read(path).matchAll(/^import .* from "(\.[^"]+)";$/gm)) follow(resolve(dirname(path), match[1]));
};
follow(join(PAGE, "js/main.js"));
reached.add(join(PAGE, "js/guard.js"));
await check("no script that nothing loads", scripts.filter(path => !reached.has(path)).map(name), list => list.length === 0);
await check("every import leads to a file of the page", [...reached].filter(path => !scripts.includes(path)).map(name), list => list.length === 0);
// An export is for another file: imported by a script of the page, or read by a test (module.X).
const imported = new Set(scripts.flatMap(path => [...read(path).matchAll(/^import (?:\w+, )?\{([^}]+)\} from/gm)].flatMap(match => match[1].split(",").map(item => item.trim().split(/\s+as\s+/)[0]))));
const testText = files(dirname(fileURLToPath(import.meta.url)), ".mjs").map(read).join("\n");
const exported = scripts.flatMap(path => [...read(path).matchAll(/^export (?:async )?(?:function|const|let|class) (\w+)/gm)].map(match => [name(path), match[1]]));
await check("every export is used by another file", exported.filter(([, id]) => !imported.has(id) && !testText.includes(`module.${id}`)).map(pair => pair.join(": ")), list => list.length === 0);
const linked = [...document.matchAll(/\/remote\/@version@\/([a-z/._-]+)/gi)].map(match => match[1]);
await check("the document names every style sheet", styles.map(name).filter(path => !linked.includes(path)), list => list.length === 0);
await check("no leftover of debugging", found(scripts, /console\.(log|debug)|\bdebugger\b/), list => list.length === 0);
await check("no empty catch: an error is handled, logged or passed on", scripts.flatMap(path => [...read(path).matchAll(/catch\s*(\([^)]*\))?\s*\{\s*\}/g)].map(() => name(path))), list => list.length === 0);

await finish();
