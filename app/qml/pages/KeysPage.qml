import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic
import HuskarUI.Basic
import "../components"

Item {
    id: root
    clip: true
    // Canonical-only page: all device state comes from this nested
    // CanonicalState.to_dict() view.  The old flat dev map is no longer read.
    property var canonical: ({})
    signal performanceRequested()

    // 键盘图尺寸只取 nested canonical.board；空 canonical / 未连接设备时
    // 回退 NANO68 的 16×5。
    readonly property int boardWidth: root.boardValue("boardW", 16)
    readonly property int boardHeight: root.boardValue("boardH", 5)
    readonly property int sidePanelWidth: 380
    readonly property int keyboardPanelWidth: Math.max(0, width - sidePanelWidth - 54)
    readonly property bool narrow: keyboardPanelWidth < 620

    // ---- nested CanonicalState 安全读取：空视图 / 缺字段返回默认值 ----
    function canonicalSection(name) {
        var canonical = root.canonical;
        if (!canonical || typeof canonical !== "object")
            return null;
        var section = canonical[name];
        return (section && typeof section === "object") ? section : null;
    }

    function canonicalValue(sectionName, key, fallback) {
        var section = root.canonicalSection(sectionName);
        if (!section || section[key] === undefined || section[key] === null)
            return fallback;
        return section[key];
    }

    function canonicalNumber(sectionName, key) {
        var value = root.canonicalValue(sectionName, key, undefined);
        return (typeof value === "number" && isFinite(value)) ? value : undefined;
    }

    function canonicalBool(sectionName, key, fallback) {
        var value = root.canonicalValue(sectionName, key, undefined);
        return (typeof value === "boolean") ? value : fallback;
    }

    function canonicalTopList(name) {
        var canonical = root.canonical;
        if (!canonical || typeof canonical !== "object")
            return null;
        var value = canonical[name];
        if (!value || typeof value === "string" || typeof value.length !== "number")
            return null;
        return value;
    }

    function canonicalNestedList(sectionName, key) {
        var section = root.canonicalSection(sectionName);
        if (!section)
            return null;
        var value = section[key];
        if (!value || typeof value === "string" || typeof value.length !== "number")
            return null;
        return value;
    }

    // 键盘图尺寸：只取 canonical.board.boardW/boardH，缺省用 NANO68 的 16×5。
    function boardValue(key, fallback) {
        var value = root.canonicalNumber("board", key);
        return (typeof value === "number" && value > 0) ? Math.floor(value) : fallback;
    }

    // 行程键 / 布局：只取 canonical.travel.keys / canonical.layout；
    // 空 canonical / 未连接设备时为空列表（页面不渲染键盘数据）。
    function travelKeyList() {
        var keys = root.canonicalNestedList("travel", "keys");
        return keys ? keys : [];
    }

    function layoutList() {
        var layout = root.canonicalTopList("layout");
        return layout ? layout : [];
    }

    // 行程输入范围：只取 canonical.limits.travelMm，缺字段回退 NANO68 安全常量。
    function limitNumber(groupName, key, fallback) {
        var value = root.limitValue(root.canonicalSection("limits"), groupName, key);
        return (typeof value === "number" && isFinite(value)) ? value : fallback;
    }

    function limitValue(limits, groupName, key) {
        if (!limits || typeof limits !== "object")
            return undefined;
        var group = limits[groupName];
        if (!group || typeof group !== "object")
            return undefined;
        return group[key];
    }

    readonly property real travelMinMm: limitNumber("travelMm", "min", 0.05)
    readonly property real travelMaxMm: limitNumber("travelMm", "max", 3.4)

    // Phase 0 能力门控：性能入口仅在设备支持 performance 时显示；
    // capabilities 缺失（空 canonical / 未连接设备）时保持可见
    // （NANO68 全能力 → 视觉不变）。
    readonly property bool performanceEnabled: featureEnabled("performance")

    function featureEnabled(capKey) {
        // 只读 canonical.capabilities；细分子键缺失回退粗粒度能力键，
        // 空 canonical / 缺字段时保持可见（NANO68 全能力 → 视觉不变）。
        var caps = root.canonicalSection("capabilities");
        if (!caps || typeof caps !== "object")
            return true;
        var value = caps[capKey];
        if (value === undefined && typeof capKey === "string" && capKey.indexOf(".") > 0)
            value = caps[capKey.split(".")[0]];
        if (value === undefined)
            return true;
        return value === true;
    }

    property int selectedIdx: -1
    property var selectedIndices: []
    property var selectedKey: null


    function selectionCount() {
        return selectedIndices ? selectedIndices.length : 0;
    }

    function toggleKeySelection(idx) {
        var arr = selectedIndices.slice();
        var pos = arr.indexOf(idx);
        if (pos >= 0) {
            arr.splice(pos, 1);
            if (selectedIdx === idx)
                selectedIdx = arr.length ? arr[arr.length - 1] : -1;
        } else {
            arr.push(idx);
            selectedIdx = idx;
        }
        selectedIndices = arr;
        refreshSelected();
    }

    function selectAllKeys() {
        var arr = [];
        var layout = root.layoutList();
        for (var i = 0; i < layout.length; i++)
            arr.push(layout[i].idx);
        selectedIndices = arr;
        selectedIdx = arr.length ? arr[arr.length - 1] : -1;
        refreshSelected();
    }

    function invertKeySelection() {
        var arr = [];
        var layout = root.layoutList();
        for (var i = 0; i < layout.length; i++) {
            var idx = layout[i].idx;
            if (selectedIndices.indexOf(idx) < 0)
                arr.push(idx);
        }
        selectedIndices = arr;
        selectedIdx = arr.length ? arr[arr.length - 1] : -1;
        refreshSelected();
    }

    function clearKeySelection() {
        selectedIndices = [];
        selectedIdx = -1;
        refreshSelected();
    }

    function findLayoutEntry(idx) {
        var layout = root.layoutList();
        for (var i = 0; i < layout.length; i++) {
            if (layout[i].idx === idx) return layout[i];
        }
        return null;
    }

    function findTravel(idx) {
        var keys = root.travelKeyList();
        for (var i = 0; i < keys.length; i++) {
            if (keys[i].index === idx) return keys[i];
        }
        return null;
    }

    function resetPreviewData() {
        liveDepth = -1;
        chartSamples = [];
        chartLive = false;
        lastCalAt = 0;
    }

    function setPreview(on) {
        if (on) {
            if (!root.selectedKey) {
                root.previewOn = false;
                previewSwitch.checked = false;
                return;
            }
            var r = backend.startCalMonitor();
            if (!r || r.ok !== true) {
                root.previewOn = false;
                previewSwitch.checked = false;
                return;
            }
            root.previewOn = true;
            root.resetPreviewData();
            root.forceActiveFocus();
        } else {
            backend.stopCalMonitor();
            root.previewOn = false;
            root.resetPreviewData();
            root.forceActiveFocus();
        }
    }

    function syncTravelControls() {
        if (actInput) actInput.value = root.fAct;
        if (pdzInput) pdzInput.value = root.fPdz;
        if (rdzInput) rdzInput.value = root.fRdz;
        if (rtSwitch) rtSwitch.checked = root.fRtOn;
        if (continuitySwitch) continuitySwitch.checked = root.fContinuous;
        if (prtInput) prtInput.value = root.fPrt;
        if (rrtInput) rrtInput.value = root.fRrt;
        if (shaftSelect) shaftSelect.currentIndex = root.shaftIndex();
    }

    function refreshSelected() {
        resetPreviewData();
        if (selectedIdx < 0) {
            selectedKey = null;
            if (previewOn) {
                backend.stopCalMonitor();
                previewOn = false;
                previewSwitch.checked = false;
            }
            return;
        }
        selectedKey = findLayoutEntry(selectedIdx);
        var t = findTravel(selectedIdx);
        if (t) {
            fAct = t.act;
            fPrt = t.prt;
            fRrt = t.rrt;
            fPdz = t.pdz;
            fRdz = t.rdz;
            fShaft = t.shaft || 0;
            fShaftName = t.shaftName || "";
            fShaftTotal = t.shaftTotal || 4.0;
            fRtOn = (t.trigger_type || 0) !== 0;
            fContinuous = (t.trigger_type || 0) === 2;
            hasTravel = true;
        } else {
            hasTravel = false;
        }
        syncTravelControls();
    }

    property real fAct: 0
    property real fPrt: 0
    property real fRrt: 0
    property real fPdz: 0
    property real fRdz: 0
    property bool hasTravel: false
    property bool previewOn: false
    property real liveDepth: -1
    property var chartSamples: []
    property bool chartLive: false
    property double lastCalAt: 0
    property bool fRtOn: false
    property bool fContinuous: false
    property int fShaft: 0
    property string fShaftName: ""
    property real fShaftTotal: 4.0
    property bool bottomOpt: false
    // 行程/性能批量写的后台"应用中"状态（旧后端同步 fallback 不置位）。
    property bool applyingTravel: false
    property bool showKeyValues: false
    property var shaftOptions: []

    // canonical 刷新（设备回读 / 重连）后同步选中键与断触优化开关；
    // 空 canonical / 未连接设备时保持默认值，不崩溃。
    onCanonicalChanged: {
        refreshSelected();
        var status = root.canonicalSection("status");
        if (status && status.ok === true)
            root.bottomOpt = root.canonicalBool("performance", "bottomOptimize", false);
    }
    onVisibleChanged: {
        if (!visible) {
            if (previewOn)
                backend.stopCalMonitor();
            previewOn = false;
            if (previewSwitch)
                previewSwitch.checked = false;
            resetPreviewData();
            selectedIdx = -1;
            selectedIndices = [];
            refreshSelected();
        } else if (rightFlick) {
            rightFlick.contentY = 0;
        }
    }
    Component.onCompleted: {
        shaftOptions = backend.shaftItems();
        refreshSelected();
    }

    function shaftIndex() {
        for (var i = 0; i < shaftOptions.length; i++)
            if (shaftOptions[i].value === fShaft) return i;
        return -1;
    }

    // 行程/性能批量写优先异步：新后端提供 *Async（后台写入，立即返回
    // {pending:true}），完成/失败由 operationFinished("travelBatch") 复位
    // applyingTravel；旧后端没有 *Async 时回退同步槽，行为/消息与之前一致。
    function startTravelBatch(pending) {
        if (pending && pending.ok === true) {
            root.applyingTravel = true;
            return true;
        }
        // 请求当场被拒绝（已有操作进行中 / 线程不可用）：提示并复位。
        root.applyingTravel = false;
        if (pending && pending.message)
            backend.showToast(pending.message);
        return false;
    }

    function writeTravel() {
        if (!root.hasTravel || root.selectedIndices.length === 0) return;
        var tt = root.fRtOn ? (root.fContinuous ? 2 : 1) : 0;
        if (typeof backend.applyKeyManyAsync === "function") {
            root.startTravelBatch(backend.applyKeyManyAsync(
                root.selectedIndices, root.fAct, root.fPrt, root.fRrt,
                root.fPdz, root.fRdz, tt));
            return;
        }
        backend.applyKeyMany(root.selectedIndices, root.fAct, root.fPrt, root.fRrt,
                             root.fPdz, root.fRdz, tt);
    }

    function beginWriteTravel() {
        if (!root.hasTravel || root.selectedIndices.length === 0) return;
        if (root.selectedIndices.length > 1) {
            multiTravelConfirm.open();
            return;
        }
        root.writeTravel();
    }

    function beginApplyTravelAll() {
        if (!root.hasTravel) return;
        allTravelConfirm.open();
    }

    function doApplyTravelAll() {
        if (typeof backend.applyActuationAllAsync === "function") {
            root.startTravelBatch(backend.applyActuationAllAsync(root.fAct));
            return;
        }
        backend.applyActuationAll(root.fAct);
    }

    function beginApplyRtAll() {
        if (!root.hasTravel) return;
        allRtConfirm.open();
    }

    function doApplyRtAll() {
        var tt = root.fRtOn ? (root.fContinuous ? 2 : 1) : 0;
        if (typeof backend.applyRtAllAsync === "function") {
            root.startTravelBatch(backend.applyRtAllAsync(tt, root.fPrt, root.fRrt));
            return;
        }
        backend.applyRtAll(tt, root.fPrt, root.fRrt);
    }

    function beginApplyDeadzoneAll() {
        if (!root.hasTravel) return;
        allDeadzoneConfirm.open();
    }

    function doApplyDeadzoneAll() {
        if (typeof backend.applyDeadzoneAllAsync === "function") {
            root.startTravelBatch(backend.applyDeadzoneAllAsync(root.fPdz, root.fRdz));
            return;
        }
        backend.applyDeadzoneAll(root.fPdz, root.fRdz);
    }

    Connections {
        target: backend
        function onCalLive(idx, mm, cnt) {
            if (root.previewOn && idx === root.selectedIdx) {
                root.liveDepth = mm;
                root.chartLive = true;
                root.lastCalAt = Date.now();
            }
        }
        function onCalMonitorChanged(on) {
            if (!on) {
                root.previewOn = false;
                if (previewSwitch)
                    previewSwitch.checked = false;
                root.resetPreviewData();
            }
        }
    }

    // 后台行程/性能批量写结束（成功/失败）后复位本地"应用中"状态：结果
    // 消息与 canonical（成功回读后 apply）都由 backend 完成，这里只收尾。
    Connections {
        // 旧后端没有该信号时 target 置空，避免 QML 对不存在的信号产生告警。
        target: typeof backend.operationFinished !== "undefined" ? backend : null
        function onOperationFinished(op, result) {
            if (op !== "travelBatch")
                return;
            root.applyingTravel = false;
        }
    }

    Timer {
        id: chartTimer
        interval: 50
        repeat: true
        running: root.previewOn && root.visible
        onTriggered: {
            if (!root.chartLive)
                return;
            // 没有新的按键数据就冻结，不往右一直拉线
            if (Date.now() - root.lastCalAt > 300) {
                root.chartLive = false;
                return;
            }
            var arr = root.chartSamples.slice();
            arr.push(root.liveDepth >= 0 ? root.liveDepth : 0);
            if (arr.length > 120)
                arr.shift();
            root.chartSamples = arr;
            if (root.liveDepth <= 0.02)
                root.chartLive = false;
        }
    }


    RowLayout {
        anchors.fill: parent
        anchors.margins: 20
        spacing: 6

        HusRectangle {
            Layout.fillHeight: true
            Layout.fillWidth: true
            Layout.preferredWidth: root.keyboardPanelWidth
            Layout.maximumWidth: root.keyboardPanelWidth
            Layout.minimumWidth: 0
            color: "transparent"
            border.width: 0
            clip: true

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 14
                spacing: 10

                RowLayout {
                    Layout.fillWidth: true
                    spacing: root.narrow ? 6 : 10
                    HusText {
                        Layout.fillWidth: true
                        Layout.minimumWidth: 60
                        elide: Text.ElideRight
                        text: qsTr("键盘图")
                        font.bold: true
                        color: HusTheme.Primary.colorTextPrimary
                    }
                    HusText {
                        text: root.narrow ? qsTr("小字") : qsTr("参数小字")
                        color: HusTheme.Primary.colorTextTertiary
                        font.pixelSize: 11
                    }
                    HusSwitch {
                        focusPolicy: Qt.NoFocus
                        checked: root.showKeyValues
                        onCheckedChanged: if (checked !== root.showKeyValues) root.showKeyValues = checked
                    }
                }

                HusText {
                    Layout.fillWidth: true
                    text: qsTr("点击键盘图选择按键（可多选）→ 右侧调整行程 / RT；带 ✓ 的是已选键。")
                    color: HusTheme.Primary.colorTextTertiary
                    font.pixelSize: 11
                    wrapMode: Text.WordWrap
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8
                    HusText {
                        Layout.fillWidth: true
                        text: qsTr("已选 ") + root.selectionCount() + qsTr(" 键")
                        color: HusTheme.Primary.colorTextSecondary
                        font.pixelSize: 12
                    }
                    HusButton {
                        focusPolicy: Qt.NoFocus
                        text: qsTr("全选")
                        sizeHint: "small"
                        onClicked: root.selectAllKeys()
                    }
                    HusButton {
                        focusPolicy: Qt.NoFocus
                        text: qsTr("反选")
                        sizeHint: "small"
                        onClicked: root.invertKeySelection()
                    }
                    HusButton {
                        focusPolicy: Qt.NoFocus
                        text: qsTr("取消全选")
                        sizeHint: "small"
                        onClicked: root.clearKeySelection()
                    }
                }

                KeyboardView {
                    objectName: "kbView"
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    Layout.minimumWidth: 0
                    layout: root.layoutList()
                    boardW: root.boardWidth
                    boardH: root.boardHeight
                    currentLayer: 0
                    selectedIdx: root.selectedIdx
                    multiSelect: true
                    selectedIndices: root.selectedIndices
                    showValues: root.showKeyValues
                    keyDetails: root.travelKeyList()
                    onKeyClicked: (idx) => root.toggleKeySelection(idx)
                    onBackgroundClicked: root.clearKeySelection()
                }

                HusRectangle {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 196
                    visible: root.previewOn
                    color: HusTheme.Primary.colorBgContainer
                    radius: HusTheme.Primary.radiusPrimaryLG
                    border.width: 0

                    ColumnLayout {
                        anchors.fill: parent
                        anchors.margins: 8
                        spacing: 2

                        RowLayout {
                            Layout.fillWidth: true
                            Item { Layout.fillWidth: true }
                            Rectangle {
                                Layout.alignment: Qt.AlignVCenter
                                width: 8; height: 8; radius: 2
                                color: HusTheme.isDark ? "#2dd4bf" : "#0f766e"; opacity: 0.75
                            }
                            HusText {
                                Layout.alignment: Qt.AlignVCenter
                                text: qsTr("触发死区")
                                color: HusTheme.Primary.colorTextTertiary
                                font.pixelSize: 11
                            }
                            Item { width: 10 }
                            Rectangle {
                                Layout.alignment: Qt.AlignVCenter
                                width: 8; height: 8; radius: 2
                                color: HusTheme.isDark ? "#722ed1" : "#6d28d9"; opacity: 0.75
                            }
                            HusText {
                                Layout.alignment: Qt.AlignVCenter
                                text: qsTr("重置死区")
                                color: HusTheme.Primary.colorTextTertiary
                                font.pixelSize: 11
                            }
                            Item { width: 4 }
                        }

                        RowLayout {
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            spacing: 14
                            TravelCapsule {
                                Layout.preferredWidth: root.narrow ? 220 : 300
                                Layout.fillHeight: true
                                totalMm: root.fShaftTotal
                                shaftName: root.fShaftName
                                actuationMm: root.fAct
                                releaseMm: Math.max(0, root.fAct - (root.fRtOn ? root.fRrt : 0))
                                depthMm: root.liveDepth
                                rtOn: root.fRtOn
                                continuous: root.fContinuous
                                rtPress: root.fPrt
                                rtRelease: root.fRrt
                                topDeadzoneMm: root.fRdz
                                bottomDeadzoneMm: root.fPdz
                            }
                            TravelChart {
                                Layout.fillWidth: true
                                Layout.fillHeight: true
                                samples: root.chartSamples
                                maxMm: root.fShaftTotal
                                actuationMm: root.fAct
                                releaseMm: Math.max(0, root.fAct - (root.fRtOn ? root.fRrt : 0))
                                rtOn: root.fRtOn
                                rtPressMm: root.fPrt
                                rtReleaseMm: root.fRrt
                                topDeadzoneMm: root.fRdz
                                bottomDeadzoneMm: root.fPdz
                            }
                        }
                    }
                }
            }
        }

        Rectangle {
            Layout.fillHeight: true
            Layout.preferredWidth: 1
            color: HusTheme.Primary.colorBorder
        }

        HusRectangle {
            Layout.fillHeight: true
            objectName: "keysRightPanel"
            Layout.preferredWidth: root.sidePanelWidth
            Layout.minimumWidth: 240
            Layout.maximumWidth: 380
            color: HusTheme.Primary.colorBgContainer
            radius: HusTheme.Primary.radiusPrimaryLG
            border.width: 0

            Flickable {
                objectName: "keysRightFlick"
                id: rightFlick
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.top: parent.top
                anchors.bottom: relatedSettings.top
                clip: true
                contentWidth: width
                contentHeight: rightCol.implicitHeight + 28
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: ScrollBar {}

                ColumnLayout {
                    id: rightCol
                    x: 14
                    y: 14
                    width: parent.width - 28
                    spacing: 10

                    HusText {
                        text: qsTr("行程设置")
                    font.bold: true
                    color: HusTheme.Primary.colorTextPrimary
                }

                HusText {
                    Layout.fillWidth: true
                    text: root.selectedKey === null
                          ? qsTr("未选择按键（点击左侧键盘图选择）")
                          : ((root.selectionCount() > 1 ? (qsTr("已选 ") + root.selectionCount() + qsTr(" 键 · 主键：")) : qsTr("物理键："))
                             + root.selectedKey.display + qsTr(" · 矩阵 #") + root.selectedIdx)
                    color: HusTheme.Primary.colorTextSecondary
                    wrapMode: Text.WordWrap
                }

                
                HusText {
                    Layout.fillWidth: true
                    visible: root.selectedKey === null
                    text: qsTr("请先在键盘图上点击一个按键。")
                    color: HusTheme.Primary.colorTextTertiary
                    wrapMode: Text.WordWrap
                }

                RowLayout {
                    Layout.fillWidth: true
                    visible: root.hasTravel && root.selectedKey !== null
                    HusText {
                        Layout.fillWidth: true
                        text: qsTr("触发参数（该键）")
                        color: HusTheme.Primary.colorTextTertiary
                        font.pixelSize: 12
                    }
                    HusText {
                        text: qsTr("实时预览")
                        color: HusTheme.Primary.colorTextTertiary
                        font.pixelSize: 12
                    }
                    HusSwitch {
                        focusPolicy: Qt.NoFocus
                        id: previewSwitch
                        objectName: "previewSwitch"
                        checked: root.previewOn
                        enabled: root.selectedKey !== null
                        onCheckedChanged: {
                            if (checked !== root.previewOn)
                                root.setPreview(checked);
                        }
                    }
                }

                GridLayout {
                    columns: 2
                    Layout.fillWidth: true
                    columnSpacing: 10
                    rowSpacing: 8
                    visible: root.hasTravel && root.selectedKey !== null
                    enabled: root.selectedKey !== null && root.hasTravel

                    HusText { text: qsTr("行程 (mm)"); color: HusTheme.Primary.colorTextSecondary }
                    HusInputNumber {
                        id: actInput
                        Layout.fillWidth: true
                        min: root.travelMinMm
                        max: root.travelMaxMm
                        step: 0.05
                        precision: 2
                        value: root.fAct
                        onValueChanged: if (Math.abs(root.fAct - value) > 0.000001) root.fAct = value
                    }
                    HusText { text: qsTr("触发死区"); color: HusTheme.Primary.colorTextSecondary }
                    HusInputNumber {
                        id: pdzInput
                        Layout.fillWidth: true
                        min: 0
                        max: 1.00
                        step: 0.01
                        precision: 2
                        value: root.fPdz
                        onValueChanged: if (Math.abs(root.fPdz - value) > 0.000001) root.fPdz = value
                    }
                    HusText { text: qsTr("重置死区"); color: HusTheme.Primary.colorTextSecondary }
                    HusInputNumber {
                        id: rdzInput
                        Layout.fillWidth: true
                        min: 0
                        max: 1.00
                        step: 0.01
                        precision: 2
                        value: root.fRdz
                        onValueChanged: if (Math.abs(root.fRdz - value) > 0.000001) root.fRdz = value
                    }
                    HusText {
                        Layout.columnSpan: 2
                        Layout.fillWidth: true
                        visible: root.fPdz === 0 || root.fRdz === 0
                        text: qsTr("死区为0时，会出现手指轻微抖动就判定为按键按下/释放的情况，请谨慎设置")
                        color: HusTheme.isDark ? HusTheme.Primary.colorWarning
                                               : HusTheme.Primary.colorWarningText
                        font.pixelSize: 11
                        wrapMode: Text.WordWrap
                    }
                    HusText { text: qsTr("快速触发 (RT)"); color: HusTheme.Primary.colorTextSecondary }
                    HusSwitch {
                        id: rtSwitch
                        focusPolicy: Qt.NoFocus
                        checked: root.fRtOn
                        onCheckedChanged: if (checked !== root.fRtOn) root.fRtOn = checked
                    }
                    HusText { text: qsTr("连续快速触发"); color: HusTheme.Primary.colorTextSecondary; visible: root.fRtOn }
                    HusSwitch {
                        id: continuitySwitch
                        focusPolicy: Qt.NoFocus
                        checked: root.fContinuous
                        enabled: root.fRtOn
                        visible: root.fRtOn
                        onCheckedChanged: if (checked !== root.fContinuous) root.fContinuous = checked
                    }
                    HusText { text: qsTr("按下 RT"); color: HusTheme.Primary.colorTextSecondary; visible: root.fRtOn }
                    HusInputNumber {
                        id: prtInput
                        Layout.fillWidth: true
                        min: 0.02
                        max: 2.0
                        step: 0.01
                        precision: 2
                        visible: root.fRtOn
                        value: root.fPrt
                        onValueChanged: if (Math.abs(root.fPrt - value) > 0.000001) root.fPrt = value
                    }
                    HusText { text: qsTr("抬起 RT"); color: HusTheme.Primary.colorTextSecondary; visible: root.fRtOn }
                    HusInputNumber {
                        id: rrtInput
                        Layout.fillWidth: true
                        min: 0.02
                        max: 2.0
                        step: 0.01
                        precision: 2
                        visible: root.fRtOn
                        value: root.fRrt
                        onValueChanged: if (Math.abs(root.fRrt - value) > 0.000001) root.fRrt = value
                    }
                }

                // 英文标签较长：轴体选择占一行，应用按钮另起一行占满宽度，避免右侧截断。
                ColumnLayout {
                    Layout.fillWidth: true
                    visible: root.hasTravel && root.selectedKey !== null
                    spacing: 6
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 8
                        HusText {
                            text: qsTr("轴体")
                            color: HusTheme.Primary.colorTextSecondary
                        }
                        HusSelect {
                            id: shaftSelect
                            objectName: "shaftSelect"
                            Layout.fillWidth: true
                            model: root.shaftOptions
                            currentIndex: root.shaftIndex()
                            // 轴体是每键必有的固定型号（写设备时按 fShaft 写入），不存在「未选择」状态。
                            clearEnabled: false
                            onActivated: (index) => {
                                if (index >= 0 && index < root.shaftOptions.length) {
                                    var info = root.shaftOptions[index];
                                    root.fShaft = info.value;
                                    root.fShaftName = info.label;
                                    root.fShaftTotal = info.travel || 4.0;
                                }
                            }
                        }
                    }
                    HusButton {
                        Layout.fillWidth: true
                        focusPolicy: Qt.NoFocus
                        text: root.selectionCount() > 1 ? (qsTr("应用轴体（") + root.selectionCount() + qsTr(" 键）")) : qsTr("应用轴体")
                        sizeHint: "small"
                        enabled: root.selectionCount() > 0 && !root.applyingTravel
                        onClicked: {
                            if (root.selectionCount() > 1) {
                                if (typeof backend.applyShaftManyAsync === "function") {
                                    root.startTravelBatch(backend.applyShaftManyAsync(
                                        root.selectedIndices, root.fShaft));
                                    return;
                                }
                                backend.applyShaftMany(root.selectedIndices, root.fShaft);
                            } else {
                                if (typeof backend.applyShaftAsync === "function") {
                                    root.startTravelBatch(backend.applyShaftAsync(
                                        root.selectedIdx, root.fShaft));
                                    return;
                                }
                                backend.applyShaft(root.selectedIdx, root.fShaft);
                            }
                        }
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    visible: root.hasTravel && root.selectedKey !== null
                    HusText {
                        Layout.fillWidth: true
                        text: qsTr("断触优化（全局）：触底始终视为触发")
                        color: HusTheme.Primary.colorTextTertiary
                        font.pixelSize: 11
                        wrapMode: Text.WordWrap
                    }
                    HusSwitch {
                        focusPolicy: Qt.NoFocus
                        enabled: !root.applyingTravel
                        checked: root.bottomOpt
                        onCheckedChanged: {
                            if (checked !== root.bottomOpt) {
                                root.bottomOpt = checked;
                                if (typeof backend.setBottomOptimizeAsync === "function") {
                                    root.startTravelBatch(backend.setBottomOptimizeAsync(checked));
                                    return;
                                }
                                backend.setBottomOptimize(checked);
                            }
                        }
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 10
                    visible: root.hasTravel && root.selectedKey !== null
                    HusButton {
                        focusPolicy: Qt.NoFocus
                        text: root.selectionCount() > 1 ? (qsTr("写入触发/RT 参数（") + root.selectionCount() + qsTr(" 键）")) : qsTr("写入触发/RT 参数")
                        enabled: root.selectionCount() > 0 && !root.applyingTravel
                        onClicked: root.beginWriteTravel()
                    }
                    Item { Layout.fillWidth: true }
                }

                // 英文按钮较长：用 Flow 自动换行，避免三个按钮超出右栏被截断。
                Flow {
                    Layout.fillWidth: true
                    spacing: 8
                    visible: root.hasTravel && root.selectedKey !== null
                    HusButton {
                        focusPolicy: Qt.NoFocus
                        text: qsTr("行程应用到全部")
                        sizeHint: "small"
                        enabled: root.selectedKey !== null && !root.applyingTravel
                        onClicked: root.beginApplyTravelAll()
                    }
                    HusButton {
                        focusPolicy: Qt.NoFocus
                        text: qsTr("RT 应用到全部")
                        sizeHint: "small"
                        enabled: root.selectedKey !== null && !root.applyingTravel
                        onClicked: root.beginApplyRtAll()
                    }
                    HusButton {
                        focusPolicy: Qt.NoFocus
                        text: qsTr("死区应用到全部")
                        sizeHint: "small"
                        enabled: root.selectedKey !== null && !root.applyingTravel
                        onClicked: root.beginApplyDeadzoneAll()
                    }
                }

                HusText {
                    Layout.fillWidth: true
                    visible: root.selectedKey !== null && root.hasTravel
                    text: qsTr("行程写入后自动回读校验。")
                    color: HusTheme.Primary.colorTextTertiary
                    font.pixelSize: 11
                    wrapMode: Text.WordWrap
                }

                }
            }

            ColumnLayout {
                id: relatedSettings
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.bottom: parent.bottom
                anchors.leftMargin: 14
                anchors.rightMargin: 14
                anchors.bottomMargin: 14
                spacing: 8

                HusText {
                    Layout.fillWidth: true
                    visible: root.performanceEnabled
                    text: qsTr("相关设置")
                    color: HusTheme.Primary.colorTextTertiary
                    font.pixelSize: 12
                }

                SettingsLinkCard {
                    objectName: "performanceLink"
                    Layout.fillWidth: true
                    visible: root.performanceEnabled
                    iconSource: HusIcon.ThunderboltOutlined
                    label: qsTr("性能")
                    onClicked: root.performanceRequested()
                }
            }
        }
    }


    LModal {
        id: multiTravelConfirm
        modal: true
        tone: "info"
        title: qsTr("批量写入行程参数")
        description: qsTr("将把当前触发/RT 参数写入 ") + root.selectedIndices.length + qsTr(" 个按键，继续？")
        confirmText: qsTr("写入")
        cancelText: qsTr("取消")
        onConfirm: {
            multiTravelConfirm.closeForWork();
            Qt.callLater(function() { root.writeTravel(); });
        }
        onCancel: close()
    }

    LModal {
        id: allTravelConfirm
        modal: true
        tone: "warning"
        title: qsTr("应用到全部按键")
        description: qsTr("将把当前行程 ") + root.fAct.toFixed(2) + qsTr(" mm 写入全部物理按键，继续？")
        confirmText: qsTr("写入全部")
        cancelText: qsTr("取消")
        onConfirm: {
            allTravelConfirm.closeForWork();
            Qt.callLater(function() { root.doApplyTravelAll(); });
        }
        onCancel: close()
    }

    LModal {
        id: allDeadzoneConfirm
        modal: true
        tone: "warning"
        title: qsTr("死区应用到全部按键")
        description: qsTr("将把当前死区设置（触发 ") + root.fPdz.toFixed(2) + qsTr(" mm / 重置 ")
                     + root.fRdz.toFixed(2) + qsTr(" mm）写入全部物理按键，继续？")
        confirmText: qsTr("写入全部")
        cancelText: qsTr("取消")
        onConfirm: {
            allDeadzoneConfirm.closeForWork();
            Qt.callLater(function() { root.doApplyDeadzoneAll(); });
        }
        onCancel: close()
    }

    LModal {
        id: allRtConfirm
        modal: true
        tone: "warning"
        title: qsTr("RT 应用到全部按键")
        description: qsTr("将把当前 RT 设置（") + (root.fRtOn ? (root.fContinuous ? qsTr("开启 + 连续快速触发") : qsTr("开启")) : qsTr("关闭"))
                     + qsTr("，按下 ") + root.fPrt.toFixed(2) + qsTr(" mm / 抬起 ") + root.fRrt.toFixed(2)
                     + qsTr(" mm）写入全部物理按键，继续？")
        confirmText: qsTr("写入全部")
        cancelText: qsTr("取消")
        onConfirm: {
            allRtConfirm.closeForWork();
            Qt.callLater(function() { root.doApplyRtAll(); });
        }
        onCancel: close()
    }
}
