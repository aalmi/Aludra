pragma ComponentBehavior: Bound
import QtQuick

// Four bars for the strength of a Wi-Fi network. `strength` is 0 to 100 as the service gives it.
Item {
    id: root

    property int strength: 0
    // How many bars are lit: one to four.
    readonly property int level: 1 + Style.signalBarLevels.filter(limit => root.strength > limit).length
    readonly property real tallest: Style.signalBarHeights[Style.signalBarHeights.length - 1]

    width: Style.signalBarHeights.length * (Style.signalBarWidth + Style.signalBarGap) - Style.signalBarGap
    height: tallest

    Repeater {
        model: Style.signalBarHeights

        Rectangle {
            required property real modelData
            required property int index

            x: index * (Style.signalBarWidth + Style.signalBarGap)
            y: root.tallest - modelData
            width: Style.signalBarWidth
            height: modelData
            radius: Style.radiusSignalBar
            color: index < root.level ? Style.colorTextPrimary : Style.colorSignalOff
        }
    }
}
