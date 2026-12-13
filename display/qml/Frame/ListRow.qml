import QtQuick

// One row of a settings group: a name with an optional second line and a tag below it, a value at
// the right, and optionally a symbol tile in front, a check mark or a chevron at the end and a
// control of its own (the children: a Toggle, a Stepper, a pill ...). The whole row is the button.
// `tapped` says so.
Item {
    id: root

    property string title: ""
    property string subtitle: ""
    // A short word in a rounded field below the second line: where a widget runs.
    property string tag: ""
    property string value: ""
    property color titleColor: Style.colorTextPrimary
    property color valueColor: Style.colorTextSecondary
    // The value never gets narrower than this (numbers in front of a stepper).
    property real valueMinWidth: 0
    // True: the name keeps its full width and the value gets the rest (list of the sections).
    property bool titleFirst: false
    property bool chevron: false
    property bool checked: false
    // The check mark stands in front of the name instead of at the end (the network in use).
    property bool checkInFront: false
    // Path and colour of the symbol tile. No path, no tile.
    property string symbol: ""
    property color symbolColor: Style.colorTileNeutral
    // Below 1 the tile is dimmed (a widget for another country).
    property real symbolOpacity: 1
    // False: the row only shows something.
    property bool tappable: true
    // False: the row is left out of its list.
    property bool present: true
    // Shown filled, without the lines above and below (the chosen section).
    property bool selected: false
    property color pressedColor: Style.colorRowPressed
    property real minimumHeight: Style.settingsRowMinHeight
    // Set by the list: the fill follows the rounded corners of the group.
    property bool firstInList: false
    property bool lastInList: false
    readonly property bool unlined: selected
    readonly property bool held: touch.held
    default property alias controls: trailing.data

    readonly property real padding: Style.settingsRowPaddingHorizontal
    // Width of what stands in front of the name: the symbol tile or the check mark.
    readonly property real lead: tile.visible ? tile.width + Style.settingsRowSpacing : front.visible ? front.width + Style.settingsRowSpacing : 0
    readonly property real inner: width - 2 * padding - lead
    readonly property real endWidth: end.width > 0 ? end.width + Style.settingsRowSpacing : 0

    signal tapped

    implicitHeight: present ? Math.max(minimumHeight, names.height + 2 * Style.settingsRowPaddingVertical) : 0
    opacity: enabled ? 1 : Style.opacityDisabled

    Rectangle {
        anchors.fill: parent
        visible: touch.held || root.selected
        color: touch.held ? root.pressedColor : Style.colorRowPressed
        topLeftRadius: root.firstInList ? Style.radiusGroup : 0
        topRightRadius: topLeftRadius
        bottomLeftRadius: root.lastInList ? Style.radiusGroup : 0
        bottomRightRadius: bottomLeftRadius
    }

    TouchArea {
        id: touch

        anchors.fill: parent
        enabled: root.tappable && root.enabled
        onTapped: root.tapped()
    }

    SymbolTile {
        id: tile

        anchors.left: parent.left
        anchors.leftMargin: root.padding
        anchors.verticalCenter: parent.verticalCenter
        visible: root.symbol !== ""
        path: root.symbol
        color: root.symbolColor
        opacity: root.symbolOpacity
    }

    Icon {
        id: front

        anchors.left: parent.left
        anchors.leftMargin: root.padding
        anchors.verticalCenter: parent.verticalCenter
        visible: root.checked && root.checkInFront
        path: Symbols.check
        size: Style.settingsCheckSize
        viewWidth: Style.settingsCheckViewBox
        viewHeight: Style.settingsCheckViewBox
        strokeWidth: Style.settingsCheckStroke
        color: Style.colorAccent
    }

    Column {
        id: names

        anchors.left: parent.left
        anchors.leftMargin: root.padding + root.lead
        anchors.verticalCenter: parent.verticalCenter
        width: root.titleFirst ? Math.min(name.implicitWidth, root.inner) : root.inner - root.endWidth
        spacing: Style.settingsRowSubtitleGap

        Label {
            id: name

            objectName: "rowTitle"
            width: parent.width
            text: root.title
            textStyle: Style.fontSettingsBody
            tabularDigits: false
            color: root.titleColor
            wrapMode: root.titleFirst ? Text.NoWrap : Text.Wrap
            elide: root.titleFirst ? Text.ElideRight : Text.ElideNone
        }

        Label {
            width: parent.width
            visible: root.subtitle !== ""
            text: root.subtitle
            textStyle: Style.fontSettingsSecondary
            tabularDigits: false
            color: Style.colorTextSecondary
            wrapMode: Text.Wrap
        }

        Rectangle {
            objectName: "rowTag"
            visible: root.tag !== ""
            width: Math.min(parent.width, tagLabel.implicitWidth + 2 * Style.rowTagPadding)
            height: Style.rowTagHeight + Style.rowTagGap
            color: Style.colorTransparent

            Rectangle {
                y: Style.rowTagGap
                width: parent.width
                height: Style.rowTagHeight
                radius: Style.radiusRowTag
                color: Style.colorCardBackground

                Label {
                    id: tagLabel

                    anchors.verticalCenter: parent.verticalCenter
                    x: Style.rowTagPadding
                    width: parent.width - 2 * Style.rowTagPadding
                    text: root.tag
                    textStyle: Style.fontRowTag
                    tabularDigits: false
                    color: Style.colorTextSecondary
                    elide: Text.ElideRight
                }
            }
        }
    }

    Row {
        id: end

        anchors.right: parent.right
        anchors.rightMargin: root.padding
        anchors.verticalCenter: parent.verticalCenter
        spacing: Style.settingsRowSpacing

        Label {
            readonly property real limit: root.titleFirst ? root.inner - name.implicitWidth - Style.settingsRowSpacing - (mark.visible ? mark.width + Style.settingsRowSpacing : 0) : root.inner * Style.settingsRowValueShare

            objectName: "rowValue"
            anchors.verticalCenter: parent.verticalCenter
            width: Math.max(root.valueMinWidth, Math.min(implicitWidth, Math.max(0, limit)))
            visible: root.value !== ""
            text: root.value
            textStyle: Style.fontSettingsBody
            color: root.valueColor
            horizontalAlignment: Text.AlignRight
            elide: Text.ElideRight
        }

        Row {
            id: trailing

            anchors.verticalCenter: parent.verticalCenter
            visible: children.length > 0
            spacing: Style.settingsRowSpacing
        }

        Icon {
            anchors.verticalCenter: parent.verticalCenter
            visible: root.checked && !root.checkInFront
            path: Symbols.check
            size: Style.settingsCheckSize
            viewWidth: Style.settingsCheckViewBox
            viewHeight: Style.settingsCheckViewBox
            strokeWidth: Style.settingsCheckStroke
            color: Style.colorAccent
        }

        Item {
            id: mark

            anchors.verticalCenter: parent.verticalCenter
            visible: root.chevron
            // Stands a little closer to the value than the other parts.
            width: Style.settingsChevronWidth - Style.settingsChevronPull
            height: Style.settingsChevronHeight

            Icon {
                anchors.right: parent.right
                path: Symbols.rowChevron
                mirrored: LayoutMirroring.enabled
                size: Style.settingsChevronHeight
                viewWidth: Style.settingsChevronWidth
                viewHeight: Style.settingsChevronHeight
                color: Style.colorTextTertiary
            }
        }
    }
}
