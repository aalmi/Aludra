import QtQuick
import FrameTest
import Frame as Frame
import ".."

// Items of a source without pictures: the text card, the large view without picture and the
// code of a language that is not the one of the frame, mirrored in Arabic.
Item {
    id: root

    readonly property int fetchedS: 1782287976
    readonly property var german: ({
            "title": "Neue Fähre verbindet die beiden Ufer im Zehn-Minuten-Takt",
            "topline": "Verkehr",
            "text": "Ab dem Sommer fährt die Fähre auch am Abend. Die Stadt rechnet mit doppelt so vielen Fahrgästen.",
            "source": "Rundblick",
            "site": "rundblick.example",
            "fetched": root.fetchedS,
            "language": "de",
            "text_only": true,
            "image": null,
            "image_large": null,
            "image_url": null
        })
    readonly property var arabic: ({
            "title": "الصيف يبدأ بأيام مشمسة وليالٍ معتدلة",
            "topline": "طقس",
            "text": null,
            "source": "أخبار تجريبية",
            "fetched": root.fetchedS,
            "language": "ar",
            "text_only": true,
            "image": null
        })
    readonly property var example: ({
            "categories": {
                "headlines": [root.german, root.arabic]
            },
            "fetched": {
                "beispiel-headlines": root.fetchedS
            }
        })

    width: 900
    height: 600

    Frame.Session {
        id: shared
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
            session: shared
        }

        Card {
            id: tall

            y: 180
            width: 140
            height: 220
            content: root.example
            session: shared
        }

        Detail {
            id: detail

            x: 270
            width: 587
            height: 543
            content: root.example
            session: shared
        }
    }

    PluginTestCase {
        name: "NewsText"

        // The label below `part` with this text that is to be seen, null if there is none.
        function shown(part: Item, text: string): var {
            let found = null;
            const visit = item => {
                if (!item.visible)
                    return;
                if (item.text === text)
                    found = item;
                for (const child of item.children)
                    visit(child);
            };
            visit(part);
            return found;
        }

        function init() {
            Frame.Device.frozenNowMs = (root.fetchedS + 600) * 1000;
            for (const news of [card.news, tall.news, detail.news])
                news.renew();
            shared.set("position", 0);
            detail.controls = false;
        }

        function cleanup() {
            Frame.Device.frozenNowMs = NaN;
            Frame.Texts.language = Frame.Texts.sourceLanguage;
        }

        function test_items_say_whether_their_source_has_pictures() {
            compare(card.news.items[0].textOnly, true);
            compare(card.news.items[1].language, "ar");
            card.content = {
                "categories": {
                    "headlines": [Object.assign({}, root.german, {
                            "text_only": "yes",
                            "language": 7
                        })]
                },
                "fetched": {}
            };
            compare(card.news.items[0].textOnly, false, "only true counts");
            compare(card.news.items[0].language, "");
            card.content = root.example;
        }

        function test_the_headline_gets_four_lines_across_and_six_in_the_narrow_card() {
            tryVerify(() => shown(card, root.german.title) !== null);
            compare(shown(card, root.german.title).maximumLineCount, 4);
            tryVerify(() => shown(tall, root.german.title) !== null);
            compare(shown(tall, root.german.title).maximumLineCount, 6);
            verify(shown(card, "Rundblick") !== null, "the source without a credit");
            for (const part of [card, tall])
                compare(layoutFaults(part), [], part);
        }

        function test_only_a_language_other_than_the_frames_carries_its_code() {
            tryVerify(() => shown(card, root.german.title) !== null);
            verify(shown(card, "DE") === null, "German in a German frame");
            shared.set("position", 1);
            tryVerify(() => shown(card, "AR") !== null);
            const tag = shown(card, "AR").parent;
            verify(tag.mapToItem(card, tag.width, 0).x > card.width - 20, "at the end of the reading direction");
            compare(layoutFaults(card), []);
        }

        function test_in_an_arabic_frame_the_code_stands_left() {
            Frame.Texts.language = "ar";
            if (!Frame.Texts.rightToLeft)
                skip("the frame has no Arabic texts yet");
            tryVerify(() => shown(card, "DE") !== null);
            const tag = shown(card, "DE").parent;
            verify(tag.mapToItem(card, 0, 0).x < 20, "where reading ends in Arabic");
            verify(shown(card, "AR") === null);
            compare(layoutFaults(card), []);
        }

        function test_the_large_view_has_room_for_more_text_and_hides_the_code_behind_its_buttons() {
            shared.set("position", 1);
            tryVerify(() => shown(detail, "AR") !== null);
            detail.controls = true;
            verify(shown(detail, "AR") === null, "the buttons of the frame stand there");
            detail.controls = false;
            shared.set("position", 0);
            tryVerify(() => shown(detail, root.german.text) !== null);
            compare(shown(detail, root.german.text).maximumLineCount, 8);
            compare(layoutFaults(detail), []);
        }

        // Some terms ask for a sentence with the news (a licence and whose they are): it stands
        // whole above the footer, also where it is long.
        function test_the_attribution_the_terms_ask_for_stands_whole() {
            const sentence = "Fonte: Beispielamt per la protezione dei cittadini, Presidenza del Consiglio dei Ministri, CC BY 4.0";
            detail.content = {
                "categories": {
                    "headlines": [Object.assign({}, root.german, {
                            "attribution": sentence
                        })]
                },
                "fetched": {}
            };
            tryVerify(() => shown(detail, sentence) !== null);
            const label = shown(detail, sentence);
            verify(!label.truncated);
            for (const controls of [false, true]) {
                detail.controls = controls;
                compare(layoutFaults(detail), [], "with the buttons " + controls);
            }
            detail.controls = false;
            detail.content = root.example;
            verify(shown(detail, sentence) === null);
        }

        // The sign of a chosen category stands at the beginning of the line, the code of the
        // language at its end: in the narrow card they must not run into each other.
        function test_a_long_category_sign_and_the_language_code_share_the_narrow_card() {
            const business = {
                "categories": {
                    "business": [root.arabic]
                },
                "offered": ["business"],
                "fetched": {}
            };
            for (const language of ["de", "en", "es", "it", "fr"]) {
                Frame.Texts.language = language;
                for (const part of [card, tall]) {
                    part.content = business;
                    part.settings = {
                        "category": "business"
                    };
                    part.news.renew();
                    tryVerify(() => shown(part, "AR") !== null, 3000, language);
                    verify(shown(part, part.words.category("business")) !== null, language);
                    compare(layoutFaults(part), [], language + " " + part.width);
                }
            }
            for (const part of [card, tall]) {
                part.content = root.example;
                part.settings = {};
            }
        }
    }
}
