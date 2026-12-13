import QtQuick
import Frame

// The lower part of "Softwareupdate" (UpdatePage): an update from the photo card or a stick,
// which works without Wi-Fi (docs/updates.md), and the developer option, which
// is only shown: own certificates and an own address of the channels are set by hand on the
// device, never from a surface.
Column {
    id: root

    // The page it belongs to (UpdatePage): its state, `busy` and `send`.
    required property var page
    readonly property var update: page.update
    readonly property var card: update.card ?? null
    readonly property var own: update.own ?? null

    ListNote {
        width: parent.width
        heading: true
        text: root.card !== null ? Texts.updateCard : ""
    }

    ListGroup {
        width: parent.width
        gap: 0

        ListRow {
            objectName: "cardFile"
            present: root.card !== null
            title: root.card?.file ?? ""
            subtitle: Texts.updateCardState(root.card)
            tappable: false
        }

        ListRow {
            objectName: "fromCard"
            present: root.card?.result === "available"
            title: Texts.updateFromCard
            titleColor: Style.colorAccent
            enabled: !root.page.busy
            onTapped: root.page.send("card")
        }
    }

    ListNote {
        objectName: "cardHint"
        width: parent.width
        text: root.page.installable ? Texts.updateCardHint : ""
    }

    ListNote {
        width: parent.width
        heading: true
        text: root.own !== null ? Texts.updateOwn : ""
    }

    ListGroup {
        width: parent.width
        gap: 0

        ListRow {
            objectName: "ownSource"
            present: (root.own?.source ?? null) !== null
            title: Texts.updateOwnSource
            value: root.own?.source ?? ""
            tappable: false
        }

        ListRow {
            objectName: "ownKeys"
            present: (root.own?.keys ?? 0) > 0
            title: Texts.updateOwnKeys
            value: Texts.plainNumber(root.own?.keys ?? 0)
            tappable: false
        }
    }

    ListNote {
        width: parent.width
        text: root.own !== null ? Texts.updateOwnHint : ""
    }
}
