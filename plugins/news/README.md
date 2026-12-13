# Plugin `news`: headlines, with a picture where the source allows it

The sources are a catalog in `sources.json`, checked by `catalog.py`. An operator (tagesschau,
heise ...) names its terms once: the day they were read, where, the verdict for text and for
pictures, and the row of `docs/data-sources.md` that explains them. Each of its sources is one
feed or one section of its interface, with language, countries, category, the most items it
gives (`max_items`) and the most bytes its answer may have (`limit_bytes`). A source may also
carry `max_chars` (headline and text together are cut to that many characters, for terms such
as "at most 250 characters per entry"), `link_filter` (only items whose link holds this text,
`/it/`) and `order` (tagesschau: breaking news or finance reports first).

Besides them the catalog has ANSA, Adnkronos, Governo italiano and Protezione Civile (Italian),
Euronews in all six languages of the frame, GOV.UK and the European Commission (English), UNRIC
(German, Italian), vie-publique.fr (French), NPR and The White House (English) and Deutsche Welle
(German, English, Arabic, Spanish), all of them text only. Only the four sources of before the catalog carry `legacy`: tagesschau.de (home
page, sections Wirtschaft, Sport, Ausland, Wissen and the news of each German state), heise
online, BBC Arabic and France 24. Only they may stand on terms judged `unclear`.
Of them only tagesschau and BBC Arabic keep their pictures, as the owner decided on
08.12.2026 (`catalog.LEGACY_PICTURES`). heise and France 24 show text only. Every other source
needs terms that allow its text, and it shows no picture unless its terms allow pictures as well
(`pictures` of the operator). The checks are in `catalog.check` and `tests/test_catalog.py`
(every host in `network`, the languages and countries of `plugin.json` those of the catalog,
terms read within the year and not on a day to come, a row in `docs/data-sources.md` and a
credit for every operator).

Every source of the list is read for the household of the frame only: their terms allow
private, non-commercial use, and none of them covers showing the news in a public place
(`docs/data-sources.md`).

Besides the catalog the user may enter up to five feeds of their own (`own_sources`, `own.py`).
The project neither chooses nor judges them: the user decides for the household (decision of the
owner, 08.12.2026). They stand with the headlines, in the order of the user after the sources of
the catalog, each with the language the user gave it. They are always text: of an own feed no
picture address is read at all. They are read like the feeds of the catalog, every 20 minutes,
at most 10 items and 1 MB each, a document type definition refused (`feeds.parse`). The id of an
own source is `own-` and the start of the SHA-256 of its address, name and language, so the kept
items change with any of them. A source on a host of an operator of the catalog counts in that
operator's hour (`hourly_limit`), still as text and under the name of the user. Names lose
control signs, signs of no width and signs that turn the direction of text (U+202E). The service
lets the data part reach the host of each stored address and nothing else, on port 443 and only
where the name leads to an address on the internet (`docs/plugins.md`). Before an entry is
stored, `check` (`checking.py`) fetches it once: it answers with the name of the feed where the
user typed none (its host where the feed has no title), or with the key of a sentence:
`own_not_allowed` (the service refused the address), `own_redirected` (a redirect leads to
another host), `own_too_large`, `own_unreachable`, `own_no_feed` (an error status, no RSS or
Atom, no entry with a title).

No source is preset. Until one is chosen, `fetch` asks nobody and answers `setup`. The chosen
sources are fetched every 20 minutes, each one on its own (a failing source is repeated alone,
its last items stay for up to two hours, `MAX_AGE_S`, then they are dropped, so that the frame
does not show the news of the morning in the evening as current ones).

Title and text of a feed entry lose their markup and HTML entities. From a source with pictures
only items with a picture are taken. An attachment that says it is sound or film (`type`,
`medium`) is no picture, and a picture address longer than 500 characters is not taken
(`pictures.ADDRESS_LENGTH_MAX`). From a source without pictures no picture is ever asked for,
and its items are marked `text_only`. The BBC names a small preview in its feed. The same
address serves the sizes 640 and 1024 (`feeds.py`). The link of an item is kept in `url` (https only,
at most 500 characters, without the part after `#`). When an entry was published is read from
`pubDate` of RSS, from `published`, `updated` or `dc:date` of Atom and from `date` of tagesschau.de
(`published`). A date that cannot be read leaves it `null`.

