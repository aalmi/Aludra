import QtQuick
import "../qml/app/Http.js" as Http

// The views every plugin in `plugins/` brings in its own folder (tests/views.json, see
// tests/mock_views.py), asked from the mock service: a test cannot list directories. Layout check
// and pictures go through them, so a new plugin is covered without an entry anywhere.
QtObject {
    id: root

    readonly property string service: "http://127.0.0.1:18042"
    readonly property int maxResponseChars: 1000000
    // [{plugin, name, tag, open, controls, scenario}]. Null until the mock has answered.
    property var views: null
    // What is wrong with the files of the plugins, as sentences.
    property var faults: []

    function load() {
        Http.request("GET", service + "/mock/plugin-views", null, maxResponseChars, (error, answer) => {
            if (error !== null)
                console.warn("mock service: " + error + ". Is display.tests.mock_service running?");
            root.faults = error === null ? answer.faults : [error];
            root.views = error === null ? answer.views : [];
        });
    }
}
