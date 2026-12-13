import QtQuick
import Frame
import "Http.js" as Http

// The photo that is showing, for plugins that may know it (`current_photo` under `uses`, allowed
// by the user): asks the service once per photo what it knows about it (`GET /api/v2/photos/<id>`),
// hands the answer to the display parts through `ServiceState.shownPhoto` and tells the service
// which photo is showing, for the data parts. Does nothing at all while no enabled plugin may know
// the photo, and rests while it is not visible (night rest). Draws nothing.
Item {
    id: root

    property ServiceState serviceState
    property ServiceActions actions
    property Slideshow slideshow
    // {id, taken, place, lat, lon, colors} of the photo that is showing, or null. While the answer
    // for a new photo is on its way, the one before stays.
    property var photo: null

    // Whether an enabled plugin uses the photo that is showing and may.
    readonly property bool used: serviceState.plugins.some(plugin => plugin.enabled === true && root.mayKnow(plugin))
    readonly property bool working: used && visible
    readonly property string shownId: slideshow.current?.id ?? ""
    // What the service was told last: an id, "" for no photo, null for nothing yet.
    property var reported: null
    // Answers by photo id. Forgotten with the list they belong to.
    property var known: ({})
    property int request: 0
    // The question on its way (Http.request), given up once its answer is no longer wanted.
    property var asking: null
    property bool streamSeen: false
    readonly property int maxKnown: 16
    readonly property int maxResponseChars: 10000
    readonly property int statusServiceFault: 500

    function mayKnow(plugin: var): bool {
        return (plugin?.uses ?? []).includes("current_photo") && plugin?.allow?.current_photo === true;
    }

    function follow() {
        if (!working) {
            // Nobody may know the photo (any more): nothing is asked, and the next report is a new one.
            giveUp();
            photo = null;
            if (!used)
                reported = null;
            return;
        }
        if (reported !== shownId) {
            reported = shownId;
            actions.reportDisplay({
                "photo": shownId === "" ? null : shownId
            });
        }
        if (shownId === "")
            photo = null;
        else if (known[shownId] !== undefined)
            photo = known[shownId];
        else if (photo?.id !== shownId)
            ask(shownId);
    }

    // Asks the service about the photo `id`. Without an answer, or with an error of the service,
    // it asks once more a little later (follow). A photo the service does not know (any more) is
    // not asked for again.
    function ask(id: string) {
        giveUp();
        retry.stop();
        const mine = request;
        asking = Http.request("GET", serviceState.service + "/api/v2/photos/" + encodeURIComponent(id), null, maxResponseChars, (error, answer, status) => {
            if (mine !== root.request)
                return;
            root.asking = null;
            if (error !== null || answer?.id !== id) {
                console.warn("photos: nothing known about the photo that is showing (" + (error ?? "unexpected answer") + ")");
                root.photo = null;
                if (status === 0 || status >= root.statusServiceFault)
                    retry.start();
                return;
            }
            root.remember(id, answer);
            root.photo = answer;
        });
    }

    // An answer still on its way is no longer wanted: the request ends now instead of running on
    // for up to the time limit, and an answer that arrives all the same is ignored.
    function giveUp() {
        request += 1;
        asking?.abort();
        asking = null;
    }

    function remember(id: string, answer: var) {
        const ids = Object.keys(known);
        if (ids.length >= maxKnown)
            delete known[ids[0]];
        known[id] = answer;
    }

    onWorkingChanged: follow()
    onShownIdChanged: follow()

    // A list that was read anew may know more about the same photos (a caption was entered).
    Connections {
        target: root.slideshow

        function onPhotosChanged() {
            root.known = {};
            if (root.working && root.shownId !== "" && root.photo?.id === root.shownId)
                root.ask(root.shownId);
        }
    }

    // A service that was started anew has forgotten what was reported: when the event stream comes
    // back (not when it first stands), the photo is reported again.
    Connections {
        target: root.serviceState

        function onEventsConnectedChanged() {
            if (!root.serviceState.eventsConnected)
                return;
            if (root.streamSeen) {
                root.reported = null;
                root.follow();
            }
            root.streamSeen = true;
        }
    }

    Timer {
        id: retry

        interval: Style.intervalStateSync
        onTriggered: root.follow()
    }

    Binding {
        target: root.serviceState
        property: "shownPhoto"
        value: root.photo
    }
}
