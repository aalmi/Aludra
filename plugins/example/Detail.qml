pragma ComponentBehavior: Bound
import QtQuick
import Frame

// Large view of the example plugin: the days to come with their dates and how far away they
// are, the chosen one marked with a star, and when the values were calculated. After a tap
// (`controls`) it offers to count in days or in weeks.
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

    readonly property ExampleLook look: ExampleLook {}
    readonly property ExampleWords words: ExampleWords {}
    readonly property ExampleModel model: ExampleModel {
        content: root.content
        settings: root.settings
    }

    // Asks the frame to change settings of this plugin (here: the unit).
    signal settingsChangeRequested(changes: var)

    Item {
        anchors.fill: parent
        anchors.topMargin: Style.largeViewPaddingTop
        anchors.rightMargin: Style.largeViewPaddingRight
        anchors.bottomMargin: Style.largeViewPaddingBottom
        anchors.leftMargin: Style.largeViewPaddingLeft

        Column {
            id: header

            width: parent.width

            Label {
                text: root.model.heading || root.words.largeTitle
                textStyle: Style.fontLargeTitle
            }

            Label {
                width: parent.width
                elide: Text.ElideRight
                text: root.words.yearLine(root.model.dayOfYear, root.model.daysInYear)
                textStyle: Style.fontLargeSubtitle
                color: Style.colorTextSecondary
            }
        }

        RowList {
            anchors.top: header.bottom
            anchors.topMargin: root.look.listTop
            anchors.bottom: footer.top
            anchors.bottomMargin: root.look.footerTop
            width: parent.width
            minimum: 1

            Repeater {
                model: root.model.upcoming.slice(0, root.look.rowsMost)

                Item {
                    id: row

                    required property var modelData

                    implicitHeight: names.height + 2 * root.look.rowPadding + Style.lineWidth

                    Column {
                        id: names

                        // Anchored, not placed: in a language written from right to left the
                        // names stand right and the count left.
                        anchors.left: parent.left
                        anchors.right: count.left
                        anchors.rightMargin: root.look.columnGap
                        anchors.verticalCenter: parent.verticalCenter

                        Item {
                            width: parent.width
                            height: name.height

                            StarMark {
                                id: star

                                visible: row.modelData.chosen
                                anchors.left: parent.left
                                anchors.verticalCenter: parent.verticalCenter
                            }

                            Label {
                                id: name

                                anchors.left: star.visible ? star.right : parent.left
                                anchors.leftMargin: star.visible ? root.look.starGap : 0
                                anchors.right: parent.right
                                elide: Text.ElideRight
                                text: row.modelData.name
                                textStyle: root.look.fontRowName
                            }
                        }

                        Label {
                            width: parent.width
                            elide: Text.ElideRight
                            text: root.words.date(row.modelData.dateMs, root.model.withWeekday)
                            textStyle: root.look.fontRowDate
                            color: Style.colorTextSecondary
                        }
                    }

                    Label {
                        id: count

                        anchors.right: parent.right
                        anchors.verticalCenter: parent.verticalCenter
                        text: root.words.distance(row.modelData.days, root.model.unit, root.look.daysPerWeek)
                        textStyle: root.look.fontRowCount
                    }
                }
            }
        }

        Item {
            id: footer

            anchors.bottom: parent.bottom
            width: parent.width
            height: root.look.footerHeight

            Label {
                anchors.left: parent.left
                anchors.verticalCenter: parent.verticalCenter
                // The whole width for the footer. The buttons take their room only while shown.
                width: parent.width - (units.visible ? root.look.footerGap + units.width : 0)
                elide: Text.ElideRight
                text: isNaN(root.model.computedMs) ? "" : Texts.asOf(root.model.computedMs)
                textStyle: root.look.fontFooter
                color: Style.colorTextSecondary
            }

            // Buttons of the view itself. Like all controls they are only there after a tap.
            Revealed {
                id: units

                anchors.right: parent.right
                width: choice.width
                height: parent.height
                shown: root.controls

                PillChoice {
                    id: choice

                    pillHeight: parent.height
                    options: Object.keys(root.words.units).map(key => ({
                                "value": key,
                                "label": root.words.units[key]
                            }))
                    value: root.model.unit
                    onChosen: value => root.settingsChangeRequested({
                            "unit": value
                        })
                }
            }
        }
    }
}
