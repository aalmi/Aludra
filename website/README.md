# Website

Not published yet: the project starts without a website. The pages stay in the repository and are kept
current (`./check unit`), but `.github/workflows/pages.yml` runs only by hand and the legal notice in
`src/site.json` is not filled in. To publish the site, fill in `imprint`, build, set `WEBSITE_PUBLISHED` in
`tests/static/release.py` to `True`, add the `push` trigger of `pages.yml` again and choose "GitHub Actions"
under Pages -> Source in the settings of the repository.

The project page of Aludra: static files for GitHub Pages, no framework, no tracking, no cookies, nothing
loaded from elsewhere. One page per language under its own path (`de/`, `en/`, `es/`, `it/`, `fr/`, `ar/`,
Arabic right to left). The root sends the visitor to the first language of the browser that the site has, and
to English when none matches or without script (nothing is stored). Every page names the six languages in the
header and in the footer, each in its own name. The 404 page follows the same rule. The words are those of the
product (`docs/translations.md`). Code and comments are English.

The tablet on the page shows recordings of the real display (Qt Quick, with the example data of the mock
service), not a rebuilt copy, in the language of the page. Without JavaScript, and with reduced motion, every recording is a still picture
and every section stands in place.

## Where things are

| Path | What |
|---|---|
| `src/site.json` | constants for every language. `home` is the path the site is served under (for the 404 page). `imprint` holds name, postal address and e-mail for the legal notice and the privacy notice (until publication placeholders, this is their one place). The address of the repository is not here: the build takes it from `PROJECT_URL` in `service/frame_service/kit/frame_kit/identity.py`, its one place (until publication a placeholder) |
| `src/text/<lang>.json` | every visible text of one language. A new language is one more file plus its code in `site.json` (`languages`). A right-to-left language sets `"dir": "rtl"` |
| `src/page.html`, `src/parts/*.html` | the page, one part per section. `src/root.html` (forwards to a language), `src/404.html`, and `src/legal.html` for the legal notice (`imprint.html`) and the privacy notice (`privacy.html`) of each language, their texts under `legal` in `src/text/<lang>.json` |
| `assets/base.css`, `sections.css`, `motion.css` | tokens and type, layout, movement. Only logical properties (`margin-inline-start`, not `margin-left`) |
| `assets/site.js` | plays recordings only while in sight, the showcase, the counter (in the digits of the language), the reveal, closing the choice of language. The page works without it |
| `assets/video/<lang>/`, `assets/img/<lang>/` | recordings and pictures of each language, made by the tools below from example data only (`assets/img/icon.svg` and `apple-touch-icon.png`, the logo on a black tile, are shared. `branding/README.md` says how they are made) |
| `assets/font/` | Inter (latin subset) and Noto Sans Arabic (Arabic subset, loaded only where Arabic is shown), both fonts of the display, with their licences, the SIL Open Font License 1.1 |
| `de/` … `ar/`, `index.html`, `404.html` | **generated**, do not edit. Change `src/` and build |

The privacy notice describes the website, not the frame: GitHub Pages as host (it sees the visitor's
address), no cookies, no storage in the browser, nothing from other servers. A change that breaks one of
these (a counter, a font from elsewhere, a different host) changes that text in the same commit.

## Build

```sh
python3 website/tools/build.py                   # pages from src/ (only the standard library)
python3 website/tools/build.py --check           # are the pages current? (part of ./check unit)
website/tools/videos.sh [language ...]           # recordings of the display (Docker, about 5 minutes a language)
python3 -m remote.tools.shots --out /tmp/remote  # pictures of the phone page in every language (headless Chrome)
python3 website/tools/images.py /tmp/remote      # the website's pictures of the phone page from those (cwebp)
python3 website/tools/doc_images.py              # the pictures of the README and docs/ from the website's (cwebp)
python3 website/tools/font.py                    # web fonts (fontTools, only when a font changes)
python3 website/tools/preview.py <file.html>     # one self-contained file (German), at most 12 MB
```

`videos.sh` builds the display in its tools container, starts the mock service and records the scenes of
`tools/record/RecordCase.qml` (main view, portrait, weather, news, sun and moon, earth, and a close-up of the
clock at twice the size) in a headless compositor with software rendering, once per language, and takes the
still pictures of `tools/record/tst_stills.qml` (the QR code that pairs a phone, the question about an update). The renderer grabs 6 to 20 frames
a second, below the device's 60. Every frame keeps the time it was taken, so the videos run at real speed with
some frames repeated. Each video loops by fading its end into its beginning. The frames of a language are
removed once its videos are made (over a gigabyte each).

## Look at it

```sh
python3 -m http.server 8000 --directory website  # then open http://localhost:8000/
node website/tools/shots.mjs /tmp/shots          # full-page pictures at 390, 768, 1280, 1600 px
node website/tools/motion.mjs /tmp/motion desktop   # frame times while scrolling, pictures, video
```

Both start Chrome headless with a profile of their own in a temporary folder. `shots.mjs` prints every place
where the page scrolls sideways or a text is cut off. `motion.mjs` scrolls the fresh page once and prints the
frame times next to those of an empty page, then takes pictures (tablet turned, each showcase step) and records
the scroll as `<shape>-scroll.mp4` (needs Docker for ffmpeg).

## Publish on GitHub Pages

`.github/workflows/pages.yml` publishes the site after every push to `main` that changes `website/`, and by
hand (`workflow_dispatch`). It fails unless `build.py --check` passes, so commit the built pages with their
sources. It uploads this folder without `src/`, `tools/` and this README (the pages load none of them) and
deploys it with `actions/deploy-pages`. Only its deploy job may write, and only to Pages
(`tests/build/test_workflow.py`).

Once, in the settings of the repository: Pages → Source: GitHub Actions. If the site lives below a path (for
example `https://aalmi.github.io/Aludra/`), set `home` in `src/site.json` to that path and build.

## Before publishing

- Fill in the placeholders (`tests/static/release.py`), each in
  its one place: the address of the repository (`PROJECT_URL` in
  `service/frame_service/kit/frame_kit/identity.py`, already set), the contact address in `SECURITY.md`, the
  copyright holder in `NOTICE` and `imprint` in `src/site.json`. Then build. `./check --release` fails until
  all are filled. Switch on private vulnerability reporting in the
  settings of the repository.
- Check that the statements still hold: tested devices, the state of the first release, the list of
  widgets and the planned ones (`src/text/*.json`).
- Record the videos again when the display has changed (`tools/videos.sh`), also when the name of the product
  in the texts of the display changes.
