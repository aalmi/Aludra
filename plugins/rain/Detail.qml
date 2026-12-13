import QtQuick
import Frame

// Large view of the rain radar: the sentence about the next hour, how strong the rain gets and
// from when until when, the hour as bars over the times of the day, what the values rest on and
// where they come from. A forecast of the coarser source says that it is no radar.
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
    // Set by the frame: whether the control buttons are showing.
    property bool controls: false

    readonly property RainLook look: RainLook {}
    readonly property RainWords words: RainWords {}
    readonly property RainModel rain: RainModel {
        content: root.content
        settings: root.settings
        look: root.look
        clockMs: tick.now
    }
    readonly property bool outdated: rain.state === "outdated"
    // The rates from which rain has another name, each with a line across the bars.
    readonly property var limits: [
        {
            "mmH": look.heavyFromMmH,
            "label": words.heavyMark
        },
        {
            "mmH": look.moderateFromMmH,
            "label": words.moderateMark
        }
    ]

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

            width: parent.width

            Label {
                text: root.words.title
                textStyle: Style.fontLargeTitle
            }

            Label {
                width: parent.width
                elide: Text.ElideRight
                text: root.words.subtitle(root.context?.place?.name ?? "", root.rain.asOfMs)
                textStyle: Style.fontLargeSubtitle
                color: Style.colorTextSecondary
            }
        }

        Column {
            id: lines

            anchors.top: header.bottom
            anchors.topMargin: root.look.largeBodyTop
            width: parent.width

            Label {
                width: parent.width
                wrapMode: Text.Wrap
                maximumLineCount: root.look.largeSentenceMaxLines
                elide: Text.ElideRight
                tabularDigits: false
                text: root.words.sentence(root.rain.state, root.rain.minutes)
                textStyle: root.outdated ? Style.fontLargeSubtitle : root.look.fontLargeSentence
                color: root.outdated ? Style.colorTextSecondary : Style.colorTextPrimary
            }

            Label {
                visible: text !== ""
                width: parent.width
                topPadding: root.look.largeDetailTop
                wrapMode: Text.Wrap
                text: root.words.details(root.rain.strength, root.rain.startsMs, root.rain.endsMs, root.rain.peakMmH)
                textStyle: root.look.fontLargeDetail
                color: Style.colorTextSecondary
            }
        }

        RainChart {
            id: chart

            look: root.look
            rain: root.rain
            visible: !root.outdated
            anchors.top: lines.bottom
            anchors.topMargin: root.look.largeChartTop
            width: parent.width
            // As high as the view has room for between the sentence and what stands below.
            height: Math.max(root.look.largeChartMinHeight, Math.min(root.look.largeChartMaxHeight, credit.y - y - axisHeight - note.room - root.look.largeChartBottom)) + axisHeight
            limits: root.limits
            axisStyle: root.look.fontLargeAxis
            axisTop: root.look.largeAxisTop
            withBaseline: true
            labelStepMs: root.look.axisStepMs
        }

        Label {
            id: note

            // The height the note takes below the bars, with its distance to them.
            readonly property real room: visible ? height + root.look.largeNoteTop : 0

            visible: chart.visible && root.rain.fromModel
            anchors.top: chart.bottom
            anchors.topMargin: root.look.largeNoteTop
            width: parent.width
            wrapMode: Text.Wrap
            tabularDigits: false
            text: root.words.modelNote
            textStyle: root.look.fontNote
            color: Style.colorTextSecondary
        }

        Credit {
            id: credit

            objectName: "credit"
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            width: Math.min(implicitWidth, parent.width)
            text: root.outdated ? "" : root.words.credit(root.rain.fromModel)
        }
    }
}
