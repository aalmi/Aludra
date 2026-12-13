import QtQuick
import Frame

// The words of "Sonne und Mond" in the language of the frame: one file per language in texts/
// (de.json is the source). The properties name the texts, so that qmllint finds a name that
// does not exist. Sentences with values are whole sentences with placeholders, forms of dates,
// times and numbers come from `Texts` of the frame.
Words {
    folder: Qt.resolvedUrl("texts")

    readonly property string title: words.title
    readonly property string sun: words.sun
    readonly property string sunrise: words.sunrise
    readonly property string sunset: words.sunset
    readonly property string moonrise: words.moonrise
    readonly property string moonset: words.moonset
    readonly property string dayLength: words.dayLength
    readonly property string missing: words.missing
    readonly property string noPlace: words.noPlace
    readonly property string polarDay: words.polarDay
    readonly property string polarNight: words.polarNight
    readonly property string noSunTimes: words.noSunTimes
    readonly property string credit: words.credit
    readonly property var phaseNames: words.phases
    // Angle moon-sun in degrees below which each phase applies.
    readonly property var phases: [[6, "new"], [84, "waxing_crescent"], [96, "first_quarter"], [174, "waxing_gibbous"], [186, "full"], [264, "waning_gibbous"], [276, "last_quarter"], [354, "waning_crescent"], [361, "new"]]
    readonly property int msPerMinute: 60000
    readonly property int minutesPerHour: 60

    // What stands instead of the times of the sun: without a place where to choose one, with
    // a place why there are none today.
    function withoutSunTimes(placeKnown: bool, polar: string): string {
        if (!placeKnown)
            return noPlace;
        return polar === "day" ? polarDay : polar === "night" ? polarNight : noSunTimes;
    }

    function phase(angle: real): string {
        return phaseNames[phases.find(entry => ((angle % 360) + 360) % 360 < entry[0])[1]];
    }

    // "04:44", or "–" for a time that does not exist today
    function time(ms: real): string {
        return isNaN(ms) ? missing : Texts.clockTime(ms);
    }

    // "04:44 – 21:33"
    function fromTo(fromMs: real, toMs: real): string {
        return text("fromTo", {
            "from": time(fromMs),
            "to": time(toMs)
        });
    }

    // "74 %"
    function percent(share: real): string {
        return Texts.percent(Math.round(share * 100), true);
    }

    // "16 Std. 49 Min."
    function duration(ms: real): string {
        const minutes = Math.round(ms / msPerMinute);
        return text("duration", {
            "hours": Math.floor(minutes / minutesPerHour),
            "minutes": minutes % minutesPerHour
        });
    }

    // "Aufgang 21:02 Uhr", "Aufgang heute keiner"
    function moonTime(ms: real, at: string, none: string): string {
        return isNaN(ms) ? words[none] : text(at, {
            "time": Texts.timeOfDayAt(ms)
        });
    }

    // "Vollmond am 30. Juni"
    function dayLine(name: string, ms: real): string {
        return text(name, {
            "date": Texts.dayMonth(ms)
        });
    }

    // The lines below the large moon. `placeKnown`: rise and set of the moon need a place.
    function moonLines(moon: var, placeKnown: bool): list<string> {
        const lines = [text("illuminated", {
                "value": Math.round(moon.illumination * 100)
            })];
        if (placeKnown) {
            lines.push(moonTime(moon.rise, "moonRiseAt", "moonRiseNone"));
            lines.push(moonTime(moon.set, "moonSetAt", "moonSetNone"));
        }
        if (!isNaN(moon.nextFull))
            lines.push(dayLine("nextFull", moon.nextFull));
        if (!isNaN(moon.nextNew))
            lines.push(dayLine("nextNew", moon.nextNew));
        return lines;
    }
}
