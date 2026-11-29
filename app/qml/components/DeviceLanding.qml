import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic
import HuskarUI.Basic

/*
 * DeviceLanding —— 首页设备入口。
 *
 * 数据来自 backend.devices（多设备列表，每项 {id,uid,name,model,adapter,path,
 * connected,active,firmware}）：
 *   - 0 台：保持原有「未找到兼容的键盘」空状态；
 *   - 1 台：沿用原有 480x410 居中大卡（观感与旧版一致）；
 *   - 多台：响应式 Flow（宽时 2 列、窄时 1 列）+ 超出高度时纵向滚动。
 * 点击卡片：非 active 优先 backend.selectDeviceAsync(id)（后台读，ok 的
 * deviceSwitchFinished 通知才进入），旧后端 fallback 同步 selectDevice(id)；
 * 已是 active 直接进入；backend.busy / 切换进行中时禁用。
 */
Item {
    id: root
    // nested canonical 视图；active 固件/状态从这里读取，不再依赖 flat dev。
    property var canonical: ({})

    signal enterRequested()
    signal settingsRequested()
    signal testRequested()

    // ---------------- 设备数据 ----------------
    readonly property var deviceItems: backend.devices
    readonly property int deviceTotal: root.deviceItems ? root.deviceItems.length : 0
    readonly property bool emptyState: root.deviceTotal === 0
    readonly property bool singleDevice: root.deviceTotal === 1
    readonly property var firstDevice: root.deviceTotal > 0 ? root.deviceItems[0] : ({})
    readonly property string officialImageSource: backend.officialImageUrl()

    // ---------------- 响应式卡片网格 ----------------
    readonly property int cardGap: 24
    readonly property real contentWidth: Math.max(0, root.width - 176)
    // 够宽（两列各 >= 420px）时 2 列，否则 1 列；单卡另走居中大卡分支。
    readonly property int columnCount: root.contentWidth >= 864 ? 2 : 1
    readonly property real cardWidth: {
        var maxW = root.columnCount === 2 ? (root.contentWidth - root.cardGap) / 2
                                          : root.contentWidth;
        return Math.max(260, Math.min(520, maxW));
    }
    readonly property real gridWidth: root.columnCount * root.cardWidth
                                      + (root.columnCount - 1) * root.cardGap
    readonly property int connectedCount: root.connectedDeviceCount()
    readonly property bool anyConnected: root.connectedCount > 0

    // 正在切换的设备 id（"" = 空闲）；用于禁用点击并给该卡显示"正在切换…"。
    property string switchingId: ""
    // 异步切换目标卡片：deviceSwitchFinished 成功后才用它进入配置页。
    property var pendingSwitchDevice: null

    // 实验性型号提示：勾选「不再提示」后持久化，角标不受影响。
    property string pendingExperimentalKey: ""
    property string pendingExperimentalName: ""
    property bool experimentalDontShow: false

    // 固件版本提示：参数由型号元数据声明；目前只有基础 NANO68 = 1.10。
    // Pro/Plus 未声明 testedFirmware，因此不触发这个提示。
    property var pendingEnterDevice: null
    property string pendingFirmwareVersion: ""
    property string pendingTestedFirmware: ""

    function deviceId(dev) {
        if (!dev)
            return "";
        if (dev.id !== undefined && dev.id !== null)
            return String(dev.id);
        if (dev.path !== undefined && dev.path !== null)
            return String(dev.path);
        return "";
    }

    function deviceConnected(dev) {
        return !dev || dev.connected !== false;
    }

    function deviceActive(dev) {
        if (!dev)
            return false;
        if (dev.active === true)
            return true;
        var activeId = backend.activeDeviceId;
        if (activeId === undefined || activeId === null || activeId === "")
            return false;
        return root.deviceId(dev) === String(activeId);
    }

    function deviceTitle(dev) {
        var name = dev && dev.name !== undefined && dev.name !== null ? String(dev.name) : "";
        if (name !== "")
            return name;
        if (root.deviceActive(dev) && backend.deviceName !== undefined
                && backend.deviceName !== null && backend.deviceName !== "")
            return String(backend.deviceName);
        return qsTr("键盘");
    }

    function deviceModelText(dev) {
        var model = dev && dev.model !== undefined && dev.model !== null ? String(dev.model) : "";
        if (model !== "")
            return model;
        var product = dev && dev.product !== undefined && dev.product !== null ? String(dev.product) : "";
        if (product !== "")
            return product;
        if (dev && dev.adapter !== undefined && dev.adapter !== null && String(dev.adapter) !== "")
            return String(dev.adapter);
        return "MADLIONS NANO68";
    }

    function deviceFirmware(dev) {
        var fw = dev && dev.firmware !== undefined && dev.firmware !== null ? String(dev.firmware) : "";
        // 非 active 设备的固件可能尚未探测；active 设备用 canonical.status 的 version 兜底。
        if (fw === "" && root.deviceActive(dev)) {
            var status = root.canonical ? root.canonical.status : null;
            if (status && status.ok === true && status.version !== undefined
                    && status.version !== null)
                fw = String(status.version);
        }
        return fw;
    }

    function deviceSerial(dev) {
        var serial = "";
        if (dev && dev.serial !== undefined && dev.serial !== null)
            serial = String(dev.serial);
        if (serial === "" && dev && dev.uid !== undefined && dev.uid !== null)
            serial = String(dev.uid);
        if (serial.length > 16)
            serial = serial.substring(0, 10) + "\u2026" + serial.substring(serial.length - 4);
        return serial;
    }

    function deviceIdentityWarning(dev) {
        if (!dev || dev.identityWarning === undefined || dev.identityWarning === null)
            return "";
        return String(dev.identityWarning);
    }

    function deviceExperimental(dev) {
        return !!(dev && dev.experimental === true);
    }

    function deviceExperimentalKey(dev) {
        if (!dev || dev.experimentalKey === undefined || dev.experimentalKey === null)
            return "";
        return String(dev.experimentalKey);
    }

    function deviceTestedFirmware(dev) {
        if (!dev || dev.testedFirmware === undefined || dev.testedFirmware === null)
            return "";
        return String(dev.testedFirmware).trim();
    }

    function latestCard(dev) {
        // selectDevice 成功后卡片/固件信息可能已刷新，不要用点击前的旧对象读版本。
        var wanted = root.deviceId(dev);
        var items = backend.devices || [];
        for (var i = 0; i < items.length; i++) {
            if (root.deviceId(items[i]) === wanted)
                return items[i];
        }
        return dev;
    }

    function cardForId(id) {
        // 异步切换完成后按 activeDeviceId 取最新卡（USB 重枚举可能改变 path）。
        var wanted = id === undefined || id === null ? "" : String(id);
        if (wanted === "")
            return null;
        var items = backend.devices || [];
        for (var i = 0; i < items.length; i++) {
            if (root.deviceId(items[i]) === wanted)
                return items[i];
        }
        return null;
    }

    function deviceUid(dev) {
        if (dev && dev.uid !== undefined && dev.uid !== null && String(dev.uid) !== "")
            return String(dev.uid);
        return root.deviceId(dev);
    }

    function requestEnter(dev) {
        var latest = root.latestCard(dev);
        root.pendingEnterDevice = latest;
        var key = root.deviceExperimentalKey(latest);
        if (root.deviceExperimental(latest) && key !== ""
                && (typeof backend.experimentalAcknowledged !== "function"
                    || !backend.experimentalAcknowledged(key))) {
            root.pendingExperimentalKey = key;
            var model = root.deviceModelText(latest);
            root.pendingExperimentalName = model !== "" ? model : root.deviceTitle(latest);
            root.experimentalDontShow = false;
            experimentalDeviceDialog.open();
            return;
        }
        root.continueEnter();
    }

    function continueEnter() {
        var dev = root.pendingEnterDevice;
        if (!dev) {
            root.enterRequested();
            return;
        }
        // 固件提示由卡片的 testedFirmware 参数决定；没有声明（Pro/Plus）
        // 就不启用，未来型号可填入自己实测过的版本。
        var tested = root.deviceTestedFirmware(dev);
        var firmware = root.deviceFirmware(dev).trim();
        var uid = root.deviceUid(dev);
        if (tested !== "" && firmware !== "" && firmware !== tested && uid !== ""
                && (typeof backend.firmwareWarningAcknowledged !== "function"
                    || !backend.firmwareWarningAcknowledged(uid, firmware))) {
            root.pendingTestedFirmware = tested;
            root.pendingFirmwareVersion = firmware;
            firmwareNoticeDialog.open();
            return;
        }
        root.pendingEnterDevice = null;
        root.enterRequested();
    }

    function connectedDeviceCount() {
        var count = 0;
        for (var i = 0; i < root.deviceTotal; i++) {
            if (root.deviceConnected(root.deviceItems[i]))
                count++;
        }
        return count;
    }

    // 重新枚举设备（插拔/热插拔兜底）；新 backend 用 refreshDevices()，旧接口退化为 refresh()。
    // 枚举通常很快，不一定有遮罩可看，所以手动刷新后固定给一个 toast。
    function refreshDevices() {
        var result = null;
        try {
            result = typeof backend.refreshDevices === "function"
                     ? backend.refreshDevices() : backend.refresh();
        } catch (err) {
            result = { "ok": false, "message": String(err) };
        }
        if (result && result.ok === false) {
            if (result.message)
                backend.showToast(result.message);
            return;
        }
        backend.showToast(qsTr("设备列表已刷新"));
    }

    // 点击卡片：非 active 先切换，成功后再进入配置；active 直接进入。
    function dismissDevice(dev) {
        if (!dev || root.deviceConnected(dev) || backend.busy)
            return;
        var id = root.deviceId(dev);
        if (id === "")
            return;
        var result = null;
        try {
            if (typeof backend.dismissDevice === "function")
                result = backend.dismissDevice(id);
            else if (typeof backend.dismissDisconnectedDevice === "function") {
                backend.dismissDisconnectedDevice();
                result = { "ok": true };
            }
        } catch (err) {
            result = null;
        }
        if ((!result || result.ok !== true) && result && result.message)
            backend.showToast(result.message);
    }

    function activateDevice(dev) {
        if (!dev || root.switchingId !== "" || backend.busy)
            return;
        if (!root.deviceConnected(dev))
            return;
        var id = root.deviceId(dev);
        if (root.deviceActive(dev) || id === "") {
            root.requestEnter(dev);
            return;
        }
        if (typeof backend.selectDevice !== "function"
                && typeof backend.selectDeviceAsync !== "function") {
            // 兼容尚未接入多设备 API 的中间态：单设备直接进入。
            root.enterRequested();
            return;
        }
        // 新后端：后台读；只有 deviceSwitchFinished({ok: true}) 才进入配置页。
        if (typeof backend.selectDeviceAsync === "function") {
            root.switchingId = id;
            root.pendingSwitchDevice = dev;
            var pending = null;
            try {
                pending = backend.selectDeviceAsync(id);
            } catch (err) {
                pending = null;
            }
            if (!pending || pending.ok !== true) {
                // 请求被拒（忙碌/监控/卡片已消失）：当场收尾并提示。
                root.switchingId = "";
                root.pendingSwitchDevice = null;
                if (pending && pending.message)
                    backend.showToast(pending.message);
            }
            return;
        }
        // 旧后端：保持原有同步切换契约。
        root.switchingId = id;
        var result = null;
        try {
            result = backend.selectDevice(id);
        } catch (err) {
            result = null;
        }
        root.switchingId = "";
        if (result && result.ok === true)
            root.requestEnter(dev);
        else if (result && result.message)
            backend.showToast(result.message);
    }

    // 异步读切片：设备切换的完成通知（只有支持 selectDeviceAsync 的后端会发）。
    // ok 才进入配置页；失败恢复旧 active 并提示，切换指示同时清除。
    Connections {
        // 旧后端没有该信号时 target 置空，避免 QML 对不存在的信号产生告警。
        target: typeof backend.deviceSwitchFinished !== "undefined" ? backend : null
        function onDeviceSwitchFinished(result) {
            if (root.switchingId === "")
                return;
            var wanted = root.switchingId;
            var resultTarget = (result && result.target !== undefined
                                && result.target !== null)
                    ? String(result.target) : "";
            if (resultTarget !== "" && resultTarget !== wanted)
                return;
            var dev = root.pendingSwitchDevice;
            root.switchingId = "";
            root.pendingSwitchDevice = null;
            if (result && result.ok === true) {
                var activeId = (result.activeDeviceId !== undefined
                                && result.activeDeviceId !== null)
                        ? String(result.activeDeviceId) : "";
                var card = activeId !== "" ? root.cardForId(activeId) : null;
                root.requestEnter(card || dev);
            } else if (result && result.message) {
                backend.showToast(result.message);
            }
        }
    }

    Rectangle {
        anchors.fill: parent
        color: HusTheme.Primary.colorBgBase
    }

    RowLayout {
        id: pageHeader
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.leftMargin: 88
        anchors.rightMargin: 88
        anchors.topMargin: 48
        spacing: 16

        ColumnLayout {
            spacing: 8

            HusText {
                text: root.emptyState ? qsTr("设备") : qsTr("已连接的设备")
                font.bold: true
                font.pixelSize: HusTheme.Primary.fontPrimarySizeHeading2
                color: HusTheme.Primary.colorTextPrimary
            }
            HusText {
                text: root.emptyState ? qsTr("连接兼容的键盘后即可开始配置。") : qsTr("点击设备卡片进入设置。")
                font.pixelSize: 15
                color: HusTheme.Primary.colorTextTertiary
            }
        }

        Item { Layout.fillWidth: true }

        RowLayout {
            spacing: 8
            Layout.alignment: Qt.AlignVCenter | Qt.AlignRight

            Rectangle {
                width: 8
                height: 8
                radius: 4
                color: root.anyConnected ? HusTheme.Primary.colorSuccess
                                         : (root.deviceTotal > 0 ? HusTheme.Primary.colorError
                                                                 : HusTheme.Primary.colorTextTertiary)
            }
            HusText {
                text: root.emptyState ? qsTr("未检测到设备")
                                      : (root.anyConnected
                                         ? qsTr("%1 台设备已连接").arg(root.connectedCount)
                                         : qsTr("未连接设备"))
                font.pixelSize: 13
                color: HusTheme.Primary.colorTextTertiary
                Layout.alignment: Qt.AlignVCenter
            }

            // 只要检测到设备卡（已连接或断连）就保留页头刷新；空状态没有
            // 设备卡，由空状态自己的刷新按钮负责，避免出现两个刷新按钮。
            HusButton {
                objectName: "landingRefreshButton"
                visible: root.deviceTotal > 0
                text: qsTr("刷新设备")
                sizeHint: "small"
                onClicked: root.refreshDevices()
            }
        }
    }

    // ---------------- 单设备：居中大卡（保持旧观感） ----------------
    DeviceCard {
        id: singleCardView
        objectName: "singleDeviceCard"
        visible: !root.emptyState && root.singleDevice
        width: 480
        height: 410
        anchors.centerIn: parent
        compact: false
        active: false
        showActiveBadge: false
        imageSource: root.officialImageSource
        displayName: root.deviceTitle(root.firstDevice)
        modelText: root.deviceModelText(root.firstDevice)
        firmwareText: root.deviceFirmware(root.firstDevice)
        serialText: root.deviceSerial(root.firstDevice)
        identityWarning: root.deviceIdentityWarning(root.firstDevice)
        experimental: root.deviceExperimental(root.firstDevice)
        connected: root.deviceConnected(root.firstDevice)
        interactive: root.deviceConnected(root.firstDevice) && !backend.busy && root.switchingId === ""
        switching: root.switchingId === root.deviceId(root.firstDevice)
        onClicked: root.activateDevice(root.firstDevice)
        onDismissRequested: root.dismissDevice(root.firstDevice)
    }

    // ---------------- 多设备：响应式两列/单列 + 滚动 ----------------
    Item {
        id: multiArea
        objectName: "multiDeviceArea"
        visible: !root.emptyState && !root.singleDevice
        anchors.top: pageHeader.bottom
        anchors.topMargin: 22
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 82

        readonly property int rows: Math.max(1, Math.ceil(root.deviceTotal / root.columnCount))
        readonly property real cardHeight: Math.max(260, Math.min(340,
            (height - root.cardGap * (rows - 1)) / rows))

        Flickable {
            id: cardFlick
            objectName: "deviceCardFlick"
            anchors.fill: parent
            contentWidth: width
            contentHeight: cardFlow.height
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar {
                id: cardScrollBar
                width: 10
                policy: cardFlick.contentHeight > cardFlick.height ? ScrollBar.AsNeeded
                                                                  : ScrollBar.AlwaysOff
                contentItem: Rectangle {
                    implicitWidth: 4
                    radius: 2
                    color: cardScrollBar.pressed ? HusTheme.Primary.colorPrimary
                                                 : HusTheme.Primary.colorTextQuaternary
                    opacity: cardScrollBar.active ? 1.0 : 0.55
                }
            }

            Flow {
                id: cardFlow
                objectName: "deviceCardFlow"
                width: root.gridWidth
                x: Math.max(0, (cardFlick.width - width) / 2)
                spacing: root.cardGap

                move: Transition {
                    NumberAnimation { properties: "x,y"; duration: 180; easing.type: Easing.OutCubic }
                }

                Repeater {
                    objectName: "deviceCardsRepeater"
                    model: root.deviceItems

                    DeviceCard {
                        width: root.cardWidth
                        height: multiArea.cardHeight
                        compact: true
                        active: root.deviceActive(modelData)
                        showActiveBadge: true
                        imageSource: root.officialImageSource
                        displayName: root.deviceTitle(modelData)
                        modelText: root.deviceModelText(modelData)
                        firmwareText: root.deviceFirmware(modelData)
                        serialText: root.deviceSerial(modelData)
                        identityWarning: root.deviceIdentityWarning(modelData)
                        experimental: root.deviceExperimental(modelData)
                        connected: root.deviceConnected(modelData)
                        switching: root.switchingId === root.deviceId(modelData)
                        interactive: root.deviceConnected(modelData)
                                     && !backend.busy
                                     && root.switchingId === ""
                        onClicked: root.activateDevice(modelData)
                        onDismissRequested: root.dismissDevice(modelData)
                    }
                }
            }
        }
    }

    // ---------------- 空状态（保持原有布局） ----------------
    Item {
        id: emptyStateView
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: pageHeader.bottom
        anchors.bottom: parent.bottom
        anchors.topMargin: 22
        visible: root.emptyState

        ColumnLayout {
            anchors.centerIn: parent
            // 视觉重心略高于几何中心（键盘图形偏重，文字组相应上移）。
            anchors.verticalCenterOffset: -24
            width: Math.min(parent.width - 160, 760)
            spacing: 18

            Item {
                Layout.fillWidth: true
                Layout.preferredHeight: 260

                Column {
                    anchors.centerIn: parent
                    spacing: 0

                    Item {
                        width: 34
                        height: 30
                        anchors.horizontalCenter: parent.horizontalCenter

                        Rectangle {
                            width: 24
                            height: 8
                            x: 5
                            y: -4
                            radius: 2
                            color: HusTheme.Primary.colorBorderSecondary
                        }
                        Rectangle {
                            anchors.fill: parent
                            radius: 5
                            color: HusTheme.Primary.colorFillTertiary
                            border.color: HusTheme.Primary.colorBorderSecondary
                            border.width: 1

                            Rectangle {
                                width: 6
                                height: 6
                                x: 8
                                y: 7
                                radius: 1
                                color: HusTheme.Primary.colorBorderSecondary
                            }
                            Rectangle {
                                width: 6
                                height: 6
                                x: 20
                                y: 7
                                radius: 1
                                color: HusTheme.Primary.colorBorderSecondary
                            }
                        }
                    }

                    Rectangle {
                        width: 4
                        height: 42
                        anchors.horizontalCenter: parent.horizontalCenter
                        color: HusTheme.Primary.colorBorderSecondary
                    }

                    Rectangle {
                        id: emptyBoard
                        width: Math.min(root.width - 240, 680)
                        height: 174
                        radius: 12
                        color: HusTheme.Primary.colorFillQuaternary
                        border.color: HusTheme.Primary.colorTextTertiary
                        border.width: 1
                        opacity: 0.7

                        Column {
                            anchors.fill: parent
                            anchors.margins: 14
                            spacing: 6

                            Repeater {
                                model: 5
                                Row {
                                    width: parent.width
                                    spacing: 6
                                    Repeater {
                                        model: 16
                                        Rectangle {
                                            width: (parent.width - 15 * 6) / 16
                                            height: 24
                                            radius: 3
                                            color: "transparent"
                                            border.color: HusTheme.Primary.colorTextTertiary
                                            border.width: 1
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }

            HusText {
                Layout.alignment: Qt.AlignHCenter
                text: qsTr("未找到兼容的键盘")
                font.bold: true
                font.pixelSize: 20
                color: HusTheme.Primary.colorTextPrimary
            }
            HusText {
                Layout.alignment: Qt.AlignHCenter
                text: qsTr("请连接 NANO68 或其他兼容键盘后重试。")
                font.pixelSize: 13
                color: HusTheme.Primary.colorTextTertiary
            }
            HusButton {
                Layout.alignment: Qt.AlignHCenter
                text: qsTr("刷新设备")
                type: HusButton.Type_Primary
                onClicked: root.refreshDevices()
            }
        }
    }

    // 键盘测试入口：与右下角设置齿轮同一行，位于齿轮左侧
    Rectangle {
        id: homeTestButton
        objectName: "homeTestButton"
        height: 40
        radius: 10
        width: testButtonRow.implicitWidth + 28
        anchors.right: homeSettingsButton.left
        anchors.rightMargin: 12
        anchors.verticalCenter: homeSettingsButton.verticalCenter
        color: "transparent"
        border.color: homeTestHover.hovered ? HusTheme.Primary.colorPrimaryBorderHover
                                            : HusTheme.Primary.colorBorder
        border.width: 1
        Behavior on border.color { ColorAnimation { duration: 100 } }

        HoverHandler {
            id: homeTestHover
            cursorShape: Qt.PointingHandCursor
        }

        RowLayout {
            id: testButtonRow
            anchors.centerIn: parent
            spacing: 6

            HusIconText {
                iconSource: HusIcon.ExperimentOutlined
                iconSize: 16
                color: HusTheme.Primary.colorTextSecondary
                Layout.alignment: Qt.AlignVCenter
            }

            HusText {
                text: qsTr("键盘测试")
                font.pixelSize: 13
                color: HusTheme.Primary.colorTextSecondary
                Layout.alignment: Qt.AlignVCenter
            }
        }

        MouseArea {
            anchors.fill: parent
            cursorShape: Qt.PointingHandCursor
            onClicked: root.testRequested()
        }
    }

    Rectangle {
        id: homeSettingsButton
        objectName: "homeSettingsButton"
        width: 40
        height: 40
        radius: 10
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.margins: 24
        color: "transparent"
        border.color: homeSettingsHover.hovered ? HusTheme.Primary.colorPrimaryBorderHover
                                                : HusTheme.Primary.colorBorder
        border.width: 1
        Behavior on border.color { ColorAnimation { duration: 100 } }

        HoverHandler {
            id: homeSettingsHover
            cursorShape: Qt.PointingHandCursor
        }

        HusIconText {
            anchors.centerIn: parent
            iconSource: HusIcon.SettingOutlined
            iconSize: 18
            color: HusTheme.Primary.colorTextSecondary
        }

        MouseArea {
            anchors.fill: parent
            cursorShape: Qt.PointingHandCursor
            onClicked: root.settingsRequested()
        }
    }

    // 实验性型号首次/每次进入提示；勾选「不再提示」才持久化，角标不受影响。
    LModal {
        id: experimentalDeviceDialog
        objectName: "experimentalDeviceDialog"
        modal: true
        closable: true
        maskClosable: true
        tone: "warning"
        title: qsTr("实验性设备")
        description: qsTr("%1 尚未经过充分测试，部分功能可能无法正常工作，请知悉。")
                     .arg(root.pendingExperimentalName !== ""
                          ? root.pendingExperimentalName : qsTr("该设备"))
        cancelText: qsTr("取消")
        confirmText: qsTr("继续")
        onConfirm: {
            var key = root.pendingExperimentalKey;
            if (root.experimentalDontShow && key !== ""
                    && typeof backend.acknowledgeExperimental === "function")
                backend.acknowledgeExperimental(key);
            root.pendingExperimentalKey = "";
            root.pendingExperimentalName = "";
            close();
            root.continueEnter();
        }
        onCancel: {
            root.pendingExperimentalKey = "";
            root.pendingExperimentalName = "";
            root.pendingEnterDevice = null;
            close();
        }

        bodyDelegate: ColumnLayout {
            width: 420

            HusCheckBox {
                objectName: "experimentalDontShowCheck"
                text: qsTr("不再提示")
                checked: root.experimentalDontShow
                onToggled: root.experimentalDontShow = checked
            }
        }
    }

    // 固件版本提示：只有确认按钮；确认后自动按“设备 + 固件版本”记住。
    LModal {
        id: firmwareNoticeDialog
        objectName: "firmwareNoticeDialog"
        modal: true
        closable: false
        maskClosable: false
        tone: "warning"
        title: qsTr("固件版本提示")
        description: qsTr("本工具目前只验证过固件 %1；当前设备固件版本为 %2。一般不会影响配置，写入前建议先备份。")
                     .arg(root.pendingTestedFirmware !== ""
                          ? root.pendingTestedFirmware : qsTr("未知"))
                     .arg(root.pendingFirmwareVersion !== ""
                          ? root.pendingFirmwareVersion : qsTr("未知"))
        cancelText: ""
        confirmText: qsTr("知道了")
        onConfirm: {
            var dev = root.pendingEnterDevice;
            if (dev && typeof backend.acknowledgeFirmwareWarning === "function") {
                var uid = root.deviceUid(dev);
                var firmware = root.pendingFirmwareVersion;
                if (uid !== "" && firmware !== "")
                    backend.acknowledgeFirmwareWarning(uid, firmware);
            }
            root.pendingFirmwareVersion = "";
            root.pendingTestedFirmware = "";
            root.pendingEnterDevice = null;
            close();
            root.enterRequested();
        }
    }
}
