// Puts a picture of the native display next to its reference picture and says how far apart
// they are. Used by tools/compare.sh. Not part of the display.
//
//   aludra-display-compare <reference.png> <shot.png> <side-by-side.png>
//
// Writes reference | shot | difference into one picture and prints two numbers: the share of
// pixels that differ clearly, and the largest share of such pixels in any 64-pixel tile.
#include <QColor>
#include <QImage>
#include <QPainter>
#include <QTextStream>

#include <algorithm>
#include <cstdlib>

namespace {

// Text is drawn by different engines (Chrome on a Mac, Qt on Linux): the edges of every glyph
// differ a little. A pixel counts as different only when a channel is off by more than a quarter
// of its range. That leaves glyph edges out and keeps wrong colours, sizes and places in.
constexpr int channelThreshold = 64;
constexpr int tileSize = 64;
constexpr int gap = 8;

int channelDistance(QRgb first, QRgb second)
{
    return std::max({std::abs(qRed(first) - qRed(second)), std::abs(qGreen(first) - qGreen(second)),
                     std::abs(qBlue(first) - qBlue(second))});
}

struct Difference
{
    QImage picture;
    double share = 0;
    double worstTile = 0;
};

Difference difference(const QImage &reference, const QImage &shot)
{
    Difference result;
    result.picture = QImage(reference.size(), QImage::Format_RGB32);
    const int columns = (reference.width() + tileSize - 1) / tileSize;
    const int rows = (reference.height() + tileSize - 1) / tileSize;
    QList<int> tiles(columns * rows, 0);
    qint64 different = 0;
    for (int y = 0; y < reference.height(); ++y) {
        for (int x = 0; x < reference.width(); ++x) {
            const int distance = channelDistance(reference.pixel(x, y), shot.pixel(x, y));
            const bool clear = distance > channelThreshold;
            result.picture.setPixel(x, y, clear ? qRgb(255, 40, 40) : qRgb(distance, distance, distance));
            if (clear) {
                ++different;
                ++tiles[(y / tileSize) * columns + x / tileSize];
            }
        }
    }
    result.share = double(different) / (qint64(reference.width()) * reference.height());
    result.worstTile = double(*std::max_element(tiles.cbegin(), tiles.cend())) / (tileSize * tileSize);
    return result;
}

} // namespace

int main(int argc, char *argv[])
{
    QTextStream out(stdout);
    QTextStream err(stderr);
    if (argc != 4) {
        err << "usage: aludra-display-compare <reference.png> <shot.png> <side-by-side.png>\n";
        return 2;
    }
    const QImage reference = QImage(QString::fromLocal8Bit(argv[1])).convertToFormat(QImage::Format_RGB32);
    const QImage shot = QImage(QString::fromLocal8Bit(argv[2])).convertToFormat(QImage::Format_RGB32);
    if (reference.isNull() || shot.isNull() || reference.size() != shot.size()) {
        err << "cannot compare " << argv[1] << " and " << argv[2]
            << ": a picture is missing or the sizes differ\n";
        return 1;
    }

    const Difference result = difference(reference, shot);
    QImage sheet(3 * reference.width() + 2 * gap, reference.height(), QImage::Format_RGB32);
    sheet.fill(qRgb(90, 90, 90));
    QPainter painter(&sheet);
    painter.drawImage(0, 0, reference);
    painter.drawImage(reference.width() + gap, 0, shot);
    painter.drawImage(2 * (reference.width() + gap), 0, result.picture);
    painter.end();
    if (!sheet.save(QString::fromLocal8Bit(argv[3]))) {
        err << "cannot write " << argv[3] << "\n";
        return 1;
    }
    out << QString::number(result.share * 100, 'f', 2) << " " << QString::number(result.worstTile * 100, 'f', 1)
        << "\n";
    return 0;
}
