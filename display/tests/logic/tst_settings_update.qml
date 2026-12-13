import QtQuick
import Frame
import ".."

// The page "Softwareupdate" below "Allgemein": what it says on the sealed system and on the old
// layout, the choice of the moment, looking now, the automatic updates, the card, the
// developer option and the hint over the photo.
Harness {
    id: harness

    SettingsTestCase {
        id: test

        name: "SettingsUpdate"
        harness: harness

        function scenario(update: var): var {
            return {
                "state": {
                    "device": {
                        "update": update
                    }
                }
            };
        }

        function openUpdate(update: var) {
            openAt(scenario(update), "general");
            tap("softwareUpdate");
            tryCompare(sheet.stack, "depth", 2);
            arranged();
        }

        function test_the_old_layout_offers_nothing() {
            openUpdate({
                "installable": false,
                "version": null,
                "automatic": null,
                "channel": null,
                "check": null,
                "waiting": null,
                "available": null
            });
            compare(part("summary").text, Texts.updateOldLayout);
            for (const name of ["look", "automatic", "channel", "tonight", "now", "later", "fromCard"])
                verify(!findChild(page, name).present, name + " is not offered");
            compare(part("cardHint").text, "");
        }

        function test_up_to_date() {
            openUpdate({});
            compare(part("version").title, "Aludra 1.3");
            compare(part("summary").text, "Aludra ist auf dem neuesten Stand.");
            verify(part("look").present);
            verify(!findChild(page, "tonight").present, "nothing to choose");
            verify(!findChild(page, "channel").present, "the channel is hidden");
            tap("look");
            compare(posted("/api/v2/update"), {
                "action": "look"
            });
        }

        function test_a_waiting_update_and_its_moment() {
            openUpdate({
                "waiting": {
                    "version": "1.4",
                    "when": "tonight",
                    "tries": 0
                }
            });
            compare(part("summary").text, "Aludra 1.4 ist geladen. Es wird heute Nacht installiert.");
            verify(part("tonight").checked);
            tap("later");
            compare(posted("/api/v2/update"), {
                "action": "later"
            });
            tryVerify(() => part("later").checked);
            tap("now");
            const dialog = sheet.dialog;
            verify(dialog.open, "now restarts the frame: asked first");
            compare(dialog.title, "Jetzt installieren?");
            mouseClick(dialog.confirmButton);
            compare(posted("/api/v2/update", body => body.action === "now"), {
                "action": "now"
            });
            tryVerify(() => sheet.host.serviceState.leaving);
            sheet.host.serviceState.leaving = false;
            dialog.close();
        }

        function test_states_of_the_channel() {
            const cases = [["channel_expired", "Kanal veraltet: "], ["waiting_for_time", "Aludra sucht nach Updates, sobald"], ["unreachable", "Die Update-Quelle ist gerade nicht erreichbar."]];
            for (const [result, start] of cases) {
                openUpdate({
                    "check": {
                        "result": result,
                        "version": null,
                        "security": false,
                        "source": "network",
                        "at": 1782285000
                    }
                });
                verify(part("summary").text.startsWith(start), part("summary").text);
            }
            verify(part("summary").failed === false, "not reachable is no fault of the frame");
        }

        function test_after_falling_back() {
            openUpdate({
                "last": {
                    "result": "fell_back",
                    "version": "1.4",
                    "at": 1782285000
                }
            });
            compare(part("last").text, "Das Update auf 1.4 ist fehlgeschlagen. Die vorige Version läuft.");
            verify(part("last").failed);
        }

        function test_automatic_updates_are_chosen_on_their_own_page() {
            openUpdate({});
            compare(part("automatic").value, "Automatisch");
            tap("automatic");
            tryCompare(sheet.stack, "depth", 3);
            tap("option:notify");
            compare(posted("/api/v2/update/settings"), {
                "automatic": "notify"
            });
            tryVerify(() => part("option:notify").checked);
        }

        function test_the_card_and_the_developer_option() {
            openUpdate({
                "card": {
                    "file": "aludra-1.4.raucb",
                    "version": "1.4",
                    "result": "available"
                },
                "own": {
                    "source": "https://updates.example.org",
                    "keys": 1
                },
                "channel": "beta",
                "channel_shown": true
            });
            compare(part("cardFile").subtitle, "Version 1.4 · Neuer als die laufende Version");
            verify(part("channel").present, "shown with the developer option");
            compare(part("channel").value, "Beta");
            compare(part("ownSource").value, "https://updates.example.org");
            scrollTo(part("fromCard"));
            tap("fromCard");
            compare(posted("/api/v2/update"), {
                "action": "card"
            });
        }

        function test_seven_taps_on_the_version_reveal_the_channel() {
            openUpdate({});
            verify(!findChild(page, "channel").present);
            for (let tap = 0; tap < 6; tap++)
                mouseClick(part("version"));
            verify(!findChild(page, "channel").present, "six taps are not enough");
            harness.fetchCalls();
            tryVerify(() => harness.lastCalls !== null);
            compare(harness.lastCalls.filter(call => call.path === "/api/v2/update"), []);
            mouseClick(part("version"));
            compare(posted("/api/v2/update"), {
                "action": "show_channel"
            });
            tryVerify(() => findChild(page, "channel").present);
            tryCompare(sheet.notice, "text", "Kanal-Auswahl ist jetzt sichtbar.");
            tap("channel");
            tryCompare(sheet.stack, "depth", 3);
            tap("option:beta");
            compare(posted("/api/v2/update/settings"), {
                "channel": "beta"
            });
        }

        function test_later_ends_after_seven_days() {
            openUpdate({
                "waiting": {
                    "version": "1.4",
                    "when": "later",
                    "later_until": 1782892800,
                    "tries": 0
                }
            });
            compare(part("summary").text, "Aludra 1.4 ist geladen. Ohne andere Wahl wird es ab dem " + Texts.fullDate(1782892800000) + " nachts installiert.");
            verify(part("later").checked);
        }

        function test_a_touch_puts_the_hint_away() {
            start(scenario({
                "last": {
                    "result": "updated",
                    "version": "1.4",
                    "at": 1782285000
                },
                "hint": {
                    "kind": "updated",
                    "version": "1.4"
                }
            }));
            tryCompare(stage.notice, "text", "Aludra wurde auf 1.4 aktualisiert.");
            wait(Style.wakeTapGuard + 100);
            mouseClick(harness, 400, 400);
            compare(posted("/api/v2/update"), {
                "action": "hint_seen"
            });
            tryCompare(stage.notice, "text", "");
            stage.controls.dismiss();
        }

        function test_the_hint_over_the_photo() {
            start(scenario({
                "hint": {
                    "kind": "fell_back",
                    "version": "1.4"
                }
            }));
            tryCompare(stage.notice, "text", "Das Update auf 1.4 ist fehlgeschlagen. Die vorige Version läuft.");
            start(scenario({
                "hint": {
                    "kind": "updated",
                    "version": "1.4"
                },
                "version": "1.4"
            }));
            tryCompare(stage.notice, "text", "Aludra wurde auf 1.4 aktualisiert.");
            start({});
            tryCompare(stage.notice, "text", "");
        }
    }
}
