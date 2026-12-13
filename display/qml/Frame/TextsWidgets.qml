import QtQuick

// The visible texts of the widget page of the settings: search, chips, groups, pills and tags,
// and the head and "Wo es läuft" of the page of a plugin. The wording is that of the page for
// phone and computer (remote/page/js/texts/<language>.json, the same keys). Country names stand
// without an article ("Für dein Land: ‹Land›"), since some names need one that a placeholder
// cannot set. Base of TextsSettings and so of the singleton Texts.
TextsCountry {
    readonly property string widgetSearchLabel: words.widgetSearchLabel
    readonly property string widgetSearchPlaceholder: words.widgetSearchPlaceholder
    readonly property string widgetChipsLabel: words.widgetChipsLabel
    readonly property var widgetChips: words.widgetChips
    readonly property var widgetPills: words.widgetPills
    readonly property var widgetCategories: words.widgetCategories
    readonly property string widgetsAbroad: words.widgetsAbroad
    readonly property string widgetsNothingFound: words.widgetsNothingFound
    readonly property string widgetsReset: words.widgetsReset
    readonly property var widgetTags: words.widgetTags
    readonly property var widgetActions: words.widgetActions
    readonly property string widgetOutsideArea: words.widgetOutsideArea
    readonly property var widgetWhere: words.widgetWhere
    // What a screen reader says of a group that opens and closes.
    readonly property string groupOpen: words.groupOpen
    readonly property string groupClosed: words.groupClosed

    // A heading with its number, for a screen reader ("Andere Länder, 2").
    function groupCount(title: string, count: string): string {
        return words.groupCount.replace("{title}", title).replace("{count}", count);
    }

    function widgetsForCountry(country: string): string {
        return format(words.widgetsForCountry, {
            "country": country
        });
    }

    function widgetsAbroadHits(count: int): string {
        return counted(words.widgetsAbroadHits, count, null);
    }

    function widgetHits(count: int): string {
        return counted(words.widgetHits, count, null);
    }

    function widgetAdd(name: string): string {
        return format(words.widgetAdd, {
            "name": name
        });
    }

    // The label of a pill that opens the page: the name and how it stands ("Uhr: Aktiv").
    function widgetOpen(name: string, standing: string): string {
        return format(words.widgetOpen, {
            "name": name,
            "standing": standing
        });
    }

    function widgetNotAvailableIn(country: string): string {
        return format(words.widgetNotAvailableIn, {
            "country": country
        });
    }

    function tagLanguages(languages: string): string {
        return words.widgetTags.languages.replace("{languages}", languages);
    }

    function tagOnly(countries: string): string {
        return words.widgetTags.only.replace("{countries}", countries);
    }

    // "‹Land›, passt", "‹Land›, nicht unterstützt" or "‹Land›, Ort außerhalb des Gebiets".
    function whereFrame(form: string, country: string): string {
        return format(words.widgetWhere[form], {
            "country": country
        });
    }

    function whereSources(count: int): string {
        return counted(words.widgetWhere.sources, count, null);
    }

    // Names as a list of the language: "Deutsch", "Deutsch und Arabisch", "A, B und C", whole
    // sentences with placeholders, so that every language joins them its own way. Each name keeps
    // its own direction.
    function listed(names: var): string {
        const kept = names.map(name => isolated(String(name)));
        const join = list => {
            if (list.length < 2)
                return list.join("");
            if (list.length === 2)
                return words.listPair.replace("{first}", list[0]).replace("{last}", list[1]);
            return words.listMore.replace("{first}", list[0]).replace("{rest}", join(list.slice(1)));
        };
        return join(kept);
    }
}
