import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic
import HuskarUI.Basic

Item {
    id: root
    // Canonical-only page: all device state comes from this nested
    // CanonicalState.to_dict() view.  The old flat dev map is no longer read.
    property var canonical: ({})

    // 本页只消费 rate / debounce（含展示名）：只读 canonical.performance，
    // 字段缺失时保留 NANO68 默认档位 / 空展示名。canonical.limits /
    // capabilities 在本页没有对应控件，bottomOptimize 的开关在 KeysPage，
    // 因此这里不新增 UI，保持现有文案 / 交互不变。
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

    function canonicalString(sectionName, key, fallback) {
        var value = root.canonicalValue(sectionName, key, undefined);
        return (typeof value === "string" && value.length > 0) ? value : fallback;
    }

    property int rateIndex: 0
    property int debIndex: 0
    // 设备就绪只认 canonical.status.ok；空 canonical / 未连接设备时为 false。
    readonly property bool deviceReady: {
        var status = root.canonicalSection("status");
        return !!(status && status.ok === true);
    }
    // 「当前：」展示名只取 canonical.performance，缺字段时为空串。
    readonly property string currentRateName: root.canonicalString(
                                                 "performance", "rateName", "")
    readonly property string currentDebounceName: root.canonicalString(
                                                     "performance", "debounceName", "")
    property var rateOptions: [
        { label: "8K", value: 1 },
        { label: "4K", value: 2 },
        { label: "2K", value: 3 },
        { label: "1K", value: 4 }
    ]
    property var debOptions: [
        { label: "Low", value: 0 },
        { label: "Middle", value: 1 },
        { label: "High", value: 2 }
    ]

    // 只读 canonical.performance 同步枚举下标；字段缺失 / 空 canonical 时
    // 保持 NANO68 默认档位（rateIndex 0 / debIndex 0）不变。
    function syncFromCanonical() {
        var status = root.canonicalSection("status");
        if (!status || status.ok !== true) return;
        var rate = root.canonicalNumber("performance", "rate");
        var debounce = root.canonicalNumber("performance", "debounce");
        if (typeof rate === "number" && isFinite(rate))
            rateIndex = Math.max(0, Math.min(3, rate - 1));
        if (typeof debounce === "number" && isFinite(debounce))
            debIndex = Math.max(0, Math.min(2, debounce));
    }

    // 从设备重新读取：新后端后台读（不冻界面），旧后端退化为同步 refresh()。
    // 成功提示由 backend.message 统一 toast；这里只处理请求被当场拒绝。
    property bool refreshing: false

    function refreshFromDevice() {
        if (typeof backend.refreshAsync === "function") {
            root.refreshing = true;
            var pending = null;
            try {
                pending = backend.refreshAsync();
            } catch (err) {
                pending = null;
            }
            if (!pending || pending.ok !== true) {
                root.refreshing = false;
                if (pending && pending.message)
                    backend.showToast(pending.message);
            }
            return;
        }
        backend.refresh();
    }

    onCanonicalChanged: syncFromCanonical()
    Component.onCompleted: syncFromCanonical()

    // 异步后台读完成（成功/失败）后复位刷新按钮状态。
    Connections {
        // 旧后端没有该信号时 target 置空，避免 QML 对不存在的信号产生告警。
        target: typeof backend.refreshFinished !== "undefined" ? backend : null
        function onRefreshFinished(result) {
            root.refreshing = false;
        }
    }

    Flickable {
        id: pageFlick
        anchors.fill: parent
        contentWidth: width
        contentHeight: col.height + 32
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar {}

        ColumnLayout {
            id: col
            x: 20
            y: 16
            width: parent.width - 40
            spacing: 14

            HusCard {
                Layout.fillWidth: true
                title: qsTr("性能设置")
                bodyDelegate: ColumnLayout {
                    spacing: 14
                    Row {
                        id: perfSelectRow
                        Layout.leftMargin: 15
                        Layout.rightMargin: 15
                        Layout.topMargin: 12
                        Layout.fillWidth: true
                        spacing: 20

                        HusSelect {
                            id: rateSelect
                            objectName: "rateSelect"
                            width: (perfSelectRow.width - perfSelectRow.spacing) / 2
                            model: root.rateOptions
                            currentIndex: root.rateIndex
                            // 轮询率是固定枚举，必须选一项后「应用」；清除只会留下空显示和过期的 rateIndex。
                            clearEnabled: false
                            onActivated: (index) => root.rateIndex = index
                        }
                        HusSelect {
                            id: debSelect
                            objectName: "debSelect"
                            width: (perfSelectRow.width - perfSelectRow.spacing) / 2
                            model: root.debOptions
                            currentIndex: root.debIndex
                            // 防抖等级同样是固定枚举，界面始终要显示当前档位，无空状态。
                            clearEnabled: false
                            onActivated: (index) => root.debIndex = index
                        }
                    }
                    // HusSelect 在用户点选时会内部改写 currentIndex，清掉声明式绑定；
                    // canonical 刷新后按设备值重新同步一次，保持旧版“回读即刷新”的行为。
                    Connections {
                        target: root
                        function onCanonicalChanged() {
                            rateSelect.currentIndex = root.rateIndex;
                            debSelect.currentIndex = root.debIndex;
                        }
                    }
                    RowLayout {
                        Layout.leftMargin: 15
                        Layout.rightMargin: 15
                        Layout.bottomMargin: 14
                        spacing: 10
                        HusButton {
                            focusPolicy: Qt.NoFocus
                            text: qsTr("应用性能设置")
                            type: HusButton.Type_Primary
                            // 异步执行：切换轮询率会等待 USB 重枚举并回读校验，
                            // 放到后台线程，避免主界面冻结。
                            onClicked: {
                                var r = backend.applyPerfAsync(root.rateIndex + 1, root.debIndex);
                                if (r && r.ok !== true && r.message)
                                    backend.showToast(r.message);
                            }
                        }
                        HusButton {
                            focusPolicy: Qt.NoFocus
                            text: qsTr("重新读取")
                            enabled: !root.refreshing && !backend.busy
                            onClicked: root.refreshFromDevice()
                        }
                        Item { Layout.fillWidth: true }
                        HusText {
                            text: qsTr("当前：") + (root.deviceReady ? (root.currentRateName + " / " + root.currentDebounceName) : "—")
                            color: HusTheme.Primary.colorTextSecondary
                        }
                    }
                    HusText {
                        Layout.leftMargin: 15
                        Layout.rightMargin: 15
                        Layout.bottomMargin: 14
                        Layout.fillWidth: true
                        text: qsTr("修改轮询率会让键盘重新枚举 USB（设备短暂断开），程序会自动重连并校验，请耐心等待 1-3 秒。")
                        color: HusTheme.Primary.colorTextTertiary
                        wrapMode: Text.WordWrap
                    }
                }
            }

            HusCard {
                Layout.fillWidth: true
                title: qsTr("说明")
                bodyDelegate: ColumnLayout {
                    spacing: 8
                    HusText {
                        Layout.leftMargin: 15
                        Layout.rightMargin: 15
                        Layout.topMargin: 12
                        Layout.bottomMargin: 14
                        Layout.fillWidth: true
                        text: qsTr("轮询率越高键盘上报越快（8K 需要较高性能的 USB 控制器）；防抖等级越低触发越灵敏，遇到双击或断触问题可以升高一档。")
                        color: HusTheme.Primary.colorTextSecondary
                        wrapMode: Text.WordWrap
                    }
                }
            }
        }
    }

    onVisibleChanged: if (visible && pageFlick) pageFlick.contentY = 0
}
