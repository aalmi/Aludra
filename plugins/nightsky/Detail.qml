pragma ComponentBehavior: Bound
import QtQuick
import Frame

// Large view of the plugin: a calm overview of the coming night. The night from dusk to dawn as
// a time line with the darkness, the moon and the time to look. For every announcement its name,
// when and where to look with a small compass, and what stands behind it: two sentences about
// the shower, or why aurora counts as possible here. Below that the next showers of the year, and
// the sources of what was asked.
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

    readonly property NightskyLook look: NightskyLook {}
    readonly property NightskyWords words: NightskyWords {}
    readonly property NightskyModel sky: NightskyModel {
        content: root.content
        clockMs: tick.now
    }
    // The quiet sentences below the announcements.
    readonly property var notes: {
        const found = [];
        if (sky.night === null)
            return [words.noNight];
        if (sky.events.length === 0)
            found.push(words.quiet);
        else if (sky.overcast)
            found.push(words.overcast);
        else if (!isNaN(sky.cloudPercent))
            found.push(words.cloudCover(sky.cloudPercent));
        if (sky.forecast?.level === "unlikely")
            found.push(words.unlikely(sky.forecast));
        else if (sky.forecastMissing)
            found.push(words.forecastMissing);
        return found;
    }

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
            id: main

            width: parent.width

            Label {
                text: root.words.title
                textStyle: Style.fontLargeTitle
            }

            Label {
                width: parent.width
                elide: Text.ElideRight
                text: root.words.subtitle(root.context?.place?.name ?? "", root.sky.night?.endsMs ?? NaN)
                textStyle: Style.fontLargeSubtitle
                color: Style.colorTextSecondary
            }

            Item {
                width: parent.width
                height: timeline.implicitHeight > 0 ? root.look.largeTimelineTop : 0
            }

            NightTimeline {
                id: timeline

                objectName: "timeline"
                width: parent.width
                height: implicitHeight
                look: root.look
                words: root.words
                sky: root.sky
            }

            Repeater {
                model: root.sky.events

                Item {
                    id: entry

                    required property var modelData
                    required property int index

                    readonly property real gapAbove: index === 0 ? root.look.largeEventsTop : root.look.largeEventGap

                    width: main.width
                    height: gapAbove + Math.max(lines.height, compass.height)

                    Column {
                        id: lines

                        // Anchored, not placed: in a language written from right to left
                        // the compass stands left of the words.
                        anchors.left: parent.left
                        anchors.right: compass.left
                        anchors.rightMargin: root.look.compassLeft
                        y: entry.gapAbove

                        Label {
                            width: parent.width
                            elide: Text.ElideRight
                            text: root.words.name(entry.modelData)
                            textStyle: root.look.fontLargeName
                        }

                        Label {
                            width: parent.width
                            wrapMode: Text.Wrap
                            maximumLineCount: root.look.adviceMaxLines
                            elide: Text.ElideRight
                            tabularDigits: false
                            text: root.words.advice(entry.modelData)
                            textStyle: root.look.fontLargeAdvice
                        }

                        Label {
                            width: parent.width
                            topPadding: root.look.largeReasonTop
                            wrapMode: Text.Wrap
                            maximumLineCount: root.look.reasonMaxLines
                            elide: Text.ElideRight
                            tabularDigits: false
                            text: root.words.reason(entry.modelData)
                            textStyle: root.look.fontLargeReason
                            color: Style.colorTextSecondary
                        }
                    }

                    Compass {
                        id: compass

                        objectName: "compass"
                        anchors.right: parent.right
                        y: entry.gapAbove
                        look: root.look
                        words: root.words
                        azimuth: entry.modelData.azimuth
                    }
                }
            }

            Item {
                width: parent.width
                height: root.look.largeNotesTop
            }

            Repeater {
                model: root.notes

                Label {
                    required property string modelData

                    width: main.width
                    wrapMode: Text.Wrap
                    tabularDigits: false
                    text: modelData
                    textStyle: root.sky.events.length === 0 ? Style.fontLargeSubtitle : root.look.fontNote
                    color: Style.colorTextSecondary
                }
            }
        }

        Label {
            id: nextHeading

            visible: nextList.shownCount > 0
            anchors.top: main.bottom
            anchors.topMargin: root.look.largeNextTop
            text: root.words.next
            textStyle: Style.fontCardLabel
            color: Style.colorTextSecondary
        }

        RowList {
            id: nextList

            objectName: "next"
            anchors.top: nextHeading.bottom
            anchors.bottom: credit.top
            anchors.bottomMargin: root.look.largeNextBottom
            width: parent.width

            Repeater {
                model: root.sky.upcoming

                Item {
                    id: next

                    required property var modelData

                    width: nextList.width
                    implicitHeight: name.height + 2 * root.look.nextRowPadding

                    Label {
                        id: name

                        anchors.left: parent.left
                        anchors.right: date.left
                        anchors.rightMargin: root.look.nextColumnGap
                        anchors.verticalCenter: parent.verticalCenter
                        elide: Text.ElideRight
                        text: root.words.shower(next.modelData.shower)
                        textStyle: root.look.fontNextName
                    }

                    Label {
                        id: date

                        anchors.verticalCenter: parent.verticalCenter
                        anchors.right: parent.right
                        text: Texts.dayMonth(next.modelData.peakMs)
                        textStyle: root.look.fontNextDate
                        color: Style.colorTextSecondary
                    }
                }
            }
        }

        Credit {
            id: credit

            objectName: "credit"
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            width: Math.min(implicitWidth, parent.width)
            text: root.words.credit(root.sky.forecast !== null, !isNaN(root.sky.cloudPercent))
        }
    }
}
