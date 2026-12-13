#include "screen_power.h"

#include <QGuiApplication>
#include <QLoggingCategory>
#include <QQuickWindow>
#include <QScreen>
#include <qpa/qplatformscreen.h>

namespace frame {

namespace {

Q_LOGGING_CATEGORY(power, "frame.power")

// The screen of the window, or the first one. None without a graphical application (the tests
// of the C++ parts run with a QCoreApplication).
QPlatformScreen *platformScreen(QQuickWindow *window)
{
    if (qobject_cast<QGuiApplication *>(QCoreApplication::instance()) == nullptr)
        return nullptr;
    QScreen *screen = window != nullptr ? window->screen() : QGuiApplication::primaryScreen();
    return screen != nullptr ? screen->handle() : nullptr;
}

} // namespace

ScreenPower::ScreenPower(QObject *parent) : QObject(parent) {}

ScreenPower::~ScreenPower()
{
    QObject::disconnect(m_waiting);
    if (m_dark)
        apply(false);
}

void ScreenPower::setLit(bool lit)
{
    if (lit == m_lit)
        return;
    m_lit = lit;
    QObject::disconnect(m_waiting);
    emit litChanged();
    if (lit) {
        apply(false);
        return;
    }
    if (m_window.isNull() || !m_window->isExposed()) {
        apply(true);
        return;
    }
    // frameSwapped comes from the render thread: queued, so the panel is switched in this one.
    const auto once = static_cast<Qt::ConnectionType>(Qt::QueuedConnection | Qt::SingleShotConnection);
    m_waiting = connect(m_window, &QQuickWindow::frameSwapped, this, [this] { apply(true); }, once);
    m_window->update();
}

QQuickWindow *ScreenPower::window() const
{
    return m_window;
}

void ScreenPower::setWindow(QQuickWindow *window)
{
    if (window == m_window)
        return;
    m_window = window;
    emit windowChanged();
}

void ScreenPower::apply(bool dark)
{
    if (dark == m_dark)
        return;
    m_dark = dark;
    QPlatformScreen *screen = platformScreen(m_window);
    if (screen != nullptr)
        screen->setPowerState(dark ? QPlatformScreen::PowerStateOff : QPlatformScreen::PowerStateOn);
    qCInfo(power) << "panel" << (dark ? "off" : "on")
                  << (screen != nullptr ? "" : "(no screen to switch)");
    emit darkChanged();
}

} // namespace frame
