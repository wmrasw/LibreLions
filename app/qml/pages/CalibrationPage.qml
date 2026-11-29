import QtQuick
import QtQuick.Layouts
import HuskarUI.Basic
import "../components"

Item {
    id: root
    // Canonical-only page: every device fact (board/limits/status/layout) comes
    // from the nested CanonicalState view.  The flat dev map is no longer read.
    property var canonical: ({})
    // 只读 nested canonical 段；空视图（无设备/旧后端）返回 null，各字段再回退
    // NANO68 安全常量。
    function canonicalSection(name) {
        var value = root.canonical ? root.canonical[name] : null;
        return (value && typeof value === "object") ? value : null;
    }
    readonly property bool deviceReady: {
        var status = canonicalSection("status");
        return !!(status && status.ok === true);
    }
    readonly property int boardWidth: {
        var board = canonicalSection("board");
        var value = board ? board.boardW : undefined;
        return (typeof value === "number" && value > 0) ? Math.floor(value) : 16;
    }
    readonly property int boardHeight: {
        var board = canonicalSection("board");
        var value = board ? board.boardH : undefined;
        return (typeof value === "number" && value > 0) ? Math.floor(value) : 5;
    }
    // 键盘图布局条目只读 canonical.layout；无设备/空视图时为空布局。
    readonly property var boardLayout: {
        if (!root.deviceReady)
            return [];
        var value = root.canonical ? root.canonical.layout : null;
        return (value && typeof value.length === "number") ? value : [];
    }
    property bool monitorOn: false
    property bool calibrating: false
    property var depths: []
    property var calStates: []
    readonly property int matrixKeyCount: {
        var limits = canonicalSection("limits");
        var value = limits ? limits.matrixKeys : undefined;
        return (typeof value === "number" && value > 0) ? Math.floor(value) : 128;
    }

    Component.onCompleted: {
        var a = [];
        for (var i = 0; i < root.matrixKeyCount; i++) a.push(0);
        depths = a;
        calStates = a.slice();
    }

    function updateDepth(idx, mm, cnt) {
        if (idx < 0 || idx >= depths.length) return;
        if (Math.abs(depths[idx] - mm) < 0.01) return;
        var arr = depths.slice();
        arr[idx] = mm;
        depths = arr;
    }

    function clearDepths() {
        var a = [];
        for (var i = 0; i < root.matrixKeyCount; i++) a.push(0);
        depths = a;
        calStates = a.slice();
    }

    function resetCalStates() {
        var a = [];
        for (var i = 0; i < calStates.length; i++) a.push(0);
        calStates = a;
    }

    function setCalState(idx, state) {
        if (idx < 0 || idx >= calStates.length) return;
        if (calStates[idx] === state) return;
        var arr = calStates.slice();
        arr[idx] = state;
        calStates = arr;
    }

    Connections {
        target: backend
        function onCalLive(idx, mm, cnt) { root.updateDepth(idx, mm, cnt); }
        function onCalKeyState(idx, state) { root.setCalState(idx, state); }
        function onCalMonitorChanged(on) {
            root.monitorOn = on;
            if (!on) root.clearDepths();
        }
        function onCalCalibratingChanged(on) {
            root.calibrating = on;
            if (on) {
                root.resetCalStates();
                root.clearDepths();
            }
        }
    }

    onVisibleChanged: {
        if (!visible) {
            if (calibrating)
                backend.calSave();
            else if (monitorOn)
                backend.stopCalMonitor();
        }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 20
        spacing: 14

        HusRectangle {
            Layout.fillWidth: true
            Layout.fillHeight: true
            color: "transparent"
            border.width: 0

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 10
                spacing: 8

                HusText {
                    text: qsTr("键盘图实时显示按压行程（开关开启时生效）")
                    color: HusTheme.Primary.colorTextTertiary
                    font.pixelSize: 12
                }

                KeyboardView {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    layout: root.boardLayout
                    boardW: root.boardWidth
                    boardH: root.boardHeight
                    currentLayer: 0
                    calActive: root.monitorOn
                    calDetail: root.calibrating
                    calDepths: root.depths
                    calStates: root.calStates
                }
            }
        }

        HusRectangle {
            Layout.fillWidth: true
            implicitHeight: controlCol.implicitHeight + 32
            color: HusTheme.Primary.colorBgContainer
            radius: HusTheme.Primary.radiusPrimaryLG
            border.width: 0

            ColumnLayout {
                id: controlCol
                anchors.fill: parent
                anchors.margins: 16
                spacing: 12

                HusText {
                    text: qsTr("轴体校准")
                    font.bold: true
                    font.pixelSize: 20
                    color: HusTheme.Primary.colorTextPrimary
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 12
                    HusText {
                        Layout.fillWidth: true
                        text: qsTr("开启开关后将会实时上报行程数据，可能会导致设备性能下降，请校准完毕后关闭开关")
                        color: HusTheme.Primary.colorTextTertiary
                        wrapMode: Text.WordWrap
                    }
                    HusSwitch {
                        focusPolicy: Qt.NoFocus
                        id: monitorSwitch
                        checked: root.monitorOn
                        enabled: !root.calibrating
                        onCheckedChanged: {
                            if (checked === root.monitorOn) return;
                            if (checked) {
                                var r = backend.startCalMonitor();
                                root.monitorOn = !!(r && r.ok === true);
                                if (!root.monitorOn) checked = false;
                            } else {
                                backend.stopCalMonitor();
                                root.monitorOn = false;
                            }
                        }
                    }
                }

                HusButton {
                    Layout.fillWidth: true
                    visible: root.monitorOn && !root.calibrating
                    focusPolicy: Qt.NoFocus
                    text: qsTr("开始校准")
                    type: HusButton.Type_Primary
                    onClicked: backend.calBegin()
                }

                HusButton {
                    Layout.fillWidth: true
                    visible: root.calibrating
                    focusPolicy: Qt.NoFocus
                    text: qsTr("保存校准")
                    type: HusButton.Type_Primary
                    onClicked: backend.calSave()
                }

                HusRectangle {
                    Layout.fillWidth: true
                    visible: root.calibrating
                    implicitHeight: tipCol.height + 24
                    color: HusTheme.isDark ? "#3b2a12" : HusTheme.Primary.colorWarningBg
                    radius: 8

                    ColumnLayout {
                        id: tipCol
                        anchors.left: parent.left
                        anchors.right: parent.right
                        anchors.verticalCenter: parent.verticalCenter
                        anchors.leftMargin: 12
                        anchors.rightMargin: 12
                        spacing: 4

                        HusText {
                            Layout.fillWidth: true
                            text: qsTr("温馨提示：为了使键盘达到更好的稳定性与一致性，点击校准按键后需手动按下按键，保持每个按键稳定按压1秒钟，重复2-3次。")
                            color: HusTheme.isDark ? "#ffd8a8" : HusTheme.Primary.colorWarningText
                            wrapMode: Text.WordWrap
                            font.pixelSize: 13
                        }
                    }
                }

                HusText {
                    Layout.fillWidth: true
                    text: qsTr("校准数据固件不可读取/备份，误校准只能重新校准；校准完成后请关闭实时上报开关以恢复性能。")
                    color: HusTheme.Primary.colorTextTertiary
                    font.pixelSize: 11
                    wrapMode: Text.WordWrap
                }
            }
        }
    }
}
