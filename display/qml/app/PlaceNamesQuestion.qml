import QtQuick
import Frame

// The question whether positions of photos may go to the map service for place names
// (`slideshow.place_names.ask`). Asked once, when the first photo with a position wants a name,
// after the question about the country. Either answer is kept, a tap beside the box counts as
// "no". The switch under "Diashow" › "Ortsnamen" changes it later.
// While the screen rests (night rest, switched off) the box waits under the black cover like the
// pairing code: the tap meant to wake the
// screen must not answer a question nobody could read, for the answer is kept.
ConfirmDialog {
    id: root

    property ServiceState serviceState
    property ServiceActions actions
    // True while the black cover of the night rest or of the power button lies over everything.
    property bool resting: false
    // Answered here: closed at once, before the state says that nobody is asked any more. An
    // answer the service did not take asks again: the question comes back.
    property bool answered: false
    readonly property bool asked: serviceState.slideshow.place_names?.ask === true
    // The country comes first: its question may still load its countries, or its full list may
    // stand in the settings. As on the page for phone and computer.
    readonly property bool waiting: serviceState.context?.country_ask === true

    function answer(allowed: bool) {
        answered = true;
        actions.post("/api/v2/settings", {
            "place_names": allowed
        }, null, () => root.answered = false);
    }

    // The service no longer asks: the answer has arrived. Should it ask again one day, the
    // question comes again.
    onAskedChanged: {
        if (!asked)
            answered = false;
    }
    open: asked && !answered && !resting && !waiting
    title: Texts.placeNamesQuestion
    text: Texts.placeNamesQuestionText
    cancelLabel: Texts.placeNamesDeny
    confirmLabel: Texts.placeNamesAllow
    onConfirmed: answer(true)
    onCancelled: answer(false)
}
