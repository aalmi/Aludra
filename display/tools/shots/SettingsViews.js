.pragma library
.import "Views.js" as Views

// The settings views of the reference pictures <landscape|portrait>-settings-<name>.png, each
// described by the scenario of the mock service and the steps that lead there (see
// ShotCase.step): "section" opens a section, "tap" taps the part with that object name (a path
// with "/" looks inside a part), "type" types on the keyboard, "layer" changes its layer, "hold"
// keeps a part pressed for the picture, "key" a key, "variants" holds a key until its variants
// show, "notice" shows a hint, "show" shows the
// password, "connection-fails" ends an attempt to connect, "list" stays on the list of the
// sections (portrait only), "reveal" scrolls a part into sight.

const SHARES = [["NRDL", "Nordlicht Energie"], ["HAFN", "Hafenwerk Logistik"], ["ALPQ", "Alpenquell Getränke"], ["KRNK", "Kornkammer Lebensmittel"], ["LMNA", "Lumina Optik"], ["TRVA", "Terrava Agrar"]];
const STATE = {
    "device": {
        "battery": {
            "percent": 100,
            "charging": true
        },
        "software": "2026-06-01"
    },
    "slideshow": {
        "photos": {
            "count": 14,
            "internal": 6,
            "revision": 5
        }
    }
};
const OFFLINE = {
    "wifi": {
        "connected": false,
        "ssid": null,
        "signal": null,
        "address": null
    }
};
const PLAIN_DEVICE = {
    "brightness_adjustable": false,
    "night_rest": {
        "enabled": false
    }
};
// A sealed system with 1.4 waiting for the night, a bundle on the card, and the old layout.
const UPDATE_WAITING = {
    "update": {
        "waiting": {
            "version": "1.4",
            "when": "tonight",
            "tries": 0
        },
        "question": null,
        "check": {
            "result": "installed",
            "version": "1.4",
            "security": true,
            "source": "network",
            "at": 1782285000
        },
        "card": {
            "file": "aludra-1.4.raucb",
            "version": "1.4",
            "result": "waiting"
        }
    }
};
const UPDATE_OLD_LAYOUT = {
    "update": {
        "installable": false,
        "version": null,
        "check": null
    }
};
// The choice of the channel revealed on the frame (seven taps on the version).
const UPDATE_CHANNEL = {
    "update": {
        "channel_shown": true
    }
};
const UPDATE = [["section", "general"], ["tap", "softwareUpdate"]];
const PASSWORD = [["section", "wifi"], ["tap", "network:Gastnetz"], ["show"], ["type", "sommer"]];
const COUNTRY = [["section", "general"], ["tap", "country"]];
const WEATHER_PLACE = [["section", "widgets"], ["tap", "plugin:weather"], ["tap", "framePlace"]];

// `device` changes the section `device` of the example state.
function view(name, steps, device, portraitOnly) {
    return {
        "name": "settings-" + name,
        "steps": steps,
        "portraitOnly": portraitOnly === true,
        "scenario": {
            "state": {
                "slideshow": STATE.slideshow,
                "device": Object.assign({}, STATE.device, device ?? ({}))
            },
            "plugins": {
                "stocks": {
                    "settings": {
                        "symbols": SHARES.map(share => ({
                                    "value": share[0],
                                    "label": share[1]
                                }))
                    }
                }
            }
        }
    };
}

function plugin(id) {
    return [["section", "widgets"], ["tap", "plugin:" + id]];
}

// A view with the test plugins `abroad` (only in France) and `faraway` (only in an area) switched
// off, the plugins of other countries below "Andere Länder".
function withOtherCountries(made) {
    made.scenario.plugins.abroad = {
        "enabled": false
    };
    made.scenario.plugins.faraway = {
        "enabled": false
    };
    return made;
}

// The page "Land und Region" with Germany and France offered, fixed: the plugins add more
// countries over time.
function ofCountry(made) {
    made.scenario.countries = {
        "offered": ["DE", "FR"]
    };
    return withOtherCountries(made);
}

// What the test plugin `every` (display/tests/plugins/every, a setting of every type) has stored
// in the views of the setting types that no shipped plugin uses.
const EVERY = {
    "start": "2027-12-24",
    "birthday": "02-29",
    "events": [["Oma", "02-29", true, "birthday"], ["Kirmes in der Nachbarstadt", "08-15", false, "other"]].map(entry => ({
                "name": entry[0],
                "day": entry[1],
                "weight": 1,
                "yearly": entry[2],
                "kind": entry[3]
            }))
};

// A view below the page of the test plugin `every`. These have no reference picture.
function ofEvery(name, steps) {
    const made = view(name, plugin("every").concat(steps));
    made.scenario.plugins.every = {
        "settings": EVERY
    };
    return made;
}

// The same view in another language (`en`, `ar`), named settings-<name>-<language>, without a
// reference picture (see Views.js).
function inLanguage(made, language) {
    const scenario = JSON.parse(JSON.stringify(made.scenario));
    scenario.state.context = {
        "language": language
    };
    return Object.assign({}, made, {
        "name": made.name + "-" + language,
        "scenario": scenario
    });
}

