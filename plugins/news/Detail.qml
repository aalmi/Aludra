pragma ComponentBehavior: Bound
import QtQuick
import Frame

// Large news view: picture on top, headline and text below, a bar that runs until the next item.
// An item of a source without pictures has no picture: its text stands at the bottom below a fine
// line and may run longer.
// Every item is a page that follows the finger sideways (`Pages`), in a circle. After a tap (`controls`) it
// offers the categories and a button for the next item.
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
    // Set by the frame: whether the control buttons are showing.
    property bool controls: false
    // Set by the frame: how far the pages are moved away from the one that is showing.
    property real pageOffset: 0

    readonly property NewsLook look: NewsLook {}
    readonly property NewsWords words: NewsWords {}
    readonly property NewsModel news: NewsModel {
        content: root.content
        settings: root.settings
        files: root.files
        session: root.session as Session
    }
    readonly property int pages: news.count
    readonly property int page: news.position
    // After the last item comes the first, by itself and under the finger.
    readonly property bool pagesCircular: true
    // The text of the item that is showing fades up when the item changes by itself.
    property real storyOpacity: 1

    // Asks the frame to change settings of this plugin (here: the category).
    signal settingsChangeRequested(changes: var)

    function turnPage(direction: int): bool {
        if (!news.move(direction))
            return false;
        dwell.restart();
        return true;
    }

    onActiveChanged: {
        if (active)
            dwell.restart();
    }

    Pages {
        anchors.fill: parent
        count: root.pages
        current: root.page
        offset: root.pageOffset
        circular: true

        delegate: Item {
            id: newsPage

            required property int index
            readonly property var item: root.news.items[index] ?? null
            readonly property bool textOnly: item?.textOnly ?? false

            // Square corners, so that two pages side by side show no notch while they move. The
            // frame covers the corners of the view.
            NewsPicture {
                visible: !newsPage.textOnly
                anchors.top: parent.top
                anchors.bottom: story.top
                width: parent.width
                source: newsPage.item?.imageLarge ?? ""
                aspect: newsPage.item?.aspectLarge ?? 0
            }

            Rectangle {
                visible: (newsPage.item?.breaking ?? false) && !root.controls
                anchors.left: parent.left
                anchors.top: parent.top
                anchors.leftMargin: root.look.breakingInset
                anchors.topMargin: root.look.breakingInset
                width: breaking.width + 2 * root.look.breakingPaddingHorizontal
                height: breaking.height + 2 * root.look.breakingPaddingVertical
                radius: Style.radiusBadge
                color: Style.colorDestructive

                Label {
                    id: breaking

                    anchors.centerIn: parent
                    text: root.words.breaking
                    textStyle: root.look.fontBreaking
                }
            }

            NewsLanguageTag {
                anchors.right: parent.right
                anchors.top: parent.top
                anchors.rightMargin: root.look.largePaddingRight
                anchors.topMargin: root.look.breakingInset
                language: newsPage.item?.language ?? ""
                look: root.look
                shown: newsPage.textOnly && !root.controls
            }

            Column {
                id: story

                anchors.left: parent.left
                anchors.right: parent.right
                anchors.bottom: parent.bottom
                anchors.leftMargin: root.look.largePaddingLeft
                anchors.rightMargin: root.look.largePaddingRight
                anchors.bottomMargin: root.look.largePaddingBottom
                topPadding: root.look.largePaddingTop
                opacity: root.storyOpacity

                Rectangle {
                    visible: newsPage.textOnly
                    width: parent.width
                    height: root.look.ruleHeight
                    color: Style.colorCardLine
                }

                Item {
                    visible: newsPage.textOnly
                    width: parent.width
                    height: root.look.largeRuleBelow
                }

                Label {
                    width: parent.width
                    elide: Text.ElideRight
                    text: newsPage.item?.kicker ?? ""
                    visible: text !== ""
                    textStyle: root.look.fontKickerLarge
                    color: Style.colorTextSecondary
                }

                Item {
                    width: parent.width
                    height: root.look.largeHeadlineTop
                }

                Label {
                    id: headline

                    tabularDigits: false
                    width: parent.width
                    wrapMode: Text.WordWrap
                    text: newsPage.item?.title ?? ""
                    textStyle: headline.arabic ? root.look.fontHeadlineLargeArabic : root.look.fontHeadlineLarge
                }

                Item {
                    width: parent.width
                    height: root.look.largeBodyTop
                    visible: body.visible
                }

                Label {
                    id: body

                    tabularDigits: false
                    width: parent.width
                    wrapMode: Text.WordWrap
                    maximumLineCount: newsPage.textOnly ? root.look.largeBodyMaxLinesText : root.look.largeBodyMaxLines
                    elide: Text.ElideRight
                    text: newsPage.item?.text ?? ""
                    visible: text !== ""
                    textStyle: body.arabic ? root.look.fontBodyArabic : root.look.fontBody
                    color: root.look.colorBody
                }

                Item {
                    width: parent.width
                    height: root.look.largeFooterTop
                    visible: attribution.visible
                }

                // The sentence the terms of some sources ask to show with their news (a licence and
                // whose they are), whole and as the source writes it.
                Label {
                    id: attribution

                    objectName: "attribution"
                    tabularDigits: false
                    width: parent.width
                    wrapMode: Text.WordWrap
                    text: newsPage.item?.attribution ?? ""
                    visible: text !== ""
                    textStyle: root.look.fontFooter
                    color: root.look.colorFooter
                }

                Item {
                    width: parent.width
                    height: root.look.largeFooterTop
                }

                Item {
                    width: parent.width
                    height: root.look.nextButtonHeight

                    Label {
                        objectName: "footer"
                        anchors.left: parent.left
                        anchors.verticalCenter: parent.verticalCenter
                        width: parent.width - root.look.footerGap - nextButton.width
                        horizontalAlignment: Text.AlignLeft
                        // Two lines where one is not enough (next to the button): the source and its
                        // address are to be read whenever its news are (README.md of this plugin).
                        wrapMode: Text.WordWrap
                        maximumLineCount: 2
                        elide: Text.ElideRight
                        text: newsPage.item ? root.words.footerLine(newsPage.item, newsPage.index, root.news.count, root.news.category) : ""
                        textStyle: root.look.fontFooter
                        color: root.look.colorFooter
                    }
                }
            }
        }
    }

    // A category without items says so where the text would stand.
    // After a tap the categories above offer another one.
    Label {
        visible: root.news.count === 0
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
        anchors.leftMargin: root.look.largePaddingLeft
        anchors.rightMargin: root.look.largePaddingRight
        wrapMode: Text.WordWrap
        text: root.words.noItems
        textStyle: Style.fontLargeSubtitle
        color: Style.colorTextSecondary
    }

    // Buttons of the view itself. Like all controls they are only there after a tap.
    Revealed {
        shown: root.controls
        anchors.left: parent.left
        anchors.top: parent.top
        anchors.leftMargin: root.look.categoryInset
        anchors.topMargin: root.look.categoryInset
        width: root.width - root.look.categoryRoomRight
        height: categories.height

        PillChoice {
            id: categories

            width: parent.width
            options: root.news.categories.map(key => ({
                        "value": key,
                        "label": root.words.category(key)
                    }))
            value: root.news.category
            fill: Style.colorPillOnPhoto
            fillPressed: Style.colorPillOnPhotoPressed
            onChosen: value => root.settingsChangeRequested({
                    "category": value
                })
        }
    }

    Revealed {
        id: nextButton

        shown: root.controls
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.rightMargin: root.look.largePaddingRight
        anchors.bottomMargin: root.look.largePaddingBottom
        width: next.width
        height: root.look.nextButtonHeight

        PillButton {
            id: next

            height: parent.height
            text: root.words.next
            enabled: root.news.count > 1
            onTapped: root.turnPage(1)
        }
    }

    ProgressBar {
        anchors.bottom: parent.bottom
        visible: root.news.count > 1
        value: dwell.value
    }

    CornerMask {
        anchors.bottom: parent.bottom
        radius: Style.radiusLargeView
    }

    CornerMask {
        anchors.bottom: parent.bottom
        anchors.right: parent.right
        radius: Style.radiusLargeView
        mirrored: true
    }

    Pace {
        id: dwell

        duration: root.look.intervalLarge
        stepMs: Style.paceStepProgressMs
        // Waits while a finger moves the pages.
        running: root.active && root.news.count > 1 && root.pageOffset === 0
        onFinished: {
            root.news.move(1);
            restart();
            arrive.restart();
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
