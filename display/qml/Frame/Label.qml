import QtQuick

// Text in the typeface of the surface. `textStyle` is one of the Style.font… values. The line box
// follows CSS rules. Arabic text gets its own typeface and runs from right to left by itself.
Text {
    id: root

    property var textStyle: Style.fontBody
    // Digits of equal width (so that changing numbers do not jump). Switch off for running text.
    property bool tabularDigits: true
    readonly property bool arabic: Style.arabicPattern.test(text)
    readonly property real lineBox: textStyle.size * textStyle.lineHeight
    readonly property real naturalLineHeight: arabic ? Style.fontNaturalLineHeightArabic : Style.fontNaturalLineHeight

    color: Style.colorTextPrimary
    // In a mirrored layout (a language written from right to left) text starts at the right
    // edge, whatever its own direction. Otherwise it follows its own direction (Arabic text
    // stands right).
    horizontalAlignment: LayoutMirroring.enabled ? Text.AlignLeft : undefined
    textFormat: Text.PlainText
    font.family: arabic ? Style.fontFamilyArabic : Style.fontFamily
    font.pixelSize: textStyle.size
    font.weight: textStyle.weight
    font.letterSpacing: textStyle.spacing
    font.features: tabularDigits ? Style.fontFeaturesKiosk : Style.fontFeaturesProse
    lineHeightMode: Text.FixedHeight
    lineHeight: lineBox
    // Qt puts the glyphs at the top of a fixed line box, CSS centres them: shift by half the difference.
    // Qt also never makes the last line lower than the font's natural height. The bottom padding takes
    // that surplus away again, so that the item is exactly `lineCount * lineBox` high.
    topPadding: (lineBox - textStyle.size * naturalLineHeight) / 2
    bottomPadding: topPadding < 0 ? topPadding : -topPadding
}
