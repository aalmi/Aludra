pragma ComponentBehavior: Bound
import QtQuick

// A choice among a few options as pill buttons, the chosen one filled white (the categories of
// the news, the fuels). With a width the pills run on into further rows. Like every button of a
// large view it belongs behind the controls: show it only while the frame says `controls`.
Flow {
    id: root

    // What can be chosen: [{value, label}].
    property var options: []
    property var value
    property real pillHeight: Style.roundButtonSize
    // Fill of the pills that are not chosen (on a photo: Style.colorPillOnPhoto).
    property color fill: Style.colorButtonFill
    property color fillPressed: Style.colorButtonFillPressed
    // What a screen reader calls the group of pills.
    property string label: ""

    // A pill that is not the chosen one was tapped.
    signal chosen(value: var)

    spacing: Style.pillChoiceSpacing
    Accessible.role: Accessible.Grouping
    Accessible.name: label

    Repeater {
        model: root.options

        PillButton {
            required property var modelData
            readonly property bool selected: modelData.value === root.value

            objectName: "choice:" + modelData.value
            height: root.pillHeight
            text: modelData.label
            textStyle: selected ? Style.fontPillChoiceSelected : Style.fontPillChoice
            padding: Style.pillChoicePadding
            fill: selected ? Style.colorPillSelected : root.fill
            fillPressed: selected ? Style.colorPillSelectedPressed : root.fillPressed
            textColor: selected ? Style.colorOnPillSelected : Style.colorTextPrimary
            Accessible.role: Accessible.Button
            Accessible.name: modelData.label
            Accessible.checkable: true
            Accessible.checked: selected
            onTapped: {
                if (!selected)
                    root.chosen(modelData.value);
            }
        }
    }
}
