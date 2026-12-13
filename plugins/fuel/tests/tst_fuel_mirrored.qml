import QtQuick
import FrameTest
import Frame as Frame
import ".."

// The card and the large view of the fuel prices in Arabic: mirrored as the frame mirrors them
// (LayoutMirroring from the root), with the chart left to right, and still within the rules.
Item {
    id: root

    width: 900
    height: 640

    FuelExample {
        id: sample
    }

    Item {
        anchors.fill: parent
        LayoutMirroring.enabled: Frame.Texts.rightToLeft
        LayoutMirroring.childrenInherit: true

        Card {
            id: card

            width: 255
            height: 170
            content: sample.example
            settings: sample.chosen({
                "favourite": {
                    "value": sample.id(2),
                    "label": "x"
                }
            })
            context: sample.berlin
        }

        Card {
            id: narrowCard

            y: 180
            width: 140
            height: 220
            content: sample.example
            settings: sample.chosen({})
            context: sample.berlin
        }

        Detail {
            id: detail

            x: 300
            width: 587
            height: 543
            content: sample.example
            settings: sample.chosen({})
            context: sample.berlin
            active: true
        }
    }

    PluginTestCase {
        name: "FuelMirrored"

        function init() {
            Frame.Device.frozenNowMs = sample.moment;
            Frame.Texts.language = "ar";
            if (!Frame.Texts.rightToLeft)
                skip("the frame has no Arabic texts yet (display/qml/Frame/texts/ar.json)");
            for (const fuel of [card.fuel, narrowCard.fuel, detail.fuel])
                fuel.renew();
            detail.controls = true;
        }

        function cleanup() {
            Frame.Device.frozenNowMs = NaN;
            Frame.Texts.language = Frame.Texts.sourceLanguage;
            detail.controls = false;
        }

        function test_parts_keep_the_rules_from_right_to_left() {
            for (const part of [card, narrowCard, detail])
                compare(layoutFaults(part), [], part);
            verify(detail.turnPage(1));
            compare(layoutFaults(detail), [], "the page of tiles");
            detail.turnPage(-1);
        }

        function test_the_price_stands_where_reading_begins_and_time_runs_left_to_right() {
            const price = findChild(card, "cardPrice");
            verify(price.mapToItem(card, 0, 0).x > card.width / 2, "the price on top at the right");
            const axes = findChild(detail, "axes");
            const now = findChild(detail, "pin");
            verify(now.mapToItem(axes, 0, 0).x > axes.width / 2, "now at the right end of the chart");
        }
    }
}
