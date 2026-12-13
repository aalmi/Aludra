pragma ComponentBehavior: Bound
import QtQuick
import Frame

// "Anderes Land": every country of ISO 3166 as the service names it, with a check mark on the one
// of the frame, and a search field over them with the on-screen keyboard (the page grows lower
// above the keyboard, so it hides no row). The rows are built once and only shown or left out
// while typing, so that a key costs one pass over the names and builds nothing.
SettingsPage {
    id: root

    // [{code, name}] as GET /api/v2/countries lists them under `all`, sorted by name.
    property var countries: []
    readonly property CountryChoice choice: CountryChoice {
        host: root.host
        owner: root
    }
    readonly property alias searchField: searchField
    readonly property string needle: Texts.searchable(searchField.text.trim())
    // The names as the search compares them, made once.
    readonly property var haystacks: countries.map(country => Texts.searchable(country.name))
    // Code -> whether the row is shown.
    readonly property var hits: found(needle)
    readonly property int hitCount: Object.values(hits).filter(hit => hit).length

    // A part of a name finds the country, its code only as a whole ("de", not "d").
    function found(wanted: string): var {
        const shown = {};
        countries.forEach((country, index) => shown[country.code] = haystacks[index].includes(wanted) || country.code.toLowerCase() === wanted);
        return shown;
    }

    // Back once the country is kept. A cancelled question before it leaves the list standing.
    function choose(country: var) {
        const host = root.host;
        choice.choose(country, () => host.pop());
    }

    title: Texts.countryOther
    Component.onCompleted: searchField.field.activate()

    SearchField {
        id: searchField

        objectName: "countrySearch"
        width: parent.width
        withButton: false
        label: Texts.countrySearchLabel
        placeholder: Texts.countrySearchPlaceholder
    }

    // The number of hits, for a screen reader while the search narrows the list.
    Item {
        objectName: "hitCount"
        width: parent.width
        height: 0
        Accessible.role: Accessible.StaticText
        Accessible.name: root.needle !== "" ? Texts.widgetHits(root.hitCount) : ""
    }

    StatusBox {
        objectName: "nothingFound"
        width: parent.width
        title: root.hitCount === 0 ? Texts.countryNothingFound : ""
    }

    ListGroup {
        objectName: "countries"
        width: parent.width

        Repeater {
            model: root.countries

            ListRow {
                id: row

                required property var modelData

                objectName: "country:" + modelData.code
                present: root.hits[modelData.code] === true
                title: modelData.name
                checked: modelData.code === root.choice.chosen
                Accessible.role: Accessible.RadioButton
                Accessible.name: modelData.name
                Accessible.checkable: true
                Accessible.checked: row.checked
                Accessible.onPressAction: row.tapped()
                onTapped: root.choose(modelData)
            }
        }
    }
}
