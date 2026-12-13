pragma ComponentBehavior: Bound
import QtQuick
import Frame

// The list of the next collection dates: when, and which kinds of waste, each with its coloured
// dot and its name. `metrics` is WasteLook.rowSmall (card) or rowLarge (large view). In a narrow
// list the date stands above the kinds instead of beside them.
RowList {
    id: root

    required property var metrics
    // Entries of WasteModel.pickups.
    property var pickups: []
    // Today, for "Heute" and "Morgen".
    property double now: 0
    readonly property bool stacked: width < metrics.stackedBelow

    limit: metrics.limit

    Repeater {
        model: root.pickups.slice(0, root.metrics.limit)

        Item {
            id: row

            required property var modelData
            readonly property bool soon: Texts.daysAhead(modelData.time, root.now) <= 1

            implicitHeight: content.height + 2 * root.metrics.padding + Style.lineWidth

            Item {
                id: content

                anchors.verticalCenter: parent.verticalCenter
                width: parent.width
                height: root.stacked ? kinds.y + kinds.height - root.metrics.kindGapVertical : Math.max(when.y + when.height, kinds.height - root.metrics.kindGapVertical)

                // The day at its natural width, measured apart from the label that may be narrower.
                Label {
                    id: measuredWhen

                    visible: false
                    text: when.text
                    textStyle: root.metrics.fontWhen
                }

                Label {
                    id: when

                    // Beside the kinds of waste: on the baseline of the first of them.
                    anchors.left: parent.left
                    y: root.stacked ? 0 : Style.baseline(root.metrics.fontKind) - Style.baseline(root.metrics.fontWhen)
                    // Wider where a language writes the day longer, up to almost half the row.
                    width: root.stacked ? parent.width : Math.min(Math.max(root.metrics.whenWidth, measuredWhen.implicitWidth), parent.width * root.metrics.whenShareMax)
                    elide: Text.ElideRight
                    text: Texts.relativeDay(row.modelData.time, root.now)
                    textStyle: root.metrics.fontWhen
                    color: row.soon ? Style.colorTextPrimary : Style.colorTextSecondary
                }

                Flow {
                    id: kinds

                    // Anchored, not placed: in a language written from right to left the day
                    // stands right and the kinds flow from the right.
                    anchors.left: root.stacked ? parent.left : when.right
                    anchors.leftMargin: root.stacked ? 0 : root.metrics.gap
                    anchors.right: parent.right
                    y: root.stacked ? when.height + root.metrics.kindGapVertical : 0

                    Repeater {
                        model: row.modelData.kinds

                        // The gaps to the next kind are part of the item: a Flow has one spacing only.
                        Item {
                            id: kind

                            required property var modelData

                            readonly property real nameStart: root.metrics.dot + root.metrics.dotGap

                            width: Math.min(kinds.width, nameStart + name.implicitWidth + root.metrics.kindGapHorizontal)
                            height: name.height + root.metrics.kindGapVertical

                            Rectangle {
                                anchors.left: parent.left
                                anchors.verticalCenter: name.verticalCenter
                                width: root.metrics.dot
                                height: root.metrics.dot
                                radius: root.metrics.dot / 2
                                color: kind.modelData.color
                            }

                            Label {
                                id: name

                                anchors.left: parent.left
                                anchors.leftMargin: kind.nameStart
                                width: Math.min(implicitWidth, kinds.width - kind.nameStart)
                                elide: Text.ElideRight
                                text: kind.modelData.name
                                textStyle: root.metrics.fontKind
                            }
                        }
                    }
                }
            }
        }
    }
}
