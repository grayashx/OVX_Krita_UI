/*
 *    This file is part of the KDE project
 *    SPDX-FileCopyrightText: 2002 Patrick Julien <freak@codepimps.org>
 *    SPDX-FileCopyrightText: 2007 Jan Hambrecht <jaham@gmx.net>
 *    SPDX-FileCopyrightText: 2007 Sven Langkamp <sven.langkamp@gmail.com>
 *    SPDX-FileCopyrightText: 2011 Srikanth Tiyyagura <srikanth.tulasiram@gmail.com>
 *    SPDX-FileCopyrightText: 2011 José Luis Vergara <pentalis@gmail.com>
 *    SPDX-FileCopyrightText: 2013 Sascha Suelzer <s.suelzer@gmail.com>
 *    SPDX-FileCopyrightText: 2020 Agata Cacko <cacko.azh@gmail.com>
 *
 *    SPDX-License-Identifier: LGPL-2.0-or-later
 */

#include "KisTagChooserWidget.h"

#include <QDebug>
#include <QDir>
#include <QFileInfo>
#include <QGridLayout>
#include <QComboBox>
#include <QItemSelectionModel>
#include <QListView>
#include <QMessageBox>
#include <QSignalBlocker>

#include <kconfig.h>
#include <kconfiggroup.h>
#include <ksharedconfig.h>
#include <klocalizedstring.h>
#include <kis_assert.h>
#include <KisSqueezedComboBox.h>

#include <KoIcon.h>

#include "KisTagToolButton.h"
#include <KisTagResourceModel.h>

class Q_DECL_HIDDEN KisTagChooserWidget::Private
{
public:
    QComboBox *comboBox;
    QListView *tagListView {0};
    KisTagToolButton *tagToolButton;
    KisTagModel *model;
    KisTagSP cachedTag;
    QString resourceType;
    bool sidebarMode {false};
    QScopedPointer<KisTagModel> allTagsModel;
};

