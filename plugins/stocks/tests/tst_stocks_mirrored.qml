import QtQuick
import FrameTest
import Frame as Frame
import ".."

// The stocks in Arabic: card and large view mirror as the frame mirrors them (LayoutMirroring
// from the root) and still keep the rules. The numbers take the digits of the language.
Item {
    id: root

    readonly property int fetchedS: 1782288000
    readonly property var example: ({
            "quotes": ["NRDL", "HAFN", "ALPQ"].map((symbol, position) => ({
                        "symbol": symbol,
                        "name": "Beispiel " + symbol,
                        "price_usd": 100 + position,
                        "change_usd": 1,
                        "change_percent": position % 2 === 0 ? 3.07 : -0.83,
                        "high_usd": 110,
                        "low_usd": 95,
                        "previous_close_usd": 99
                    })),
            "usd_to_eur": 0.5,
            "fetched": {
                "quotes": root.fetchedS,
                "rate": root.fetchedS
            },
            "error": null
        })

    width: 900
    height: 560

    Item {
        anchors.fill: parent
        LayoutMirroring.enabled: Frame.Texts.rightToLeft
        LayoutMirroring.childrenInherit: true

        Card {
            id: card

            width: 255
            height: 170
            content: root.example
        }

        Card {
            id: narrowCard

            y: 180
            width: 145
            height: 220
            content: root.example
        }

        Detail {
            id: detail

            x: 270
            width: 587
            height: 543
            content: root.example
        }
    }

    PluginTestCase {
        name: "StocksMirrored"

        function init() {
            Frame.Device.frozenNowMs = (root.fetchedS + 600) * 1000;
            for (const stocks of [card.stocks, narrowCard.stocks, detail.stocks])
                stocks.renew();
            Frame.Texts.language = "ar";
            if (!Frame.Texts.rightToLeft)
                skip("the frame has no Arabic texts yet (display/qml/Frame/texts/ar.json)");
        }

        function cleanup() {
            Frame.Device.frozenNowMs = NaN;
            Frame.Texts.language = Frame.Texts.sourceLanguage;
        }

        function test_parts_keep_the_rules_from_right_to_left() {
            for (const part of [card, narrowCard, detail])
                compare(layoutFaults(part), [], part);
        }

        function test_the_symbol_stands_right_and_the_price_left() {
            const boxes = textBoxes(card);
            const symbol = boxes.find(box => box.item.text === "NRDL");
            const price = boxes.find(box => box.item.text.includes("٥٠"));
            verify(symbol !== undefined && price !== undefined, JSON.stringify(boxes.map(box => box.item.text)));
            verify(symbol.rect.x > price.rect.x, "read from the right");
        }
    }
}
