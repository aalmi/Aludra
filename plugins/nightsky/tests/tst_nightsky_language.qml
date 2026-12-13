import QtQuick
import Frame
import FrameTest
import ".."

// The plugin in other languages: its words follow the language of the frame, numbers take the
// digits of the language, and card and large view mirror without faults for a language written
// from right to left while the compass keeps its own directions.
Item {
    id: root

    NightskySamples {
        id: samples
    }

    NightskyWords {
        id: words
    }

    // The same words from a folder of the test: German and a few Spanish ones.
    NightskyWords {
        id: sampleWords

        folder: Qt.resolvedUrl("words-sample")
    }

    NightskyModel {
        id: model

        content: samples.shower
    }

    width: 900
    height: 640
    // Mirrored as the frame mirrors everything for a language written from right to left.
    LayoutMirroring.enabled: Texts.rightToLeft
    LayoutMirroring.childrenInherit: true

    Card {
        id: card

        width: 259
        height: 170
        content: samples.both
    }

    Detail {
        id: detail

        x: 415
        width: 485
        height: 640
        content: samples.both
        context: ({
                "place": {
                    "name": "Berlin",
                    "lat": 52.52,
                    "lon": 13.405
                }
            })
    }

    PluginTestCase {
        name: "NightskyLanguage"

        function init() {
            Device.frozenNowMs = samples.noon * 1000;
            model.clockMs = samples.noon * 1000;
            for (const part of [card, detail]) {
                part.active = false;
                part.active = true;
            }
        }

        function cleanup() {
            Texts.language = Texts.sourceLanguage;
        }

        function cleanupTestCase() {
            Device.frozenNowMs = NaN;
        }

        function test_words_follow_the_language_of_the_frame() {
            const meteors = model.events[0];
            compare([sampleWords.name(meteors), sampleWords.shortSentence(meteors, false)], ["Perseiden", "ab 23 Uhr · NO"]);
            Texts.language = "es";
            compare([sampleWords.name(meteors), sampleWords.shortSentence(meteors, false)], ["Perseidas", "desde 23:00 · NO"]);
            compare(sampleWords.shower("geminids"), "Geminiden", "a text the language lacks stays German");
        }

        function test_numbers_take_the_digits_of_the_language() {
            Texts.language = "ar";
            if (Texts.meta.numbering !== "arab")
                skip("the frame has no Arabic texts yet (display/qml/Frame/texts/ar.json)");
            verify(words.cloudCover(19.6).includes("٢٠"));
            verify(/^[^0-9]*[٠-٩]/.test(words.hourOf(samples.meteorsFrom * 1000)), "the hour in Arabic digits");
        }

        function test_parts_mirror_for_a_language_written_from_right_to_left() {
            Texts.language = "ar";
            if (!Texts.rightToLeft)
                skip("the frame has no Arabic texts yet (display/qml/Frame/texts/ar.json)");
            settle();
            compare(layoutFaults(card), []);
            compare(layoutFaults(detail), []);
            const compass = findChild(detail, "compass");
            verify(compass.mapToItem(detail, 0, 0).x < detail.width / 2, "the compass stands left");
        }
    }
}
