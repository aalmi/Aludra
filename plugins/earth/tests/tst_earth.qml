pragma ComponentBehavior: Bound
import QtQuick
import FrameTest
import Frame as Frame
import ".."

// "Erde jetzt" as it is drawn: what card and large view show, that the place is in view and lit
// as the time says, and that nothing is drawn while nothing changes. The mapping of `data`:
// tst_earth_model.qml, fingers on the globe: tst_earth_touch.qml.
Item {
    id: root

    property int frames: 0

    width: 900
    height: 640

    EarthSamples {
        id: samples
    }

    Connections {
        target: root.Window.window

        function onFrameSwapped() {
            root.frames += 1;
        }
    }

    EarthWords {
        id: words
    }

    Card {
        id: card

        width: 255
        height: 170
        content: samples.example
        context: samples.berlinContext
    }

    Card {
        id: narrowCard

        y: 180
        width: 132
        height: 220
        content: samples.example
        context: samples.berlinContext
    }

    Detail {
        id: detail

        x: 270
        width: 600
        height: 560
        content: samples.example
        context: samples.berlinContext
    }

    // The same parts as the app shows them in a language written from right to left.
    Item {
        y: 700
        width: 900
        height: 560
        LayoutMirroring.enabled: true
        LayoutMirroring.childrenInherit: true

        Card {
            id: mirroredCard

            width: 255
            height: 170
            content: samples.example
            context: samples.berlinContext
        }

        Detail {
            id: mirroredDetail

            x: 270
            width: 600
            height: 500
            content: samples.example
            context: samples.berlinContext
        }
    }

    PluginTestCase {
        name: "Earth"

        function init() {
            failOnWarning(/.?/);
            Frame.Device.frozenNowMs = samples.moment;
            for (const part of [card, narrowCard, detail]) {
                part.content = samples.example;
                part.settings = {
                    "turn": false
                };
                part.active = false;
            }
            card.width = 255;
            card.height = 170;
        }

        function test_parts_mirror_for_a_language_written_from_right_to_left() {
            Frame.Texts.language = "ar";
            settle();
            compare(layoutFaults(mirroredCard), []);
            compare(layoutFaults(mirroredDetail), []);
            verify(findChild(mirroredCard, "globe").mapToItem(mirroredCard, 0, 0).x < mirroredCard.width / 3, "the globe stands left");
        }

        function cleanup() {
            Frame.Texts.language = Frame.Texts.sourceLanguage;
            detail.active = false;
            Frame.Device.frozenNowMs = NaN;
        }

        // Shows `part` at a moment: a part looks at the clock when it comes into view.
        function showAt(part: Item, ms: double) {
            part.active = false;
            Frame.Device.frozenNowMs = ms;
            part.active = true;
        }

        function globeOf(part: var): var {
            if (part.markShown !== undefined)
                return part;
            for (const child of part.children) {
                const found = globeOf(child);
                if (found !== null)
                    return found;
            }
            return null;
        }

        // The sine of the height of the sun at the place of the frame, read off what the globe
        // shows: the mark as a point of the sphere, and the direction of the light.
        function sunHeightAtMark(globe: var): real {
            const radius = globe.diameter / 2;
            const x = (globe.mark.x - globe.width / 2) / radius;
            const y = (globe.height / 2 - globe.mark.y) / radius;
            const z = Math.sqrt(Math.max(0, 1 - x * x - y * y));
            const light = globe.lightDirection.normalized();
            return x * light.x + y * light.y + z * light.z;
        }

        function framesWithin(ms: int): int {
            wait(300);
            root.frames = 0;
            wait(ms);
            return root.frames;
        }

        function test_missing_or_wrong_data_fails_nothing() {
            for (const content of [null,
                {},
                [],
                {
                    "sun": 4,
                    "place": "x",
                    "events": 7
                }
            ]) {
                card.content = content;
                narrowCard.content = content;
                detail.content = content;
                verify(!globeOf(card).markShown);
                compare(texts(card), ["Erde jetzt"]);
                compare(texts(detail), ["Erde jetzt", "Berlin", words.noPlace, words.credit]);
            }
        }

        function test_card_says_day_and_names_the_sunset() {
            showAt(card, samples.moment);
            compare(texts(card), ["Erde jetzt", "Tag", "Untergang", "21:33"]);
        }

        function test_card_at_night_names_the_sunrise() {
            // 23:30 in Berlin.
            showAt(card, 1782336600000);
            compare(texts(card), ["Erde jetzt", "Nacht", "Aufgang", "04:44"]);
        }

        function test_card_in_twilight() {
            // 21:40 in Berlin, seven minutes after sunset.
            showAt(card, 1782330000000);
            compare(texts(card), ["Erde jetzt", "Dämmerung", "Aufgang", "04:44"]);
        }

        function test_card_without_a_place_says_what_lies_below_the_sun() {
            card.content = samples.withoutPlace;
            showAt(card, samples.moment);
            compare(texts(card), ["Erde jetzt", "Sonne über der Arabischen Halbinsel"]);
            verify(!globeOf(card).markShown);
            compare(textFaults(card), []);
        }

        function test_narrow_card_shows_globe_and_state() {
            showAt(narrowCard, samples.moment);
            verify(narrowCard.narrow);
            verify(!card.narrow);
            compare(texts(narrowCard), ["Tag", "Untergang 21:33"]);
            const globe = globeOf(narrowCard);
            verify(globe.width >= 90, "the globe is large enough to be seen: " + globe.width);
            const disc = globe.mapToItem(narrowCard, 0, 0, globe.width, globe.height);
            verify(disc.x >= 0 && disc.y >= 0 && disc.x + disc.width <= narrowCard.width && disc.y + disc.height <= narrowCard.height);
            compare(textFaults(narrowCard), []);
            narrowCard.content = samples.withoutPlace;
            compare(textFaults(narrowCard), []);
        }

        function test_layout_at_every_size_data(): var {
            return [
                {
                    "tag": "wide",
                    "size": [255, 170]
                },
                {
                    "tag": "narrow",
                    "size": [140, 170]
                },
                {
                    "tag": "low",
                    "size": [255, 120]
                },
                {
                    "tag": "alone",
                    "size": [272, 511]
                },
                {
                    "tag": "broad",
                    "size": [495, 220]
                }
            ];
        }

        function test_layout_at_every_size(sample: var) {
            card.width = sample.size[0];
            card.height = sample.size[1];
            for (const content of [samples.example, samples.withoutPlace]) {
                card.content = content;
                compare(layoutFaults(card), []);
                const globe = globeOf(card);
                verify(globe.width >= 60, "the globe keeps a size: " + globe.width);
                const disc = globe.mapToItem(card, 0, 0, globe.width, globe.height);
                verify(disc.x >= 0 && disc.y >= 0 && disc.x + disc.width <= card.width + 0.01 && disc.y + disc.height <= card.height + 0.01);
            }
        }

        function test_large_view_says_three_lines_and_names_the_source() {
            showAt(detail, samples.moment);
            compare(texts(detail), ["Erde jetzt", "Berlin", "Bei dir ist Tag", "Die Sonne steht gerade über der Arabischen Halbinsel", "Sonnenuntergang um 21:33 Uhr", words.credit]);
            compare(layoutFaults(detail), []);
            showAt(detail, 1782336600000);
            verify(texts(detail).includes("Bei dir ist Nacht"));
            verify(texts(detail).includes("Die Sonne steht gerade über dem Pazifik"));
            verify(texts(detail).includes("Sonnenaufgang um 04:44 Uhr"));
        }

        function test_large_view_without_a_place_asks_for_one() {
            detail.content = samples.withoutPlace;
            detail.context = {};
            showAt(detail, samples.moment);
            compare(texts(detail), ["Erde jetzt", words.noPlace, "Die Sonne steht gerade über der Arabischen Halbinsel", words.credit]);
            compare(layoutFaults(detail), []);
            detail.context = samples.berlinContext;
        }

        function test_place_of_the_frame_is_in_view_and_marked() {
            for (const part of [card, detail]) {
                showAt(part, samples.moment);
                const globe = globeOf(part);
                verify(globe.markShown);
                const mark = findChild(globe, "mark");
                verify(mark.visible);
                // Berlin lies in the middle from left to right and, the globe being tilted
                // less than its latitude, above the centre, well inside the disc.
                fuzzyCompare(mark.x + mark.width / 2, globe.width / 2, 0.01);
                const above = (globe.height / 2 - (mark.y + mark.height / 2)) / (globe.diameter / 2);
                fuzzyCompare(above, Math.sin((52.52 - 32) * Math.PI / 180), 0.001);
            }
        }

        function test_place_near_the_equator_faces_the_viewer() {
            detail.content = Object.assign({}, samples.example, {
                "place": {
                    "lat": -0.18,
                    "lon": -78.47
                }
            });
            const globe = detail.globe;
            fuzzyCompare(globe.centerLatitude, -0.18, 0.001);
            fuzzyCompare(globe.centerLongitude, -78.47, 0.001);
            fuzzyCompare(globe.mark.x, globe.width / 2, 0.01);
            fuzzyCompare(globe.mark.y, globe.height / 2, 0.01);
        }

        function test_lighting_at_the_place_follows_the_time_data(): var {
            return samples.sunHeights;
        }

        function test_lighting_at_the_place_follows_the_time(sample: var) {
            showAt(detail, sample.now);
            const sine = sunHeightAtMark(detail.globe);
            compare(sine > 0, sample.lit);
            fuzzyCompare(Math.asin(sine) * 180 / Math.PI, sample.height, 1.5);
            // The card shows the same sun.
            showAt(card, sample.now);
            fuzzyCompare(sunHeightAtMark(globeOf(card)), sine, 0.0001);
        }

        function test_standing_globe_draws_nothing_between_the_minutes() {
            showAt(card, samples.moment);
            showAt(detail, samples.moment);
            compare(framesWithin(1500), 0, "a standing view draws nothing");
            // The next minute: the border between day and night moves one step.
            const before = detail.globe.lightDirection.x;
            showAt(detail, samples.moment + samples.minuteMs);
            verify(detail.globe.lightDirection.x < before, "the sun went on to the west");
            wait(300);
            verify(root.frames >= 1 && root.frames <= 3, "one step drew " + root.frames + " frames");
            compare(framesWithin(1500), 0, "and then nothing again");
        }
    }
}
