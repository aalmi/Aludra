// variants: phone desktop
// The setting types `date` and `list` on the generated page of a plugin:
// the page of a day, the rows of a list and the page of one entry. The test plugin
// `every` (display/tests/plugins/every, shared with the tests of the tablet) has a day with and
// without a year and a list with a field of every allowed type. The expectations are those of
// the tablet (display/tests/logic/tst_settings_lists.qml).
import { check, finish } from "../../tests/lib/checks.mjs";
import { api, openPage, plugin, post, state, VARIANT } from "./lib/page.mjs";

const OMA = { name: "Oma", day: "02-29", weight: 2, yearly: true, kind: "birthday" };
const FAIR = { name: "Kirmes", day: "08-15", weight: 1, yearly: false, kind: "other" };
const GRANDPA = { name: "Opa", day: "01-06", weight: 1, yearly: false, kind: "holiday" };
const BLANK = { name: "", day: "", weight: 1, yearly: false, kind: "birthday" };
const MONTHS = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"];
const ENTRY = "widgets/p:every/s:events:";

await post("/api/v2/plugins/every", { enabled: true });
const page = await openPage(VARIANT, { path: "widgets/p:every" });
const settings = async () => (await plugin("every")).settings;
const events = async () => (await settings()).events;
const names = async () => (await events()).map(entry => entry.name).join();
const store = list => post("/api/v2/plugins/every", { settings: { events: list } });
const back = () => page.pressSelector(".bar-button");
const failure = () => page.text(".page .note.is-failed");
const value = async title => (await page.row(title)).value;
const steps = async (title, direction, times) => {
  for (let step = 0; step < times; step += 1) await page.step(title, direction, { after: 60 });
};
const posts = () => page.requestsTo("/api/v2/plugins/every", "POST").length;
// The day the clock of the frame shows.
const { time } = await state();
const today = new Date((time.now + time.offset_s) * 1000);
const [todayDay, todayMonth, todayYear] = [today.getUTCDate(), today.getUTCMonth(), today.getUTCFullYear()];
const two = number => String(number).padStart(2, "0");

// ----- how days and rows of entries are written: the same strings as on the tablet -----
const described = (await api("/api/v2/plugins/every/describe")).settings.find(spec => spec.key === "events");
const written = cases => page.js(`import(new URL("list_entries.js", document.querySelector("script[type=module]").src)).then(module => {
  const spec = ${JSON.stringify(described)};
  return ${JSON.stringify(cases)}.map(([entry, item]) => module.entryTitle(item ? {...spec, item} : spec, entry, 3, "de")).join("|");
})`);
await check("the service names the pattern of the row", () => api("/api/v2/plugins/every/describe").then(answer => answer.settings.find(spec => spec.key === "events").item), "{name} · {day} · {yearly}");
await check(
  "row of an entry: pattern, empty ends dropped, the place where nothing can be read, other patterns",
  () => written([[OMA], [FAIR], [BLANK], [OMA, "{kind}: {name} ({weight})"], [OMA, "{name}"], [{ ...OMA, weight: 1234 }, "{weight} g"], [{ ...OMA, weight: -5 }, "{name}: {weight}"], [{ ...OMA, name: "" }, "{name} - {day}"], [OMA, "Tag {nothing}"]]),
  "Oma · 29. Februar · Jedes Jahr|Kirmes · 15. August|Eintrag 3|Geburtstag: Oma (2)|Oma|1.234 g|Oma: −5|29. Februar|Tag {nothing}",
);
await check(
  "days are written as the frame writes them",
  () => page.js(`import(new URL("list_entries.js", document.querySelector("script[type=module]").src)).then(module => ["2027-12-24", "12-24", "2028-02-09", "", "24.12.2027", "2027-12", null, 5].map(module.dayText).join("|"))`),
  "24. Dezember 2027|24. Dezember|9. Februar 2028|||||",
);

