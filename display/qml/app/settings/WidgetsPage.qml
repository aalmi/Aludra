pragma ComponentBehavior: Bound
import QtQuick
import Frame

// Section "Widgets" in the manner of an app store: a search field and chips that filter, the
// plugins for the country of the frame, the worldwide ones by group, and those for other
// countries in a group that is closed until tapped or searched. Below, which plugins the service
// switched off for the country or the place, and where the widgets stand.
// Which group a plugin belongs to the service says (`availability`, `category`). No plugin is
// known by name here.
SettingsPage {
    id: root

    readonly property var plugins: host.serviceState.plugins
    readonly property Edits edits: host.edits
    readonly property list<string> categories: ["time_weather", "news_money", "home", "other"]
    readonly property StableList local: StableList {
        source: root.idsWhere(plugin => plugin.availability === "local")
    }
    // The worldwide ones as [{category, ids}], groups without plugins left out.
    readonly property StableList worldwide: StableList {
        source: root.categories.map(category => ({
                    "category": category,
                    "ids": root.idsWhere(plugin => root.runsWorldwide(plugin) && root.groupOf(plugin) === category)
                })).filter(group => group.ids.length > 0)
    }
    readonly property StableList away: StableList {
        source: root.idsWhere(plugin => plugin.availability === "elsewhere")
    }
    readonly property alias filter: filter
    readonly property alias searchField: searchField
    // Whether the user opened (true) or closed (false) "Andere Länder" by hand, null while not
    // touched: once for the list at rest and once for hits, which start open again with every new
    // search and every chip (as on the phone). Kept while the page is open, never stored.
    property var openAtRest: null
    property var openForHits: null
    // "Andere Länder" holds hits: those of a search or of the chips "Aktiv" and "Einrichten",
    // under which the group shows only the plugins that are on.
    readonly property bool narrowed: filter.needle !== "" || filter.chip === "active" || filter.chip === "setup"
    readonly property bool awayOpen: narrowed ? openForHits !== false : openAtRest === true
    readonly property var chips: ["all", "active", "off", "setup"].map(value => ({
                "value": value,
                "label": Texts.widgetChips[value]
            }))

    // The note about the plugins the service switched off for the country (`reason` "country")
    // or for the place (`reason` "area"), "" without such.
    function pausedNote(reason: string): string {
        const paused = host.serviceState.context.country_paused ?? [];
        const names = paused.filter(entry => entry.reason === reason).map(entry => entry.name);
        if (names.length === 0)
            return "";
        if (reason === "area")
            return Texts.widgetsPausedArea(Texts.listed(names), names.length);
        return Texts.widgetsPausedCountry(Texts.listed(names), names.length, host.serviceState.context.country_name ?? host.country);
    }

    function idsWhere(fits: var): list<string> {
        return plugins.filter(plugin => fits(plugin)).map(plugin => plugin.id);
    }

    // A plugin of a service that names no availability counts as worldwide.
    function runsWorldwide(plugin: var): bool {
        return !["local", "elsewhere"].includes(plugin.availability);
    }

    function groupOf(plugin: var): string {
        return categories.includes(plugin.category) ? plugin.category : "other";
    }

    function toggleAway() {
        if (narrowed)
            openForHits = !awayOpen;
        else
            openAtRest = !awayOpen;
    }

    function choose(chip: string) {
        filter.chip = chip;
        openForHits = null;
    }

    function resetFilter() {
        searchField.field.clear();
        choose("all");
    }

    component PluginRows: Repeater {
        id: rows

        property bool away: false

        WidgetRow {
            required property string modelData

            pluginId: modelData
            host: root.host
            filter: root.filter
            away: rows.away
        }
    }

    title: Texts.sectionWidgets

    WidgetFilter {
        id: filter

        plugins: root.plugins
        edits: root.edits
        query: searchField.text
    }

    // A new search opens the group for its hits, whatever the user did with it before.
    Connections {
        target: filter

        property bool searched: false

        function onNeedleChanged() {
            if (!searched && filter.needle !== "")
                root.openForHits = null;
            searched = filter.needle !== "";
        }
    }

    SearchField {
        id: searchField

        objectName: "widgetSearch"
        width: parent.width
        withButton: false
        label: Texts.widgetSearchLabel
        placeholder: Texts.widgetSearchPlaceholder
    }

    PillChoice {
        objectName: "chips"
        width: parent.width
        topPadding: Style.chipsTop
        pillHeight: Style.chipHeight
        label: Texts.widgetChipsLabel
        options: root.chips
        value: filter.chip
        onChosen: value => root.choose(value)
    }

    // The number of hits, for a screen reader while search or chips narrow the list.
    Item {
        objectName: "hitCount"
        width: parent.width
        height: 0
        Accessible.role: Accessible.StaticText
        Accessible.name: filter.filtering ? Texts.widgetHits(filter.hitCount) : ""
    }

    ListNote {
        objectName: "localHeading"
        width: parent.width
        heading: true
        text: localGroup.shownCount > 0 ? Texts.widgetsForCountry(root.host.serviceState.context.country_name ?? root.host.country) : ""
    }

    ListGroup {
        id: localGroup

        objectName: "localGroup"
        width: parent.width
        gap: 0
        lineInset: Style.settingsSeparatorInsetWithTile

        PluginRows {
            model: root.local.value
        }
    }

    Repeater {
        model: root.worldwide.value

        Column {
            id: category

            required property var modelData

            width: parent.width

            ListNote {
                width: parent.width
                heading: true
                text: group.shownCount > 0 ? Texts.widgetCategories[category.modelData.category] : ""
            }

            ListGroup {
                id: group

                objectName: "group:" + category.modelData.category
                width: parent.width
                gap: 0
                lineInset: Style.settingsSeparatorInsetWithTile

                PluginRows {
                    model: category.modelData.ids
                }
            }
        }
    }

    CollapsibleGroup {
        objectName: "away"
        width: parent.width
        title: root.narrowed ? Texts.widgetsAbroadHits(filter.hitsAway) : Texts.widgetsAbroad
        count: root.narrowed ? "" : Texts.number(filter.hitsAway, 0)
        open: root.awayOpen
        shown: filter.hitsAway
        onToggled: root.toggleAway()

        PluginRows {
            model: root.away.value
            away: true
        }
    }

    ListNote {
        objectName: "pausedForCountry"
        width: parent.width
        text: filter.filtering ? "" : root.pausedNote("country")
    }

    ListNote {
        objectName: "pausedForPlace"
        width: parent.width
        text: filter.filtering ? "" : root.pausedNote("area")
    }

    StatusBox {
        objectName: "nothingFound"
        width: parent.width
        title: filter.nothing ? Texts.widgetsNothingFound : ""
    }

    Item {
        width: parent.width
        height: reset.height
        visible: filter.nothing

        TextButton {
            id: reset

            objectName: "resetFilter"
            anchors.horizontalCenter: parent.horizontalCenter
            text: Texts.widgetsReset
            onTapped: root.resetFilter()
        }
    }

    WidgetArrangement {
        width: parent.width
        visible: !filter.filtering
        host: root.host
    }
}
