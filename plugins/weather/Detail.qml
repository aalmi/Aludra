pragma ComponentBehavior: Bound
import QtQuick
import Frame

// Large weather view: place and temperature, the next hours, the additional values the service
// has (UV, air quality, pollen) and the days of the forecast.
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

    readonly property WeatherLook look: WeatherLook {}
    readonly property WeatherModel weather: WeatherModel {
        content: root.content
        settings: root.settings
        context: root.context
        clockMs: tick.now
    }
    readonly property WeatherScene scene: WeatherScene {
        look: root.look
        weather: root.weather
        nowMs: tick.now
    }
    readonly property bool hasExtras: weather.extras.length > 0
    readonly property int dayCount: Math.min(weather.days.length, hasExtras ? look.daysWithTiles : look.daysMost)
    readonly property var range: weather.span(dayCount)

    Tick {
        id: tick

        period: root.look.clockStepMs
        active: root.active
    }

    // Keeps moving while the view is open, unless the settings say otherwise.
    WeatherSky {
        objectName: "sky"
        anchors.fill: parent
        visible: root.weather.current !== null
        look: root.look
        scene: root.scene
        radius: Style.radiusLargeView
        moving: root.active && root.weather.motion !== "off"
        endless: true
    }

    Item {
        id: body

        anchors.fill: parent
        anchors.topMargin: Style.largeViewPaddingTop
        anchors.rightMargin: Style.largeViewPaddingRight
        anchors.bottomMargin: Style.largeViewPaddingBottom
        anchors.leftMargin: Style.largeViewPaddingLeft

        Item {
            id: head

            y: root.look.headTopLarge
            width: parent.width
            height: Math.max(left.height, right.height)

            Column {
                id: left

                anchors.left: parent.left
                spacing: root.look.temperatureTopLarge

                Label {
                    text: root.weather.place
                    textStyle: root.look.fontPlaceLarge
                }

                Label {
                    text: root.weather.words.degrees(root.weather.temperature)
                    textStyle: root.look.fontTemperatureLarge
                }
            }

            Column {
                id: right

                anchors.right: parent.right
                anchors.bottom: parent.bottom

                WeatherIcon {
                    anchors.right: parent.right
                    look: root.look
                    size: root.look.iconLarge
                    code: root.weather.code
                    day: root.weather.isDay
                }

                Item {
                    width: root.look.iconLarge
                    height: root.look.iconGapLarge
                }

                Label {
                    anchors.right: parent.right
                    text: root.weather.words.summary(root.weather.problem, root.weather.code)
                    textStyle: root.look.fontConditionLarge
                }

                Label {
                    anchors.right: parent.right
                    text: root.weather.words.highLow(root.weather.high, root.weather.low)
                    textStyle: root.look.fontConditionLarge
                    color: Style.colorTextSecondary
                }
            }
        }

        Item {
            id: hours

            anchors.top: head.bottom
            anchors.topMargin: root.look.hoursTop
            width: parent.width
            height: hourRow.height + 2 * (root.look.hoursPaddingVertical + Style.lineWidth)

            Rectangle {
                width: parent.width
                height: Style.lineWidth
                color: root.look.colorTrack
            }

            Rectangle {
                anchors.bottom: parent.bottom
                width: parent.width
                height: Style.lineWidth
                color: root.look.colorTrack
            }

            Row {
                id: hourRow

                x: root.look.hoursPaddingHorizontal
                y: root.look.hoursPaddingVertical + Style.lineWidth
                width: parent.width - 2 * root.look.hoursPaddingHorizontal

                Repeater {
                    model: root.weather.hours.slice(0, root.look.hoursShown)

                    Column {
                        id: hour

                        required property var modelData
                        required property int index

                        width: hourRow.width / root.look.hoursShown
                        spacing: root.look.iconHourGap

                        Label {
                            anchors.horizontalCenter: parent.horizontalCenter
                            text: root.weather.words.hourName(hour.index, hour.modelData.time)
                            textStyle: root.look.fontHourLabel
                            color: Style.colorTextSecondary
                        }

                        WeatherIcon {
                            anchors.horizontalCenter: parent.horizontalCenter
                            look: root.look
                            size: root.look.iconHour
                            code: hour.modelData.code
                            day: hour.modelData.isDay
                        }

                        Label {
                            anchors.horizontalCenter: parent.horizontalCenter
                            text: root.weather.words.degrees(hour.modelData.temperature)
                            textStyle: root.look.fontHour
                        }
                    }
                }
            }
        }

        Row {
            id: tiles

            visible: root.hasExtras
            anchors.top: hours.bottom
            anchors.topMargin: root.look.tilesTop
            width: parent.width
            spacing: root.look.tileGap

            Repeater {
                model: root.weather.extras

                Rectangle {
                    id: tile

                    required property var modelData

                    width: (tiles.width - tiles.spacing * (root.weather.extras.length - 1)) / root.weather.extras.length
                    height: tileText.height + 2 * root.look.tilePaddingVertical
                    radius: root.look.tileRadius
                    color: Style.colorCardBackground

                    Column {
                        id: tileText

                        x: root.look.tilePaddingHorizontal
                        y: root.look.tilePaddingVertical
                        width: parent.width - 2 * root.look.tilePaddingHorizontal

                        Label {
                            width: parent.width
                            elide: Text.ElideRight
                            text: tile.modelData.label
                            textStyle: root.look.fontTileLabel
                            color: Style.colorTextSecondary
                        }

                        Label {
                            width: parent.width
                            elide: Text.ElideRight
                            text: tile.modelData.value
                            textStyle: root.look.fontTile
                        }
                    }
                }
            }
        }

        RowList {
            anchors.top: root.hasExtras ? tiles.bottom : hours.bottom
            anchors.topMargin: root.look.daysTopLarge
            anchors.bottom: parent.bottom
            width: parent.width
            separated: false

            Repeater {
                model: root.weather.days.slice(0, root.dayCount)

                WeatherDayRow {
                    required property var modelData
                    required property int index

                    look: root.look
                    words: root.weather.words
                    metrics: root.look.rowLarge
                    day: modelData
                    name: root.weather.words.dayName(modelData.time, tick.now)
                    rangeLow: root.range.low
                    rangeHigh: root.range.high
                    current: index === 0 ? root.weather.temperature : NaN
                }
            }
        }
    }

    Credit {
        objectName: "credit"
        anchors.right: body.right
        anchors.bottom: parent.bottom
        anchors.bottomMargin: root.look.creditBottom
        width: Math.min(implicitWidth, body.width)
        // Whatever of a source is shown names it, the air quality also without a forecast.
        text: root.weather.current === null && !root.weather.hasAir ? "" : root.weather.words.credit(root.weather.hasAir)
    }
}
