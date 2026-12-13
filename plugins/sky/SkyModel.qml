import QtQuick

// The one place that knows the shape of the sky `data` (README.md of this plugin).
// Times become ms since 1970. A time that does not exist becomes NaN.
QtObject {
    id: root

    property var content: null
    property var context: ({})
    // The current time, for the place of the sun on its arc.
    property double now: 0

    readonly property string place: context?.place?.name ?? ""
    // The data part had a place: the times of the moon are known, those of the sun unless the
    // sun does not rise or set today (polar day and night: `sun` is null then as well).
    readonly property bool placeKnown: typeof content?.place?.lat === "number" && typeof content?.place?.lon === "number"
    readonly property bool sunKnown: typeof content?.sun?.rise === "number" && typeof content?.sun?.set === "number"
    // "day" (the sun does not set today), "night" (it does not rise) or "".
    readonly property string polar: ["day", "night"].includes(content?.polar) ? content.polar : ""
    // South of the equator the moon is seen upside down.
    readonly property bool southern: placeKnown && content.place.lat < 0
    readonly property real sunrise: sunKnown ? content.sun.rise * 1000 : NaN
    readonly property real sunset: sunKnown ? content.sun.set * 1000 : NaN
    // Share of the day that has passed between sunrise and sunset. The sun is up between 0 and 1.
    readonly property real sunProgress: sunKnown && sunset > sunrise ? (now - sunrise) / (sunset - sunrise) : -1
    readonly property bool sunUp: sunProgress >= 0 && sunProgress <= 1
    readonly property var moon: ({
            "phaseAngle": typeof content?.moon?.phase_deg === "number" ? content.moon.phase_deg : 180,
            "illumination": typeof content?.moon?.illuminated_percent === "number" ? content.moon.illuminated_percent / 100 : 0,
            "rise": ms(content?.moon?.rise),
            "set": ms(content?.moon?.set),
            "nextFull": ms(content?.moon?.next_full),
            "nextNew": ms(content?.moon?.next_new)
        })

    function ms(seconds: var): real {
        return typeof seconds === "number" ? seconds * 1000 : NaN;
    }
}
