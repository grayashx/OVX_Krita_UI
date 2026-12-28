/*
 * SPDX-FileCopyrightText: 2026 Krita contributors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later
 */

#include "KisPresetStrokePreviewCache.h"

#include <QAbstractItemView>
#include <QCryptographicHash>
#include <QDateTime>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QPainter>
#include <QPainterPath>
#include <QPalette>
#include <QRadialGradient>
#include <QStandardPaths>
#include <QTimer>
#include <QVariant>

#include <cmath>

#include <KoCanvasResourceProvider.h>
#include <KoResource.h>
#include <KisResourceModel.h>
#include <KisResourceModelProvider.h>
#include <brushengine/kis_paintop_preset.h>
#include <brushengine/kis_paintop_settings.h>
#include <brushengine/KisPaintOpPresetUpdateProxy.h>

#include "kis_preset_live_preview_view.h"

namespace
{
const QColor previewBackground(0, 0, 0, 0);
const QColor previewForeground(238, 241, 244);
const int watchdogIntervalMs = 10000;
const qint64 retryCooldownMs = 20000;
const char cacheVersion[] = "v3";
const qreal kPi = 3.14159265358979323846;

bool imageHasContent(const QImage &image)
{
    if (image.isNull()) {
        return false;
    }
    QImage argb = image;
    if (argb.format() != QImage::Format_ARGB32 &&
            argb.format() != QImage::Format_ARGB32_Premultiplied) {
        argb = argb.convertToFormat(QImage::Format_ARGB32);
    }
    if (argb.isNull()) {
        return false;
    }
    for (int y = 0; y < argb.height(); ++y) {
        const QRgb *line = reinterpret_cast<const QRgb *>(argb.constScanLine(y));
        for (int x = 0; x < argb.width(); ++x) {
            if (qAlpha(line[x]) > 8) {
                return true;
            }
        }
    }
    return false;
}

QColor previewColor(int alpha)
{
    return QColor(238, 241, 244, qBound(0, alpha, 255));
}

void drawSoftDabs(QPainter &painter, const QPainterPath &path, qreal radius,
                  int steps, int baseAlpha, int seed)
{
    if (steps < 1) {
        steps = 1;
    }
    painter.setPen(Qt::NoPen);
    for (int i = 0; i <= steps; ++i) {
        const qreal t = qreal(i) / steps;
        const QPointF pt = path.pointAtPercent(t);
        const qreal wobble = 0.82 + 0.34 * std::fabs(std::sin(t * 17.0 + seed * 0.7));
        const qreal r = qMax<qreal>(1.0, radius * wobble);
        QRadialGradient gradient(pt, r);
        gradient.setColorAt(0.0, previewColor(qRound(baseAlpha * 0.72)));
        gradient.setColorAt(0.55, previewColor(qRound(baseAlpha * 0.42)));
        gradient.setColorAt(1.0, previewColor(0));
        painter.setBrush(gradient);
        painter.drawEllipse(pt, r, r);
    }
}

/**
 * Draw a stroke preview for every engine that cannot be rendered by
 * KisPresetLivePreviewView, and for renders that come back empty (smudge,
 * deform, filter and grid engines need existing pixels to work on, which a
 * transparent preview layer does not have). The result is never null, so
 * every preset keeps the stroke-preview row layout.
 */
QImage renderFallbackStrokePreview(const QSize &size, const QString &paintOpIdRaw, qreal brushSize)
{
    if (size.isEmpty()) {
        return QImage();
    }
    QImage image(size, QImage::Format_ARGB32_Premultiplied);
    if (image.isNull()) {
        return QImage();
    }
    image.fill(Qt::transparent);

    QPainter painter(&image);
    painter.setRenderHint(QPainter::Antialiasing, true);

    const QString paintOpId = paintOpIdRaw.toLower();
    const qreal w = size.width();
    const qreal h = size.height();
    QPainterPath path;
    path.moveTo(w * 0.05, h * 0.70);
    path.cubicTo(w * 0.5, -h * 0.5, w * 0.5, h * 1.5, w * 0.9, h * 0.30);

    const qreal width = qBound<qreal>(4.0, brushSize > 0.5 ? brushSize : 8.0,
                                      qMin<qreal>(25.0, h * 0.4));
    const int seed = int(qHash(paintOpId) & 0xff);

    if (paintOpId == QLatin1String("roundmarker")) {
        QPen pen(previewForeground, width, Qt::SolidLine, Qt::RoundCap, Qt::RoundJoin);
        painter.setPen(pen);
        painter.setBrush(Qt::NoBrush);
        painter.drawPath(path);
    } else if (paintOpId == QLatin1String("duplicate")) {
        const qreal radius = qMax<qreal>(2.0, width * 0.5);
        const qreal length = path.length();
        const int steps = qMax(1, qRound(length / qMax<qreal>(1.0, radius * 0.25)));
        painter.setPen(Qt::NoPen);
        for (int i = 0; i <= steps; ++i) {
            const qreal t = qreal(i) / steps;
            const QPointF pt = path.pointAtPercent(t);
            // Opacity pressure curve of the Clone Tool preset: slow start, full at the end.
            const qreal opacity = t < 0.3855
                    ? (t / 0.3855) * 0.11245
                    : 0.11245 + ((t - 0.3855) / (1.0 - 0.3855)) * (1.0 - 0.11245);
            QRadialGradient gradient(pt, radius);
            gradient.setColorAt(0.0, previewColor(qRound(90 * opacity)));
            gradient.setColorAt(0.45, previewColor(qRound(55 * opacity)));
            gradient.setColorAt(1.0, previewColor(0));
            painter.setBrush(gradient);
            painter.drawEllipse(pt, radius, radius);
        }
    } else if (paintOpId == QLatin1String("colorsmudge")
               || paintOpId == QLatin1String("deformbrush")
               || paintOpId == QLatin1String("gridbrush")
               || paintOpId == QLatin1String("filter")) {
        // Smeared / blended stroke: broad soft body with loose streaks.
        drawSoftDabs(painter, path, width * 0.95, 80, 150, seed);
        painter.setBrush(Qt::NoBrush);
        for (int line = 0; line < 4; ++line) {
            painter.save();
            painter.translate(0, (line - 1.5) * width * 0.24);
            const int alpha = 60 + 30 * int((line + seed) % 3);
            QPen pen(previewColor(alpha), qMax<qreal>(1.2, width * 0.22),
                     Qt::SolidLine, Qt::RoundCap, Qt::RoundJoin);
            painter.setPen(pen);
            painter.drawPath(path);
            painter.restore();
        }
    } else if (paintOpId == QLatin1String("experimentbrush")) {
        // Shape dabs stamped along the stroke.
        const int stamps = 9;
        painter.setPen(Qt::NoPen);
        for (int i = 0; i < stamps; ++i) {
            const qreal t = qreal(i) / (stamps - 1);
            const QPointF pt = path.pointAtPercent(t);
            const qreal r = width * (0.55 + 0.45 * (i % 2));
            painter.setBrush(previewColor(i % 3 == 0 ? 190 : (i % 3 == 1 ? 140 : 95)));
            if (i % 2 == 0) {
                painter.drawEllipse(pt, r, r);
            } else {
                painter.drawRoundedRect(QRectF(pt.x() - r, pt.y() - r,
                                               2 * r, 2 * r), r * 0.25, r * 0.25);
            }
        }
    } else if (paintOpId == QLatin1String("spraybrush")
               || paintOpId == QLatin1String("particlebrush")) {
        // Scattered dots around the path.
        const int steps = 120;
        painter.setPen(Qt::NoPen);
        for (int i = 0; i < steps; ++i) {
            const qreal t = qreal(i) / steps;
            const QPointF pt = path.pointAtPercent(t);
            const qreal angle = (seed + i * 37) * 0.173;
            const qreal spread = width * (0.35 + 0.65 * std::fabs(std::sin(i * 1.7 + seed)));
            const QPointF dp(pt.x() + std::cos(angle) * spread,
                             pt.y() + std::sin(angle) * spread);
            const qreal r = qMax<qreal>(0.8, width * 0.08 + (i % 5) * 0.35);
            painter.setBrush(previewColor(70 + (i * 29) % 140));
            painter.drawEllipse(dp, r, r);
        }
    } else {
        // Smooth brush: a tapered, slightly textured stroke.
        const int steps = 90;
        painter.setPen(Qt::NoPen);
        for (int i = 0; i <= steps; ++i) {
            const qreal t = qreal(i) / steps;
            const QPointF pt = path.pointAtPercent(t);
            const qreal taper = 0.18 + 0.82 * std::sin(kPi * t);
            const qreal r = qMax<qreal>(1.0, width * 0.55 * taper);
            QRadialGradient gradient(pt, r);
            gradient.setColorAt(0.0, previewColor(205));
            gradient.setColorAt(0.7, previewColor(160));
            gradient.setColorAt(1.0, previewColor(0));
            painter.setBrush(gradient);
            painter.drawEllipse(pt, r, r);
        }
    }

    painter.end();
    return image;
}
}

