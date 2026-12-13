import QtQuick
import Frame

// The words of "Erde jetzt" in the language of the frame: one file per language in texts/
// (de.json is the source). The properties name the texts, so that qmllint finds a name that
// does not exist. Sentences with values are whole sentences with placeholders, times come from
// `Texts` of the frame. What lies below the sun (EarthRegions) is named in a whole sentence per
// region, since languages put "over" and the region together in their own way.
Words {
    folder: Qt.resolvedUrl("texts")

    readonly property string title: words.title
    readonly property string noPlace: words.noPlace
    readonly property string credit: words.credit
    readonly property string noSet: words.noSet
    readonly property string noRise: words.noRise
    // Day, twilight and night at the place of the frame: the word of the card, the sentence of
    // the large view.
    readonly property var states: words.states
    readonly property var stateSentences: words.stateSentences
    readonly property var events: words.events
    // The sentences of the large view and the short lines of the card, by region.
    readonly property var sunAboveSentences: words.sunAbove
    readonly property var sunAboveLines: words.sunAboveShort

    // "Tag". Nothing while the state is not known
    function state(name: string): string {
        return states[name] ?? "";
    }

    // "Bei dir ist Tag"
    function stateSentence(name: string): string {
        return stateSentences[name] ?? "";
    }

    // "Die Sonne steht gerade über dem Atlantik"
    function sunAbove(region: string): string {
        return sunAboveSentences[region] ?? "";
    }

    // "Sonne über dem Atlantik"
    function sunAboveShort(region: string): string {
        return sunAboveLines[region] ?? "";
    }

    // "Untergang", the label of the card for what the sun does next
    function eventLabel(event: var): string {
        return event === null ? "" : events[event.kind];
    }

    // "21:33"
    function eventTime(event: var): string {
        return event === null ? "" : Texts.clockTime(event.at);
    }

    // "Untergang 21:33"
    function eventLine(event: var): string {
        return event === null ? "" : Texts.format(words.eventLines[event.kind], {
            "time": Texts.clockTime(event.at)
        });
    }

    // "Sonnenuntergang um 21:33 Uhr". Where the sun neither rises nor sets within two days, a
    // sentence that says which of the two it is. Nothing while the state is not known.
    function nextSentence(event: var, stateName: string): string {
        if (event !== null)
            return Texts.format(words.nextSentences[event.kind], {
                "time": Texts.timeOfDayAt(event.at)
            });
        if (stateName === "")
            return "";
        return stateName === "day" ? noSet : noRise;
    }
}
