import QtQuick
import Frame

// The photos as a card of the widget bar while a plugin occupies the large area: the small
// version of the current photo fills the card, no cross-fade and no caption (so a suggested photo
// shows here without its line). A tap brings the photos back.
Item {
    id: root

    property Slideshow slideshow
    readonly property alias source: picture.source

    objectName: "photoCard"

    signal tapped

    // Width / height of a photo of the list, so that it is decoded no larger than the card.
    function aspectOf(photo: var): real {
        return (photo?.height ?? 0) > 0 ? photo.width / photo.height : 0;
    }

    Item {
        id: face

        anchors.fill: parent

        Rectangle {
            anchors.fill: parent
            radius: Style.radiusCard
            color: Style.colorImagePlaceholder
        }

        RoundedImage {
            id: picture

            objectName: "cardPicture"
            anchors.fill: parent
            cover: true
            radius: Style.radiusCard
            aspectHint: root.aspectOf(root.slideshow.current)
            source: root.visible ? root.slideshow.imageUrl(root.slideshow.current, "card") : ""
        }

        // Loads the following photo ahead of time so that the change shows no gap.
        RoundedImage {
            anchors.fill: parent
            visible: false
            cover: true
            aspectHint: root.aspectOf(root.slideshow.upcoming)
            source: root.visible ? root.slideshow.imageUrl(root.slideshow.upcoming, "card") : ""
        }

        TextShadow {
            source: label
            ground: picture
            blur: Style.photoCardLabelShadowBlur
            offsetY: Style.photoCardLabelShadowOffset
            color: Style.colorPhotoCardLabelShadow
        }

        Label {
            id: label

            anchors.left: parent.left
            anchors.leftMargin: Style.photoCardLabelLeft
            anchors.bottom: parent.bottom
            anchors.bottomMargin: Style.photoCardLabelBottom
            text: Texts.photos
            textStyle: Style.fontPhotoCardLabel
            style: Device.shadersAvailable ? Text.Normal : Text.Raised
            styleColor: Style.colorPhotoCardLabelShadow
        }
    }

    TouchArea {
        anchors.fill: parent
        dimTarget: face
        onTapped: root.tapped()
    }
}