KisTagChooserWidget::KisTagChooserWidget(KisTagModel *model, QString resourceType, QWidget* parent)
    : QWidget(parent)
    , d(new Private)
{
    d->resourceType = resourceType;

    d->comboBox = new QComboBox(this);
    d->comboBox->setToolTip(i18n("Tag"));
    d->comboBox->setSizePolicy(QSizePolicy::Policy::Expanding , QSizePolicy::Policy::Fixed);

    // Allow the combo box to not depend on content size.
    // Removing below code will cause the QComboBox when inside a QSplitter to have a width
    // equal to the longest QComboBox item regardless of size policy.
    d->comboBox->setMinimumContentsLength(1);
    d->comboBox->setSizeAdjustPolicy(QComboBox::SizeAdjustPolicy::AdjustToMinimumContentsLengthWithIcon);

    d->comboBox->setInsertPolicy(QComboBox::InsertAlphabetically);
    model->sort(KisAllTagsModel::Name);
    d->comboBox->setModel(model);

    d->model = model;
    d->allTagsModel.reset(new KisTagModel(resourceType));
    d->allTagsModel->setTagFilter(KisTagModel::ShowAllTags);

    // Vertical tag list used in sidebar mode (Brush Presets docker).
    // It shares the existing tag model with the combobox.
    d->tagListView = new QListView(this);
    d->tagListView->setModel(model);
    d->tagListView->setSelectionMode(QAbstractItemView::SingleSelection);
    d->tagListView->setEditTriggers(QAbstractItemView::NoEditTriggers);
    d->tagListView->setHorizontalScrollBarPolicy(Qt::ScrollBarAlwaysOff);
    d->tagListView->setTextElideMode(Qt::ElideRight);
    d->tagListView->hide();

    connect(d->tagListView->selectionModel(), &QItemSelectionModel::currentChanged,
            this, [this](const QModelIndex &current, const QModelIndex &) {
        if (!d->sidebarMode || !current.isValid()) return;
        if (d->comboBox->currentIndex() != current.row()) {
            d->comboBox->setCurrentIndex(current.row());
        }
    });

    QGridLayout* comboLayout = new QGridLayout(this);

    comboLayout->addWidget(d->comboBox, 0, 0);

    d->tagToolButton = new KisTagToolButton(this);
    d->tagToolButton->setToolTip(i18n("Tag options"));
    comboLayout->addWidget(d->tagToolButton, 0, 1);

    comboLayout->setSpacing(0);
    comboLayout->setContentsMargins(0, 0, 0, 0);
    comboLayout->setColumnStretch(0, 3);
    this->setEnabled(true);

    connect(d->comboBox, SIGNAL(currentIndexChanged(int)),
            this, SLOT(tagChanged(int)));
    connect(d->comboBox, QOverload<int>::of(&QComboBox::currentIndexChanged),
            this, [this](int) { syncTagListSelection(); });

    connect(d->tagToolButton, SIGNAL(popupMenuAboutToShow()),
            this, SLOT (tagToolContextMenuAboutToShow()));

    connect(d->tagToolButton, SIGNAL(newTagRequested(QString)),
            this, SLOT(addTag(QString)));

    connect(d->tagToolButton, SIGNAL(deletionOfCurrentTagRequested()),
            this, SLOT(tagToolDeleteCurrentTag()));

    connect(d->tagToolButton, SIGNAL(renamingOfCurrentTagRequested(const QString&)),
            this, SLOT(tagToolRenameCurrentTag(const QString&)));

    connect(d->tagToolButton, SIGNAL(undeletionOfTagRequested(KisTagSP)),
            this, SLOT(tagToolUndeleteLastTag(KisTagSP)));


    // Workaround for handling tag selection deselection when model resets.
    // Occurs when model changes under the user e.g. +/- a resource storage.
    connect(d->model, SIGNAL(modelAboutToBeReset()), this, SLOT(cacheSelectedTag()));
    connect(d->model, SIGNAL(modelReset()), this, SLOT(restoreTagFromCache()));
    connect(d->model, &QAbstractItemModel::modelReset, this, [this]() { syncTagListSelection(); });
    connect(d->model, &QAbstractItemModel::rowsInserted, this, [this](const QModelIndex &, int, int) { syncTagListSelection(); });
    connect(d->model, &QAbstractItemModel::rowsRemoved, this, [this](const QModelIndex &, int, int) { syncTagListSelection(); });
    connect(d->model, &QAbstractItemModel::layoutChanged, this, [this]() { syncTagListSelection(); });
    connect(d->allTagsModel.data(), SIGNAL(dataChanged(const QModelIndex&, const QModelIndex&, const QVector<int>&)),
            this, SLOT(slotTagModelDataChanged(const QModelIndex&, const QModelIndex&, const QVector<int>&)));

}

KisTagChooserWidget::~KisTagChooserWidget()
{
    delete d;
}

void KisTagChooserWidget::tagToolDeleteCurrentTag()
{
    KisTagSP currentTag = currentlySelectedTag();
    if (!currentTag.isNull() && currentTag->id() >= 0) {
        d->model->setTagInactive(currentTag);
        {
            QSignalBlocker comboBlocker(d->comboBox);
            d->model->sort(KisAllTagsModel::Name);
            d->comboBox->setCurrentIndex(0);
        }
        syncTagListSelection();
        tagChanged(d->comboBox->currentIndex());
    }
}

void KisTagChooserWidget::tagChanged(int tagIndex)
{
    if (tagIndex >= 0) {
        KisTagSP tag = currentlySelectedTag();
        if (tag.isNull()) {
            return;
        }
        d->tagToolButton->setCurrentTag(tag);
        KConfigGroup group =  KSharedConfig::openConfig()->group("SelectedTags");
        group.writeEntry(d->resourceType, tag->url());
        // Do not sort here: sorting after the combobox has picked a row moves
        // the selected tag to another row and selects the wrong tag.
        syncTagListSelection();
        Q_EMIT sigTagChosen(tag);
    } else {
        setCurrentIndex(0);
    }
}