KisPresetStrokePreviewCache::KisPresetStrokePreviewCache(QObject *parent)
    : QObject(parent)
{
    m_processTimer.setSingleShot(true);
    m_processTimer.setInterval(0);
    connect(&m_processTimer, &QTimer::timeout, this, [this]() {
        processQueue();
    });

    // If a renderer never reports back, drop the request instead of
    // freezing every later brush preview.
    m_watchdog.setSingleShot(true);
    m_watchdog.setInterval(watchdogIntervalMs);
    connect(&m_watchdog, &QTimer::timeout, this, [this]() {
        onWatchdogTimeout();
    });
}

KisPresetStrokePreviewCache::~KisPresetStrokePreviewCache()
{
    m_processTimer.stop();
    m_watchdog.stop();
    if (m_renderer) {
        delete m_renderer;
        m_renderer = nullptr;
    }
}

void KisPresetStrokePreviewCache::setResourceManager(KoCanvasResourceProvider *resourceManager)
{
    m_resourceManager = resourceManager;
    if (m_resourceManager) {
        scheduleProcessing();
    }
}

void KisPresetStrokePreviewCache::setView(QAbstractItemView *view)
{
    m_view = view;
}

void KisPresetStrokePreviewCache::setPreviewSize(const QSize &size)
{
    if (size.isEmpty() || size == m_previewSize) {
        return;
    }
    m_previewSize = size;
    clear();
}

