import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic
import HuskarUI.Basic
import "../components"

Item {
    id: root
    // Canonical-only page: device readiness / limits come from the nested
    // CanonicalState view; the flat dev map is no longer read.  Macro data is
    // the lazy canonical.macros section (filled by backend.readMacros/
    // readMacrosQuiet, never by a plain state read); loadMacros() still asks
    // the backend to re-read the device and then prefers that canonical data.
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

    // 未写入修改保护：当前选中宏的步骤 vs 上次从设备读取的步骤。
    property bool dirty: false
    property var deviceSteps: []
    signal guardNavigationRequested(var action)

    property int selectedMacro: 1
    property var macros: []
    property var steps: []
    property var generalOptions: []
    property var dirOptions: [{ "label": qsTr("按下") }, { "label": qsTr("抬起") }]
    property var macroList: []
    property bool recording: false
    readonly property bool compact: width < 1040
    readonly property int colDrag: compact ? 24 : 24
    readonly property int colSeq: compact ? 30 : 36
    readonly property int colDir: compact ? 74 : 90
    readonly property int colKey: compact ? 118 : 150
    readonly property int colDelay: compact ? 88 : 110
    readonly property int stepSpacing: compact ? 5 : 8
    property int dragFromIndex: -1
    property bool draggingStep: false
    property int dropTargetIndex: -1
    property real dragMouseX: 0
    property real dragMouseY: 0
    property string dragGhostText: ""
    property bool macroLoaded: false
    // loadMacros() 触发 backend 读取并 emit updated，canonical 变化会再次进入
    // onCanonicalChanged；用该标志防止同一次读取重入。
    property bool macrosLoading: false

    onStepsChanged: root.refreshDirty()

    function cloneSteps(list) {
        var out = [];
        for (var i = 0; i < list.length; i++)
            out.push({ "down": list[i].down, "token": list[i].token, "delay": list[i].delay });
        return out;
    }

    function stepsEquals(a, b) {
        if (!a || !b || a.length !== b.length)
            return false;
        for (var i = 0; i < a.length; i++) {
            if (a[i].down !== b[i].down || a[i].token !== b[i].token || a[i].delay !== b[i].delay)
                return false;
        }
        return true;
    }

    function refreshDirty() {
        root.dirty = !stepsEquals(root.steps, root.deviceSteps);
    }

    // 设备步骤是“已写入”的基准；重新读取/切换宏后重新建立基准。
    function markDeviceSteps(arr) {
        root.deviceSteps = cloneSteps(arr);
        root.refreshDirty();
    }

    function rebuildOptions() {
        var all = backend.keyOptions();
        var out = [];
        for (var i = 0; i < all.length; i++) {
            var g = all[i].group;
            if (g === qsTr("字母") || g === qsTr("数字") || g === qsTr("功能") || g === qsTr("功能键") || g === qsTr("修饰键"))
                out.push(all[i]);
        }
        generalOptions = out;
    }

    function stepIndex(token) {
        for (var i = 0; i < generalOptions.length; i++) {
            if (String(generalOptions[i].token).toUpperCase() === String(token).toUpperCase())
                return i;
        }
        return -1;
    }

    // 宏槽数只读 canonical.limits.macroSlots；缺失时回退 NANO68 的 10 槽常量。
    readonly property int macroSlotCount: {
        var limits = canonicalSection("limits");
        var value = limits ? limits.macroSlots : undefined;
        return (typeof value === "number" && value > 0) ? Math.floor(value) : 10;
    }

    // 懒加载的 canonical 宏段：后端读宏成功后写入 canonical.macros（并 emit
    // updated）；缺失或数量不符（尚未读取 / 读取失败已被清空）时返回 null。
    function canonicalMacros() {
        var list = root.canonical ? root.canonical.macros : null;
        if (!list || typeof list.length !== "number"
                || list.length !== root.macroSlotCount)
            return null;
        return list;
    }

    // 用一份设备宏列表重建槽位摘要并重置步骤编辑基线。
    function applyMacros(list) {
        if (!list || list.length !== root.macroSlotCount)
            return false;
        macros = list;
        var items = [];
        for (var n = 1; n <= root.macroSlotCount; n++) {
            var count = 0;
            for (var i = 0; i < macros.length; i++)
                if (macros[i].number === n) count = macros[i].steps.length;
            items.push({ "number": n, "count": count });
        }
        macroList = items;
        syncSteps();
        macroLoaded = true;
        return true;
    }

    function loadMacros(quiet) {
        if (!root.deviceReady() || root.macrosLoading)
            return false;
        // quiet=true 用于进入页面时自动重置：真实读取设备但不闪全屏遮罩。
        // 读取设备会同时刷新 canonical.macros；成功后以 canonical 数据为准，
        // canonical 尚未更新（旧后端 / 信号延迟）时用本次返回列表兜底一次。
        root.macrosLoading = true;
        var read = [];
        try {
            read = quiet ? backend.readMacrosQuiet() : backend.readMacros();
        } finally {
            root.macrosLoading = false;
        }
        var source = root.canonicalMacros();
        if (!source && read && read.length === root.macroSlotCount)
            source = read;
        // 读取失败不能当成“全部宏为空”，否则会清掉用户正在编辑的步骤。
        if (!source) {
            if (!backend.message || backend.message.length === 0) {
                var win = root.Window.window;
                if (win && win.showToast)
                    win.showToast(qsTr("读取宏失败，已保留当前编辑"));
            }
            return false;
        }
        return root.applyMacros(source);
    }

    function syncSteps() {
        var found = null;
        for (var i = 0; i < macros.length; i++)
            if (macros[i].number === selectedMacro) found = macros[i];
        var arr = [];
        if (found) {
            for (var j = 0; j < found.steps.length; j++) {
                var s = found.steps[j];
                arr.push({ "down": s.down, "token": s.token, "delay": s.delay });
            }
        }
        markDeviceSteps(arr);
        steps = arr;
        refreshDirty();
    }

    function selectMacro(n) {
        if (n === selectedMacro)
            return;
        selectedMacro = n;
        syncSteps();
    }

    // 切换宏槽位会丢掉当前宏的未保存步骤，因此走 Main 的统一 guard。
    function requestSelectMacro(n) {
        if (n === selectedMacro)
            return;
        if (!root.dirty) {
            selectMacro(n);
            return;
        }
        root.guardNavigationRequested(function() { root.selectMacro(n); });
    }

    function addStep() {
        var arr = steps.slice();
        arr.push({ "down": true, "token": "A", "delay": 50 });
        steps = arr;
    }

    function removeStep(index) {
        var arr = steps.slice();
        arr.splice(index, 1);
        steps = arr;
    }

    function moveStep(index, delta) {
        moveStepTo(index, index + delta);
    }

    function moveStepTo(from, to) {
        if (from < 0 || to < 0 || from >= steps.length || to >= steps.length || from === to) return;
        var arr = steps.slice();
        var item = arr.splice(from, 1)[0];
        arr.splice(to, 0, item);
        steps = arr;
    }

    function beginStepDrag(index) {
        dragFromIndex = index;
        draggingStep = true;
        dropTargetIndex = index;
        var s = steps[index];
        dragGhostText = qsTr("第 ") + (index + 1) + qsTr(" 步 · ") + (s.down ? qsTr("按下") : qsTr("抬起")) + " "
                        + s.token + " · " + s.delay + "ms";
    }

    function updateStepDrag(listY, rootX, rootY) {
        dragMouseX = rootX;
        dragMouseY = rootY;
        var contentY = listY + stepList.contentY;
        var target = Math.round(contentY / 44);
        dropTargetIndex = Math.max(0, Math.min(steps.length, target));
    }

    function finishStepDrag(from) {
        if (!draggingStep) return;
        var target = dropTargetIndex;
        if (target < 0) target = from;
        var arr = steps.slice();
        var item = arr.splice(from, 1)[0];
        if (target > from) target -= 1;
        target = Math.max(0, Math.min(arr.length, target));
        var insertedIndex = target;
        arr.splice(target, 0, item);
        cancelStepDrag();
        steps = arr;
        stepList.forceLayout();
        Qt.callLater(function() {
            if (!stepList)
                return;
            stepList.forceLayout();
            // 拖拽完成后定位到插入位置附近，而不是因 model 重置回到顶部。
            stepList.positionViewAtIndex(
                Math.max(0, Math.min(steps.length - 1, insertedIndex)), ListView.Center);
        });
    }

    function cancelStepDrag() {
        dragFromIndex = -1;
        draggingStep = false;
        dropTargetIndex = -1;
        dragGhostText = "";
        dragMouseX = 0;
        dragMouseY = 0;
    }

    function autoScrollTick() {
        if (!root.draggingStep || !stepList)
            return;
        var pt = stepList.mapFromItem(root, root.dragMouseX, root.dragMouseY);
        if (pt.x < 0 || pt.x > stepList.width)
            return;
        var zone = Math.min(64, stepList.height * 0.2);
        var maxStep = 14;
        var delta = 0;
        if (pt.y < zone)
            delta = -Math.min(maxStep, 2 + Math.round((zone - pt.y) / zone * maxStep));
        else if (pt.y > stepList.height - zone)
            delta = Math.min(maxStep, 2 + Math.round((pt.y - (stepList.height - zone)) / zone * maxStep));
        if (delta === 0)
            return;
        var maxY = Math.max(0, stepList.contentHeight - stepList.height);
        var nextY = Math.max(0, Math.min(maxY, stepList.contentY + delta));
        if (Math.abs(nextY - stepList.contentY) < 0.5)
            return;
        stepList.contentY = nextY;
        root.updateStepDrag(pt.y, root.dragMouseX, root.dragMouseY);
    }

    function updateStep(index, field, value) {
        var arr = steps.slice();
        var item = { "down": arr[index].down, "token": arr[index].token, "delay": arr[index].delay };
        item[field] = value;
        arr[index] = item;
        steps = arr;
    }

    function buildSpec() {
        var parts = [];
        for (var i = 0; i < steps.length; i++) {
            var s = steps[i];
            if (!s.token) continue;
            parts.push((s.down ? "down" : "up") + ":" + s.token + ":" + Math.round(s.delay));
        }
        return parts.join(",");
    }

    // 离开/写入前先停掉实时录制：保证先停止键盘上报再写设备，
    // 也避免「配置未保存」弹窗期间按键继续追加步骤。
    function prepareLeave() {
        if (recording)
            stopRecord();
        if (draggingStep)
            cancelStepDrag();
    }

    property bool applyingMacro: false

    function saveMacro(syncMode) {
        if (root.recording)
            root.stopRecord();
        // 未保存离开必须同步保存：调用方要立刻拿到成功/失败决定是否跳转。
        if (!syncMode && typeof backend.writeMacroAsync === "function") {
            root.applyingMacro = true;
            var pending = null;
            try {
                pending = backend.writeMacroAsync(selectedMacro, root.buildSpec());
            } catch (err) {
                pending = null;
            }
            if (!pending || pending.ok !== true) {
                root.applyingMacro = false;
                if (pending && pending.message)
                    backend.showToast(pending.message);
                return false;
            }
            return true;
        }
        var res = backend.writeMacro(selectedMacro, root.buildSpec());
        if (res && res.ok === true) {
            var saved = root.cloneSteps(root.steps);
            // 写入成功后重新从设备读取，并以此为新的“已写入”基准。
            if (loadMacros() !== true) {
                // canonical.status 陈旧或回读失败：写入本身已成功，用刚保存的步骤作为基线，
                // 避免页面仍被判为 dirty 而重复拦截/重复写。
                root.deviceSteps = saved;
                root.dirty = false;
            }
            return true;
        }
        return false;
    }

    function savePending() {
        root.prepareLeave();
        return root.saveMacro(true);
    }

    function discardPending() {
        root.prepareLeave();
        // 丢弃未保存步骤，回到最近一次从设备读取的状态（不主动读写设备）。
        root.syncSteps();
        root.dirty = false;
    }

    // 只清空当前编辑列表，不写入设备；保存宏时才真正写设备。
    function clearMacro() {
        if (root.recording)
            return;
        root.steps = [];
        root.refreshDirty();
        var win = root.Window.window;
        if (win && win.showToast)
            win.showToast(qsTr("已清空编辑列表（未写入设备），点「保存宏」后生效"));
    }

    function doBeginRecord() {
        var r = backend.startMacroRecord();
        if (r && r.ok === true) {
            steps = [];
            recording = true;
            root.forceActiveFocus();
        }
    }

    function beginRecord() {
        if (recording) return;
        if (steps.length > 0) {
            recordConfirm.open();
            return;
        }
        doBeginRecord();
    }

    function stopRecord() {
        if (!recording) return;
        backend.stopMacroRecord();
        recording = false;
    }

    function toggleRecord() {
        if (recording) stopRecord();
        else beginRecord();
    }

    onVisibleChanged: {
        if (!visible) {
            if (recording)
                backend.stopMacroRecord();
            if (draggingStep)
                cancelStepDrag();
            return;
        }
        // 每次进入宏页都回到第一个槽位（M1），再重新从设备读取并重置步骤编辑状态；
        // 读取失败时保留现有编辑与 dirty（loadMacros 内部已处理）。
        root.selectedMacro = 1;
        if (root.deviceReady()) {
            loadMacros(true);
        } else {
            root.dirty = false;
            root.macroLoaded = false;
        }
        if (macroSlotList)
            macroSlotList.positionViewAtBeginning();
        if (stepList)
            stepList.positionViewAtBeginning();
    }

    Connections {
        target: backend
        function onMacroRecordingChanged(on) {
            root.recording = on;
            if (on)
                root.forceActiveFocus();   // 录制时移走按钮焦点，避免空格触发按钮
        }
        function onMacroRecordStep(down, key, delay, token) {
            var arr = root.steps.slice();
            arr.push({ "down": down === 1, "token": token, "delay": delay });
            root.steps = arr;
            stepList.positionViewAtEnd();
        }
    }

    Component.onCompleted: {
        rebuildOptions();
        if (root.deviceReady()) loadMacros();
    }

    onCanonicalChanged: {
        if (!root.deviceReady()) {
            macroLoaded = false;
            return;
        }
        // 只加载当前可见页面；隐藏页面在进入时由 onVisibleChanged 再读，
        // 避免首次进入配置页时为不可见的宏页额外开一次设备会话。
        // loadMacros 自己读设备会 emit updated（canonical 刷新），防止重入。
        if (root.visible && !macroLoaded && !root.macrosLoading) loadMacros();
    }

    Connections {
        target: backend
        function onOperationFinished(op, result) {
            if (op !== "writeMacro")
                return;
            root.applyingMacro = false;
            if (result && result.ok === true) {
                var list = root.canonicalMacros();
                if (!list && !root.loadMacros())
                    return;
                if (list)
                    root.applyMacros(list);
                root.deviceSteps = root.cloneSteps(root.steps);
                root.dirty = false;
            }
        }
    }

    Timer {
        id: dragAutoScrollTimer
        interval: 16
        repeat: true
        running: root.draggingStep
        onTriggered: root.autoScrollTick()
    }

    RowLayout {
        anchors.fill: parent
        anchors.margins: 20
        spacing: 6

        HusRectangle {
            Layout.fillHeight: true
            Layout.preferredWidth: 300
            color: HusTheme.Primary.colorBgContainer
            radius: HusTheme.Primary.radiusPrimaryLG
            border.width: 0

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 14
                spacing: 8

                RowLayout {
                    Layout.fillWidth: true
                    HusText {
                        text: qsTr("宏槽位")
                        font.bold: true
                        color: HusTheme.Primary.colorTextPrimary
                    }
                    Item { Layout.fillWidth: true }
                    HusButton {
                        focusPolicy: Qt.NoFocus
                        text: qsTr("重新读取")
                        sizeHint: "small"
                        enabled: !root.recording
                        onClicked: root.loadMacros()
                    }
                }

                ListView {
                    id: macroSlotList
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true
                    model: root.macroList
                    boundsBehavior: Flickable.StopAtBounds
                    ScrollBar.vertical: ScrollBar {}

                    delegate: Item {
                        width: ListView.view.width
                        height: 44
                        HoverHandler { id: hov }
                        Rectangle {
                            anchors.fill: parent
                            anchors.margins: 2
                            radius: 6
                            color: root.selectedMacro === modelData.number ? HusTheme.Primary.colorFillSecondary
                                 : (hov.hovered ? HusTheme.Primary.colorFillTertiary : "transparent")
                            border.color: root.selectedMacro === modelData.number ? HusTheme.Primary.colorPrimary : "transparent"
                            border.width: 1
                        }
                        RowLayout {
                            anchors.fill: parent
                            anchors.leftMargin: 10
                            anchors.rightMargin: 10
                            HusText {
                                text: "M" + modelData.number
                                color: root.selectedMacro === modelData.number ? HusTheme.Primary.colorPrimary : HusTheme.Primary.colorTextPrimary
                                font.bold: true
                            }
                            Item { Layout.fillWidth: true }
                            HusText {
                                text: modelData.count > 0 ? (modelData.count + qsTr(" 步")) : qsTr("空")
                                color: HusTheme.Primary.colorTextTertiary
                                font.pixelSize: 12
                            }
                        }
                        TapHandler { onTapped: if (!root.recording) root.requestSelectMacro(modelData.number) }
                    }
                }

                HusText {
                    Layout.fillWidth: true
                    text: qsTr("宏需要绑定到按键才生效：高级键页 → 绑定类型选「宏」。")
                    color: HusTheme.Primary.colorTextTertiary
                    font.pixelSize: 11
                    wrapMode: Text.WordWrap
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
            Layout.fillWidth: true
            color: HusTheme.Primary.colorBgContainer
            radius: HusTheme.Primary.radiusPrimaryLG
            border.width: 0

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 14
                spacing: 10

                RowLayout {
                    Layout.fillWidth: true
                    HusText {
                        text: "M" + root.selectedMacro + qsTr(" 步骤（") + root.steps.length + qsTr(" 步）")
                        font.bold: true
                        color: HusTheme.Primary.colorTextPrimary
                    }
                    Item { Layout.fillWidth: true }
                    HusText {
                        visible: root.recording
                        text: qsTr("● 录制中…按键盘录入，停止前请松开所有按键")
                        color: HusTheme.isDark ? HusTheme.Primary.colorWarning
                                               : HusTheme.Primary.colorWarningText
                        font.pixelSize: 12
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8
                    HusButton {
                        id: recordButton
                        objectName: "recordButton"
                        focusPolicy: Qt.NoFocus
                        text: root.recording ? (qsTr("停止录制（") + root.steps.length + qsTr(" 步）")) : qsTr("录制宏")
                        type: HusButton.Type_Primary
                        onClicked: root.toggleRecord()
                    }
                    HusButton {
                        focusPolicy: Qt.NoFocus
                        text: qsTr("添加步骤")
                        enabled: !root.recording
                        onClicked: root.addStep()
                    }
                    HusButton {
                        focusPolicy: Qt.NoFocus
                        text: qsTr("保存宏")
                        enabled: !root.recording && !root.applyingMacro && !backend.busy
                        onClicked: root.saveMacro(false)
                    }
                    HusButton {
                        focusPolicy: Qt.NoFocus
                        text: qsTr("清空列表")
                        enabled: !root.recording
                        onClicked: root.clearMacro()
                    }
                    Item { Layout.fillWidth: true }
                    HusText {
                        Layout.fillWidth: true
                        visible: !root.compact
                        horizontalAlignment: Text.AlignRight
                        wrapMode: Text.WordWrap
                        text: root.recording ? qsTr("录制中：按键会按实际顺序/间隔追加步骤")
                                            : qsTr("步骤按顺序执行；delay 为执行到该步前等待的毫秒数。")
                        color: root.recording
                               ? (HusTheme.isDark ? HusTheme.Primary.colorWarning : HusTheme.Primary.colorWarningText)
                               : HusTheme.Primary.colorTextTertiary
                        font.pixelSize: 11
                    }
                }

                
                RowLayout {
                    Layout.fillWidth: true
                    spacing: root.stepSpacing
                    HusText { Layout.preferredWidth: root.colDrag; text: qsTr("拖动"); color: HusTheme.Primary.colorTextTertiary; font.pixelSize: 12 }
                    HusText { Layout.preferredWidth: root.colSeq; text: qsTr("序号"); color: HusTheme.Primary.colorTextTertiary; font.pixelSize: 12 }
                    HusText { Layout.preferredWidth: root.colDir; text: qsTr("方向"); color: HusTheme.Primary.colorTextTertiary; font.pixelSize: 12 }
                    HusText { Layout.preferredWidth: root.colKey; text: qsTr("按键"); color: HusTheme.Primary.colorTextTertiary; font.pixelSize: 12 }
                    HusText { Layout.preferredWidth: root.colDelay; text: qsTr("延迟 (ms)"); color: HusTheme.Primary.colorTextTertiary; font.pixelSize: 12 }
                    Item { Layout.fillWidth: true }
                }

                Item {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    visible: root.steps.length > 0

                    ListView {
                        id: stepList
                        objectName: "macroStepList"
                        anchors.fill: parent
                        clip: true
                    interactive: !root.draggingStep
                    model: root.steps
                    boundsBehavior: Flickable.StopAtBounds
                    ScrollBar.vertical: ScrollBar {}

                    delegate: Item {
                        id: stepRow
                        width: ListView.view.width
                        height: 44
                        opacity: (root.draggingStep && root.dragFromIndex === index) ? 0.45 : 1.0

                        Rectangle {
                            anchors.left: parent.left
                            anchors.right: parent.right
                            anchors.top: parent.top
                            height: 1
                            color: HusTheme.Primary.colorTextSecondary
                            opacity: 0.7
                            visible: root.draggingStep && root.dropTargetIndex === index
                            z: 20
                        }
                        Rectangle {
                            anchors.left: parent.left
                            anchors.right: parent.right
                            anchors.bottom: parent.bottom
                            height: 1
                            color: HusTheme.Primary.colorTextSecondary
                            opacity: 0.7
                            visible: root.draggingStep && root.dropTargetIndex === root.steps.length
                                     && index === root.steps.length - 1
                            z: 20
                        }

                        RowLayout {
                            anchors.fill: parent
                            anchors.leftMargin: 2
                            anchors.rightMargin: 2
                            spacing: root.stepSpacing

                            Item {
                                Layout.preferredWidth: root.colDrag
                                Layout.fillHeight: true
                                HusText {
                                    anchors.centerIn: parent
                                    text: "≡"
                                    color: root.recording ? HusTheme.Primary.colorTextQuaternary : HusTheme.Primary.colorTextTertiary
                                    font.pixelSize: 16
                                }
                            }

                            HusText {
                                Layout.preferredWidth: root.colSeq
                                text: (index + 1)
                                color: HusTheme.Primary.colorTextSecondary
                            }

                            HusSelect {
                                objectName: "macroDirSelect"
                                Layout.preferredWidth: root.colDir
                                enabled: !root.recording
                                model: root.dirOptions
                                currentIndex: modelData.down ? 0 : 1
                                // 每一步必须有按下/抬起方向，清除会产生无方向的步骤。
                                clearEnabled: false
                                onActivated: (i) => root.updateStep(index, "down", i === 0)
                            }

                            LSelect {
                                objectName: "macroKeySelect"
                                Layout.preferredWidth: root.colKey
                                enabled: !root.recording
                                placeholderText: qsTr("请选择按键")
                                model: root.generalOptions
                                currentIndex: root.stepIndex(modelData.token)
                                onCurrentIndexChanged: {
                                    if (currentIndex !== root.stepIndex(modelData.token))
                                        root.updateStep(index, "token",
                                                        currentIndex >= 0 ? root.generalOptions[currentIndex].token : "");
                                }
                                onActivated: (i) => root.updateStep(index, "token", root.generalOptions[i].token)
                            }

                            HusInputNumber {
                                Layout.preferredWidth: root.colDelay
                                enabled: !root.recording
                                min: 0
                                max: 60000
                                step: 10
                                value: modelData.delay
                                onValueChanged: {
                                    if (Math.round(value) !== modelData.delay)
                                        root.updateStep(index, "delay", Math.round(value));
                                }
                            }

                            Item { Layout.fillWidth: true }

                            HusButton {
                                focusPolicy: Qt.NoFocus
                                text: "↑"
                                sizeHint: "small"
                                enabled: !root.recording && index > 0
                                onClicked: root.moveStep(index, -1)
                            }
                            HusButton {
                                focusPolicy: Qt.NoFocus
                                text: "↓"
                                sizeHint: "small"
                                enabled: !root.recording && index < root.steps.length - 1
                                onClicked: root.moveStep(index, 1)
                            }
                            HusButton {
                                focusPolicy: Qt.NoFocus
                                text: qsTr("删除")
                                sizeHint: "small"
                                enabled: !root.recording
                                onClicked: root.removeStep(index)
                            }
                        }
                    }
                    }

                    // 拖拽手柄的全局命中层：固定在列表视口上，不随 delegate 回收而消失，
                    // 小窗口下向下拖拽/自动滚动时也能持续保持拖拽状态。
                    MouseArea {
                        id: stepDragHandleArea
                        objectName: "macroStepDragHandle"
                        anchors.left: parent.left
                        anchors.top: parent.top
                        anchors.bottom: parent.bottom
                        width: root.colDrag + 8
                        visible: root.steps.length > 0
                        enabled: !root.recording
                        preventStealing: true
                        cursorShape: Qt.SizeVerCursor
                        property int pressedIndex: -1

                        function syncDrag(mouse) {
                            var pt = stepList.mapToItem(root, mouse.x, mouse.y);
                            root.updateStepDrag(mouse.y, pt.x, pt.y);
                        }

                        onPressed: (mouse) => {
                            var idx = Math.floor((stepList.contentY + mouse.y) / 44);
                            if (idx < 0 || idx >= root.steps.length) {
                                pressedIndex = -1;
                                return;
                            }
                            pressedIndex = idx;
                            root.beginStepDrag(idx);
                            syncDrag(mouse);
                        }
                        onPositionChanged: (mouse) => {
                            if (pressedIndex >= 0)
                                syncDrag(mouse);
                        }
                        onReleased: (mouse) => {
                            if (pressedIndex < 0)
                                return;
                            syncDrag(mouse);
                            var from = pressedIndex;
                            pressedIndex = -1;
                            root.finishStepDrag(from);
                        }
                        onCanceled: {
                            pressedIndex = -1;
                            root.cancelStepDrag();
                        }
                    }
                }

                Item {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    visible: root.steps.length === 0

                    ColumnLayout {
                        anchors.centerIn: parent
                        spacing: 8

                        HusText {
                            Layout.alignment: Qt.AlignHCenter
                            text: qsTr("当前宏暂无步骤")
                            color: HusTheme.Primary.colorTextSecondary
                            font.pixelSize: 14
                        }
                        HusText {
                            Layout.alignment: Qt.AlignHCenter
                            text: qsTr("点击「添加步骤」开始编辑，或点「录制宏」自动记录按键。")
                            color: HusTheme.Primary.colorTextTertiary
                            font.pixelSize: 12
                        }
                    }
                }

                HusText {
                    Layout.fillWidth: true
                    text: qsTr("提示：宏区总大小上限 0x400 字节（数据区约 960 字节），步骤过多时保存会报错；宏的按下/抬起用 HID 键码，支持字母/数字/功能键/修饰键。")
                    color: HusTheme.Primary.colorTextTertiary
                    font.pixelSize: 11
                    wrapMode: Text.WrapAnywhere
                }
            }
        }
    }


    Rectangle {
        id: stepDragGhost
        visible: root.draggingStep
        width: 300
        height: 38
        x: Math.max(6, Math.min(root.width - width - 6, root.dragMouseX + 16))
        y: Math.max(6, Math.min(root.height - height - 6, root.dragMouseY + 16))
        color: HusTheme.Primary.colorBgContainer
        radius: 6
        border.color: HusTheme.Primary.colorBorder
        border.width: 1
        z: 1000
        HusText {
            anchors.fill: parent
            anchors.leftMargin: 12
            anchors.rightMargin: 12
            verticalAlignment: Text.AlignVCenter
            text: root.dragGhostText
            color: HusTheme.Primary.colorTextPrimary
            font.pixelSize: 12
            elide: Text.ElideRight
        }
    }

    LModal {
        id: recordConfirm
        modal: true
        tone: "warning"
        title: qsTr("开始录制宏")
        description: qsTr("录制会清空当前编辑中的步骤（不会立即写入设备）。继续？")
        confirmText: qsTr("清空并开始")
        cancelText: qsTr("取消")
        onConfirm: {
            recordConfirm.closeForWork();
            Qt.callLater(function() { root.doBeginRecord(); });
        }
        onCancel: close()
    }
}