void KisTagChooserWidget::tagToolRenameCurrentTag(const QString& tagName)
{
    KisTagSP tag = currentlySelectedTag();
    bool canRenameCurrentTag = !tag.isNull() && (tagName != tag->name());

    if (tagName == KisAllTagsModel::urlAll() || tagName == KisAllTagsModel::urlAllUntagged()) {
        QMessageBox::information(this, i18nc("Dialog title", "Can't rename the tag"), i18nc("Dialog message", "You can't use this name for your custom tags."), QMessageBox::Ok);
        return;
    }

    bool result = false;

    if (canRenameCurrentTag && !tagName.isEmpty()) {
         result = d->model->renameTag(tag, tagName, false);

        if (!result) {
            KisTagSP tagToRemove = d->model->tagForUrl(tagName);

            if (tagToRemove &&
                QMessageBox::question(this, i18nc("Dialog title", "Remove existing tag with that name?"),
                i18nc("Dialog message (the arguments are both somewhat user readable nouns or adjectives (names of the tags), can be treated as nouns since they represent the tags)",
                "A tag with this unique name already exists. In order to continue renaming, the existing tag needs to be removed. Do you want to continue?\n"
                "Tag to be removed: %1\n"
                "Tag's unique name: %2", tagToRemove->name(), tagToRemove->url()), QMessageBox::Yes | QMessageBox::Cancel, QMessageBox::Cancel) != QMessageBox::Cancel) {
                result = d->model->renameTag(tag, tagName, true);
                KIS_SAFE_ASSERT_RECOVER_RETURN(result);
            }
        }
    }

    if (result) {
        KisTagSP renamedTag = d->model->tagForUrl(tagName);
        KIS_SAFE_ASSERT_RECOVER_RETURN(renamedTag);
        {
            QSignalBlocker comboBlocker(d->comboBox);
            d->model->sort(KisAllTagsModel::Name);
            const QModelIndex idx = d->model->indexForTag(renamedTag);
            if (idx.isValid()) {
                d->comboBox->setCurrentIndex(idx.row());
            }
        }
        d->tagToolButton->setCurrentTag(renamedTag);
        syncTagListSelection();
        Q_EMIT sigTagChosen(renamedTag);
    }
}

void KisTagChooserWidget::tagToolUndeleteLastTag(KisTagSP tag)
{
    bool success = d->model->setTagActive(tag);
    if (success) {
        KisTagSP current = currentlySelectedTag();
        {
            QSignalBlocker comboBlocker(d->comboBox);
            d->model->sort(KisAllTagsModel::Name);
            const QModelIndex currentIdx = current ? d->model->indexForTag(current) : QModelIndex();
            if (currentIdx.isValid()) {
                d->comboBox->setCurrentIndex(currentIdx.row());
            }
        }
        syncTagListSelection();
        Q_EMIT sigTagChosen(current ? current : currentlySelectedTag());
    }
}

void KisTagChooserWidget::cacheSelectedTag()
{
    d->cachedTag = currentlySelectedTag();
}

void KisTagChooserWidget::restoreTagFromCache()
{
    if (d->cachedTag) {
        QModelIndex cachedIndex = d->model->indexForTag(d->cachedTag);
        setCurrentIndex(cachedIndex.row());
        d->cachedTag = nullptr;
    }
}

void KisTagChooserWidget::slotTagModelDataChanged(const QModelIndex &topLeft, const QModelIndex &bottomRight, const QVector<int> roles)
{
    // we care only about the check status
    if (!roles.isEmpty() && !roles.contains(Qt::CheckStateRole)) {
        return;
    }

    const QModelIndex currIdx =
            d->allTagsModel->indexForTag(d->tagToolButton->undeletionCandidate());

    if (currIdx.isValid() &&
        currIdx.row() >= topLeft.row() && currIdx.row() <= bottomRight.row() &&
        currIdx.column() >= topLeft.column() && currIdx.column() <= bottomRight.column()) {

        const bool isNowActive = d->allTagsModel->data(currIdx, Qt::CheckStateRole).toBool();

        if (isNowActive) {
            d->tagToolButton->setUndeletionCandidate(KisTagSP());
        }
    }

    for (int row = topLeft.row(); row <= bottomRight.row(); row++) {
        for (int column = topLeft.column(); column <= bottomRight.column(); column++) {
            const QModelIndex idx = d->allTagsModel->index(row, column);

            const bool isActive = d->allTagsModel->data(idx, Qt::CheckStateRole).toBool();

            if (idx != currIdx && !isActive) {
                d->tagToolButton->setUndeletionCandidate(d->allTagsModel->tagForIndex(idx));
                break;
            }
        }
    }
}

