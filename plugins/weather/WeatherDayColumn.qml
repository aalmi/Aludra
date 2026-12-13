import QtQuick
import Frame

// One day of the forecast where the days stand side by side: name, symbol and high one below the
// other, centred. Low and bar have no room in this form.
Column {
    id: root

    required property WeatherLook look
    required property WeatherWords words
    // {time, code, low, high, lowC, highC} and the name to show ("Heute", "Do").
    required property var day
    required property string name

    spacing: look.dayColumnSpacing

    Label {
        anchors.horizontalCenter: parent.horizontalCenter
        // A name wider than its column (a language with long day names) is made smaller to fit,
        // never cut and never on the neighbour.
        scale: root.width > 0 ? Math.min(1, root.width / implicitWidth) : 1
        transformOrigin: Item.Top
        text: root.name
        textStyle: root.look.fontDayColumn
    }

    WeatherIcon {
        anchors.horizontalCenter: parent.horizontalCenter
        look: root.look
        size: root.look.rowSmall.icon
        code: root.day.code
    }

    Label {
        anchors.horizontalCenter: parent.horizontalCenter
        text: root.words.degrees(root.day.high)
        textStyle: root.look.fontDayColumn
    }
}
