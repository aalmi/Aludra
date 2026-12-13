import QtQuick
import Frame
import FrameTest
import ".."

// Card and large view of the rain radar: the sentences, the bars and their times, when the card
// is left out and when it reports itself, the narrow and the low card, the large view with its
// lines and its credit, and the layout rules at several sizes.
Item {
    id: root

    RainSamples {
        id: samples
    }

    width: 900
    height: 660

    RainLook {
        id: look
    }

    RainWords {
        id: words
    }

    Card {
        id: card

        width: 259
        height: 170
        content: samples.shower
        settings: samples.chosen({})
    }

    Card {
        id: narrowCard

        x: 270
        width: 132
        height: 220
        content: samples.raining
        settings: samples.chosen({})
    }

    Detail {
        id: detail

        x: 415
        width: 485
        height: 640
        content: samples.shower
        settings: samples.chosen({})
        context: ({
                "place": {
                    "name": "Berlin",
                    "lat": 52.52,
                    "lon": 13.405
                }
            })
    }

    PluginTestCase {
        name: "Rain"

        // Sets the clock of the device and lets every part read it anew.
        function clock(minutesAfterFetch: real) {
            Device.frozenNowMs = samples.fetchedMs + minutesAfterFetch * samples.minuteMs;
            for (const part of [card, narrowCard, detail]) {
                part.active = false;
                part.active = true;
            }
        }

        function barsOf(part: Item): var {
            return findChild(part, "bars");
        }

        function init() {
            card.content = samples.shower;
            card.settings = samples.chosen({});
            narrowCard.content = samples.raining;
            detail.content = samples.shower;
            clock(0);
        }

        function cleanupTestCase() {
            Device.frozenNowMs = NaN;
        }
        function test_card_says_when_rain_comes_and_shows_the_hour() {
            compare(texts(card), ["Regen in 11 Minuten", "Leichter Regen", "10:05", "11:05"]);
            compare(barsOf(card).shown.length, 12);
            verify(barsOf(card).height >= 60, "the bars have room");
            compare(barsOf(card).color, Style.colorTextPrimary);
            verify(!card.empty);
            clock(5);
            compare(texts(card), ["Regen in 6 Minuten", "Leichter Regen", "10:10", "11:05"]);
            compare(barsOf(card).shown.length, 11);
        }

        function test_card_says_when_rain_ends_or_lasts() {
            card.content = samples.raining;
            compare(texts(card), ["Regen hört in 31 Minuten auf", "Mäßiger Regen", "10:05", "11:05"]);
            card.content = samples.lasting;
            compare(texts(card), ["Regen hält die nächste Stunde an", "Starker Regen", "10:05", "11:05"]);
            card.content = samples.fallback;
            compare(texts(card), ["Regen in 6 Minuten", "Leichter Regen", "10:00", "11:00"]);
            compare(barsOf(card).shown.length, 4, "the coarser source has four wide bars");
        }

        function test_dry_card_is_left_out_unless_the_user_wants_it() {
            card.content = samples.dry;
            verify(card.empty);
            verify(!card.urgent);
            card.settings = samples.chosen({
                "only_rain": false
            });
            verify(!card.empty);
            compare(texts(card), ["Trocken in der nächsten Stunde", "10:05", "11:05"]);
            compare(barsOf(card).color, Style.colorTextSecondary, "a dry hour stays quiet");
            card.content = samples.shower;
            verify(!card.empty);
        }

        function test_card_reports_itself_when_rain_begins_within_the_set_time() {
            verify(card.urgent, "11 minutes ahead, 15 are set");
            card.settings = samples.chosen({
                "alert_min": "10"
            });
            verify(!card.urgent);
            clock(1);
            verify(card.urgent, "10 minutes ahead");
            clock(11);
            verify(!card.urgent, "rain that is falling is no news");
            card.settings = samples.chosen({
                "alert_min": "60"
            });
            for (const content of [samples.raining, samples.lasting, samples.dry]) {
                card.content = content;
                verify(!card.urgent);
            }
            card.content = samples.fallback;
            clock(0);
            verify(card.urgent, "the coarser source reports as well");
        }

        function test_card_with_an_old_forecast_says_so_or_is_left_out() {
            clock(21);
            verify(card.empty, "nothing is better than an old forecast");
            verify(!card.urgent);
            card.settings = samples.chosen({
                "only_rain": false
            });
            verify(!card.empty);
            compare(texts(card), ["Gerade gibt es keine aktuelle Regenvorhersage."]);
            card.content = null;
            compare(texts(card), ["Gerade gibt es keine aktuelle Regenvorhersage."]);
        }

        function test_narrow_card_sets_the_sentence_smaller() {
            verify(narrowCard.narrow);
            verify(!card.narrow);
            compare(texts(narrowCard), ["Regen hört in 31 Minuten auf", "Mäßiger Regen", "10:05", "11:05"]);
            compare(barsOf(narrowCard).shown.length, 12);
            verify(barsOf(narrowCard).barWidth >= 5, "twelve bars still fit");
        }

        function test_low_card_shows_the_sentence_and_the_bars_alone() {
            card.height = 120;
            compare(texts(card), ["Regen in 11 Minuten"]);
            verify(barsOf(card).visible);
            verify(barsOf(card).height >= look.chartMinHeight);
            card.height = 170;
        }

        function test_large_view_shows_the_hour_over_the_times_of_the_day() {
            compare(texts(detail), ["Regenradar", "Berlin · Stand 10:00 Uhr", "Regen in 11 Minuten", "Leichter Regen · 10:20 bis 10:50 Uhr · höchstens 2,4 mm/h", "stark", "mäßig", "10:05", "10:20", "10:35", "10:50", "11:05", words.creditRadar]);
            compare(barsOf(detail).shown.length, 12);
            detail.content = samples.raining;
            compare(texts(detail).slice(2, 4), ["Regen hört in 31 Minuten auf", "Mäßiger Regen · bis 10:40 Uhr · höchstens 7,2 mm/h"]);
            detail.content = samples.lasting;
            compare(texts(detail).slice(2, 4), ["Regen hält die nächste Stunde an", "Starker Regen · höchstens 14,4 mm/h"]);
            detail.content = samples.dry;
            compare(texts(detail).slice(2, 5), ["Trocken in der nächsten Stunde", "stark", "mäßig"]);
        }

        function test_large_view_draws_lines_where_rain_gets_another_name() {
            const bars = barsOf(detail);
            const lines = textBoxes(detail).filter(box => ["stark", "mäßig"].includes(box.item.text));
            compare(lines.length, 2);
            const top = bars.mapToItem(detail, 0, 0).y;
            const middle = box => box.rect.y + box.rect.height / 2;
            fuzzyCompare(middle(lines[0]), top, 0.5, "ten millimetres an hour fill the height");
            fuzzyCompare(middle(lines[1]), top + bars.height / 2, 0.5, "2.5 mm/h reach half of it");
            verify(lines[1].rect.x >= bars.mapToItem(detail, bars.width, 0).x, "the words stand beside the bars");
            verify(bars.height >= look.largeChartMinHeight && bars.height <= look.largeChartMaxHeight);
            verify(barsOf(card).width === card.contentWidth, "a card has no such lines");
        }

        function test_large_view_names_fewer_times_as_the_hour_runs_out() {
            clock(5);
            compare(texts(detail).slice(6, -1), ["10:10", "10:25", "10:40", "11:05"]);
            clock(10);
            compare(texts(detail).slice(6, -1), ["10:15", "10:30", "10:45", "11:05"]);
        }

        function test_large_view_says_when_the_values_are_no_radar() {
            detail.content = samples.fallback;
            const shown = texts(detail);
            compare(shown.slice(1, 4), ["Berlin · Stand 10:09 Uhr", "Regen in 6 Minuten", "Leichter Regen · ab 10:15 Uhr · höchstens 2,4 mm/h"]);
            compare(shown.slice(6, 11), ["10:00", "10:15", "10:30", "10:45", "11:00"]);
            compare(shown.slice(11), [words.modelNote, "Wetterdaten: Open-Meteo.com (CC BY 4.0)"]);
        }

        function test_large_view_with_an_old_forecast_says_so() {
            clock(21);
            compare(texts(detail), ["Regenradar", "Berlin · Stand 10:00 Uhr", "Gerade gibt es keine aktuelle Regenvorhersage."]);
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
            compare(credit.text, "Datenbasis: Deutscher Wetterdienst (CC BY 4.0), Radarwerte ausgewertet · über Bright Sky");
            verify(!credit.truncated, "the terms of the source ask for the whole note");
            detail.width = 485;
            detail.height = 640;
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
            const contents = {
                "shower": samples.shower,
                "raining": samples.raining,
                "lasting": samples.lasting,
                "dry": samples.dry,
                "fallback": samples.fallback
            };
            const rows = [];
            for (const size of sizes) {
                for (const name of Object.keys(contents))
                    rows.push(Object.assign({}, size, {
                        "tag": size.tag + ", " + name,
                        "content": contents[name]
                    }));
            }
            return rows;
        }

        function test_layout_rules_hold_at_every_size_a_part_can_get(size: var) {
            const before = Qt.size(size.part.width, size.part.height);
            size.part.width = size.width;
            size.part.height = size.height;
            size.part.content = size.content;
            card.settings = samples.chosen({
                "only_rain": false
            });
            compare(layoutFaults(size.part), []);
            size.part.width = before.width;
            size.part.height = before.height;
        }
    }
}
