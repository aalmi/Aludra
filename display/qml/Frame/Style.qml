pragma Singleton
import QtQuick

// All design values of the frame in one place: colours, typefaces
// and sizes come from the chain StyleColors, StyleFonts, StyleMetrics, StyleSettings. This file
// adds movement, gestures and times. Lengths in layout points, durations in ms. Values that belong to one plugin
// only stand in that plugin's own style object.
StyleSettings {
    readonly property var easingSpring: [0.32, 0.72, 0, 1, 1, 1]
    readonly property var easingStandard: [0.25, 0.1, 0.25, 1, 1, 1]
    readonly property var easingOut: [0, 0, 0.58, 1, 1, 1]
    readonly property int durationShort: 200
    readonly property int durationCalm: 320
    readonly property int durationPhotoCrossfade: 1200
    // A photo that is about to fade in is drawn this faintly for a frame or two first, so that its
    // texture and the shadows of its caption are made before the fade begins (they take a long
    // frame of their own). Above Qt's limit of 0.001, below which nothing is drawn at all, and so
    // faint that no pixel changes by half a step of 255.
    readonly property real photoPreparedOpacity: 0.0015
    // Frames the faint photo stands before the fade begins: the first may already be on its way.
    readonly property int photoPreparedFrames: 2
    // The zoom of the photos on the whole screen: how far, towards which points of the photo (a
    // little above the middle, where faces are), how often a step (20 a second move the edge by a
    // third of a pixel each). It runs as long as the photo stands, but at most `photoZoomLongest`:
    // a photo that stands for an hour does not keep the processor busy for an hour.
    readonly property real photoZoomMost: 1.1
    readonly property var photoZoomFocuses: [Qt.point(0.5, 0.42), Qt.point(0.3, 0.4), Qt.point(0.7, 0.4), Qt.point(0.5, 0.6)]
    readonly property int photoZoomStepMs: 50
    readonly property int photoZoomLongest: 60000
    // After this long the shadows of the caption have seen the new photo and stay as they are.
    readonly property int photoZoomSeenMs: 300
    readonly property int msPerMinute: 60000
    readonly property int durationImageFade: 250
    readonly property int durationSpringBack: 240
    readonly property real largeViewOpenScale: 0.96
    readonly property real largeViewCloseScale: 0.97
    readonly property real dialogOpenScale: 1.12
    readonly property real stackEnterOffset: 22
    readonly property real stackLeaveOffset: 8
    readonly property real largeViewContentOffset: 30
    readonly property real autoChangeStartOpacity: 0.3
    readonly property real controlBarHiddenOffset: 20
    readonly property real settingsOpenOffset: 16
    readonly property real settingsCloseOffset: 12
    readonly property real settingsPageOffset: 40
    readonly property real keyboardEnterOffsetRatio: 0.3

    readonly property real tapMaxDistancePx: 16
    readonly property real dragStartDistancePx: 10
    readonly property real dragFollowRatio: 0.4
    readonly property real dragFollowMax: 70
    readonly property real swipeHorizontalDistancePx: 70
    readonly property real swipeVerticalDistancePx: 60
    readonly property real swipeStackDistancePx: 40
    readonly property real flickMinDistancePx: 28
    readonly property real flickMinSpeedPxPerMs: 0.45
    // The speed of a flick is taken over the last stretch of the finger at least this long.
    readonly property int flickSampleMs: 50
    // Pages of a large view pulled past the first or the last page give way less and less:
    // shift = (1 - 1 / (pull * pageRubberBand + 1)) pages for a pull of `pull` pages (as iOS does).
    readonly property real pageRubberBand: 0.55
    // The spring that brings pages and photos to rest after a swipe (PageTrack): critically
    // damped with this response in ms, starting at the speed of the finger. It stops within this
    // many points of rest and slower than this many points per second. A frame that took longer
    // than `pageSpringLongestStep` s moves it only that far, so that one stall makes no jump.
    readonly property int pageSpringResponse: 360
    readonly property real pageSpringRestPoints: 0.25
    readonly property real pageSpringRestSpeed: 8
    readonly property real pageSpringLongestStep: 0.05
    // Black between two photos, and between two pages of a card, while a finger moves them
    // sideways (iOS Photos keeps 20 points).
    readonly property real photoSwipeGap: 20

    readonly property int intervalStack: 15000
    // A card that reports itself (`urgent`): it does not come forward while a finger was on the
    // stack this short a time ago, comes forward by itself at most this often, is favoured for
    // this long afterwards and then stays this many times the usual interval.
    readonly property int stackUrgentTouchPause: 10000
    readonly property int stackUrgentRepeatPause: 600000
    readonly property int stackUrgentFavourDuration: 900000
    readonly property int stackUrgentDwellFactor: 2
    readonly property int timeoutLargeView: 180000
    readonly property int timeoutControls: 6000
    readonly property int timeoutDialog: 30000
    readonly property int timeoutDialogAfterConfirm: 90000
    readonly property int timeoutNotice: 6000
    readonly property int intervalStateSync: 4000
    readonly property int timeoutStateSync: 10000
    // While a large view is open the display tells the service so again this often (the service
    // believes a report for 150 s).
    readonly property int intervalDisplayReport: 60000
    // The hint about the service appears after this many syncs in a row without an answer.
    readonly property int stateSyncFailuresBeforeNotice: 3
    readonly property int slideshowMinInterval: 3000
    // Of the steps the slideshow takes by time, one in this many shows a photo a plugin suggested.
    readonly property int suggestionEvery: 3
    readonly property int delayAfterPause: 1500
    readonly property int delayUnreadablePhoto: 1500
    readonly property int delayAllPhotosUnreadable: 30000
    // The one photo there is to show (the only one, or the pinned one) is tried again after this
    // pause if it could not be read, doubled with every failure in a row up to the longest.
    readonly property int delayPhotoRetry: 2000
    readonly property int delayPhotoRetryMost: 60000
    // A photo for the stage that has not arrived after this long counts as unreadable, and the
    // slideshow goes on. The network waits longer for a picture (display/src/network_guard.cpp:
    // the service may still be shrinking it), so this limit is the one that decides. The copy
    // the service finishes meanwhile is there the next time.
    readonly property int timeoutPhotoLoad: 20000
    // A list of photos that could not be fetched is asked for again after this pause, doubled
    // with every failure in a row up to the longest (the service may just be restarting).
    readonly property int delayPhotoListRetry: 2000
    readonly property int delayPhotoListRetryMost: 60000
    readonly property int wakeTapGuard: 500
    // After a new turn of the screen the picture stays black at least this long while it is
    // arranged anew, and at most `timeoutTurn` if its photo does not arrive.
    readonly property int delayTurnSettle: 100
    readonly property int timeoutTurn: 1500
    readonly property int nightWakeDuration: 120000
    readonly property int clockTickDelay: 12
    // Touches in the settings keep the screen on during the night rest. Told at most this often.
    readonly property int nightWakeRepeat: 30000
    readonly property int delaySaveSettings: 350
    readonly property int delaySearch: 300
    // A search the service was too busy for is asked once more after this pause.
    readonly property int delaySearchBusy: 2000
    readonly property int holdRepeatDelay: 450
    readonly property int holdRepeatKey: 70
    readonly property int holdRepeatStepper: 90
    readonly property int spinnerStep: 150
    // Progress bars (`Pace` with `ProgressBar`) move in steps this far apart: 20 a second, fine
    // enough to look even, a frame per step instead of one per frame of the display.
    readonly property int paceStepProgressMs: 50
    // The countdown of the pairing code steps 4 times a second: its ring of 14 points loses less
    // than a pixel a second, the text changes once a second. Red for the last seconds.
    readonly property int countdownStepMs: 250
    readonly property int countdownEndingS: 10
    // As long as the service keeps a pairing code (CODE_LIFETIME_S): the full ring.
    readonly property int pairingCodeLifetimeMs: 120000
    readonly property int cursorBlink: 530
    // A typed character of a hidden password stays readable this long.
    readonly property int passwordMaskDelay: 1000
    readonly property int timeoutWifiConnect: 30000
    // The start view (app/StartView.qml). Its lengths are screen pixels, like the
    // logo it shows: that stands unscaled on the screen before the display runs. Bar and gap as
    // start-bar.png and start_picture.BAR_GAP.
    readonly property int startBarWidthPx: 240
    readonly property int startBarHeightPx: 6
    readonly property int startBarGapPx: 72
    // The bar fills with the time since the kernel started against how long a start takes (this
    // until one was measured), at most this far. Once the first photo is ready it runs full at
    // this pace (ms for the whole bar). As start_logo.EXPECTED_S and BAR_CAP.
    readonly property int startExpectedMs: 20000
    readonly property real startBarCap: 0.9
    readonly property int durationStartStep: 700
    readonly property int delayStartHold: 250
    readonly property int durationStartFade: 600
    readonly property int timeoutStart: 90000
    // The device said it leaves, but is still there: the picture comes back.
    readonly property int timeoutLeaving: 120000
}
