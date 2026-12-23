import QtQuick
import Frame

// Design values of the calendar plugin. What several plugins share comes from `Style`.
QtObject {
    // The colours a calendar can have (setting `colour`), as they stand on a dark surface.
    readonly property var colors: ({
            "blue": "#0a84ff",
            "green": "#30d158",
            "orange": "#ff9f0a",
            "red": "#ff453a",
            "purple": "#bf5af2",
            "teal": "#40c8e0",
            "yellow": "#ffd60a",
            "pink": "#ff375f"
        })
    readonly property var fontFoot: Style.font(12, 400, 0, 1.25)
    readonly property var fontNote: Style.font(13, 400, 0, 1.3)

    readonly property real cardWidth: 255
    readonly property real cardMinWidth: 130
    // Up to this width of the content a row of the card puts its time below the title.
    readonly property real narrowWidth: 180
    readonly property real footTop: 4
    readonly property real hintTop: 5
    readonly property real listTop: 10
    readonly property real notesTop: 10
    // How often what has ended is taken out ("Heute" changes at midnight).
    readonly property int clockStepMs: 60000

    // One row (AppointmentRow): fonts of the day above it, the title, the quiet line and the
    // time, padding above and below, the space above a day that is not the first, the bar in
    // the colour of the calendar, and the gap between the columns. `lines`: a second line has
    // its place in every row, so that all are equally high.
    readonly property var rowCard: ({
            "fontDay": Style.font(12.5, 600, 0, 1.3),
            "fontTitle": Style.font(14, 500, -0.1, 1.25),
            "fontLine": Style.font(12.5, 400, 0, 1.25),
            "fontValue": Style.font(13, 400, 0, 1.25),
            "padding": 2.5,
            "dayTop": 5,
            "bar": 3,
            "barGap": 7,
            "gap": 8,
            "lines": false
        })
    readonly property var rowLarge: ({
            "fontDay": Style.font(15, 600, 0, 1.3),
            "fontTitle": Style.font(18, 500, -0.2, 1.25),
            "fontLine": Style.font(13.5, 400, 0, 1.3),
            "fontValue": Style.font(18, 400, -0.2, 1.25),
            "padding": 5,
            "dayTop": 12,
            "bar": 4,
            "barGap": 12,
            "gap": 18,
            "lines": true
        })
}
