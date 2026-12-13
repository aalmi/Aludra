# The page for phone and computer (`remote/`)

What a phone or computer in the home network gets at `http://aludra.local/`: adding and
managing photos and every setting of the frame. Plain HTML, CSS and JavaScript modules that the
browser loads as they are: no library, no build step. It talks to the service through the API
(`docs/architecture.md`) only and holds no logic the service does not know.

## Layout

```
page/                 what the service delivers (on the device: /usr/local/lib/aludra/remote/page)
  index.html          the document: links and, in German, the sentences needed before any script runs
  icon.svg, apple-touch-icon.png   the icon of the page, and the one an iPhone puts on its home screen
  css/tokens.css      every design value (colour, size, radius, font, duration) - the one place
  css/*.css           base (frame of the page), list, controls, widgets, photos, overlay; they only
                      use tokens
  js/guard.js         the first script: says when a browser is too old, loads the page anew when a
                      script could not be loaded, keeps errors of the start; in the language
                      shown last
  js/main.js          start
  js/app.js           builds and connects the parts, draws
  js/render.js        h() describes elements, patch() changes the document to match
  js/texts/<language>.json   every visible text, one file per language (see "Languages")
  js/texts.js         loads the texts of the frame's language into `T`, German beneath them
  js/formats.js       numbers, dates and times through Intl in the language and country
  js/language.js      follows the language of the frame; language_question.js asks for it once
  js/timing.js        every duration the scripts wait for
  js/api.js, connection.js, edits.js      requests, the copy of the state, changes on their way
  js/freshness.js     after an update of the frame: loads the page anew once nothing is lost
  js/frame_time.js    date and time as the frame shows them (its offset, not the page's clock)
  js/pairing.js       "Mit Aludra koppeln": asks for a code and sends the one typed in, or
                      sends the token of the QR code the page was opened with
  js/place_names_question.js   the question whether positions may go to the map service
  js/country_list.js, country_question.js   the countries of GET /api/v2/countries, the widgets a
                      change of country switches off, and the question for the country at the
                      first start, after the language
  js/wifi_connection.js        connecting to a network and watching whether it worked
  js/navigation.js, routes.js, shell.js   the address, which page it means, the frame around it
  js/parts.js, icons.js, overlay.js       building blocks, drawings, notice and question box
  js/uploads.js, photo_list.js, photo_grid.js, photo_selection.js   photos
  js/descriptions.js, plugin_setting.js   the settings of the widgets, from `describe` alone
  js/widget_list.js, widget_filter.js, widget_tags.js, widget_where.js   "Widgets" in the style
                      of an app store and the top of the page of a plugin, from the state
  js/moment_rows.js, list_entries.js      rows that set a day or a time part by part; how a
                                          day and an entry of a list are written
  js/pages/*.js       one file per page (pages/language.js: "Sprache" below "Allgemein",
                      pages/country.js: "Country and region" and "Other country" below it)
tests/                browser tests (./check remote; those marked for it in Safari as well)
tools/                shots: pictures of every view. plugin_shots: the
                      generated settings page of one plugin and its pages for a day and for an
                      entry of a list (a step of ./check-plugin); safari_check: the page in
                      Safari and on an iPhone of the iOS Simulator (macOS, see "Safari")
```

How it hangs together: `connection.js` keeps a copy of `GET /api/v2/state` current (event stream
`/api/v2/events`, asking with `since` as fallback and sign of life, nothing while the page is
hidden). A page is a function from that state to a description of elements. `app.js` draws it
again after every change, and `render.js` keeps the elements that stay (focus, a text being
typed and a slider under the finger survive). A change by the user goes through `edits.js`: shown
at once, sent 350 ms later together with the others of that moment, taken back with a notice if
the service refuses. Of the core settings and of each plugin one request is on its way at a
time. A later change waits for its answer, so an older one never arrives after it. The address behind `#` names the page (`#/widgets/p:weather/s:unit`), so
the back button of the browser, a reload and a bookmark work. An entry of a `list` setting has
the address of its setting with its place behind it (`#/widgets/p:example/s:own:2`, a new one
`…:new`). The list itself has no page, it stands on the page of the plugin.

No plugin is known by name: the list under "Widgets" and the top of the page of a plugin come
from `state.plugins`, the settings on that page from `GET /api/v2/plugins/<id>/describe`, one
form per setting type (`plugin_setting.js`).
It shows the same as the settings on the tablet (`display/qml/app/settings/PluginSetting.qml`).
A new type has to be added in both places.

