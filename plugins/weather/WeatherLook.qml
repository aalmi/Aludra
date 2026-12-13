import QtQuick
import Frame

// Design values of the weather.
QtObject {
    readonly property color colorSun: "#ffd60a"
    readonly property color colorMoon: "#f2f2f7"
    readonly property color colorCloud: "#ffffff"
    readonly property color colorRain: "#64d2ff"
    readonly property color colorTrack: "#24ffffff"
    readonly property color colorDotRing: "#2c2c2e"
    // Colour of a temperature: mixed between these stops, the outermost colour beyond them.
    readonly property var temperatureStops: [[-8, "#0a84ff"], [3, "#64d2ff"], [12, "#30d158"], [20, "#ffd60a"], [28, "#ff9f0a"], [36, "#ff453a"]]

    readonly property var fontPlace: Style.font(15, 600)
    readonly property var fontTemperature: Style.font(46, 300, -1.5, 1.05)
    readonly property var fontCondition: Style.font(13, 500, 0, 1.35)
    readonly property var fontDay: Style.font(14, 500)
    readonly property var fontDayColumn: Style.font(13, 500)
    readonly property var fontPlaceLarge: Style.font(20, 600, -0.3)
    readonly property var fontTemperatureLarge: Style.font(88, 200, -4, 0.95)
    readonly property var fontConditionLarge: Style.font(18, 500, 0, 1.35)
    readonly property var fontHour: Style.font(14, 500)
    readonly property var fontHourLabel: Style.font(12.5, 500)
    readonly property var fontTile: Style.font(15, 600)
    readonly property var fontTileLabel: Style.font(12, 600)
    readonly property var fontDayLarge: Style.font(17, 500)

    readonly property real iconViewBox: 24
    readonly property real iconStroke: 1.9
    readonly property real iconSnowStroke: 2.4
    readonly property real iconFogOpacity: 0.85
    readonly property real radiusTrack: 2
    readonly property real dotRing: 2

    readonly property real placeMaxWidth: 120
    readonly property real iconSmall: 26
    readonly property real iconGap: 3
    readonly property real conditionTop: 1
    readonly property real daysTop: 10
    readonly property real daysPaddingTop: 4
    readonly property int daysWithStack: 4
    readonly property int daysMost: 7
    // One row of days in the card: height, column widths and gaps.
    readonly property var rowSmall: ({
            "font": fontDay,
            "height": 30,
            "gap": 6,
            "nameWidth": 44,
            "iconCell": 24,
            "icon": 20,
            "valueWidth": 26,
            "track": 4,
            "dot": 8
        })
    readonly property var rowLarge: ({
            "font": fontDayLarge,
            "height": 24,
            "gap": 10,
            "nameWidth": 64,
            "iconCell": 34,
            "icon": 26,
            "valueWidth": 40,
            "track": 5,
            "dot": 10
        })

    // In a bar whose cards stand side by side: the width the card asks for and the least it can
    // do with. The days then stand side by side in columns of equal width.
    readonly property real widthInRow: 200
    readonly property real minimumWidthInRow: 156
    readonly property real dayColumnGap: 4
    // How far the name of a day may shrink to fit its room.
    readonly property real nameShrinkMin: 0.6
    readonly property real dayColumnMinWidth: 26
    readonly property real dayColumnSpacing: 2
    // Place and condition need this much room between them to stand side by side.
    readonly property real headGap: 8

    readonly property real headTopLarge: 44
    readonly property real temperatureTopLarge: 2
    readonly property real iconLarge: 44
    readonly property real iconGapLarge: 4
    readonly property real hoursTop: 16
    readonly property real hoursPaddingVertical: 12
    readonly property real hoursPaddingHorizontal: 6
    readonly property int hoursShown: 8
    readonly property real iconHour: 24
    readonly property real iconHourGap: 5
    readonly property real tilesTop: 12
    readonly property real tileGap: 10
    readonly property real tileRadius: 14
    readonly property real tilePaddingVertical: 8
    readonly property real tilePaddingHorizontal: 12
    readonly property real daysTopLarge: 6
    readonly property int daysWithTiles: 6
    // The line of the sources stands in the bottom padding of the view, this far above its edge.
    readonly property real creditBottom: 8
    // How often the names of the days are looked at again ("Heute" changes at midnight).
    readonly property int clockStepMs: 60000

    // The moving sky behind card and large view (WeatherSky.qml, shaders/sky.frag). Lengths in
    // points, speeds in points per second, shares from 0 to 1.
    // The sky takes a step at most this often: 30 per second, half the rate of the display.
    readonly property int skyStepMs: 33
    // The card plays its sky this long when it comes into view or the weather changes, easing
    // in and out, and then stands still. The large view eases in and keeps moving.
    readonly property int skyPlayMs: 7000
    readonly property int skyEaseInMs: 1200
    readonly property int skyEaseOutMs: 2400
    // Share of rain and snow that stays in the still picture.
    readonly property real skyRestParticles: 0.55
    // Dawn and dusk reach this far to both sides of sunrise and sunset.
    readonly property int skyTwilightMs: 2700000
    // Every weather code as [first code, last code, kind of sky, strength of its rain or snow].
    readonly property var skyCodes: [[0, 0, "clear", 1], [1, 1, "fair", 1], [2, 2, "partly", 1], [3, 3, "cloudy", 1], [45, 48, "fog", 1], [51, 51, "drizzle", 0.6], [53, 53, "drizzle", 0.8], [55, 55, "drizzle", 1], [56, 57, "sleet", 0.6], [61, 61, "rain", 0.6], [63, 63, "rain", 0.8], [65, 65, "rain", 1], [66, 67, "sleet", 0.9], [71, 71, "snow", 0.55], [73, 73, "snow", 0.8], [75, 75, "snow", 1], [77, 77, "snow", 0.45], [80, 80, "showers", 0.6], [81, 81, "showers", 0.8], [82, 82, "showers", 1], [85, 85, "snow", 0.7], [86, 86, "snow", 1], [95, 95, "storm", 1], [96, 99, "hail", 1]]
    // Every kind of sky: palette, cloud cover (top, share kept at the bottom), how dark the
    // clouds are, sun, stars and moon, share of the colours of dawn and dusk, rain, snow, hail,
    // fog, lightning.
    readonly property var skyKinds: [["clear", "clear", 0, 0, 0, 1, 1, 1, 0, 0, 0, 0, 0], ["fair", "clear", 0.42, 0.5, 0, 1, 0.8, 1, 0, 0, 0, 0, 0], ["partly", "partly", 0.6, 0.6, 0.1, 1, 0.5, 0.8, 0, 0, 0, 0, 0], ["cloudy", "cloudy", 0.9, 0.95, 0.35, 0, 0, 0.35, 0, 0, 0, 0, 0], ["fog", "fog", 0.25, 1, 0.2, 0, 0, 0.3, 0, 0, 0, 0.55, 0], ["drizzle", "drizzle", 0.85, 0.9, 0.45, 0, 0, 0.25, 0.4, 0, 0, 0, 0], ["rain", "rain", 0.9, 0.95, 0.6, 0, 0, 0.2, 0.75, 0, 0, 0, 0], ["showers", "showers", 0.7, 0.65, 0.45, 0, 0.2, 0.5, 0.6, 0, 0, 0, 0], ["storm", "storm", 0.95, 0.95, 0.85, 0, 0, 0.15, 0.8, 0, 0, 0, 1], ["hail", "storm", 0.95, 0.95, 0.85, 0, 0, 0.15, 0.45, 0, 0.45, 0, 1], ["snow", "snow", 0.85, 0.9, 0.2, 0, 0, 0.25, 0, 0.4, 0, 0, 0], ["sleet", "snow", 0.88, 0.9, 0.4, 0, 0, 0.2, 0.4, 0.25, 0, 0, 0]]
    // Sky from top to bottom by day, then by night. Deep enough for white text in front.
    readonly property var skyPalettes: ({
            "clear": ["#1b4a89", "#3471b0", "#060a1a", "#151d3a"],
            "partly": ["#204d85", "#3d6fa5", "#090e20", "#1a223c"],
            "cloudy": ["#323b47", "#4a5460", "#111418", "#21252c"],
            "fog": ["#434b55", "#5f6771", "#15171b", "#272a30"],
            "drizzle": ["#323d4b", "#4a5664", "#0f1318", "#1f242c"],
            "rain": ["#28323f", "#414c5a", "#0b0f14", "#1a2028"],
            "showers": ["#2b4563", "#486482", "#0b111b", "#1b2432"],
            "storm": ["#1c212c", "#343946", "#090a0f", "#181a21"],
            "snow": ["#323e4e", "#4a5868", "#141a24", "#27303d"]
        })
    // Dawn and dusk, top and bottom.
    readonly property var skyTwilight: ["#2c2f5c", "#9c5a55"]
    // Clouds: lit tops and thick parts by day, by night, in a storm, and the tint of dusk.
    readonly property var skyCloudsDay: ["#8f9aa7", "#5f6a78"]
    readonly property var skyCloudsNight: ["#394050", "#1c2027"]
    readonly property var skyCloudsDark: ["#565c68", "#23272f"]
    readonly property color skyCloudsDusk: "#d9a28f"
    readonly property real skyCloudOpacity: 0.85
    // One tile of the cloud noise across the view. The far layer has smaller clouds and drifts
    // slower. Fog lies in bands of the same size, thinner at the top.
    readonly property real skyCloudTile: 640
    readonly property real skyCloudFarScale: 0.7
    // Share of the resolution of the screen the clouds are drawn at (they are soft, the sky
    // samples them smoothly). Half in each direction: a quarter of the work.
    readonly property real skyCloudResolution: 0.5
    readonly property real skyCloudFarPace: 0.55
    readonly property real skyFogPace: 0.6
    readonly property real skyFogTop: 0.45
    // Sun and moon stand here: shares of the width and of the shorter side. Their radius is a
    // share of the shorter side.
    readonly property var skyLightAt: [0.5, 0.1]
    readonly property real skySunRadius: 0.032
    readonly property real skyMoonRadius: 0.042
    readonly property color skySunGlow: "#ffd98a"
    readonly property color skySunGlowLow: "#ff9d6b"
    readonly property real skySunGlowWidth: 2.2
    readonly property real skySunRays: 0.3
    readonly property int skySunRayCount: 9
    readonly property real skySunRayReach: 9
    // Radians per second.
    readonly property real skySunRayTurn: 0.025
    readonly property real skyMoonEarthshine: 0.04
    readonly property real skyMoonGlow: 0.35
    // Stars: share of cells with one, cell size, radius, twinkle in radians per second.
    readonly property real skyStarShare: 0.22
    readonly property real skyStarCell: 22
    readonly property real skyStarRadius: 0.8
    readonly property real skyStarTwinkle: 1.1
    // Rain in three layers, far to near: [spacing of the columns, length of a streak, period
    // after which a column repeats, opacity, speed].
    readonly property var skyRain: [[8, 12, 96, 0.25, 360], [12, 17, 130, 0.36, 450], [18, 24, 170, 0.5, 540]]
    readonly property color skyRainColor: "#c6d6e8"
    // Snow in three layers, far to near: [cell size, flake radius, opacity, speed of fall].
    readonly property var skySnow: [[26, 1.2, 0.5, 18], [40, 1.9, 0.65, 28], [64, 3, 0.75, 42]]
    // Hail falls like short, bright rain: [spacing, length, period, opacity, speed].
    readonly property var skyHail: [20, 7, 150, 0.8, 320]
    // Snow drifts further with the wind than rain.
    readonly property real skySnowDrift: 1.6
    // Sideways sway of a flake (share of its cell) and how fast it sways (radians per second).
    readonly property real skySnowSway: 0.12
    readonly property real skySnowSwayRate: 1.3
    // The flakes repeat after this many cells (the offsets wrap there without a jump).
    readonly property real skySnowCells: 64
    // Wind: from calm to strong, rain and snow slant from the first to the second tilt (sideways
    // per point of fall) and clouds and fog drift from the first to the second speed.
    readonly property real skyWindCalmKmh: 5
    readonly property real skyWindStrongKmh: 50
    readonly property var skyTilt: [0.05, 0.5]
    readonly property var skyDrift: [3, 16]
    // Lightning: at most once every so many ms, with this chance. Rise and fade in ms. How much
    // it lights the clouds. Soft on purpose: the frame stands in a living room.
    readonly property int skyFlashEveryMs: 9000
    readonly property real skyFlashChance: 0.55
    readonly property int skyFlashRiseMs: 140
    readonly property int skyFlashFadeMs: 1100
    readonly property real skyFlashStrength: 0.2
    // Darker at the top and at the bottom where the text stands: [top, reach, bottom, reach].
    readonly property var skyScrim: [0.16, 0.45, 0.1, 0.3]

    function temperatureColor(degrees: real): color {
        const stops = temperatureStops;
        if (degrees <= stops[0][0])
            return stops[0][1];
        for (let i = 1; i < stops.length; i++) {
            if (degrees <= stops[i][0]) {
                const share = (degrees - stops[i - 1][0]) / (stops[i][0] - stops[i - 1][0]);
                const from = Qt.color(stops[i - 1][1]);
                const to = Qt.color(stops[i][1]);
                return Qt.rgba(from.r + (to.r - from.r) * share, from.g + (to.g - from.g) * share, from.b + (to.b - from.b) * share, 1);
            }
        }
        return stops[stops.length - 1][1];
    }
}
