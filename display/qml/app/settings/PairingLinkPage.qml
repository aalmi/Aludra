pragma ComponentBehavior: Bound
import QtQuick
import Frame

// The page "Mit QR-Code koppeln" below "Gekoppelte Geräte":
// a QR code with the address of the frame and
// a token that pairs the phone that scans it, without a code to type. The service makes the
// token when the page opens and ends it when the page goes, after five minutes, or as soon as a
// phone has used it: then the page goes back to the list, where the new device stands. Without
// an address in the network there is no code, and the page says why.
SettingsPage {
    id: root

    // What the service answered: {url, token, qr: {rows}, remaining_ms}, all null without an
    // address. Null until it has answered and after the code has ended.
    property var link: null
    property bool asking: false
    property string problem: ""
    // The five minutes are over. A new code can be asked for.
    property bool expired: false
    // The state that knows of the link (the ticket of ServiceState.refresh): an older one says
    // nothing about whether a phone has used it.
    property int knownFrom: 0
    readonly property string token: link?.token ?? ""
    readonly property bool shown: token !== ""
    readonly property bool noAddress: link !== null && !shown
    readonly property string status: {
        if (asking)
            return Texts.aboutLoading;
        if (problem !== "")
            return problem;
        if (expired)
            return Texts.pairingLinkExpired;
        return noAddress ? Texts.pairingLinkNoAddress : "";
    }

    function open() {
        asking = true;
        problem = "";
        expired = false;
        link = null;
        host.client.post("/api/v2/pairing/link", {}, (problem, answer) => {
            root.asking = false;
            root.problem = problem ?? "";
            root.link = problem === null ? answer : null;
            if (!root.shown)
                return;
            root.knownFrom = root.host.serviceState.refresh();
            lifetime.interval = answer.remaining_ms;
            lifetime.restart();
        }, root);
    }

    // Ends the token at once. The answer is of no use to a page that goes: nobody owns the request.
    function close() {
        if (!shown)
            return;
        host.client.post("/api/v2/pairing/link/close", {
            "token": token
        }, (problem, answer) => {}, null);
        lifetime.stop();
        link = null;
    }

    // The service no longer holds the link although this page did not end it: a phone used it.
    function look() {
        const state = host.serviceState;
        if (!shown || state.shownTicket < knownFrom || state.pairing.link === true)
            return;
        lifetime.stop();
        link = null;
        host.pop();
    }

    title: Texts.pairWithCode
    Component.onCompleted: open()
    Component.onDestruction: close()

    Connections {
        target: root.host.serviceState

        function onShownTicketChanged() {
            root.look();
        }
    }

    Timer {
        id: lifetime

        onTriggered: {
            root.close();
            root.expired = true;
        }
    }

    StatusBox {
        objectName: "status"
        width: parent.width
        waiting: root.asking
        failed: root.problem !== ""
        text: root.status
    }

    Item {
        objectName: "codeArea"
        visible: root.shown
        width: parent.width
        height: Style.settingsGroupSpacing + Style.settingsCodeSide

        QrCode {
            id: code

            objectName: "code"
            x: onPixel((parent.width - width) / 2)
            y: onPixel(Style.settingsGroupSpacing)
            width: Math.min(Style.settingsCodeSide, parent.width)
            height: width
            rows: root.link?.qr?.rows ?? []
        }
    }

    ListNote {
        objectName: "hint"
        width: parent.width
        text: root.shown ? Texts.pairingLinkHint : ""
    }

    ListGroup {
        width: parent.width

        ListRow {
            objectName: "again"
            present: !root.asking && !root.shown && !root.noAddress
            title: Texts.pairingLinkAgain
            titleColor: Style.colorAccent
            onTapped: root.open()
        }
    }
}