Beyond the settings, the page of a plugin shows what the plugin declares
(`docs/plugins.md`), with the same sentences as the tablet:

- "Dieses Widget darf": one switch per entry of `allow` in the state (photos, current_photo,
  attention, slideshow, in this order), each with a sentence in its second line. Only while the
  plugin is on. A change goes through `edits.js` (`pluginAllowed`, `allowPlugin`) as
  `{"allow": {"<name>": bool}}`.
- Below a `secret` whose description says `reveals`, and on the page with its field: that the
  value becomes visible in the widget.
- Only here, not on the tablet: for a plugin with `local_only` in the state, below its summary,
  that what it shows can only be seen on the frame itself (this page gets `data: null`).

"Widgets" is laid out in the style of an app store, the same on the tablet: a search field and
the chips "All", "Active", "Off", "Set up" (`widget_filter.js`), the plugins of the country of the
frame, the worldwide ones by category, and "Other countries", folded (`widget_list.js`). Each row
has a tag (`widget_tags.js`) and a pill: "Add" switches the plugin on, the others lead to its page.
Which group a plugin goes into is `availability` of the state, its tag comes from `coverage`.
The page works out neither. The top of the page of a plugin, with its main button, and the block
"Where it runs" are `widget_where.js`. Search text, chip and the fold are kept while the user goes
to the page of a plugin and back, and forgotten when "Widgets" is opened anew.

## Running it on a computer

Start the service as `service/README.md` says and open `http://127.0.0.1:8765/`. A changed file
is delivered at the next load (the address of every file carries a version that follows the
files).

## Rules that are checked

`./check remote` runs `tests/*.test.mjs` in headless Chrome against the real service in test mode
with mock sources (one job per file and variant, `tests/job.py`). The service of the tests also
knows the test plugins of the display (`display/tests/plugins`) as plugins of the user: `every`
(a setting of every type), `abroad` (another country), `broken` (no valid description),
`declared` (permissions, a revealed secret, licences) and `faraway` (an area around New
Zealand). `tests/rules.test.mjs` reads
the files: no colour, size or duration outside `css/tokens.css`. No sentence for the user outside
`js/texts/de.json` (and the German ones in `index.html`, which must equal its `beforeScripts`). No
text glued together from pieces in the code. No logical property too new for the lower bound. No syntax, function, property or selector newer
than the lower bound below. No script that nothing loads. The document is delivered with a
`Content-Security-Policy` without `unsafe-inline`: no inline script, no `style` attribute in
markup (the scripts set single custom properties through the style object, which the policy
allows).

## Languages

The page speaks the language of the frame, not that of the phone: `context.language` of the
state, and before the page may see the state (pairing) the `language` of `GET /api/v2/pairing`
(`docs/translations.md`). A change on the frame or under Allgemein › Sprache is followed while the page is
open: the texts are loaded and everything is drawn anew. While `language.ask` of the state is true
(the first start), a box asks for the language before anything else, each by its own name.

- **Files.** `js/texts/<language>.json`, one JSON object per language. German (`de.json`) is the
  source and complete. A key another language lacks is said in German, a language without a
  file is German altogether. **A new language needs no code:** translate `de.json` into
  `<code>.json` (its entry in `service/frame_service/languages.json` makes it a choice).
- **`meta`:** `{"direction": "ltr"|"rtl", "numbering": "latn"|"arab", "plural": "one_other"|
  "one_below_two"|"arabic", "clock": "country"|"24"}`, the same as in `languages.json`.
- **Values:** a text, an object of texts (`errors`, `update.modes`), an array where the structure
  needs it (`placeSearchCredit`), or a counted text whose keys are the CLDR forms, always with
  `other`. German has `one` and `other`, Arabic all six:
  `{"one": "{count} Foto", "other": "{count} Fotos"}`.
- **Placeholders** `{name}` in whole sentences. The code never glues pieces together. A number put
  into a sentence gets the digits of the language. A value of the other direction (a Latin network
  name in an Arabic sentence) is isolated (U+2068 ... U+2069).
- **Keys** are camelCase names of what the text says (`pairingWrongCode`). A family is an object
  (`update.results`, `permissionTitles`), keyed by what the service sends where it sends a word.
