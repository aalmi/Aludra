pragma ComponentBehavior: Bound
import QtQuick
import Frame

// The search and the chips of the widget page: which plugins pass, and the pill and the tag of
// each row. All of it is presentation. What a plugin is and where it runs comes from the service
// (`availability`, `coverage`). The words a plugin is found by are made anew only when they
// change, so a key costs one pass over the plugins (GESTALTUNG 11.3).
QtObject {
    id: root

    property var plugins: []
    property Edits edits
    property string query: ""
    // "all", "active", "off" or "setup".
    property string chip: "all"
    readonly property string needle: Texts.searchable(query.trim())
    readonly property bool filtering: needle !== "" || chip !== "all"
    // The text each plugin is found by: name, sentence, name of its group and tag.
    readonly property StableList words: StableList {
        source: {
            const found = {};
            for (const plugin of root.plugins)
                found[plugin.id] = Texts.searchable([plugin.name, plugin.summary ?? "", root.categoryName(plugin), root.tag(plugin)].join(" "));
            return found;
        }
    }
    readonly property var haystacks: words.value
    // Id -> whether the row is shown.
    readonly property var hits: {
        const found = {};
        for (const plugin of plugins)
            found[plugin.id] = passes(plugin);
        return found;
    }
    readonly property int hitCount: Object.values(hits).filter(hit => hit).length
    readonly property int hitsAway: plugins.filter(plugin => plugin.availability === "elsewhere" && hits[plugin.id]).length
    // Search or chip leave nothing to show.
    readonly property bool nothing: filtering && hitCount === 0

    function categoryName(plugin: var): string {
        return Texts.widgetCategories[plugin.category] ?? Texts.widgetCategories.other;
    }

    function passes(plugin: var): bool {
        if (needle !== "" && !(haystacks[plugin.id] ?? "").includes(needle))
            return false;
        const on = edits.pluginEnabled(plugin);
        if (chip === "active")
            return on && plugin.status !== "setup";
        if (chip === "off")
            return !on;
        return chip === "setup" ? on && plugin.status === "setup" : true;
    }

    // The pill of a row: "elsewhere" (Nicht hier), "faulty", "add", "setup" or "active". A
    // plugin that is on keeps the pill of its state where it does not run, so that it can still
    // be opened and switched off.
    function stand(plugin: var): string {
        const on = edits.pluginEnabled(plugin);
        if (!on && plugin.availability === "elsewhere")
            return "elsewhere";
        if (plugin.status === "error")
            return "faulty";
        if (!on)
            return "add";
        return plugin.status === "setup" ? "setup" : "active";
    }

    // The tag of a row, in this order as on the phone: the languages of its content, its own
    // limit, its countries, an area, otherwise "Weltweit". In "Andere Länder" where it runs.
    function tag(plugin: var): string {
        const coverage = plugin.coverage ?? {};
        const countries = (coverage.countries ?? []).map(country => country.name);
        if (plugin.availability === "elsewhere")
            return coverage.misfit === "area" || countries.length === 0 ? Texts.widgetTags.area : Texts.tagOnly(Texts.listed(countries));
        const languages = (coverage.languages ?? []).map(language => language.name);
        if (languages.length > 0)
            return Texts.tagLanguages(Texts.listed(languages));
        if (typeof coverage.note === "string" && coverage.note !== "")
            return coverage.note;
        if (countries.length > 0)
            return Texts.tagOnly(Texts.listed(countries));
        return coverage.scope === "area" ? Texts.widgetTags.area : Texts.widgetTags.worldwide;
    }
}
