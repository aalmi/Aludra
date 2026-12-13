pragma ComponentBehavior: Bound
import QtQuick

// Two fields next to each other that count down and up ("−" and "+", or other signs). A tap
// steps once. Holding a field keeps stepping. In a layout from right to left "−" stands right.
Rectangle {
    id: root

    property string lessGlyph: Texts.glyphLess
    property string moreGlyph: Texts.glyphMore
    property bool lessEnabled: true
    property bool moreEnabled: true

    // `direction` is -1 or +1.
    signal stepped(direction: int)

    component Field: Item {
        id: field

        required property int direction
        required property string glyph
        property bool repeated: false
        // The field stands at the left end of the stepper.
        readonly property bool atLeft: (direction < 0) !== LayoutMirroring.enabled

        width: Style.stepperButtonWidth
        height: Style.stepperButtonHeight
        opacity: enabled ? 1 : Style.opacityDisabled

        Rectangle {
            anchors.fill: parent
            visible: touch.held
            color: Style.colorStepperPressed
            topLeftRadius: field.atLeft ? Style.radiusStepper : 0
            bottomLeftRadius: topLeftRadius
            topRightRadius: field.atLeft ? 0 : Style.radiusStepper
            bottomRightRadius: topRightRadius
        }

        Label {
            anchors.centerIn: parent
            text: field.glyph
            textStyle: Style.fontStepperGlyph
        }

        TouchArea {
            id: touch

            anchors.fill: parent
            anchors.topMargin: -Style.controlHitOutset
            anchors.bottomMargin: -Style.controlHitOutset
            onHeldChanged: {
                if (!held) {
                    hold.stop();
                    return;
                }
                field.repeated = false;
                hold.interval = Style.holdRepeatDelay;
                hold.restart();
            }
            // Holding has counted already. Letting go does not count once more.
            onTapped: {
                if (!field.repeated)
                    root.stepped(field.direction);
            }
        }

        Timer {
            id: hold

            repeat: true
            onTriggered: {
                interval = Style.holdRepeatStepper;
                field.repeated = true;
                root.stepped(field.direction);
            }
        }
    }

    width: 2 * Style.stepperButtonWidth + Style.lineWidth
    height: Style.stepperButtonHeight
    radius: Style.radiusStepper
    color: Style.colorCardBackground

    Field {
        anchors.left: parent.left
        direction: -1
        glyph: root.lessGlyph
        enabled: root.lessEnabled
    }

    Rectangle {
        anchors.left: parent.left
        anchors.leftMargin: Style.stepperButtonWidth
        y: Style.stepperLineInset
        width: Style.lineWidth
        height: parent.height - 2 * Style.stepperLineInset
        color: Style.colorSeparator
    }

    Field {
        anchors.right: parent.right
        direction: 1
        glyph: root.moreGlyph
        enabled: root.moreEnabled
    }
}