const OWN_VIEWS = [
    view("list", [["list"]], null, true),
    view("photos", [["section", "photos"]]),
    view("photos-no-wifi", [["section", "photos"]], OFFLINE),
    view("slideshow", [["section", "slideshow"]]),
    view("place-names", [["section", "slideshow"], ["tap", "placeNames"]]),
    view("display", [["section", "display"]]),
    view("display-no-brightness-night-off", [["section", "display"]], PLAIN_DEVICE),
    view("widgets", [["section", "widgets"]]),
    view("widgets-search", [["section", "widgets"], ["tap", "widgetSearch"], ["type", "vorhersage"]]),
    withOtherCountries(view("widgets-other-countries", [["section", "widgets"], ["tap", "away/heading"], ["reveal", "plugin:faraway"]])),
    view("widget-detail", plugin("waste")),
    view("widgets-clock", plugin("clock")),
    view("widgets-weather", plugin("weather")),
    view("widgets-stocks", plugin("stocks")),
    view("widgets-news", plugin("news")),
    view("widgets-waste", plugin("waste")),
    view("widgets-sky", plugin("sky")),
    view("widgets-main-area", [["section", "widgets"], ["tap", "mainArea"]]),
    view("search-hint-keyboard", WEATHER_PLACE),
    view("search-typed-keyboard", WEATHER_PLACE.concat([["type", "Ber"]])),
    view("search-results", WEATHER_PLACE.concat([["type", "Ber"], ["key", "action"]])),
    view("stock-api-key-keyboard", plugin("stocks").concat([["tap", "setting:key/row"]])),
    view("stock-search-results", plugin("stocks").concat([["tap", "setting:symbols/add"], ["type", "nord"], ["key", "action"]])),
    view("street-search-keyboard", plugin("waste").concat([["tap", "setting:street/row"], ["type", "Bei"]])),
    // Since package D3: an own source of the news, its address being typed above the keyboard.
    view("news-own-source-keyboard", plugin("news").concat([["reveal", "setting:own_sources/add"], ["tap", "setting:own_sources/add"], ["type", "blog.example.org/feed"]])),
    view("wifi", [["section", "wifi"]]),
    view("wifi-password-keyboard-lowercase", PASSWORD),
    view("wifi-password-keyboard-uppercase", PASSWORD.concat([["layer", "upper"]])),
    view("wifi-password-keyboard-symbols", PASSWORD.concat([["layer", "symbols"]])),
    view("keyboard-key-pressed", PASSWORD.concat([["layer", "symbols"], ["hold-key", "§"]])),
    // No reference picture: the variants of a held key.
    view("keyboard-variants", PASSWORD.concat([["variants", "e"]])),
    view("wifi-password-error", [["section", "wifi"], ["tap", "network:Gastnetz"], ["show"], ["type", "sommer"], ["key", "hide"], ["connection-fails"]]),
    view("dialog-forget-wifi", [["section", "wifi"], ["tap", "forget"]]),
    view("general", [["section", "general"]]),
    view("date-time", [["section", "general"], ["tap", "dateTime"]]),
    view("about", [["section", "general"], ["tap", "about"]]),
    // Without a reference picture: the software updates.
    view("update", UPDATE, UPDATE_WAITING),
    view("update-old-layout", UPDATE, UPDATE_OLD_LAYOUT),
    view("update-channel", UPDATE.concat([["reveal", "channel"]]), UPDATE_CHANNEL),
    // Without a reference picture: the QR code that pairs a phone.
    view("pairing-link", [["section", "general"], ["tap", "pairedDevices"], ["tap", "pairWithCode"]]),
    view("notice", [["section", "slideshow"], ["notice", "Die Änderung wurde nicht gespeichert. Aludra ist gerade nicht erreichbar."]]),
    view("row-pressed", [["section", "general"], ["hold", "dateTime"]]),
    ofEvery("plugin-date", [["tap", "setting:start/row"]]),
    ofEvery("plugin-list", [["reveal", "setting:events/add"]]),
    ofEvery("plugin-list-entry", [["tap", "setting:events/item:1"]]),
    ofEvery("plugin-list-entry-keyboard", [["tap", "setting:events/add"], ["type", "Opa"]]),
    // No reference picture: the choice of the language below "Allgemein".
    view("language", [["section", "general"], ["tap", "language"]]),
    // Since package C2: "Land und Region" with Germany and France offered, and its full list.
    ofCountry(view("country", COUNTRY)),
    ofCountry(view("country-other", COUNTRY.concat([["tap", "otherCountry"]]))),
    ofCountry(view("country-other-search", COUNTRY.concat([["tap", "otherCountry"], ["type", "ver"]])))
];
const LANGUAGE_VIEWS = ["settings-list", "settings-photos", "settings-slideshow", "settings-display", "settings-widgets", "settings-widgets-weather", "settings-wifi", "settings-general", "settings-update", "settings-language", "settings-wifi-password-keyboard-lowercase", "settings-dialog-forget-wifi", "settings-search-results", "settings-notice"];
// The variants of a letter of a script of its own, in a row that runs from right to left.
const ARABIC_VARIANTS = inLanguage(view("keyboard-variants-own", PASSWORD.concat([["variants", "ا"]])), "ar");
const VIEWS = OWN_VIEWS.concat(...Views.OTHER_LANGUAGES.map(language => OWN_VIEWS.filter(made => LANGUAGE_VIEWS.includes(made.name)).map(made => inLanguage(made, language))), [ARABIC_VARIANTS]);
