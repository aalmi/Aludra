import QtQuick
import Frame

// Design values of the waste collection.
QtObject {
    // Colour of a kind of waste the service names no colour for.
    readonly property color colorKindFallback: "#8e8e93"
    readonly property real cardPaddingVertical: 10
    readonly property real cardPaddingHorizontal: 15
    readonly property real listTopLarge: 8
    // Space between the title of the card and its sentence while no date lies ahead (the
    // padding of a row, so that the sentence stands where the first date would).
    readonly property real cardHintTop: 5
    // How often the day names are looked at again ("Heute" changes at midnight).
    readonly property int clockStepMs: 60000
    // One row of dates: fonts, padding, width of the date column, gaps, size of the dot, most rows,
    // and the width below which the date stands above the kinds of waste instead of beside them
    // (the kinds then have room for their names).
    readonly property var rowSmall: ({
            "fontWhen": Style.font(13.5, 600),
            "fontKind": Style.font(14.5, 500),
            "padding": 5,
            "whenWidth": 84,
            "whenShareMax": 0.45,
            "gap": 8,
            "kindGapHorizontal": 10,
            "kindGapVertical": 2,
            "dot": 10,
            "dotGap": 6,
            "limit": 5,
            "stackedBelow": 190
        })
    readonly property var rowLarge: ({
            "fontWhen": Style.font(19, 600),
            "fontKind": Style.font(20, 500),
            "padding": 8,
            "whenWidth": 150,
            "whenShareMax": 0.45,
            "gap": 8,
            "kindGapHorizontal": 18,
            "kindGapVertical": 4,
            "dot": 13,
            "dotGap": 6,
            "limit": 7,
            "stackedBelow": 300
        })
}
