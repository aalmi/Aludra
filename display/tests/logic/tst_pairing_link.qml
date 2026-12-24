import QtQuick
import Frame
import ".."

// Pairing by QR code: the page "Mit QR-Code
// koppeln" below "Gekoppelte Geräte" asks the service for a link and shows its code. The link
// ends when the page is left or its time is over. A phone that used it brings the list back,
// where the new device stands. Without an address there is no code but a sentence.
Harness {
    id: harness

    SettingsTestCase {
        name: "PairingLink"
        harness: harness

        readonly property string open: "/api/v2/pairing/link"
        readonly property string close: "/api/v2/pairing/link/close"
        // The token of the mock (display/tests/mock_pairing.py).
        readonly property string token: "Zr3kQ0vN8aXw".repeat(2)
        readonly property var onePaired: ({
                "pairing": {
                    "devices": [
                        {
                            "id": "a1b2c3d4",
                            "kind": "iphone",
                            "paired_at": 1782200000
                        }
                    ]
                }
            })

        // Opens the settings at "Gekoppelte Geräte" and goes on to the page of the code.
        function openCode(scenario: var) {
            openAt(scenario, "general");
            tap("pairedDevices");
            tryCompare(sheet.stack, "depth", 2);
            tap("pairWithCode");
            tryCompare(sheet.stack, "depth", 3);
        }

        function cleanup() {
            start({});
        }

        function test_the_list_of_devices_leads_to_the_code() {
            openAt({}, "general");
            tap("pairedDevices");
            tryCompare(sheet.stack, "depth", 2);
            compare(part("pairWithCode").title, "Mit QR-Code koppeln");
            verify(part("pairWithCode").chevron);
            compare(part("pairWithCode").titleColor, Style.colorAccent);
            tap("pairWithCode");
            tryCompare(sheet.stack, "depth", 3);
            compare(page.title, "Mit QR-Code koppeln");
            compare(posted(open), {});
        }

        function test_the_page_shows_the_code_of_the_service() {
            openCode({});
            tryVerify(() => page.shown);
            const code = placed("code");
            verify(code.valid, "the rows of the service are a QR code");
            compare(code.modules, 33, "an address and a token of 24 characters: version 4");
            verify(code.readable);
            // 33 modules and four light ones on each side, each a whole number of screen pixels.
            compare(code.modulePixels, Math.floor(Style.settingsCodeSide * Device.pixelScale / 41));
            verify(code.modulePixels >= 5, "large enough to scan from where one stands");
            verify(findChild(code, "surface").visible);
            verify(code.width <= part("codeArea").width, "the code stays inside the page");
            compare(part("hint").text, "Den Code mit der Kamera eines Handys scannen, das im selben WLAN ist. Das Handy öffnet die Seite von Aludra und ist ohne weitere Eingabe gekoppelt. Der Code gilt fünf Minuten und für ein Gerät.");
            compare(part("status").text, "");
            verify(!hasPart("again"));
            tryVerify(() => harness.serviceState.pairing.link === true, 20000);
        }

        function test_leaving_the_page_ends_the_link() {
            openCode({});
            tryVerify(() => page.shown);
            mouseClick(sheet.header.backButton);
            tryCompare(sheet.stack, "depth", 2);
            compare(posted(close), {
                "token": token
            });
            tryVerify(() => harness.serviceState.pairing.link === false, 20000);
        }

        function test_closing_the_settings_ends_the_link() {
            openCode({});
            tryVerify(() => page.shown);
            stage.settingsOpen = false;
            compare(posted(close), {
                "token": token
            });
        }

        function test_a_phone_that_used_the_link_brings_the_list_back() {
            openCode({});
            tryVerify(() => page.shown);
            // The display has taken over from the service that the link is open. Only then does the
            // state below read as a link that ended. The state arrives with the next sync, which
            // a busy machine delays by more than the 5 s of the default.
            tryVerify(() => harness.serviceState.pairing.link === true, 20000);
            // As the service after a phone has sent the token: no link, one device more.
            start({
                "state": onePaired
            });
            tryCompare(sheet.stack, "depth", 2, 20000);
            compare(page.title, "Gekoppelte Geräte");
            tryCompare(part("notice"), "text", "iPhone gekoppelt.", 20000);
            compare(part("device:a1b2c3d4/name").title, "iPhone");
            harness.fetchCalls();
            tryVerify(() => harness.lastCalls !== null);
            compare(harness.lastCalls.filter(call => call.path === close), [], "nothing is left to close");
        }

        function test_a_frame_without_an_address_shows_no_code() {
            openCode({
                "link": "no_address"
            });
            tryCompare(part("status"), "text", "Aludra ist in keinem WLAN. Der QR-Code lässt sich erst anzeigen, wenn es verbunden ist.");
            verify(!hasPart("codeArea"));
            verify(!hasPart("hint"));
            verify(!hasPart("again"));
            mouseClick(sheet.header.backButton);
            tryCompare(sheet.stack, "depth", 2);
            harness.fetchCalls();
            tryVerify(() => harness.lastCalls !== null);
            compare(harness.lastCalls.filter(call => call.path === close), [], "no link was opened");
        }

        function test_after_its_time_the_code_goes_and_a_new_one_can_be_asked_for() {
            openCode({
                "link": {
                    "remaining_ms": 400
                }
            });
            tryCompare(part("status"), "text", "Der QR-Code ist abgelaufen.");
            verify(!hasPart("codeArea"));
            verify(!hasPart("hint"));
            compare(posted(close), {
                "token": token
            });
            compare(part("again").title, "Neuen QR-Code anzeigen");
            compare(sheet.stack.depth, 3, "the page stays");
            const asked = calls().filter(call => call.path === open).length;
            tap("again");
            tryVerify(() => page.shown);
            compare(calls().filter(call => call.path === open).length, asked + 1);
            verify(hasPart("codeArea"));
            compare(part("status").text, "");
        }

        function test_a_service_that_refuses_is_told_and_can_be_asked_again() {
            openCode({
                "refuse": [open]
            });
            tryCompare(part("status"), "text", "Aludra ist gerade beschäftigt. Bitte gleich noch einmal versuchen.");
            verify(part("status").failed);
            verify(!hasPart("codeArea"));
            compare(part("again").title, "Neuen QR-Code anzeigen");
        }

        function test_a_device_paired_with_the_typed_code_is_told_on_the_list() {
            openAt({}, "general");
            tap("pairedDevices");
            tryCompare(sheet.stack, "depth", 2);
            compare(part("notice").text, "");
            start({
                "state": onePaired
            });
            tryCompare(part("notice"), "text", "iPhone gekoppelt.");
        }

        function test_devices_that_were_there_are_not_told_as_new() {
            openAt({
                "state": onePaired
            }, "general");
            tap("pairedDevices");
            tryCompare(sheet.stack, "depth", 2);
            compare(part("device:a1b2c3d4/name").title, "iPhone");
            compare(part("notice").text, "");
        }
    }
}
