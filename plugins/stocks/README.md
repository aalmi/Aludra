# Plugin `stocks`: quotes of chosen shares

Sources: [Finnhub](https://finnhub.io) for quotes and the search (US exchanges, needs a free
access key that the user enters), [Frankfurter](https://frankfurter.dev) for the reference rate of
the European Central Bank (US dollar to euro, version 2 of its interface with the bank named as
the provider, `/v2/providers/ecb/rate/usd/eur`, so the rate is the bank's and not a blend of
several sources). Quotes are fetched every 5 minutes, the rate every
6 hours. The shares are asked for one after the other. A run stops asking after 22 s (the service
ends it at 30 s and would keep nothing) or at the first failed request. Shares not asked for in
that run keep their last prices, each for up to two hours after it was fetched (`MAX_AGE_S`):
then it is dropped, so that the frame does not show old prices as current ones. After the source refused
the key, the next request follows in an hour (a new key is fetched at once, as every change of
the settings).

## Settings

| Key | Type | Values | Meaning |
|---|---|---|---|
| `key` | `secret` | letters, digits, `_`, `-`, up to 80 | Finnhub access key. Never given to a display. `settings.key` in the state is only `true`/`false` |
| `symbols` | `search`, up to 8 | list of `{"value": "<symbol>", "label": "<name>"}` | the chosen shares in the order of the user |
| `currency` | `choice`, display only | `eur` (default), `usd` | currency the display shows. `data` is always in US dollars. The display converts with `usd_to_eur` |

Context used: none.

`setup` (then `data` is `null`), a key of `messages` in `plugin.json` that the service turns into the
sentence in the language of the frame:

- no key: `key` („Für Aktienkurse in den Einstellungen den Zugangsschlüssel eintragen.“)
- no symbol: `symbols` („In den Einstellungen Aktien auswählen.“)

Search (`key` = `symbols`): shares, ADR, ETP and REIT on US exchanges. A symbol with a dot is offered
only when one letter follows it (a class of shares such as `BRK.B`, not a listing abroad such as `.DE`),
up to 8 results, `value` = symbol, `label` = name (up to 60 characters). Without a key or when the
source refuses the key the search answers `setup`.

## `data`

All amounts are US dollars, not rounded.

| Field | Type | Meaning |
|---|---|---|
| `quotes` | list | one entry per chosen share that has a price, in the order of `symbols` |
| `quotes[].symbol` | string | ticker symbol |
| `quotes[].name` | string | name as chosen (`label`), may be `""` |
| `quotes[].price_usd` | number | current price |
| `quotes[].change_usd` | number | change since the previous close |
| `quotes[].change_percent` | number | the same in percent |
| `quotes[].high_usd`, `quotes[].low_usd` | number or `null` | high and low of the day |
| `quotes[].previous_close_usd` | number or `null` | previous close |
| `quotes[].fetched` | integer | when this price was fetched, Unix seconds |
| `usd_to_eur` | number or `null` | euros per US dollar. `null` until the rate has been fetched once, and again when it could not be renewed for four days |
| `fetched.quotes` | integer or `null` | when the oldest of the prices in `quotes` was fetched, Unix seconds. After a run that asked for every share, the time of that run (also when no share had a price). `null` while there is none |
| `fetched.rate` | integer or `null` | when the rate was fetched |
| `error` | string or `null` | result of the last quote request: `null` (fine), `key_rejected`, `rate_limited`, `unavailable`. `no_quotes` when every share was asked for and the source had a price for none of them (symbols it does not know) |

Example:

```json
{
  "quotes": [
    {
      "symbol": "BSPA", "name": "Beispiel Ag",
      "price_usd": 191.57, "change_usd": -1.21, "change_percent": -0.6266,
      "high_usd": 193.36, "low_usd": 190.4, "previous_close_usd": 192.78,
      "fetched": 1795599700
    }
  ],
  "usd_to_eur": 0.9,
  "fetched": {"quotes": 1795599700, "rate": 1795590000},
  "error": null
}
```

## Notes for the display part

- Euro: multiply `price_usd`, `change_usd`, `high_usd`, `low_usd`, `previous_close_usd` by
  `usd_to_eur`. `change_percent` stays. While `usd_to_eur` is `null`, show US dollars even if
  `currency` is `eur`.
- With `error` set, `quotes` holds for every chosen share the newest price there is that is less
  than two hours old (possibly none), and `fetched.quotes` is the time of the oldest of them.
  The sentences: `key_rejected` „Der Zugangsschlüssel wird nicht
  angenommen.“, `rate_limited` „Zu viele Abfragen, bitte später erneut.“, `unavailable` „Die
  Kurse sind gerade nicht abrufbar.“, `no_quotes` „Für die gewählten Aktien gibt es keine
  Kurse.“ Without quotes the card shows the sentence. Beside quotes the large view shows only
  the time of the oldest price under its title, no sentence.
- A price is shown for less than two hours after its `fetched` (`fetched.quotes` for data
  without it), by the clock of the device. The data part drops older prices when it runs, but
  it does not run while the frame has no network (router off over night): then the display part
  drops them itself (`StocksModel.qml`, at the moment the next one runs out, also while no part
  is in view). When no price is left that way, it says „Die Kurse sind gerade nicht abrufbar.“
- When fewer quotes are left than the page of the card that is showing begins with, the card
  shows the first page.

## Tests

`./check unit --only plugins/stocks`: the answers in `tests/data/` are
invented after the documented shape of the source (the source needs a key and was not queried).
