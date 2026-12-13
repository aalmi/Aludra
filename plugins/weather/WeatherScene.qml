import QtQuick

// What the sky behind the weather shows now: the kind of sky for the weather code, its colours
// for the time of day (day, dawn and dusk, night), and how the wind slants rain and snow and
// drives the clouds. Everything still. WeatherSky.qml moves and draws it.
QtObject {
    id: root

    required property WeatherLook look
    required property WeatherModel weather
    // Time of the device in ms since 1970. A minute tick is enough, the colours change slowly.
    property real nowMs: 0

    readonly property var codeEntry: look.skyCodes.find(entry => weather.code >= entry[0] && weather.code <= entry[1]) ?? [0, 0, "cloudy", 0]
    readonly property string kindName: codeEntry[2]
    readonly property real strength: codeEntry[3]
    readonly property var kind: kindNamed(kindName)

    // Sunrise and sunset moved to the day of `nowMs`, so that old data still gives the right time
    // of day. NaN without.
    readonly property real dayMs: 86400000
    readonly property real dayShift: Math.round((nowMs - (weather.sunrise + weather.sunset) / 2) / dayMs) * dayMs
    readonly property real sunrise: weather.sunrise + dayShift
    readonly property real sunset: weather.sunset + dayShift
    readonly property bool knowsSun: !isNaN(sunrise) && !isNaN(sunset)
    // 1 by day, 0 by night, in between at dawn and dusk. Without sun times the flag of the data.
    readonly property real daylight: knowsSun ? Math.min(rising(sunrise), 1 - rising(sunset)) : (weather.isDay ? 1 : 0)
    // 1 at sunrise and sunset, 0 away from them.
    readonly property real twilight: knowsSun ? Math.max(near(sunrise), near(sunset)) : 0
    readonly property real dusk: twilight * kind.twilight

    readonly property var palette: look.skyPalettes[kind.palette]
    readonly property color skyTop: mix(blend(palette[2], palette[0], daylight), Qt.color(look.skyTwilight[0]), dusk)
    readonly property color skyBottom: mix(blend(palette[3], palette[1], daylight), Qt.color(look.skyTwilight[1]), dusk)
    readonly property color cloudLight: mix(mix(blend(look.skyCloudsNight[0], look.skyCloudsDay[0], daylight), Qt.color(look.skyCloudsDark[0]), kind.darkness), look.skyCloudsDusk, dusk)
    readonly property color cloudShade: mix(blend(look.skyCloudsNight[1], look.skyCloudsDay[1], daylight), Qt.color(look.skyCloudsDark[1]), kind.darkness)
    readonly property color sunGlow: mix(look.skySunGlow, look.skySunGlowLow, twilight)

    readonly property real sun: kind.sun * daylight
    readonly property real moon: kind.stars * (1 - daylight)
    readonly property real stars: kind.stars * (1 - daylight) * (1 - twilight)
    readonly property real clouds: kind.clouds
    readonly property real rain: kind.rain * strength
    readonly property real snow: kind.snow * strength
    readonly property real hail: kind.hail * strength
    readonly property real fog: kind.fog
    readonly property real lightning: kind.lightning
    // The lit side of the moon points to the sun: right while it waxes in the north, left in
    // the south of the equator.
    readonly property real moonPhase: (isNaN(weather.moonPhaseDegrees) ? 180 : weather.moonPhaseDegrees) * Math.PI / 180
    readonly property real moonSide: weather.latitude < 0 ? -1 : 1

    // Wind: 0 calm to 1 strong, and to which side it blows (+1 to the right, east as on a map).
    readonly property real windShare: isNaN(weather.windKmh) ? 0 : clamp((weather.windKmh - look.skyWindCalmKmh) / (look.skyWindStrongKmh - look.skyWindCalmKmh))
    readonly property real windSide: isNaN(weather.windFromDegrees) || Math.sin(weather.windFromDegrees * Math.PI / 180) <= 0 ? 1 : -1
    readonly property real tilt: windSide * between(look.skyTilt, windShare)
    readonly property real drift: windSide * between(look.skyDrift, windShare)

    // Changes when the picture changes in kind (not with every small step of the colours): the
    // card plays its sky again then.
    readonly property string signature: [kindName, Math.round(strength * 4), daylight >= 0.5, Math.round(tilt * 4)].join("/")

    function kindNamed(name: string): var {
        const row = look.skyKinds.find(entry => entry[0] === name) ?? look.skyKinds[0];
        return {
            "palette": row[1],
            "clouds": row[2],
            "cloudsBottom": row[3],
            "darkness": row[4],
            "sun": row[5],
            "stars": row[6],
            "twilight": row[7],
            "rain": row[8],
            "snow": row[9],
            "hail": row[10],
            "fog": row[11],
            "lightning": row[12]
        };
    }

    function clamp(share: real): real {
        return Math.max(0, Math.min(1, share));
    }

    function smooth(share: real): real {
        const t = clamp(share);
        return t * t * (3 - 2 * t);
    }

    // From 0 before `moment` to 1 after it, across dawn or dusk.
    function rising(moment: real): real {
        return smooth((nowMs - moment + look.skyTwilightMs) / (2 * look.skyTwilightMs));
    }

    function near(moment: real): real {
        return smooth(1 - Math.abs(nowMs - moment) / look.skyTwilightMs);
    }

    function between(pair: var, share: real): real {
        return pair[0] + (pair[1] - pair[0]) * share;
    }

    // Two colours of the look, given by name, mixed.
    function blend(from: string, to: string, share: real): color {
        return mix(Qt.color(from), Qt.color(to), share);
    }

    function mix(from: color, to: color, share: real): color {
        const t = clamp(share);
        return Qt.rgba(from.r + (to.r - from.r) * t, from.g + (to.g - from.g) * t, from.b + (to.b - from.b) * t, 1);
    }
}
