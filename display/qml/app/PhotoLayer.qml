import QtQuick
import Frame

// One of the two layers of the slideshow: a photo, fitted or filling, with its caption of place
// and date. Above them stands the one line of a plugin that suggested the photo, if one did.
Item {
    id: root

    // Entry of the photo list ({id, taken, day, place, width, height}) or null, and where its file is.
    // A photo a plugin suggested carries the `line` of the suggestion as well.
    property var photo: null
    property url source
    property bool shown: false
    // Drawn so faintly that nothing can be seen, before it is shown (Style.photoPreparedOpacity).
    property bool prepared: false
    property bool crossfade: true
    property bool cover: false
    property bool captions: true
    property real radius: Style.radiusPhoto
    // The slow zoom on the whole screen: whether there is one, whether it goes on now (a photo that
    // is not showing yet waits at its start), and how long it takes.
    property bool zooms: false
    property bool zoomRuns: false
    property int zoomDuration: Style.photoZoomLongest
    // Sideways shift while a finger drags the photo.
    property real dragOffset: 0
    readonly property bool ready: picture.ready
    readonly property bool failed: picture.failed
    readonly property alias zoom: slowZoom
    readonly property alias picture: picture
    readonly property string place: photo?.place ?? ""
    readonly property string line: typeof photo?.line === "string" ? photo.line : ""
    // The day as it is recorded (`day`): worked out from `taken` with today's offset, a photo of a
    // summer night would show the day before in winter. `taken` only for a list without `day`.
    readonly property string date: Texts.dateText(photo?.day) || (typeof photo?.taken === "number" ? Texts.fullDate(photo.taken * 1000) : "")

    opacity: 0
    visible: opacity > 0
    transform: Translate {
        x: root.dragOffset
    }

    // Fades in and out. Becoming prepared (or no longer) is not a fade.
    states: [
        State {
            name: "shown"
            when: root.shown

            PropertyChanges {
                root.opacity: 1
            }
        },
        State {
            name: "prepared"
            when: root.prepared

            PropertyChanges {
                root.opacity: Style.photoPreparedOpacity
            }
        }
    ]

    transitions: [
        Transition {
            to: "shown"
            enabled: root.crossfade

            NumberAnimation {
                property: "opacity"
                duration: Style.durationPhotoCrossfade
                easing.type: Easing.BezierSpline
                easing.bezierCurve: Style.easingStandard
            }
        },
        Transition {
            from: "shown"
            to: ""
            enabled: root.crossfade

            NumberAnimation {
                property: "opacity"
                duration: Style.durationPhotoCrossfade
                easing.type: Easing.BezierSpline
                easing.bezierCurve: Style.easingStandard
            }
        }
    ]

    PhotoZoom {
        id: slowZoom

        photoId: root.photo?.id ?? ""
        on: root.zooms
        running: root.zooms && root.zoomRuns && root.ready && !root.prepared
        duration: root.zoomDuration
    }

    RoundedImage {
        id: picture

        anchors.fill: parent
        source: root.source
        cover: root.cover
        radius: root.radius
        aspectHint: (root.photo?.height ?? 0) > 0 ? root.photo.width / root.photo.height : 0
        zoom: slowZoom.zoom
        towards: slowZoom.towards
    }

    // The soft double shadow of the caption, deepened where the photo is bright.
    TextShadow {
        source: caption
        ground: picture
        groundMoves: slowZoom.underWay
    }

    TextShadow {
        source: caption
        ground: picture
        groundMoves: slowZoom.underWay
        blur: Style.captionShadowBlur
        offsetY: Style.captionShadowOffset
        color: Style.colorCaptionShadow
    }

    Column {
        id: caption

        visible: root.captions
        x: picture.painted.x + Style.captionInsetSide
        y: picture.painted.y + picture.painted.height - Style.captionInsetBottom - height
        width: picture.painted.width - 2 * Style.captionInsetSide

        Label {
            objectName: "captionLine"
            width: parent.width
            elide: Text.ElideRight
            visible: text !== ""
            text: root.line
            textStyle: Style.fontCaptionSecondary
            opacity: Style.captionSecondaryOpacity
            style: Device.shadersAvailable ? Text.Normal : Text.Raised
            styleColor: Style.colorCaptionShadow
        }

        Label {
            objectName: "captionPlace"
            width: parent.width
            elide: Text.ElideRight
            visible: text !== ""
            text: root.place !== "" ? root.place : root.date
            textStyle: Style.fontCaptionPrimary
            style: Device.shadersAvailable ? Text.Normal : Text.Raised
            styleColor: Style.colorCaptionShadow
        }

        Label {
            width: parent.width
            elide: Text.ElideRight
            visible: root.place !== "" && root.date !== ""
            text: root.date
            textStyle: Style.fontCaptionSecondary
            opacity: Style.captionSecondaryOpacity
            style: Device.shadersAvailable ? Text.Normal : Text.Raised
            styleColor: Style.colorCaptionShadow
        }
    }
}
