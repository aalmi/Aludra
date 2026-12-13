import QtQuick
import Frame

// The words of the weather in the language of the frame: one
// file per language in texts/ (de.json is the source). The properties name the texts, so that a
// name that does not exist is found by qmllint. Values stand in whole sentences with
// placeholders. Forms of dates and numbers come from `Texts` of the frame.
Words {
    id: root

    folder: Qt.resolvedUrl("texts")

    readonly property string now: words.now
    readonly property string uvLabel: words.uvLabel
    readonly property string airLabel: words.airLabel
    readonly property string pollenLabel: words.pollenLabel
    readonly property string noPollen: words.noPollen
    // The terms of the source ask for its name next to its data (README.md of this plugin).
    readonly property string creditForecast: words.creditForecast
    readonly property string creditAir: words.creditAir
    readonly property string creditSeparator: words.creditSeparator
    // The sentences to the words of `data.error`.
    readonly property var problems: words.problems
    // Upper limits and the key of the word that applies below them. The last applies beyond.
    readonly property var uvLevels: [[3, "low"], [6, "moderate"], [8, "high"], [11, "veryHigh"], [Infinity, "extreme"]]
    readonly property var airLevels: [[20, "good"], [40, "fair"], [60, "moderate"], [80, "poor"], [100, "veryPoor"], [Infinity, "extremelyPoor"]]
    readonly property var pollenLevels: [[10, "low"], [50, "medium"], [Infinity, "high"]]
    // The WMO codes of the weather (first, last) and the key of their name.
    readonly property var conditions: [[0, 0, "clear"], [1, 1, "mostlyClear"], [2, 2, "partlyCloudy"], [3, 3, "overcast"], [45, 48, "fog"], [51, 57, "drizzle"], [61, 67, "rain"], [71, 77, "snow"], [80, 82, "showers"], [85, 86, "snowShowers"], [95, 999, "thunderstorm"]]

    // The sources of what the large view shows. The one of the air quality only with its values.
    function credit(withAir: bool): string {
        return withAir ? creditForecast + creditSeparator + creditAir : creditForecast;
    }

    // "−3°". "" for no value.
    function degrees(value: real): string {
        return isNaN(value) ? "" : text("temperature", {
            "value": Texts.number(Math.round(value), 0)
        });
    }

    // "H: 24° T: 13°". "" when the forecast has no day.
    function highLow(high: real, low: real): string {
        return isNaN(high) && isNaN(low) ? "" : text("highLow", {
            "high": degrees(high),
            "low": degrees(low)
        });
    }

    // The sentence where the condition stands: the problem if there is one, else the condition.
    function summary(problem: string, code: int): string {
        return problem === "" ? condition(code) : problems[problem] ?? problems.unavailable;
    }

    // Name of the weather for a WMO code.
    function condition(code: int): string {
        const found = conditions.find(entry => code >= entry[0] && code <= entry[1]);
        return found === undefined ? "" : words.conditions[found[2]];
    }

    // "Heute" or "Do"
    function dayName(ms: real, nowMs: real): string {
        return Texts.daysAhead(ms, nowMs) === 0 ? Texts.today : Texts.weekdayShort(ms);
    }

    // "Jetzt" for the first hour, then "11 Uhr" ("11:00", "11 AM": Texts.hourOfDay)
    function hourName(position: int, ms: real): string {
        return position === 0 ? now : Texts.hourOfDay(ms);
    }

    // The key of `levels` that applies to `value`. `inclusive` counts the limit itself as below.
    function level(levels: var, value: real, inclusive: bool): string {
        return levels.find(entry => inclusive ? value <= entry[0] : value < entry[0])[1];
    }

    // "6, hoch": the word belongs to the number that is shown, so 5.5 is "6, hoch" as well.
    function uv(index: real): string {
        const shown = Math.round(index);
        return text("uv", {
            "value": shown,
            "level": words.uvLevels[level(uvLevels, shown, false)]
        });
    }

    function air(index: real): string {
        return words.airLevels[level(airLevels, index, true)];
    }

    // "Gräser hoch +1": the strongest kind with its level, the number of further kinds.
    function pollen(kinds: var): string {
        const present = kinds.filter(kind => kind.value > 0).sort((a, b) => b.value - a.value);
        if (present.length === 0)
            return noPollen;
        return text(present.length > 1 ? "pollenMore" : "pollen", {
            "kind": words.pollenKinds[present[0].kind] ?? present[0].kind,
            "level": words.pollenLevels[level(pollenLevels, present[0].value, false)],
            "more": present.length - 1
        });
    }
}
