import QtQuick
import Frame

// The one place that knows the shape of the weather `data` (README.md of this plugin) and turns
// it into what the card and the large view show. Times become ms since 1970. Temperatures are
// in the unit of the settings, with the Celsius value kept for the colours of the bars. What
// has passed or grown too old by the clock of the device is left out here: the data part drops
// old values only when it runs, and it does not run while the network is down.
QtObject {
    id: root

    property var content: null
    property var settings: ({})
    property var context: ({})
    // The clock of whoever shows the model (a `Tick`), in ms since 1970. Without one the clock
    // of the device. It rests while its part is out of view, so the moment the forecast was
    // fetched counts when that is later.
    property real clockMs: NaN
    readonly property WeatherWords words: WeatherWords {}

    // How long forecast and air quality may be shown after they were fetched (`MAX_AGE_S` of
    // source.py, with the reason there).
    readonly property real maxAgeMs: 3 * 3600 * 1000
    readonly property int hourMs: 3600000
    readonly property real forecastMs: time(content?.fetched?.forecast)
    readonly property real nowMs: isNaN(clockMs) ? Device.now() : isNaN(forecastMs) ? clockMs : Math.max(clockMs, forecastMs)
    readonly property bool forecastCurrent: nowMs - forecastMs < maxAgeMs
    readonly property bool airCurrent: nowMs - time(content?.fetched?.air) < maxAgeMs
    readonly property var air: airCurrent ? content?.air ?? null : null
    readonly property bool fahrenheit: settings?.unit === "fahrenheit"
    readonly property var current: forecastCurrent ? content?.current ?? null : null
    // Why there is nothing to show, as a word of the data part ("unavailable": the source has
    // failed for longer than the values may be shown, also while the data part could not say
    // so for want of a network). "" when all is well.
    readonly property string problem: !forecastCurrent ? "unavailable" : typeof content?.error === "string" ? content.error : ""
    readonly property string place: context?.place?.name ?? ""
    readonly property real temperature: shown(current?.temperature_c)
    readonly property int code: current?.code ?? -1
    readonly property bool isDay: current?.is_day ?? true
    // Wind in km/h and where it comes from (degrees clockwise from north). NaN when not known.
    readonly property real windKmh: number(current?.wind_speed_kmh)
    readonly property real windFromDegrees: number(current?.wind_direction_deg)
    // Sunrise and sunset of the day of the data in ms since 1970. NaN without (polar day and night).
    readonly property real sunrise: number(content?.sun?.rise) * 1000
    readonly property real sunset: number(content?.sun?.set) * 1000
    readonly property real moonPhaseDegrees: number(content?.moon_phase_deg)
    readonly property real latitude: number(content?.place?.lat)
    // Where the sky moves: "off", "large" (only the large view) or "everywhere" (the card plays
    // its sky briefly as well). "everywhere" is the default of plugin.json and stands in for
    // anything else. The moving sky is not measured on the device in every weather yet (README).
    readonly property string motion: ["off", "large"].includes(settings?.motion) ? settings.motion : "everywhere"
    // The days of the forecast that have not ended yet (after midnight the first one of the data
    // is yesterday until the next fetch).
    readonly property var givenDays: forecastCurrent ? records(content?.days).filter(day => !(dayStart(day.date, 1) <= nowMs)) : []
    // The forecast still begins with today: the values of "today" (UV index) still apply.
    readonly property bool todayFirst: givenDays.length > 0 && givenDays.length === records(content?.days).length
    // {time, code, low, high (unit of the settings), lowC, highC}. Today first.
    readonly property var days: givenDays.map(day => ({
                "time": dayStart(day.date, 0),
                "code": day.code ?? -1,
                "low": shown(day.min_c),
                "high": shown(day.max_c),
                "lowC": day.min_c ?? NaN,
                "highC": day.max_c ?? NaN
            }))
    readonly property real high: days.length > 0 ? days[0].high : NaN
    readonly property real low: days.length > 0 ? days[0].low : NaN
    // The hours that are not over yet, the current one first.
    readonly property var hours: (forecastCurrent ? records(content?.hours) : []).filter(hour => !((hour.time ?? 0) * 1000 + hourMs <= nowMs)).map(hour => ({
                "time": (hour.time ?? 0) * 1000,
                "temperature": shown(hour.temperature_c),
                "code": hour.code ?? -1,
                "isDay": hour.is_day ?? true
            }))
    // Whether a value of the air quality source is shown (it has to be named then).
    readonly property bool hasAir: typeof air?.european_aqi === "number" || Array.isArray(air?.pollen)
    // The additional values as {label, value}. A value the service does not have is left out.
    readonly property var extras: {
        const found = [];
        if (todayFirst && typeof content?.uv_index_max === "number")
            found.push(extra(words.uvLabel, words.uv(content.uv_index_max)));
        if (typeof air?.european_aqi === "number")
            found.push(extra(words.airLabel, words.air(air.european_aqi)));
        if (Array.isArray(air?.pollen))
            found.push(extra(words.pollenLabel, words.pollen(pollen(air.pollen))));
        return found;
    }

    // Unix seconds of `data` as ms since 1970. NaN for anything that is no time.
    function time(seconds: var): real {
        return Number.isInteger(seconds) && seconds > 0 ? seconds * 1000 : NaN;
    }

    function number(value: var): real {
        return typeof value === "number" && isFinite(value) ? value : NaN;
    }

    // A temperature of `data` (always Celsius) in the unit the settings ask for.
    function shown(celsius: var): real {
        if (typeof celsius !== "number")
            return NaN;
        return fahrenheit ? celsius * 9 / 5 + 32 : celsius;
    }

    // Midnight of a calendar day "YYYY-MM-DD" at the device, `later` days after it, in ms since
    // 1970 (the day is counted, not 24 hours: a day may have 23 or 25).
    function dayStart(date: var, later: int): real {
        const parts = /^(\d{4})-(\d{2})-(\d{2})$/.exec(typeof date === "string" ? date : "");
        return parts === null ? NaN : new Date(Number(parts[1]), Number(parts[2]) - 1, Number(parts[3]) + later).getTime();
    }

    // The kinds of pollen as {kind, value (grains per m³)}.
    function pollen(kinds: var): var {
        return records(kinds).map(kind => ({
                    "kind": kind.kind ?? "",
                    "value": kind.grains_m3 ?? 0
                }));
    }

    function extra(label: string, value: string): var {
        return {
            "label": label,
            "value": value
        };
    }

    // Lowest and highest temperature of the first `count` days and now: the span of the bars.
    function span(count: int): var {
        const shownDays = days.slice(0, count).filter(day => !isNaN(day.low) && !isNaN(day.high));
        const known = isNaN(temperature) ? [] : [temperature];
        const low = Math.min(...known, ...shownDays.map(day => day.low));
        return {
            "low": low,
            "high": Math.max(low + 1, ...known, ...shownDays.map(day => day.high))
        };
    }

    // What the service sends is not trusted: anything that is not a list counts as an empty one,
    // and entries that are not objects are left out.
    function records(value: var): var {
        return Array.isArray(value) ? value.filter(entry => entry !== null && typeof entry === "object") : [];
    }
}
