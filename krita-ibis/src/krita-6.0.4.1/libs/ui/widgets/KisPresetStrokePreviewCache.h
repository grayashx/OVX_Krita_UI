/*
 * SPDX-FileCopyrightText: 2026 Krita contributors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later
 */

#ifndef KIS_PRESET_STROKE_PREVIEW_CACHE_H
#define KIS_PRESET_STROKE_PREVIEW_CACHE_H

#include <QHash>
#include <QImage>
#include <QList>
#include <QMetaObject>
#include <QObject>
#include <QPointer>
#include <QSet>
#include <QSize>
#include <QTimer>

class KoCanvasResourceProvider;
class KisPresetLivePreviewView;
class QAbstractItemView;
class QModelIndex;

/**
 * Lazy, asynchronous brush stroke previews for the Brush Presets docker.
 *
 * The strokes are rendered by Krita's existing KisPresetLivePreviewView,
 * the same widget that draws the brush stroke preview in the Brush Editor.
 * Requests come from the delegate while it paints visible items only, are
 * rendered one at a time on the event loop, and are cached by resource id
 * plus the resource content signature. Finished previews are also stored in
 * the user cache directory so they appear at once on later runs.
 */
class KisPresetStrokePreviewCache : public QObject
{
public:
    explicit KisPresetStrokePreviewCache(QObject *parent = nullptr);
    ~KisPresetStrokePreviewCache() override;

    void setResourceManager(KoCanvasResourceProvider *resourceManager);
    void setView(QAbstractItemView *view);
    void setPreviewSize(const QSize &size);

    /// Returns the cached stroke preview, or queues a lazy render and returns null.
    QImage imageForIndex(const QModelIndex &index);
    /// True when a preset has finished loading and its engine has no stroke preview.
    bool unsupportedForIndex(const QModelIndex &index) const;

    /// Drops the preview for a preset when its settings or stored file change.
    void invalidateResource(int resourceId);
    void clear();

private:
    struct Entry {
        QString signature;
        QImage image;
        bool loaded = false;
        bool unsupported = false;
    };

    struct Request {
        int resourceId = -1;
        QString signature;
        QString paintOpId;
        qreal brushSize = 8.0;
        quint64 version = 0;
    };

    void enqueue(int resourceId, const QString &signature);
    void scheduleProcessing();
    void processQueue();
    void onPreviewReady(const QImage &image);
    void onWatchdogTimeout();
    void notifyView();
    void dropRenderer();
    QSet<int> visibleResourceIds() const;
    bool entryIsCurrent(int resourceId, const QString &signature) const;
    QString diskCachePath(int resourceId, const QString &signature) const;

    KoCanvasResourceProvider *m_resourceManager = nullptr;
    QPointer<QAbstractItemView> m_view;
    KisPresetLivePreviewView *m_renderer = nullptr;
    QSize m_previewSize = QSize(480, 120);

    QHash<int, Entry> m_cache;
    QHash<int, quint64> m_versions;
    QHash<int, QMetaObject::Connection> m_proxyConnections;
    QHash<int, qint64> m_retryAfter;
    QList<Request> m_queue;
    QTimer m_processTimer;
    QTimer m_watchdog;
    bool m_processing = false;
    Request m_current;
};

#endif // KIS_PRESET_STROKE_PREVIEW_CACHE_H
