import QtQuick
import FrameTest
import Frame as Frame
import ".."

// Sun and moon: mapping of `data`, names of the phases, the place of the sun on its arc, and
// that the moon turns only while it is in view, in steps. Runs on the software renderer, where the
// sphere does not draw. The test of the turn pretends it does and counts the steps (the frames
// they cost are counted in display/tests/gpu/tst_shaders.qml).
Item {
    id: root

    // Wednesday, 24 June 2026, 10:09:36 in Berlin.
    readonly property double moment: 1782288576000
    readonly property var example: ({
            "place": {
                "lat": 52.52,
                "lon": 13.405
            },
            "sun": {
                "rise": 1782269040,
                "set": 1782329580
            },
            "moon": {
                "phase_deg": 118.4,
                "illuminated_percent": 74,
                "rise": 1782308520,
                "set": null,
                "next_full": 1782777420,
                "next_new": 1784022180
            }
        })
    // Longyearbyen in December: the sun does not rise, the moon does.
    readonly property var polarNight: ({
            "place": {
                "lat": 78.2,
                "lon": 15.6
            },
            "sun": null,
            "polar": "night",
            "moon": {
                "phase_deg": 200,
                "illuminated_percent": 97,
                "rise": 1782308520,
                "set": 1782269040
            }
        })
    readonly property var withoutPlace: ({
            "place": null,
            "sun": null,
            "moon": {
                "phase_deg": 200,
                "illuminated_percent": 97
            }
        })

    width: 900
    height: 500

    SkyWords {
        id: words
    }

    // The same words from a folder of the test: German and a few Spanish ones.
    SkyWords {
        id: sampleWords

        folder: Qt.resolvedUrl("words-sample")
    }

    SkyModel {
        id: model

        content: root.example
        now: root.moment
    }

    Card {
        id: card

        width: 255
        height: 170
        content: root.example
    }

    Detail {
        id: detail

        x: 270
        width: 600
        height: 500
        content: root.example
    }

    Card {
        id: narrowCard

        y: 200
        width: 145
        height: 220
        content: root.example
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
            content: root.example
        }

        Detail {
            id: mirroredDetail

            x: 270
            width: 600
            height: 500
            content: root.example
        }
    }

    PluginTestCase {
        name: "Sky"

        function init() {
            failOnWarning(/.?/);
            Frame.Device.frozenNowMs = root.moment;
            card.content = root.example;
            detail.content = root.example;
        }

        function test_parts_mirror_for_a_language_written_from_right_to_left() {
            Frame.Texts.language = "ar";
            settle();
            compare(layoutFaults(mirroredCard), []);
            compare(layoutFaults(mirroredDetail), []);
            verify(findChild(mirroredCard, "moonSphere").mapToItem(mirroredCard, 0, 0).x < mirroredCard.width / 3, "the moonSphere stands left");
        }

        function cleanup() {
            Frame.Texts.language = Frame.Texts.sourceLanguage;
            Frame.Device.frozenNowMs = NaN;
            Frame.Device.shadersAvailable = false;
            card.active = false;
            detail.active = false;
        }

        // Steps the moon of `part` turns in `ms`.
        function stepsWhile(part: Item, ms: int): int {
            const sphere = sphereOf(part);
            let steps = 0;
            const count = () => steps += 1;
            sphere.centerLongitudeChanged.connect(count);
            wait(ms);
            sphere.centerLongitudeChanged.disconnect(count);
            return steps;
        }

        function test_names_of_the_phases() {
            compare(words.phase(0), "Neumond");
            compare(words.phase(45), "Zunehmende Sichel");
            compare(words.phase(90), "Erstes Viertel");
            compare(words.phase(118.4), "Zunehmender Mond");
            compare(words.phase(180), "Vollmond");
            compare(words.phase(220), "Abnehmender Mond");
            compare(words.phase(270), "Letztes Viertel");
            compare(words.phase(300), "Abnehmende Sichel");
            compare(words.phase(359), "Neumond");
            compare(words.phase(478.4), "Zunehmender Mond");
        }

        function test_words_follow_the_language_of_the_frame() {
            compare([sampleWords.sunrise, sampleWords.phase(180), sampleWords.duration(60540000)], ["Aufgang", "Vollmond", "16 Std. 49 Min."]);
            Frame.Texts.language = "es";
            compare([sampleWords.sunrise, sampleWords.phase(180), sampleWords.duration(60540000)], ["Salida", "Luna llena", "16 h 49 min"]);
            compare(sampleWords.phase(0), "Neumond", "a text the language lacks stays German");
        }

        function test_numbers_take_the_digits_of_the_language() {
            Frame.Texts.language = "ar";
            if (Frame.Texts.meta.numbering !== "arab")
                skip("the frame has no Arabic texts yet (display/qml/Frame/texts/ar.json)");
            verify(words.duration(60540000).includes("١٦"));
            verify(words.moonLines(model.moon, true)[0].includes("٧٤"));
        }

        function test_forms() {
            compare(words.duration(60540000), "16 Std. 49 Min.");
            compare(words.percent(0.74), "74 %");
            compare(words.time(NaN), "–");
        }

        function test_mapping_and_place_of_the_sun() {
            verify(model.sunKnown);
            compare(model.sunrise, 1782269040000);
            verify(model.sunUp);
            fuzzyCompare(model.sunProgress, 0.322, 0.002);
            verify(isNaN(model.moon.set));
            compare(model.moon.rise, 1782308520000);
        }

        function test_card_shows_the_four_times() {
            compare(texts(card), ["Aufgang", "04:44", "Untergang", "21:33", "Mond auf", "15:42", "Mond unter", "–", "Zunehmender Mond", "74 %"]);
        }

        function test_large_view_names_a_missing_moonset() {
            const shown = texts(detail);
            verify(shown.includes("16 Std. 49 Min."));
            verify(shown.includes("Aufgang 15:42 Uhr"));
            verify(shown.includes("Untergang heute keiner"));
            verify(shown.includes("Vollmond am 30. Juni"));
            verify(shown.includes("Neumond am 14. Juli"));
        }

        function test_without_a_place_the_moon_stays_and_a_sentence_explains() {
            card.content = root.withoutPlace;
            detail.content = root.withoutPlace;
            const shown = texts(card);
            verify(shown.includes(words.noPlace));
            verify(shown.includes("Abnehmender Mond"));
            verify(!shown.includes("Aufgang"));
            verify(texts(detail).includes("97 % beleuchtet"));
            verify(!texts(detail).includes("Tageslänge"));
        }

        // A place is set, but the sun does not rise or set today: no request to choose a place.
        function test_polar_day_and_night_say_so_and_keep_the_moon_times() {
            card.content = root.polarNight;
            detail.content = root.polarNight;
            verify(texts(card).includes("Die Sonne geht heute nicht auf."));
            verify(!texts(card).includes(words.noPlace));
            const large = texts(detail);
            verify(large.includes("Die Sonne geht heute nicht auf."));
            verify(large.includes("Aufgang 15:42 Uhr"), "the moon rises all the same: " + large);
            compare(textFaults(card), []);
            compare(textFaults(detail), []);
            const polarDay = Object.assign({}, root.polarNight, {
                "polar": "day"
            });
            card.content = polarDay;
            verify(texts(card).includes("Die Sonne geht heute nicht unter."));
            compare(words.withoutSunTimes(true, ""), "Die Sonne geht heute weder auf noch unter.", "data without the word");
            compare(words.withoutSunTimes(false, "day"), words.noPlace);
            card.content = root.example;
            detail.content = root.example;
        }

        // Seen from the south, the moon stands on its head: lit on the left while it waxes.
        function test_moon_is_turned_south_of_the_equator() {
            const moon = findChild(card, "moonSphere");
            compare(moon.rotation, 0);
            const southern = JSON.parse(JSON.stringify(root.example));
            southern.place = {
                "lat": -33.9,
                "lon": 18.4
            };
            card.content = southern;
            compare(moon.rotation, 180);
            card.content = root.example;
        }

        function test_missing_or_wrong_data_fails_nothing() {
            for (const content of [null,
                {},
                [],
                {
                    "sun": 4,
                    "moon": "x"
                }
            ]) {
                card.content = content;
                detail.content = content;
            }
        }

        function moonOf(part: var): var {
            if (part.phaseDegrees !== undefined)
                return part;
            for (const child of part.children) {
                const found = moonOf(child);
                if (found !== null)
                    return found;
            }
            return null;
        }

        function sphereOf(part: var): var {
            if (part.centerLongitude !== undefined)
                return part;
            for (const child of part.children) {
                const found = sphereOf(child);
                if (found !== null)
                    return found;
            }
            return null;
        }

        // About 10 steps a second in the card, 30 in the large view, not one per frame of the
        // display. None while out of view.
        function test_moon_turns_in_steps_only_while_in_view() {
            const watchMs = 2000;
            const isAbout = (steps, stepMs) => steps >= watchMs / stepMs * 0.6 && steps <= watchMs / stepMs * 1.3;
            Frame.Device.shadersAvailable = true;
            tryVerify(() => moonOf(card).sphereReady && moonOf(detail).sphereReady);
            compare(stepsWhile(card, watchMs), 0, "out of view the moon rests");
            card.active = true;
            const inCard = stepsWhile(card, watchMs);
            verify(isAbout(inCard, card.look.moonStepCardMs), "steps in the card: " + inCard);
            card.active = false;
            detail.active = true;
            const inLargeView = stepsWhile(detail, watchMs);
            verify(isAbout(inLargeView, card.look.moonStepLargeMs), "steps in the large view: " + inLargeView);
            detail.active = false;
            compare(stepsWhile(detail, watchMs), 0);
        }

        function test_narrow_card_shows_the_moon_and_the_times_of_the_sun() {
            narrowCard.content = root.example;
            verify(narrowCard.narrow);
            verify(!card.narrow);
            compare(texts(narrowCard), ["Sonne", "04:44 – 21:33", "Zunehmender Mond", "74 %"]);
            const moon = moonOf(narrowCard);
            verify(moon.visible);
            verify(moon.width >= 70, "the moon is large enough to be seen: " + moon.width);
            const disc = moon.mapToItem(narrowCard, 0, 0, moon.width, moon.height);
            verify(disc.x >= 0 && disc.y >= 0 && disc.x + disc.width <= narrowCard.width && disc.y + disc.height <= narrowCard.height);
            compare(textFaults(narrowCard), []);
        }

        function test_narrow_card_without_a_place_keeps_the_moon_above_the_sentence() {
            narrowCard.content = root.withoutPlace;
            compare(texts(narrowCard), [words.noPlace]);
            verify(moonOf(narrowCard).width >= 40, "the moon stays: " + moonOf(narrowCard).width);
            compare(textFaults(narrowCard), []);
            narrowCard.content = root.example;
        }

        function test_times_of_the_sun_in_one_line() {
            compare(words.fromTo(1782269040000, 1782329580000), "04:44 – 21:33");
        }
    }
}
