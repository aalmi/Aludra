pragma ComponentBehavior: Bound
import QtQuick

// Soft shadow under text that stands on a picture. `source` is
// the text (or a block of texts), `ground` the picture behind it. Both and this item must be
// children of the same item, this one below the text. Where the picture is bright the shadow is
// deepened, so that white text stays readable on any photo.
// The shadow is blurred in two passes into a texture of its own. That happens when the text or
// the picture changes, not per frame: a standing or fading caption costs one textured rectangle.
// On the software renderer there is no shadow. The text then keeps a plain one of its own.
Item {
    id: root

    required property Item source
    property Item ground: null
    // While the picture moves slowly the shadow keeps the tone it has: working it out anew for
    // every step would cost more than the movement itself.
    property bool groundMoves: false
    // Blur as CSS counts it (twice the standard deviation), offset downwards, colour with strength.
    property real blur: Style.captionGlowBlur
    property real offsetY: Style.captionGlowOffset
    property color color: Style.colorCaptionGlow
    // Room around the text for the shadow to fade out in.
    readonly property real margin: 1.5 * blur
    // Distance between two of the 17 taps of the shader, in layout points.
    readonly property real tapDistance: blur / 2 / Style.textShadowDeviationTaps
    // The text is drawn so small for a wide blur that neighbouring taps read neighbouring texels.
    // Taps further apart would skip strokes and leave a grain in the shadow.
    readonly property size blurSize: Qt.size(Math.ceil(width / Math.max(1, tapDistance)), Math.ceil(height / Math.max(1, tapDistance)))

    x: source.x - margin
    y: source.y - margin + offsetY
    width: source.width + 2 * margin
    height: source.height + 2 * margin
    visible: Device.shadersAvailable && source.visible

    ShaderEffectSource {
        id: shape

        sourceItem: root.source
        sourceRect: Qt.rect(-root.margin, -root.margin, root.width, root.height)
        textureSize: root.blurSize
        visible: false
    }

    // The picture behind the text, a few texels are enough to know how bright it is there.
    ShaderEffectSource {
        id: behind

        sourceItem: root.ground
        live: !root.groundMoves
        sourceRect: Qt.rect(root.x - (root.ground?.x ?? 0), root.y - (root.ground?.y ?? 0), root.width, root.height)
        textureSize: Style.textShadowGroundSamples
        visible: false
    }

    component Pass: ShaderEffect {
        property var source
        // A sampler has to be bound even where there is no picture to look at.
        property var ground: root.ground === null ? shape : behind
        property real toned: 0
        property vector2d tapStep
        readonly property color tint: root.color
        readonly property real brightGain: Style.textShadowBrightGain
        readonly property real brightCap: Style.textShadowBrightCap
        readonly property real brightFrom: Style.textShadowBrightFrom
        readonly property real brightUntil: Style.textShadowBrightUntil
        readonly property real deepen: root.ground === null ? 0 : 1

        anchors.fill: parent
        fragmentShader: "shaders/text_shadow.frag.qsb"
    }

    Pass {
        id: across

        source: shape
        tapStep: Qt.vector2d(root.tapDistance / Math.max(1, root.width), 0)
    }

    ShaderEffectSource {
        id: blurredAcross

        sourceItem: across
        textureSize: root.blurSize
        hideSource: true
        visible: false
    }

    Pass {
        source: blurredAcross
        toned: 1
        tapStep: Qt.vector2d(0, root.tapDistance / Math.max(1, root.height))
        // Kept as a texture: drawn again only when text or picture change.
        layer.enabled: true
    }
}
