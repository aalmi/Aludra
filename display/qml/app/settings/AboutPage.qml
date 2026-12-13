pragma ComponentBehavior: Bound
import QtQuick
import Frame

// "Lizenzen und Quellen", below "Allgemein": what the frame is made of and where its data come
// from. Everything shown is what the service answers (`GET /api/v2/about`), the same as on the
// page for phone and computer. The tablet has no browser, so addresses are text.
SettingsPage {
    id: root

    // The groups as the service lists them: [{title, rows: [{title, text, url}], note}].
    property var groups: []
    // "waiting", "failed" or "shown"
    property string phase: "waiting"
    property string problem: ""

    function show(problem: var, answer: var) {
        const listed = problem === null && Array.isArray(answer?.groups) ? answer.groups : [];
        groups = listed.filter(group => Array.isArray(group?.rows));
        root.problem = problem ?? Texts.actionFailed;
        phase = groups.length > 0 ? "shown" : "failed";
    }

    title: Texts.about
    Component.onCompleted: host.client.get("/api/v2/about", (problem, answer) => root.show(problem, answer), root)

    StatusBox {
        objectName: "status"
        width: parent.width
        waiting: root.phase === "waiting"
        failed: root.phase === "failed"
        text: root.phase === "waiting" ? Texts.aboutLoading : root.phase === "failed" ? root.problem : ""
    }

    Repeater {
        model: root.groups

        Column {
            id: group

            required property var modelData
            required property int index

            objectName: "group:" + index
            width: parent.width

            ListNote {
                objectName: "heading"
                width: parent.width
                heading: true
                text: group.modelData.title ?? ""
            }

            ListGroup {
                width: parent.width
                gap: 0

                Repeater {
                    model: group.modelData.rows ?? []

                    ListRow {
                        required property var modelData
                        required property int index

                        objectName: "row:" + index
                        title: modelData.title ?? ""
                        subtitle: modelData.text ?? ""
                        tappable: false
                    }
                }
            }

            ListNote {
                objectName: "note"
                width: parent.width
                text: group.modelData.note ?? ""
            }
        }
    }
}