- **Errors** of the service are chosen by `code` from `errors`, filled with the values beside
  it (`max_mb`, `battery_percent`). Its `message` is a note for people reading the API and never
  shown, except for `setup` and `faulty_plugin`, whose message is the plugin's own sentence in the
  language of the frame. A code the page does not know, or one without the values its sentence
  needs, gets a general sentence by the status (`errorRefused`, `errorInService` ...).
- **Before any script runs** (`beforeScripts`: "wird geladen", browser too old, frame out of
  reach): `js/texts.js` keeps those of the language shown in the browser (`localStorage`,
  `aludra-language`, with code and direction) and `js/guard.js` says them at the next start. The
  very first start says the German ones of `index.html`. "Diese Seite braucht JavaScript." stays
  German: without scripts nothing can choose.
- **Numbers, dates, times** come from `js/formats.js` (Intl with `<language>-<country>`, and
  `-u-nu-arab` for Arabic digits), never by hand. Units come through the texts (`storage`,
  `percent`). Values the service reads (a time of the sleep hours, the clock) stay in ASCII digits.
- **Right to left** (`dir="rtl"` on the document): the style sheets use logical properties
  (`margin-inline-start`, `text-align: start`). Where the lower bound knows none (offsets of a
  position, transforms) a rule `[dir="rtl"]` stands next to the one it turns. The back arrow and
  the chevrons point the other way, photos do not turn. Names that may run the other way (networks,
  plugins, photos, versions) stand in `<bdi>`.
- **Tests:** `tests/languages.test.mjs` with the small files of `tests/fixtures/texts` (no
  translations, a handful of keys each), handed to the page in place of its own.

## Browsers

Lower bound, chosen by what the page uses (not by devices at hand):

| Browser | From | What sets the bound |
|---|---|---|
| Safari on iOS and iPadOS | 12.2 (iPhone 5s, iPad Air and later) | `IntersectionObserver` (thumbnails), `AbortController` (time limits), `Array.prototype.flat` |
| Chrome, Edge, Android WebView, Samsung Internet | Chrome 69 (2018) | `Array.prototype.flat`, `env()` for the notch |
| Firefox | 65 (2019) | `env()` in the paddings (older ones drop them) |

Deliberately not used, because they are newer: `?.` and `??`, `gap` in flex boxes, `inset`,
`aspect-ratio`, `:has()`, `<dialog>`, `inert`, `replaceChildren`, `loading="lazy"`. Used although
newer, because nothing breaks without them: `:focus-visible` (older browsers show their own
focus ring), pointer events (without them a stepper steps per tap instead of counting while
held), `min()` in CSS (a fallback line stands before it), `focus({preventScroll})`, `keepalive`,
`enterkeyhint`. A browser below the bound gets a sentence instead of an empty page
(`js/guard.js`).

Checked here: Chrome (headless, the version of the test machine) at 390 x 844, 320 x 568 and
1280 x 800, with every test file (`./check remote`). On a Mac, by hand and not in `./check`:
Safari of the Mac and Mobile Safari on an iPhone of the iOS Simulator, with a short walk through
the page and pictures of the main pages (see "Safari" below). Both are the newest Safari of
that Mac: the lower bound (iOS 12.2) is held by the rules test only. **Not checked: Firefox, a
real phone.** The list below is what to look at.

## Safari

```sh
safaridriver --enable                        # once: allows automation (asks for a password)
python3 -m remote.tools.safari_check         # Safari on the Mac, then the iPhone simulator
python3 -m remote.tools.safari_check --no-simulator   # only Safari on the Mac
python3 -m remote.tools.safari_check --out /tmp/iphone --device "iPhone 16e"
```

macOS with Safari, and Xcode with an iOS runtime for the simulator. Not part of `./check`:
GitHub runs Linux. Run it after a change to the layout, the styles or anything a browser may
treat differently. What it does:

1. Every test file whose header says `// browsers: chrome safari` (today `tests/smoke.test.mjs`:
   pairing with code and countdown and by the QR code of the frame, the sections with back and
   forward, the clock of
   "Allgemein", one photo, the page of a plugin with a text and a secret, the Wi-Fi list, the
   question about place names, no error in the page, and `tests/widgets_filter.test.mjs`: the
   chips of "Widgets") runs in Safari through safaridriver, at
   390 x 844 and 1280 x 800, against the service in test mode as in `./check remote`. The same
   file runs in Chrome there. The page is opened as `http://localhost:<port>/` (Safari cannot
   be told where `aludra.local` is).
