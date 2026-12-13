import QtQuick
import Frame

// Section "Fotos": where photos are added (the address for phone and computer) and how many the
// slideshow has. Adding, captioning and deleting happen on the remote page.
SettingsPage {
    id: root

    readonly property var photos: host.serviceState.slideshow.photos ?? ({})
    readonly property var storage: host.device.storage ?? ({})
    readonly property int total: photos.count ?? 0
    readonly property int stored: photos.internal ?? 0
    readonly property bool online: host.address !== ""

    title: Texts.sectionPhotos

    ListGroup {
        width: parent.width

        ListRow {
            title: Texts.addPhotos
            value: root.online ? Texts.address(root.host.address) : Texts.onlyWithWifi
            valueColor: root.online ? Style.colorTextPrimary : Style.colorTextSecondary
            tappable: false
        }

        ListRow {
            objectName: "setUpWifi"
            present: !root.online
            title: Texts.setUpWifi
            titleColor: Style.colorAccent
            onTapped: root.host.sectionRequested("wifi")
        }
    }

    ListNote {
        width: parent.width
        text: root.online ? Texts.addPhotosHint : Texts.addPhotosHintWithoutWifi
    }

    ListNote {
        width: parent.width
        heading: true
        text: Texts.inTheSlideshow
    }

    ListGroup {
        width: parent.width
        gap: 0

        ListRow {
            title: Texts.photosTotal
            value: Texts.photoCount(root.total)
            tappable: false
        }

        ListRow {
            title: Texts.photosInDevice
            value: Texts.photoCount(root.stored)
            tappable: false
        }

        ListRow {
            title: root.storage.card === "usb" ? Texts.photosOnStick : Texts.photosOnCard
            value: root.storage.card ? Texts.photoCount(root.total - root.stored) : Texts.notPluggedIn
            tappable: false
        }
    }

    ListGroup {
        width: parent.width

        ListRow {
            title: Texts.freeSpaceInDevice
            value: Texts.storage(root.storage.free_mb ?? 0)
            tappable: false
        }
    }
}