void KisPresetStrokePreviewCache::dropRenderer()
{
    if (!m_renderer) {
        return;
    }
    QObject::disconnect(m_renderer, nullptr, this, nullptr);
    m_renderer->deleteLater();
    m_renderer = nullptr;
}

void KisPresetStrokePreviewCache::clear()
{
    m_processTimer.stop();
    m_watchdog.stop();
    m_queue.clear();
    m_cache.clear();
    m_retryAfter.clear();
    ++m_versions[0];
    for (int resourceId : m_versions.keys()) {
        ++m_versions[resourceId];
    }
    for (const QMetaObject::Connection &connection : m_proxyConnections) {
        disconnect(connection);
    }
    m_proxyConnections.clear();
    dropRenderer();
    m_processing = false;
    m_current = Request();
}

void KisPresetStrokePreviewCache::invalidateResource(int resourceId)
{
    if (resourceId <= 0) {
        return;
    }
    ++m_versions[resourceId];
    m_cache.remove(resourceId);
    m_retryAfter.remove(resourceId);
    for (int index = m_queue.size() - 1; index >= 0; --index) {
        if (m_queue.at(index).resourceId == resourceId) {
            m_queue.removeAt(index);
        }
    }
    notifyView();
}

void KisPresetStrokePreviewCache::notifyView()
{
    if (m_view) {
        m_view->viewport()->update();
    }
}

