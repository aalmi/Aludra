import QtQuick
import QtTest
import "../../qml/app/settings"

// The changes of the settings on their way (settings/Edits.qml): sent once each, also when the
// next change of another target is sent while the first is still on its way, and those of one
// target one after the other.
Item {
    id: root

    Component {
        id: editsComponent

        Edits {
            property alias calls: client.calls

            client: SettingsClient {
                id: client

                // What was sent and is still waiting for its answer: [{path, body, done}].
                property var calls: []

                function post(path: string, body: var, done: var, owner = null) {
                    calls = calls.concat([
                        {
                            "path": path,
                            "body": body,
                            "done": done
                        }
                    ]);
                }
            }
        }
    }

    TestCase {
        name: "Edits"

        function test_what_is_on_its_way_is_not_sent_again() {
            const edits = createTemporaryObject(editsComponent, root);
            edits.change({
                "shuffle": true
            }, true);
            compare(edits.calls.length, 1);
            // A plugin is changed while the core settings are on their way.
            edits.changePlugin("clock", {
                "seconds": true
            }, true);
            compare(edits.calls.map(call => call.path), ["/api/v2/settings", "/api/v2/plugins/clock"]);
            // A change of the same target waits for the answer to the one on its way ...
            edits.change({
                "caption": false
            }, true);
            compare(edits.calls.length, 2);
            // ... and is sent then, with all that waits for it.
            edits.calls[0].done(null, {});
            compare(edits.calls.length, 3);
            compare(edits.calls[2].body, {
                "shuffle": true,
                "caption": false
            });
        }

        // The service works on every request by itself: of two requests on their way the later
        // one may be carried out first, and the screen would stay where the first tap turned it.
        function test_two_changes_of_one_setting_reach_the_service_one_after_the_other() {
            const edits = createTemporaryObject(editsComponent, root);
            edits.change({
                "rotation": 180
            }, true);
            edits.change({
                "rotation": 270
            }, true);
            edits.changePlugin("clock", {
                "seconds": true
            }, true);
            edits.changePlugin("clock", {
                "seconds": false
            }, true);
            compare(edits.calls.map(call => call.body), [
                {
                    "rotation": 180
                },
                {
                    "settings": {
                        "seconds": true
                    }
                }
            ], "the second change of each waits");
            compare(edits.coreValue("rotation", 90), 270, "and shows meanwhile");
            edits.calls[0].done(null, {});
            compare(edits.calls.length, 3);
            compare(edits.calls[2].body, {
                "rotation": 270
            });
            edits.calls[1].done("Satz.", null);
            compare(edits.calls[3].body, {
                "settings": {
                    "seconds": false
                }
            }, "after a refusal as well");
            edits.calls[2].done(null, {});
            edits.calls[3].done(null, {});
            compare(edits.calls.length, 4, "nothing is sent twice");
            compare(edits.coreValue("rotation", 90), 90, "answered: the state says it");
        }
    }
}
