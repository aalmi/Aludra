# Languages and translations

Aludra speaks six languages. Each one is listed under its own name.

| Code | Name | Direction |
|---|---|---|
| `de` | Deutsch | left to right |
| `en` | English | left to right |
| `es` | Español | left to right |
| `it` | Italiano | left to right |
| `fr` | Français | left to right |
| `ar` | العربية | right to left |

One language applies to the frame, the phone page and every widget. The phone page follows the
language of the frame, not the language of the phone. Arabic mirrors the whole layout and writes
numbers, times and dates in its own digits (٠١٢٣٤٥٦٧٨٩). Clock faces, charts with a time axis,
photos, the moon, the globe and QR codes are not mirrored.

![The home screen in Arabic with the layout mirrored](images/home-arabic.webp)

German is the source language: every text exists in German first, and it is the default.

## Adding a language

A new language needs no code. It is one entry in a list and one file per part.

1. Add an entry to `service/frame_service/languages.json`.

   | Field | Value |
   |---|---|
   | `code` | the ISO 639-1 code, such as `nl` |
   | `name` | the name of the language in the language itself |
   | `direction` | `ltr` or `rtl` |
   | `numbering` | `latn`, or `arab` for Arabic digits |
   | `plural` | a family from `PLURAL_FORMS` in `service/frame_service/languages.py` |
   | `clock` | `country` to count 12 or 24 hours as the country of the frame does, `24` for always 24 |

2. Translate one file per part from the German one (`de.json`) and save it under the new code:

   ```
   display/qml/Frame/texts/<lang>.json      the frame
   remote/page/js/texts/<lang>.json         the phone page
   plugins/<id>/texts/<lang>.json           every plugin that has texts
   service/frame_service/about/<lang>.json  the page "Licences and sources"
   ```

   The files of the frame and the phone page start with `meta`, which repeats `direction`,
   `numbering`, `plural` and `clock` from `languages.json`. The file of the frame also holds the
   order of the parts of a date (`formats`) and the on-screen keyboard.

3. Add the language to every language object in every `plugins/<id>/plugin.json`: `name`, `summary`,
   `notice`, labels, hints, options, `credits` and `messages`.

   ```json
   "name": {"de": "Wetter", "en": "Weather", "nl": "Weer"}
   ```

4. Write the names of countries and languages in the new language. They are not in the text files:
   the service hands them out, from the data of Unicode CLDR, for the page "Country and region",
   the question for the country and the language of an own news feed. Run `node build/cldr-names.mjs`
   again. It rewrites `service/frame_service/countries.json` and `language_names.json`.
5. For the website add `website/src/text/<lang>.json` and the code under `languages` in
   `website/src/site.json`. A right to left language sets `"dir": "rtl"` there. See
   `website/README.md`.

Two things can need a little more:

- **Plural families.** `PLURAL_FORMS` knows `one_other` (German, English, Spanish, Italian),
  `one_below_two` (French, where 0 and 1 are singular) and `arabic` (all six forms). A language that
  counts differently gets a new family there, in `pluralForm` of
  `display/qml/Frame/TextsLanguage.qml` and in `remote/page/js/texts.js`.
- **The keyboard.** Every language brings its own rows of keys (`keyboardRows`) and what a held key
  offers (`keyboardVariants`, where `"eéèêë"` is the key e with its variants). A script with letters
  of its own adds the layer `own` to `keyboardRows`. The frame then shows a key that switches
  between these letters and the Latin ones, which passwords and network names need.

## Rules for the texts

- **Placeholders.** A sentence with a value is one whole sentence with placeholders, never glued
  from pieces: `"Noch {count} Tage"` becomes `"{count} days left"`. A translation may move a
  placeholder but must keep its name and use the same set as German.
- **Plural forms.** Where a word depends on a number, the text is an object with the forms the
  language needs. The names are those of Unicode CLDR: `zero`, `one`, `two`, `few`, `many`, `other`.

  ```json
  "photos": {"one": "1 photo", "other": "{count} photos"}
  ```

- **`placeholders.json`.** Sometimes the code fills in one value in more than one form, such as the
  bare hour and the whole time. A language may then need another form than German. The file
  `placeholders.json` beside the text files names the alternatives by key, as in `{"hourOfDay":
  {"hour": ["time"]}}`. A text uses exactly one of them.
- **Dates and numbers.** Never write a date, a time, a number or a unit by hand in a text. The code
  formats them by language and country.
- **Right to left.** In a right to left language, a file name or an address is torn apart when it
  starts with a dot or a slash (`.raucb`, `/usr/share/doc`) or joins letters of both directions. Put
  it between U+2066 and U+2069. Values that the code puts into a sentence are isolated already.
- **Length.** Every text must be fully visible. Buttons, rows of the settings and tabs stay on one
  line, so keep them short. Hints and messages may wrap.

## What is missing

```sh
python3 -m tests.static.texts
```

Run it from the project directory. It lists every missing file, every missing or extra key, wrong
placeholders, missing plural forms and a `meta` that does not agree with `languages.json`. It is
part of `./check`, which fails on a half-translated language.

## Wording

English texts use British spelling (licence, colour, kilometre). Titles and buttons are in sentence
case: only the first word is capitalised. The reader is addressed as "you". Apostrophes are
typographic (’).

One word per thing, in every text and in the docs:

| Word | Means | Note |
|---|---|---|
| frame | the tablet as a picture frame | |
| phone page | the page of the frame in the browser of a phone or computer | |
| phone | | not "mobile" or "smartphone" |
| photo | a picture of the slideshow | "picture" only for what a file shows |
| widget | what the user sees and turns on | "plugin" only where the technology is meant |
| card | the small view of a widget in the bar | |
| large view | a widget opened after a tap | |
| Settings | the settings area | capitalised and without article: "in Settings" |
| pair | connect a phone to the frame | "pairing code", "paired devices" |
| sleep hours | the time the screen stays off | |
| Wi-Fi | the wireless network | "known networks", "forget" a network |
| turn off | | not "shut down" |
| delete, remove | photos are deleted, devices and entries are removed | |

The other languages follow the same idea: pick one word per thing and keep it everywhere.
