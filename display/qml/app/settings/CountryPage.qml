pragma ComponentBehavior: Bound
import QtQuick
import Frame

// "Land und Region" below "Allgemein": the countries the plugins are made for or have sources in
// (`offered` of GET /api/v2/countries) with a check mark on the one of the frame, and the row
// "Anderes Land" to the full list. All names come from the service in the language of the frame.
SettingsPage {
    id: root

    property var offered: []
    property var all: []
    // "waiting", "failed" or "shown"
    property string phase: "waiting"
    property string problem: ""
    // Counts the questions for the lists: only the answer to the last one counts.
    property int requestNumber: 0
    readonly property CountryChoice choice: CountryChoice {
        host: root.host
        owner: root
    }
    // The offered ones, and the country of the frame among them even where no plugin names it,
    // so that its check mark is to be seen.
    readonly property var rows: {
        const own = all.find(country => country.code === choice.chosen);
        const missing = own !== undefined && !offered.some(country => country.code === own.code);
        return missing ? [own].concat(offered) : offered;
    }

    function show(problem: var, answer: var) {
        const listed = list => Array.isArray(list) ? list.filter(country => typeof country?.code === "string" && typeof country?.name === "string") : [];
        offered = problem === null ? listed(answer?.offered) : [];
        all = problem === null ? listed(answer?.all) : [];
        root.problem = problem ?? Texts.actionFailed;
        phase = all.length > 0 ? "shown" : "failed";
    }

    // Asks for the lists, again after a failure or in another language (the names come in it).
    function load() {
        host.client.forget(root);
        choice.drop();
        requestNumber += 1;
        const number = requestNumber;
        phase = "waiting";
        host.client.get("/api/v2/countries", (problem, answer) => {
            if (number === root.requestNumber)
                root.show(problem, answer);
        }, root);
    }

    title: Texts.countryTitle
    Component.onCompleted: load()

    Connections {
        target: root.host

        function onLanguageChanged() {
            root.load();
        }
    }

    StatusBox {
        objectName: "status"
        width: parent.width
        waiting: root.phase === "waiting"
        failed: root.phase === "failed"
        text: root.phase === "waiting" ? Texts.countryLoading : root.phase === "failed" ? root.problem : ""
    }

    Item {
        width: parent.width
        height: retry.height
        visible: root.phase === "failed"

        TextButton {
            id: retry

            objectName: "retry"
            anchors.horizontalCenter: parent.horizontalCenter
            text: Texts.countryRetry
            onTapped: root.load()
        }
    }

    ListGroup {
        objectName: "offered"
        width: parent.width

        Repeater {
            model: root.rows

            ListRow {
                id: row

                required property var modelData

                objectName: "country:" + modelData.code
                title: modelData.name
                checked: modelData.code === root.choice.chosen
                Accessible.role: Accessible.RadioButton
                Accessible.name: modelData.name
                Accessible.checkable: true
                Accessible.checked: row.checked
                Accessible.onPressAction: row.tapped()
                onTapped: root.choice.choose(modelData)
            }
        }

        ListRow {
            id: other

            objectName: "otherCountry"
            present: root.phase === "shown"
            title: Texts.countryOther
            chevron: true
            Accessible.role: Accessible.Button
            Accessible.name: Texts.countryOther
            Accessible.onPressAction: other.tapped()
            // A country chosen here and still waiting for the service no longer counts.
            onTapped: {
                root.choice.drop();
                root.host.push("CountryListPage", {
                    "countries": root.all
                });
            }
        }
    }

    ListNote {
        width: parent.width
        text: root.phase === "shown" ? Texts.countryHint : ""
    }
}
