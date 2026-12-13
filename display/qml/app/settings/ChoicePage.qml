pragma ComponentBehavior: Bound
import QtQuick
import Frame

// The options of a `choice` setting of a plugin as a list with a check mark, for choices with
// too many options for the page of the plugin.
SettingsPage {
    id: root

    required property string pluginId
    // The setting as `describe` lists it.
    required property var spec
    readonly property var plugin: host.serviceState.plugin(pluginId)
    readonly property var chosen: plugin === null ? null : host.edits.pluginValue(plugin, spec.key)

    ListGroup {
        width: parent.width

        Repeater {
            model: root.spec.options

            ListRow {
                required property var modelData

                objectName: "option:" + modelData.value
                title: root.host.localized(modelData.label)
                checked: modelData.value === root.chosen
                onTapped: root.host.edits.changePlugin(root.pluginId, {
                    [root.spec.key]: modelData.value
                })
            }
        }
    }

    ListNote {
        width: parent.width
        text: root.host.localized(root.spec.hint)
    }
}
