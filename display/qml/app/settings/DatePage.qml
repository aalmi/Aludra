import QtQuick
import Frame

// The page for a `date` setting of a plugin: the day part by part and "Sichern". A day that
// was never set starts at today. The value is sent when asked for, and what the service says
// against it stands below the rows. A stored day can be taken back ("Datum entfernen").
SettingsPage {
    id: root

    required property string pluginId
    // The setting as `describe` lists it.
    required property var spec
    readonly property var plugin: host.serviceState.plugin(pluginId)
    readonly property var stored: plugin === null ? "" : host.edits.pluginValue(plugin, spec.key)
    // The parts of the day that is being set (see MomentRows). Without `year` for a day of any year.
    property var moment: ({})
    property string problem: ""
    property bool busy: false
    readonly property alias saveButton: saveButton

    function save() {
        if (busy)
            return;
        busy = true;
        problem = "";
        host.client.post("/api/v2/plugins/" + encodeURIComponent(pluginId), {
            "settings": {
                [spec.key]: Texts.dateValue(moment)
            }
        }, (problem, answer) => {
            root.busy = false;
            root.problem = problem ?? "";
            if (problem === null)
                root.host.pop();
        }, root);
    }

    function clear() {
        host.edits.changePlugin(pluginId, {
            [spec.key]: ""
        }, true);
        host.pop();
    }

    Component.onCompleted: moment = rows.dayFrom(stored, spec.year !== false)

    MomentRows {
        id: rows

        width: parent.width
        parts: root.spec.year === false ? ["day", "month"] : ["day", "month", "year"]
        moment: root.moment
        onStepped: next => root.moment = next
    }

    ListNote {
        width: parent.width
        text: root.host.localized(root.spec.hint)
    }

    ListNote {
        objectName: "problem"
        width: parent.width
        text: root.problem
        failed: true
    }

    PageGap {}

    PrimaryButton {
        id: saveButton

        width: parent.width
        text: Texts.save
        enabled: !root.busy
        onTapped: root.save()
    }

    ListGroup {
        width: parent.width

        ListRow {
            objectName: "clear"
            present: root.stored !== ""
            title: Texts.removeDate
            titleColor: Style.colorDestructive
            onTapped: root.clear()
        }
    }
}
