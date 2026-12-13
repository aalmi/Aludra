pragma ComponentBehavior: Bound
import QtQuick
import Frame

// "Anordnung" below the widgets: the side of the bar, the main area and the order.
Column {
    id: root

    required property SettingsHost host
    readonly property var layout: host.serviceState.layout
    readonly property Edits edits: host.edits
    readonly property string mainId: edits.coreValue("main", layout.main ?? "photos")
    readonly property var sides: [
        {
            "value": "left",
            "label": Texts.left
        },
        {
            "value": "right",
            "label": Texts.right
        }
    ]

    function mainName(): string {
        const plugin = host.serviceState.plugins.find(entry => entry.id === mainId);
        return plugin === undefined ? Texts.photos : host.pluginName(plugin);
    }

    ListNote {
        width: parent.width
        heading: true
        text: Texts.arrangement
    }

    ListGroup {
        width: parent.width
        gap: 0

        // Below the photo the bar has no side to choose: the row is there, but not available.
        ListRow {
            objectName: "barSideRow"
            title: Texts.barSide
            tappable: false
            enabled: !Style.arrangement.barBelow

            SegmentedControl {
                objectName: "barSide"
                options: root.sides
                value: root.edits.coreValue("bar_side", root.layout.bar_side ?? "right")
                onChosen: value => root.edits.change({
                        "bar_side": value
                    })
            }
        }

        ListRow {
            objectName: "mainArea"
            title: Texts.mainArea
            value: root.mainName()
            chevron: true
            onTapped: root.host.push("MainAreaPage")
        }

        ListRow {
            objectName: "order"
            title: Texts.order
            chevron: true
            onTapped: root.host.push("WidgetOrderPage")
        }
    }

    ListNote {
        width: parent.width
        text: Style.arrangement.barBelow ? Texts.arrangementHintBelow : Texts.arrangementHint
    }
}
