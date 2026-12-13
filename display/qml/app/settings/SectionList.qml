pragma ComponentBehavior: Bound
import QtQuick
import Frame

// The six sections of the settings in three groups. In the wide layout it is the sidebar and
// marks the chosen section. In the narrow one it is the first page, with "Fertig" above it.
Item {
    id: root

    required property SettingsHost host
    // Name of the chosen section. "" = none (narrow layout, list showing).
    property string current: ""
    readonly property bool narrow: host.narrow
    readonly property var photos: host.serviceState.slideshow.photos ?? ({})
    readonly property string wifiValue: {
        const wifi = host.wifi;
        if (wifi.present !== true)
            return Texts.wifiNotPresent;
        if (wifi.connected === true)
            return wifi.ssid ?? "";
        return wifi.ssid ? Texts.notConnected : Texts.wifiNotSetUp;
    }
    // {name, page, title, symbol, color, value}. Two sections form a group.
    readonly property var sections: [
        {
            "name": "photos",
            "page": "PhotosPage",
            "title": Texts.sectionPhotos,
            "symbol": Symbols.tilePhotos,
            "color": Style.colorTilePhotos,
            "value": Texts.plainNumber(photos.count ?? 0)
        },
        {
            "name": "slideshow",
            "page": "SlideshowPage",
            "title": Texts.sectionSlideshow,
            "symbol": Symbols.tileSlideshow,
            "color": Style.colorTileSlideshow,
            "value": ""
        },
        {
            "name": "display",
            "page": "DisplayPage",
            "title": Texts.sectionDisplay,
            "symbol": Symbols.tileDisplay,
            "color": Style.colorTileDisplay,
            "value": ""
        },
        {
            "name": "widgets",
            "page": "WidgetsPage",
            "title": Texts.sectionWidgets,
            "symbol": Symbols.tileWidgets,
            "color": Style.colorTileWidgets,
            "value": ""
        },
        {
            "name": "wifi",
            "page": "WifiPage",
            "title": Texts.sectionWifi,
            "symbol": Symbols.tileWifi,
            "color": Style.colorTileWifi,
            "value": wifiValue
        },
        {
            "name": "general",
            "page": "GeneralPage",
            "title": Texts.sectionGeneral,
            "symbol": Symbols.tileGeneral,
            "color": Style.colorTileGeneral,
            "value": ""
        }
    ]
    readonly property int groupSize: 2
    readonly property alias doneButton: done
    readonly property alias list: list

    signal chosen(name: string)
    signal closeRequested

    function section(name: string): var {
        return sections.find(entry => entry.name === name) ?? null;
    }

    Item {
        id: header

        width: parent.width
        height: root.narrow ? Style.settingsHeaderHeight : Style.settingsSidebarHeaderHeight

        Label {
            objectName: "smallTitle"
            anchors.centerIn: parent
            visible: root.narrow
            opacity: list.contentY > Style.settingsTitleRevealScroll ? 1 : 0
            text: Texts.settings
            textStyle: Style.fontSettingsTitle
            tabularDigits: false

            Behavior on opacity {
                NumberAnimation {
                    duration: Style.durationShort
                    easing.type: Easing.BezierSpline
                    easing.bezierCurve: Style.easingStandard
                }
            }
        }

        TextButton {
            id: done

            anchors.right: parent.right
            anchors.rightMargin: Style.settingsHeaderPadding
            anchors.verticalCenter: parent.verticalCenter
            visible: root.narrow
            text: Texts.done
            textStyle: Style.fontSettingsTitle
            onTapped: root.closeRequested()
        }
    }

    Flickable {
        id: list

        anchors.top: header.bottom
        anchors.bottom: parent.bottom
        width: parent.width
        contentWidth: width
        contentHeight: column.height + Style.settingsSidebarBottom
        flickableDirection: Flickable.VerticalFlick
        boundsBehavior: contentHeight > height ? Flickable.DragAndOvershootBounds : Flickable.StopAtBounds
        clip: true

        Column {
            id: column

            x: Style.settingsSidebarPadding
            width: parent.width - 2 * Style.settingsSidebarPadding

            Item {
                width: parent.width
                height: title.height + (root.narrow ? Style.settingsLargeTitleBottomNarrow : Style.settingsLargeTitleBottom)

                Label {
                    id: title

                    anchors.left: parent.left
                    anchors.leftMargin: Style.settingsLargeTitleInset
                    text: Texts.settings
                    textStyle: root.narrow ? Style.fontSettingsLargeTitleNarrow : Style.fontSettingsLargeTitle
                    tabularDigits: false
                }
            }

            Repeater {
                model: Math.ceil(root.sections.length / root.groupSize)

                ListGroup {
                    id: group

                    required property int index

                    width: column.width
                    gap: index === 0 ? Style.settingsGroupSpacingAfterTitle : Style.settingsGroupSpacing
                    lineInset: Style.settingsSeparatorInsetWithTile

                    Repeater {
                        model: root.groupSize

                        ListRow {
                            required property int index
                            readonly property var entry: root.sections[group.index * root.groupSize + index]

                            objectName: "section:" + entry.name
                            title: entry.title
                            value: entry.value
                            symbol: entry.symbol
                            symbolColor: entry.color
                            titleFirst: true
                            minimumHeight: Style.settingsSidebarRowMinHeight
                            chevron: root.narrow
                            selected: !root.narrow && root.current === entry.name
                            pressedColor: root.narrow ? Style.colorRowPressed : Style.colorSidebarRowPressed
                            onTapped: root.chosen(entry.name)
                        }
                    }
                }
            }
        }
    }
}
