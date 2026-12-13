import QtQuick
import ".."

// The networks the frame knows: marked in the list of networks, joined without a password, and
// the page "Bekannte Netze" with "Dieses Netz vergessen" after a question.
Harness {
    id: harness

    SettingsTestCase {
        name: "SettingsWifiKnown"
        harness: harness

        // The frame is in "Lakeview" and knows "Gastnetz" and "Leseecke" as well.
        readonly property var threeKnown: ({
                "state": {
                    "device": {
                        "wifi": {
                            "known": [
                                {
                                    "ssid": "Lakeview",
                                    "secured": true,
                                    "hidden": false,
                                    "last_connected": 1795590000,
                                    "current": true
                                },
                                {
                                    "ssid": "Gastnetz",
                                    "secured": true,
                                    "hidden": false,
                                    "last_connected": 1795580000,
                                    "current": false
                                },
                                {
                                    "ssid": "Leseecke",
                                    "secured": false,
                                    "hidden": false,
                                    "last_connected": null,
                                    "current": false
                                }
                            ]
                        }
                    }
                }
            })

        function wifi(): var {
            return harness.serviceState.device.wifi;
        }

        function knownNames(): var {
            return wifi().known.map(network => network.ssid);
        }

        function test_known_networks_are_marked() {
            openAt(threeKnown, "wifi");
            tryVerify(() => hasPart("network:Gastnetz"));
            compare(part("network:Gastnetz").value, "Bekannt");
            verify(!findChild(part("network:Gastnetz"), "lock").visible, "no lock: no password asked");
            compare(part("network:Leseecke").value, "Bekannt");
            compare(part("network:Werkstatt").value, "");
            verify(findChild(part("network:Werkstatt"), "lock").visible);
            compare(part("known").title, "Bekannte Netze");
            compare(part("known").value, "3");
            verify(part("known").chevron);
        }

        function test_a_known_network_connects_without_the_password() {
            openAt(threeKnown, "wifi");
            tryVerify(() => hasPart("network:Gastnetz"));
            mouseClick(part("network:Gastnetz"));
            compare(sheet.stack.depth, 1, "no page for the password");
            compare(part("notice").text, "Verbinde mit Gastnetz …");
            compare(posted("/api/v2/wifi"), {
                "ssid": "Gastnetz",
                "password": null
            });
            tryVerify(() => wifi().connected && wifi().ssid === "Gastnetz", 8000);
            tryCompare(part("current"), "title", "Gastnetz");
            compare(part("notice").text, "");
            compare(knownNames(), ["Gastnetz", "Lakeview", "Leseecke"], "the others stay known");
        }

        function test_a_new_network_becomes_known_once_connected() {
            openAt({}, "wifi");
            tryVerify(() => hasPart("network:Werkstatt"));
            compare(part("known").value, "1");
            tap("network:Werkstatt");
            tryVerify(() => sheet.keyboard.shown);
            type("sommer-2026");
            mouseClick(page.connectButton);
            tryCompare(sheet.stack, "depth", 1, 8000);
            compare(knownNames(), ["Werkstatt", "Lakeview"]);
            tryCompare(part("known"), "value", "2");
        }

        function test_a_wrong_password_adds_nothing() {
            openAt({}, "wifi");
            tryVerify(() => hasPart("network:Werkstatt"));
            tap("network:Werkstatt");
            tryVerify(() => sheet.keyboard.shown);
            page.connection.timeout = 1500;
            page.field.insert("falsches-passwort");
            pressKey("action");
            tryCompare(part("message"), "text", "Die Verbindung kam nicht zustande. Stimmt das Passwort?", 6000);
            compare(knownNames(), ["Lakeview"]);
            compare(wifi().ssid, "Lakeview", "the frame stays where it was");
        }

        function test_the_page_of_the_known_networks() {
            openAt(threeKnown, "wifi");
            tap("known");
            tryCompare(sheet.stack, "depth", 2);
            compare(page.title, "Bekannte Netze");
            compare(sheet.header.backButton.text, "WLAN");
            compare(part("known:Lakeview/name").value, "Verbunden");
            compare(part("known:Gastnetz/name").value, "");
            compare(part("known:Leseecke/forget").title, "Dieses Netz vergessen");
            compare(part("status").text, "");
        }

        // The state of the device changes often (clock, signal). The networks stay the same, and
        // a list of the same content builds no row anew (the Repeater compares what it is given).
        function test_a_new_state_leaves_the_rows_under_the_finger() {
            openAt(threeKnown, "wifi");
            tap("known");
            tryCompare(sheet.stack, "depth", 2);
            const row = placed("known:Gastnetz/forget");
            mousePress(row);
            // As a state from the service: every part of it is a new object.
            harness.serviceState.device = Object.assign(JSON.parse(JSON.stringify(harness.serviceState.device)), {
                "brightness": 35
            });
            compare(part("known:Gastnetz/forget"), row, "the row was not built anew");
            mouseRelease(row);
            verify(sheet.dialog.open, "the press was not lost");
            mouseClick(sheet.dialog.cancelButton);
        }

        function test_forgetting_a_known_network_asks_first() {
            openAt(threeKnown, "wifi");
            tap("known");
            tryCompare(sheet.stack, "depth", 2);
            const dialog = sheet.dialog;
            tap("known:Gastnetz/forget");
            verify(dialog.open);
            compare(dialog.title, "Dieses Netz vergessen?");
            compare(dialog.text, "Aludra verbindet sich dann nicht mehr von selbst mit „Gastnetz“.");
            compare(dialog.confirmLabel, "Vergessen");
            verify(dialog.destructive);
            mouseClick(dialog.cancelButton);
            compare(knownNames(), ["Lakeview", "Gastnetz", "Leseecke"]);
            tap("known:Gastnetz/forget");
            mouseClick(dialog.confirmButton);
            compare(posted("/api/v2/wifi/forget"), {
                "ssid": "Gastnetz"
            });
            tryCompare(part("notice"), "text", "„Gastnetz“ vergessen.");
            tryVerify(() => !hasPart("known:Gastnetz"));
            compare(wifi().ssid, "Lakeview", "the connection stays");
        }

        function test_forgetting_the_network_in_use_and_the_last_one() {
            openAt(threeKnown, "wifi");
            tap("known");
            tryCompare(sheet.stack, "depth", 2);
            const dialog = sheet.dialog;
            tap("known:Lakeview/forget");
            compare(dialog.text, "Aludra verbindet sich dann nicht mehr mit „Lakeview“.");
            mouseClick(dialog.confirmButton);
            tryVerify(() => wifi().ssid === "Gastnetz", 5000, "the frame takes the next known network");
            tryCompare(part("known:Gastnetz/name"), "value", "Verbunden");
            for (const name of ["Gastnetz", "Leseecke"]) {
                tap("known:" + name + "/forget");
                mouseClick(dialog.confirmButton);
                tryVerify(() => !hasPart("known:" + name));
            }
            tryCompare(part("status"), "text", "Aludra kennt noch kein Netz.");
            compare(wifi().ssid, null);
            mouseClick(sheet.header.backButton);
            tryCompare(sheet.stack, "depth", 1);
            // The page below shows what the state of the frame says, which follows a moment later.
            tryVerify(() => !hasPart("known") && !hasPart("forget") && !hasPart("current"));
            compare(findChild(sheet.sections, "section:wifi").value, "Nicht eingerichtet");
        }
    }
}
