import QtQuick
import Frame
import FrameTest
import ".."

// Card and large view of the rain radar mirrored, as the frame shows them for a language written
// from right to left: the layout rules hold, and the bars keep time running from left to right.
Item {
    id: root

    width: 900
    height: 660

    RainSamples {
        id: samples
    }

    Item {
        anchors.fill: parent
        LayoutMirroring.enabled: true
        LayoutMirroring.childrenInherit: true

        Card {
            id: card

            width: 259
            height: 170
            content: samples.shower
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
                        "name": "Berlin"
                    }
                })
        }
    }

    PluginTestCase {
        name: "RainMirrored"

        function init() {
            Device.frozenNowMs = samples.fetchedMs;
            for (const part of [card, detail]) {
                part.active = false;
                part.active = true;
            }
        }

        function cleanup() {
            Texts.language = Texts.sourceLanguage;
            Device.frozenNowMs = NaN;
        }

        function test_mirrored_parts_keep_their_rules() {
            compare(layoutFaults(card), []);
            compare(layoutFaults(detail), []);
            Texts.language = "ar";
            compare(layoutFaults(card), [], "also with the words and digits of Arabic");
            compare(layoutFaults(detail), []);
        }

        function test_time_runs_from_left_to_right() {
            const times = textBoxes(card).filter(box => /^\d\d:\d\d$/.test(box.item.text));
            compare(times.map(box => box.item.text), ["10:05", "11:05"]);
            verify(times[0].rect.x < times[1].rect.x, "the begin of the hour stands left");
        }
    }
}
