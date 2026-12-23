# Data sources

The frame talks to the internet only for what you switch on. Each widget that needs data from
outside is a plugin, and each plugin lists the hosts it may reach in its `plugin.json`
(`network`). The service lets it reach no others. Every request names the program honestly as
`Aludra/<version>` with the address of the project, never as a browser.

This page is a technical summary, not legal advice. The text at the linked address is what
counts, and it may have changed since it was read.

## Sources of the plugins

"Limit" names what the terms say and how often a frame asks.

| Source | Plugin | Own key | Terms | Limit |
|---|---|---|---|---|
| Open-Meteo, forecast and air quality | [`weather`](../plugins/weather/README.md) | no | [terms](https://open-meteo.com/en/terms), [licence](https://open-meteo.com/en/licence) | Free tier for non-commercial use, under 10,000 requests a day per address. Two requests every 20 minutes |
| Open-Meteo, precipitation outside the radar | [`rain`](../plugins/rain/README.md) | no | as above | as above. Every 5 minutes, every 10 while the hour is dry |
| Open-Meteo, cloud cover at night | [`nightsky`](../plugins/nightsky/README.md) | no | as above | as above. Once an hour |
| Deutscher Wetterdienst radar, over Bright Sky | [`rain`](../plugins/rain/README.md) | no | [Bright Sky](https://brightsky.dev/), [DWD](https://www.dwd.de/DE/service/rechtliche_hinweise/rechtliche_hinweise_node.html) | No quota named. Every 5 minutes, every 10 while the hour is dry. Germany and a strip around it |
| NOAA Space Weather Prediction Center, Kp forecast | [`nightsky`](../plugins/nightsky/README.md) | no | [NOAA disclaimer](https://www.weather.gov/disclaimer) | No quota named. Once an hour |
| tagesschau | [`news`](../plugins/news/README.md) | no | [feed page](https://www.tagesschau.de/infoservices/rssfeeds) | Private, non-commercial use only. 60 requests an hour, known only at second hand. The plugin stops at 50 and needs up to 24 in a regular hour |
| heise online | [`news`](../plugins/news/README.md) | no | [feed overview](https://www.heise.de/news-extern/news.html) | No rate named. Text only, no pictures. Every 20 minutes |
| BBC News Arabic | [`news`](../plugins/news/README.md) | no | [terms of use](https://www.bbc.co.uk/usingthebbc/terms-of-use/) | Personal use. The feed is valid for 15 minutes. Every 20 minutes |
| France 24 Arabic | [`news`](../plugins/news/README.md) | no | [legal notice](https://www.francemm.com/en/legal-notice) | Personal and private use. Text only, no pictures. Every 20 minutes |
| ANSA | [`news`](../plugins/news/README.md) | no | [feed page](https://www.ansa.it/sito/static/ansa_rss.html) | Non-commercial use, only shown as in a feed reader, headlines not on a public website. No pictures. Every 20 minutes |
| Adnkronos | [`news`](../plugins/news/README.md) | no | [feed page](https://www.adnkronos.com/rss) | Non-commercial use, not shown in public. Its pictures are not loaded. Every 20 minutes |
| Governo italiano | [`news`](../plugins/news/README.md) | no | [legal notice](https://www.governo.it/it/note-legali) | CC BY 3.0, named as „Governo italiano (governo.it), CC BY 3.0“ in the large view. Every 20 minutes |
| Protezione Civile | [`news`](../plugins/news/README.md) | no | [legal notice](https://www.protezionecivile.gov.it/it/approfondimento/note-legali-0/) | CC BY 4.0, named with the fixed wording the notice asks for and the licence in the large view. Only the Italian entries are taken. Every 20 minutes |
| Euronews | [`news`](../plugins/news/README.md) | no | [terms and conditions](https://www.euronews.com/terms-and-conditions) | Personal, non-commercial home use. Nothing changed but cut at the end, only the latest reports kept. Its pictures are not loaded. Every 20 minutes |
| GOV.UK | [`news`](../plugins/news/README.md) | no | [terms and conditions](https://www.gov.uk/help/terms-conditions) | Open Government Licence v3.0, named in the large view. Every 20 minutes |
| European Commission | [`news`](../plugins/news/README.md) | no | [legal notice](https://commission.europa.eu/legal-notice_en) | CC BY 4.0 with „© European Union“, named in the large view. A cut is marked with „…“. Its pictures are not loaded. Every 20 minutes |
| UNRIC | [`news`](../plugins/news/README.md) | no | [terms of use](https://unric.org/de/nutzungsbedingungen/) | Personal, non-commercial use, no passing on, named as „UN Information (UNRIC, unric.org)“ in the large view. German and Italian. Its pictures are not loaded. Every 20 minutes |
| vie-publique.fr | [`news`](../plugins/news/README.md) | no | [use of contents](https://www.vie-publique.fr/utiliser-nos-contenus) | Licence Ouverte 2.0, named with source and date of the report in the large view. A cut is marked with „…“. Its pictures are not loaded. Every 20 minutes |
| NPR | [`news`](../plugins/news/README.md) | no | [terms of use](https://www.npr.org/about-npr/179876898/terms-of-use) | Personal, non-commercial use, every report names „NPR“, headline and text not changed but cut at the end with „…“. No link possible on the tablet. Its pictures are not loaded. Every 20 minutes |
| The White House | [`news`](../plugins/news/README.md) | no | [copyright](https://www.whitehouse.gov/copyright/) | Works of the US government are not protected by copyright, named as „The White House (whitehouse.gov)“ in the large view. The feed is large (about 570,000 characters), the plugin accepts up to 1.5 MB. Its pictures are not loaded. Every 20 minutes |
| Deutsche Welle | [`news`](../plugins/news/README.md) | no | [free use of DW content](https://corporate.dw.com/en/free-use-of-dw-content/a-77069962) | Private, non-commercial use only, nothing published. German, English, Arabic and Spanish. Its pictures are not loaded. Every 20 minutes |
| Finnhub, stock prices | [`stocks`](../plugins/stocks/README.md) | yes | [terms of service](https://finnhub.io/terms-of-service) | Personal use, 30 requests a second at most. The free key is said to allow 60 a minute. Up to 8 requests every 5 minutes |
| Frankfurter, exchange rate of the European Central Bank | [`stocks`](../plugins/stocks/README.md) | no | [frankfurter.dev](https://frankfurter.dev/) | No quotas. Every 6 hours |
| regio iT Abfall-Navi, bin collection | [`waste`](../plugins/waste/README.md) | no | none found | Nothing named. Two requests every 12 hours |
| Tankerkönig, fuel prices | [`fuel`](../plugins/fuel/README.md) | yes | [terms](https://creativecommons.tankerkoenig.de) | Not more often than once in 5 minutes, one request a minute. Every 10 minutes plus a random delay of up to 2 minutes |

Notes on the table:

- **News.** No news source is preset. You choose each one yourself, and a sentence on its terms
  stands below it in the list. Pictures are loaded only for tagesschau and BBC News
  Arabic, two of the four sources the plugin had before its list of sources. The owner of the
  project decided so on 08.12.2026: these two keep their pictures, heise online and France 24
  Arabic show text only from then on. The pictures come from the picture hosts of the same
  sources, are held in memory only and are shown with the source named. Every other source shows
  text only, because its terms do not clearly allow its pictures.
- **Links to the articles.** The frame names the source on every card. Its phone page lists the
  news the frame shows, under the widget in "On the Frame Now", with source, time and a link to
  the article on the site of the source. This is how the terms that ask for a link are met, as far
  as a device without a browser can meet them. The phone page answers your home network and
  paired devices only. It is no public website, so the sources that allow only private use (ANSA,
  Adnkronos, Euronews) are linked as well. A link opens without telling the site the address of
  the frame. Your own feeds are listed and linked the same way.
- **Your own feeds.** Besides the list you may enter up to five feeds (RSS or Atom) of your own.
  The project does not choose them, does not read their terms and does not judge what they bring:
  you decide what your household reads, and the terms of such a feed bind you. The frame fetches
  each address itself, every 20 minutes, so the site sees the address of your internet connection.
  Only https addresses with a name on the internet are taken, never one in your home network or
  on the frame itself, and an own feed is always shown as text: no picture is loaded from it.
- **Your calendars.** The [family calendar](../plugins/appointments/README.md) fetches up to five
  addresses you enter, every 30 minutes, and sends nothing but the request. So the provider of a
  calendar, which you chose, sees the address of your internet connection. The same rules hold as
  for your own feeds: https only, and never an address in your home network. Whoever knows the
  address of a calendar can read it, so the frame keeps it as a secret and never shows it again.
- **Bin collection.** No terms of regio iT could be found, so nothing allows the requests and
  nothing forbids them. The plugin ships switched off and says so when you turn it on.
- **Keys.** Finnhub and Tankerkönig each want a key of your own, free at the time of writing. It
  is stored on the frame as a secret and never leaves it except in the request to that source. The
  repository holds no key.
- **Credits.** The sources are named in the large view of each widget and under the licences and
  sources in the settings.

The plugins `clock`, `countdown`, `earth`, `guests` and `sky` ask nothing from outside. They
compute what they show on the frame.

## What goes out without a plugin

Three things, and nothing beyond them:

- **The clock.** The frame sets its clock over the internet with NTP, from the time servers of
  Debian.
- **Place search.** A place you search for in the settings is looked up by name at the geocoding
  service of [Open-Meteo](https://open-meteo.com/en/terms), which answers with data from
  [GeoNames](https://www.geonames.org/). One request per search, on the same terms as the weather.
- **Place names of photos.** To name the place of a photo, the frame sends the position stored in
  the photo to [OpenStreetMap Nominatim](https://operations.osmfoundation.org/policies/nominatim/).
  The position is rounded to two decimal places, about a kilometre. This is off until you allow
  it: the frame asks once when the first photo with a position turns up, and the switch stays in
  the settings. Each area is asked once and the answer is kept. The frame waits 20 seconds between
  requests and stops at 300 a day. The policy allows one a second at most and asks apps to make
  the service replaceable, so the settings also take the address of a Nominatim of your own.

## Who the terms bind

The terms of the sources bind whoever runs a frame, not the project. Several allow only private,
non-commercial use, among them tagesschau, the free tier of Open-Meteo and the free key of
Finnhub. For the news this holds for every source of the list: each frame fetches for its own
household only, and the terms of a news source do not cover showing its news in a public place. Oil companies
and filling stations may not use Tankerkönig at all. Selling frames with these widgets would need
agreements of your own with the sources.

If you write a plugin for a new source, read its terms first and note in the README of the plugin
what they say. See [plugins.md](plugins.md).
