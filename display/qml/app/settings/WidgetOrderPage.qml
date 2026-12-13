pragma ComponentBehavior: Bound
import QtQuick
import Frame

// "Reihenfolge": the plugins in the order of the user. The two fields of a row move it up or down.
SettingsPage {
    id: root

    // {id, name} in the order of the user.
    readonly property StableList plugins: StableList {
        source: root.host.serviceState.plugins.map(plugin => ({
                    "id": plugin.id,
                    "name": root.host.pluginName(plugin)
                }))
    }

    function move(id: string, position: int) {
        host.client.post("/api/v2/plugins/" + encodeURIComponent(id), {
            "position": position
        }, (problem, answer) => {
            if (problem !== null)
                root.host.notify(Texts.notSavedBecause(problem));
        }, root);
    }

    title: Texts.order

    ListGroup {
        width: parent.width

        Repeater {
            model: root.plugins.value

            ListRow {
                id: row

                required property var modelData
                required property int index

                objectName: "order:" + modelData.id
                title: modelData.name
                tappable: false

                Stepper {
                    objectName: "stepper"
                    lessGlyph: Texts.glyphUp
                    moreGlyph: Texts.glyphDown
                    lessEnabled: row.index > 0
                    moreEnabled: row.index < root.plugins.value.length - 1
                    onStepped: direction => root.move(row.modelData.id, row.index + direction)
                }
            }
        }
    }

    ListNote {
        width: parent.width
        text: Texts.orderHint
    }
}
