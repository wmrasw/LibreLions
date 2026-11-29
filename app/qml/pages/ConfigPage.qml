import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic
import QtQuick.Dialogs
import HuskarUI.Basic
import "../components"

Item {
    id: root
    // Canonical-only page: device readiness / capabilities come from the nested
    // CanonicalState view; the flat dev map is no longer read.  Local profiles
    // and their file logic are unchanged (backend profile API).
    property var canonical: ({})
    function canonicalSection(name) {
        var value = root.canonical ? root.canonical[name] : null;
        return (value && typeof value === "object") ? value : null;
    }
    // 设备是否就绪只读 canonical.status；空 canonical / 无设备为未就绪。
    function deviceReady() {
        var status = canonicalSection("status");
        return !!(status && status.ok === true);
    }
    property var profiles: []
    property string draftName: ""
    property string pendingId: ""
    property string pendingName: ""
    // 完整还原待确认的备份文件（FileDialog 选中后暂存，确认弹窗执行）。
    property string pendingRestorePath: ""
    property bool onboardVisible: false
    // 恢复出厂是危险操作：强调色固定红色，不跟随主题强调色。
    readonly property color factoryRed: "#E5484D"
    readonly property color factoryRedHover: "#F06A6A"
    readonly property color factoryRedActive: "#C93C42"

    // Phase 0 能力门控：profiles 不可用隐藏本地配置区，factory_reset 不可用
    // 隐藏恢复出厂区；canonical.capabilities 缺失时全部保持可见（NANO68 不变）。
    readonly property bool profilesEnabled: featureEnabled("profiles")
    readonly property bool factoryResetEnabled: featureEnabled("factory_reset")
    // 完整备份/还原卡片：backup 能力；旧后端无 canonical.capabilities 时保持可见。
    readonly property bool fullBackupEnabled: featureEnabled("backup")

    function featureEnabled(capKey) {
        var caps = canonicalSection("capabilities");
        if (!caps || typeof caps !== "object")
            return true;
        var value = caps[capKey];
        if (value === undefined && typeof capKey === "string" && capKey.indexOf(".") > 0)
            value = caps[capKey.split(".")[0]];
        if (value === undefined)
            return true;
        return value === true;
    }

    function reload() {
        profiles = backend.profileList();
        var active = false;
        for (var i = 0; i < profiles.length; i++)
            if (profiles[i].active) active = true;
        onboardVisible = root.deviceReady() && !active;
    }

    function notifyResult(r) {
        if (!r || !r.message) return;
        if (backend.message !== r.message)
            backend.showToast(r.message);
    }

    function doFactoryReset() {
        // 异步执行：备份 + 0xEE + 等待 2s + 回读都在后台线程，QML 不阻塞等待返回值。
        // 完成/失败由 operationFinished 统一收尾（reload 或 toast）。
        var r = backend.factoryResetAsync();
        if (!r || r.ok !== true) root.notifyResult(r);
    }

    function beginFullBackup() {
        // 保存对话框：沿用导出配置的 currentFolder/currentFile 逻辑，
        // 默认文件名来自 backend.suggestBackupPath()。
        var name = "";
        if (typeof backend.suggestBackupPath === "function")
            name = String(backend.suggestBackupPath() || "");
        if (!name)
            name = qsTr("完整备份") + ".json";
        var folder = backupFileDialog.currentFolder ? backupFileDialog.currentFolder.toString() : "";
        var prefix = "file:///";
        if (folder.indexOf("file:///") === 0 && folder.length > 8)
            prefix = folder.replace(/\/+$/, "") + "/";
        backupFileDialog.currentFile = prefix + encodeURIComponent(name);
        backupFileDialog.open();
    }

    function beginFullRestore(fileUrl) {
        if (!fileUrl)
            return;
        pendingRestorePath = String(fileUrl);
        fullRestoreConfirmDialog.open();
    }

    function runFullBackup(fileUrl) {
        if (!fileUrl)
            return;
        // 旧后端没有异步入口时退回同步 API（会阻塞到备份完成，行为与旧版一致）。
        if (typeof backend.backupAsync === "function") {
            var pending = backend.backupAsync(fileUrl);
            if (!pending || pending.ok !== true)
                root.notifyResult(pending);
            return;
        }
        if (typeof backend.backup !== "function")
            return;
        var legacy = backend.backup(fileUrl);
        if (!legacy || legacy.ok !== true)
            root.notifyResult(legacy);
    }

    function runFullRestore(fileUrl) {
        if (!fileUrl)
            return;
        // 旧后端没有异步入口时退回同步 API（含 pre-restore 与回滚校验）。
        if (typeof backend.restoreAsync === "function") {
            var pending = backend.restoreAsync(fileUrl);
            if (!pending || pending.ok !== true)
                root.notifyResult(pending);
            return;
        }
        if (typeof backend.restore !== "function")
            return;
        var legacy = backend.restore(fileUrl);
        if (!legacy || legacy.ok !== true)
            root.notifyResult(legacy);
    }

    function openCreate() {
        draftName = qsTr("配置 ") + (profiles.length + 1);
        createDialog.open();
    }

    function openRename(item) {
        draftName = item.name;
        pendingId = item.id;
        renameDialog.open();
    }

    function beginApply(item) {
        pendingId = item.id;
        pendingName = item.name;
        applyDialog.open();
    }

    function beginDelete(item) {
        pendingId = item.id;
        pendingName = item.name;
        deleteDialog.open();
    }

    function suggestedExportName(name) {
        var base = String(name || qsTr("配置")).trim();
        base = base.replace(/[\\/:*?"<>|]/g, "_");
        if (/\.json$/i.test(base))
            base = base.substring(0, base.length - 5);
        if (!base)
            base = qsTr("配置");
        return base + ".json";
    }

    function beginExport(item) {
        pendingId = item.id;
        pendingName = item.name;
        var fileName = suggestedExportName(item.name);
        var folder = exportDialog.currentFolder ? exportDialog.currentFolder.toString() : "";
        var prefix = "file:///";
        if (folder.indexOf("file:///") === 0 && folder.length > 8)
            prefix = folder.replace(/\/+$/, "") + "/";
        exportDialog.currentFile = prefix + encodeURIComponent(fileName);
        exportDialog.open();
    }

    function dismissForWork(dialog) {
        var was = dialog.animationEnabled;
        dialog.animationEnabled = false;
        dialog.close();
        dialog.animationEnabled = was;
    }

    Component.onCompleted: reload()
    // 设备状态刷新由 backend.updated -> onUpdated 统一驱动（canonical 同源 notify），
    // 不再监听扁平 dev 变化。
    onVisibleChanged: if (visible) { reload(); if (profileList) profileList.positionViewAtBeginning(); }

    Connections {
        target: backend
        function onProfilesChanged() { root.reload(); }
        function onUpdated() { root.reload(); }
        function onOperationFinished(op, result) {
            if (op !== "factoryReset" && op !== "backup" && op !== "restore")
                return;
            // 成功提示已由 backend.message 的全局 toast 展示；失败时保持当前页。
            if (result && result.ok === true) root.reload();
            else root.notifyResult(result);
        }
    }


    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 20
        spacing: 14

        RowLayout {
            objectName: "profilesSection"
            Layout.fillWidth: true
            visible: root.profilesEnabled
            spacing: 12

            ColumnLayout {
                spacing: 4
                HusText {
                    text: qsTr("本地配置")
                    font.bold: true
                    font.pixelSize: HusTheme.Primary.fontPrimarySizeHeading4
                    color: HusTheme.Primary.colorTextPrimary
                }
                HusText {
                    text: qsTr("配置保存在这台电脑上，不写入键盘板载存储。")
                    font.pixelSize: 12
                    color: HusTheme.Primary.colorTextTertiary
                }
            }

            Item { Layout.fillWidth: true }

            HusButton {
                focusPolicy: Qt.NoFocus
                text: qsTr("导入配置")
                onClicked: importDialog.open()
            }
            HusButton {
                focusPolicy: Qt.NoFocus
                text: qsTr("新建配置")
                type: HusButton.Type_Primary
                enabled: root.deviceReady()
                onClicked: root.openCreate()
            }
        }

        RowLayout {
            Layout.fillWidth: true
            visible: root.profilesEnabled
            spacing: 8
            HusText {
                text: qsTr("我的配置")
                font.bold: true
                font.pixelSize: 13
                color: HusTheme.Primary.colorTextSecondary
            }
            HusText {
                text: root.profiles.length > 0 ? ("（" + root.profiles.length + "）") : ""
                font.pixelSize: 12
                color: HusTheme.Primary.colorTextTertiary
            }
            Item { Layout.fillWidth: true }
            HusText {
                text: backend.deviceName
                font.pixelSize: 11
                color: HusTheme.Primary.colorTextTertiary
            }
        }

        Rectangle {
            objectName: "profilesListCard"
            Layout.fillWidth: true
            Layout.fillHeight: true
            visible: root.profilesEnabled
            radius: 10
            color: HusTheme.Primary.colorBgContainer
            clip: true

            Rectangle {
                id: onboardRow
                visible: root.onboardVisible
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.top: parent.top
                anchors.leftMargin: 10
                anchors.rightMargin: 10
                anchors.topMargin: 10
                height: 70
                radius: 8
                color: HusTheme.Primary.colorFillQuaternary
                border.color: HusTheme.Primary.colorPrimary
                border.width: 1.4

                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 14
                    anchors.rightMargin: 10
                    spacing: 12

                    Rectangle {
                        width: 38
                        height: 38
                        radius: 8
                        color: HusTheme.Primary.colorPrimary
                        HusText {
                            anchors.centerIn: parent
                            text: qsTr("板载")
                            font.pixelSize: 10
                            color: "white"
                        }
                    }

                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 3

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 8
                            HusText {
                                text: qsTr("板载配置")
                                font.bold: true
                                font.pixelSize: 14
                                color: HusTheme.Primary.colorTextPrimary
                            }
                            Rectangle {
                                width: 48
                                height: 20
                                radius: 4
                                color: HusTheme.Primary.colorFillTertiary
                                HusText {
                                    anchors.centerIn: parent
                                    text: qsTr("未备份")
                                    color: HusTheme.Primary.colorTextTertiary
                                    font.pixelSize: 10
                                }
                            }
                            Item { Layout.fillWidth: true }
                        }

                        HusText {
                            text: qsTr("当前键盘配置与所有本地配置都不同")
                            font.pixelSize: 10
                            color: HusTheme.Primary.colorTextTertiary
                        }
                    }

                    HusButton {
                        focusPolicy: Qt.NoFocus
                        text: qsTr("保存当前配置")
                        sizeHint: "small"
                        Layout.alignment: Qt.AlignVCenter
                        onClicked: root.openCreate()
                    }
                }
            }

            ListView {
                id: profileList
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.top: parent.top
                anchors.bottom: parent.bottom
                anchors.leftMargin: 10
                anchors.rightMargin: 10
                anchors.topMargin: root.onboardVisible ? 88 : 10
                anchors.bottomMargin: 10
                clip: true
                spacing: 8
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: ScrollBar {}
                model: root.profiles
                visible: root.profiles.length > 0

                delegate: Rectangle {
                    width: ListView.view.width
                    height: 70
                    radius: 8
                    color: HusTheme.Primary.colorFillQuaternary
                    border.color: HusTheme.Primary.colorPrimary
                    border.width: modelData.active ? 1.4 : 0

                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 14
                        anchors.rightMargin: 10
                        spacing: 12

                        Rectangle {
                            width: 38
                            height: 38
                            radius: 8
                            color: modelData.active ? HusTheme.Primary.colorPrimary
                                                   : HusTheme.Primary.colorFillTertiary
                            HusText {
                                anchors.centerIn: parent
                                text: (index + 1)
                                color: modelData.active ? "white" : HusTheme.Primary.colorTextSecondary
                                font.bold: true
                                font.pixelSize: 15
                            }
                        }

                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 3

                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 8
                                HusText {
                                    Layout.maximumWidth: 320
                                    elide: Text.ElideRight
                                    text: modelData.name
                                    color: HusTheme.Primary.colorTextPrimary
                                    font.pixelSize: 14
                                    font.bold: true
                                }
                                Rectangle {
                                    visible: modelData.active
                                    width: activeLabel.implicitWidth + 14
                                    height: 20
                                    radius: 4
                                    color: HusTheme.Primary.colorPrimary
                                    HusText {
                                        id: activeLabel
                                        anchors.centerIn: parent
                                        text: qsTr("应用中")
                                        color: "white"
                                        font.pixelSize: 10
                                    }
                                }
                                Item { Layout.fillWidth: true }
                            }

                            HusText {
                                text: modelData.created || qsTr("本地配置")
                                color: HusTheme.Primary.colorTextTertiary
                                font.pixelSize: 10
                            }
                        }

                        HusButton {
                            focusPolicy: Qt.NoFocus
                            text: qsTr("应用")
                            sizeHint: "small"
                            type: HusButton.Type_Primary
                            onClicked: root.beginApply(modelData)
                        }
                        HusButton {
                            focusPolicy: Qt.NoFocus
                            text: qsTr("重命名")
                            sizeHint: "small"
                            onClicked: root.openRename(modelData)
                        }
                        HusButton {
                            focusPolicy: Qt.NoFocus
                            text: qsTr("导出")
                            sizeHint: "small"
                            onClicked: root.beginExport(modelData)
                        }
                        HusButton {
                            focusPolicy: Qt.NoFocus
                            text: qsTr("删除")
                            sizeHint: "small"
                            onClicked: root.beginDelete(modelData)
                        }
                    }
                }
            }

            Item {
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.top: parent.top
                anchors.bottom: parent.bottom
                anchors.leftMargin: 10
                anchors.rightMargin: 10
                anchors.topMargin: root.onboardVisible ? 88 : 10
                anchors.bottomMargin: 10
                visible: root.profiles.length === 0

                ColumnLayout {
                    anchors.centerIn: parent
                    spacing: 10

                    HusText {
                        Layout.alignment: Qt.AlignHCenter
                        text: qsTr("本地无存储配置")
                        color: HusTheme.Primary.colorTextSecondary
                        font.pixelSize: 14
                    }
                    HusText {
                        Layout.alignment: Qt.AlignHCenter
                        text: qsTr("点击右上角「新建配置」保存当前键盘设置")
                        color: HusTheme.Primary.colorTextTertiary
                        font.pixelSize: 12
                    }
                }
            }
        }

        HusText {
            Layout.fillWidth: true
            visible: root.profilesEnabled
            text: qsTr("配置只保存在电脑本地；应用配置时会先读回当前键盘状态并做写入校验。")
            color: HusTheme.Primary.colorTextTertiary
            font.pixelSize: 11
            wrapMode: Text.WordWrap
        }

        Rectangle {
            objectName: "fullBackupCard"
            Layout.fillWidth: true
            visible: root.fullBackupEnabled
            implicitHeight: fullBackupCol.implicitHeight + 28
            radius: 8
            // 普通卡片样式：背景透明，只保留细边框（与恢复出厂一致）。
            color: "transparent"
            border.color: HusTheme.Primary.colorBorder
            border.width: 1

            ColumnLayout {
                id: fullBackupCol
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.top: parent.top
                anchors.margins: 14
                spacing: 8

                HusText {
                    text: qsTr("完整备份与还原")
                    font.bold: true
                    font.pixelSize: 13
                    color: HusTheme.Primary.colorTextPrimary
                }
                HusText {
                    Layout.fillWidth: true
                    text: qsTr("把键盘当前的全部配置备份为 JSON 文件，或用备份文件完整还原键盘。还原会覆盖当前键盘的全部配置；校准数据无法备份，不会被还原。")
                    color: HusTheme.Primary.colorTextTertiary
                    font.pixelSize: 11
                    wrapMode: Text.WordWrap
                }
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 10
                    HusButton {
                        id: fullBackupButton
                        objectName: "fullBackupButton"
                        focusPolicy: Qt.NoFocus
                        text: qsTr("完整备份")
                        sizeHint: "small"
                        type: HusButton.Type_Primary
                        enabled: root.deviceReady()
                        onClicked: root.beginFullBackup()
                    }
                    HusButton {
                        id: fullRestoreButton
                        objectName: "fullRestoreButton"
                        focusPolicy: Qt.NoFocus
                        text: qsTr("完整还原")
                        sizeHint: "small"
                        enabled: root.deviceReady()
                        colorText: "#ffffff"
                        colorBg: fullRestoreButton.active ? root.factoryRedActive
                                 : (fullRestoreButton.hovered ? root.factoryRedHover : root.factoryRed)
                        borderBg: HusBorder { color: "transparent" }
                        onClicked: fullRestoreFileDialog.open()
                    }
                    Item { Layout.fillWidth: true }
                }
            }
        }

        Rectangle {
            objectName: "factoryResetCard"
            Layout.fillWidth: true
            visible: root.factoryResetEnabled
            implicitHeight: factoryCol.implicitHeight + 28
            radius: 8
            // 背景透明，只保留细边框。
            color: "transparent"
            border.color: HusTheme.Primary.colorBorder
            border.width: 1

            ColumnLayout {
                id: factoryCol
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.top: parent.top
                anchors.margins: 14
                spacing: 8

                HusText {
                    text: qsTr("恢复出厂")
                    font.bold: true
                    font.pixelSize: 13
                    color: HusTheme.Primary.colorTextPrimary
                }
                HusText {
                    Layout.fillWidth: true
                    text: qsTr("恢复出厂会清空键盘全部配置（键位、灯效、宏、性能、高级键等），并清除校准数据；操作不可撤销。执行前会自动保存一份完整配置备份到本机。")
                    color: HusTheme.Primary.colorTextTertiary
                    font.pixelSize: 11
                    wrapMode: Text.WordWrap
                }
                RowLayout {
                    Layout.fillWidth: true
                    HusButton {
                        id: factoryResetButton
                        objectName: "factoryResetButton"
                        focusPolicy: Qt.NoFocus
                        text: qsTr("恢复出厂设置")
                        sizeHint: "small"
                        type: HusButton.Type_Primary
                        enabled: root.deviceReady()
                        colorText: "#ffffff"
                        colorBg: factoryResetButton.active ? root.factoryRedActive
                                 : (factoryResetButton.hovered ? root.factoryRedHover : root.factoryRed)
                        borderBg: HusBorder { color: "transparent" }
                        onClicked: factoryResetDialog.open()
                    }
                    Item { Layout.fillWidth: true }
                }
            }
        }
    }

    LModal {
        id: createDialog
        modal: true
        tone: "none"
        title: qsTr("新建配置")
        description: qsTr("保存当前键盘的全部配置，名称可以随时修改。")
        confirmText: qsTr("保存")
        cancelText: qsTr("取消")
        onConfirm: {
            var name = root.draftName;
            root.dismissForWork(createDialog);
            Qt.callLater(function() {
                var r = backend.createProfile(name);
                if (r && r.ok === true) root.reload();
                else root.notifyResult(r);
            });
        }
        onCancel: close()
        bodyDelegate: ColumnLayout {
            width: 360
            spacing: 10
            HusInput {
                id: createInput
                Layout.fillWidth: true
                placeholderText: qsTr("配置名称")
                onTextChanged: root.draftName = text
            }
            Timer {
                interval: 40
                running: createDialog.visible
                repeat: false
                onTriggered: createInput.text = root.draftName
            }
        }
    }

    LModal {
        id: renameDialog
        modal: true
        tone: "none"
        title: qsTr("重命名配置")
        confirmText: qsTr("保存")
        cancelText: qsTr("取消")
        onConfirm: {
            var id = root.pendingId;
            var name = root.draftName;
            root.dismissForWork(renameDialog);
            Qt.callLater(function() {
                var r = backend.renameProfile(id, name);
                if (r && r.ok === true) root.reload();
                else root.notifyResult(r);
            });
        }
        onCancel: close()
        bodyDelegate: ColumnLayout {
            width: 360
            spacing: 10
            HusInput {
                id: renameInput
                Layout.fillWidth: true
                placeholderText: qsTr("配置名称")
                onTextChanged: root.draftName = text
            }
            Timer {
                interval: 40
                running: renameDialog.visible
                repeat: false
                onTriggered: renameInput.text = root.draftName
            }
        }
    }

    LModal {
        id: applyDialog
        objectName: "applyProfileDialog"
        modal: true
        tone: "warning"
        title: qsTr("应用配置")
        description: qsTr("将把「") + root.pendingName + qsTr("」写入当前键盘，当前键盘状态会被覆盖。继续？")
        confirmText: qsTr("应用")
        cancelText: qsTr("取消")
        onConfirm: {
            var id = root.pendingId;
            root.dismissForWork(applyDialog);
            Qt.callLater(function() {
                var r = backend.applyProfile(id);
                if (r && r.ok === true) root.reload();
                else root.notifyResult(r);
            });
        }
        onCancel: close()
    }

    LModal {
        id: deleteDialog
        modal: true
        tone: "danger"
        title: qsTr("删除配置")
        description: qsTr("确定删除「") + root.pendingName + qsTr("」？删除后无法恢复。")
        confirmText: qsTr("删除")
        cancelText: qsTr("取消")
        onConfirm: {
            var id = root.pendingId;
            root.dismissForWork(deleteDialog);
            Qt.callLater(function() {
                var r = backend.deleteProfile(id);
                if (r && r.ok === true) root.reload();
                else root.notifyResult(r);
            });
        }
        onCancel: close()
    }

    LModal {
        id: factoryResetDialog
        objectName: "factoryResetDialog"
        modal: true
        tone: "danger"
        colorIcon: root.factoryRed
        title: qsTr("恢复出厂设置")
        description: qsTr("将清空键盘全部配置（键位、灯效、宏、性能、高级键等），并清除校准数据；操作不可撤销。继续？")

        footerDelegate: Item {
            height: factoryResetFooter.height

            Row {
                id: factoryResetFooter
                anchors.right: parent.right
                spacing: 10

                HusButton {
                    objectName: "factoryResetCancelButton"
                    focusPolicy: Qt.NoFocus
                    text: qsTr("取消")
                    type: HusButton.Type_Default
                    onClicked: factoryResetDialog.close()
                }
                HusButton {
                    id: factoryResetContinueButton
                    objectName: "factoryResetContinueButton"
                    focusPolicy: Qt.NoFocus
                    text: qsTr("继续")
                    type: HusButton.Type_Primary
                    colorText: "#ffffff"
                    colorBg: factoryResetContinueButton.active ? root.factoryRedActive
                             : (factoryResetContinueButton.hovered ? root.factoryRedHover : root.factoryRed)
                    borderBg: HusBorder { color: "transparent" }
                    onClicked: {
                        root.dismissForWork(factoryResetDialog);
                        Qt.callLater(function() { finalFactoryResetDialog.open(); });
                    }
                }
            }
        }
    }

    LModal {
        id: finalFactoryResetDialog
        objectName: "finalFactoryResetDialog"
        modal: true
        tone: "danger"
        colorIcon: root.factoryRed
        title: qsTr("二次确认")
        description: qsTr("清空之后，校准数据不可从备份中应用，是否真的要恢复出厂？")

        footerDelegate: Item {
            height: finalResetFooter.height

            Row {
                id: finalResetFooter
                anchors.right: parent.right
                spacing: 10

                HusButton {
                    objectName: "finalFactoryResetCancelButton"
                    focusPolicy: Qt.NoFocus
                    text: qsTr("取消")
                    type: HusButton.Type_Default
                    onClicked: finalFactoryResetDialog.close()
                }
                HusButton {
                    id: finalFactoryResetConfirmButton
                    objectName: "finalFactoryResetConfirmButton"
                    focusPolicy: Qt.NoFocus
                    text: qsTr("确认恢复")
                    type: HusButton.Type_Primary
                    colorText: "#ffffff"
                    colorBg: finalFactoryResetConfirmButton.active ? root.factoryRedActive
                             : (finalFactoryResetConfirmButton.hovered ? root.factoryRedHover : root.factoryRed)
                    borderBg: HusBorder { color: "transparent" }
                    onClicked: {
                        root.dismissForWork(finalFactoryResetDialog);
                        Qt.callLater(function() { root.doFactoryReset(); });
                    }
                }
            }
        }
    }

    FileDialog {
        id: importDialog
        title: qsTr("导入配置")
        fileMode: FileDialog.OpenFile
        nameFilters: [qsTr("配置 (*.json)"), qsTr("所有文件 (*)")]
        onAccepted: {
            var r = backend.importProfile(selectedFile.toString());
            if (r && r.ok === true) root.reload();
            else root.notifyResult(r);
        }
    }

    FileDialog {
        id: exportDialog
        title: qsTr("导出配置")
        fileMode: FileDialog.SaveFile
        defaultSuffix: "json"
        nameFilters: [qsTr("配置 (*.json)")]
        onAccepted: {
            var r = backend.exportProfile(root.pendingId, selectedFile.toString());
            if (r && r.ok === true) backend.showToast(qsTr("已导出配置"));
            else root.notifyResult(r);
        }
    }

    LModal {
        id: fullRestoreConfirmDialog
        objectName: "fullRestoreConfirmDialog"
        modal: true
        tone: "danger"
        colorIcon: root.factoryRed
        title: qsTr("完整还原")
        description: qsTr("将用备份文件覆盖当前键盘的全部配置（键位、灯效、宏、性能、高级键等）；校准数据无法备份，也不会被还原。操作不可撤销，继续？")
        confirmText: qsTr("还原")
        cancelText: qsTr("取消")
        onConfirm: {
            var path = root.pendingRestorePath;
            root.dismissForWork(fullRestoreConfirmDialog);
            Qt.callLater(function() { root.runFullRestore(path); });
        }
        onCancel: close()
    }

    FileDialog {
        id: backupFileDialog
        objectName: "fullBackupDialog"
        title: qsTr("完整备份")
        fileMode: FileDialog.SaveFile
        defaultSuffix: "json"
        nameFilters: [qsTr("备份 (*.json)")]
        onAccepted: root.runFullBackup(selectedFile.toString())
    }

    FileDialog {
        id: fullRestoreFileDialog
        objectName: "fullRestoreDialog"
        title: qsTr("完整还原")
        fileMode: FileDialog.OpenFile
        nameFilters: [qsTr("备份 (*.json)"), qsTr("所有文件 (*)")]
        onAccepted: root.beginFullRestore(selectedFile.toString())
    }
}
