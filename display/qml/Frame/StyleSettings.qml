import QtQuick

// Colours, text styles and sizes of the settings sheet, the question box and the on-screen
// keyboard. Layout points.
StyleMetrics {
    readonly property color colorRowPressed: "#3a3a3c"
    readonly property color colorSidebarRowPressed: "#48484a"
    readonly property color colorSidebarLine: "#3a3a3c"
    readonly property color colorTextTertiary: "#4debebf5"
    readonly property color colorSwitchOff: "#39393d"
    readonly property color colorSwitchThumb: "#ffffff"
    readonly property color colorSegmentThumb: "#636366"
    readonly property color colorStepperPressed: "#66767680"
    readonly property color colorSliderTrack: "#48484a"
    readonly property color colorSliderFill: "#ffffff"
    readonly property color colorSignalOff: "#33ffffff"
    readonly property color colorSpinner: "#ebebf5"
    readonly property color colorKeyboardLine: "#2c2c2e"
    readonly property color colorKey: "#636366"
    readonly property color colorKeyWide: "#3a3a3c"
    readonly property color colorKeyPressed: "#aeaeb2"
    readonly property color colorKeyActionPressed: "#409cff"
    readonly property color colorKeyShiftActive: "#e5e5ea"
    readonly property color colorOnKeyShiftActive: "#000000"
    readonly property color colorKeyShadow: "#000000"
    readonly property color colorShadowSwitchThumb: "#59000000"
    readonly property color colorShadowSliderThumb: "#73000000"
    readonly property color colorTilePhotos: "#ff9f0a"
    readonly property color colorTileSlideshow: "#bf5af2"
    readonly property color colorTileDisplay: "#0a84ff"
    readonly property color colorTileWidgets: "#5e5ce6"
    readonly property color colorTileWifi: "#0a84ff"
    readonly property color colorTileGeneral: "#8e8e93"
    // A plugin that brings no drawing of its own.
    readonly property color colorTileNeutral: "#8e8e93"
    // The pills of the widget page: "Hinzufügen" in the accent, "Einrichten" in orange,
    // "Gestört" in the warning colour, each as a faint fill behind a word in full colour.
    readonly property color colorAttention: "#ff9f0a"
    readonly property color colorPillAdd: "#330a84ff"
    readonly property color colorPillAddPressed: "#590a84ff"
    readonly property color colorPillSetup: "#33ff9f0a"
    readonly property color colorPillSetupPressed: "#59ff9f0a"
    readonly property color colorPillFaulty: "#33ff453a"
    readonly property color colorPillFaultyPressed: "#59ff453a"

    readonly property real lineHeightSettings: 1.3
    readonly property real lineHeightSettingsNote: 1.38
    readonly property real letterSpacingSettings: -0.012
    readonly property var fontSettingsBody: settingsFont(16, 400)
    readonly property var fontSettingsTitle: settingsFont(16, 600)
    readonly property var fontSettingsLargeTitle: font(29, 700, -0.6, 1.2)
    readonly property var fontSettingsLargeTitleNarrow: font(32, 700, -0.6, 1.2)
    readonly property var fontSettingsSecondary: settingsFont(13, 400)
    readonly property var fontSettingsNote: settingsFont(13, 400, lineHeightSettingsNote)
    readonly property var fontSettingsRemove: settingsFont(15, 400)
    readonly property var fontSegment: settingsFont(14.5, 500)
    readonly property var fontSegmentSelected: settingsFont(14.5, 600)
    readonly property var fontStepperGlyph: settingsFont(22, 300)
    readonly property var fontPrimaryButton: settingsFont(16, 600)
    readonly property var fontStatus: settingsFont(15, 400, lineHeightBody)
    readonly property var fontStatusTitle: settingsFont(17, 600, lineHeightBody)
    readonly property var fontKey: settingsFont(20, 400)
    readonly property var fontKeyWide: settingsFont(15, 400)
    readonly property var fontKeyAction: settingsFont(16, 600)
    readonly property var fontWidgetPill: settingsFont(14, 600)
    readonly property var fontRowTag: settingsFont(12, 500)
    readonly property var fontCollapsibleHeading: settingsFont(15, 600)
    readonly property var fontPluginHeadName: settingsFont(22, 700)

    readonly property real radiusGroup: 12
    readonly property real radiusPrimaryButton: 12
    readonly property real radiusSearchField: 12
    readonly property real radiusSegment: 9
    readonly property real radiusStepper: 9
    readonly property real radiusSegmentThumb: 7
    readonly property real radiusSymbolTile: 7
    readonly property real radiusKey: 6
    readonly property real radiusSliderTrack: 3
    readonly property real radiusSignalBar: 1.5
    readonly property real radiusRowTag: 10
    readonly property real radiusPluginHeadTile: 14

    // Exactly one screen pixel, whatever the scale.
    readonly property real hairline: 1 / Device.pixelScale
    readonly property real settingsSidebarWidth: 300
    readonly property real settingsSidebarHeaderHeight: 12
    readonly property real settingsSidebarBottom: 28
    readonly property real settingsHeaderHeight: 50
    readonly property real settingsHeaderPadding: 6
    readonly property real settingsHeaderButtonPadding: 10
    readonly property real settingsBackGap: 5
    readonly property real settingsBackWidth: 11
    readonly property real settingsBackHeight: 19
    readonly property real settingsBackStroke: 2.6
    readonly property real settingsLargeTitleInset: 4
    readonly property real settingsLargeTitleBottom: 2
    readonly property real settingsLargeTitleBottomNarrow: 6
    // The small title of the list of sections shows once the list is scrolled further than this.
    readonly property real settingsTitleRevealScroll: 34
    readonly property real settingsContentMaxWidth: 620
    readonly property real settingsPagePadding: 20
    readonly property real settingsPageBottom: 36
    readonly property real settingsSidebarPadding: 16
    readonly property real settingsGroupSpacing: 22
    readonly property real settingsGroupSpacingAfterTitle: 8
    readonly property real settingsNoteSpacing: 7
    // The QR code that pairs a phone: 33 modules and the quiet zone, 8 screen pixels each on the
    // tablet (a scale of 1.42), about 5.5 cm a side.
    readonly property real settingsCodeSide: 240
    readonly property real settingsNoteInset: 16
    readonly property real settingsHeadingMinHeight: 18
    readonly property real settingsHeadingGap: 8
    readonly property real settingsRowMinHeight: 46
    readonly property real settingsSidebarRowMinHeight: 46
    readonly property real settingsRowPaddingVertical: 6
    readonly property real settingsRowPaddingHorizontal: 16
    readonly property real settingsRowSpacing: 12
    readonly property real settingsRowSubtitleGap: 1
    readonly property real settingsRowValueShare: 0.58
    readonly property real settingsSeparatorInset: 16
    readonly property real settingsSeparatorInsetWithTile: 57
    readonly property real settingsSymbolTileSize: 29
    readonly property real settingsSymbolIconSize: 19
    readonly property real settingsSymbolStroke: 1.8
    readonly property real settingsChevronWidth: 8
    readonly property real settingsChevronHeight: 14
    readonly property real settingsChevronPull: 2
    readonly property real settingsCheckSize: 17
    readonly property real settingsCheckViewBox: 20
    readonly property real settingsCheckStroke: 2.6
    readonly property real settingsLockSize: 15
    readonly property real settingsLockStroke: 1.9
    readonly property real settingsEyeSize: 22
    readonly property real switchWidth: 51
    readonly property real switchHeight: 31
    readonly property real switchThumbSize: 27
    readonly property real switchThumbInset: 2
    readonly property real switchThumbTravel: 20
    readonly property real shadowSwitchThumbOffset: 2
    readonly property real shadowSwitchThumbBlur: 5
    readonly property real segmentHeight: 32
    readonly property real segmentMinWidth: 84
    readonly property real segmentPadding: 2
    readonly property real segmentItemPadding: 12
    // Hit areas of segments and stepper fields reach this far above and below.
    readonly property real controlHitOutset: 7
    readonly property real sliderHitHeight: 44
    readonly property real sliderTrackHeight: 5
    readonly property real sliderThumbSize: 28
    readonly property real sliderEndIconSmall: 16
    readonly property real sliderEndIconLarge: 22
    readonly property real shadowSliderThumbOffset: 1
    readonly property real shadowSliderThumbBlur: 5
    readonly property real stepperButtonWidth: 48
    readonly property real stepperButtonHeight: 34
    readonly property real stepperLineInset: 8
    readonly property real stepperValueMinWidth: 58
    readonly property real stepperValueWideWidth: 96
    readonly property real inputHeight: 34
    readonly property real inputLabelWidth: 76
    readonly property real inputCursorWidth: 2
    readonly property real searchFieldTop: 14
    readonly property real searchFieldHeight: 44
    readonly property real searchFieldPadding: 12
    readonly property real searchFieldIconSize: 17
    readonly property real searchFieldIconGap: 8
    readonly property real searchFieldRing: 1.5
    readonly property real searchButtonGap: 4
    readonly property real searchButtonPadding: 12
    readonly property real primaryButtonHeight: 50
    // The widget page: chips below the search field, the pill at the end of a row, the tag
    // below its second line, and the head of the page of a plugin.
    readonly property real chipsTop: 12
    readonly property real chipHeight: 32
    readonly property real widgetPillHeight: 30
    readonly property real widgetPillPadding: 12
    readonly property real rowTagHeight: 20
    readonly property real rowTagPadding: 7
    readonly property real rowTagGap: 4
    readonly property real pluginHeadTop: 14
    readonly property real pluginHeadTileSize: 60
    readonly property real pluginHeadIconSize: 38
    readonly property real pluginHeadGap: 14
    readonly property real pluginHeadTextGap: 2
    readonly property real statusPaddingTop: 30
    readonly property real statusPaddingSide: 24
    readonly property real statusPaddingBottom: 6
    readonly property real statusSpacing: 10
    readonly property real spinnerSize: 20
    readonly property real spinnerStroke: 2.4
    readonly property int spinnerStrokes: 8
    readonly property real spinnerStrokeTop: 3.5
    readonly property real spinnerStrokeLength: 4
    readonly property real spinnerFaintest: 0.2
    readonly property real signalBarWidth: 3.5
    readonly property real signalBarGap: 2.5
    readonly property list<real> signalBarHeights: [5, 8, 11, 15]
    // A signal above these values (0 to 100) lights two, three, four bars:
    // -78, -67 and -55 dBm.
    readonly property list<int> signalBarLevels: [44, 66, 90]
    readonly property real keyHeight: 44
    readonly property real keyMaxWidth: 76
    readonly property real keyWideMaxWidth: 118
    readonly property real keyActionMaxWidth: 200
    readonly property real keySpacing: 5
    readonly property real keyRowSpacing: 6
    readonly property real keyboardPaddingTop: 7
    readonly property real keyboardPaddingSide: 5
    readonly property real keyboardPaddingBottom: 9
    readonly property real keyIconSize: 22
    readonly property real keyShadowOffset: 1
    readonly property real keyShareWide: 1.5
    readonly property real keyShareSpace: 6
    readonly property real keyShareAction: 2.6
    // The variants of a held key: after this long, in a row this far above the key,
    // each sign as wide as the key up to the largest width of a key, a frame of this width round
    // them and this much slack round the row where a finger still chooses.
    readonly property int keyVariantsDelay: 400
    readonly property real keyVariantsGap: 6
    readonly property real keyVariantsPadding: 4
    readonly property real keyVariantsSlack: 30
    readonly property real radiusKeyVariants: 10

    readonly property real opacityTextButtonPressed: 0.4
    readonly property real opacityPrimaryButtonPressed: 0.7
    readonly property real opacitySegmentPressed: 0.5
    readonly property real opacityDisabled: 0.4
    // The tile of a widget for another country: there, but in the background.
    readonly property real opacityMuted: 0.45

    // A text style of the settings: letter spacing relative to the size, narrower lines.
    function settingsFont(size: real, weight: int, lineHeight = lineHeightSettings): var {
        return font(size, weight, letterSpacingSettings * size, lineHeight);
    }
}
