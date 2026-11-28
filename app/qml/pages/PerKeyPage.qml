import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic
import HuskarUI.Basic
import "../components"

Item {
    id: root
    property var dev: ({})
    // 键盘图尺寸优先取设备能力；旧后端 / 未连接设备时回退 NANO68 的 16×5。
    readonly property int boardWidth: {
        var value = root.dev ? root.dev.boardW : undefined;
        return (typeof value === "number" && value > 0) ? Math.floor(value) : 16;
    }
    readonly property int boardHeight: {
        var value = root.dev ? root.dev.boardH : undefined;
        return (typeof value === "number" && value > 0) ? Math.floor(value) : 5;
    }

    property int selectedIdx: -1
    property var selectedIndices: []
    property var selectedItem: null
    property int colorR: 114
    property int colorG: 46
    property int colorB: 209
    property bool autoCustomMode: true

    function findLayoutEntry(idx) {
        if (!dev || !dev.ok || !dev.layout) return null;
        for (var i = 0; i < dev.layout.length; i++)
            if (dev.layout[i].idx === idx) return dev.layout[i];
        return null;
    }

    function loadColorFromKey() {
        if (!dev || !dev.ok || selectedIdx < 0 || !dev.perkey) return;
        var c = dev.perkey[selectedIdx];
        if (c && c.length >= 3) {
            colorR = c[0];
            colorG = c[1];
            colorB = c[2];
        }
    }

    function selectionCount() {
        return selectedIndices ? selectedIndices.length : 0;
    }

    function clearSelection() {
        selectedIdx = -1;
        selectedIndices = [];
        selectedItem = null;
    }

    function toggleKey(idx) {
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
        selectedItem = selectedIdx >= 0 ? findLayoutEntry(selectedIdx) : null;
        if (selectedIdx >= 0) loadColorFromKey();
    }

    function selectAllKeys() {
        var arr = [];
        if (dev && dev.ok && dev.layout) {
            for (var i = 0; i < dev.layout.length; i++)
                arr.push(dev.layout[i].idx);
        }
        selectedIndices = arr;
        selectedIdx = arr.length ? arr[arr.length - 1] : -1;
        selectedItem = selectedIdx >= 0 ? findLayoutEntry(selectedIdx) : null;
        if (selectedIdx >= 0) loadColorFromKey();
    }

    function invertKeySelection() {
        var arr = [];
        if (dev && dev.ok && dev.layout) {
            for (var i = 0; i < dev.layout.length; i++) {
                var idx = dev.layout[i].idx;
                if (selectedIndices.indexOf(idx) < 0)
                    arr.push(idx);
            }
        }
        selectedIndices = arr;
        selectedIdx = arr.length ? arr[arr.length - 1] : -1;
        selectedItem = selectedIdx >= 0 ? findLayoutEntry(selectedIdx) : null;
        if (selectedIdx >= 0) loadColorFromKey();
    }

    function syncModeAfterWrite() {
        if (!root.autoCustomMode) return;
        if (root.dev.ok && root.dev.mode !== 0)
            backend.setCustomLightMode();
    }

    function applyKey() {
        if (selectedIndices.length === 0) return;
        backend.setPerkeyMany(selectedIndices, colorR, colorG, colorB);
        syncModeAfterWrite();
    }

    property string bulkMode: ""

    function beginBulk(mode) {
        bulkMode = mode;
        bulkConfirm.open();
    }

    function fillAll() {
        backend.fillPerkey(colorR, colorG, colorB);
        syncModeAfterWrite();
    }

    function clearAll() {
        backend.fillPerkey(0, 0, 0);
        syncModeAfterWrite();
    }

    function doBulk() {
        if (bulkMode === "fill") fillAll();
        else if (bulkMode === "clear") clearAll();
        bulkMode = "";
    }

    onDevChanged: {
        if (selectedIdx >= 0) {
            selectedItem = findLayoutEntry(selectedIdx);
            loadColorFromKey();
        }
    }

    onVisibleChanged: {
        if (!visible)
            clearSelection();
    }

    readonly property bool customMode: dev.ok && dev.mode === 0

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
                        text: qsTr("自定义键灯")
                        font.bold: true
                        color: HusTheme.Primary.colorTextPrimary
                    }
                    Item { Layout.fillWidth: true }
                    HusText {
                        text: root.dev.ok ? (qsTr("当前灯效模式：") + root.dev.modeName) : ""
                        color: root.customMode
                               ? HusTheme.Primary.colorSuccess
                               : (HusTheme.isDark ? HusTheme.Primary.colorWarning : HusTheme.Primary.colorWarningText)
                        font.pixelSize: 12
                    }
                }

                HusText {
                    Layout.fillWidth: true
                    text: qsTr("点击键盘图选择按键（可多选）→ 右侧取色后应用。固件写入逐键颜色后会立即按自定义灯色显示，但模式字段可能仍是旧值；开启下面的开关会在写入后同步切换模式。")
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
                        onClicked: root.clearSelection()
                    }
                }

                KeyboardView {
                    objectName: "kbView"
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    layout: root.dev.ok ? root.dev.layout : []
                    boardW: root.boardWidth
                    boardH: root.boardHeight
                    currentLayer: 0
                    selectedIdx: root.selectedIdx
                    partnerIdx: -1
                    perkey: root.dev.ok ? root.dev.perkey : []
                    multiSelect: true
                    selectedIndices: root.selectedIndices
                    onKeyClicked: (idx) => root.toggleKey(idx)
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
                    text: qsTr("自定义键灯设置")
                    font.bold: true
                    color: HusTheme.Primary.colorTextPrimary
                }

                HusText {
                    Layout.fillWidth: true
                    text: root.selectedItem === null
                          ? qsTr("未选择按键（点击左侧键盘图选择）")
                          : ((root.selectionCount() > 1 ? (qsTr("已选 ") + root.selectionCount() + qsTr(" 键 · 主键：")) : qsTr("物理键："))
                             + root.selectedItem.display + qsTr(" · 矩阵 #") + root.selectedIdx)
                    color: HusTheme.Primary.colorTextSecondary
                    wrapMode: Text.WordWrap
                }

                LColorPicker {
                    Layout.fillWidth: true
                    value: Qt.rgba(root.colorR / 255, root.colorG / 255, root.colorB / 255, 1)
                    alphaEnabled: false
                    onChanged: (color) => {
                        root.colorR = Math.round(color.r * 255);
                        root.colorG = Math.round(color.g * 255);
                        root.colorB = Math.round(color.b * 255);
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8
                    HusButton {
                        focusPolicy: Qt.NoFocus
                        text: root.selectionCount() > 1 ? (qsTr("应用到 ") + root.selectionCount() + qsTr(" 键")) : qsTr("应用该键")
                        type: HusButton.Type_Primary
                        enabled: root.selectionCount() > 0
                        onClicked: root.applyKey()
                    }
                    HusButton {
                        focusPolicy: Qt.NoFocus
                        text: qsTr("全部填充")
                        onClicked: root.beginBulk("fill")
                    }
                    HusButton {
                        focusPolicy: Qt.NoFocus
                        text: qsTr("全部关闭")
                        onClicked: root.beginBulk("clear")
                    }
                    Item { Layout.fillWidth: true }
                }

                
                HusText {
                    Layout.fillWidth: true
                    text: root.dev.ok ? (qsTr("当前灯效模式：") + root.dev.modeName) : qsTr("灯效模式：—")
                    color: root.customMode
                           ? HusTheme.Primary.colorTextSecondary
                           : (HusTheme.isDark ? HusTheme.Primary.colorWarning : HusTheme.Primary.colorWarningText)
                    wrapMode: Text.WordWrap
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8
                    HusText {
                        Layout.fillWidth: true
                        text: qsTr("写入后切换到「自定义」模式")
                        color: HusTheme.Primary.colorTextSecondary
                        font.pixelSize: 11
                    }
                    HusSwitch {
                        focusPolicy: Qt.NoFocus
                        checked: root.autoCustomMode
                        onCheckedChanged: if (checked !== root.autoCustomMode) root.autoCustomMode = checked
                    }
                }

                HusButton {
                    focusPolicy: Qt.NoFocus
                    Layout.fillWidth: true
                    text: qsTr("切换到「自定义」模式")
                    visible: root.dev.ok && root.dev.mode !== 0
                    onClicked: backend.setCustomLightMode()
                }

                HusText {
                    Layout.fillWidth: true
                    text: qsTr("逐键颜色保存在单独的数据块（384 字节）；写入后固件会立即显示自定义灯色，模式字段同步由上面的开关控制。")
                    color: HusTheme.Primary.colorTextTertiary
                    font.pixelSize: 11
                    wrapMode: Text.WordWrap
                }

                Item { Layout.fillHeight: true }
            }
        }
    }


    LModal {
        id: bulkConfirm
        modal: true
        tone: "warning"
        title: root.bulkMode === "clear" ? qsTr("关闭全部键灯") : qsTr("填充全部键灯")
        description: root.bulkMode === "clear"
                     ? qsTr("将把全部物理按键的逐键灯色写为关闭，继续？")
                     : qsTr("将把当前颜色写入全部物理按键，继续？")
        confirmText: qsTr("写入全部")
        cancelText: qsTr("取消")
        onConfirm: {
            bulkConfirm.closeForWork();
            Qt.callLater(function() { root.doBulk(); });
        }
        onCancel: close()
    }
}
