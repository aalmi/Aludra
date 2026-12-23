.pragma library

// The views of the reference pictures <landscape|portrait>-<name>.png that the native display
// has, each described by the scenario of the mock service and what is done before the picture is
// taken: `front` card of the stack, `open` large view, `controls` shown, `photo` position in the
// slideshow, `suggested` (the suggested photo of the scenario shows), `page` of the news, `paused`,
// `pressed` plugin card, `question` phase of the question about switching off.

const OFF = {
    "enabled": false
};
const ALL_OFF = {
    "clock": OFF,
    "weather": OFF,
    "stocks": OFF,
    "news": OFF,
    "waste": OFF,
    "sky": OFF
};
const NO_PHOTOS = {
    "slideshow": {
        "photos": {
            "count": 0,
            "revision": 2
        }
    }
};
const LEFT = {
    "layout": {
        "bar_side": "left"
    }
};
const FILL = {
    "slideshow": {
        "fit": "cover"
    }
};

// A plugin suggests one photo to the slideshow, with this line.
function suggesting(photo, line) {
    return {
        "slideshow": {
            "suggestions": [
                {
                    "photo": String(photo).padStart(24, "0"),
                    "line": line,
                    "plugin": "memories"
                }
            ]
        }
    };
}

function hint(status, message) {
    return {
        "status": status,
        "data": null,
        "message": message
    };
}

// Brings a display that shows the scenario of `view` into the view, in two steps with time for
// the movements in between: first what lies behind the controls, then the controls.
function arrange(stage, view) {
    if (view.photo !== undefined)
        stage.slideshow.index = view.photo;
    stage.slideshow.paused = view.paused === true;
    stage.slideshow.woven = null;
    if (view.suggested === true)
        stage.slideshow.weave(stage.slideshow.nextSuggestion());
    // A card outside the stack (the weather) is in sight without being brought to the front.
    if (view.front !== undefined && stage.bar.stack.shownIds.includes(view.front))
        stage.bar.stack.bring(view.front, 1, 0);
    if (view.open !== undefined)
        stage.open(view.open);
}

function finish(stage, view) {
    if (view.controls === true)
        stage.controls.show();
    else
        stage.controls.dismiss();
    for (let i = 0; i < (view.page ?? 0); i++)
        stage.detail.turn(1);
}

// The plugins whose example data are in German, with an English copy (tests/data/example-en.json).
const ENGLISH_EXAMPLES = ["news", "waste"];

// The scenario with the English example data in every language but German, so no German news
// or bins show in the pictures of other languages. A data file the scenario names stays.
function withExamplesIn(scenario, language) {
    if (language === "de")
        return scenario;
    const changes = scenario.plugins ?? {};
    for (const id of ENGLISH_EXAMPLES) {
        if (scenario.only !== undefined && !scenario.only.includes(id))
            continue;
        const own = changes[id] ?? {};
        if (own.data_file === undefined)
            changes[id] = Object.assign({
                "data_file": "example-en"
            }, own);
    }
    scenario.plugins = changes;
    return scenario;
}

// The same view in another language (`en`, `ar`): named <name>-<language>, without a reference
// picture. They keep the mirrored layout of Arabic and the longer words of other languages
// under watch of the layout check and in the pictures.
function inLanguage(made, language) {
    const scenario = withExamplesIn(JSON.parse(JSON.stringify(made.scenario)), language);
    scenario.state = scenario.state ?? {};
    scenario.state.context = Object.assign(scenario.state.context ?? {}, {
        "language": language
    });
    return Object.assign({}, made, {
        "name": made.name + "-" + language,
        "scenario": scenario
    });
}

function view(name, steps, scenario) {
    return Object.assign({
        "name": name,
        "scenario": scenario ?? ({})
    }, steps);
}

function plugins(changes) {
    return {
        "plugins": changes
    };
}

// A view a plugin brings in its own folder (tests/mock_views.py), in the form of the views below:
// its card in front, or its large view open.
function ofPlugin(view) {
    const steps = {
        "name": "plugin-" + view.tag,
        "plugin": view.plugin,
        "scenario": view.scenario,
        "front": view.plugin,
        "controls": view.controls
    };
    return view.open ? Object.assign(steps, {
        "open": view.plugin
    }) : steps;
}

// The settings page the frame generates for a plugin from its description.
function settingsOfPlugin(id) {
    return {
        "name": "plugin-" + id + "-settings",
        "plugin": id,
        "scenario": plugins({
            [id]: {
                "enabled": true
            }
        }),
        "steps": [["section", "widgets"], ["tap", "plugin:" + id]]
    };
}

