// Switches the panel itself off while the screen rests (night rest, the power button) and on
// again. On the tablet the service cannot do it: the i915 driver ignores `bl_power` of the
// backlight there, and brightness 0 only dims. What does switch the panel and its light off is
// DPMS of the connector, and only the DRM master may set it, which is the display. Qt sets it
// through QPlatformScreen::setPowerState (eglfs_kms). Elsewhere (offscreen, Wayland in the tests)
// that call does nothing.
#pragma once

#include <QMetaObject>
#include <QObject>
#include <QPointer>
#include <QQuickWindow>
#include <QtQmlIntegration>

namespace frame {

// Used by NightCover: `lit` follows whether the black cover stands.
class ScreenPower : public QObject
{
    Q_OBJECT
    QML_ELEMENT
    // Whether the panel is to be lit. Switching on happens at once, before anything is drawn.
    // Switching off waits until the next frame of `window` has reached the panel: a frame drawn
    // after the panel went off would have nowhere to go.
    Q_PROPERTY(bool lit READ isLit WRITE setLit NOTIFY litChanged)
    // The window whose frames are drawn. Without one the panel goes off at once.
    Q_PROPERTY(QQuickWindow *window READ window WRITE setWindow NOTIFY windowChanged)
    // Whether the panel was last told to switch off.
    Q_PROPERTY(bool dark READ isDark NOTIFY darkChanged)

public:
    explicit ScreenPower(QObject *parent = nullptr);
    // Leaves the panel lit: whatever starts next is to be seen.
    ~ScreenPower() override;

    bool isLit() const { return m_lit; }
    void setLit(bool lit);
    QQuickWindow *window() const;
    void setWindow(QQuickWindow *window);
    bool isDark() const { return m_dark; }

signals:
    void litChanged();
    void windowChanged();
    void darkChanged();

private:
    void apply(bool dark);

    bool m_lit = true;
    bool m_dark = false;
    QPointer<QQuickWindow> m_window;
    QMetaObject::Connection m_waiting;
};

} // namespace frame
