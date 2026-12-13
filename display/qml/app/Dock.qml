pragma ComponentBehavior: Bound
import QtQuick
import Frame

// The dock: a floating pill of matt glass at the bottom of the photo area with the symbol of every widget that has a
// large view, in the order of the settings, and the settings symbol at the end. The widget shown
// large is marked with a dot below its symbol. A tap on a symbol shows that widget. Like all
// controls it is only there after a tap (`shown`). In a layout from right to left the row runs
// from the right, the settings symbol stays at its end.
Item {
    id: root

    // The widgets that can be shown large, in order: [{id, name}].
    property var entries: []
    property ServiceState serviceState
    // Plugin shown large right now. Empty: the photos.
    property string currentId: ""
    property bool shown: false
    // Widest the dock may be: the widgets move sideways within it.
    property real maxWidth: Infinity
    readonly property alias widgets: widgets
    readonly property alias settingsButton: settingsButton

    signal chosen(id: string)
    signal settingsRequested
    // Any of its symbols was used.
    signal used

    // One symbol of the dock: a round tile with the line drawing, the dot below it while it is
    // marked, and the touch of the whole place (tile and dot).
    component DockSymbol: Item {
        id: symbol

        property alias path: tile.path
        property alias tint: tile.color
        property bool marked: false

        signal tapped

        width: Style.dockTileSize
        height: Style.dockTileSize + Style.dockMarkGap + Style.dockMarkSize
        Accessible.role: Accessible.Button
        Accessible.checkable: marked
        Accessible.checked: marked
        Accessible.onPressAction: symbol.tapped()

        SymbolTile {
            id: tile

            anchors.top: parent.top
            anchors.horizontalCenter: parent.horizontalCenter
            size: Style.dockTileSize
            iconSize: Style.dockIconSize
            radius: Style.dockTileSize * Style.dockTileRadiusShare
        }

        Rectangle {
            objectName: "mark"
            visible: symbol.marked
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.top: tile.bottom
            anchors.topMargin: Style.dockMarkGap
            width: Style.dockMarkSize
            height: Style.dockMarkSize
            radius: width / 2
            color: Style.colorTextPrimary
        }

        TouchArea {
            anchors.fill: parent
            dimTarget: tile
            onTapped: {
                root.used();
                symbol.tapped();
            }
        }
    }

    // A row that moves starts at its first widget, at the right in a layout from right to left.
    onShownChanged: {
        if (shown)
            flick.contentX = LayoutMirroring.enabled ? Math.max(0, flick.contentWidth - flick.width) : 0;
    }

    width: pill.width
    height: pill.height
    opacity: shown ? 1 : 0
    visible: opacity > 0
    enabled: shown
    transform: Translate {
        y: root.shown ? 0 : Style.controlBarHiddenOffset

        Behavior on y {
            NumberAnimation {
                duration: Style.durationCalm
                easing.type: Easing.BezierSpline
                easing.bezierCurve: Style.easingSpring
            }
        }
    }

    Behavior on opacity {
        NumberAnimation {
            duration: Style.durationShort
            easing.type: Easing.BezierSpline
            easing.bezierCurve: Style.easingStandard
        }
    }

    Shadow {
        anchors.fill: pill
        radius: pill.radius
    }

    Rectangle {
        id: pill

        width: row.width + 2 * Style.dockPadding
        // The dots below the symbols lie in the padding.
        height: Style.dockTileSize + 2 * Style.dockPadding
        radius: height / 2
        color: Style.colorDockGlass
        border.width: Style.dockBorderWidth
        border.color: Style.colorDockBorder

        // Keeps touches between the symbols from reaching what lies underneath.
        MouseArea {
            anchors.fill: parent
        }

        Row {
            id: row

            x: Style.dockPadding
            y: Style.dockPadding
            spacing: Style.dockSpacing

            // More widgets than fit move sideways under the finger, the settings symbol stays.
            Flickable {
                id: flick

                readonly property real room: root.maxWidth - 2 * Style.dockPadding - end.width - row.spacing

                width: Math.max(0, Math.min(widgets.width, room))
                height: Style.dockTileSize + Style.dockMarkGap + Style.dockMarkSize
                contentWidth: widgets.width
                contentHeight: height
                visible: root.entries.length > 0
                interactive: contentWidth > width
                flickableDirection: Flickable.HorizontalFlick
                boundsBehavior: Flickable.StopAtBounds
                clip: interactive

                Row {
                    id: widgets

                    spacing: Style.dockSpacing

                    Repeater {
                        model: root.entries

                        DockSymbol {
                            id: entry

                            required property var modelData
                            readonly property var plugin: root.serviceState.plugin(modelData.id)

                            objectName: "dock:" + modelData.id
                            path: plugin?.icon?.path ?? Symbols.tileNeutral
                            tint: plugin?.icon?.color ?? Style.colorTileNeutral
                            marked: modelData.id === root.currentId
                            Accessible.name: Texts.showWidget(modelData.name)
                            onTapped: root.chosen(entry.modelData.id)
                        }
                    }
                }
            }

            Row {
                id: end

                spacing: Style.dockSpacing

                Item {
                    visible: root.entries.length > 0
                    width: Style.lineWidth
                    height: Style.dockTileSize

                    Rectangle {
                        y: Style.dockSeparatorInset
                        width: parent.width
                        height: parent.height - 2 * Style.dockSeparatorInset
                        color: Style.colorDockSeparator
                    }
                }

                DockSymbol {
                    id: settingsButton

                    objectName: "dock:settings"
                    path: Symbols.settings
                    tint: Style.colorDockTile
                    Accessible.name: Texts.settings
                    onTapped: root.settingsRequested()
                }
            }
        }
    }
}