2. The same files run in Mobile Safari on the iPhone (default "iPhone 17", booted if it is off
   and shut down again), then `tools/simulator_shots.mjs` checks the main pages (pairing,
   sections, Allgemein, Fotos, the grid, Widgets, the page of a plugin and of its secret, WLAN)
   and leaves a picture of each in portrait, `iphone-<page>.png` in the directory named at the
   end (default: a new temporary one). Look at them.

A file runs in Safari through `tests/lib/browser.mjs`: in Chrome it is the driver of
`tests/lib/page.mjs` (DevTools protocol), in Safari that of `tests/lib/webdriver_page.mjs`
(WebDriver) with the same interface, shared parts in `tests/lib/page_common.mjs`. WebDriver
differs: it runs no script before the page's own (what the test watches, requests and
`console.error`, and a fake of `fetch` are put in after the page loaded, and a fake then asks for the
whole state once) and has no log of the browser. Errors, rejected promises and what the
Content-Security-Policy refuses are collected in the page from its first script on
(`js/guard.js`, `window.aludraErrors`). Not seen in Safari: a `console.error` or a request
during the start, and anything before the guard runs. On the iPhone of the
simulator (iOS 26.2) a tap of WebDriver reaches the page without a click and its keys bring no
text: there a press is a click in the page after checking that nothing covers the element, text
is inserted as the keyboard does, Enter submits the form, and back and forward go through the
history of the page. Touch, the keyboard of the phone and its zoom stay with the list below.

## What to check on a real phone and computer

1. iPhone (Safari) and Android (Chrome): the page comes up at `http://aludra.local/`, in
   portrait and landscape. Nothing scrolls sideways. The notch and the home bar cover nothing.
2. "Fotos hinzufügen" opens the photo library. Several photos. Progress and "Abbrechen". A HEIC
   photo of an iPhone arrives (iOS converts to JPEG or sends HEIC, depending on the version).
   A large video is refused with a sentence.
3. "Im Gerät": tapping a photo selects it and the tiles stay under the finger while the bar
   with "Beschriften" appears, also further down in a long grid. "Beschriften" opens the page
   with "Ort" and "Datum" without a flicker. The date field (`<input type="date">`) opens the
   wheel or calendar of the system. "Übernehmen" says "Beschriftung übernommen für 1 Foto.",
   leads back to the grid where it was, and the frame shows place and date with that photo.
4. Rows, switches and steppers show a pressed state under the finger. Holding a stepper counts
   on. The slider follows the finger without the page scrolling sideways.
5. Typing in a field does not zoom the page in. The keyboard does not cover the field. "Suchen"
   / "Fertig" on the keyboard act.
6. The back gesture of the browser leads one page back. After locking the phone and coming back
   the page shows the current state at once.
7. A change on the tablet appears on the phone without a reload, and the other way round.
8. Switch the frame off: the notice "Keine Verbindung …" appears. Switch it on: it goes by itself.
9. VoiceOver / TalkBack: sections, rows, switches and the question box are read with name and
   state. The photos in the grid as "Foto 3, Kiel, 06.05.2024".
10. Firefox and Safari on a computer: keyboard only (Tab, Enter, space, Escape), focus ring.
11. A widget with a list (the page of an entry): the keyboard of the phone comes up for a text
    field without zooming and does not cover it. "Fertig" / Enter on the keyboard saves the
    entry. Holding a field of "Tag", "Monat" or "Platz" counts on. A long row of an entry in
    the title leaves the back button readable.
12. Another language, Arabic above all: the page turns right to left, swiping back still works,
    names of networks and photos in Latin letters stand the right way, digits are Arabic.

## Pictures of every view

```sh
python3 -m remote.tools.shots --out /tmp/shots
```

takes every view of the page at phone and desktop size with example data (Berlin, invented
networks). With `ALUDRA_REFERENCE` set to a directory of reference pictures it writes next to
each a comparison with the picture of that name (reference, new, differing points).
The example photos are drawn by the tool itself (the scenes of
`display/tests/mock_photos.py`). Besides, without a reference picture, the main view and "Allgemein" in
English and in Arabic (`*-list-en.png`, `*-general-ar.png` ...), to look at the page right to left.
