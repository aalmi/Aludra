import QtQuick
import FrameTest
import Frame as Frame
import ".."

// The fuel prices, without drawing: the way a price is written, the other words, the mapping of
// `data`, the order of the stations, another fuel without new data, the cheapest station, the
// course of the day and the change since yesterday.
Item {
    id: root

    width: 100
    height: 100

    FuelExample {
        id: sample
    }

    FuelWords {
        id: words
    }

    // The same words from a folder of the test: German and a few Spanish ones.
    FuelWords {
        id: sampleWords

        folder: Qt.resolvedUrl("words-sample")
    }

    FuelModel {
        id: model

        content: sample.example
        settings: sample.chosen({})
        unnamed: words.unnamed
    }

    PluginTestCase {
        name: "Fuel"

        function names(stations: var): var {
            return stations.map(station => station.name);
        }

        function init() {
            failOnWarning(/.?/);
            Frame.Device.frozenNowMs = sample.moment;
            model.settings = sample.chosen({});
            model.content = sample.example;
            model.renew();
        }

        function cleanup() {
            Frame.Device.frozenNowMs = NaN;
            Frame.Texts.language = Frame.Texts.sourceLanguage;
        }

        function test_words_follow_the_language_of_the_frame() {
            const six = new Date(2026, 5, 24, 18).getTime();
            compare([sampleWords.aside(1.4, false, false), sampleWords.allStations(24), sampleWords.chartHour(six)], ["1,4 km · geschlossen", "Alle 24 Tankstellen", "18 Uhr"]);
            Frame.Texts.language = "es";
            compare([sampleWords.aside(1.4, false, false), sampleWords.allStations(24), sampleWords.allStations(1), sampleWords.chartHour(six)], ["1,4 km · cerrada", "Las 24 gasolineras", "Una gasolinera", "18:00"]);
            compare(sampleWords.cheapest("diesel"), "Diesel, am günstigsten", "a text the language lacks stays German");
        }

        function test_numbers_take_the_digits_of_the_language() {
            Frame.Texts.language = "ar";
            if (Frame.Texts.meta.numbering !== "arab")
                skip("the frame has no Arabic texts yet (display/qml/Frame/texts/ar.json)");
            compare(words.priceRaised(1.659), "٩");
            verify(words.priceMain(1.659).includes("٦٥"), words.priceMain(1.659));
            verify(words.distance(0.8).includes("٨"), words.distance(0.8));
            compare(words.shownRange(0, 5, 23).includes("٢٣"), true);
        }

        // The data part drops old prices only when it runs, which it does not without a network.
        function test_prices_run_out_two_hours_after_they_were_fetched() {
            const runsOut = (sample.example.fetched + 7200) * 1000;
            Frame.Device.frozenNowMs = runsOut - 1000;
            model.renew();
            compare(model.stations.length, 6);
            Frame.Device.frozenNowMs = runsOut;
            model.renew();
            compare([model.stations.length, model.offered.length], [0, 0]);
            verify(isNaN(model.fetchedMs), "no time of prices that are not shown");
            compare(model.problem, "unavailable", "not to be taken for loading");
            compare(words.withoutStations(model.problem, false), "Die Spritpreise sind gerade nicht abrufbar.");
        }

        function test_the_prices_go_when_they_run_out_while_nothing_new_comes() {
            const runsOut = (sample.example.fetched + 7200) * 1000;
            Frame.Device.frozenNowMs = runsOut - 200;
            model.renew();
            verify(model.expiry.running);
            Frame.Device.frozenNowMs = runsOut;
            tryVerify(() => model.stations.length === 0, 3000);
            verify(!model.expiry.running);
        }

        function test_a_clock_set_back_keeps_the_prices() {
            Frame.Device.frozenNowMs = sample.moment - 86400000;
            model.renew();
            compare(model.stations.length, 6);
        }

        // A point without any price is a gap in what was seen (history.py): no price holds over it.
        function test_course_begins_anew_after_a_gap() {
            const paused = JSON.parse(JSON.stringify(sample.example));
            const points = paused.history[sample.id(2)];
            points.splice(3, 0, [sample.midnight - 3 * sample.hour, null, null, null]);
            model.content = paused;
            const start = sample.midnight * 1000;
            const today = model.course(sample.id(2), start, sample.moment);
            compare(today.map(step => step.price), [1.779, 1.739, 1.719]);
            compare((today[0].at - start) / 3600000, 5, "nothing is drawn before the first price after it");
            compare(model.course(sample.id(2), start - 86400000, start - 4 * 3600000).map(step => step.price), [1.749, 1.789, 1.709], "before it as before");
            model.content = sample.example;
        }

        // The card draws its scale up to the moment of the prices: a price noted then belongs to it.
        function test_a_price_noted_at_the_end_of_the_course_counts() {
            const end = (sample.midnight + 9 * sample.hour) * 1000;
            const steps = model.course(sample.id(2), end - 86400000, end);
            compare(steps[steps.length - 1], {
                "at": end,
                "price": 1.719
            });
            compare(model.range(steps).low, 1.709);
        }

        function test_price_with_raised_third_decimal() {
            for (const [euros, main, raised] of [[1.659, "1,65", "9"], [2, "2,00", "0"], [1.999, "1,99", "9"], [0.999, "0,99", "9"], [1.15, "1,15", "0"], [1.0049999, "1,00", "5"], [NaN, "–", ""]]) {
                compare(words.priceMain(euros), main);
                compare(words.priceRaised(euros), raised);
            }
        }

        function test_other_words() {
            compare(words.distance(0.8), "0,8 km");
            compare(words.distance(9.94), "9,9 km");
            compare(words.distance(12.4), "12 km");
            compare(words.shownRange(5, 5, 23), "6–10 von 23");
            compare(words.shownRange(0, 6, 6), "");
            compare(words.withoutStations("", false), "Die Spritpreise werden geladen …");
            compare(words.withoutStations("", true), "Keine Tankstelle im Umkreis gefunden.");
            compare(words.withoutStations("key_rejected", false), "Der Zugangsschlüssel wird nicht angenommen.");
            compare(words.withoutStations("refused", true), "Tankerkönig nimmt gerade keine Abfragen an.");
            compare(words.withoutStations("unavailable", true), "Die Spritpreise sind gerade nicht abrufbar.");
            compare(words.aside(1.4, true, false), "1,4 km");
            compare(words.aside(1.4, false, false), "1,4 km · geschlossen");
            compare(words.aside(1.4, false, true), "zu");
            compare(words.aside(NaN, false, false), "geschlossen");
            compare(words.nameAndDistance("Spreetank", 1.4), "Spreetank · 1,4 km");
            compare(words.nameAndDistance("Spreetank", NaN), "Spreetank");
            compare(words.cheapest("diesel"), "Diesel, am günstigsten");
            compare(words.where("Berlin", 5, 1782288276000), "Berlin · 5 km · Stand 10:04 Uhr");
            compare(words.where("", NaN, NaN), "");
            compare(words.chartCaption("Spreetank"), "Spreetank, letzte 24 Stunden");
            compare(words.chartHour(new Date(2026, 5, 24, 18).getTime()), "18 Uhr");
            compare(words.allStations(24), "Alle 24 Tankstellen");
            compare(words.allStations(1), "Eine Tankstelle");
            compare(words.gridSubtitle("e5", false, 0, 8, 24), "Super E5 · nach Preis · 1–8 von 24");
            compare(words.gridSubtitle("diesel", true, 0, 6, 6), "Diesel · nach Entfernung");
            compare(words.noneOpen("e10"), "Gerade hat keine Tankstelle mit Super E10 geöffnet.");
        }

        function test_cheapest_open_station_first() {
            compare(model.fuel, "e5");
            compare(names(model.stations), ["Spreetank", "Spreetank", "NORDTANK", "HAVEL OIL", sample.longName, "STERN"]);
            compare(model.stations[0].price, 1.719);
            compare(model.stations[0].distance, 1.4);
            verify(isNaN(model.stations[5].price), "this station does not sell the fuel");
            compare(names(model.offered), ["Spreetank", "Spreetank", "NORDTANK", "HAVEL OIL"], "a card offers no closed station");
            compare(model.fetchedMs, 1782288276000);
        }

        function test_no_new_data_is_needed_for_another_fuel_or_order() {
            model.settings = sample.chosen({
                "fuel": "diesel"
            });
            compare(names(model.stations), ["Spreetank", "Spreetank", "NORDTANK", "STERN", "HAVEL OIL", sample.longName]);
            compare(model.stations[3].price, 1.599);
            model.settings = sample.chosen({
                "fuel": "diesel",
                "sort": "distance"
            });
            compare(names(model.stations), ["NORDTANK", "Spreetank", "HAVEL OIL", "STERN", "Spreetank", sample.longName]);
            model.settings = sample.chosen({
                "fuel": "petrol"
            });
            compare(model.fuel, "e5", "an unknown fuel is the first one");
        }

        function test_favourite_comes_first_even_when_closed() {
            model.settings = sample.chosen({
                "favourite": {
                    "value": sample.id(4),
                    "label": "x"
                }
            });
            compare(model.stations[0].name, sample.longName);
            verify(model.stations[0].favourite && !model.stations[0].selling);
            compare(model.offered[0].name, sample.longName, "a card shows the favourite all the same");
            compare(model.followed.id, sample.id(4), "its course is the one drawn");
        }

        function test_course_of_the_day_in_steps() {
            compare(model.followed.id, sample.id(2), "without a favourite the cheapest station");
            const start = sample.midnight * 1000;
            const today = model.course(sample.id(2), start, sample.moment);
            compare(today.map(step => step.price), [1.709, 1.779, 1.739, 1.719]);
            compare(today.map(step => (step.at - start) / 3600000), [0, 5, 8, 9]);
            const yesterday = model.course(sample.id(2), start - 86400000, start);
            compare(yesterday.map(step => step.price), [1.749, 1.789, 1.709]);
            compare((yesterday[0].at - start) / 3600000, -24, "the price that held at midnight begins the day");
            model.settings = sample.chosen({
                "fuel": "e10"
            });
            compare(model.course(sample.id(2), start, sample.moment).map(step => step.price), [1.649, 1.719, 1.659], "a missing price changes nothing");
            compare(model.course(sample.id(9), start, sample.moment), []);
        }

        function test_cheapest_and_the_stations_beside_it() {
            compare(model.cheapest.id, sample.id(2), "the cheapest open station");
            compare(model.besides(3).map(station => station.id), [sample.id(6), sample.id(1), sample.id(3)], "then the next cheapest open ones");
            model.settings = sample.chosen({
                "sort": "distance",
                "favourite": {
                    "value": sample.id(4),
                    "label": "x"
                }
            });
            compare(model.cheapest.id, sample.id(2), "whatever the order and the favourite");
            compare(model.besides(3).map(station => station.id), [sample.id(4), sample.id(6), sample.id(1)], "the favourite first, even when closed");
            compare(model.besides(1).length, 1);
            model.settings = sample.chosen({
                "favourite": {
                    "value": sample.id(2),
                    "label": "x"
                }
            });
            verify(!model.besides(3).some(station => station.id === sample.id(2)), "the favourite that is the cheapest is not there twice");
            model.settings = sample.chosen({});
            const closed = JSON.parse(JSON.stringify(sample.example));
            closed.stations.forEach(station => station.open = false);
            model.content = closed;
            compare(model.cheapest, null);
            compare(model.besides(3), [], "nothing open, no favourite: no tiles");
            model.content = sample.example;
        }

        function test_recent_course_of_the_followed_station() {
            const day = 86400000;
            compare(model.recent(sample.moment, day).map(step => step.price), [1.789, 1.709, 1.779, 1.739, 1.719], "the last 24 hours of the cheapest");
            compare(model.recent(sample.moment, day)[0].at, sample.moment - day, "begins with the price that held then");
            const fresh = JSON.parse(JSON.stringify(sample.example));
            fresh.history = {};
            model.content = fresh;
            compare(model.recent(sample.moment, day), [], "nothing followed: no course");
            compare(model.range([
                {
                    "at": 0,
                    "price": 1.8
                },
                {
                    "at": 1,
                    "price": 1.7
                }
            ]), {
                "low": 1.7,
                "high": 1.8
            });
            verify(isNaN(model.range([]).low) && isNaN(model.range([]).high));
            model.content = sample.example;
        }
    }
}
