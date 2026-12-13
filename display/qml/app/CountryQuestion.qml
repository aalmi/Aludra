pragma ComponentBehavior: Bound
import QtQuick
import Frame
import "Http.js" as Http

// The choice of the country at the first start, after the language: a box like the question
// about the language with the countries the plugins are made for (`offered` of GET
// /api/v2/countries). The suggestion of the service stands first, in bold, and has the focus. A
// tap on a country answers at once, unless the service says that widgets would be switched off
// there (GET /api/v2/countries/<code>/effect): then it asks first, as the settings do. A failed
// question for that is told in a box and changes nothing. "Anderes Land" leads to the full list in the
// settings (with the keyboard there), the box waits behind them. The service asks
// (`context.country_ask`) until a country has been chosen once, here, on the page for phone and
// computer or in the settings. A tap beside the box does nothing. While the screen rests the box
// waits under the black cover.
Item {
    id: root

    property ServiceState serviceState
    property ServiceActions actions
    // True while the black cover of the night rest or of the power button lies over everything.
    property bool resting: false
    // True while the settings are open.
    property bool settingsShown: false
    readonly property bool asked: serviceState.context?.country_ask === true && serviceState.language?.ask !== true
    readonly property string language: serviceState.context?.language ?? ""
    // [{code, name}] in the language of the frame: the answers of the box, the suggestion first,
    // and every country.
    property var offered: []
    property var all: []
    // The code of the suggestion, "" without one.
    property string suggested: ""
    // Answered here: closed at once, before the state says that nobody is asked any more. An
    // answer the service did not take asks again.
    property bool answered: false
    // Count the questions for the lists and for the effect of a country: only the answer to the
    // last one counts, and none once the box closed or the service asks anew.
    property int requestNumber: 0
    property int effectNumber: 0
    // The country waiting for "Wechseln" in the question before it, or null.
    property var pending: null
    readonly property bool open: asked && !answered && !resting && !settingsShown && all.length > 0
    readonly property int maxResponseChars: 1000000
    readonly property alias box: box
    readonly property alias changeQuestion: changeQuestion

    // The full list of the settings is wanted, with every country.
    signal otherRequested(countries: var)

    function load() {
        retry.stop();
        requestNumber += 1;
        const number = requestNumber;
        Http.request("GET", serviceState.service + "/api/v2/countries", null, maxResponseChars, (error, answer) => {
            if (number !== root.requestNumber)
                return;
            if (error === null && Array.isArray(answer?.all)) {
                root.show(answer);
                return;
            }
            // The box waits until the lists are there. The state keeps asking.
            console.warn("service: GET /api/v2/countries failed (" + error + ")");
            retry.restart();
        });
    }

    function listed(list: var): var {
        return Array.isArray(list) ? list.filter(country => typeof country?.code === "string" && typeof country?.name === "string") : [];
    }

    // The suggestion stands first, also where no plugin names it.
    function show(answer: var) {
        const suggestion = listed(answer.all).find(country => country.code === answer.suggested);
        const others = listed(answer.offered).filter(country => country.code !== suggestion?.code);
        offered = suggestion === undefined ? others : [suggestion].concat(others);
        suggested = suggestion?.code ?? "";
        all = listed(answer.all);
    }

    function choose(country: var) {
        effectNumber += 1;
        const number = effectNumber;
        const path = "/api/v2/countries/" + encodeURIComponent(country.code) + "/effect";
        Http.request("GET", serviceState.service + path, null, maxResponseChars, (error, answer, status) => {
            if (number !== root.effectNumber)
                return;
            if (error !== null) {
                console.warn("service: GET " + path + " failed (" + error + ")");
                root.tell(Texts.countryNotChanged(Texts.requestProblem(status, answer?.error), answer?.error));
            } else {
                root.decide(country, answer);
            }
        });
    }

    function decide(country: var, effect: var) {
        const stopped = Array.isArray(effect?.would_pause) ? effect.would_pause : [];
        if (stopped.length === 0) {
            answer(country.code);
            return;
        }
        pending = country;
        changeQuestion.title = Texts.countryChangeTitle;
        changeQuestion.text = Texts.countryChangeFor(effect);
        changeQuestion.confirmLabel = Texts.countryChange;
        changeQuestion.open = true;
    }

    // A failure in the box of the question: only "Abbrechen", back to the countries.
    function tell(sentence: string) {
        pending = null;
        changeQuestion.title = sentence;
        changeQuestion.text = "";
        changeQuestion.confirmLabel = "";
        changeQuestion.open = true;
    }

    function answer(code: string) {
        answered = true;
        actions.post("/api/v2/settings", {
            "country": code
        }, null, () => root.answered = false);
    }

    // Asked anew: the box waits for lists of now.
    onAskedChanged: {
        effectNumber += 1;
        all = [];
        offered = [];
        suggested = "";
        changeQuestion.open = false;
        if (asked)
            load();
        else
            answered = false;
    }
    onLanguageChanged: {
        if (asked)
            load();
    }
    onOpenChanged: {
        if (open)
            return;
        effectNumber += 1;
        changeQuestion.open = false;
    }
    Component.onCompleted: {
        if (asked)
            load();
    }
    visible: open

    // A failed question for the lists is asked again with the pace of the state.
    Timer {
        id: retry

        interval: Style.intervalStateSync
        onTriggered: {
            if (root.asked)
                root.load();
        }
    }

    Rectangle {
        anchors.fill: parent
        color: Style.colorScrim
    }

    // Every touch beside the box is taken and does nothing: only an answer closes it.
    MouseArea {
        anchors.fill: parent
    }

    CountryQuestionBox {
        id: box

        anchors.centerIn: parent
        open: root.open && !changeQuestion.open
        offered: root.offered
        suggested: root.suggested
        roomHeight: root.height
        onChosen: country => root.choose(country)
        onOtherWanted: root.otherRequested(root.all)
    }

    // Before a country that switches widgets off, or a failure. "Abbrechen" (or a tap beside)
    // leads back to the countries.
    ConfirmDialog {
        id: changeQuestion

        anchors.fill: parent
        onConfirmed: {
            open = false;
            root.answer(root.pending.code);
        }
        onCancelled: open = false
    }
}