const OWN_VIEWS = [
    view("home", {"front": "news"}),
    view("home-stack-stocks", {"front": "stocks"}),
    view("home-stack-waste", {"front": "waste"}),
    view("home-stack-sky", {"front": "sky"}),
    view("home-stack-news-arabic", {"front": "news"}, plugins({"news": {"settings": {"category": "world"}}})),
    view("home-stack-news-category", {"front": "news"}, plugins({"news": {"settings": {"category": "tech"}}})),
    view("home-controls", {"front": "news", "controls": true}),
    view("home-controls-paused-pinned", {"front": "news", "controls": true, "paused": true}, {"state": {"slideshow": {"pinned": "000000000000000000000001"}}}),
    view("home-press-feedback", {"front": "news", "pressed": "weather"}),
    view("home-column-left", {"front": "news"}, {"state": LEFT}),
    view("home-weather-only", {}, plugins({"stocks": OFF, "news": OFF, "waste": OFF, "sky": OFF})),
    view("home-no-clock-controls", {"front": "stocks", "controls": true}, plugins({"clock": OFF})),
    view("home-news-only", {}, plugins({"clock": OFF, "weather": OFF, "stocks": OFF, "waste": OFF, "sky": OFF})),
    view("home-photo-only-fit", {"photo": 1}, plugins(ALL_OFF)),
    view("home-photo-only-fill", {"photo": 1}, {"plugins": ALL_OFF, "state": FILL}),
    view("home-photo-no-caption", {"photo": 2}, {"plugins": ALL_OFF, "state": {"slideshow": {"caption": false}}}),
    view("home-fill", {"front": "news", "photo": 3}, {"state": FILL}),
    // No reference picture: the photos on the whole screen, with the time over them.
    view("fullscreen-clock", {"photo": 3, "paused": true}, {"state": {"slideshow": {"fullscreen": true, "fullscreen_clock": true, "fit": "cover"}}}),
    view("fullscreen-clock-controls", {"photo": 1, "paused": true, "controls": true}, {"state": {"slideshow": {"fullscreen": true, "fullscreen_clock": true}}}),
    view("home-photo-suggested", {"photo": 0, "suggested": true, "paused": true}, {"plugins": ALL_OFF, "state": suggesting(3, "Heute vor 3 Jahren")}),
    view("home-suggested-long-line", {"front": "news", "photo": 3, "suggested": true, "paused": true}, {"state": suggesting(2, "Heute vor zwölf Jahren am zweiten Weihnachtsfeiertag bei Oma")}),
    view("state-weather-unavailable-stocks-no-key", {"front": "stocks"}, plugins({"weather": hint("error", "Das Wetter ist gerade nicht abrufbar."), "stocks": hint("setup", "Für Aktienkurse in den Einstellungen den Zugangsschlüssel eintragen.")})),
    view("state-weather-no-location-waste-no-street", {"front": "waste"}, plugins({"weather": hint("setup", "Für das Wetter in den Einstellungen einen Ort wählen."), "waste": hint("setup", "In den Einstellungen die Straße wählen.")})),
    view("state-sky-no-location", {"front": "sky"}, plugins({"sky": {"data_file": "no-place"}})),
    view("state-stocks-error", {"front": "stocks"}, plugins({"stocks": hint("error", "Die Kurse sind gerade nicht abrufbar.")})),
    view("state-waste-loading", {"front": "waste"}, plugins({"waste": hint("empty", null)})),
    view("state-no-photos", {"front": "news"}, {"state": NO_PHOTOS}),
    view("state-no-photos-no-widgets", {}, {"plugins": ALL_OFF, "state": NO_PHOTOS}),
    view("large-clock", {"open": "clock", "front": "news"}),
    view("large-clock-controls", {"open": "clock", "front": "news", "controls": true}),
    view("large-weather", {"open": "weather", "front": "news"}),
    view("large-weather-seven-days", {"open": "weather", "front": "news"}, plugins({"weather": {"data_file": "plain"}})),
    view("large-weather-pinned-controls", {"open": "weather", "front": "news", "controls": true}, {"state": {"layout": {"main": "weather"}}}),
    view("large-stocks", {"open": "stocks", "front": "news"}),
    view("large-news", {"open": "news", "front": "waste"}),
    view("large-news-controls", {"open": "news", "front": "waste", "controls": true}),
    view("large-news-breaking", {
        "open": "news",
        "front": "waste"
    }, plugins({
        "news": {
            "data_file": "breaking"
        }
    })),
    view("large-news-arabic", {"open": "news", "front": "waste"}, plugins({"news": {"settings": {"category": "world"}}})),
    view("large-waste", {"open": "waste", "front": "news"}),
    view("large-sky", {"open": "sky", "front": "news"}),
    view("large-sky-column-left", {"open": "sky", "front": "stocks"}, {"state": LEFT}),
    view("night", {}, {"state": {"device": {"night": true}}}),
    view("dialog-power-off", {"front": "news", "question": "asking"}),
    // No reference picture yet: the countdown under the code came after the web surface.
    view("dialog-pairing", {"front": "news"}, {"state": {"pairing": {"code": "042917", "expires": 1782288681, "remaining_ms": 105000}}}),
    // No reference picture: the question about a new version.
    view("dialog-update", {"front": "news"}, {"state": {"device": {"update": {"waiting": {"version": "1.4", "when": "tonight", "tries": 0}, "question": {"version": "1.4", "ready": true}}}}}),
    // No reference picture: the choice of the language at the first start.
    view("dialog-language", {"front": "news"}, {"state": {"language": {"ask": true}}}),
    // Since package C2: the choice of the country at the first start, Germany suggested, France
    // offered. The offered countries are fixed: the plugins add more over time.
    view("dialog-country", {"front": "news"}, {"state": {"context": {"country_ask": true}}, "plugins": {"abroad": {"enabled": false}}, "countries": {"offered": ["DE", "FR"]}})
];
// The views that show most of the words and of the layout once more in every other language.
const OTHER_LANGUAGES = ["en", "es", "it", "fr", "ar"];
const LANGUAGE_VIEWS = ["home", "fullscreen-clock-controls", "home-stack-sky", "home-controls", "home-column-left", "state-weather-no-location-waste-no-street", "state-no-photos", "large-clock", "large-weather", "large-sky", "dialog-power-off", "dialog-pairing", "dialog-update", "dialog-language"];
const VIEWS = OWN_VIEWS.concat(...OTHER_LANGUAGES.map(language => OWN_VIEWS.filter(made => LANGUAGE_VIEWS.includes(made.name)).map(made => inLanguage(made, language))));
