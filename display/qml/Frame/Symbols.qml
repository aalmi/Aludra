pragma Singleton
import QtQuick

// Line drawings as paths, on a 24 x 24 area unless noted.
QtObject {
    readonly property string settings: "M4 7h10M18 7h2M4 17h2M10 17h10M14 7a2 2 0 1 0 4 0a2 2 0 1 0-4 0M6 17a2 2 0 1 0 4 0a2 2 0 1 0-4 0"
    readonly property string previous: "M15 5l-7 7 7 7"
    readonly property string next: "M9 5l7 7-7 7"
    readonly property string pause: "M8 5v14M16 5v14"
    readonly property string play: "M8 5l11 7-11 7z"
    readonly property string pin: "M9 4h6l-1 6 3 3v2H7v-2l3-3zM12 15v5"
    // The four corners of the screen, pointing out and in.
    readonly property string fullscreen: "M4 9V6a2 2 0 0 1 2-2h3M15 4h3a2 2 0 0 1 2 2v3M20 15v3a2 2 0 0 1-2 2h-3M9 20H6a2 2 0 0 1-2-2v-3"
    readonly property string fullscreenLeave: "M9 4v3a2 2 0 0 1-2 2H4M20 9h-3a2 2 0 0 1-2-2V4M15 20v-3a2 2 0 0 1 2-2h3M4 15h3a2 2 0 0 1 2 2v3"
    readonly property string closeGlyph: "×"
    // The mark of a favourite (StarMark), filled.
    readonly property string star: "M12 3.5l2.6 5.4 5.9.8-4.3 4.1 1 5.9L12 16.9l-5.2 2.8 1-5.9-4.3-4.1 5.9-.8z"

    // 11 x 19
    readonly property string headerBack: "M9 2L2 9.5 9 17"
    // 8 x 14
    readonly property string rowChevron: "M1.5 1.5L7 7l-5.5 5.5"
    // 20 x 20
    readonly property string check: "M4 10.5l4 4 8-9"
    readonly property string magnifier: "M4 10.5a6.5 6.5 0 1 0 13 0a6.5 6.5 0 1 0-13 0M15.5 15.5L21 21"
    readonly property string lock: "M7.7 10.5h8.6a2.2 2.2 0 0 1 2.2 2.2v5.1a2.2 2.2 0 0 1-2.2 2.2H7.7a2.2 2.2 0 0 1-2.2-2.2v-5.1a2.2 2.2 0 0 1 2.2-2.2zM8.5 10.5V8a3.5 3.5 0 0 1 7 0v2.5"
    readonly property string hideKeyboard: "M6 9.5l6 6 6-6"
    readonly property string sunSmall: "M8 12a4 4 0 1 0 8 0a4 4 0 1 0-8 0M12 3v2.5M12 18.5V21M3 12h2.5M18.5 12H21M5.6 5.6l1.8 1.8M16.6 16.6l1.8 1.8M5.6 18.4l1.8-1.8M16.6 7.4l1.8-1.8"
    readonly property string sunLarge: "M7.6 12a4.4 4.4 0 1 0 8.8 0a4.4 4.4 0 1 0-8.8 0M12 2.5v3M12 18.5v3M2.5 12h3M18.5 12h3M5.3 5.3l2.1 2.1M16.6 16.6l2.1 2.1M5.3 18.7l2.1-2.1M16.6 7.4l2.1-2.1"
    // Own drawings for the switch that shows a password.
    readonly property string eye: "M2.5 12s3.5-6.5 9.5-6.5 9.5 6.5 9.5 6.5-3.5 6.5-9.5 6.5S2.5 12 2.5 12zM9 12a3 3 0 1 0 6 0a3 3 0 1 0-6 0"
    readonly property string eyeCrossed: "M2.5 12s3.5-6.5 9.5-6.5 9.5 6.5 9.5 6.5-3.5 6.5-9.5 6.5S2.5 12 2.5 12zM9 12a3 3 0 1 0 6 0a3 3 0 1 0-6 0M4.5 4.5l15 15"

    // Symbol tiles of the settings.
    readonly property string tilePhotos: "M6.5 5h11a3 3 0 0 1 3 3v8a3 3 0 0 1-3 3h-11a3 3 0 0 1-3-3V8a3 3 0 0 1 3-3zM7.5 10a1.5 1.5 0 1 0 3 0a1.5 1.5 0 1 0-3 0M4 17l5-4.5 3.5 3 3-2.5 4.5 4"
    readonly property string tileSlideshow: "M6.5 5h11a3 3 0 0 1 3 3v8a3 3 0 0 1-3 3h-11a3 3 0 0 1-3-3V8a3 3 0 0 1 3-3zM10.4 9.3v5.4l4.6-2.7z"
    readonly property string tileDisplay: "M8.4 12a3.6 3.6 0 1 0 7.2 0a3.6 3.6 0 1 0-7.2 0M12 3.5v2M12 18.5v2M3.5 12h2M18.5 12h2M6 6l1.4 1.4M16.6 16.6L18 18M6 18l1.4-1.4M16.6 7.4L18 6"
    readonly property string tileWidgets: "M6 4h3a2 2 0 0 1 2 2v3a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2zM15 4h3a2 2 0 0 1 2 2v3a2 2 0 0 1-2 2h-3a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2zM6 13h3a2 2 0 0 1 2 2v3a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2v-3a2 2 0 0 1 2-2zM15 13h3a2 2 0 0 1 2 2v3a2 2 0 0 1-2 2h-3a2 2 0 0 1-2-2v-3a2 2 0 0 1 2-2z"
    // The dot of the drawing is a short stroke. At the stroke width of the tiles it reads as a dot.
    readonly property string tileWifi: "M3.5 9.6a12.5 12.5 0 0 1 17 0M6.6 13a8 8 0 0 1 10.8 0M9.6 16.3a3.8 3.8 0 0 1 4.8 0M11.8 19.4h.4"
    readonly property string tileGeneral: settings
    // A plugin that brings no drawing of its own: four dots.
    readonly property string tileNeutral: "M8 8h.01M16 8h.01M8 16h.01M16 16h.01"
}
