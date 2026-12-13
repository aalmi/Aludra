pragma ComponentBehavior: Bound
import QtQuick

// The waiting sign: eight strokes in a circle, from faint to full, that jump on by one stroke
// several times a second. It does not turn smoothly on purpose (a frame per step instead of sixty
// per second) and stands still while it is not to be seen.
Item {
    id: root

    property int step: 0
    readonly property real factor: Style.spinnerSize / Style.iconViewBox

    width: Style.spinnerSize
    height: Style.spinnerSize

    Timer {
        interval: Style.spinnerStep
        repeat: true
        running: root.visible
        onTriggered: root.step = (root.step + 1) % Style.spinnerStrokes
    }

    Repeater {
        model: Style.spinnerStrokes

        Item {
            id: stroke

            required property int index
            // The stroke that is full now is `step`. The ones before it fade.
            readonly property int age: (root.step - index + Style.spinnerStrokes) % Style.spinnerStrokes

            anchors.fill: parent
            rotation: index * 360 / Style.spinnerStrokes
            opacity: 1 - age * (1 - Style.spinnerFaintest) / (Style.spinnerStrokes - 1)

            Rectangle {
                x: (parent.width - width) / 2
                y: (Style.spinnerStrokeTop - Style.spinnerStroke / 2) * root.factor
                width: Style.spinnerStroke * root.factor
                height: (Style.spinnerStrokeLength + Style.spinnerStroke) * root.factor
                radius: width / 2
                color: Style.colorSpinner
            }
        }
    }
}
