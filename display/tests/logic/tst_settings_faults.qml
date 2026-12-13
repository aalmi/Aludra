import QtQuick
import Frame
import ".."

// The page of a plugin with the status "error": the reason stands below the head in German,
// whatever the service wrote as `message`, and the main button stays usable, because off and on
// again is the new chance of the plugin. Only a description that is not valid locks it.
Harness {
    id: harness

    SettingsTestCase {
        name: "SettingsFaults"
        harness: harness

        readonly property string again: " Zum erneuten Versuch aus- und wieder einschalten."

        function plugin(): var {
            return harness.serviceState.plugin("every");
        }

        function openFaulty(changes: var) {
            openAt({
                "only": ["clock", "weather", "every"],
                "plugins": {
                    "every": Object.assign({
                        "status": "error"
                    }, changes)
                }
            }, "widgets");
            compare(findChild(part("plugin:every"), "pill").text, "Gestört");
            tap("plugin:every");
            tryCompare(sheet.stack, "depth", 2);
            arranged();
        }

        function test_fault_that_may_pass_leaves_the_switch_usable_data() {
            return [
                {
                    "tag": "data part",
                    "changes": {
                        "fault": "data",
                        "message": "SyntaxError: '(' was never closed"
                    },
                    "sentence": "Der Datenteil dieses Widgets lässt sich nicht laden." + again
                },
                {
                    "tag": "card does not load",
                    "changes": {
                        "fault": "display",
                        "display_failure": "load",
                        "message": "the display part does not load"
                    },
                    "sentence": "Die Karte dieses Widgets lässt sich nicht laden." + again
                },
                {
                    "tag": "card blocked the display",
                    "changes": {
                        "fault": "display",
                        "display_failure": "blocked",
                        "message": "the display part blocked the display and was switched off"
                    },
                    "sentence": "Dieses Widget hat die Anzeige aufgehalten und wurde abgeschaltet." + again
                }
            ];
        }

        function test_fault_that_may_pass_leaves_the_switch_usable(data: var) {
            openFaulty(data.changes);
            compare(part("note").text, data.sentence);
            verify(part("note").failed);
            verify(part("mainButton").enabled, "the button is not locked");
            compare(part("mainButton").text, "Entfernen");
            tap("mainButton");
            tryVerify(() => plugin().enabled === false, 5000, "switched off at the service");
            tryCompare(part("mainButton"), "text", "Hinzufügen");
            tap("mainButton");
            tryVerify(() => plugin().enabled === true, 5000, "and on again: the new chance");
        }

        function test_description_that_is_not_valid_locks_the_switch() {
            openFaulty({
                "enabled": false,
                "fault": "description",
                "message": "plugin.json: version is not valid"
            });
            compare(part("note").text, "Die Beschreibung dieses Widgets ist ungültig. Es lässt sich nicht einschalten.");
            verify(part("note").failed);
            compare(part("mainButton").text, "Hinzufügen");
            verify(!part("mainButton").enabled);
            tap("mainButton");
            wait(600);
            compare(plugin().enabled, false);
        }

        function test_fault_this_display_does_not_know_gets_the_general_sentence() {
            openFaulty({
                "fault": "something new",
                "message": "words of the service"
            });
            compare(part("note").text, "Dieses Widget ist gestört und abgeschaltet.");
            verify(part("mainButton").enabled);
        }
    }
}
