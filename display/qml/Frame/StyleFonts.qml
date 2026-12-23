import QtQuick

// Typefaces and the text styles shared by the frame and all plugins.
StyleColors {
    readonly property string fontFamily: "Inter Variable"
    readonly property string fontFamilyArabic: "Noto Sans Arabic"
    readonly property var fontFeaturesKiosk: ({
            "tnum": 1,
            "cv11": 1
        })
    // For running text: in Qt the tabular figures of Inter also widen every hyphen.
    readonly property var fontFeaturesProse: ({
            "cv11": 1
        })
    // Natural line height of the typefaces relative to their size (ascender + descender). Used to
    // centre glyphs in a line box the way CSS does. Inter: 0.96875 + 0.24125 (as Qt reports them).
    readonly property real fontNaturalLineHeight: 1.21
    readonly property real fontAscent: 0.96875
    // Noto Sans Arabic: 1.374 + 0.738 (as Qt reports them).
    readonly property real fontNaturalLineHeightArabic: 2.112
    // Text counts as Arabic when it holds a character of these blocks.
    readonly property var arabicPattern: /[؀-ۿݐ-ݿࢠ-ࣿﭐ-﷿ﹰ-﻿]/

    readonly property real lineHeightBody: 1.4
    readonly property var fontBody: font(17, 400)
    readonly property var fontLargeTitle: font(20, 600, -0.3)
    readonly property var fontLargeSubtitle: font(17, 400)
    readonly property var fontCaptionPrimary: font(20, 600, -0.3, 1.25)
    readonly property var fontCaptionSecondary: font(14.5, 500, 0, 1.25)
    // The time over the photos on the whole screen, and the half of the day beside it.
    readonly property var fontPhotoClock: font(64, 600, -3, 0.95)
    readonly property var fontPhotoClockHalf: font(19, 600)
    readonly property var fontPhotoCardLabel: font(13, 600)
    readonly property var fontCardHint: font(14, 500, 0, 1.35)
    readonly property var fontCardLabel: font(12.5, 600)
    // The line that names a source (Credit).
    readonly property var fontCredit: font(10.5, 400)
    // The names of the scales of a chart (ChartAxes): hours and values, read from across the room.
    readonly property var fontChartLabel: font(13, 500)
    // What a bubble on a chart says (ChartPin), dark on its colour.
    readonly property var fontChartPin: font(18, 700)
    readonly property var fontEmptyTitle: font(26, 600)
    readonly property var fontEmptyText: font(17, 400)
    readonly property var fontPillButton: font(15, 500)
    readonly property var fontPillChoice: font(14.5, 500)
    readonly property var fontPillChoiceSelected: font(14.5, 600)
    readonly property var fontCloseGlyph: font(24, 300)
    readonly property var fontNotice: font(14.5, 400, 0, 1.35)
    readonly property var fontDialogTitle: font(17, 600, -0.3)
    readonly property var fontDialogText: font(13, 400, 0, 1.38)
    readonly property var fontDialogButton: font(17, 400)
    readonly property var fontDialogConfirm: font(17, 600)
    // The pairing code: read from a few steps away while it is typed on a phone.
    readonly property var fontDialogFigure: font(34, 600, 2)
    // How long the pairing code is valid still ("Gültig noch 1:45").
    readonly property var fontDialogCountdown: font(13, 500)

    // Distance from the top of a line box to the baseline of its text, for aligning texts of
    // different styles on one line.
    function baseline(textStyle: var): real {
        return textStyle.size * ((textStyle.lineHeight - fontNaturalLineHeight) / 2 + fontAscent);
    }

    // A text style: size and weight, optionally letter spacing and line height (relative to the size).
    function font(size: real, weight: int, spacing = 0, lineHeight = lineHeightBody): var {
        return {
            "size": size,
            "weight": weight,
            "spacing": spacing,
            "lineHeight": lineHeight
        };
    }
}
