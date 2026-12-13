pragma ComponentBehavior: Bound
import QtQuick
import Frame

// "Große Fläche": what the large area shows for good, the photos or one of the widgets that have
// a large view.
SettingsPage {
    id: root

    readonly property Edits edits: host.edits
    readonly property string chosen: edits.coreValue("main", host.serviceState.layout.main ?? "photos")
    // {value, label}: the photos and every plugin with a large view.
    readonly property StableList choices: StableList {
        source: [
            {
                "value": "photos",
                "label": Texts.photos
            }
        ].concat(root.host.serviceState.plugins.filter(plugin => plugin.has_detail === true).map(plugin => ({
                    "value": plugin.id,
                    "label": root.host.pluginName(plugin)
                })))
    }

    title: Texts.mainArea

    ListGroup {
        width: parent.width

        Repeater {
            model: root.choices.value

            ListRow {
                required property var modelData

                objectName: "main:" + modelData.value
                title: modelData.label
                checked: modelData.value === root.chosen
                onTapped: root.edits.change({
                    "main": modelData.value
                })
            }
        }
    }

    ListNote {
        width: parent.width
        text: Texts.mainAreaHint
    }
}