bool KisPresetStrokePreviewCache::entryIsCurrent(int resourceId, const QString &signature) const
{
    auto it = m_cache.constFind(resourceId);
    if (it == m_cache.constEnd()) {
        return false;
    }
    return it->loaded && it->signature == signature;
}

QString KisPresetStrokePreviewCache::diskCachePath(int resourceId, const QString &signature) const
{
    QString base = QStandardPaths::writableLocation(QStandardPaths::CacheLocation);
    if (base.isEmpty()) {
        base = QDir::homePath() + QLatin1String("/.cache/krita");
    }
    const QString key = QStringLiteral("%1|%2|%3x%4|%5")
            .arg(signature)
            .arg(resourceId)
            .arg(m_previewSize.width())
            .arg(m_previewSize.height())
            .arg(QLatin1String(cacheVersion));
    const QString hash = QString::fromLatin1(
            QCryptographicHash::hash(key.toUtf8(), QCryptographicHash::Sha1).toHex());
    return base + QLatin1String("/brush-previews/") + hash + QLatin1String(".png");
}

QImage KisPresetStrokePreviewCache::imageForIndex(const QModelIndex &index)
{
    if (!index.isValid()) {
        return QImage();
    }

    const int resourceId = index.data(Qt::UserRole + KisAbstractResourceModel::Id).toInt();
    if (resourceId <= 0) {
        return QImage();
    }

    const QString signature =
        index.data(Qt::UserRole + KisAbstractResourceModel::MD5).toString() + QLatin1Char(':') +
        index.data(Qt::UserRole + KisAbstractResourceModel::Filename).toString() + QLatin1Char(':') +
        (index.data(Qt::UserRole + KisAbstractResourceModel::Dirty).toBool() ? QLatin1Char('d') : QLatin1Char('c'));

    auto it = m_cache.constFind(resourceId);
    if (it != m_cache.constEnd() && it->signature == signature) {
        if (it->loaded) {
            const QImage current = it->image;
            const qint64 retryAt = m_retryAfter.value(resourceId, 0);
            if (retryAt > 0 && QDateTime::currentMSecsSinceEpoch() >= retryAt) {
                // A timed-out render gets another chance after a short cooldown.
                // Keep showing the fallback stroke while it retries.
                m_retryAfter.remove(resourceId);
                m_cache.remove(resourceId);
                enqueue(resourceId, signature);
            }
            return it->unsupported ? QImage() : current;
        }
        // A render for this exact content is already queued or running.
        return QImage();
    }

    if (it != m_cache.constEnd()) {
        ++m_versions[resourceId];
        m_cache.remove(resourceId);
    }

    // Previews rendered in an earlier session load at once from the user cache.
    const QString path = diskCachePath(resourceId, signature);
    if (QFile::exists(path)) {
        QImage image(path);
        if (!image.isNull()) {
            Entry entry;
            entry.signature = signature;
            entry.loaded = true;
            entry.image = image;
            entry.unsupported = false;
            m_cache.insert(resourceId, entry);
            return image;
        }
    }
    enqueue(resourceId, signature);
    return QImage();
}

bool KisPresetStrokePreviewCache::unsupportedForIndex(const QModelIndex &index) const
{
    if (!index.isValid()) {
        return false;
    }
    const int resourceId = index.data(Qt::UserRole + KisAbstractResourceModel::Id).toInt();
    if (resourceId <= 0) {
        return false;
    }
    auto it = m_cache.constFind(resourceId);
    return it != m_cache.constEnd() && it->loaded && it->unsupported;
}

