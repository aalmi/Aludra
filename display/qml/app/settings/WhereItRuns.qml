import QtQuick
import Frame

// The block "Wo es läuft" on the page of a plugin: the countries it runs in, whether the frame
// fits, the languages or the limit of its content, and its sources. All of it as the service
// names it (`coverage`, `sources`). Nothing is worked out here.
Column {
    id: root

    required property SettingsHost host
    property var plugin: null
    readonly property var coverage: plugin?.coverage ?? null
    readonly property var countries: (coverage?.countries ?? []).map(country => country.name)
    readonly property var languages: (coverage?.languages ?? []).map(language => language.name)
    readonly property string frameCountry: host.serviceState.context.country_name ?? host.country
    readonly property var sources: plugin?.sources ?? []
    // The languages themselves under "Inhalt", else the limit of the plugin.
    readonly property string content: {
        if (languages.length > 0)
            return Texts.listed(languages);
        return typeof coverage?.note === "string" ? coverage.note : "";
    }

    function where(): string {
        if (countries.length > 0)
            return Texts.listed(countries);
        return coverage?.scope === "area" ? Texts.widgetTags.area : Texts.widgetWhere.everywhere;
    }

    function fit(): string {
        if (coverage?.fits !== false)
            return Texts.whereFrame("fits", frameCountry);
        return Texts.whereFrame(coverage.misfit === "area" ? "outside" : "misfits", frameCountry);
    }

    visible: coverage !== null

    ListNote {
        width: parent.width
        heading: true
        text: Texts.widgetWhere.title
    }

    ListGroup {
        width: parent.width
        gap: 0

        ListRow {
            objectName: "whereCountries"
            title: Texts.widgetWhere.countries
            value: root.where()
            titleFirst: true
            tappable: false
        }

        ListRow {
            objectName: "whereFrame"
            title: Texts.widgetWhere.frame
            value: root.fit()
            valueColor: root.coverage?.fits === false ? Style.colorDestructive : Style.colorTextSecondary
            titleFirst: true
            tappable: false
        }

        ListRow {
            objectName: "whereContent"
            present: root.content !== ""
            title: Texts.widgetWhere.content
            value: root.content
            titleFirst: true
            tappable: false
        }

        ListRow {
            objectName: "whereSources"
            present: root.sources.length > 0
            title: Texts.whereSources(root.sources.length)
            value: Texts.listed(root.sources)
            titleFirst: true
            tappable: false
        }
    }
}
