import QtQuick
import QtTest
import FrameTest
import Frame as Frame
import ".."

// The card and the large view of the fuel prices: the station on top and the rows that fit, the
// narrow card, long names, closed stations, the overview and the pages of the large view, the
// buttons of the large view, and data that holds nothing or nonsense.
Item {
    id: root

    width: 900
    height: 640

    FuelExample {
        id: sample
    }

    FuelModel {
        id: model

        content: sample.example
        settings: sample.chosen({})
        unnamed: "Tankstelle"
    }

    Card {
        id: card

        width: 255
        height: 170
        content: sample.example
        settings: sample.chosen({})
        context: sample.berlin
    }

    Card {
        id: narrowCard

        x: 265
        width: 140
        height: 170
        content: sample.example
        settings: sample.chosen({
            "favourite": {
                "value": sample.id(4),
                "label": "x"
            }
        })
        context: sample.berlin
    }

    Detail {
        id: detail

        x: 415
        width: 485
        height: 640
        content: sample.example
        settings: sample.chosen({})
        context: sample.berlin
        active: true
    }

    SignalSpy {
        id: requests

        target: detail
        signalName: "settingsChangeRequested"
    }

    PluginTestCase {
        name: "FuelViews"

        function init() {
            failOnWarning(/.?/);
            Frame.Device.frozenNowMs = sample.moment;
            detail.settings = sample.chosen({});
            detail.content = sample.example;
            detail.controls = false;
            detail.active = false;
            detail.active = true;
            // The models read the stopped clock (they were made before it stood).
            for (const fuel of [model, card.fuel, narrowCard.fuel, detail.fuel])
                fuel.renew();
            requests.clear();
        }

        function cleanup() {
            Frame.Device.frozenNowMs = NaN;
        }

        // Taps the fuel `key` in the segmented control of the large view.
        function tapFuel(key: string) {
            const control = findChild(detail, "fuelChoice");
            const index = control.options.findIndex(option => option.value === key);
            mouseClick(control, Frame.Style.segmentPadding + (index + 0.5) * control.cellWidth, control.height / 2);
        }

        // The visible parts below `item` named `name`.
        function shownParts(item: var, name: string): var {
            let found = item.objectName === name && item.visible ? [item] : [];
            for (const child of item.children)
                found = found.concat(item.visible ? shownParts(child, name) : []);
            return found;
        }

        function test_tiles_carry_a_stripe_in_the_colour_of_their_price() {
            const look = card.look;
            // The scale of the last 24 hours of the cheapest station: 1,709 to 1,789.
            const stripes = shownParts(detail, "stripe");
            compare(stripes.length, 3, "every tile of the overview");
            compare(stripes[0].color, look.tone(1.729, 1.709, 1.789));
            compare(shownParts(card, "stripe").length, 2, "and every tile of the card");
            verify(detail.turnPage(1));
            compare(shownParts(detail, "stripe").length, 5, "and every tile with a price on the pages of all six stations");
            const fresh = JSON.parse(JSON.stringify(sample.example));
            fresh.history = {};
            detail.content = fresh;
            compare(shownParts(detail, "stripe").length, 0, "no course, no scale, no stripes");
        }

        function test_card_shows_the_station_on_top_and_tiles() {
            card.height = 170;
            tryVerify(() => texts(card).includes("NORDTANK"));
            compare(texts(card).slice(0, 5), ["Super E5", "1,71", "9", "Spreetank", "1,4 km"], "the cheapest on top, large");
            compare(texts(card).slice(5, 9), ["Spreetank", "12 km", "1,72", "9"], "then the next ones as tiles");
            compare(findChild(card, "cardPrice").textStyle, card.look.fontCardHero);
            verify(!texts(card).includes(sample.longName));
            compare(layoutFaults(card), []);
            card.height = card.minimumHeight;
            tryVerify(() => !texts(card).includes("NORDTANK"));
            verify(texts(card).includes("1,71"), "the station on top is never missing");
            compare(layoutFaults(card), []);
            card.height = 260;
            tryVerify(() => texts(card).includes("HAVEL OIL"), 5000, "a higher card shows more tiles");
            compare(layoutFaults(card), []);
            card.height = 170;
            verify(card.minimumHeight < card.implicitHeight);
            verify(card.minimumWidth < card.implicitWidth);
        }

        function test_narrow_card_sets_the_name_below_and_the_tiles_below_each_other() {
            verify(narrowCard.narrow && !card.narrow);
            compare(narrowCard.columns, 1);
            tryVerify(() => texts(narrowCard).includes(sample.longName));
            const shown = texts(narrowCard);
            compare(shown.slice(0, 5), ["Super E5", "1,69", "9", sample.longName, "zu"], "the closed favourite on top, its name below its price");
            const price = findChild(narrowCard, "cardPrice");
            verify(price.mapToItem(narrowCard, price.width, 0).x <= narrowCard.width - narrowCard.look.cardPaddingHorizontal, "the large price fits the narrow card");
            compare(layoutFaults(narrowCard), []);
            narrowCard.height = 240;
            tryVerify(() => texts(narrowCard).includes("Spreetank"), 5000, "a tile where there is room");
            compare(layoutFaults(narrowCard), []);
            const inside = item => {
                if (item.visible && item.text !== undefined)
                    verify(item.mapToItem(narrowCard, item.width, 0).x <= narrowCard.width, item.text);
                for (const child of item.children)
                    inside(child);
            };
            inside(narrowCard);
            narrowCard.height = 170;
        }

        function test_card_follows_the_settings() {
            card.settings = sample.chosen({
                "fuel": "diesel"
            });
            tryVerify(() => texts(card)[0] === "Diesel");
            compare(texts(card).slice(1, 4), ["1,56", "9", "Spreetank"]);
            card.settings = sample.chosen({});
        }

        function test_large_view_begins_with_the_cheapest_tiles_and_the_last_day() {
            compare(detail.page, 0);
            const shown = texts(detail);
            compare(shown.slice(0, 4), ["Super E5, am günstigsten", "1,71", "9", "Spreetank · 1,4 km"]);
            compare(shown.slice(4, 8), ["Spreetank", "12 km", "1,72", "9"], "the next cheapest as tiles");
            verify(shown.includes("NORDTANK") && shown.includes("HAVEL OIL"), "three tiles");
            verify(shown.includes("Spreetank, letzte 24 Stunden"), "the chart says what it shows");
            for (const text of ["Jetzt", "0 Uhr", "Hoch", "Tief"])
                verify(shown.includes(text), text);
            verify(!shown.includes("STERN"), "all stations are on the next pages");
            verify(shown.includes("Berlin · 5 km · Stand 10:04 Uhr"));
            verify(shown.includes("Preise: Tankerkönig (MTS-K), CC BY 4.0 · tankerkoenig.de"), "the source is named");
            compare(layoutFaults(detail), []);
        }

        function test_overview_puts_the_favourite_first_among_the_tiles() {
            detail.settings = sample.chosen({
                "favourite": {
                    "value": sample.id(4),
                    "label": "x"
                }
            });
            const shown = texts(detail);
            compare(shown.slice(0, 4), ["Super E5, am günstigsten", "1,71", "9", "Spreetank · 1,4 km"], "on top still the cheapest");
            compare(shown.slice(4, 6), [sample.longName, "geschlossen"], "then the favourite, even when closed (the distance gives way)");
            verify(shown.includes(sample.longName + ", letzte 24 Stunden"), "its course is the one drawn");
            compare(layoutFaults(detail), [], "a long name is set smaller, not left hanging out");
        }

        function test_overview_in_landscape_sets_the_chart_beside_the_number() {
            detail.width = 587;
            detail.height = 543;
            const overview = findChild(detail, "overview");
            tryVerify(() => overview.wide);
            const chart = findChild(detail, "chart");
            verify(chart.visible);
            verify(chart.x > findChild(detail, "tiles").width, "beside the tiles");
            verify(chart.width >= 250, "wide enough for the hours and the names of highest and lowest");
            compare(layoutFaults(detail), []);
            detail.width = 485;
            detail.height = 640;
            tryVerify(() => !overview.wide);
            const tiles = findChild(detail, "tiles");
            verify(chart.y > tiles.y + tiles.height, "below the tiles in portrait");
        }

        function test_large_view_lists_every_station_as_tiles_on_the_next_page() {
            compare(detail.pages, 2, "the overview and one page for six stations");
            detail.pageOffset = 0.4;
            tryVerify(() => texts(detail).includes("Alle 6 Tankstellen"), 5000, "the next page follows the finger beside the overview");
            verify(texts(detail).includes("Super E5, am günstigsten"));
            detail.pageOffset = 0;
            verify(detail.turnPage(1));
            const shown = texts(detail);
            compare(shown.slice(0, 2), ["Alle 6 Tankstellen", "Super E5 · nach Preis"]);
            verify(shown.includes("STERN"));
            verify(shown.includes("geschlossen") || shown.includes("2,9 km · geschlossen"));
            verify(shown.includes("12 km"));
            verify(shown.includes("–"), "a station without the fuel has no price");
            verify(!shown.includes("Super E5, am günstigsten"));
            verify(shown.includes("Preise: Tankerkönig (MTS-K), CC BY 4.0 · tankerkoenig.de"), "the source is named");
            compare(layoutFaults(detail), []);
            verify(!detail.turnPage(1), "there is no page after the last");
        }

        function test_large_view_turns_pages_when_not_all_stations_fit() {
            const many = JSON.parse(JSON.stringify(sample.example));
            for (let number = 7; number <= 30; number++)
                many.stations.push(sample.station(number, "Marke " + number, number / 10, true, 1.8 + number / 1000, null, null));
            detail.content = many;
            const perPage = detail.perPage;
            verify(perPage >= 6 && perPage % 2 === 0, "rows of two tiles");
            compare(detail.pages, 1 + Math.ceil(30 / perPage));
            verify(!detail.turnPage(-1), "there is nothing before the overview");
            verify(detail.turnPage(1));
            compare(detail.first, 0);
            tryVerify(() => texts(detail).includes("Super E5 · nach Preis · 1–" + perPage + " von 30"));
            verify(detail.turnPage(1));
            compare(detail.first, perPage);
            tryVerify(() => texts(detail).some(text => text.endsWith(" · " + (perPage + 1) + "–" + (2 * perPage) + " von 30")));
            while (detail.turnPage(1)) {}
            compare(detail.page, detail.pages - 1);
            verify(texts(detail).some(text => text.endsWith((detail.first + 1) + "–30 von 30")), "the last page ends with the last station");
            compare(detail.perPage, perPage, "a short last page changes nothing about the others");
            compare(layoutFaults(detail), []);
            detail.settings = sample.chosen({
                "sort": "distance"
            });
            compare(detail.page, 0, "another order begins with the overview");
            verify(detail.turnPage(1));
            detail.content = sample.example;
            compare(detail.page, 0, "new prices begin with the overview");
            detail.height = 300;
            verify(detail.perPage >= 1);
            detail.height = 640;
        }

        function test_fuel_choice_appears_with_the_controls_and_asks_the_frame() {
            const control = findChild(detail, "fuelChoice");
            const buttons = control.parent;
            verify(!buttons.visible, "no buttons before a tap");
            detail.controls = true;
            tryVerify(() => buttons.opacity === 1);
            compare(layoutFaults(detail), []);
            tapFuel("diesel");
            compare(requests.count, 1);
            compare(requests.signalArguments[0][0], {
                "fuel": "diesel"
            });
            tapFuel("e5");
            compare(requests.count, 1, "the chosen fuel asks for nothing");
            detail.controls = false;
            tryVerify(() => !buttons.visible);
        }

        function test_overview_without_an_open_station_or_a_course() {
            const night = JSON.parse(JSON.stringify(sample.example));
            night.stations.forEach(station => station.open = false);
            detail.content = night;
            tryVerify(() => texts(detail).includes("Gerade hat keine Tankstelle mit Super E5 geöffnet."));
            verify(!texts(detail).includes("Super E5, am günstigsten"));
            verify(!texts(detail).includes("Der Preisverlauf erscheint, sobald Preise aufgezeichnet sind."), "nothing about a course while nothing is open");
            const fresh = JSON.parse(JSON.stringify(sample.example));
            fresh.history = {};
            detail.content = fresh;
            tryVerify(() => texts(detail).includes("Der Preisverlauf erscheint, sobald Preise aufgezeichnet sind."));
            verify(texts(detail).includes("Super E5, am günstigsten"));
            verify(!texts(detail).includes("Jetzt"), "no chart without a course");
            compare(layoutFaults(detail), []);
        }

        function test_nothing_to_show() {
            const empty = JSON.parse(JSON.stringify(sample.example));
            empty.stations = [];
            empty.history = {};
            detail.content = empty;
            card.content = empty;
            tryVerify(() => texts(detail).includes("Keine Tankstelle im Umkreis gefunden."));
            verify(texts(card).includes("Keine Tankstelle im Umkreis gefunden."));
            verify(!texts(detail).includes("Jetzt"), "no chart without a course");
            empty.error = "key_rejected";
            empty.fetched = null;
            card.content = JSON.parse(JSON.stringify(empty));
            verify(texts(card).includes("Der Zugangsschlüssel wird nicht angenommen."));
            card.content = sample.example;
        }

        function test_missing_or_wrong_data_fails_nothing() {
            for (const content of [null,
                {},
                {
                    "stations": "x",
                    "history": 5
                },
                {
                    "stations": [null, 3,
                        {},
                        {
                            "id": 7,
                            "e5": "1.7",
                            "open": "yes"
                        }
                    ],
                    "history": {
                        "7": [null, [1], ["x", 1.5, 1.5, 1.5]]
                    },
                    "fetched": "now"
                }
            ]) {
                card.content = content;
                detail.content = content;
                model.content = content;
                compare(model.course("7", 0, sample.moment), []);
            }
            card.content = sample.example;
            model.content = sample.example;
        }
    }
}