void KisPresetStrokePreviewCache::enqueue(int resourceId, const QString &signature)
{
    for (int index = m_queue.size() - 1; index >= 0; --index) {
        const Request &request = m_queue.at(index);
        if (request.resourceId == resourceId) {
            if (request.signature == signature) {
                return;
            }
            m_queue.removeAt(index);
        }
    }
    if (m_processing && m_current.resourceId == resourceId && m_current.signature == signature) {
        return;
    }
    Request request;
    request.resourceId = resourceId;
    request.signature = signature;
    request.version = m_versions.value(resourceId, 0);
    m_queue.append(request);
    scheduleProcessing();
}

QSet<int> KisPresetStrokePreviewCache::visibleResourceIds() const
{
    QSet<int> ids;
    if (!m_view || !m_view->model() || !m_view->viewport() || !m_view->isVisible()) {
        return ids;
    }
    const QRect area = m_view->viewport()->rect();
    QAbstractItemModel *model = m_view->model();
    const int rows = model->rowCount();
    for (int row = 0; row < rows; ++row) {
        const QModelIndex index = model->index(row, 0);
        if (!index.isValid()) {
            continue;
        }
        const QRect rect = m_view->visualRect(index);
        if (rect.width() <= 0 || rect.height() <= 0 || !rect.intersects(area)) {
            continue;
        }
        const int id = model->data(index, Qt::UserRole + KisAbstractResourceModel::Id).toInt();
        if (id > 0) {
            ids.insert(id);
        }
    }
    return ids;
}

void KisPresetStrokePreviewCache::scheduleProcessing()
{
    if (m_processing || m_queue.isEmpty() || !m_resourceManager) {
        return;
    }
    if (!m_processTimer.isActive()) {
        m_processTimer.start();
    }
}

void KisPresetStrokePreviewCache::processQueue()
{
    if (m_processing || !m_resourceManager) {
        return;
    }

    // Only the previews on screen matter. Requests left over from an earlier
    // scroll position would otherwise delay the visible rows by many seconds.
    if (m_view) {
        if (!m_view->isVisible()) {
            m_queue.clear();
            return;
        }
        const QSet<int> visible = visibleResourceIds();
        for (int index = m_queue.size() - 1; index >= 0; --index) {
            if (!visible.contains(m_queue.at(index).resourceId)) {
                m_queue.removeAt(index);
            }
        }
    }

    while (!m_queue.isEmpty()) {
        Request request = m_queue.takeFirst();
        if (m_versions.value(request.resourceId, 0) != request.version) {
            continue;
        }
        if (entryIsCurrent(request.resourceId, request.signature)) {
            continue;
        }

        KoResourceSP resource = KisResourceModelProvider::resourceModel(ResourceType::PaintOpPresets)->resourceForId(request.resourceId);
        KisPaintOpPresetSP preset = resource.dynamicCast<KisPaintOpPreset>();
        if (!preset) {
            Entry entry;
            entry.signature = request.signature;
            entry.loaded = true;
            entry.image = renderFallbackStrokePreview(m_previewSize,
                                                      request.paintOpId,
                                                      request.brushSize);
            entry.unsupported = entry.image.isNull();
            m_cache.insert(request.resourceId, entry);
            notifyView();
            continue;
        }

        request.paintOpId = preset->paintOp().id();
        if (preset->settings()) {
            request.brushSize = preset->settings()->paintOpSize();
        }

        if (!m_proxyConnections.contains(request.resourceId) || !m_proxyConnections.value(request.resourceId)) {
            QPointer<KisPaintOpPresetUpdateProxy> proxy = preset->updateProxy();
            if (proxy) {
                const int resourceId = request.resourceId;
                m_proxyConnections.insert(
                    resourceId,
                    connect(proxy.data(), &KisPaintOpPresetUpdateProxy::sigSettingsChanged,
                            this, [this, resourceId]() {
                                invalidateResource(resourceId);
                            }));
            }
        }

        const QString path = diskCachePath(request.resourceId, request.signature);

        if (!KisPresetLivePreviewView::isEngineSupported(request.paintOpId)) {
            const QImage fallback = renderFallbackStrokePreview(m_previewSize,
                                                                request.paintOpId,
                                                                request.brushSize);
            Entry entry;
            entry.signature = request.signature;
            entry.loaded = true;
            entry.image = fallback;
            entry.unsupported = fallback.isNull();
            m_cache.insert(request.resourceId, entry);
            QDir().mkpath(QFileInfo(path).absolutePath());
            if (!fallback.isNull()) {
                fallback.save(path, "PNG");
            }
            notifyView();
            continue;
        }

        if (m_renderer && m_renderer->isPreviewGenerationInProgress()) {
            // The previous stroke is still being added to the renderer.
            // Keep the request and retry shortly instead of stalling.
            m_queue.prepend(request);
            m_processTimer.start(50);
            return;
        }

        if (!m_renderer) {
            m_renderer = new KisPresetLivePreviewView(nullptr);
            m_renderer->setAttribute(Qt::WA_DontShowOnScreen, true);
            m_renderer->setTransparentBackground(true);
            m_renderer->resize(m_previewSize);
            m_renderer->setup(m_resourceManager);
            QPalette palette = m_renderer->palette();
            palette.setColor(QPalette::Window, previewBackground);
            palette.setColor(QPalette::Text, previewForeground);
            m_renderer->setPalette(palette);
            connect(m_renderer, &KisPresetLivePreviewView::previewImageReady,
                    this, [this](const QImage &image) {
                        onPreviewReady(image);
                    });
        }

        m_current = request;
        m_processing = true;
        m_watchdog.start();
        m_renderer->setCurrentPreset(preset);
        m_renderer->renderPreviewNow();
        if (!m_processing) {
            // Completed synchronously.
            scheduleProcessing();
        }
        return;
    }
}

