import QtQuick
import FrameTest
import Frame as Frame
import ".."

// The news in the language of the frame: the words follow it, numbers take its digits, and in
// Arabic card and large view mirror as the frame mirrors them and still keep the rules.
Item {
    id: root

    readonly property int fetchedS: 1782287976
    readonly property var item: ({
            "title": "Stadtbibliothek öffnet künftig auch am Sonntag",
            "topline": "Kultur",
            "text": "Nach einem Probejahr bleibt der Lesesaal geöffnet.",
            "source": "Beispielnachrichten",
            "fetched": root.fetchedS,
            "site": "nachrichten.example",
            "credit": "Beispielbild",
            "breaking": true,
            "language": "de",
            "image": null,
            "image_large": null
        })
    readonly property var example: ({
            "categories": {
                "headlines": [root.item, root.item],
                "tech": [root.item]
            },
            "fetched": {
                "beispiel-headlines": root.fetchedS,
                "beispiel-tech": root.fetchedS
            }
        })

    width: 900
    height: 560

    NewsWords {
        id: words
    }

    // The same words from a folder of the test: German and a few Spanish ones.
    NewsWords {
        id: sampleWords

        folder: Qt.resolvedUrl("words-sample")
    }

    Item {
        anchors.fill: parent
        LayoutMirroring.enabled: Frame.Texts.rightToLeft
        LayoutMirroring.childrenInherit: true

        Card {
            id: card

            width: 255
            height: 170
            content: root.example
            settings: ({
                    "category": "tech"
                })
            session: Frame.Session {}
        }

        Detail {
            id: detail

            x: 270
            width: 587
            height: 543
            content: root.example
            session: Frame.Session {}
            controls: true
        }
    }

    PluginTestCase {
        name: "NewsLanguage"

        function init() {
            Frame.Device.frozenNowMs = (root.fetchedS + 600) * 1000;
            for (const news of [card.news, detail.news])
                news.renew();
        }

        function cleanup() {
            Frame.Device.frozenNowMs = NaN;
            Frame.Texts.language = Frame.Texts.sourceLanguage;
        }

        function test_words_follow_the_language_of_the_frame() {
            const shown = model => sampleWords.footerLine(model, 0, 2, "headlines");
            const item = {
                "source": "Beispielnachrichten",
                "site": "",
                "credit": ""
            };
            compare([sampleWords.next, shown(item)], ["Nächste Meldung", "Meldung 1 von 2, Schlagzeilen, Beispielnachrichten"]);
            Frame.Texts.language = "es";
            compare([sampleWords.next, shown(item)], ["Siguiente noticia", "Noticia 1 de 2, Titulares, Beispielnachrichten"]);
            compare(sampleWords.breaking, "Eilmeldung", "a text the language lacks stays German");
        }

        function test_numbers_take_the_digits_of_the_language() {
            Frame.Texts.language = "ar";
            if (Frame.Texts.meta.numbering !== "arab")
                skip("the frame has no Arabic texts yet (display/qml/Frame/texts/ar.json)");
            verify(words.footerLine({
                "source": "",
                "credit": ""
            }, 0, 3, "headlines").includes("٣"));
        }

        function test_parts_keep_the_rules_from_right_to_left() {
            Frame.Texts.language = "ar";
            if (!Frame.Texts.rightToLeft)
                skip("the frame has no Arabic texts yet (display/qml/Frame/texts/ar.json)");
            for (const part of [card, detail])
                compare(layoutFaults(part), [], part);
        }
    }
}