// ----- the page of the plugin -----
await check("date and list on the page of the plugin: two rows, a heading and Hinzufügen", async () => [(await page.rows()).slice(-3).join(), (await page.texts(".page .heading")).pop(), await value("Beginn"), await value("Geburtstag")].join("|"), "Beginn,Geburtstag,Hinzufügen|Anlässe|Nicht festgelegt|Nicht festgelegt");
await check("the hints stand below", () => page.texts(".page .note"), notes => notes.includes("Ab diesem Tag wird gezählt.") && notes.includes("Höchstens drei Anlässe."));

// ----- date with a year -----
await page.press("Beginn");
await check("date: a page with the label as title and the address of the setting", async () => [await page.title(), await page.path()].join("|"), "Beginn|widgets/p:every/s:start");
await check("date: a day never set starts at today", async () => [(await page.rows()).join(), await value("Tag"), await value("Monat"), await value("Jahr")].join("|"), `Tag,Monat,Jahr|${todayDay}|${MONTHS[todayMonth]}|${todayYear}`);
await check("date: nothing stored, nothing to remove", async () => (await page.texts(".page .row")).some(text => text.includes("Datum entfernen")), false);
await steps("Monat", +1, 12 - todayMonth);
// A shorter month on the way may have taken the day along.
await steps("Tag", +1, 32 - Number(await value("Tag")));
await check("date: the parts run around, each by itself", async () => [await value("Tag"), await value("Monat"), await value("Jahr")].join("|"), `1|Januar|${todayYear}`);
await check("date: nothing is sent before Sichern", posts, 0);
await check("date: the fields of a stepper are named", () => page.js("[...document.querySelectorAll('.stepper button')].slice(0, 2).map(b => b.getAttribute('aria-label')).join()"), "Tag zurück,Tag vor");
await page.press("Sichern");
await check("date: Sichern stores the day and leads back to the row with the day written out", async () => [await page.title(), (await settings()).start, await value("Beginn")].join("|"), `Alles|${todayYear}-01-01|1. Januar ${todayYear}`);
await post("/api/v2/plugins/every", { settings: { start: "2199-12-31" } });
await check("date: a change from elsewhere shows in the row", () => value("Beginn"), "31. Dezember 2199");
await page.press("Beginn");
await check("date: the page starts with the stored day", async () => [await value("Tag"), await value("Monat"), await value("Jahr")].join("|"), "31|Dezember|2199");
await page.step("Jahr", +1);
await check("date: the years run around at the limits of the service", () => value("Jahr"), "1900");
await page.load("widgets/p:every/s:start");
await check("date: a reload stays on the page", async () => [await page.title(), await value("Jahr")].join("|"), "Beginn|2199");
await check("date: a stored day can be removed, in the colour of a warning", async () => (await page.row("Datum entfernen")).kind, kind => kind.includes("is-destructive"));
await page.press("Datum entfernen");
await check("date: removing empties the setting and leads back", async () => [await page.title(), (await settings()).start, await value("Beginn")].join("|"), "Alles||Nicht festgelegt");

// ----- date without a year -----
await post("/api/v2/plugins/every", { settings: { birthday: "03-31" } });
await check("day of any year: written without a year", () => value("Geburtstag"), "31. März");
await page.press("Geburtstag");
await check("day of any year: no row for the year", () => page.rows(), rows => rows.join() === "Tag,Monat,Datum entfernen");
await page.step("Monat", -1);
await check("day of any year: February has 29 days and takes the day along", async () => [await value("Tag"), await value("Monat")].join(), "29,Februar");
await page.fake({ before: `(path, method) => method === "POST" && path.includes("/plugins/every") ? {status: 400, body: {error: {code: "invalid_setting", message: "Diese Angabe passt nicht. (birthday)"}}} : undefined` });
await page.load("widgets/p:every/s:birthday");
await page.step("Monat", -1);
await page.press("Sichern");
await check("date: what the service refuses stands below the rows, the page stays", async () => [await failure(), await page.title(), (await settings()).birthday].join("|"), "Diese Angabe passt nicht.|Geburtstag|03-31");
await page.fake(null);
await page.load("widgets/p:every/s:birthday");
await page.step("Monat", -1);
await page.press("Sichern");
await check("day of any year: stored as month and day", async () => [(await settings()).birthday, await value("Geburtstag")].join("|"), "02-29|29. Februar");

