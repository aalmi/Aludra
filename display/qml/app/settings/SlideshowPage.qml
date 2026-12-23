import QtQuick
import Frame

// Section "Diashow": how long a photo stays, the order, the change, the full screen with
// its zoom and time, the fit and the caption.
SettingsPage {
    id: root

    readonly property var stored: host.serviceState.slideshow
    readonly property Edits edits: host.edits
    // The steps of the slider, in seconds.
    readonly property list<int> durations: [5, 10, 15, 30, 60, 120, 300, 600, 1800, 3600]
    readonly property int interval: edits.coreValue("interval_s", stored.interval_s ?? 10)
    readonly property bool fullscreen: edits.coreValue("fullscreen", stored.fullscreen ?? false) === true
    readonly property var schedule: stored.fullscreen_schedule ?? ({})
    readonly property bool scheduled: fullscreen && edits.coreValue("fullscreen_schedule", schedule.enabled ?? false) === true
    readonly property alias durationRow: durationRow

    // The step of the slider for a duration that need not be one of the steps: the closest, of
    // two equally close the shorter (as the page for the phone, remote/page/js/pages/slideshow.js).
    function durationStep(seconds: int): int {
        let closest = 0;
        durations.forEach((duration, index) => {
            if (Math.abs(duration - seconds) < Math.abs(durations[closest] - seconds))
                closest = index;
        });
        return closest;
    }

    function flip(key: string, stored: bool) {
        edits.change({
            [key]: !edits.coreValue(key, stored)
        });
    }

    title: Texts.sectionSlideshow

    ListGroup {
        width: parent.width

        ListRow {
            title: Texts.durationPerPhoto
            value: Texts.duration(root.interval)
            tappable: false
        }

        SliderRow {
            id: durationRow

            steps: root.durations.length
            position: root.durationStep(root.interval)
            lowText: Texts.durationShortest
            highText: Texts.durationLongest
            onMoved: position => root.edits.change({
                    "interval_s": root.durations[position]
                })
        }
    }

    ListGroup {
        width: parent.width

        SwitchRow {
            objectName: "shuffle"
            title: Texts.shuffle
            on: root.edits.coreValue("shuffle", root.stored.shuffle ?? false) === true
            onTapped: root.flip("shuffle", root.stored.shuffle ?? false)
        }

        SwitchRow {
            objectName: "transition"
            title: Texts.crossfade
            on: root.edits.coreValue("transition", root.stored.transition ?? true) === true
            onTapped: root.flip("transition", root.stored.transition ?? true)
        }
    }

    ListGroup {
        width: parent.width

        SwitchRow {
            objectName: "fullscreen"
            title: Texts.fullscreen
            on: root.fullscreen
            onTapped: root.flip("fullscreen", root.stored.fullscreen ?? false)
        }

        SwitchRow {
            objectName: "fullscreenZoom"
            present: root.fullscreen
            title: Texts.fullscreenZoom
            on: root.edits.coreValue("fullscreen_zoom", root.stored.fullscreen_zoom ?? true) === true
            onTapped: root.flip("fullscreen_zoom", root.stored.fullscreen_zoom ?? true)
        }

        SwitchRow {
            objectName: "fullscreenClock"
            present: root.fullscreen
            title: Texts.fullscreenClock
            on: root.edits.coreValue("fullscreen_clock", root.stored.fullscreen_clock ?? false) === true
            onTapped: root.flip("fullscreen_clock", root.stored.fullscreen_clock ?? false)
        }

        SwitchRow {
            objectName: "fullscreenSchedule"
            present: root.fullscreen
            title: Texts.fullscreenSchedule
            on: root.scheduled
            onTapped: root.flip("fullscreen_schedule", root.schedule.enabled ?? false)
        }

        TimeRow {
            objectName: "fullscreenFrom"
            present: root.scheduled
            title: Texts.nightFrom
            edits: root.edits
            key: "fullscreen_from"
            stored: root.schedule.from ?? "18:00"
        }

        TimeRow {
            objectName: "fullscreenUntil"
            present: root.scheduled
            title: Texts.nightUntil
            edits: root.edits
            key: "fullscreen_until"
            stored: root.schedule.until ?? "23:00"
        }
    }

    ListNote {
        width: parent.width
        text: root.scheduled ? Texts.fullscreenScheduleHint : Texts.fullscreenHint
    }

    ListGroup {
        width: parent.width

        SwitchRow {
            objectName: "fit"
            title: Texts.fillScreen
            on: root.edits.coreValue("fit", root.stored.fit) === "cover"
            onTapped: root.edits.change({
                "fit": on ? "contain" : "cover"
            })
        }
    }

    ListNote {
        width: parent.width
        text: Texts.fillScreenHint
    }

    ListGroup {
        width: parent.width

        SwitchRow {
            objectName: "caption"
            title: Texts.caption
            on: root.edits.coreValue("caption", root.stored.caption ?? true) === true
            onTapped: root.flip("caption", root.stored.caption ?? true)
        }
    }

    ListNote {
        width: parent.width
        text: Texts.captionHint
    }

    ListGroup {
        width: parent.width

        ListRow {
            objectName: "placeNames"
            title: Texts.placeNames
            value: root.edits.coreValue("place_names", root.stored.place_names?.enabled ?? true) === true ? Texts.on : Texts.off
            chevron: true
            onTapped: root.host.push("PlaceNamesPage")
        }
    }
}