void KisPresetStrokePreviewCache::onPreviewReady(const QImage &image)
{
    if (!m_processing) {
        return;
    }
    m_watchdog.stop();
    const Request request = m_current;
    m_current = Request();
    m_processing = false;

    if (request.resourceId > 0 &&
            m_versions.value(request.resourceId, 0) == request.version) {
        Entry entry;
        entry.signature = request.signature;
        entry.loaded = true;
        entry.image = image;
        if (!imageHasContent(entry.image)) {
            // Engines that need existing pixels (smudge, deform, filter, grid)
            // render nothing on the empty preview layer. Use a drawn stroke.
            entry.image = renderFallbackStrokePreview(m_previewSize,
                                                      request.paintOpId,
                                                      request.brushSize);
        }
        entry.unsupported = !imageHasContent(entry.image);
        if (entry.unsupported) {
            entry.image = QImage();
        }
        m_cache.insert(request.resourceId, entry);
        m_retryAfter.remove(request.resourceId);
        const QString path = diskCachePath(request.resourceId, request.signature);
        QDir().mkpath(QFileInfo(path).absolutePath());
        if (!entry.image.isNull()) {
            entry.image.save(path, "PNG");
        }
        notifyView();
    }

    scheduleProcessing();
}

void KisPresetStrokePreviewCache::onWatchdogTimeout()
{
    if (!m_processing) {
        return;
    }

    const Request request = m_current;
    m_current = Request();
    m_processing = false;

    if (request.resourceId > 0 &&
            m_versions.value(request.resourceId, 0) == request.version) {
        // Show a drawn stroke now, then try the live render again after a
        // cooldown instead of losing the preview layout for this preset.
        Entry entry;
        entry.signature = request.signature;
        entry.loaded = true;
        entry.image = renderFallbackStrokePreview(m_previewSize,
                                                  request.paintOpId,
                                                  request.brushSize);
        entry.unsupported = entry.image.isNull();
        m_cache.insert(request.resourceId, entry);
        m_retryAfter.insert(request.resourceId,
                            QDateTime::currentMSecsSinceEpoch() + retryCooldownMs);
        notifyView();
    }

    // The renderer is stuck in a generation that will not finish. Drop it and
    // build a fresh one for the next preset.
    dropRenderer();

    scheduleProcessing();
}
