# Branding

The project is called **Aludra**, after the star η Canis Majoris: a picture frame with a star in it.

- `logo.svg`: the logo: the four corners of a picture frame and an eight-pointed compass star inside, as lines
  only. Single colour (`currentColor`), chosen 2026-12-13. It follows the logo of 2026-12-02 (two corners and a
  filled star with four curved rays, too close to the Gemini sign) and that of 2026-11-25, which had a tablet
  where the star is.
- `logo-tile.svg`: the logo in white on a black tile, for home-screen and app icons.
- `logo-tile-180.png`: that tile at 180 × 180, the icon an iPhone puts on its home screen. Drawn by
  `start_logo.py --tile`. `remote/page/apple-touch-icon.png` and `website/assets/img/apple-touch-icon.png` are copies.
- `logo-boot.svg`: reference for the boot screen: white on black, the four corners draw themselves, the star
  appears, then the bar fills. On the device logo and bar stand from the first moment and the bar fills with
  the start (drawing the corners would make the logo that is already there vanish first).
- `start_logo.py`: draws the logo as the picture of the start, `display/qml/app/start-logo.png` (192 × 192,
  grey 245 on black, a stroked outline), and the strips of the bar below it, `start-bar.png`. The framebuffer before the display
  and the display's start view show these files unscaled, so the change from one to the other moves no pixel.
  With `--tile` it draws `logo-tile-180.png` from the same outline.

After a change of the logo:

```sh
python3 branding/start_logo.py display/qml/app
python3 branding/start_logo.py --tile branding/logo-tile-180.png
cp branding/logo-tile-180.png remote/page/apple-touch-icon.png
cp branding/logo-tile-180.png website/assets/img/apple-touch-icon.png
```

The same outline stands in `remote/page/icon.svg` and `website/assets/img/icon.svg` (the tile with round
corners, the icon of a browser tab) and in the header and footer of the website (`website/src/`; after a change
run `python3 website/tools/build.py`). `tests/build/test_start_logo.py` checks that every copy is the logo of
`logo.svg`. The one deliberate exception: these tab icons and the website mark (26 pixels) have the same shape
with stroke 3.0 instead of 1.4, because 1.4 units is under half a pixel at that size.

Geometry (96 × 96 grid): lines only, `fill="none"`, `stroke="currentColor"`, stroke width 1.4, round caps and
round joins, for everything. The frame is four corners with a radius of 4: each is an arm of 6.6, a quarter
circle and an arm of 6.6, between x 12 and 84 and y 22.6 and 73.4 (centre lines). The star stands in the
centre (48, 48) and is one closed line of 16 points: four long tips at radius 19.6 (on the axes), four short
tips at 16.1 (on the diagonals) and eight inner points at 5.4, between them. The paths are in `logo.svg`.
Keep a clear space of 12 units around the logo.
Do not add gradients, shadows or a second colour. The word mark is "Aludra" in Inter, weight 600, letter
spacing −0.025 em.

Name and logo are not covered by the licence of the code. Who may use them, and how, says
[`TRADEMARKS.md`](../TRADEMARKS.md).