void KisTagChooserWidget::syncTagListSelection()
{
    if (!d->tagListView || !d->tagListView->selectionModel()) return;

    const int row = d->comboBox->currentIndex();
    QSignalBlocker blocker(d->tagListView->selectionModel());
    const QModelIndex index = (row >= 0 && row < d->model->rowCount())
            ? d->model->index(row, 0) : QModelIndex();
    if (index.isValid()) {
        d->tagListView->setCurrentIndex(index);
        d->tagListView->scrollTo(index, QAbstractItemView::EnsureVisible);
    } else {
        d->tagListView->clearSelection();
        d->tagListView->setCurrentIndex(QModelIndex());
    }
}

void KisTagChooserWidget::setSidebarMode(bool sidebar)
{
    if (d->sidebarMode == sidebar) return;
    d->sidebarMode = sidebar;

    QGridLayout *comboLayout = qobject_cast<QGridLayout*>(layout());
    if (!comboLayout) return;

    comboLayout->removeWidget(d->comboBox);
    comboLayout->removeWidget(d->tagListView);
    comboLayout->removeWidget(d->tagToolButton);

    if (sidebar) {
        d->comboBox->hide();
        comboLayout->addWidget(d->tagListView, 0, 0);
        comboLayout->addWidget(d->tagToolButton, 1, 0);
        comboLayout->setColumnStretch(0, 1);
        comboLayout->setColumnStretch(1, 0);
        comboLayout->setRowStretch(0, 1);
        setSizePolicy(QSizePolicy::Expanding, QSizePolicy::Expanding);
        setMinimumWidth(50);
        setMaximumWidth(QWIDGETSIZE_MAX);
        d->tagListView->show();
        syncTagListSelection();
    } else {
        d->tagListView->hide();
        comboLayout->addWidget(d->comboBox, 0, 0);
        comboLayout->addWidget(d->tagToolButton, 0, 1);
        comboLayout->setColumnStretch(0, 3);
        comboLayout->setColumnStretch(1, 0);
        comboLayout->setRowStretch(0, 0);
        comboLayout->setRowStretch(1, 0);
        setMinimumWidth(0);
        setMaximumWidth(QWIDGETSIZE_MAX);
        setSizePolicy(QSizePolicy::Expanding, QSizePolicy::Fixed);
        d->comboBox->show();
    }
    comboLayout->setSpacing(0);
    comboLayout->setContentsMargins(0, 0, 0, 0);
}

void KisTagChooserWidget::setCurrentIndex(int index)
{
    d->comboBox->setCurrentIndex(index);
    syncTagListSelection();
}

int KisTagChooserWidget::currentIndex() const
{
    return d->comboBox->currentIndex();
}

void KisTagChooserWidget::setCurrentItem(const QString &tag)
{
    for (int i = 0; i < d->model->rowCount(); i++) {
        QModelIndex index = d->model->index(i, 0);
        QString currentRowTag = d->model->data(index, Qt::UserRole + KisAllTagsModel::Url).toString();
        if (currentRowTag == tag) {
            setCurrentIndex(i);
        }
    }
}

void KisTagChooserWidget::addTag(const QString &tag)
{
    addTag(tag, 0);
}

QMessageBox::ButtonRole KisTagChooserWidget::overwriteTagDialog(KisTagChooserWidget* parent, bool tagIsActive)
{
    QString undeleteOption = !tagIsActive ? i18nc("Option in a dialog to undelete (reactivate) existing tag with its old assigned resources", "Restore previous tag")
                                      : i18nc("Option in a dialog to use existing tag with its old assigned resources", "Use existing tag");
    QMessageBox question = QMessageBox(QMessageBox::Question,
        i18nc("Dialog title", "Overwrite tag?"),
        i18nc("Question to the user in a dialog about creating a tag",
              "A tag with this unique name already exists. Do you want to replace it?")
    );
    question.setParent(parent);
    question.addButton(
        i18nc("Option in a dialog to discard the previously existing tag and creating a new one in its place",
              "Replace (overwrite) tag"),
        QMessageBox::DestructiveRole
    );
    question.addButton(undeleteOption, QMessageBox::AcceptRole);
    question.addButton(QMessageBox::Cancel);
    question.exec();
    return question.buttonRole(question.clickedButton());
}