An operator may name a limit of requests per hour (`hourly_limit`). tagesschau.de allows private
use with at most 60 requests per hour (`docs/data-sources.md`), the catalog grants 50. `budget.py`
writes the time of every request to the interface (successful or not) into `files_dir`
(`<operator>-requests.json`) and grants no more within any hour. Sources that are due beyond
that keep their last items and are asked when the oldest request is an hour old. The other
sources go on meanwhile. The note is gone after a restart of the device. Eight sections of
tagesschau.de need 24 requests in a regular hour. Requests for pictures are not counted: the
limit is known for the interface only.

## Settings

| Key | Type | Values | Meaning |
|---|---|---|---|
| `sources` | `search` with `max` 8 and `browse` | ids of the catalog | the sources to fetch. The search offers every source of the catalog, those for the country of the frame first, then those in its language, then the others. Each hit names the source and its section and, below, the language and a sentence on its terms. An id the catalog no longer has is left out |
| `own_sources` | `list` with `max` 5 and `check` | entries `{"address", "name", "language"}` | feeds the user enters: `address` (`url` with `network`, https only), `name` (empty: the name from the feed, else the host), `language` (`de`, `en`, `es`, `it`, `fr`, `ar`, a new entry starts at the language of the frame) |
| `category` | `choice` | `headlines` (default), `world`, `business`, `tech`, `sports`, `science`, `regional` | category the display shows. A category that no chosen source has gives way to the first of `data.offered`. All offered categories are in `data`, so switching needs no request. The plugin only uses it to load large pictures for the shown category first |

Context used: `country` and `language`, for the order of the search. `setup` while no source is
chosen: `sources`, the key of the sentence under `messages` in `plugin.json` („In den
Einstellungen die Nachrichtenquellen wählen.“).

## `data`

| Field | Type | Meaning |
|---|---|---|
| `categories` | object | one list of items per category. All seven keys are always there, a list may be empty. The items of the chosen sources of a category alternate, in the order of the catalog. The lists are cut from their ends so that `data` stays below the limit of the service |
| `offered` | list | the categories of the chosen sources, in the order of the seven keys |
| `fetched` | object | per chosen source id: when it was last fetched successfully, Unix seconds, or `null` (never, or two hours ago or longer: its items are gone) |

One item:

| Field | Type | Meaning |
|---|---|---|
| `title` | string | headline, up to 200 characters (`max_chars` of the source may cut it shorter) |
| `topline` | string or `null` | line above the headline (tagesschau only), up to 80 characters |
| `text` | string or `null` | first sentence or teaser, up to 400 characters (with `max_chars`: what is left after the headline, `null` below 20) |
| `feed` | string | id of the source in the catalog, `own-…` for an own source |
| `source` | string | name of the operator: `tagesschau`, `heise online`, `BBC Arabic`, `France 24` ... |
| `site` | string | where the source is at home, as it is printed next to its name: `tagesschau.de`, `heise.de` ... Some terms ask for a link next to the news. A tablet without a browser prints the address instead |
| `url` | string or `null` | the article (`https://…`). The phone page opens it from `links` (below) |
| `published` | integer or `null` | when the source published it, Unix seconds, `null` where the feed names no readable date |
| `attribution` | string or `null` | the sentence the terms of the operator ask to show with its news (Governo italiano, Protezione Civile, GOV.UK, European Commission, UNRIC, vie-publique.fr, The White House), `null` if they ask for none. The large view shows it whole above its footer |
| `text_only` | boolean | `true` for a source without pictures: the item never has one, the display shows the text card |
| `fetched` | integer | when its source last delivered it, Unix seconds (the time of `fetched` of its source id) |
| `credit` | string or `null` | picture credit (tagesschau only), up to 60 characters |
| `breaking` | boolean | breaking news (tagesschau only) |
| `language` | string | language of the source (`de`, `ar` ...). `ar` is written right to left |
| `image` | string or `null` | `file:<name>`: the picture for the card (about 640 wide), stored by the plugin. `null` while it is not downloaded and always for `text_only` |
| `image_large` | string or `null` | `file:<name>`: the picture for the large view (up to 1280 wide). Loaded for the shown category, `null` otherwise or until it is there |
| `image_aspect`, `image_large_aspect` | number or `null` | width / height of the stored pictures, read from their files, so that the display decodes them no larger than their boxes. `null` without a picture. A picture is stored only if its first 256 kB tell its size (JPEG, PNG, WebP) and no side is longer than 4096 |
| `image_url`, `image_large_url` | string or `null` | addresses the pictures come from (`https://…`). Only for the web page of API version 1, which loads pictures itself. A display part must not use them |

