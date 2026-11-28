import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic
import HuskarUI.Basic
import "../components"

Item {
    id: root
    property var dev: ({})

    property int currentLayer: 0
    property int selectedIdx: -1
    property var selectedKey: null
    property string pendingToken: ""
    property var keyOptions: []
    property var visibleOptions: []
    property int tabIndex: 0

    // 层名 / 层数以设备能力为准；旧后端或未连接设备时回退 NANO68 的 4 层常量。
    readonly property var layerNames: {
        var out = [];
        var src = root.dev ? root.dev.layerNames : null;
        if (src && typeof src !== "string" && typeof src.length === "number") {
            for (var i = 0; i < src.length; i++)
                out.push(String(src[i]));
        }
        if (out.length === 0)
            out = [qsTr("普通层"), "FN1", "FN2(Mac)", "FN3"];
        return out;
    }
    readonly property int layerCount: {
        var n = 0;
        var limits = root.dev ? root.dev.limits : null;
        if (limits && typeof limits === "object" && typeof limits.layers === "number" && limits.layers > 0)
            n = Math.floor(limits.layers);
        if (n <= 0)
            n = root.layerNames.length;
        return Math.max(1, Math.min(n, root.layerNames.length));
    }
    readonly property var tabNames: [qsTr("键盘按键"), qsTr("系统"), qsTr("宏"), qsTr("灯效"), qsTr("扩展")]
    readonly property var tabGroups: [
        [qsTr("字母"), qsTr("数字"), qsTr("功能"), qsTr("功能键"), qsTr("修饰键")],
        [qsTr("系统")],
        [qsTr("宏")],
        [qsTr("灯效")],
        [qsTr("扩展")]
    ]

    function findLayoutEntry(idx) {
        if (!dev || !dev.ok || !dev.layout) return null;
        for (var i = 0; i < dev.layout.length; i++) {
            if (dev.layout[i].idx === idx) return dev.layout[i];
        }
        return null;
    }

    function rebuildVisible() {
        var out = [];
        var groups = tabGroups[tabIndex];
        for (var i = 0; i < keyOptions.length; i++) {
            if (groups.indexOf(keyOptions[i].group) >= 0)
                out.push(keyOptions[i]);
        }
        visibleOptions = out;
    }

    function selectTab(index) {
        tabIndex = index;
        pendingToken = "";
        rebuildVisible();
    }

    function selectKey(idx) {
        selectedIdx = idx;
        refreshSelected();
    }

    function clearSelection() {
        selectedIdx = -1;
        refreshSelected();
    }

    function refreshSelected() {
        pendingToken = "";
        selectedKey = selectedIdx >= 0 ? findLayoutEntry(selectedIdx) : null;
    }

    // 设备层数可能少于 NANO68 的 4 层：把当前层夹在 [0, layerCount-1]。
    function clampCurrentLayer() {
        if (root.currentLayer >= root.layerCount)
            root.currentLayer = root.layerCount - 1;
        else if (root.currentLayer < 0)
            root.currentLayer = 0;
    }

    function doApplyRemap() {
        if (selectedIdx < 0 || pendingToken === "") return;
        var allow = backend.isFactoryResetToken(pendingToken);
        backend.setKey(currentLayer, selectedIdx, pendingToken, allow);
    }

    function applyRemap() {
        if (selectedIdx < 0 || pendingToken === "") return;
        if (backend.isFactoryResetToken(pendingToken)) {
            factoryBindConfirm.open();
            return;
        }
        doApplyRemap();
    }

    onDevChanged: {
        clampCurrentLayer();
        refreshSelected();
    }
    onLayerCountChanged: clampCurrentLayer()
    onVisibleChanged: {
        if (!visible) {
            selectedIdx = -1;
            refreshSelected();
        } else if (remapKeyGrid) {
            remapKeyGrid.contentY = 0;
        }
    }
    Component.onCompleted: {
        keyOptions = backend.keyOptions();
        rebuildVisible();
        clampCurrentLayer();
        refreshSelected();
    }


    RowLayout {
        anchors.fill: parent
        anchors.margins: 20
        spacing: 6

        HusRectangle {
            Layout.fillHeight: true
            Layout.fillWidth: true
            color: "transparent"
            border.width: 0

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 14
                spacing: 10

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 10
                    HusText {
                        text: qsTr("键盘图")
                        font.bold: true
                        color: HusTheme.Primary.colorTextPrimary
                    }
                    Item { Layout.fillWidth: true }
                    Repeater {
                        model: root.layerCount
                        delegate: HusButton {
                            focusPolicy: Qt.NoFocus
                            text: root.layerNames[index]
                            type: root.currentLayer === index ? HusButton.Type_Primary : HusButton.Type_Default
                            onClicked: {
                                root.currentLayer = index;
                                root.refreshSelected();
                            }
                        }
                    }
                }

                HusText {
                    Layout.fillWidth: true
                    text: qsTr("点击键盘图选择按键 → 右侧分类里点一个键值，每次只改一个键。")
                    color: HusTheme.Primary.colorTextTertiary
                    font.pixelSize: 11
                    wrapMode: Text.WordWrap
                }

                KeyboardView {
                    objectName: "kbView"
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    layout: root.dev.ok ? root.dev.layout : []
                    boardW: root.dev.ok ? root.dev.boardW : 16
                    boardH: root.dev.ok ? root.dev.boardH : 5
                    currentLayer: root.currentLayer
                    selectedIdx: root.selectedIdx
                    onKeyClicked: (idx) => root.selectKey(idx)
                    onBackgroundClicked: root.clearSelection()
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
            Layout.preferredWidth: 380
            color: HusTheme.Primary.colorBgContainer
            radius: HusTheme.Primary.radiusPrimaryLG
            border.width: 0

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 14
                spacing: 10

                HusText {
                    text: qsTr("改键")
                    font.bold: true
                    color: HusTheme.Primary.colorTextPrimary
                }

                HusText {
                    Layout.fillWidth: true
                    text: root.selectedKey === null
                          ? qsTr("未选择按键（点击左侧键盘图选择）")
                          : (qsTr("物理键：") + root.selectedKey.display + qsTr(" · 矩阵 #") + root.selectedIdx
                             + qsTr(" · 当前层：") + root.layerNames[root.currentLayer])
                    color: HusTheme.Primary.colorTextSecondary
                    wrapMode: Text.WordWrap
                }

                HusText {
                    Layout.fillWidth: true
                    text: root.selectedKey !== null
                          ? (qsTr("当前映射：") + (root.selectedKey.labels[root.currentLayer] || "-"))
                          : qsTr("当前映射：—")
                    color: HusTheme.Primary.colorTextTertiary
                    font.pixelSize: 12
                }

                
                Flow {
                    Layout.fillWidth: true
                    spacing: 6
                    Repeater {
                        model: root.tabNames
                        delegate: HusButton {
                            text: root.tabNames[index]
                            focusPolicy: Qt.NoFocus
                            type: root.tabIndex === index ? HusButton.Type_Primary : HusButton.Type_Default
                            onClicked: root.selectTab(index)
                        }
                    }
                }

                Flickable {
                    id: remapKeyGrid
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true
                    contentWidth: width
                    contentHeight: optionGrid.implicitHeight
                    boundsBehavior: Flickable.StopAtBounds
                    ScrollBar.vertical: ScrollBar {}

                    Flow {
                        id: optionGrid
                        width: parent.width
                        spacing: 6
                        Repeater {
                            model: root.visibleOptions
                            delegate: HusButton {
                                focusPolicy: Qt.NoFocus
                                width: 64
                                height: 44
                                leftPadding: 2
                                rightPadding: 2
                                text: modelData.short || modelData.label
                                type: modelData.token === root.pendingToken
                                      ? HusButton.Type_Primary : HusButton.Type_Default
                                font.pixelSize: text.length > 4 ? 9 : 10
                                onClicked: root.pendingToken = modelData.token
                            }
                        }
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 10
                    HusButton {
                        focusPolicy: Qt.NoFocus
                        text: qsTr("应用改键")
                        type: HusButton.Type_Primary
                        enabled: root.selectedIdx >= 0 && root.pendingToken !== ""
                        onClicked: root.applyRemap()
                    }
                    HusButton {
                        focusPolicy: Qt.NoFocus
                        text: qsTr("恢复默认键值")
                        enabled: root.selectedIdx >= 0
                        onClicked: resetKeyConfirm.open()
                    }
                    Item { Layout.fillWidth: true }
                }

                HusText {
                    Layout.fillWidth: true
                    text: qsTr("改键写入当前层；高级键和宏在各自页面设置。")
                    color: HusTheme.Primary.colorTextTertiary
                    font.pixelSize: 11
                    wrapMode: Text.WordWrap
                }
            }
        }
    }

    LModal {
        id: resetKeyConfirm
        modal: true
        tone: "info"
        title: qsTr("恢复默认键值")
        description: qsTr("将把当前键恢复为出厂默认键值，确定继续？")
        confirmText: qsTr("恢复")
        cancelText: qsTr("取消")
        onConfirm: {
            // 捕获当前目标，避免关闭弹窗后再读取选择状态。
            var layer = root.currentLayer;
            var idx = root.selectedIdx;
            resetKeyConfirm.closeForWork();
            Qt.callLater(function() { backend.resetKey(layer, idx); });
        }
        onCancel: close()
    }

    LModal {
        id: factoryBindConfirm
        modal: true
        tone: "danger"
        title: qsTr("危险绑定确认")
        description: qsTr("「长按恢复出厂」会清空键盘配置，仅建议在明确需要时绑定。确定继续？")
        confirmText: qsTr("仍然绑定")
        cancelText: qsTr("取消")
        onConfirm: {
            factoryBindConfirm.closeForWork();
            Qt.callLater(function() { root.doApplyRemap(); });
        }
        onCancel: close()
    }
}
