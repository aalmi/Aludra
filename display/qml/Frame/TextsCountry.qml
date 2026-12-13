import QtQuick

// The visible texts of the country of the frame: the page "Land und Region", the question at the
// first start, the question before a change and the notes about widgets switched off for it.
// The page for phone and computer has the same keys in remote/page/js/texts/<language>.json. Country
// names stand without an article ("In deinem Land (‹Land›)"), since some names need one that a
// placeholder cannot set. Base of TextsWidgets and so of the singleton Texts.
TextsUpdate {
    // The title "Land und Region" (key `country`: `country` itself is the code of the frame).
    readonly property string countryTitle: words.country
    readonly property string countryOther: words.countryOther
    readonly property string countryHint: words.countryHint
    readonly property string countrySearchLabel: words.countrySearchLabel
    readonly property string countrySearchPlaceholder: words.countrySearchPlaceholder
    readonly property string countryNothingFound: words.countryNothingFound
    readonly property string countryLoading: words.countryLoading
    readonly property string countryRetry: words.countryRetry
    readonly property string countryQuestion: words.countryQuestion
    readonly property string countryQuestionText: words.countryQuestionText
    readonly property string countryChangeTitle: words.countryChangeTitle
    readonly property string countryChange: words.countryChange
    readonly property string countryChangeAlso: words.countryChangeAlso
    readonly property string countryUnknown: words.countryUnknown

    // `names` is already a list of the language (TextsWidgets.listed), each name isolated in
    // its own direction, so it is put in as it is (by a function: a "$" in a name stays). The forms follow the number of widgets.
    function namedFor(forms: var, names: string, count: int, country: string): string {
        return counted(forms, count, {
            "country": country
        }).replace("{names}", () => names);
    }

    // Before a change: the widgets that the new country switches off, those that come back with
    // it (none: no sentence), and what else the country decides.
    function countryChangeText(off: string, offCount: int, back: string, backCount: int): string {
        const stopping = namedFor(words.countryChangeText, off, offCount, "");
        const returning = backCount > 0 ? twoSentences(stopping, namedFor(words.countryChangeReturn, back, backCount, "")) : stopping;
        return twoSentences(returning, countryChangeAlso);
    }

    // The note on the widget page: widgets switched off because the country does not fit.
    function widgetsPausedCountry(names: string, count: int, country: string): string {
        return namedFor(words.widgetsPausedCountry, names, count, country);
    }

    // The same because the place lies outside their area.
    function widgetsPausedArea(names: string, count: int): string {
        return namedFor(words.widgetsPausedArea, names, count, "");
    }
}
