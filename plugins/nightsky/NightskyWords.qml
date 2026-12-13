import QtQuick
import Frame

// The words of the plugin in the language of the frame: one file per language in texts/ (de.json
// is the source). The properties name the texts, so that qmllint finds a name that does not
// exist: the sentences of card and large view, the names of the showers and two sentences about
// each. Sentences with values are whole sentences with placeholders. Forms of dates, times and
// numbers come from `Texts` of the frame.
Words {
    folder: Qt.resolvedUrl("texts")

    readonly property string title: words.title
    readonly property string tonight: words.tonight
    readonly property string separator: words.separator
    readonly property string sentenceSeparator: words.sentenceSeparator
    readonly property string meteorsUnnamed: words.meteorsUnnamed
    readonly property string aurora: words.aurora
    readonly property var auroraLevels: words.auroraLevels
    readonly property var auroraTitles: words.auroraTitles
    // Names of the showers by their key in `data`, and two sentences about each for the large view.
    readonly property var showers: words.showers
    readonly property var showerNotes: words.showerNotes
    // What to expect under the conditions of the night, by the level of `data`.
    readonly property var expectations: words.expectations
    readonly property string moonlit: words.moonlit
    // The eight directions of the compass, clockwise from north: where to look, and in short.
    readonly property list<string> towards: words.towards
    readonly property list<string> compass: words.compass
    readonly property string north: words.north
    readonly property string lowAuroraNote: words.lowAuroraNote
    readonly property string highAuroraNote: words.highAuroraNote
    readonly property string forecastMissing: words.forecastMissing
    readonly property string overcast: words.overcast
    readonly property string quiet: words.quiet
    readonly property string noNight: words.noNight
    readonly property string dark: words.dark
    readonly property string moon: words.moon
    readonly property string next: words.next
    readonly property string creditForecast: words.creditForecast
    readonly property string creditClouds: words.creditClouds
    readonly property int halfHourMs: 1800000
    readonly property int sectorDeg: 45
    readonly property int hoursPerHalfDay: 12

    // "Perseiden". A shower the words do not know yet is simply "Sternschnuppen".
    function shower(key: string): string {
        return showers[key] ?? meteorsUnnamed;
    }

    // "Polarlicht möglich"
    function auroraTitle(level: string): string {
        return auroraTitles[level] ?? aurora;
    }

    // What an announcement is called: "Perseiden", "Polarlicht möglich".
    function name(event: var): string {
        return event.kind === "aurora" ? auroraTitle(event.level) : shower(event.shower);
    }

    // The name for a narrow place: "Perseiden", "Polarlicht".
    function shortName(event: var): string {
        return event.kind === "aurora" ? aurora : shower(event.shower);
    }

    // The hour nearest to a moment as the country counts it: 23, or 11 where it counts twice
    // twelve hours.
    function roundHour(ms: real): int {
        const rounded = ms + halfHourMs;
        const hour = new Date(rounded).getHours();
        return Texts.dayPeriod(rounded) === "" ? hour : (hour + hoursPerHalfDay - 1) % hoursPerHalfDay + 1;
    }

    // "23 Uhr", "23:00", "11 PM": times of the sky are rough, so the nearest full hour is named.
    function hourOf(ms: real): string {
        return Texts.hourOfDay(ms + halfHourMs);
    }

    // Which of the eight directions a compass angle belongs to.
    function sector(azimuth: real): int {
        const count = towards.length;
        return ((Math.round(azimuth / sectorDeg) % count) + count) % count;
    }

    // The values of a sentence about when and where: "ab 23 Uhr" before it begins, "bis 3 Uhr"
    // while it runs.
    function whenAndWhere(event: var, running: bool, directions: var): var {
        return {
            "time": hourOf(running ? event.untilMs : event.fromMs),
            "direction": directions[sector(event.azimuth)]
        };
    }

    // The one sentence of the card: "Bester Blick ab 23 Uhr nach Nordosten",
    // "Ab 22 Uhr nach Norden schauen".
    function sentence(event: var, running: bool): string {
        const kind = event.kind === "aurora" ? "look" : "bestView";
        return text(kind + (running ? "Until" : "From"), whenAndWhere(event, running, towards));
    }

    // The same in short, for where the name already says the rest: "ab 23 Uhr · NO".
    function shortSentence(event: var, running: bool): string {
        return text(running ? "shortUntil" : "shortFrom", whenAndWhere(event, running, compass));
    }

    // For a narrow card, whose short name leaves out the level of aurora: that level on a line of
    // its own above the short sentence.
    function narrowSentence(event: var, running: bool): string {
        const level = event.kind === "aurora" ? auroraLevels[event.level] ?? "" : "";
        return (level === "" ? "" : level + "\n") + shortSentence(event, running);
    }

    // Whether a window is shorter than an hour, so that its ends round to the same hour.
    function brief(event: var): bool {
        return hourOf(event.fromMs) === hourOf(event.untilMs);
    }

    // The values of a sentence about a window: its hours and the direction to look. German says
    // "von 23 bis 3 Uhr" with the bare first hour, other languages name both whole
    // (texts/placeholders.json).
    function spanValues(event: var): var {
        return {
            "fromHour": roundHour(event.fromMs),
            "from": hourOf(event.fromMs),
            "until": hourOf(event.untilMs),
            "time": hourOf(event.fromMs),
            "direction": towards[sector(event.azimuth)]
        };
    }

    // "von 23 bis 3 Uhr". "gegen 4 Uhr" for a window shorter than that.
    function span(event: var): string {
        return text(brief(event) ? "spanAround" : "span", spanValues(event));
    }

    // The first line under a name in the large view.
    function advice(event: var): string {
        const shape = brief(event) ? "Around" : "Span";
        if (event.kind === "aurora")
            return sentences([text("look" + shape, spanValues(event)), event.level === "likely" ? highAuroraNote : lowAuroraNote]);
        return sentences([text("bestView" + shape, spanValues(event)), expectations[event.level] ?? "", event.moonlit ? moonlit : ""]);
    }

    function sentences(parts: var): string {
        return parts.filter(part => part !== "").join(sentenceSeparator);
    }

    // What stands behind an announcement: two sentences about the shower, or why this level.
    function reason(event: var): string {
        if (event.kind === "aurora")
            return text("auroraReason", {
                "forecast": Texts.number(event.kpMax, 1),
                "possible": Texts.number(event.possibleKp, 1),
                "likely": Texts.number(event.likelyKp, 1)
            });
        return showerNotes[event.shower] ?? "";
    }

    // "Polarlicht unwahrscheinlich: Kp 2,3 vorhergesagt, hier nötig etwa Kp 5,9"
    function unlikely(forecast: var): string {
        return text("auroraUnlikely", {
            "forecast": Texts.number(forecast.kpMax, 1),
            "needed": Texts.number(forecast.possibleKp, 1)
        });
    }

    // "Bewölkung in dieser Zeit: etwa 20 %"
    function cloudCover(percent: real): string {
        return text("cloudCover", {
            "value": Math.round(percent)
        });
    }

    // "Berlin · Nacht auf den 25. Juni"
    function subtitle(place: string, endsMs: real): string {
        const night = isNaN(endsMs) ? "" : text("nightOf", {
            "date": Texts.dayMonth(endsMs)
        });
        return [place, night].filter(part => part !== "").join(separator);
    }

    // "Mond · 84 %"
    function moonLabel(percent: real): string {
        return isNaN(percent) ? moon : text("moonPercent", {
            "value": Math.round(percent)
        });
    }

    // "Sonnenuntergang 20:38" below the start of the night. The time alone where the night does
    // not begin with the sunset.
    function edge(name: string, ms: real, withSun: bool): string {
        return withSun ? text(name, {
            "time": Texts.clockTime(ms)
        }) : Texts.clockTime(ms);
    }

    // The sources of what the view shows, as their terms ask.
    function credit(withForecast: bool, withClouds: bool): string {
        return [withForecast ? creditForecast : "", withClouds ? creditClouds : ""].filter(part => part !== "").join(separator);
    }
}
