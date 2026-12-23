import QtQuick

// Picture with rounded corners. `cover` fills the item and crops. Otherwise the picture is fitted and
// the corners sit on the picture itself. Decoded at the size it is shown, never larger.
Item {
    id: root

    property url source
    property bool cover: false
    property real radius: Style.radiusPhoto
    // Shows only the part of the picture that is left when it is enlarged this many times towards
    // `towards` (0..1 of the shown part). The place on the screen stays. Needs shaders.
    property real zoom: 1
    property point towards: Qt.point(0.5, 0.5)
    // Radii clockwise from top left. Defaults to `radius` everywhere.
    property vector4d radii: Qt.vector4d(radius, radius, radius, radius)
    // Width / height of the picture if it is known before loading. 0 = unknown.
    property real aspectHint: 0
    readonly property bool ready: image.status === Image.Ready
    readonly property bool failed: image.status === Image.Error
    readonly property real aspect: image.implicitHeight > 0 ? image.implicitWidth / image.implicitHeight : 1
    readonly property real fitScale: Math.min(width / Math.max(1, image.implicitWidth), height / Math.max(1, image.implicitHeight))
    // Rectangle the picture occupies inside this item.
    readonly property rect painted: cover || !ready ? Qt.rect(0, 0, width, height) : Qt.rect((width - image.implicitWidth * fitScale) / 2, (height - image.implicitHeight * fitScale) / 2, image.implicitWidth * fitScale, image.implicitHeight * fitScale)
    readonly property real boxAspect: height > 0 ? width / height : 1
    // Part of the texture that is shown (x, y, width, height in 0..1), before and after the zoom.
    readonly property vector4d textureRect: Qt.vector4d(wholeRect.x + wholeRect.z * (1 - 1 / zoom) * towards.x, wholeRect.y + wholeRect.w * (1 - 1 / zoom) * towards.y, wholeRect.z / zoom, wholeRect.w / zoom)
    readonly property vector4d wholeRect: !cover ? Qt.vector4d(0, 0, 1, 1) : aspect > boxAspect ? Qt.vector4d((1 - boxAspect / aspect) / 2, 0, boxAspect / aspect, 1) : Qt.vector4d(0, (1 - aspect / boxAspect) / 2, 1, aspect / boxAspect)

    // Size to decode at, in screen pixels. Qt fits the picture into this size. A picture that fills
    // the box has to be at least as large as the box in both directions.
    function decodeSize(): size {
        const boxWidth = Math.ceil(width * Device.pixelScale);
        const boxHeight = Math.ceil(height * Device.pixelScale);
        if (!cover)
            return Qt.size(boxWidth, boxHeight);
        if (aspectHint <= 0) {
            const side = Math.ceil(Math.max(boxWidth, boxHeight) * Style.coverDecodeReserve);
            return Qt.size(side, side);
        }
        const coverWidth = Math.ceil(Math.max(boxWidth, boxHeight * aspectHint));
        return Qt.size(coverWidth, Math.ceil(coverWidth / aspectHint));
    }

    Image {
        id: image

        anchors.fill: parent
        source: root.source
        asynchronous: true
        visible: !Device.shadersAvailable
        fillMode: root.cover ? Image.PreserveAspectCrop : Image.PreserveAspectFit
        clip: root.cover
        sourceSize: root.decodeSize()
    }

    ShaderEffect {
        readonly property Item source: image
        readonly property vector4d textureRect: root.textureRect
        readonly property vector4d radii: root.radii
        readonly property vector2d size: Qt.vector2d(width, height)
        readonly property real edge: 1 / Device.pixelScale

        x: root.painted.x
        y: root.painted.y
        width: root.painted.width
        height: root.painted.height
        visible: Device.shadersAvailable && root.ready
        fragmentShader: "shaders/rounded_image.frag.qsb"
    }
}
