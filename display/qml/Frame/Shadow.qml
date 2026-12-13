import QtQuick

// Soft shadow of a rounded rectangle, computed per pixel (no offscreen layer, no blur pass).
// Fill the element that casts the shadow with it (`anchors.fill`) and put it behind that element.
// On the software renderer there is no shadow.
Item {
    id: root

    property real radius: 0
    property real blur: Style.shadowFloatingBlur
    property real offsetY: Style.shadowFloatingOffset
    property color color: Style.colorShadowFloating

    ShaderEffect {
        readonly property vector2d size: Qt.vector2d(width, height)
        readonly property real radius: root.radius
        readonly property real blur: root.blur
        readonly property color tint: root.color

        x: -root.blur
        y: root.offsetY - root.blur
        width: root.width + 2 * root.blur
        height: root.height + 2 * root.blur
        visible: Device.shadersAvailable
        fragmentShader: "shaders/shadow.frag.qsb"
    }
}
