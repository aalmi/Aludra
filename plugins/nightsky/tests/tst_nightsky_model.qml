import QtQuick
import QtTest
import ".."

// The mapping of `data` to what is shown and the words made from it: when the card is there and
// when it reports itself, what foreign or broken data leaves, the sentences and their forms.
Item {
    id: root

    NightskySamples {
        id: samples
    }

    NightskyWords {
        id: words
    }

    NightskyModel {
        id: model

        content: samples.shower
    }

    TestCase {
        name: "NightskyModel"

        function at(seconds: int) {
            model.clockMs = seconds * 1000;
        }

        function init() {
            model.content = samples.shower;
            at(samples.noon);
        }

        function test_night_and_announcement_of_the_example() {
            compare(model.night.beginsMs, samples.sunset * 1000);
            compare(model.night.endsMs, samples.sunrise * 1000);
            compare(model.night.darkFromMs, samples.darkFrom * 1000);
            compare(model.night.moonPercent, 0);
            compare(model.night.moonUp, []);
            compare(model.events.length, 1);
            const event = model.events[0];
            compare([event.kind, event.shower, event.level, event.moonlit], ["meteors", "perseids", "many", false]);
            compare([event.fromMs, event.untilMs, event.alertMs], [samples.meteorsFrom * 1000, samples.darkUntil * 1000, samples.alert * 1000]);
            compare([event.azimuth, event.altitude], [48, 45]);
            compare(model.forecast.level, "unlikely");
            compare(model.aurora, null);
            compare(model.cloudPercent, 20);
            verify(!model.overcast && !model.forecastMissing);
        }

        function test_card_is_there_from_the_afternoon_until_the_last_announcement_is_over() {
            at(samples.morning - 60);
            verify(!model.shown, "before the afternoon");
            at(samples.morning);
            verify(model.shown);
            at(samples.darkUntil - 60);
            verify(model.shown);
            at(samples.darkUntil);
            verify(!model.shown, "the time to look is over");
            compare(model.events, []);
        }

        function test_card_reports_itself_from_the_moment_the_data_part_names() {
            at(samples.alert - 60);
            verify(model.shown && !model.urgent);
            at(samples.alert);
            verify(model.urgent);
            at(samples.meteorsFrom + 3600);
            verify(model.urgent, "while it runs");
            at(samples.darkUntil);
            verify(!model.urgent, "what is over is no news");
        }

        function test_without_a_moment_to_report_it_reports_when_it_begins() {
            model.content = samples.changed(samples.shower, "meteors", {
                "alert_at": null
            });
            at(samples.meteorsFrom - 60);
            verify(!model.urgent);
            at(samples.meteorsFrom);
            verify(model.urgent);
        }

        function test_nothing_is_announced_under_a_closed_sky() {
            at(samples.alert);
            model.content = samples.overcast;
            verify(!model.shown && !model.urgent);
            compare(model.events.length, 1, "the large view still says what would be there");
            compare(model.cloudPercent, 92);
        }

        function test_quiet_night_and_bright_night_show_nothing() {
            at(samples.alert);
            for (const content of [samples.quiet, samples.bright, null, undefined, 7, "x", [],
                {}
            ]) {
                model.content = content;
                verify(!model.shown && !model.urgent);
                compare(model.events, []);
            }
            model.content = samples.bright;
            compare(model.night, null);
            compare(model.upcoming.length, 4);
        }

        function test_aurora_counts_from_possible_on() {
            at(samples.alert);
            model.content = samples.aurora;
            compare(model.events.length, 1);
            compare([model.events[0].kind, model.events[0].level, model.events[0].kpMax], ["aurora", "possible", 6.33]);
            compare([model.aurora.possibleKp, model.aurora.likelyKp, model.aurora.azimuth], [5.9, 6.9, 0]);
            verify(model.shown && model.urgent);
            model.content = samples.changed(samples.aurora, "aurora", {
                "level": "unlikely"
            });
            compare(model.events, []);
            compare(model.forecast.level, "unlikely");
        }

        function test_two_announcements_come_in_the_order_they_begin_and_end_one_by_one() {
            model.content = samples.both;
            compare(model.events.map(event => event.kind), ["aurora", "meteors"]);
            at(samples.darkUntil);
            compare(model.events.map(event => event.kind), ["aurora"]);
            verify(model.shown && model.urgent);
            at(samples.auroraUntil);
            verify(!model.shown);
        }

        function test_broken_fields_leave_no_announcement_data(): var {
            return [
                {
                    "tag": "no level",
                    "part": "meteors",
                    "changes": {
                        "level": "lots"
                    }
                },
                {
                    "tag": "no name",
                    "part": "meteors",
                    "changes": {
                        "shower": 7
                    }
                },
                {
                    "tag": "no begin",
                    "part": "meteors",
                    "changes": {
                        "from": "23:16"
                    }
                },
                {
                    "tag": "end before begin",
                    "part": "meteors",
                    "changes": {
                        "until": 1782335000
                    }
                },
                {
                    "tag": "no direction",
                    "part": "meteors",
                    "changes": {
                        "azimuth_deg": null
                    }
                },
                {
                    "tag": "no darkness",
                    "part": "night",
                    "changes": {
                        "dark_from": null
                    }
                },
                {
                    "tag": "darkness backwards",
                    "part": "night",
                    "changes": {
                        "dark_until": 1782335000
                    }
                }
            ];
        }

        function test_broken_fields_leave_no_announcement(row: var) {
            at(samples.alert);
            verify(model.shown);
            model.content = samples.changed(samples.shower, row.part, row.changes);
            verify(!model.shown, row.tag);
            verify(!model.urgent);
        }

        function test_broken_side_fields_are_empty_values() {
            model.content = samples.changed(samples.changed(samples.shower, "night", {
                "sunset": "evening",
                "sunrise": null,
                "moon": {
                    "illuminated_percent": 140,
                    "up": [[1, "x"], 7, [samples.moonset, samples.sunset], [samples.sunset, samples.moonset]]
                }
            }), "clouds", {
                "percent": -3,
                "overcast": "yes"
            });
            compare(model.night.beginsMs, samples.darkFrom * 1000, "without a sunset the darkness bounds the night");
            compare(model.night.endsMs, samples.darkUntil * 1000);
            verify(isNaN(model.night.moonPercent) && isNaN(model.cloudPercent));
            compare(model.night.moonUp.length, 1);
            verify(!model.overcast);
            at(samples.alert);
            verify(model.shown);
        }

        function test_next_showers_leave_out_tonights_and_what_is_over() {
            compare(model.upcoming.map(entry => entry.shower), ["delta_aquariids", "draconids", "orionids"]);
            model.content = samples.quiet;
            compare(model.upcoming.map(entry => entry.shower), ["delta_aquariids", "perseids", "draconids", "orionids"]);
            model.clockMs = 1786587091000;
            compare(model.upcoming.map(entry => entry.shower), ["draconids", "orionids"]);
            const broken = JSON.parse(JSON.stringify(samples.quiet));
            broken.upcoming = [null, 3,
                {
                    "shower": 9,
                    "peak": 1791509217
                },
                {
                    "shower": "orionids",
                    "peak": "soon"
                },
                {
                    "shower": "leonids",
                    "peak": 1794000000
                }
            ];
            model.content = broken;
            compare(model.upcoming.map(entry => entry.shower), ["leonids"]);
            broken.upcoming = "x";
            model.content = broken;
            compare(model.upcoming, []);
        }

        function test_a_resting_clock_never_lies_before_the_fetch() {
            model.clockMs = (samples.fetched - 3600) * 1000;
            compare(model.nowMs, samples.fetched * 1000);
            model.clockMs = NaN;
            compare(model.nowMs, samples.fetched * 1000);
            verify(!model.shown, "fetched at nine, before the afternoon");
            model.content = samples.changed(samples.shower, "night", {
                "show_from": samples.fetched
            });
            verify(model.shown, "the moment of the fetch stands in for the clock");
            model.content = null;
            verify(isNaN(model.nowMs));
            verify(!model.shown);
        }

        function test_missing_forecast_is_noted() {
            const without = JSON.parse(JSON.stringify(samples.shower));
            without.aurora = null;
            without.error = "unavailable";
            model.content = without;
            verify(model.forecastMissing);
            compare(model.forecast, null);
            at(samples.alert);
            verify(model.shown, "the shower is announced all the same");
        }
    }

    TestCase {
        name: "NightskyWords"

        readonly property var meteors: ({
                "kind": "meteors",
                "shower": "perseids",
                "level": "many",
                "moonlit": false,
                "fromMs": samples.meteorsFrom * 1000,
                "untilMs": samples.darkUntil * 1000,
                "azimuth": 48
            })
        readonly property var aurora: ({
                "kind": "aurora",
                "level": "possible",
                "kpMax": 6.33,
                "possibleKp": 5.9,
                "likelyKp": 6.9,
                "fromMs": samples.auroraFrom * 1000,
                "untilMs": samples.auroraUntil * 1000,
                "azimuth": 0
            })

        function test_hours_are_rounded_to_the_nearest() {
            compare(words.hourOf(samples.meteorsFrom * 1000), "23 Uhr");
            compare(words.hourOf((samples.auroraFrom - 1800) * 1000), "23 Uhr");
            compare(words.hourOf((samples.auroraFrom - 1801) * 1000), "22 Uhr");
            compare(words.hourOf((samples.auroraFrom + 3000) * 1000), "0 Uhr");
            compare(words.hourOf(samples.auroraUntil * 1000), "4 Uhr");
        }

        function test_eight_directions() {
            const expected = [[0, "N"], [22, "N"], [23, "NO"], [48, "NO"], [90, "O"], [135, "SO"], [180, "S"], [225, "SW"], [270, "W"], [315, "NW"], [338, "N"], [359.5, "N"], [360, "N"], [-45, "NW"], [405, "NO"]];
            for (const pair of expected)
                compare(words.compass[words.sector(pair[0])], pair[1], pair[0] + " degrees");
            compare(words.towards.length, 8);
            compare(words.compass.length, 8);
        }

        function test_sentences_of_the_card() {
            compare(words.name(meteors), "Perseiden");
            compare(words.sentence(meteors, false), "Bester Blick ab 23 Uhr nach Nordosten");
            compare(words.sentence(meteors, true), "Bester Blick bis 3 Uhr nach Nordosten");
            compare(words.shortSentence(meteors, false), "ab 23 Uhr · NO");
            compare(words.shortSentence(meteors, true), "bis 3 Uhr · NO");
            compare(words.name(aurora), "Polarlicht möglich");
            compare(words.shortName(aurora), "Polarlicht");
            compare(words.sentence(aurora, false), "Ab 23 Uhr nach Norden schauen");
            compare(words.sentence(aurora, true), "Bis 4 Uhr nach Norden schauen");
            compare(words.shortSentence(aurora, false), "ab 23 Uhr · N");
            compare(words.narrowSentence(aurora, false), "möglich\nab 23 Uhr · N");
            compare(words.narrowSentence(meteors, true), "bis 3 Uhr · NO");
            compare(words.name(Object.assign({}, aurora, {
                "level": "likely"
            })), "Polarlicht wahrscheinlich");
            compare(words.sentence(Object.assign({}, aurora, {
                "azimuth": 180
            }), false), "Ab 23 Uhr nach Süden schauen");
        }

        function test_sentences_of_the_large_view() {
            compare(words.advice(meteors), "Bester Blick von 23 bis 3 Uhr nach Nordosten. Zu erwarten ist alle ein bis zwei Minuten eine Sternschnuppe.");
            compare(words.advice(Object.assign({}, meteors, {
                "level": "some",
                "moonlit": true
            })), "Bester Blick von 23 bis 3 Uhr nach Nordosten. Zu erwarten ist alle paar Minuten eine Sternschnuppe. Der helle Mond überstrahlt die schwächeren.");
            compare(words.advice(aurora), "Von 23 bis 4 Uhr nach Norden schauen. Meist steht es dann tief über dem Horizont.");
            // A window of minutes whose ends round to the same hour.
            const brief = Object.assign({}, aurora, {
                "fromMs": (samples.auroraUntil - 1200) * 1000,
                "untilMs": samples.auroraUntil * 1000
            });
            compare(words.advice(brief), "Gegen 4 Uhr nach Norden schauen. Meist steht es dann tief über dem Horizont.");
            compare(words.span(Object.assign({}, meteors, {
                "untilMs": meteors.fromMs + 600000
            })), "gegen 23 Uhr");
            compare(words.advice(Object.assign({}, aurora, {
                "level": "likely"
            })), "Von 23 bis 4 Uhr nach Norden schauen. Es kann dann auch hoch am Himmel stehen.");
            compare(words.reason(aurora), "Vorhergesagt ist Kp 6,3. An diesem Ort ist Polarlicht ab etwa Kp 5,9 möglich und ab Kp 6,9 wahrscheinlich. Eine Vorhersage, kein Versprechen.");
            verify(words.reason(meteors).startsWith("Die Perseiden sind Staub des Kometen Swift-Tuttle"));
            compare(words.unlikely({
                "kpMax": 2.33,
                "possibleKp": 5.9
            }), "Polarlicht unwahrscheinlich: Kp 2,3 vorhergesagt, hier nötig etwa Kp 5,9");
            compare(words.cloudCover(19.6), "Bewölkung in dieser Zeit: etwa 20 %");
            compare(words.subtitle("Berlin", samples.sunrise * 1000), "Berlin · Nacht auf den 25. Juni");
            compare(words.subtitle("", samples.sunrise * 1000), "Nacht auf den 25. Juni");
            compare(words.subtitle("Berlin", NaN), "Berlin");
            compare(words.moonLabel(84), "Mond · 84 %");
            compare(words.moonLabel(NaN), "Mond");
        }

        function test_every_shower_has_a_name_and_two_sentences() {
            const keys = Object.keys(words.showers);
            compare(keys.length, 10);
            compare(Object.keys(words.showerNotes).sort(), keys.slice().sort());
            for (const key of keys) {
                verify(words.shower(key).endsWith("iden"), key);
                const sentences = words.showerNotes[key].split(". ");
                compare(sentences.length, 2, key);
                verify(words.showerNotes[key].endsWith("."), key);
                verify(words.showerNotes[key].length <= 200, key + " stays short");
            }
        }

        function test_unknown_shower_is_still_announced() {
            const unknown = Object.assign({}, meteors, {
                "shower": "andromedids"
            });
            compare(words.name(unknown), "Sternschnuppen");
            compare(words.reason(unknown), "");
        }

        function test_credit_names_what_was_asked() {
            compare(words.credit(true, true), "Kp-Vorhersage: NOAA SWPC · Bewölkung: Open-Meteo.com (CC BY 4.0)");
            compare(words.credit(true, false), "Kp-Vorhersage: NOAA SWPC");
            compare(words.credit(false, true), "Bewölkung: Open-Meteo.com (CC BY 4.0)");
            compare(words.credit(false, false), "");
        }
    }
}
