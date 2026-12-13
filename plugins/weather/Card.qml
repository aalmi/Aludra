pragma ComponentBehavior: Bound
import QtQuick
import Frame

// Small weather card: place and temperature, condition, and as many days of the forecast as the
// size the frame gives allows. In a bar beside the photo the days stand one below the other
// (none, four next to a stack, seven when the card stands alone). Where the cards of the bar
// stand side by side (`inRow`) the days do too, as many as the width holds.
Card {
    id: root

    property var content: null
    property var settings: ({})
    property var context: ({})
    property string status: ""
    property string message: ""
    property bool active: false
    property QtObject session: null
    property url files
    property bool inRow: false

    // The weather has a card of its own in front of the stack.
    readonly property string placement: "fixed"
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
    readonly property real innerWidth: width - 2 * Style.cardPaddingHorizontal
    // Too narrow for place and condition side by side: the condition stands below the temperature.
    readonly property bool headStacked: Math.max(Math.min(placeLabel.implicitWidth, look.placeMaxWidth), temperatureLabel.implicitWidth) + look.headGap + condition.width > innerWidth
    readonly property real headBlock: 2 * Style.cardPaddingVertical + head.height
    readonly property real daysFrame: look.daysTop + Style.lineWidth + look.daysPaddingTop
    // Room below the head and its line.
    readonly property real daysRoom: height - headBlock - daysFrame
    // The least the card can do with: the head alone.
    readonly property real minimumHeight: headBlock
    readonly property real minimumWidth: look.minimumWidthInRow
    readonly property int daysOffered: Math.min(look.daysMost, weather.days.length)
    readonly property int rowCount: Math.floor((daysRoom + 0.5) / look.rowSmall.height)
    readonly property int columnCount: daysRoom + 0.5 < columns.height ? 0 : Math.floor((innerWidth + look.dayColumnGap) / (look.dayColumnMinWidth + look.dayColumnGap))
    readonly property int dayCount: Math.max(0, Math.min(daysOffered, inRow ? columnCount : rowCount))
    readonly property var range: weather.span(dayCount)

    implicitHeight: headBlock + daysFrame + look.daysWithStack * look.rowSmall.height
    implicitWidth: look.widthInRow

    // The names of the days ("Heute") change at midnight.
    Tick {
        id: tick

        period: root.look.clockStepMs
        active: root.active
    }

    // Plays briefly when the card comes into view or the weather changes, then stands still.
    WeatherSky {
        objectName: "sky"
        anchors.fill: parent
        visible: root.weather.current !== null
        look: root.look
        scene: root.scene
        radius: Style.radiusCard
        moving: root.active && root.weather.motion === "everywhere"
    }

    Item {
        id: head

        x: Style.cardPaddingHorizontal
        y: Style.cardPaddingVertical
        width: root.innerWidth
        height: root.headStacked ? left.height + condition.height : Math.max(left.height, condition.y + condition.height)

        // Anchored, not placed: in a language written from right to left place and temperature
        // stand right, the condition left.
        Column {
            id: left

            anchors.left: parent.left

            Label {
                id: placeLabel

                width: Math.min(implicitWidth, root.look.placeMaxWidth, root.headStacked ? head.width - icon.width - root.look.headGap : head.width)
                elide: Text.ElideRight
                text: root.weather.place
                textStyle: root.look.fontPlace
            }

            Label {
                id: temperatureLabel

                text: root.weather.words.degrees(root.weather.temperature)
                textStyle: root.look.fontTemperature
            }
        }

        WeatherIcon {
            id: icon

            anchors.right: parent.right
            y: root.look.conditionTop
            look: root.look
            size: root.look.iconSmall
            code: root.weather.code
            day: root.weather.isDay
        }

        Column {
            id: condition

            readonly property int alignment: root.headStacked ? Text.AlignLeft : Text.AlignRight

            // Beside the place at the far end, or below it at the same side. Mirrored by hand
            // for a language written from right to left (x is not mirrored).
            x: root.headStacked !== root.LayoutMirroring.enabled ? 0 : parent.width - width
            y: root.headStacked ? left.height : icon.y + icon.height + root.look.iconGap
            width: Math.max(conditionLabel.implicitWidth, highLow.implicitWidth)

            Label {
                id: conditionLabel

                width: parent.width
                horizontalAlignment: condition.alignment
                text: root.weather.words.summary(root.weather.problem, root.weather.code)
                textStyle: root.look.fontCondition
            }

            Label {
                id: highLow

                width: parent.width
                horizontalAlignment: condition.alignment
                text: root.weather.words.highLow(root.weather.high, root.weather.low)
                textStyle: root.look.fontCondition
                color: Style.colorTextSecondary
            }
        }
    }

    Rectangle {
        visible: root.dayCount > 0
        x: head.x
        y: root.headBlock - Style.cardPaddingVertical + root.look.daysTop
        width: head.width
        height: Style.lineWidth
        color: Style.colorCardLineStrong
    }

    RowList {
        visible: !root.inRow && root.dayCount > 0
        x: head.x
        y: root.headBlock - Style.cardPaddingVertical + root.daysFrame
        width: head.width
        height: root.height - y - Style.cardPaddingVertical
        separated: false

        Repeater {
            model: root.inRow ? [] : root.weather.days.slice(0, root.dayCount)

            WeatherDayRow {
                required property var modelData
                required property int index

                look: root.look
                words: root.weather.words
                metrics: root.look.rowSmall
                day: modelData
                name: root.weather.words.dayName(modelData.time, tick.now)
                rangeLow: root.range.low
                rangeHigh: root.range.high
                current: index === 0 ? root.weather.temperature : NaN
            }
        }
    }

    // The days side by side, at half height of the room below the line.
    Row {
        id: columns

        // One column decides the height, so that it is known before the first day is there.
        height: 2 * root.look.fontDayColumn.size * root.look.fontDayColumn.lineHeight + root.look.rowSmall.icon + 2 * root.look.dayColumnSpacing
        visible: root.inRow && root.dayCount > 0
        x: head.x
        y: root.headBlock - Style.cardPaddingVertical + root.daysFrame + (root.daysRoom - height) / 2
        spacing: root.look.dayColumnGap

        Repeater {
            model: root.inRow ? root.weather.days.slice(0, root.dayCount) : []

            WeatherDayColumn {
                required property var modelData

                width: (root.innerWidth - columns.spacing * (root.dayCount - 1)) / root.dayCount
                look: root.look
                words: root.weather.words
                day: modelData
                name: root.weather.words.dayName(modelData.time, tick.now)
            }
        }
    }
}
