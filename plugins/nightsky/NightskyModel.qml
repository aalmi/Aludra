import QtQuick

// Maps `data` of the plugin (README.md) to what card and large view show. Whatever arrives is
// foreign: every field is checked, and a missing one gives an empty value instead of an error.
// `data` names moments. Whether the card is there, what has begun and whether it reports itself
// is decided here from the clock.
QtObject {
    id: root

    property var content: null
    // The clock of whoever shows the model, in ms since 1970. It rests while its part is out of
    // view, so the moment `data` was fetched counts when that is later.
    property real clockMs: NaN

    readonly property real fetchedMs: time(content?.fetched)
    readonly property real nowMs: isNaN(clockMs) ? fetchedMs : isNaN(fetchedMs) ? clockMs : Math.max(clockMs, fetchedMs)

    // The coming night: {beginsMs, endsMs (dusk and dawn, or the darkness where the sun does not
    // cross the horizon), sunsetMs, sunriseMs (NaN without), darkFromMs, darkUntilMs, showFromMs,
    // moonPercent (NaN: unknown), moonUp: [{fromMs, untilMs}]}, null when it does not get dark.
    readonly property var night: {
        const given = record(content?.night);
        const darkFromMs = time(given.dark_from);
        const darkUntilMs = time(given.dark_until);
        if (!(darkFromMs < darkUntilMs))
            return null;
        const sunsetMs = time(given.sunset);
        const sunriseMs = time(given.sunrise);
        const moon = record(given.moon);
        return {
            "beginsMs": sunsetMs < darkFromMs ? sunsetMs : darkFromMs,
            "endsMs": sunriseMs > darkUntilMs ? sunriseMs : darkUntilMs,
            "sunsetMs": sunsetMs,
            "sunriseMs": sunriseMs,
            "darkFromMs": darkFromMs,
            "darkUntilMs": darkUntilMs,
            "showFromMs": time(given.show_from),
            "moonPercent": percent(moon.illuminated_percent),
            "moonUp": spans(moon.up)
        };
    }
    // The shower of the night: the fields of an announcement (see `announcement`) and `shower`,
    // `level` ("some", "many", "plenty"), `moonlit`, null without one.
    readonly property var meteors: {
        const given = record(content?.meteors);
        const found = announcement("meteors", given);
        if (found === null || typeof given.shower !== "string" || !["some", "many", "plenty"].includes(given.level))
            return null;
        return Object.assign(found, {
            "shower": given.shower,
            "level": given.level,
            "moonlit": given.moonlit === true
        });
    }
    // What the forecast says about aurora: {level ("unlikely", "possible", "likely"), kpMax,
    // possibleKp, likelyKp}, null without a forecast.
    readonly property var forecast: {
        const given = record(content?.aurora);
        if (!["unlikely", "possible", "likely"].includes(given.level))
            return null;
        return {
            "level": given.level,
            "kpMax": amount(given.kp_max),
            "possibleKp": amount(given.possible_kp),
            "likelyKp": amount(given.likely_kp)
        };
    }
    // Aurora that is at least possible: the fields of an announcement and those of `forecast`.
    readonly property var aurora: {
        const found = forecast === null || forecast.level === "unlikely" ? null : announcement("aurora", record(content?.aurora));
        return found === null ? null : Object.assign(found, forecast);
    }
    // What the night announces and is not over yet, the earlier first.
    readonly property var events: [meteors, aurora].filter(event => event !== null && event.untilMs > nowMs).sort((one, other) => one.fromMs - other.fromMs)
    // Clouds forecast over the announcements. NaN when nobody asked or answered.
    readonly property real cloudPercent: percent(record(content?.clouds).percent)
    readonly property bool overcast: record(content?.clouds).overcast === true
    // The forecast for aurora was asked for and is missing.
    readonly property bool forecastMissing: content?.error === "unavailable"
    // The card is there from the afternoon before until the last announcement is over, and
    // not at all under a closed sky.
    readonly property bool shown: night !== null && events.length > 0 && !overcast && !(nowMs < night.showFromMs)
    // Something begins soon or is running: the card should not wait for its turn.
    readonly property bool urgent: shown && events.some(event => nowMs >= event.alertMs)
    // The next peaks of the year after tonight's: [{shower, peakMs}].
    readonly property var upcoming: records(content?.upcoming).map(entry => ({
                "shower": entry.shower,
                "peakMs": time(entry.peak)
            })).filter(entry => typeof entry.shower === "string" && entry.peakMs > nowMs && entry.shower !== meteors?.shower)

    // What both kinds of announcement share: {kind, fromMs, untilMs, alertMs (from when the card
    // reports it), azimuth (compass degrees to look at), altitude (NaN: none named)}, null when
    // a field it cannot do without is missing.
    function announcement(kind: string, given: var): var {
        const fromMs = time(given.from);
        const untilMs = time(given.until);
        const azimuth = amount(given.azimuth_deg);
        if (!(fromMs < untilMs) || isNaN(azimuth))
            return null;
        const alertMs = time(given.alert_at);
        return {
            "kind": kind,
            "fromMs": fromMs,
            "untilMs": untilMs,
            "alertMs": isNaN(alertMs) ? fromMs : alertMs,
            "azimuth": azimuth,
            "altitude": amount(given.altitude_deg)
        };
    }

    // Whether an announcement has begun.
    function running(event: var): bool {
        return nowMs >= event.fromMs;
    }

    // Unix seconds of `data` as ms since 1970. NaN for anything that is no time.
    function time(seconds: var): real {
        return Number.isInteger(seconds) && seconds > 0 ? seconds * 1000 : NaN;
    }

    // A number of `data`. NaN for anything that is none.
    function amount(value: var): real {
        return typeof value === "number" && isFinite(value) ? value : NaN;
    }

    // A share from 0 to 100. NaN for anything else.
    function percent(value: var): real {
        const found = amount(value);
        return found >= 0 && found <= 100 ? found : NaN;
    }

    // Anything that is no object counts as an empty one.
    function record(value: var): var {
        return value !== null && typeof value === "object" && !Array.isArray(value) ? value : {};
    }

    // Anything that is not a list counts as an empty one. Entries that are no objects are left out.
    function records(value: var): var {
        return Array.isArray(value) ? value.filter(entry => entry !== null && typeof entry === "object") : [];
    }

    // Pairs of begin and end as [{fromMs, untilMs}]. What is no span is left out.
    function spans(value: var): var {
        return (Array.isArray(value) ? value : []).filter(pair => Array.isArray(pair)).map(pair => ({
                    "fromMs": time(pair[0]),
                    "untilMs": time(pair[1])
                })).filter(span => span.fromMs < span.untilMs);
    }
}
