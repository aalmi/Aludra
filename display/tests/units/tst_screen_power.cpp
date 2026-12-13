// The switch of the panel (src/screen_power.h), here without a graphical application: it keeps
// what it was told and touches no screen.
#include "screen_power.h"

#include <QSignalSpy>
#include <QTest>

class ScreenPowerTest : public QObject
{
    Q_OBJECT

private slots:
    void startsLit()
    {
        const frame::ScreenPower power;
        QVERIFY(power.isLit());
        QVERIFY(!power.isDark());
        QCOMPARE(power.window(), nullptr);
    }

    // Without a window there is no frame to wait for.
    void withoutWindowGoesDarkAtOnce()
    {
        frame::ScreenPower power;
        QSignalSpy dark(&power, &frame::ScreenPower::darkChanged);
        power.setLit(false);
        QVERIFY(!power.isLit());
        QVERIFY(power.isDark());
        QCOMPARE(dark.count(), 1);
    }

    void lightsAgainAtOnce()
    {
        frame::ScreenPower power;
        power.setLit(false);
        QSignalSpy dark(&power, &frame::ScreenPower::darkChanged);
        power.setLit(true);
        QVERIFY(!power.isDark());
        QCOMPARE(dark.count(), 1);
    }

    void theSameValueTwiceDoesNothing()
    {
        frame::ScreenPower power;
        QSignalSpy lit(&power, &frame::ScreenPower::litChanged);
        QSignalSpy dark(&power, &frame::ScreenPower::darkChanged);
        power.setLit(true);
        QCOMPARE(lit.count(), 0);
        QCOMPARE(dark.count(), 0);
        power.setLit(false);
        power.setLit(false);
        QCOMPARE(lit.count(), 1);
        QCOMPARE(dark.count(), 1);
    }

    // A switch that goes away while dark (the display ends at night) leaves nothing switched off.
    void goingAwayDarkDoesNotCrash()
    {
        auto *power = new frame::ScreenPower;
        power->setLit(false);
        QVERIFY(power->isDark());
        delete power;
    }
};

int runScreenPowerTests(int argc, char *argv[])
{
    ScreenPowerTest test;
    return QTest::qExec(&test, argc, argv);
}

#include "tst_screen_power.moc"
