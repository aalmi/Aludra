pragma ComponentBehavior: Bound
import QtQuick
import Frame

// Large view "Sonne und Mond": the arc of the sun and its times on the left, the turning moon
// with its phase and times on the right.
Item {
    id: root

    property var content: null
    property var settings: ({})
    property var context: ({})
    property string status: ""
    property string message: ""
    property bool active: false
    property QtObject session: null
    property url files

    readonly property SkyLook look: SkyLook {}
    readonly property SkyWords words: SkyWords {}
    readonly property SkyModel sky: SkyModel {
        content: root.content
        context: root.context
        now: tick.now
    }
    // The column of the names fits the longest one of the language, from its usual width up to
    // a share of the column of the sun. A name longer than that is cut short.
    readonly property real labelColumn: Math.min(columns.leftWidth * look.labelShareMax, Math.max(look.labelWidthLarge, Math.ceil(labelSizes.widest)))
    readonly property var sunRows: [sunRow(words.sunrise, words.time(sky.sunrise), look.fontValueLarge), sunRow(words.sunset, words.time(sky.sunset), look.fontValueLarge), sunRow(words.dayLength, words.duration(sky.sunset - sky.sunrise), look.fontDurationLarge)]

    function sunRow(label: string, value: string, textStyle: var): var {
        return {
            "label": label,
            "value": value,
            "style": textStyle
        };
    }

    // The names of the rows once more, unseen: their widths give the width of their column.
    Item {
        id: labelSizes

        readonly property real widest: {
            let found = 0;
            for (const child of children)
                found = Math.max(found, child.implicitWidth);
            return found;
        }

        visible: false

        Repeater {
            model: root.sunRows

            Label {
                required property var modelData

                text: modelData.label
                textStyle: root.look.fontLabelLarge
            }
        }
    }

    // The sun moves on its arc once a minute.
    Tick {
        id: tick

        period: root.look.clockStepMs
        active: root.active
    }

    Item {
        id: body

        anchors.fill: parent
        anchors.topMargin: Style.largeViewPaddingTop
        anchors.rightMargin: Style.largeViewPaddingRight
        anchors.bottomMargin: Style.largeViewPaddingBottom
        anchors.leftMargin: Style.largeViewPaddingLeft

        Column {
            id: header

            Label {
                text: root.words.title
                textStyle: Style.fontLargeTitle
            }

            Label {
                text: root.sky.place
                textStyle: Style.fontLargeSubtitle
                color: Style.colorTextSecondary
            }
        }

        Item {
            id: columns

            readonly property real leftWidth: (width - root.look.columnGap) * root.look.columnRatio / (root.look.columnRatio + 1)

            anchors.top: header.bottom
            anchors.bottom: credit.top
            width: parent.width

            // Anchored, not placed: in a language written from right to left the sun stands
            // right and the moon left.
            Column {
                anchors.left: parent.left
                anchors.verticalCenter: parent.verticalCenter
                width: columns.leftWidth
                visible: root.sky.sunKnown

                SunArc {
                    width: parent.width
                    look: root.look
                    progress: root.sky.sunProgress
                    sunUp: root.sky.sunUp
                }

                Repeater {
                    model: root.sunRows

                    Item {
                        id: line

                        required property var modelData

                        width: columns.leftWidth
                        height: value.height

                        Label {
                            anchors.left: parent.left
                            anchors.baseline: value.baseline
                            width: root.labelColumn
                            elide: Text.ElideRight
                            text: line.modelData.label
                            textStyle: root.look.fontLabelLarge
                            color: Style.colorTextSecondary
                        }

                        Label {
                            id: value

                            anchors.left: parent.left
                            anchors.leftMargin: root.labelColumn + root.look.rowGap
                            text: line.modelData.value
                            textStyle: line.modelData.style
                        }
                    }
                }
            }

            Label {
                visible: !root.sky.sunKnown
                anchors.left: parent.left
                anchors.verticalCenter: parent.verticalCenter
                width: columns.leftWidth
                wrapMode: Text.WordWrap
                text: root.words.withoutSunTimes(root.sky.placeKnown, root.sky.polar)
                textStyle: Style.fontLargeSubtitle
                color: Style.colorTextSecondary
            }

            Column {
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                width: parent.width - columns.leftWidth - root.look.columnGap

                MoonSphere {
                    anchors.horizontalCenter: parent.horizontalCenter
                    width: root.look.moonSizeLarge
                    height: root.look.moonSizeLarge
                    look: root.look
                    phaseDegrees: root.sky.moon.phaseAngle
                    southern: root.sky.southern
                    turning: root.active
                    stepMs: root.look.moonStepLargeMs
                }

                Item {
                    width: parent.width
                    height: root.look.moonLargeBottomGap
                }

                Label {
                    width: parent.width
                    horizontalAlignment: Text.AlignHCenter
                    text: root.words.phase(root.sky.moon.phaseAngle)
                    textStyle: root.look.fontPhaseLarge
                }

                Item {
                    width: parent.width
                    height: root.look.moonLargeDetailTop
                }

                Repeater {
                    model: root.words.moonLines(root.sky.moon, root.sky.placeKnown)

                    Label {
                        required property string modelData

                        width: columns.width - columns.leftWidth - root.look.columnGap
                        horizontalAlignment: Text.AlignHCenter
                        text: modelData
                        textStyle: root.look.fontDetailLarge
                        color: Style.colorTextSecondary
                    }
                }
            }
        }

        Credit {
            id: credit

            anchors.bottom: parent.bottom
            anchors.right: parent.right
            anchors.rightMargin: root.look.creditRightPadding
            text: root.words.credit
        }
    }
}
