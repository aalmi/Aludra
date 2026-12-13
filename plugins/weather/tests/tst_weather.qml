import QtQuick
import FrameTest
import Frame as Frame
import ".."

// The weather: the mapping of `data`, the words of the weather codes, and how many days the card
// shows for the height it gets.
Item {
    id: root

    // Wednesday, 24 June 2026, 10:09:36 in Berlin. The days below begin at midnight of that day.
    readonly property double moment: 1782288576000
    readonly property int midnight: 1782252000
    // When forecast and air quality were fetched: five minutes before the moment.
    readonly property int fetchedS: 1782288276
    readonly property var example: ({
            "place": {
                "lat": 52.52,
                "lon": 13.405
            },
            "current": {
                "temperature_c": 21,
                "code": 2,
                "is_day": true
            },
            "hours": [0, 1, 2].map(hour => ({
                        "time": 1782288000 + hour * 3600,
                        "hour": 10 + hour,
                        "temperature_c": 21 + hour,
                        "code": 2,
                        "is_day": true
                    })),
            "days": [0, 1, 2, 3, 4, 5, 6].map(day => ({
                        "date": "2026-06-" + (24 + day),
                        "code": day,
                        "min_c": 10 + day,
                        "max_c": 20 + day
                    })),
            "uv_index_max": 6.2,
            "fetched": {
                "forecast": root.fetchedS,
                "air": root.fetchedS
            },
            "air": {
                "european_aqi": 32,
                "pollen": [
                    {
                        "kind": "mugwort",
                        "grains_m3": 4.2
                    },
                    {
                        "kind": "grass",
                        "grains_m3": 61.5
                    }
                ]
            }
        })
    readonly property var place: ({
            "place": {
                "name": "Berlin"
            }
        })

    width: 600
    height: 600

    WeatherWords {
        id: words
    }

    WeatherLook {
        id: look
    }

    WeatherModel {
        id: model

        content: root.example
        context: root.place
    }

    Card {
        id: card

        width: 272
        height: implicitHeight
        content: root.example
        context: root.place
        active: true
    }

    Detail {
        id: detail

        x: 280
        width: 320
        height: 560
        content: root.example
        context: root.place
    }

    Card {
        id: rowCard

        y: 300
        width: 156
        height: 220
        inRow: true
        content: root.example
        context: root.place
        active: true
    }

    PluginTestCase {
        name: "Weather"

        function init() {
            failOnWarning(/.?/);
            Frame.Device.frozenNowMs = root.moment;
            card.content = root.example;
            card.height = card.implicitHeight;
            // The clocks of the parts read the stopped clock again.
            for (const part of [card, rowCard]) {
                part.active = false;
                part.active = true;
            }
            detail.active = true;
            detail.active = false;
        }

        // The model on the clock of the device at `ms`, a part with its clock read again.
        function standClock(ms: real) {
            Frame.Device.frozenNowMs = ms;
            card.active = false;
            card.active = true;
        }

        // The data part drops old values only when it runs, which it does not without a network.
        function test_forecast_runs_out_three_hours_after_it_was_fetched() {
            const runsOut = (root.fetchedS + 3 * 3600) * 1000;
            standClock(runsOut - 1000);
            compare(model.temperature, 21);
            compare(model.problem, "");
            standClock(runsOut);
            compare(model.current, null);
            compare([model.days.length, model.hours.length], [0, 0]);
            verify(isNaN(model.temperature) && isNaN(model.high));
            compare(model.problem, "unavailable");
            standClock(runsOut + 60000);  // the clock of the card moves on by the minute
            const shown = texts(card);
            verify(shown.includes("Keine aktuellen Wetterdaten"), "the sentence: " + shown);
            verify(!shown.some(text => text.startsWith("H:") || text.endsWith("°")), "no value: " + shown);
            compare(textFaults(card), []);
        }

        function test_air_quality_runs_out_by_its_own_time() {
            const fresh = JSON.parse(JSON.stringify(root.example));
            fresh.fetched.forecast = root.fetchedS + 3600;
            model.content = fresh;
            Frame.Device.frozenNowMs = (root.fetchedS + 3 * 3600) * 1000;
            compare(model.temperature, 21, "the forecast is younger");
            verify(!model.hasAir);
            compare(model.extras.map(extra => extra.label), ["UV-Index heute"]);
            model.content = root.example;
        }

        // The large view names a source whenever it shows its values.
        function test_air_quality_without_forecast_names_its_sources() {
            const airOnly = JSON.parse(JSON.stringify(root.example));
            Object.assign(airOnly, {
                "current": null,
                "days": [],
                "hours": [],
                "uv_index_max": null,
                "error": "unavailable"
            });
            airOnly.fetched.forecast = null;
            detail.content = airOnly;
            verify(texts(detail).includes("Ordentlich"), "the air quality is shown");
            compare(findChild(detail, "credit").text, "Wetterdaten: Open-Meteo.com (CC BY 4.0) · Luft und Pollen: CAMS ENSEMBLE");
            detail.content = root.example;
        }

        // `data` is fetched every 20 minutes. Until then, or while no fetch is possible, the
        // first day and the first hours of the data have passed after midnight.
        function test_after_midnight_the_forecast_begins_with_today() {
            const late = JSON.parse(JSON.stringify(root.example));
            late.fetched.forecast = root.midnight + 86400 - 600;
            late.fetched.air = late.fetched.forecast;
            model.content = late;
            Frame.Device.frozenNowMs = (root.midnight + 86400 + 60) * 1000;
            compare(model.days.length, 6);
            compare(model.days[0].time, (root.midnight + 86400) * 1000);
            compare([model.high, model.low], [21, 11], "high and low of the new day");
            compare(model.hours.length, 0, "the hours of yesterday are over");
            compare(model.extras.map(extra => extra.label), ["Luftqualität", "Pollen"], "the UV index was yesterday's");
            model.content = root.example;
            Frame.Device.frozenNowMs = (root.fetchedS + 3600 + 600) * 1000;
            compare(model.hours.map(hour => hour.temperature), [22, 23], "the hour that is over goes");
        }

        function cleanup() {
            Frame.Device.frozenNowMs = NaN;
        }

        function test_words_for_codes() {
            compare(words.condition(0), "Klar");
            compare(words.condition(2), "Teils bewölkt");
            compare(words.condition(48), "Nebel");
            compare(words.condition(63), "Regen");
            compare(words.condition(81), "Schauer");
            compare(words.condition(99), "Gewitter");
            compare(words.condition(4), "");
        }

        function test_words_for_additional_values() {
            compare(words.uv(6.2), "6, hoch");
            compare(words.uv(2.9), "3, mäßig");
            compare(words.uv(2.4), "2, niedrig");
            compare(words.uv(5.5), "6, hoch");
            compare(words.uv(7.5), "8, sehr hoch");
            compare(words.uv(10.6), "11, extrem");
            compare(words.uv(11), "11, extrem");
            compare(words.air(20), "Gut");
            compare(words.air(32), "Ordentlich");
            compare(words.air(101), "Extrem schlecht");
            compare(words.pollen(model.pollen(root.example.air.pollen)), "Gräser hoch +1");
            compare(words.pollen([]), "Keine Belastung");
            compare(words.highLow(24, 13), "H: 24° T: 13°");
        }

        function test_names_of_days_and_hours() {
            compare(words.dayName(root.midnight * 1000, root.moment), "Heute");
            compare(words.dayName((root.midnight + 86400) * 1000, root.moment), "Do");
            compare(words.hourName(0, 1782288000000), "Jetzt");
            compare(words.hourName(1, 1782291600000), "11 Uhr");
        }

        function test_mapping() {
            compare(model.place, "Berlin");
            compare(model.temperature, 21);
            compare(model.days.length, 7);
            compare(model.days[1].time, (root.midnight + 86400) * 1000);
            compare(model.extras.map(extra => extra.value), ["6, hoch", "Ordentlich", "Gräser hoch +1"]);
            compare(model.high, 20, "high and low of today come from the first day");
            compare(model.low, 10);
            compare(model.span(4), {
                "low": 10,
                "high": 23
            });
        }

        function test_fahrenheit_is_converted_for_showing_only() {
            model.settings = {
                "unit": "fahrenheit"
            };
            fuzzyCompare(model.temperature, 69.8, 0.01);
            compare(model.days[0].high, 68);
            compare(model.days[0].highC, 20, "the colours of the bars stay those of the Celsius value");
            model.settings = {};
            compare(model.temperature, 21);
        }

        function test_colour_of_a_temperature() {
            compare(look.temperatureColor(-20), Qt.color("#0a84ff"));
            compare(look.temperatureColor(12), Qt.color("#30d158"));
            compare(look.temperatureColor(40), Qt.color("#ff453a"));
        }

        function test_card_shows_the_days_that_fit() {
            compare(card.dayCount, look.daysWithStack);
            card.height = card.minimumHeight;
            compare(card.dayCount, 0);
            card.height = 500;
            compare(card.dayCount, look.daysMost);
        }

        function test_large_view_shows_six_days_with_additional_values_and_seven_without() {
            compare(detail.dayCount, 6);
            const plain = JSON.parse(JSON.stringify(root.example));
            plain.uv_index_max = null;
            plain.air = null;
            detail.content = plain;
            compare(detail.dayCount, 7);
            detail.content = root.example;
        }

        // Open-Meteo asks for its name next to its data, and for the one of CAMS next to the
        // air quality (docs/data-sources.md).
        function test_large_view_names_the_sources_of_what_it_shows() {
            const credit = findChild(detail, "credit");
            compare(credit.text, "Wetterdaten: Open-Meteo.com (CC BY 4.0) · Luft und Pollen: CAMS ENSEMBLE");
            verify(texts(detail).includes(credit.text), "the line is to be seen");
            const plain = JSON.parse(JSON.stringify(root.example));
            plain.air = null;
            detail.content = plain;
            compare(credit.text, "Wetterdaten: Open-Meteo.com (CC BY 4.0)", "without air quality only the forecast");
            detail.content = null;
            verify(!credit.visible, "no data, no source");
            detail.content = root.example;
            // The widths of the large view in landscape and in portrait.
            for (const width of [587, 543]) {
                detail.width = width;
                compare(textFaults(detail), [], "the line lies on no other text");
                verify(!credit.truncated, "and fits the large view of width " + width);
            }
            detail.width = 320;
        }

        function test_missing_or_wrong_data_shows_nothing_and_fails_nothing() {
            for (const content of [null,
                {},
                {
                    "days": 5,
                    "hours": "x",
                    "current": null
                }
            ]) {
                card.content = content;
                detail.content = content;
                compare(card.dayCount, 0);
            }
            detail.content = root.example;
        }

        function test_words_for_a_problem() {
            compare(words.summary("", 2), "Teils bewölkt");
            compare(words.summary("unavailable", 2), "Keine aktuellen Wetterdaten");
            compare(words.summary("a word of a later version", 2), "Keine aktuellen Wetterdaten");
            compare(words.highLow(NaN, NaN), "");
        }

        // After the source has failed for longer than the values may be shown, the data part
        // sends no forecast and the word "unavailable" (README.md of this plugin).
        function test_too_old_weather_is_not_shown_and_says_why() {
            const expired = JSON.parse(JSON.stringify(root.example));
            Object.assign(expired, {
                "current": null,
                "days": [],
                "hours": [],
                "uv_index_max": null,
                "air": null,
                "error": "unavailable"
            });
            card.content = expired;
            detail.content = expired;
            for (const view of [card, detail]) {
                const shown = texts(view);
                verify(shown.includes("Keine aktuellen Wetterdaten"), "the sentence: " + shown);
                verify(!shown.some(text => text.startsWith("H:") || text.endsWith("°")), "no value: " + shown);
                compare(textFaults(view), []);
            }
            compare(model.problem, "", "the example has no problem");
            detail.content = root.example;
        }

        function test_in_a_row_the_days_stand_side_by_side_as_many_as_the_width_holds() {
            compare(rowCard.implicitWidth, look.widthInRow);
            compare(rowCard.minimumWidth, look.minimumWidthInRow);
            for (const [width, days] of [[look.minimumWidthInRow, 4], [look.widthInRow, 5], [330, 7], [500, 7]]) {
                rowCard.width = width;
                compare(rowCard.dayCount, days, "width " + width);
                wait(50);
                const labels = textBoxes(rowCard);
                const today = labels.find(label => label.item.text === "Heute");
                const next = labels.find(label => label.item.text === "Do");
                verify(next.rect.x > today.rect.x + today.rect.width, "the days stand beside each other");
                fuzzyCompare(next.rect.y, today.rect.y, 0.01);
                compare(textFaults(rowCard), [], "width " + width);
            }
            rowCard.width = look.minimumWidthInRow;
        }

        function test_in_a_row_low_and_bar_are_left_out() {
            const texts = textBoxes(rowCard).map(label => label.item.text);
            verify(texts.includes("20°"), "the high of today");
            verify(!texts.includes("11°"), "no low of a later day");
        }

        function test_head_puts_the_condition_below_when_it_does_not_fit_beside() {
            rowCard.width = look.minimumWidthInRow;
            verify(rowCard.headStacked);
            rowCard.width = 330;
            verify(!rowCard.headStacked);
            verify(!card.headStacked, "the card beside the photo keeps its head");
            rowCard.width = look.minimumWidthInRow;
        }

        function test_in_a_row_a_low_card_shows_the_head_only() {
            rowCard.height = 150;
            compare(rowCard.dayCount, 0);
            compare(textFaults(rowCard), []);
            rowCard.height = 220;
            compare(rowCard.dayCount, 4);
        }
    }
}