void KisTagChooserWidget::addTag(const QString &tagName, KoResourceSP resource)
{
    if (tagName == KisAllTagsModel::urlAll() || tagName == KisAllTagsModel::urlAllUntagged()) {
        QMessageBox::information(this, i18nc("Dialog title", "Can't create the tag"), i18nc("Dialog message", "You can't use this name for your custom tags."), QMessageBox::Ok);
        return;
    }

    if (tagName.isEmpty()) return;

    KisTagSP tagForUrl = d->model->tagForUrl(tagName);
    if (!tagForUrl.isNull()) {
        int response = overwriteTagDialog(this, tagForUrl->active());
        if (response == QMessageBox::AcceptRole) { // Undelete
            d->model->setTagActive(tagForUrl);
            if (!resource.isNull()) {
                KisTagResourceModel(d->resourceType).tagResources(tagForUrl, QVector<int>() << resource->resourceId());
            }
            d->model->sort(KisAllTagsModel::Name);
            return;
        } else if (response == QMessageBox::RejectRole) { // Cancel
            return;
        }
    }
    KisTagSP current = currentlySelectedTag();
    QVector<KoResourceSP> resources = (resource.isNull() ? QVector<KoResourceSP>() : (QVector<KoResourceSP>() << resource));
    d->model->addTag(tagName, true, resources); // this will overwrite the tag
    {
        QSignalBlocker comboBlocker(d->comboBox);
        d->model->sort(KisAllTagsModel::Name);
        const QModelIndex currentIdx = current ? d->model->indexForTag(current) : QModelIndex();
        if (currentIdx.isValid()) {
            d->comboBox->setCurrentIndex(currentIdx.row());
        }
    }
    syncTagListSelection();
}

void KisTagChooserWidget::addTag(KisTagSP tag, KoResourceSP resource)
{
    if (tag->name() == KisAllTagsModel::urlAll() || tag->name() == KisAllTagsModel::urlAllUntagged()) {
        QMessageBox::information(this, i18nc("Dialog title", "Can't rename the tag"), i18nc("Dialog message", "You can't use this name for your custom tags."), QMessageBox::Ok);
        return;
    }

    KisTagSP tagForUrl = d->model->tagForUrl(tag->url());
    if (!tagForUrl.isNull()) {
        int response = overwriteTagDialog(this, tagForUrl->active());
        if (response == QMessageBox::AcceptRole) { // Undelete
            d->model->setTagActive(tagForUrl);
            if (!resource.isNull()) {
                KisTagResourceModel(d->resourceType).tagResources(tagForUrl, QVector<int>() << resource->resourceId());
            }
            d->model->sort(KisAllTagsModel::Name);
            return;
        } else if (response == QMessageBox::RejectRole) { // Cancel
            return;
        }
    }
    KisTagSP current = currentlySelectedTag();
    QVector<KoResourceSP> resources = (resource.isNull() ? QVector<KoResourceSP>() : (QVector<KoResourceSP>() << resource));
    d->model->addTag(tag, true, resources); // this will overwrite the tag
    {
        QSignalBlocker comboBlocker(d->comboBox);
        d->model->sort(KisAllTagsModel::Name);
        const QModelIndex currentIdx = current ? d->model->indexForTag(current) : QModelIndex();
        if (currentIdx.isValid()) {
            d->comboBox->setCurrentIndex(currentIdx.row());
        }
    }
    syncTagListSelection();
}

KisTagSP KisTagChooserWidget::currentlySelectedTag()
{
    int row = d->comboBox->currentIndex();
    if (row < 0) {
        return nullptr;
    }

    QModelIndex index = d->model->index(row, 0);
    KisTagSP tag =  d->model->tagForIndex(index);
    return tag;
}

void KisTagChooserWidget::updateIcons()
{
    d->tagToolButton->loadIcon();
}

void KisTagChooserWidget::tagToolContextMenuAboutToShow()
{
    /* only enable the save button if the selected tag set is editable */
    if (currentlySelectedTag()) {
        d->tagToolButton->readOnlyMode(currentlySelectedTag()->id() < 0);
    }
    else {
        d->tagToolButton->readOnlyMode(true);
    }
}
