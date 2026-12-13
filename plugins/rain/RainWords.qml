import QtQuick
import Frame

// The words of the rain radar in the language of the frame: one file per language in texts/
// (de.json is the source). The properties name the texts, so that qmllint finds a name that does
// not exist. Sentences with values are whole sentences with placeholders. Forms of times and
// numbers come from `Texts` of the frame.
Words {
    id: root

    folder: Qt.resolvedUrl("texts")

    readonly property string title: words.title
    readonly property string dry: words.dry
    readonly property string lasting: words.lasting
    readonly property string outdated: words.outdated
    // Beside the lines of the large view: from this height on rain is called so.
    readonly property string moderateMark: words.moderateMark
    readonly property string heavyMark: words.heavyMark
    readonly property string separator: words.separator
    readonly property string modelNote: words.modelNote
    // The terms of both sources ask for their names next to the data (README.md of this plugin).
    readonly property string creditRadar: words.creditRadar
    readonly property string creditModel: words.creditModel

    // The one sentence of card and large view, by the state of RainModel.
    function sentence(state: string, count: int): string {
        switch (state) {
        case "coming":
            return counted("comingIn", count, null);
        case "ending":
            return counted("endingIn", count, null);
        case "lasting":
            return lasting;
        case "dry":
            return dry;
        default:
            return outdated;
        }
    }

    // "Leichter Regen". "" without rain.
    function strength(key: string): string {
        return words.strengths[key] ?? "";
    }

    // "10:20 bis 10:50 Uhr", "ab 10:20 Uhr", "bis 10:50 Uhr". "" when neither lies ahead.
    function period(startsMs: real, endsMs: real): string {
        if (isNaN(startsMs) && isNaN(endsMs))
            return "";
        if (isNaN(endsMs))
            return text("from", {
                "time": Texts.timeOfDayAt(startsMs)
            });
        if (isNaN(startsMs))
            return text("until", {
                "time": Texts.timeOfDayAt(endsMs)
            });
        return text("between", {
            "start": Texts.clockTime(startsMs),
            "end": Texts.timeOfDayAt(endsMs)
        });
    }

    // "höchstens 2,4 mm/h". "" without rain.
    function peak(mmH: real): string {
        return isNaN(mmH) ? "" : text("peak", {
            "value": Texts.number(mmH, 1)
        });
    }

    // "Leichter Regen · 10:20 bis 10:50 Uhr · höchstens 2,4 mm/h"
    function details(strengthKey: string, startsMs: real, endsMs: real, mmH: real): string {
        return [strength(strengthKey), period(startsMs, endsMs), peak(mmH)].filter(part => part !== "").join(separator);
    }

    // "Berlin · Stand 10:00 Uhr"
    function subtitle(place: string, asOfMs: real): string {
        return [place, isNaN(asOfMs) ? "" : Texts.asOf(asOfMs)].filter(part => part !== "").join(separator);
    }

    function credit(fromModel: bool): string {
        return fromModel ? creditModel : creditRadar;
    }
}