// ----- a list: adding -----
const add = () => page.pressSelector('.page a[href$="events%3Anew"]');
await add();
await check("new entry: its own page and address", async () => [await page.title(), await page.path(), await page.text(".page .primary")].join("|"), `Neuer Eintrag|${ENTRY}new|Hinzufügen`);
await check("new entry: one part per field in the order of the description", async () => [(await page.rows()).join(), (await page.texts(".page .heading")).join(), await page.js("document.querySelector('.page input').placeholder")].join("|"), "Tag,Monat,Gewicht,Jedes Jahr,Geburtstag,Feiertag,Sonstiges|Datum,Art|Name");
await check("new entry: the hint of a field stands below it; no place, nothing to remove", async () => [(await page.texts(".page .note")).join(), (await page.rows()).some(name => name === "Platz" || name === "Eintrag entfernen")].join("|"), "Bis zu 30 Zeichen.|false");
await check("new entry: the day starts at today, the number at its default, the first option is chosen", async () => [await value("Tag"), await value("Monat"), await value("Gewicht"), (await page.row("Geburtstag")).checked, (await page.row("Jedes Jahr")).checked].join("|"), `${todayDay}|${MONTHS[todayMonth]}|1|true|false`);
if (VARIANT === "desktop") await check("computer: the first text field has the focus", () => page.js("document.activeElement === document.querySelector('.page input')"), true);
const sentBefore = posts();
await page.type("Name", "Oma");
await steps("Gewicht", +1, 6);
await check("new entry: a number stays within its limits", () => value("Gewicht"), "5");
await page.press("Jedes Jahr");
await page.press("Feiertag");
await check("new entry: switch and choice follow at once, the text stays", async () => [(await page.row("Jedes Jahr")).checked, (await page.row("Feiertag")).checked, await page.js("document.querySelector('.page input').value")].join(), "true,true,Oma");
await check("new entry: the page works on a draft, nothing is sent", () => posts() - sentBefore, 0);
await page.press("Hinzufügen");
const added = { name: "Oma", day: `${two(todayMonth + 1)}-${two(todayDay)}`, weight: 5, yearly: true, kind: "holiday" };
const addedRow = `Oma · ${todayDay}. ${MONTHS[todayMonth]} · Jedes Jahr`;
await check("new entry: Hinzufügen sends the whole list and leads back", async () => [await page.title(), JSON.stringify(await events())].join("|"), `Alles|${JSON.stringify([added])}`);
await check("new entry: told in the notice, and a row with an arrow leads to it", async () => [await page.notice(), (await page.row(addedRow)).href, await page.count(".page a.row .chevron") > 0].join("|"), `${addedRow} hinzugefügt.|#/widgets/p%3Aevery/s%3Aevents%3A0|true`);

// ----- refusal by the service -----
await add();
await page.type("Name", "a<b");
await page.key("Enter");
await check("refused entry: the reason stands below the fields, the page stays with what was typed", async () => [await failure(), await page.title(), await page.js("document.querySelector('.page input').value"), (await events()).length].join("|"), "Diese Angabe passt nicht.|Neuer Eintrag|a<b|1");
await page.type("Name", "  Kirmes ");
await page.key("Enter");
await check("Enter in a field saves; blanks around a text are dropped", names, "Oma,Kirmes");

