import QtQuick
import FrameTest
import Frame as Frame
import ".."

// The clock: shows the time of the device, changes with it, and rests while it is not in view.
Item {
    id: root

    // Wednesday, 24 June 2026, 10:09:36 in Berlin.
    readonly property double moment: 1782288576000

    width: 560
    height: 400

    Card {
        id: card

        width: 272
        height: implicitHeight
        active: true
    }

    Detail {
        id: detail

        y: 150
        width: 300
        height: 250
    }

    Card {
        id: rowCard

        x: 300
        width: implicitWidth
        height: 220
        inRow: true
        active: true
    }

    // The frame in a language written from right to left: everything mirrored.
    Item {
        y: 260
        width: 560
        height: 140
        LayoutMirroring.enabled: true
        LayoutMirroring.childrenInherit: true

        Card {
            id: mirroredCard

            width: 272
            height: implicitHeight
            active: true
        }

        Card {
            id: mirroredRowCard

            x: 280
            width: implicitWidth
            height: 140
            inRow: true
            active: true
        }
    }

    PluginTestCase {
        name: "Clock"

        function init() {
            failOnWarning(/.?/);
            Frame.Device.frozenNowMs = root.moment;
            card.settings = {};
            card.active = false;
            card.active = true;
            rowCard.active = false;
            rowCard.active = true;
        }

        function cleanup() {
            Frame.Device.frozenNowMs = NaN;
            Frame.Texts.language = Frame.Texts.sourceLanguage;
        }

        function test_in_arabic_the_seconds_stay_right_of_the_time() {
            Frame.Texts.language = "ar";
            if (!Frame.Texts.rightToLeft)
                skip("the frame has no Arabic texts yet (display/qml/Frame/texts/ar.json)");
            for (const part of [mirroredCard, mirroredRowCard]) {
                part.active = false;
                part.active = true;
                const labels = shown(part);
                const seconds = labels[labels.length - 1];
                compare(seconds.item.text, "٣٦", "the seconds in the digits of the language");
                verify(seconds.rect.x >= labels[1].rect.x + labels[1].rect.width, "seconds right of the time");
                compare(layoutFaults(part), []);
            }
        }

        function test_shows_date_time_and_small_seconds() {
            compare(texts(card), ["Mittwoch, 24. Juni", "10:09", "36"]);
            verify(card.implicitHeight > 100);
        }

        // plugin.json names no setting: a value the service would never send changes nothing.
        function test_seconds_are_no_setting() {
            card.settings = {
                "seconds": false
            };
            compare(texts(card), ["Mittwoch, 24. Juni", "10:09", "36"]);
            card.settings = {};
        }

        function test_follows_the_time() {
            Frame.Device.frozenNowMs = NaN;
            card.active = false;
            card.active = true;
            const before = texts(card)[2];
            tryVerify(() => texts(card)[2] !== before, 2500);
        }

        function test_rests_while_not_in_view() {
            detail.active = false;
            Frame.Device.frozenNowMs = NaN;
            const shown = texts(detail).join(" ");
            wait(1300);
            compare(texts(detail).join(" "), shown);
        }

        function test_large_view_shows_the_same_time() {
            detail.active = true;
            compare(texts(detail), ["10:09", "36", "Mittwoch, 24. Juni"]);
            detail.active = false;
        }

        function shown(part: Item): var {
            return textBoxes(part);
        }

        function test_in_a_row_the_time_is_smaller_and_the_seconds_stand_inside() {
            const labels = shown(rowCard);
            compare(labels.map(label => label.item.text), ["Mittwoch, 24. Juni", "10:09", "36"]);
            compare(labels[1].item.font.pixelSize, 66);
            compare(shown(card)[1].item.font.pixelSize, 86);
            compare(textFaults(rowCard), []);
            fuzzyCompare(labels[2].rect.x + labels[2].rect.width, rowCard.implicitWidth, 0.01);
            compare(labels[1].rect.x, 0, "the time begins at the left edge");
        }

        function test_in_a_row_it_stands_at_half_height() {
            const labels = shown(rowCard);
            const top = labels[0].rect.y;
            const bottom = labels[1].rect.y + labels[1].rect.height;
            fuzzyCompare(top, rowCard.height - bottom, 0.01);
        }
    }
}
