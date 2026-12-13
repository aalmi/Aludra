import QtQuick

// How the stage is divided in one shape of the screen: where the
// widget bar lies and how its parts follow each other. "Along" means in the direction the parts
// of the bar follow each other, "across" the other direction. Style holds one of these for
// landscape and one for portrait. Components read the one that applies as `Style.arrangement`.
QtObject {
    // The bar lies below the photo and its parts stand side by side. Otherwise it stands beside
    // the photo, on the side the user chose, and its parts stand one below the other.
    property bool barBelow: false
    // Size of the bar across.
    property real barSize: 0
    // Padding of the bar: before its first part (more when no plugin stands in front of the
    // cards, so that the settings symbol has room), after its last part, towards the photo and
    // towards the edge of the screen.
    property real barPaddingStart: 0
    property real barPaddingStartWithoutHeader: 0
    property real barPaddingEnd: 0
    property real barPaddingInner: 0
    property real barPaddingOuter: 0
    property real barSpacing: 0
    // Below this size along the bar a stack is of no use. The cards before it then shrink to
    // their smallest form.
    property real stackMinSize: 0
    // Size along the bar of a card that only holds a sentence (loading, set-up missing), and the
    // least it shrinks to. 0: the card is as large as its sentence needs.
    property real hintCardSize: 0
    property real hintCardMinSize: 0
    // While a large view is open, the cards with a place of their own join the stack if clock,
    // photo card, these cards and the stack would otherwise have to share the bar.
    property bool crowdedBarStacksCards: false
}
