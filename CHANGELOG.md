# Changelog

Every release gets an entry here: the version, what changes for users, what was checked on the
device (with date, device and commit) and what is known to be open.

## 0.1.0 Beta 3

Repairs since Beta 2, no new features. The check on the device is still to be done.

### Widgets

- The widget bar could stay empty after a start until some widget got new data. It is there after
  every start now.
- A widget whose code never ends could crash the display again and again: the display forgot with
  every crash which widget it was. It remembers that now, also when the widget hangs while its
  large view is only being built. The second time within six hours the widget is switched off and
  shown as faulty, and everything else goes on. Switched off and on again, it gets a new chance.
- On a busy device a harmless widget is no longer taken for one that hangs.
- Known to be open: in a few rare cases the display cannot tell which widget hangs, for example in
  an animation that follows the screen. Such a widget is stopped, but not switched off.

### Updates

- A security update that was stopped is not built again until Debian has newer fixes.

## 0.1.0 Beta 2

New since Beta 1. It is covered by the tests and by reference pictures of the tablet and the phone
page. Installed on the Winpad X9 from a USB stick on 25 December 2026 (`ad5c299`), where it has
run since. The full check list has not been gone through.

### Photos on the whole screen

- Settings › Slideshow has the switch "Full screen", on the tablet and on the phone page, and the
  control bar has a button for it. The photos then use the whole screen, without the widget bar. A
  tap still shows the dock, and an opened widget gets its usual place with the bar beside it.
- On the whole screen every photo slowly zooms in or out while it stands, for a minute at most. The
  zoom can be switched off. The load it puts on the Winpad X9 has not been measured yet.
- The time can be shown over the photos. It is off at first.
- The full screen can follow a schedule, for example photos only in the evening. The button of the
  control bar then counts until the next change.

### Family calendar

- A new widget shows the next appointments of up to five calendars, day by day: Google, Apple,
  Outlook, Nextcloud and every other calendar with an address in iCal format. It only reads.
- The address of a calendar is a secret. It is stored apart from the other settings and never shown
  again, neither on the tablet nor on the phone page.
- Not tried with a real calendar on the device yet.

### Settings

- A setting just changed no longer jumps back to its old value for a moment, neither on the tablet
  nor on the phone page.
- An address in a list, for example an own feed, that is too long to be stored is refused with a
  notice. Before, it was left out silently.

### Updates

- Security updates are built from the code of the last release, so new features reach a frame with
  a release only.

## 0.1.0 Beta 1

The state is described in [`README.md`](README.md) and [`docs/updates.md`](docs/updates.md). What
follows is what was added since the first description. "Open" at the end says what was checked on
the device.

### Country and availability

- The frame asks once for its country, after the language and before the question for place
  names. It suggests one from the time zone or the language. A device that was set up earlier keeps
  its country and is not asked.
- General › Country and region lists the countries the widgets know and, under "Other country",
  all 249 countries of ISO 3166 with a search. Their names come in the language of the frame.
- A widget names the countries or the area where it is useful. Where it does not run it cannot be
  switched on. When you change country or place, the frame first says which widgets that switches
  off and which come back, and only then changes. Nothing is deleted: settings stay, and a switched
  off widget comes back once country and place fit again.

### Widget page

- Settings › Widgets looks the same on the tablet and on the phone page, in the style of an app
  store: a search, the filters All, Active, Off and Set up, the widgets of your country first, then
  the worldwide ones by topic, and the others in a folded group "Other countries". The old group
  "More" is gone in every language.
- Every widget has a page with what it does, where it runs and which sources it uses.
- Search settings can suggest entries before you type, with a second line for each.

### News

- The news widget reads from a list of 45 sources of 16 providers in the six languages of the frame:
  tagesschau, heise online, BBC News Arabic, France 24 Arabic, ANSA, Adnkronos, Governo italiano,
  Protezione Civile, Euronews, GOV.UK, the European Commission, UNRIC, vie-publique.fr, NPR, The
  White House and Deutsche Welle. You choose up to eight, and the
  frame offers those for your country and language first. A sentence under each one says what its
  terms allow.
- Only tagesschau and BBC News Arabic show pictures. heise online and France 24
  Arabic now show text only, like every other source. A story without a photo is a text card with
  the headline and the source, on the small card and in the large view.
- A story in another language than the frame carries a mark such as EN.
- You can enter up to five feeds (RSS or Atom) yourself, on the tablet with the on-screen keyboard
  and on the phone page. They always show as text cards, and no picture is loaded from them. The
  frame fetches such an address itself, so the site sees the address of your internet connection.
- The phone page lists the news the frame shows, with source, time and a link to the article, under
  the widget in "On the Frame Now". The tablet has no browser and names the source only.

### Dock and large views

- A tap on the screen now also shows a dock: a floating glass pill at the bottom with one symbol
  for each widget that has a large view and data, in the order of the settings. A dot marks the
  widget shown, a tap on a symbol shows that widget, and the settings symbol stands at its end.
  The dock goes away with the control bar. Swiping up and down in a large view still changes the
  widget.
- Every large view has a settings symbol beside its close button. It opens the page of that widget
  under Widgets. The settings symbols of the control bar and of the widget bar are gone, the
  general settings open from the dock.

### Countdown

- Only entries that count since a day report round numbers. The mark "100 days left" of an entry
  that counts down is gone.

### Look

- A new logo: the four corners of a picture frame and an eight-pointed star inside, as lines. It
  shows at the start, in the icon of the phone page and in the browser tab.

### Screen

- A short press on the power button and the night rest now switch the panel off completely, light
  included. Before, the tablet only showed black and kept its backlight on. A tap or the button
  brings the picture back as before.

### Hardening

- An own feed is read only over https, only from a name on the internet, and never from an address
  inside the home network. This includes public IPv6 addresses of the own network and an IPv4
  address wrapped in IPv6. The check uses the address the frame connects to, not only the name.
- A redirect to another host is refused, a feed with a document type definition is not read, and a
  list takes an address only once.
- A bad link in a feed leaves out that story and no longer fails the whole fetch.
- The service ignores a repeated stop signal while it is already stopping.

### Open

- The check on the device for the rest of the above. Checked on 13.12.2026 on the Odys Winpad X9
  (update `2026-12-13.glass`): the dock, the settings symbol of the large view, the swipe in the
  widget bar, the new logo, the panel switching off completely and the news without DER SPIEGEL.
- A changed country reaches the Wi-Fi when the Wi-Fi starts, so after a restart of the frame. How
  the Wi-Fi chip then treats the channels is to be seen on the device.
