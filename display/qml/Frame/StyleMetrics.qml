import QtQuick

// Radii, distances and sizes. Layout points.
StyleFonts {
    readonly property real referenceLongSide: 900

    readonly property real radiusPhoto: 24
    readonly property real radiusLargeView: 24
    readonly property real radiusCard: 22
    readonly property real radiusNotice: 14
    readonly property real radiusDialog: 14
    readonly property real radiusBadge: 7
    readonly property real lineWidth: 1
    readonly property real minimumHitSize: 44

    readonly property real photoMargin: 10
    // The two arrangements of the stage and the one that applies.
    readonly property Arrangement arrangementLandscape: Arrangement {
        barSize: 304
        barPaddingStart: 14
        barPaddingStartWithoutHeader: 40
        barPaddingEnd: 12
        barPaddingInner: 20
        barPaddingOuter: 12
        barSpacing: 12
        stackMinSize: 120
    }
    readonly property Arrangement arrangementPortrait: Arrangement {
        barBelow: true
        barSize: 250
        barPaddingStart: 16
        barPaddingStartWithoutHeader: 52
        barPaddingEnd: 16
        barPaddingInner: 14
        barPaddingOuter: 16
        barSpacing: 14
        stackMinSize: 150
        hintCardSize: 180
        hintCardMinSize: 150
        crowdedBarStacksCards: true
    }
    readonly property Arrangement arrangement: Device.portrait ? arrangementPortrait : arrangementLandscape
    readonly property real cardPaddingVertical: 14
    readonly property real cardPaddingHorizontal: 16
    readonly property real captionInsetSide: 20
    readonly property real captionInsetBottom: 16
    // The time over the photos on the whole screen: from the edges, and before "AM" and "PM".
    readonly property real photoClockInsetSide: 24
    readonly property real photoClockInsetTop: 20
    readonly property real photoClockHalfGap: 6
    readonly property real captionSecondaryOpacity: 0.92
    readonly property real emptyPadding: 32
    readonly property real emptySpacing: 10
    readonly property real stackDotSize: 6
    readonly property real stackDotGap: 7
    // Size of the photo card along the bar, and the least when it takes the room that is left.
    readonly property real photoCardSize: 136
    readonly property real photoCardMinSize: 90
    readonly property real photoCardLabelLeft: 12
    readonly property real photoCardLabelBottom: 10
    readonly property real progressBarHeight: 3
    // A picture that fills its box is decoded this much larger than the box, so that cropping a
    // differently shaped picture does not have to enlarge it.
    readonly property real coverDecodeReserve: 1.5

    readonly property real largeViewPaddingTop: 26
    readonly property real largeViewPaddingRight: 34
    readonly property real largeViewPaddingBottom: 28
    readonly property real largeViewPaddingLeft: 30
    readonly property real largeViewButtonInset: 14
    readonly property real largeViewButtonSpacing: 8
    readonly property real largeViewDotSize: 7
    readonly property real largeViewDotInset: 10
    // The dots of the pages of a large view: a row in the middle of
    // the band of this height at the bottom of the view, which a large view with pages keeps free
    // in its middle (it is the bottom padding). With more pages than `pageDotsMost` the row shows
    // that many and the dots at an edge with more pages beyond it are smaller. A tap this far left
    // or right of the dots (and this high) turns a page.
    readonly property real pageDotsBand: largeViewPaddingBottom
    readonly property real pageDotSize: 7
    readonly property real pageDotSpacing: 9
    readonly property int pageDotsMost: 7
    readonly property real pageDotScaleOuter: 0.5
    readonly property real pageDotScaleInner: 0.75
    readonly property real pageDotsCenterBottom: pageDotsBand / 2
    readonly property real pageDotsTapRoom: 44
    readonly property real pageDotsTapHeight: 44
    readonly property real roundButtonSize: 44
    readonly property real roundButtonIconSize: 20
    readonly property real pillButtonPadding: 16
    readonly property real pillChoicePadding: 13
    readonly property real pillChoiceSpacing: 6
    readonly property real starMarkSize: 14
    readonly property real starMarkStroke: 1.5
    readonly property real chartLineWidth: 2
    // Between the plot of a chart and the names of its scales (ChartAxes).
    readonly property real chartLabelGap: 6
    // The least room between two names of the marks of a chart's axis (ChartAxes).
    readonly property real chartLabelMinGap: 12
    // The area under a line of steps (ChartArea): the strength of its colour at the top, and how
    // far its covers overlap (at most half a line, so the line hides the overlap).
    readonly property real chartAreaStrength: 0.5
    readonly property real chartAreaOverlap: 0.5
    readonly property real chartAreaLineWidth: 3
    // The point of now on a chart (ChartPin): dot, two rings of glow, bubble and its tip.
    readonly property real chartPinDot: 11
    readonly property real chartPinGlowInner: 19
    readonly property real chartPinGlowOuter: 31
    readonly property real chartPinGlowInnerStrength: 0.45
    readonly property real chartPinGlowOuterStrength: 0.2
    readonly property real chartPinBubbleGap: 20
    readonly property real chartPinBubbleHeight: 32
    readonly property real chartPinBubblePadding: 10
    readonly property real chartPinBubbleRadius: 10
    readonly property real chartPinTip: 9
    // The bars of a chart (ChartBars): a value of zero keeps a stub, so that its place stays readable.
    readonly property real chartBarSpacing: 2
    readonly property real chartBarRadius: 1.5
    readonly property real chartBarStub: 2
    // A machine-readable code (QrCode): corners of its surface, and the screen pixels a module
    // needs at least to count as readable (an assumption until tried with phones on the device).
    readonly property real codeRadius: 8
    readonly property int codeMinModulePixels: 3
    // How a sphere is lit unless its user says otherwise (Sphere). The border between the lit and
    // the unlit side lies where the light grazes the surface (offset 0) and is this soft, both as
    // the cosine of the angle to the light. The lit side shows the map as it is (gamma, gain),
    // shaded from `floor` at the border to 1 under the light along a curve with this exponent.
    // The unlit side shows this share of the map (all of a map of the night) plus a tint.
    readonly property real sphereTerminatorOffset: 0
    readonly property real sphereTerminatorSoftness: 0.2
    readonly property real sphereLitGamma: 1
    readonly property real sphereLitGain: 1
    readonly property real sphereShadeFloor: 0.35
    readonly property real sphereShadeCurve: 0.5
    readonly property vector3d sphereUnlitTint: Qt.vector3d(0, 0, 0)
    readonly property vector3d sphereUnlitShare: Qt.vector3d(0.1, 0.1, 0.1)
    readonly property vector3d sphereNightShare: Qt.vector3d(1, 1, 1)

    readonly property real controlBarButtonSize: 46
    readonly property real controlBarPadding: 5
    readonly property real controlBarSpacing: 3
    readonly property real controlBarIconSize: 21
    readonly property real controlBarOffset: 16
    // The dock (10.6): a floating pill of glass at the bottom of the photo area with round tiles.
    readonly property real dockTileSize: 58
    readonly property real dockIconSize: 32
    // Corner radius of a tile as a share of its size.
    readonly property real dockTileRadiusShare: 0.22
    readonly property real dockPadding: 10
    readonly property real dockSpacing: 14
    // The dot below the symbol of the widget that is shown: its size, its distance from the tile.
    readonly property real dockMarkSize: 3
    readonly property real dockMarkGap: 3
    readonly property real dockBorderWidth: 1
    // The line before the settings symbol: its distance from the top and the bottom of the tile.
    readonly property real dockSeparatorInset: 14
    // Distance of the dock from the bottom of the photo area (2.4 percent of 800) and of the control bar above it.
    readonly property real dockOffset: 19
    readonly property real dockGap: 12
    readonly property real iconViewBox: 24
    readonly property real iconStrokeWidth: 2

    readonly property real noticeTop: 58
    readonly property real noticeMaxWidth: 520
    readonly property real noticeMargin: 16
    readonly property real noticePaddingVertical: 11
    readonly property real noticePaddingHorizontal: 18
    readonly property real dialogWidth: 272
    readonly property real dialogButtonHeight: 46
    readonly property real dialogPaddingTop: 20
    readonly property real dialogPaddingSide: 16
    readonly property real dialogPaddingBottom: 20
    // The least room between a box that grows with its content (the question about the
    // country) and the edges of the screen.
    readonly property real dialogScreenMargin: 24
    readonly property real dialogTitleGap: 3
    readonly property real dialogFigureGap: 8
    // The countdown under the pairing code: a thin ring that empties, then the time left.
    readonly property real dialogDetailGap: 6
    readonly property real countdownRingSize: 14
    readonly property real countdownRingStroke: 2
    readonly property real countdownGap: 6
    // The two shadows of a caption on a photo and the one of "Fotos" on the photo card:
    // blur and offset downwards.
    readonly property real captionShadowBlur: 2
    readonly property real captionShadowOffset: 1
    readonly property real captionGlowBlur: 18
    readonly property real captionGlowOffset: 2
    readonly property real photoCardLabelShadowBlur: 6
    readonly property real photoCardLabelShadowOffset: 1
    // The shader of the text shadows spreads its taps so that this many lie within one standard
    // deviation, and looks at the picture behind the text in this many samples.
    readonly property real textShadowDeviationTaps: 3.2
    readonly property size textShadowGroundSamples: Qt.size(16, 8)
    // On a bright picture (luminance from .. until: not at all .. fully) the blurred text counts
    // this many times, up to this strength: white text keeps a contrast of 4.5 to 1 on white.
    readonly property real textShadowBrightFrom: 0.45
    readonly property real textShadowBrightUntil: 0.8
    readonly property real textShadowBrightGain: 14
    readonly property real textShadowBrightCap: 0.66
    readonly property real shadowFloatingOffset: 6
    readonly property real shadowFloatingBlur: 24

    readonly property real opacityCardPressed: 0.62
    readonly property real opacityControlBarDisabled: 0.3
}
