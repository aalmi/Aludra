import QtQuick
import Frame
import FrameTest
import ".."

// Card and large view of the plugin: when the card is left out, there, and reporting itself. Its
// sentences before and during the time to look. The narrow and the low card. The large view with
// its time line, compass, notes and the next showers. The layout rules at several sizes.
Item {
    id: root

    NightskySamples {
        id: samples
    }

    NightskyLook {
        id: look
    }

    width: 900
    height: 660

    Card {
        id: card

        width: 259
        height: 170
        content: samples.shower
    }

    Card {
        id: narrowCard

        x: 270
        width: 132
        height: 220
        content: samples.both
    }

    Detail {
        id: detail

        x: 415
        width: 485
        height: 640
        content: samples.shower
        context: ({
                "place": {
                    "name": "Berlin",
                    "lat": 52.52,
                    "lon": 13.405
                }
            })
    }

    PluginTestCase {
        name: "Nightsky"

        // Sets the clock of the device (Unix seconds) and lets every part read it anew.
        function at(seconds: int) {
            Device.frozenNowMs = seconds * 1000;
            for (const part of [card, narrowCard, detail]) {
                part.active = false;
                part.active = true;
            }
        }

        function spansOf(part: Item): var {
            const found = [];
            const collect = item => {
                if (item.objectName === "span")
                    found.push(item);
                for (const child of item.children)
                    collect(child);
            };
            collect(part);
            return found;
        }

        function init() {
            card.content = samples.shower;
            card.width = 259;
            card.height = 170;
            narrowCard.content = samples.both;
            detail.content = samples.shower;
            detail.width = 485;
            detail.height = 640;
            at(samples.noon);
        }

        function cleanupTestCase() {
            Device.frozenNowMs = NaN;
        }

        function test_card_names_the_shower_and_says_when_and_where_to_look() {
            compare(texts(card), ["Heute Nacht", "Perseiden", "Bester Blick ab 23 Uhr nach Nordosten"]);
            verify(!card.empty);
            verify(!card.urgent, "in the morning nothing is urgent");
        }

        function test_card_is_left_out_while_nothing_is_ahead() {
            for (const name of ["quiet", "overcast", "bright"]) {
                card.content = samples.contents[name];
                verify(card.empty, name);
                verify(!card.urgent, name);
                compare(texts(card), ["Heute Nacht"], name);
            }
            card.content = null;
            verify(card.empty);
            card.content = samples.shower;
            verify(!card.empty);
            at(samples.morning - 60);
            verify(card.empty, "before the afternoon");
            at(samples.morning);
            verify(!card.empty);
            at(samples.darkUntil + 60);
            verify(card.empty, "after the time to look");
        }

        function test_card_reports_itself_before_the_frame_rests_and_until_it_is_over() {
            at(samples.alert - 60);
            verify(!card.urgent);
            at(samples.alert);
            verify(card.urgent);
            compare(texts(card)[2], "Bester Blick ab 23 Uhr nach Nordosten");
            at(samples.meteorsFrom + 60);
            verify(card.urgent);
            at(samples.darkUntil + 60);
            verify(!card.urgent);
            card.content = samples.overcast;
            at(samples.alert);
            verify(!card.urgent, "a card that is left out reports nothing");
        }

        function test_card_says_until_when_once_the_time_to_look_runs() {
            at(samples.meteorsFrom + 60);
            compare(texts(card), ["Heute Nacht", "Perseiden", "Bester Blick bis 3 Uhr nach Nordosten"]);
        }

        function test_card_announces_aurora() {
            card.content = samples.aurora;
            compare(texts(card), ["Heute Nacht", "Polarlicht möglich", "Ab 23 Uhr nach Norden schauen"]);
            at(samples.alert);
            verify(card.urgent);
            at(samples.auroraFrom);
            compare(texts(card)[2], "Bis 4 Uhr nach Norden schauen");
        }

        function test_card_with_both_shows_both_in_the_order_they_begin() {
            card.content = samples.both;
            compare(texts(card), ["Heute Nacht", "Polarlicht wahrscheinlich", "Ab 23 Uhr nach Norden schauen", "Perseiden", "Bester Blick ab 23 Uhr nach Nordosten"]);
            compare(layoutFaults(card), []);
            at(samples.darkUntil + 60);
            compare(texts(card), ["Heute Nacht", "Polarlicht wahrscheinlich", "Bis 4 Uhr nach Norden schauen"]);
        }

        function test_narrow_card_uses_short_names_and_sentences() {
            verify(narrowCard.narrow);
            verify(!card.narrow);
            compare(texts(narrowCard), ["Heute Nacht", "Polarlicht", "wahrscheinlich\nab 23 Uhr · N", "Perseiden", "ab 23 Uhr · NO"]);
            narrowCard.content = samples.shower;
            compare(texts(narrowCard), ["Heute Nacht", "Perseiden", "ab 23 Uhr · NO"]);
        }

        function test_low_card_with_both_drops_the_heading_and_keeps_to_one_line_each() {
            card.content = samples.both;
            card.width = 255;
            card.height = 120;
            verify(card.tight);
            compare(texts(card), ["Polarlicht wahrscheinlich", "ab 23 Uhr · N", "Perseiden", "ab 23 Uhr · NO"]);
            compare(layoutFaults(card), []);
            card.content = samples.shower;
            verify(!card.tight);
            compare(texts(card), ["Heute Nacht", "Perseiden", "Bester Blick ab 23 Uhr nach Nordosten"]);
        }

        function test_large_view_of_a_shower() {
            compare(texts(detail), ["Nachthimmel", "Berlin · Nacht auf den 25. Juni", "Dunkel", "Perseiden", "Sonnenuntergang 20:38", "Sonnenaufgang 05:45", "Perseiden", "Bester Blick von 23 bis 3 Uhr nach Nordosten. Zu erwarten ist alle ein bis zwei Minuten eine Sternschnuppe.", "Die Perseiden sind Staub des Kometen Swift-Tuttle, den die Erde jedes Jahr im August durchquert. Ihre Sternschnuppen sind schnell und oft hell und scheinen aus dem Sternbild Perseus zu kommen.", "N", "Bewölkung in dieser Zeit: etwa 20 %", "Polarlicht unwahrscheinlich: Kp 2,3 vorhergesagt, hier nötig etwa Kp 5,9", "Als Nächstes", "Delta-Aquariiden", "30. Juli", "Draconiden", "9. Oktober", "Orioniden", "21. Oktober", "Kp-Vorhersage: NOAA SWPC · Bewölkung: Open-Meteo.com (CC BY 4.0)"]);
        }

        function test_large_view_of_aurora_gives_the_level_and_its_reason() {
            detail.content = samples.aurora;
            const shown = texts(detail);
            compare(shown.slice(2, 4), ["Dunkel", "Polarlicht"]);
            compare(shown.slice(6, 9), ["Polarlicht möglich", "Von 23 bis 4 Uhr nach Norden schauen. Meist steht es dann tief über dem Horizont.", "Vorhergesagt ist Kp 6,3. An diesem Ort ist Polarlicht ab etwa Kp 5,9 möglich und ab Kp 6,9 wahrscheinlich. Eine Vorhersage, kein Versprechen."]);
            compare(shown.slice(9, 12), ["N", "Bewölkung in dieser Zeit: etwa 20 %", "Als Nächstes"]);
            compare(shown.slice(12, 20), ["Delta-Aquariiden", "30. Juli", "Perseiden", "13. August", "Draconiden", "9. Oktober", "Orioniden", "21. Oktober"]);
        }

        function test_large_view_with_both_names_the_moon_on_the_time_line() {
            detail.content = samples.both;
            const shown = texts(detail);
            compare(shown.slice(2, 6), ["Dunkel", "Mond · 84 %", "Polarlicht", "Perseiden"]);
            verify(shown.includes("Polarlicht wahrscheinlich"));
            verify(shown.includes("Von 23 bis 4 Uhr nach Norden schauen. Es kann dann auch hoch am Himmel stehen."));
            verify(!shown.some(text => text.startsWith("Polarlicht unwahrscheinlich")));
            compare(spansOf(detail).length, 4);
        }

        function test_time_line_places_darkness_and_the_time_to_look_between_dusk_and_dawn() {
            const timeline = findChild(detail, "timeline");
            const spans = spansOf(detail);
            compare(spans.length, 2);
            const left = look.timelineLabelWidth;
            const share = seconds => left + timeline.trackWidth * (seconds - samples.sunset) / (samples.sunrise - samples.sunset);
            fuzzyCompare(spans[0].x, share(samples.darkFrom), 0.5);
            fuzzyCompare(spans[0].x + spans[0].width, share(samples.darkUntil), 0.5);
            fuzzyCompare(spans[1].x, share(samples.meteorsFrom), 0.5);
            compare(spans[1].color, Style.colorTextPrimary, "what the night announces stands out");
            verify(spans[0].color !== spans[1].color);
            verify(spans[0].x > left && spans[0].x + spans[0].width < timeline.width);
        }

        function test_time_line_marks_the_present_moment_only_during_the_night() {
            const now = findChild(detail, "now");
            const timeline = findChild(detail, "timeline");
            verify(!now.visible, "in the morning");
            at(samples.darkFrom);
            verify(now.visible);
            // The clock of a part moves on with the minute.
            const expected = look.timelineLabelWidth + timeline.trackWidth * (samples.darkFrom - samples.darkFrom % 60 - samples.sunset) / (samples.sunrise - samples.sunset);
            fuzzyCompare(now.x + now.width / 2, expected, 0.5);
            at(samples.sunrise + 60);
            verify(!now.visible);
        }

        function test_compass_points_where_to_look() {
            const compass = findChild(detail, "compass");
            const dot = findChild(compass, "dot");
            const middle = look.compassSize / 2;
            verify(dot.x + dot.width / 2 > middle, "north-east: right of the middle");
            verify(dot.y + dot.height / 2 < middle, "and above it");
            compass.azimuth = 0;
            fuzzyCompare(dot.x + dot.width / 2, middle, 0.01);
            fuzzyCompare(dot.y + dot.height / 2, 0, 0.01);
            compass.azimuth = 180;
            fuzzyCompare(dot.y + dot.height / 2, look.compassSize, 0.01);
            compass.azimuth = 270;
            fuzzyCompare(dot.x + dot.width / 2, 0, 0.01);
            compare(findChild(compass, "needle").rotation, 270);
        }

        function test_large_view_of_a_quiet_night_says_so_and_lists_what_comes() {
            detail.content = samples.quiet;
            compare(texts(detail), ["Nachthimmel", "Berlin · Nacht auf den 25. Juni", "Dunkel", "Sonnenuntergang 20:38", "Sonnenaufgang 05:45", "In dieser Nacht steht nichts Besonderes an.", "Polarlicht unwahrscheinlich: Kp 2,3 vorhergesagt, hier nötig etwa Kp 5,9", "Als Nächstes", "Delta-Aquariiden", "30. Juli", "Perseiden", "13. August", "Draconiden", "9. Oktober", "Orioniden", "21. Oktober", "Kp-Vorhersage: NOAA SWPC"]);
        }

        function test_large_view_without_data_and_without_darkness() {
            detail.content = samples.bright;
            compare(texts(detail).slice(0, 4), ["Nachthimmel", "Berlin", "Zurzeit wird es hier nachts nicht dunkel.", "Als Nächstes"]);
            compare(findChild(detail, "timeline").height, 0);
            detail.content = null;
            // The rows of a RowList are arranged a moment later (Qt.callLater).
            tryVerify(() => texts(detail).length === 3);
            compare(texts(detail), ["Nachthimmel", "Berlin", "Zurzeit wird es hier nachts nicht dunkel."]);
        }

        function test_large_view_says_why_a_night_is_not_announced_under_clouds() {
            detail.content = samples.overcast;
            const shown = texts(detail);
            verify(shown.includes("Perseiden"));
            verify(shown.includes("Der Himmel ist bedeckt vorhergesagt. Das lohnt heute Nacht nicht."));
        }

        function test_large_view_says_when_the_forecast_is_missing() {
            const without = JSON.parse(JSON.stringify(samples.shower));
            without.aurora = null;
            without.error = "unavailable";
            without.clouds = null;
            detail.content = without;
            const shown = texts(detail);
            verify(shown.includes("Für Polarlicht gibt es gerade keine Vorhersage."));
            verify(!findChild(detail, "credit").visible, "nothing was asked, nothing is credited");
        }

        function test_next_showers_show_as_many_as_fit() {
            const list = findChild(detail, "next");
            tryCompare(list, "shownCount", 3);
            detail.content = samples.both;
            detail.width = 587;
            detail.height = 543;
            settle();
            verify(list.shownCount < 3, "two announcements leave less room");
            compare(layoutFaults(detail), []);
        }

        function test_credit_is_never_cut_off_data(): var {
            return [
                {
                    "tag": "landscape",
                    "width": 587,
                    "height": 543
                },
                {
                    "tag": "portrait",
                    "width": 543,
                    "height": 641
                }
            ];
        }

        function test_credit_is_never_cut_off(size: var) {
            detail.width = size.width;
            detail.height = size.height;
            settle();
            const credit = findChild(detail, "credit");
            compare(credit.text, "Kp-Vorhersage: NOAA SWPC · Bewölkung: Open-Meteo.com (CC BY 4.0)");
            verify(!credit.truncated, "the terms of the sources ask for the whole note");
        }

        function test_layout_rules_hold_at_every_size_a_part_can_get_data(): var {
            const sizes = [
                {
                    "tag": "card in the stack, landscape",
                    "part": card,
                    "width": 259,
                    "height": 170
                },
                {
                    "tag": "card in the bar, portrait",
                    "part": card,
                    "width": 132,
                    "height": 220
                },
                {
                    "tag": "card, narrowest",
                    "part": card,
                    "width": 130,
                    "height": 170
                },
                {
                    "tag": "card, lowest",
                    "part": card,
                    "width": 255,
                    "height": 120
                },
                {
                    "tag": "card alone in the bar, portrait",
                    "part": card,
                    "width": 495,
                    "height": 220
                },
                {
                    "tag": "card alone in the stack, landscape",
                    "part": card,
                    "width": 259,
                    "height": 511
                },
                {
                    "tag": "large view, landscape",
                    "part": detail,
                    "width": 587,
                    "height": 543
                },
                {
                    "tag": "large view, portrait",
                    "part": detail,
                    "width": 543,
                    "height": 641
                }
            ];
            const rows = [];
            for (const size of sizes) {
                for (const name of Object.keys(samples.contents)) {
                    for (const running of [false, true])
                        rows.push(Object.assign({}, size, {
                            "tag": size.tag + ", " + name + (running ? ", running" : ""),
                            "content": samples.contents[name],
                            "running": running
                        }));
                }
            }
            return rows;
        }

        function test_layout_rules_hold_at_every_size_a_part_can_get(size: var) {
            size.part.width = size.width;
            size.part.height = size.height;
            size.part.content = size.content;
            at(size.running ? samples.meteorsFrom + 60 : samples.alert);
            compare(layoutFaults(size.part), []);
        }
    }
}