// ----- changing, moving, the full list -----
await store([OMA, FAIR, GRANDPA]);
await check("three entries, each written by the pattern; the list is full, so Hinzufügen is pale", async () => [(await page.rows()).slice(-4).join("|"), await page.js("[...document.querySelectorAll('.page .row.is-action')].pop().classList.contains('is-off')")].join("|"), "Oma · 29. Februar · Jedes Jahr|Kirmes · 15. August|Opa · 6. Januar|Hinzufügen|true");
await page.load(`${ENTRY}new`);
await page.type("Name", "Zuviel");
await page.press("Hinzufügen");
await check("full list: a fourth entry is refused by the service", async () => [await failure(), (await events()).length].join("|"), "Diese Angabe passt nicht.|3");
await back();
await page.press("Kirmes · 15. August");
await check("entry: title is its row, the fields hold its values, the button says Sichern", async () => [await page.title(), await page.path(), await page.js("document.querySelector('.page input').value"), await value("Tag"), await value("Monat"), (await page.row("Sonstiges")).checked, await page.text(".page .primary")].join("|"), `Kirmes · 15. August|${ENTRY}1|Kirmes|15|August|true|Sichern`);
await check("entry: its place among the others", async () => [await value("Platz"), await page.js("[...document.querySelectorAll('.stepper')].pop().getAttribute('aria-label')")].join("|"), "2 von 3|Platz");
await page.type("Name", "Kirmesx");
await page.step("Platz", -1);
await check("entry: moved up; the first cannot go further", async () => [await value("Platz"), await page.js("[...document.querySelectorAll('.stepper')].pop().querySelector('button').disabled")].join("|"), "1 von 3|true");
await check("entry: still a draft", names, "Oma,Kirmes,Opa");
await page.press("Sichern");
await check("entry: Sichern stores text and place and leads back", async () => [await page.title(), await names(), (await page.rows()).slice(-4, -3).join()].join("|"), "Alles|Kirmesx,Oma,Opa|Kirmesx · 15. August");

// ----- changes from elsewhere while the page of an entry is open -----
await page.press("Opa · 6. Januar");
await page.press("Jedes Jahr");
await page.type("Name", "Opa");
await page.js("(window.typedIn = document.activeElement, 1)");
await store([GRANDPA, { ...FAIR, name: "Kirmesx" }, OMA]);
await check("moved from elsewhere: the page follows its entry and keeps the draft", async () => [await page.path(), await value("Platz"), (await page.row("Jedes Jahr")).checked, await page.title()].join("|"), `${ENTRY}0|1 von 3|true|Opa · 6. Januar`);
await check("... the field being typed in stays, with the focus and the keyboard", () => page.js("document.activeElement === window.typedIn && document.contains(window.typedIn) && window.typedIn.value"), "Opa");
await page.press("Sichern");
await check("... and saves it at its new place", async () => [await names(), (await events())[0].yearly].join("|"), "Opa,Kirmesx,Oma|true");
await page.press("Kirmesx · 15. August");
await store([{ ...GRANDPA, yearly: true }, OMA]);
await check("gone from elsewhere: the page leads back", async () => [await page.title(), await page.path()].join("|"), "Alles|widgets/p:every");

// ----- removing, addresses, a single entry -----
await page.press("Oma · 29. Februar · Jedes Jahr");
await check("entry: removing is offered in the colour of a warning", async () => (await page.row("Eintrag entfernen")).kind, kind => kind.includes("is-destructive"));
await page.load(`${ENTRY}1`);
await check("a reload stays on the page of the entry", async () => [await page.title(), await page.js("document.querySelector('.page input').value"), await value("Platz")].join("|"), "Oma · 29. Februar · Jedes Jahr|Oma|2 von 2");
await page.press("Eintrag entfernen");
await check("removing sends the list without the entry and leads back", async () => [await page.title(), await page.path(), await names()].join("|"), "Alles|widgets/p:every|Opa");
await page.press("Opa · 6. Januar · Jedes Jahr");
await check("a single entry has no place to change", () => page.rows(), rows => !rows.includes("Platz") && rows.includes("Eintrag entfernen"));
await page.js("history.back()");
await check("the back button of the browser leads to the page of the plugin", async () => [await page.title(), await page.path()].join("|"), "Alles|widgets/p:every");
await page.load(`${ENTRY}7`);
await check("the address of an entry that does not exist leads to the page of the plugin", async () => [await page.title(), await page.path()].join("|"), "Alles|widgets/p:every");
await page.load("widgets/p:every/s:events");
await check("a list has no page of its own", () => page.path(), "widgets/p:every");
await store([OMA, BLANK]).catch(() => null);
await check("the service takes no entry without a name", names, "Opa");

await check("no errors in the page", page.errors, errors => errors.length === 0);
await finish(page);
