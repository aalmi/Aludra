import QtQuick
import FrameTest
import Frame as Frame
import ".."

// The display part of the guests plugin: the mapping of `data`, what the card shows, and what
// the large view says, the password hidden and shown among it.
Item {
    id: root

    width: 900
    height: 660

    GuestsSamples {
        id: samples
    }

    GuestsWords {
        id: words
    }

    // The same words from a folder of the test: German and a few Spanish ones.
    GuestsWords {
        id: sampleWords

        folder: Qt.resolvedUrl("words-sample")
    }

    // The large view in a language written from right to left: the whole of it mirrored.
    Item {
        x: 300
        y: 560
        width: 587
        height: 300
        LayoutMirroring.enabled: true
        LayoutMirroring.childrenInherit: true

        Detail {
            id: mirroredDetail

            anchors.fill: parent
        }

        Card {
            id: mirroredCard

            x: -290
            width: 259
            height: 170
        }
    }

    GuestsModel {
        id: model
    }

    Card {
        id: card

        width: 259
        height: 170
    }

    Detail {
        id: detail

        x: 300
        width: 587
        height: 543
        active: true
    }

    PluginTestCase {
        name: "Guests"

        function init() {
            failOnWarning(/.?/);
            Frame.Device.pixelScale = 1;
            card.width = 259;
            card.height = 170;
            card.content = samples.network({});
            card.settings = samples.chosen({});
            detail.width = 587;
            detail.height = 543;
            detail.content = samples.network({});
            detail.settings = samples.chosen({});
            model.content = samples.network({});
            model.settings = samples.chosen({});
        }

        function cleanup() {
            Frame.Device.pixelScale = 1;
            Frame.Texts.language = Frame.Texts.sourceLanguage;
        }

        function test_words_follow_the_language_of_the_frame() {
            compare([sampleWords.title, sampleWords.network("Gast", false)], ["Gäste-WLAN", "Gast · ohne Passwort"]);
            Frame.Texts.language = "es";
            compare([sampleWords.title, sampleWords.network("Gast", false)], ["Wi-Fi de invitados", "Gast · sin contraseña"]);
            compare(sampleWords.password, "Passwort", "a text the language lacks stays German");
            Frame.Texts.language = "it";
            compare(sampleWords.title, "Gäste-WLAN", "a language without a file is shown in English, else German");
        }

        function test_mirrored_view_sets_the_code_at_the_right_and_the_words_left_of_it() {
            Frame.Texts.language = "ar";
            mirroredCard.content = samples.network({});
            mirroredCard.settings = samples.chosen({});
            const sign = findChild(mirroredCard, "sign");
            verify(sign.mapToItem(mirroredCard, 0, 0).x > mirroredCard.width / 2, "the sign stands right");
            compare(layoutFaults(mirroredCard), []);
            mirroredDetail.content = samples.network({});
            mirroredDetail.settings = samples.chosen({});
            const code = findChild(mirroredDetail, "code");
            const right = code.mapToItem(mirroredDetail, code.width, 0).x - (code.width - code.side) / 2;
            // Mirrored, the padding of the left side stands right.
            verify(Math.abs(right - (mirroredDetail.width - Frame.Style.largeViewPaddingLeft)) <= 1, right);
            compare(layoutFaults(mirroredDetail), []);
        }

        function test_model_maps_name_security_and_greeting() {
            compare([model.name, model.secured, model.password, model.tricky, model.greeting], ["Gaeste-Beispiel", true, "", false, ""]);
            compare(model.rows.length, 33);
            model.content = samples.network({
                "security": "nopass"
            });
            verify(!model.secured);
            model.settings = samples.chosen({
                "greeting": "  Willkommen  "
            });
            compare(model.greeting, "Willkommen");
        }

        function test_model_shows_the_password_only_when_setting_and_data_agree() {
            model.content = samples.network({
                "password": samples.secret
            });
            compare(model.password, "", "the switch is off: hidden at once, whatever data holds");
            model.settings = samples.chosen({
                "show_password": true
            });
            compare(model.password, samples.secret);
            model.content = samples.network({});
            compare(model.password, "", "data without it: nothing to show");
            model.content = samples.network({
                "password": 12345678
            });
            compare(model.password, "");
        }

        function test_model_survives_data_of_any_shape() {
            for (const content of [null, undefined, "text", 7, [],
                {},
                {
                    "wifi": "none",
                    "qr": 5,
                    "tricky": "yes"
                },
                {
                    "wifi": {
                        "ssid": 5
                    },
                    "qr": {
                        "rows": "0101"
                    }
                }
            ]) {
                model.content = content;
                compare([model.name, model.password, model.tricky], ["", "", false]);
                compare(model.rows, []);
            }
            for (const settings of [null, undefined, "text",
                {
                    "greeting": 5,
                    "show_password": "yes"
                }
            ]) {
                model.settings = settings;
                compare([model.greeting, model.password], ["", ""]);
            }
        }

        function test_card_shows_sign_title_name_and_hint_and_never_the_password() {
            compare(texts(card), ["Gäste-WLAN", "Gaeste-Beispiel", "Für den Code antippen"]);
            card.content = samples.network({
                "password": samples.secret
            });
            card.settings = samples.chosen({
                "show_password": true,
                "greeting": "Willkommen"
            });
            compare(texts(card), ["Gäste-WLAN", "Gaeste-Beispiel", "Für den Code antippen"]);
            compare(findChild(card, "code"), null, "the code stands in the large view only");
        }

        function test_narrow_card_leaves_the_sign_out_and_a_low_one_the_hint() {
            verify(!card.narrow);
            verify(findChild(card, "sign").visible);
            card.width = 132;
            card.height = 220;
            verify(card.narrow);
            verify(!findChild(card, "sign").visible);
            compare(texts(card), ["Gäste-WLAN", "Gaeste-Beispiel", "Für den Code antippen"]);
            card.width = 259;
            card.height = 120;
            compare(texts(card), ["Gäste-WLAN", "Gaeste-Beispiel"]);
        }

        function test_card_without_data_shows_nothing_and_does_not_fail() {
            card.content = null;
            compare(texts(card), []);
            detail.content = null;
            compare(texts(detail), []);
            verify(!findChild(detail, "code").visible);
        }

        function test_large_view_shows_title_name_and_what_to_do() {
            compare(texts(detail), ["Gäste-WLAN", "Gaeste-Beispiel", "Kamera des Telefons auf den Code richten."]);
            detail.settings = samples.chosen({
                "greeting": "Schön, dass ihr da seid!"
            });
            compare(texts(detail), ["Gäste-WLAN", "Gaeste-Beispiel", "Schön, dass ihr da seid!", "Kamera des Telefons auf den Code richten."]);
            detail.content = samples.network({
                "security": "nopass"
            });
            compare(texts(detail)[1], "Gaeste-Beispiel · ohne Passwort");
        }

        function test_large_view_keeps_the_password_hidden_until_the_user_wants_it() {
            detail.content = samples.network({
                "password": samples.secret
            });
            verify(!texts(detail).includes(samples.secret));
            verify(!findChild(detail, "password").visible);
            detail.settings = samples.chosen({
                "show_password": true
            });
            compare(texts(detail).slice(-2), ["Passwort", samples.secret]);
            detail.settings = samples.chosen({});
            verify(!texts(detail).includes(samples.secret), "switched off: gone at once");
            verify(!texts(detail).includes("Passwort"));
        }

        function test_large_view_says_when_phones_may_not_take_the_code() {
            verify(!texts(detail).includes(words.tricky));
            detail.content = Object.assign(samples.network({}), {
                "tricky": true
            });
            compare(texts(detail).slice(-1), [words.tricky]);
        }
    }
}