Example (lists shortened):

```json
{
  "categories": {
    "headlines": [
      {
        "title": "Eine erfundene Überschrift",
        "topline": "Beispielthema",
        "text": "Erster Satz der erfundenen Meldung.",
        "feed": "tagesschau-headlines",
        "source": "tagesschau",
        "site": "tagesschau.de",
        "url": "https://nachrichten.example/meldung.html",
        "published": 1795599000,
        "attribution": null,
        "text_only": false,
        "fetched": 1795599700,
        "credit": "Beispielagentur",
        "breaking": false,
        "language": "de",
        "image": "file:3f2a9c0d1b7e4a55.jpg",
        "image_large": "file:9b1d44e0a7c2f318.jpg",
        "image_aspect": 1.7778,
        "image_large_aspect": 1.7778,
        "image_url": "https://images.example.org/meldung-640.jpg",
        "image_large_url": "https://images.example.org/meldung-1280.jpg"
      }
    ],
    "world": [], "business": [], "tech": [], "sports": [], "science": [], "regional": []
  },
  "offered": ["headlines", "tech"],
  "fetched": {"tagesschau-headlines": 1795599700, "heise-tech": null}
}
```

## `links`

Beside `data` every result names `links` (`docs/plugins.md`): the items of the category
the frame shows, in its order, those with an https address without blank or control character, at most 50. Such an item stays in `data`, only its link is left out, so that one bad entry does not fail the fetch. A date before 1970 or one that cannot be read leaves `published` `null`. Each is `{"title",
"source", "url", "language", "time", "until"}`: `time` is `published`, `until` is `fetched` plus
two hours (`MAX_AGE_S`), when the display drops the item by itself. The phone page lists them
on the page of the widget, in „Gerade am Rahmen“. This is the link the terms of
several sources ask for next to their news (`docs/data-sources.md`). Own feeds are listed and
linked as well. In test mode the stand-ins of the sources serve plain http on this machine. Their
items keep their `url`, but they are no links: the service takes https only.

## Notes for the display part

- Which list to show: `data.categories[category]`, where the category is `settings.category` if
  `data.offered` has it, else the first of `data.offered`. An empty list means: no card.
  The large view offers only the categories of `data.offered`. When
  the chosen list is empty, it says „In dieser Kategorie gibt es gerade keine Meldungen.“
- An item with `text_only` has no picture: the card shows the text card (`NewsTextCard.qml`,
  glass, a fine line above the text, the headline with up to 4 lines, 6 in a narrow card) and
  the large view the text without picture. Where the language of the item is not the one of the
  frame, its code stands in the corner at the end of the reading direction
  (`NewsLanguageTag.qml`).
- Resolve `file:<name>` against the `files` property. A missing picture (`null`) is drawn as a
  plain surface. It arrives with one of the next updates.
- An item is shown for less than two hours after its `fetched`, by the clock of the device. The
  data part drops older items when it runs, but it does not run while the frame has no network
  (router off over night): then the display part drops them itself (`NewsModel.qml`, at the
  moment the next one runs out, also while the card is out of view). When every source has
  failed for that long, no item is left and there is no card.
- Card and large view turn their items the same way: every item is a page of `Pages`, and the
  frame moves the pages with the finger (`pages`, `page`, `turnPage`, `pageOffset`).
  In the card a page is the whole card with its rounded corners, a gap
  apart from the next (`Style.photoSwipeGap`). The items are a circle (`pagesCircular`): after the
  last comes the first, by itself and under the finger, in the card and in the large view.

## Pictures

Pictures are downloaded only from the hosts named in `plugin.json`, at most 2 MB each, and stored
in `files_dir` under a name derived from their address. Pictures no item refers to any more are
deleted. A run stops downloading after about 15 seconds and reports `incomplete`, so the service
calls again soon and the rest follows. An answer that arrives but is no picture that may be shown
(not JPEG, PNG or WebP, size unknown or a side over 4096) leaves its item without a picture and does
not make the run incomplete: asking again soon would bring the same. Its name is noted in
`refused-pictures.json` in `files_dir`, and it is asked for again after six hours. A picture over
2 MB is noted too and never asked for again while an item names it.

## Tests

`./check unit --only plugins/news`: answers in the real shape of each source are in `tests/data/`.
Their reports, pictures and credits are invented (the terms of the sources do not allow publishing
real ones, and `tests/test_recordings.py` keeps it that way). No test needs the internet.
