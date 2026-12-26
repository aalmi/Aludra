pragma ComponentBehavior: Bound
import QtQuick
import Frame
import Frame.Host
import "settings"

// The whole picture: photo area and widget bar side by side, the large view over the photo
// area, the control bar and the dock, the hints and, over everything, the settings. Decides which plugin is
// shown large, and is the one place where landscape or portrait is decided (from the area it
// gets) and the areas are measured out.
Item {
    id: root

    property ServiceState serviceState
    property ServiceActions actions
    // Where the watchdog writes down its aborts. Empty: nowhere.
    property string abortsFile: ""
    // Plugin the user opened with a tap. Empty: none.
    property string openedId: ""
    // Plugin that is the permanent content of the large area. Empty: the photos.
    readonly property string mainId: [undefined, null, "photos"].includes(serviceState.layout.main) ? "" : serviceState.layout.main
    // Plugin that is to be shown large now: the opened one if it can be, otherwise the permanent one.
    readonly property string wantedId: detail.openable.some(entry => entry.id === openedId) ? openedId : mainId
    readonly property string detailId: detail.requested?.id ?? ""
    readonly property bool barShown: catalog.entries.length > 0
    readonly property Arrangement shape: Style.arrangement
    // Below the photo the bar has no side to choose.
    readonly property bool barLeft: !shape.barBelow && serviceState.layout.bar_side === "left"
    // Photo area and bar leave this much of the stage to the other.
    readonly property real barRoom: barShown ? shape.barSize : 0
    readonly property real photoMargin: barShown ? Style.photoMargin : 0
    // The photos use the whole screen. A large view gets its usual place, with the bar beside it.
    readonly property bool fullscreen: slideshow.fullscreen
    readonly property bool immersive: fullscreen && detailId === ""
    // From 0 (photo area and bar) to 1 (photos only).
    property real spread: immersive ? 1 : 0
    // False while a photo that is to be seen has not arrived yet (after the area changed its size).
    readonly property bool pictureReady: !photos.visible || photos.empty || (photos.front.ready && photos.pending < 0)
    readonly property alias slideshow: slideshow
    readonly property alias catalog: catalog
    readonly property alias watchdog: watchdog
    readonly property alias currentPhoto: currentPhoto
    readonly property alias controls: controls
    readonly property alias notice: notice
    readonly property alias detail: detail
    readonly property alias bar: bar
    readonly property alias photos: photos
    readonly property alias photoClock: photoClock
    readonly property alias controlBar: controlBar
    readonly property alias dock: dock
    // Whether the settings are wanted. The sheet is built when they are first opened.
    property bool settingsOpen: false
    // The hint of an update a touch has put away ("<kind> <version>"), until the state knows it.
    property string updateHintPutAway: ""
    // Since when the stage is to be seen (Device.elapsedMs()), for the hint above.
    property real visibleSinceMs: -Infinity
    readonly property SettingsSheet sheet: sheetLoader.item as SettingsSheet
    // True while the settings hide the picture: everything behind them rests.
    readonly property bool covered: sheet?.covering ?? false
    // Plugin whose large view the service is told is open: none while the night rest or the
    // settings hide the stage (everything behind them rests, so nothing is to be kept fresh).
    readonly property string reportedDetailId: visible && !covered ? detailId : ""

    function open(id: string) {
        openedId = id;
        controls.show();
        autoClose.restart();
    }

    // Back to the photos. This also releases a plugin that was pinned to the large area.
    function close() {
        openedId = "";
        controls.dismiss();
        if (mainId !== "")
            actions.setMainPlugin(null);
    }

    function reportDetail() {
        actions.reportDisplay({
            "detail": reportedDetailId === "" ? null : reportedDetailId
        });
    }

    function putAwayUpdateHint() {
        const hint = serviceState.device.update?.hint ?? null;
        const key = hint === null ? "" : hint.kind + " " + hint.version;
        // A touch that wakes the screen from the night rest has not seen it.
        const seen = visible && Device.elapsedMs() - visibleSinceMs > Style.wakeTapGuard;
        if (!seen || hint === null || hint.kind === "card" || key === updateHintPutAway)
            return;
        updateHintPutAway = key;
        actions.post("/api/v2/update", {
            "action": "hint_seen"
        }, null, () => root.updateHintPutAway = "");
    }

    function openSettings() {
        sheetLoader.active = true;
        settingsOpen = true;
        controls.dismiss();
    }

    // The page of one plugin below Widgets in the settings: the settings symbol of its large view
    // leads there. Chosen after the sheet is shown, which starts it at its list or last section.
    function openPluginSettings(id: string) {
        openSettings();
        sheet.choose("widgets");
        sheet.host.push("PluginPage", {
            "pluginId": id
        });
    }

    // The full list of the countries, below Allgemein › Land und Region in the settings: the
    // question about the country at the first start leads there.
    function openCountryList(countries: var) {
        openSettings();
        sheet.choose("general");
        sheet.host.push("CountryPage");
        sheet.host.push("CountryListPage", {
            "countries": countries
        });
    }

    Behavior on spread {
        NumberAnimation {
            duration: Style.durationCalm
            easing.type: Easing.BezierSpline
            easing.bezierCurve: Style.easingSpring
        }
    }

    onReportedDetailIdChanged: reportDetail()
    onVisibleChanged: visibleSinceMs = visible ? Device.elapsedMs() : Infinity

    // The service believes a report only for a while: it is repeated while a view is open.
    Timer {
        objectName: "displayReport"
        interval: Style.intervalDisplayReport
        repeat: true
        running: root.reportedDetailId !== ""
        onTriggered: root.reportDetail()
    }

    Binding {
        target: Device
        property: "portrait"
        value: root.height > root.width
    }

    PhotoList {
        id: list

        serviceState: root.serviceState
    }

    Slideshow {
        id: slideshow

        serviceState: root.serviceState
        list: list
        visible: !root.covered
    }

    CurrentPhoto {
        id: currentPhoto

        serviceState: root.serviceState
        actions: root.actions
        slideshow: slideshow
    }

    PluginCatalog {
        id: catalog

        serviceState: root.serviceState
        watchdog: watchdog
        onPartFailed: (id, reason) => root.actions?.reportDisplay({
                "failed": {
                    "plugin": id,
                    "reason": reason
                }
            })
    }

    ScriptWatchdog {
        id: watchdog

        buildingBlocks: Qt.resolvedUrl("../Frame/")
        frameFiles: Qt.resolvedUrl("../")
        creating: catalog.creating
        recordFile: root.abortsFile
        onInterrupted: file => catalog.noteInterrupted(file)
    }

    Controls {
        id: controls
    }

    // The widgets of the dock. The list of the large views is new with every plugin that fetched
    // data: the symbols are built anew only when which widgets they are changes.
    StableList {
        id: dockEntries

        source: detail.openable.map(entry => ({
                    "id": entry.id,
                    "name": entry.name
                }))
    }

    // A large view that was opened with a tap gives the area back after a while.
    Timer {
        id: autoClose

        interval: Style.timeoutLargeView
        running: root.visible && !root.covered && root.openedId !== ""
        onTriggered: root.openedId = ""
    }

    // Any touch keeps the controls and an opened large view a while longer, and puts away the hint
    // of an update or of falling back: it is told once, the
    // service keeps that it was seen.
    Connections {
        target: Device

        function onTouched() {
            controls.extend();
            if (autoClose.running)
                autoClose.restart();
            root.putAwayUpdateHint();
        }
    }

    Connections {
        target: root.actions

        function onFailed(message: string) {
            notice.show(message);
        }
    }

    PhotoStage {
        id: photos

        x: root.fullscreen ? 0 : photoArea.x
        y: root.fullscreen ? 0 : photoArea.y
        width: root.fullscreen ? root.width : photoArea.width
        height: root.fullscreen ? root.height : photoArea.height
        slideshow: slideshow
        list: list
        radius: root.barShown && !root.fullscreen ? Style.radiusPhoto : 0
        // Rests completely while a large view covers it.
        visible: root.serviceState.known && !detail.settled && !root.covered
        onTapped: root.controls.toggle()
    }

    PhotoClock {
        id: photoClock

        anchors.top: parent.top
        anchors.topMargin: Style.photoClockInsetTop
        anchors.right: parent.right
        anchors.rightMargin: Style.photoClockInsetSide
        visible: slideshow.showsTime && photos.visible && root.spread > 0
    }

    // Black behind a large view and the bar, where the photo lies below them on the whole screen.
    // It also covers the moment in which the photo is read anew in its new size.
    Rectangle {
        anchors.fill: parent
        visible: root.fullscreen && root.spread < 1 && !root.covered && (root.barShown || !root.immersive)
        opacity: 1 - root.spread
        color: Style.colorBackground
    }

    Item {
        id: photoArea

        x: root.barLeft ? root.barRoom : root.photoMargin
        y: root.photoMargin
        width: root.width - (root.shape.barBelow ? 2 * root.photoMargin : root.barRoom + root.photoMargin)
        height: root.height - (root.shape.barBelow ? root.barRoom + root.photoMargin : 2 * root.photoMargin)
        visible: !root.covered

        DetailView {
            id: detail

            anchors.fill: parent
            entries: catalog.entries
            serviceState: root.serviceState
            actions: root.actions
            controls: controls
            dockRoom: dock.shown ? dock.height + Style.dockOffset : 0
            requestedId: root.wantedId
            pinnedId: root.mainId
            onCloseRequested: root.close()
            onSwitchRequested: id => {
                root.openedId = id;
                autoClose.restart();
            }
            onPinRequested: id => {
                root.openedId = root.detailId;
                root.actions.setMainPlugin(id);
                autoClose.restart();
            }
            onSettingsRequested: id => root.openPluginSettings(id)
        }
    }

    // Where the controls and the hints lie: the photo area, or the whole screen with the photos.
    Item {
        id: controlArea

        x: photoArea.x * (1 - root.spread)
        y: photoArea.y * (1 - root.spread)
        width: photoArea.width + (root.width - photoArea.width) * root.spread
        height: photoArea.height + (root.height - photoArea.height) * root.spread
        visible: !root.covered

        // Above the dock, which shows at the same tap.
        ControlBar {
            id: controlBar

            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: dock.top
            anchors.bottomMargin: Style.dockGap
            slideshow: slideshow
            shown: controls.shown && root.detailId === ""
            onUsed: controls.extend()
            onPinRequested: id => root.actions.pinPhoto(id)
            onFullscreenRequested: on => root.actions.setFullscreen(on)
        }

        // Over a large view the view makes room for the dock (`dockRoom`), so that no button of a widget lies under it.
        Dock {
            id: dock

            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: parent.bottom
            anchors.bottomMargin: Style.dockOffset
            maxWidth: parent.width - 2 * Style.controlBarOffset
            entries: dockEntries.value
            serviceState: root.serviceState
            currentId: root.detailId
            shown: controls.shown
            onUsed: controls.extend()
            onChosen: id => root.open(id)
            onSettingsRequested: root.openSettings()
        }
    }

    WidgetBar {
        id: bar

        x: root.shape.barBelow || root.barLeft ? 0 : root.width - width
        y: root.shape.barBelow ? root.height - height : 0
        width: root.shape.barBelow ? root.width : root.shape.barSize
        height: root.shape.barBelow ? root.shape.barSize : root.height
        visible: root.barShown && !root.covered && root.spread < 1
        opacity: 1 - root.spread
        enabled: !root.immersive
        entries: catalog.entries
        serviceState: root.serviceState
        actions: root.actions
        slideshow: slideshow
        controls: controls
        detailId: root.detailId
        leftSide: root.barLeft
        onOpened: id => root.open(id)
        onPhotosRequested: root.close()
    }

    // Over the photo area, so that a hint that stands for long (the battery) leaves the clock free.
    Notice {
        id: notice

        x: controlArea.x
        // Below the time over the photo: beside it there is not always room.
        y: controlArea.y + (slideshow.showsTime ? photoClock.height * root.spread : 0)
        width: controlArea.width
        height: controlArea.height
        // A frame that does not answer says so first. Its battery state would be old. A warning of
        // the battery goes before what the updates tell.
        lasting: root.serviceState.reachable ? Texts.batteryNotice(root.serviceState.device.battery?.warning, root.serviceState.device.battery?.percent) || Texts.updateHint(root.serviceState.device.update?.hint) : Texts.serviceUnreachable
    }

    Loader {
        id: sheetLoader

        anchors.fill: parent
        active: false

        sourceComponent: SettingsSheet {
            serviceState: root.serviceState
            shown: root.settingsOpen
            onCloseRequested: root.settingsOpen = false
        }
    }
}
