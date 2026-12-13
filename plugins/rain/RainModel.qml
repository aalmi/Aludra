import QtQuick

// Maps `data` of the rain radar (README.md) and its settings to what card and large view show.
// Whatever arrives is foreign: every field is checked, and a missing one gives an empty value
// instead of an error. `data` names moments. What they mean right now ("in 12 minutes") is
// decided here from the clock.
QtObject {
    id: root

    property var content: null
    property var settings: ({})
    required property RainLook look
    // The clock of whoever shows the model, in ms since 1970. It rests while its part is out of
    // view, so the moment `data` was fetched counts when that is later.
    property real clockMs: NaN

    readonly property bool onlyRain: settings?.only_rain !== false
    // Minutes ahead of the rain from which the card reports itself (default as in plugin.json).
    readonly property list<string> alertChoices: ["5", "10", "15", "30", "60"]
    readonly property int alertMin: Number(alertChoices.includes(settings?.alert_min) ? settings.alert_min : "15")

    // The coarser source: a weather model in steps of 15 minutes instead of the radar.
    readonly property bool fromModel: content?.source === "open_meteo"
    readonly property real stepMs: Number.isInteger(content?.step_min) && content.step_min > 0 ? content.step_min * 60000 : NaN
    readonly property real fetchedMs: time(content?.fetched)
    // What the values rest on: the measurement of the radar, else the moment they were fetched.
    readonly property real asOfMs: isNaN(time(content?.measured)) ? fetchedMs : time(content.measured)
    readonly property real nowMs: isNaN(clockMs) ? fetchedMs : Math.max(clockMs, fetchedMs)
    // Whether the forecast still says something about the minutes ahead.
    readonly property bool current: !isNaN(stepMs) && !isNaN(fetchedMs) && nowMs - fetchedMs <= look.staleAfterMs
    // The bars that are not over yet: [{startMs, mmH}], the one of this moment first.
    readonly property var bars: current ? records(content?.bars).map(bar => ({
                "startMs": time(bar.time),
                "mmH": rate(bar.mm_h)
            })).filter(bar => !isNaN(bar.startMs) && !isNaN(bar.mmH) && bar.startMs + stepMs > nowMs) : []
    readonly property real endMs: bars.length > 0 ? bars[bars.length - 1].startMs + stepMs : NaN
    // Heights of the bars from 0 to 1.
    readonly property var heights: bars.map(bar => share(bar.mmH))
    // The spell of rain that is falling or comes next: {startsMs, endsMs (NaN: not within the
    // hour), peakMmH}, null when the rest of the hour is dry.
    readonly property var spell: (bars.length > 0 ? records(content?.spells) : []).map(entry => ({
                "startsMs": time(entry.starts),
                "endsMs": time(entry.ends),
                "peakMmH": rate(entry.peak_mm_h)
            })).find(entry => !isNaN(entry.startsMs) && !isNaN(entry.peakMmH) && !(entry.endsMs <= nowMs)) ?? null
    // "outdated", "dry", "coming" (rain begins in `minutes`), "ending" (it rains and stops in
    // `minutes`) or "lasting" (it rains and does not stop within the hour).
    readonly property string state: {
        if (bars.length === 0)
            return "outdated";
        if (spell === null)
            return "dry";
        if (spell.startsMs > nowMs)
            return "coming";
        return isNaN(spell.endsMs) ? "lasting" : "ending";
    }
    readonly property int minutes: {
        const until = state === "coming" ? spell.startsMs : state === "ending" ? spell.endsMs : NaN;
        return isNaN(until) ? 0 : Math.max(1, Math.ceil((until - nowMs) / 60000));
    }
    readonly property bool expectsRain: spell !== null
    // Rain begins within the time the user set: the card should not wait for its turn.
    readonly property bool urgent: state === "coming" && minutes <= alertMin
    // "light", "moderate" or "heavy" by the strongest rate of the spell. "" without rain.
    readonly property string strength: {
        if (spell === null)
            return "";
        if (spell.peakMmH >= look.heavyFromMmH)
            return "heavy";
        return spell.peakMmH >= look.moderateFromMmH ? "moderate" : "light";
    }
    // Begin and end of the spell where they lie ahead, else NaN.
    readonly property real startsMs: state === "coming" ? spell.startsMs : NaN
    readonly property real endsMs: spell === null ? NaN : spell.endsMs
    readonly property real peakMmH: spell === null ? NaN : spell.peakMmH

    // How much of the full height a rate takes: the square root, so that light rain stays
    // visible beside heavy rain, and no more than all of it.
    function share(mmH: real): real {
        return Math.min(1, Math.sqrt(mmH / look.fullBarMmH));
    }

    // Unix seconds of `data` as ms since 1970. NaN for anything that is no time.
    function time(seconds: var): real {
        return Number.isInteger(seconds) && seconds > 0 ? seconds * 1000 : NaN;
    }

    // A rate in mm an hour. NaN for anything that is none.
    function rate(value: var): real {
        return typeof value === "number" && isFinite(value) && value >= 0 ? value : NaN;
    }

    // Anything that is not a list counts as an empty one. Entries that are no objects are left out.
    function records(value: var): var {
        return Array.isArray(value) ? value.filter(entry => entry !== null && typeof entry === "object") : [];
    }
}
