pragma ComponentBehavior: Bound
import QtQuick
import Frame

// Small news card: picture, headline on a dark shade and a bar that runs until the next item. An
// item of a source without pictures gets the text card instead (`NewsTextCard`).
// Every time the card comes into view it shows the next item. Every item is a page that follows
// the finger sideways (`Pages`), a gap apart from the one beside it, as in the large view. Here
// the items are a circle, the first beside the last.
Item {
    id: root

    property var content: null
    property var settings: ({})
    property var context: ({})
    property string status: ""
    property string message: ""
    property bool active: false
    property QtObject session: null
    property url files

    readonly property NewsLook look: NewsLook {}
    readonly property NewsWords words: NewsWords {}
    readonly property NewsModel news: NewsModel {
        content: root.content
        settings: root.settings
        files: root.files
        session: root.session as Session
    }
    // Number of items a swipe can turn through.
    readonly property int pages: news.count
    readonly property int page: news.position
    // After the last item comes the first, by itself and under the finger.
    readonly property bool pagesCircular: true
    // Set by the frame: how far the pages are moved away from the one that is showing.
    property real pageOffset: 0
    // The text of the item that is showing fades up when the item changes by itself.
    property real storyOpacity: 1
    // Without an item there is no card.
    readonly property bool empty: news.count === 0
    property bool visited: false

    // The card has been shown long enough. The frame may bring the next card.
    signal dwellFinished

    function turnPage(direction: int): bool {
        if (!news.move(direction))
            return false;
        dwell.restart();
        return true;
    }

    onActiveChanged: {
        if (!active)
            return;
        if (visited)
            news.move(1);
        visited = true;
        dwell.restart();
    }

    Pages {
        anchors.fill: parent
        count: root.pages
        current: root.page
        offset: root.pageOffset
        gap: Style.photoSwipeGap
        circular: true
        // Only while the pages move: at rest nothing leaves the card, and clipping would cut the
        // smoothed edge of the card where it lies between two screen pixels.
        clip: root.pageOffset !== 0

        delegate: Item {
            id: newsPage

            required property int index
            readonly property var item: root.news.items[index] ?? null
            readonly property bool textOnly: item?.textOnly ?? false

            NewsPicture {
                visible: !newsPage.textOnly
                anchors.fill: parent
                radii: Qt.vector4d(Style.radiusCard, Style.radiusCard, Style.radiusCard, Style.radiusCard)
                source: newsPage.item?.image ?? ""
                aspect: newsPage.item?.aspect ?? 0
            }

            Rectangle {
                visible: !newsPage.textOnly
                anchors.fill: parent
                radius: Style.radiusCard
                gradient: Gradient {
                    GradientStop {
                        position: root.look.shadeStart
                        color: root.look.colorShadeTop
                    }
                    GradientStop {
                        position: root.look.shadeMiddle
                        color: root.look.colorShadeMiddle
                    }
                    GradientStop {
                        position: 1
                        color: root.look.colorShadeBottom
                    }
                }
            }

            NewsTextCard {
                visible: newsPage.textOnly
                anchors.fill: parent
                item: newsPage.item
                look: root.look
                textOpacity: root.storyOpacity
            }

            Rectangle {
                visible: root.news.category !== root.news.defaultCategory
                anchors.left: parent.left
                anchors.top: parent.top
                anchors.leftMargin: root.look.chipInset
                anchors.topMargin: root.look.chipInset
                width: chip.width + 2 * root.look.chipPaddingHorizontal
                height: chip.height + 2 * root.look.chipPaddingVertical
                radius: height / 2
                color: root.look.colorChip

                Label {
                    id: chip

                    anchors.centerIn: parent
                    text: root.words.category(root.news.category)
                    textStyle: root.look.fontChip
                }
            }

            Column {
                visible: !newsPage.textOnly
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.bottom: parent.bottom
                anchors.leftMargin: root.look.textPaddingSide
                anchors.rightMargin: root.look.textPaddingSide
                anchors.bottomMargin: root.look.textPaddingBottom
                opacity: root.storyOpacity

                Label {
                    width: parent.width
                    elide: Text.ElideRight
                    text: newsPage.item?.kicker ?? ""
                    visible: text !== ""
                    textStyle: root.look.fontKicker
                    color: root.look.colorKicker
                }

                Item {
                    width: parent.width
                    height: root.look.headlineTop
                }

                Label {
                    id: headline

                    tabularDigits: false
                    width: parent.width
                    // In a narrow card a word longer than the line is broken rather than left hanging out.
                    wrapMode: Text.Wrap
                    maximumLineCount: root.look.headlineMaxLines
                    elide: Text.ElideRight
                    text: newsPage.item?.title ?? ""
                    textStyle: headline.arabic ? root.look.fontHeadlineArabic : root.look.fontHeadline
                }

                Item {
                    width: parent.width
                    height: root.look.sourceTop
                }

                Label {
                    width: parent.width
                    elide: Text.ElideRight
                    text: newsPage.item ? root.words.sourceLine(newsPage.item) : ""
                    textStyle: root.look.fontSource
                    color: root.look.colorSource
                }
            }
        }
    }

    ProgressBar {
        anchors.bottom: parent.bottom
        value: dwell.value
    }

    CornerMask {
        anchors.bottom: parent.bottom
    }

    CornerMask {
        // A corner of the card, the same in every language.
        LayoutMirroring.enabled: false
        anchors.bottom: parent.bottom
        anchors.right: parent.right
        mirrored: true
    }

    // Pages on their way pass the upper corners of the card. At rest a page has the rounding itself.
    Repeater {
        model: 2

        CornerMask {
            required property int index

            x: index === 1 ? root.width - width : 0
            visible: root.pageOffset !== 0
            mirrored: index === 1
            transform: Scale {
                yScale: -1
                origin.y: Style.radiusCard / 2
            }
        }
    }

    Pace {
        id: dwell

        duration: root.look.intervalSmall
        stepMs: Style.paceStepProgressMs
        // Waits while a finger moves the pages.
        running: root.active && root.news.item !== null && root.pageOffset === 0
        onFinished: {
            root.dwellFinished();
            // Still in front: the card stands alone, so it turns to the next item itself.
            if (root.active) {
                root.news.move(1);
                restart();
                arrive.restart();
            }
        }
    }

    // A change by itself: the new item fades up without moving.
    NumberAnimation {
        id: arrive

        target: root
        property: "storyOpacity"
        from: Style.autoChangeStartOpacity
        to: 1
        duration: Style.durationCalm
        easing.type: Easing.BezierSpline
        easing.bezierCurve: Style.easingSpring
    }
}
