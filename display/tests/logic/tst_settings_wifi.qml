import QtQuick
import ".."

// The section WLAN: the network of the frame, the search, connecting with and without a
// password, a connection that does not come up, and forgetting after a question.
Harness {
    id: harness

    SettingsTestCase {
        name: "SettingsWifi"
        harness: harness

        readonly property var offline: ({
                "state": {
                    "device": {
                        "wifi": {
                            "connected": false,
                            "ssid": null,
                            "signal": null,
                            "address": null
                        }
                    }
                }
            })

        function wifi(): var {
            return harness.serviceState.device.wifi;
        }

        function test_lists_the_network_in_use_and_the_others() {
            openAt({}, "wifi");
            tryVerify(() => hasPart("network:Gastnetz"));
            const current = part("current");
            compare(current.title, "Lakeview");
            verify(current.checked && current.checkInFront);
            verify(!hasPart("network:Lakeview"), "the network in use stands at the top only");
            compare(page.others.map(network => network.ssid), ["Gastnetz", "Werkstatt", "Leseecke", "Gartenhaus"]);
            compare(part("network:Leseecke").value, "Offen");
            compare(part("network:Gastnetz").value, "");
            compare(findChild(part("network:Gastnetz"), "bars").level, 4);
            compare(findChild(part("network:Werkstatt"), "bars").level, 3);
            compare(findChild(part("network:Leseecke"), "bars").level, 2);
            compare(findChild(part("network:Gartenhaus"), "bars").level, 1);
            verify(findChild(part("network:Gartenhaus"), "lock").visible);
            verify(!findChild(part("network:Leseecke"), "lock").visible);
        }

        function test_search_shows_that_it_is_running_and_can_be_repeated() {
            openAt({
                "scan_s": 0.8
            }, "wifi");
            verify(page.scanning);
            verify(findChild(part("heading"), "spinner").visible);
            verify(!part("scan").enabled);
            tryVerify(() => !page.scanning, 5000);
            verify(!findChild(part("heading"), "spinner").visible);
            tap("scan");
            verify(page.scanning);
            tryVerify(() => !page.scanning, 5000);
            verify(hasPart("network:Gastnetz"));
        }

        // A page that goes away gives up its requests (SettingsClient.forget): their answers are
        // not delivered, not even as "no answer", which a page being closed told as "not saved".
        function test_requests_given_up_are_not_answered() {
            openAt({
                "scan_s": 1
            }, "wifi");
            const answers = [];
            const client = sheet.host.client;
            client.get("/api/v2/wifi/networks", (problem, answer) => answers.push(problem ?? "answer"), harness);
            client.forget(harness);
            compare(client.owned.filter(entry => entry.owner === harness).length, 0);
            client.get("/api/v2/wifi/networks", (problem, answer) => answers.push(problem ?? "answer"), harness);
            tryCompare(answers, "length", 1, 5000);
            wait(300);
            compare(answers, ["answer"], "only the request that was not given up is answered");
        }

        function test_states_without_networks() {
            openAt({
                "networks": []
            }, "wifi");
            tryCompare(part("status"), "text", "Keine Netzwerke gefunden. Ist der Router eingeschaltet und in Reichweite?");
            openAt({
                "networks": [
                    {
                        "ssid": "Lakeview",
                        "signal": 80,
                        "secured": true
                    }
                ]
            }, "wifi");
            tryCompare(part("status"), "text", "Keine weiteren Netzwerke gefunden.");
            openAt({
                "state": {
                    "device": {
                        "wifi": {
                            "present": false,
                            "connected": false,
                            "ssid": null
                        }
                    }
                }
            }, "wifi");
            compare(part("status").text, "In diesem Gerät wurde kein WLAN-Adapter gefunden.");
            verify(!hasPart("scan"));
            verify(!hasPart("forget"));
        }

        function test_network_that_is_set_up_but_out_of_reach() {
            openAt({
                "state": {
                    "device": {
                        "wifi": {
                            "connected": false,
                            "signal": null
                        }
                    }
                }
            }, "wifi");
            compare(part("current").value, "Nicht verbunden");
            verify(!part("current").checked);
            tryVerify(() => hasPart("network:Lakeview"), 3000, "it is offered again below");
        }

        function test_open_network_connects_at_once() {
            openAt(offline, "wifi");
            verify(!hasPart("current"));
            tryVerify(() => hasPart("network:Leseecke"));
            tap("network:Leseecke");
            tryVerify(() => hasPart("notice") && part("notice").text === "Verbinde mit Leseecke …", 3000);
            compare(posted("/api/v2/wifi"), {
                "ssid": "Leseecke",
                "password": ""
            });
            tryVerify(() => wifi().connected && wifi().ssid === "Leseecke", 8000);
            tryCompare(part("current"), "title", "Leseecke");
            compare(part("notice").text, "");
            compare(sheet.stack.depth, 1);
        }

        function test_secured_network_asks_for_the_password() {
            openAt(offline, "wifi");
            tryVerify(() => hasPart("network:Gastnetz"));
            tap("network:Gastnetz");
            tryCompare(sheet.stack, "depth", 2);
            compare(page.title, "Gastnetz");
            compare(sheet.header.backButton.text, "WLAN");
            tryVerify(() => sheet.keyboard.shown);
            type("sommer-2026");
            mouseClick(page.connectButton);
            compare(part("message").text, "Verbinde mit Gastnetz …");
            verify(!page.connectButton.enabled, "the button waits");
            compare(posted("/api/v2/wifi"), {
                "ssid": "Gastnetz",
                "password": "sommer-2026"
            });
            tryCompare(sheet.stack, "depth", 1, 8000, "back on the list once the frame is connected");
            tryCompare(part("current"), "title", "Gastnetz");
        }

        function test_connection_that_does_not_come_up_is_told() {
            openAt(offline, "wifi");
            tryVerify(() => hasPart("network:Gastnetz"));
            tap("network:Gastnetz");
            tryVerify(() => sheet.keyboard.shown);
            page.connection.timeout = 1500;
            page.field.insert("falsches-passwort");
            pressKey("action");
            tryCompare(part("message"), "text", "Die Verbindung kam nicht zustande. Stimmt das Passwort?", 6000);
            verify(part("message").failed);
            verify(page.connectButton.enabled);
            compare(sheet.stack.depth, 2, "the page stays for another try");
        }

        // The state tells of the connection before the service has answered the request: the
        // attempt is over, and the late answer starts no deadline that would call it failed.
        function test_a_late_answer_after_the_connection_fails_nothing() {
            openAt({
                "answer_s": {
                    "/api/v2/wifi": 1
                }
            }, "wifi");
            tryVerify(() => hasPart("network:Leseecke"));
            page.connection.timeout = 800;
            tap("network:Leseecke");
            tryCompare(part("current"), "title", "Leseecke", 5000);
            verify(!page.connection.busy, "connected before the answer came");
            wait(2500);
            verify(!page.connection.failed, "the late answer called it failed");
            compare(part("notice").text, "");
        }

        function test_refused_password_is_told_at_once() {
            openAt(Object.assign({
                "refuse": ["/api/v2/wifi"]
            }, offline), "wifi");
            tryVerify(() => hasPart("network:Gastnetz"));
            tap("network:Gastnetz");
            tryVerify(() => sheet.keyboard.shown);
            ignoreWarning(/service: POST \/api\/v2\/wifi failed/);
            page.field.insert("sommer-2026");
            pressKey("action");
            tryCompare(part("message"), "text", "Aludra ist gerade beschäftigt. Bitte gleich noch einmal versuchen.");
            verify(page.connectButton.enabled);
        }

        // The service would take a secured network without a password for an open one.
        function test_no_password_is_refused_without_asking_the_service() {
            openAt(offline, "wifi");
            tryVerify(() => hasPart("network:Gastnetz"));
            tap("network:Gastnetz");
            tryVerify(() => sheet.keyboard.shown);
            mouseClick(page.connectButton);
            compare(part("message").text, "Das Passwort muss 8 bis 63 Zeichen lang sein.");
            verify(part("message").failed);
            verify(page.connectButton.enabled, "nothing is under way");
            verify(sheet.keyboard.shown, "the field stays ready");
            harness.fetchCalls();
            tryVerify(() => harness.lastCalls !== null);
            verify(!harness.lastCalls.some(call => call.path === "/api/v2/wifi"), "nothing was sent");
        }

        function test_forgetting_asks_first() {
            openAt({}, "wifi");
            const dialog = sheet.dialog;
            tap("forget");
            verify(dialog.open);
            compare(dialog.title, "Dieses WLAN vergessen?");
            compare(dialog.text, "Aludra verbindet sich dann nicht mehr mit „Lakeview“.");
            compare(dialog.confirmLabel, "Vergessen");
            verify(dialog.destructive);
            mouseClick(dialog.cancelButton);
            verify(!dialog.open);
            compare(wifi().ssid, "Lakeview");
            tap("forget");
            mouseClick(dialog.confirmButton);
            verify(!dialog.open);
            compare(posted("/api/v2/wifi/forget"), {
                "ssid": "Lakeview"
            });
            tryVerify(() => wifi().ssid === null);
            tryCompare(part("notice"), "text", "WLAN entfernt.");
            tryVerify(() => !hasPart("current") && !hasPart("forget"));
            compare(findChild(sheet.sections, "section:wifi").value, "Nicht eingerichtet");
        }

        function test_touch_beside_the_question_cancels_and_reaches_nothing_else() {
            openAt({}, "wifi");
            tap("forget");
            verify(sheet.dialog.open);
            mouseClick(sheet.header.doneButton);
            verify(stage.settingsOpen, "nothing behind the question is touched");
            verify(!sheet.dialog.open);
            compare(wifi().ssid, "Lakeview");
        }

        function test_failed_search_is_told() {
            openAt({}, "wifi");
            tryVerify(() => !page.scanning);
            serviceDown(true);
            ignoreWarning(/service: GET \/api\/v2\/wifi\/networks failed/);
            tap("scan");
            tryCompare(part("status"), "text", "Aludra ist gerade nicht erreichbar.", 15000);
            verify(part("status").failed);
            serviceDown(false);
        }
    }
}
