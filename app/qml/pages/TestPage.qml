import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic
import HuskarUI.Basic
import "../components"

Item {
    id: root
    objectName: "testPage"
    signal closeRequested()

    property var dev: ({})
    property bool monitorOn: false
    property var depths: []
    property var perkey: []
    property var pressedFlags: []
    property int pressedCount: 0
    property real maxDepth: 0
    property string lastKeyName: "—"

    readonly property bool devOk: !!(root.dev && root.dev.ok === true)
    readonly property int keyCount: 128
    readonly property real heatMaxMm: 4.0
    readonly property real pressThresholdMm: 0.05

    Component.onCompleted: root.resetStats()

    function emptyNumbers() {
        var a = [];
        for (var i = 0; i < root.keyCount; i++)
            a.push(0);
        return a;
    }

    function emptyHeat() {
        var a = [];
        for (var i = 0; i < root.keyCount; i++)
            a.push([0, 0, 0]);
        return a;
    }

    function emptyFlags() {
        var a = [];
        for (var i = 0; i < root.keyCount; i++)
            a.push(false);
        return a;
    }

    function resetStats() {
        root.depths = root.emptyNumbers();
        root.pressedFlags = root.emptyFlags();
        root.perkey = [];
        root.pressedCount = 0;
        root.maxDepth = 0;
        root.lastKeyName = "—";
    }

    function keyName(idx) {
        if (!root.dev || !root.dev.layout)
            return "#" + idx;
        var layout = root.dev.layout;
        for (var i = 0; i < layout.length; i++) {
            var e = layout[i];
            if (e && e.idx === idx) {
                var n = e.display ? e.display
                                  : ((e.labels && e.labels.length) ? e.labels[0] : "");
                return (n && n !== "-") ? n : ("#" + idx);
            }
        }
        return "#" + idx;
    }

    function mixRgb(a, b, t) {
        return [Math.round((a.r + (b.r - a.r) * t) * 255),
                Math.round((a.g + (b.g - a.g) * t) * 255),
                Math.round((a.b + (b.b - a.b) * t) * 255)];
    }

    // 0（含小于按下阈值）深度返回纯黑（KeyboardView 视为“未设置”，回退默认键面），
    // 深度越大越偏警告色/错误色，明暗主题下都保持可辨识。
    // 与 pressedCount 使用同一阈值，热力着色/按下统计不会出现“着色但未计入”的不一致。
    function heatColor(mm) {
        if (!(mm > root.pressThresholdMm))
            return [0, 0, 0];
        var t = mm / root.heatMaxMm;
        if (t > 1)
            t = 1;
        var lo = HusTheme.Primary.colorPrimary;
        var mid = HusTheme.isDark ? HusTheme.Primary.colorWarning : HusTheme.Primary.colorWarningText;
        var hi = HusTheme.isDark ? HusTheme.Primary.colorError : HusTheme.Primary.colorErrorText;
        if (t < 0.5)
            return root.mixRgb(lo, mid, t * 2.0);
        return root.mixRgb(mid, hi, (t - 0.5) * 2.0);
    }

    function handleLive(idx, mm, cnt) {
        if (!root.monitorOn)
            return;
        if (idx < 0 || idx >= root.keyCount)
            return;
        if (!isFinite(mm))
            return;
        if (mm < 0)
            mm = 0;
        if (!root.depths || root.depths.length !== root.keyCount)
            root.depths = root.emptyNumbers();
        if (!root.pressedFlags || root.pressedFlags.length !== root.keyCount)
            root.pressedFlags = root.emptyFlags();

        var changed = Math.abs(root.depths[idx] - mm) >= 0.005;
        var was = root.pressedFlags[idx] === true;
        var now = mm > root.pressThresholdMm;

        if (changed) {
            var d = root.depths.slice();
            d[idx] = mm;
            root.depths = d;

            var h = (root.perkey && root.perkey.length === root.keyCount)
                    ? root.perkey.slice() : root.emptyHeat();
            h[idx] = root.heatColor(mm);
            root.perkey = h;

            var mx = 0;
            for (var i = 0; i < d.length; i++) {
                if (d[i] > mx)
                    mx = d[i];
            }
            root.maxDepth = mx;
        }

        if (was === now)
            return;
        var f = root.pressedFlags.slice();
        f[idx] = now;
        root.pressedFlags = f;
        if (now) {
            root.pressedCount = root.pressedCount + 1;
            root.lastKeyName = root.keyName(idx);
        } else {
            root.pressedCount = Math.max(0, root.pressedCount - 1);
        }
    }

    function handleMonitorChanged(on) {
        root.monitorOn = on;
        if (liveSwitch.checked !== on)
            liveSwitch.checked = on;
        root.resetStats();
    }

    onVisibleChanged: {
        if (!visible) {
            if (root.monitorOn)
                backend.stopCalMonitor();
            root.monitorOn = false;
            root.resetStats();
        }
    }

    Rectangle {
        anchors.fill: parent
        color: HusTheme.Primary.colorBgBase
    }

    // 覆盖层点击拦截：TestPage 是 content 之上的全屏覆盖层，若空白区域的鼠标事件
    // 不在此消费，事件会穿透到下层 DeviceLanding（例如设置齿轮），可能导致测试页
    // 与设置页同时打开（两个 z:100 覆盖层、两个 Esc Shortcut）。放在本页最底层，
    // 键盘图 / 按钮 / 开关等上层交互不受影响；滚轮一并消费，避免滚动下层内容。
    MouseArea {
        objectName: "testOverlayGuard"
        anchors.fill: parent
        acceptedButtons: Qt.AllButtons
        onWheel: (wheel) => { wheel.accepted = true; }
    }

    Shortcut {
        sequence: "Escape"
        enabled: root.visible
        onActivated: root.closeRequested()
    }

    Connections {
        target: backend
        function onCalLive(idx, mm, cnt) { root.handleLive(idx, mm, cnt); }
        function onCalMonitorChanged(on) { root.handleMonitorChanged(on); }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 26
        spacing: 16

        RowLayout {
            Layout.fillWidth: true
            Layout.leftMargin: 10
            spacing: 8

            HusText {
                objectName: "testHomeCrumb"
                text: "首页"
                font.pixelSize: HusTheme.Primary.fontPrimarySizeHeading3
                color: HusTheme.Primary.colorTextTertiary

                HoverHandler { cursorShape: Qt.PointingHandCursor }

                MouseArea {
                    anchors.fill: parent
                    cursorShape: Qt.PointingHandCursor
                    onClicked: root.closeRequested()
                }
            }

            HusText {
                text: "›"
                font.pixelSize: HusTheme.Primary.fontPrimarySizeHeading3
                color: HusTheme.Primary.colorTextTertiary
                Layout.alignment: Qt.AlignVCenter
            }

            HusText {
                text: "键盘测试"
                font.bold: true
                font.pixelSize: HusTheme.Primary.fontPrimarySizeHeading3
                color: HusTheme.Primary.colorTextPrimary
                Layout.alignment: Qt.AlignVCenter
            }

            Item { Layout.fillWidth: true }

            HusText {
                visible: root.monitorOn
                text: "● 实时上报中"
                color: HusTheme.isDark ? HusTheme.Primary.colorSuccess : HusTheme.Primary.colorSuccessText
                font.pixelSize: 12
                Layout.alignment: Qt.AlignVCenter
            }
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 16

            ColumnLayout {
                spacing: 6

                HusText {
                    text: "键盘测试"
                    font.bold: true
                    font.pixelSize: HusTheme.Primary.fontPrimarySizeHeading2
                    color: HusTheme.Primary.colorTextPrimary
                }
                HusText {
                    Layout.fillWidth: true
                    text: "按下键盘上的按键，查看实时热力图、最大行程与最近按键。"
                    font.pixelSize: 13
                    color: HusTheme.Primary.colorTextTertiary
                }
            }

            Item { Layout.fillWidth: true }
        }

        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 20

            HusRectangle {
                objectName: "testKeyboardPanel"
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.minimumWidth: 0
                color: HusTheme.Primary.colorBgContainer
                radius: HusTheme.Primary.radiusPrimaryLG
                border.width: 0

                ColumnLayout {
                    anchors.fill: parent
                    anchors.margins: 16
                    spacing: 10

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 10

                        HusText {
                            text: "键盘热力图"
                            font.bold: true
                            font.pixelSize: 15
                            color: HusTheme.Primary.colorTextPrimary
                        }

                        Item { Layout.fillWidth: true }

                        HusText {
                            text: "轻按"
                            font.pixelSize: 11
                            color: HusTheme.Primary.colorTextTertiary
                            Layout.alignment: Qt.AlignVCenter
                        }
                        Rectangle {
                            Layout.alignment: Qt.AlignVCenter
                            width: 64
                            height: 6
                            radius: 3
                            gradient: Gradient {
                                GradientStop {
                                    position: 0.0
                                    color: HusTheme.Primary.colorPrimary
                                }
                                GradientStop {
                                    position: 0.55
                                    color: HusTheme.isDark ? HusTheme.Primary.colorWarning
                                                           : HusTheme.Primary.colorWarningText
                                }
                                GradientStop {
                                    position: 1.0
                                    color: HusTheme.isDark ? HusTheme.Primary.colorError
                                                           : HusTheme.Primary.colorErrorText
                                }
                            }
                        }
                        HusText {
                            text: "重按"
                            font.pixelSize: 11
                            color: HusTheme.Primary.colorTextTertiary
                            Layout.alignment: Qt.AlignVCenter
                        }
                    }

                    HusText {
                        Layout.fillWidth: true
                        text: root.devOk
                              ? "热力颜色随按压力度变化；未按压的键帽保持默认配色。"
                              : "未检测到设备：连接 NANO68 后即可开始测试。"
                        color: root.devOk
                               ? HusTheme.Primary.colorTextTertiary
                               : (HusTheme.isDark ? HusTheme.Primary.colorWarning
                                                  : HusTheme.Primary.colorWarningText)
                        font.pixelSize: 11
                        wrapMode: Text.WordWrap
                    }

                    Item {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        Layout.minimumWidth: 0

                        KeyboardView {
                            id: kbView
                            objectName: "testKbView"
                            anchors.fill: parent
                            layout: root.devOk ? root.dev.layout : []
                            boardW: root.devOk ? root.dev.boardW : 16
                            boardH: root.devOk ? root.dev.boardH : 5
                            currentLayer: 0
                            selectedIdx: -1
                            perkey: root.perkey
                        }

                        HusText {
                            anchors.centerIn: parent
                            visible: !root.devOk
                            text: "未连接设备"
                            color: HusTheme.Primary.colorTextTertiary
                            font.pixelSize: 15
                        }
                    }
                }
            }

            HusRectangle {
                objectName: "testControlCard"
                Layout.fillHeight: true
                Layout.preferredWidth: 340
                Layout.minimumWidth: 300
                Layout.maximumWidth: 380
                color: HusTheme.Primary.colorBgContainer
                radius: HusTheme.Primary.radiusPrimaryLG
                border.width: 0

                ColumnLayout {
                    anchors.fill: parent
                    anchors.margins: 18
                    spacing: 12

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 8

                        HusText {
                            text: "实时上报"
                            font.bold: true
                            font.pixelSize: 16
                            color: HusTheme.Primary.colorTextPrimary
                        }

                        Item { Layout.fillWidth: true }

                        HusText {
                            visible: root.monitorOn
                            text: "运行中"
                            font.pixelSize: 11
                            color: HusTheme.isDark ? HusTheme.Primary.colorSuccess
                                                   : HusTheme.Primary.colorSuccessText
                            Layout.alignment: Qt.AlignVCenter
                        }
                    }

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 12

                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 3

                            HusText {
                                Layout.fillWidth: true
                                text: "实时按键上报"
                                font.pixelSize: 13
                                color: HusTheme.Primary.colorTextPrimary
                            }
                            HusText {
                                Layout.fillWidth: true
                                text: root.devOk
                                      ? "开启后读取 0xA0 实时调试帧，用于按键测试。"
                                      : "无设备时不可用，请先连接 NANO68。"
                                font.pixelSize: 11
                                color: HusTheme.Primary.colorTextTertiary
                                wrapMode: Text.WordWrap
                            }
                        }

                        HusSwitch {
                            id: liveSwitch
                            objectName: "testLiveSwitch"
                            focusPolicy: Qt.NoFocus
                            enabled: root.devOk
                            checked: root.monitorOn
                            Layout.alignment: Qt.AlignVCenter
                            onCheckedChanged: {
                                if (checked === root.monitorOn)
                                    return;
                                if (checked) {
                                    var r = backend.startCalMonitor();
                                    root.monitorOn = !!(r && r.ok === true);
                                    if (!root.monitorOn)
                                        checked = false;
                                } else {
                                    backend.stopCalMonitor();
                                    root.monitorOn = false;
                                    root.resetStats();
                                }
                            }
                        }
                    }

                    HusRectangle {
                        Layout.fillWidth: true
                        visible: root.monitorOn
                        implicitHeight: liveTip.implicitHeight + 20
                        radius: 8
                        color: HusTheme.isDark ? "#3b2a12" : HusTheme.Primary.colorWarningBg

                        HusText {
                            id: liveTip
                            anchors.left: parent.left
                            anchors.right: parent.right
                            anchors.verticalCenter: parent.verticalCenter
                            anchors.leftMargin: 10
                            anchors.rightMargin: 10
                            text: "开启后会临时关闭背光，并可能影响按键性能；离开本页或关闭开关会自动恢复。"
                            color: HusTheme.isDark ? "#ffd8a8" : HusTheme.Primary.colorWarningText
                            font.pixelSize: 12
                            wrapMode: Text.WordWrap
                        }
                    }

                    Rectangle {
                        Layout.fillWidth: true
                        Layout.preferredHeight: 1
                        color: HusTheme.Primary.colorBorderSecondary
                    }

                    HusText {
                        text: "实时统计"
                        font.bold: true
                        font.pixelSize: 13
                        color: HusTheme.Primary.colorTextPrimary
                    }

                    HusRectangle {
                        Layout.fillWidth: true
                        implicitHeight: statsGrid.implicitHeight + 24
                        radius: 8
                        color: HusTheme.Primary.colorFillQuaternary

                        GridLayout {
                            id: statsGrid
                            anchors.fill: parent
                            anchors.margins: 12
                            columns: 2
                            columnSpacing: 12
                            rowSpacing: 10

                            HusText {
                                text: "已按下按键"
                                font.pixelSize: 12
                                color: HusTheme.Primary.colorTextSecondary
                                Layout.alignment: Qt.AlignVCenter
                            }
                            HusText {
                                objectName: "testPressedValue"
                                Layout.fillWidth: true
                                horizontalAlignment: Text.AlignRight
                                text: root.pressedCount + " 键"
                                font.bold: true
                                font.pixelSize: 15
                                color: HusTheme.Primary.colorTextPrimary
                            }

                            HusText {
                                text: "当前最大行程"
                                font.pixelSize: 12
                                color: HusTheme.Primary.colorTextSecondary
                                Layout.alignment: Qt.AlignVCenter
                            }
                            HusText {
                                objectName: "testMaxDepthValue"
                                Layout.fillWidth: true
                                horizontalAlignment: Text.AlignRight
                                text: root.maxDepth.toFixed(2) + " mm"
                                font.bold: true
                                font.pixelSize: 15
                                color: HusTheme.Primary.colorTextPrimary
                            }

                            HusText {
                                text: "最近按键"
                                font.pixelSize: 12
                                color: HusTheme.Primary.colorTextSecondary
                                Layout.alignment: Qt.AlignVCenter
                            }
                            HusText {
                                objectName: "testLastKeyValue"
                                Layout.fillWidth: true
                                horizontalAlignment: Text.AlignRight
                                text: root.lastKeyName
                                font.bold: true
                                font.pixelSize: 15
                                color: HusTheme.Primary.colorTextPrimary
                            }
                        }
                    }

                    HusText {
                        Layout.fillWidth: true
                        text: "测试只读取 0xA0 实时调试帧，不会写入任何键盘配置；关闭上报后自动恢复背光与调试模式。"
                        font.pixelSize: 11
                        color: HusTheme.Primary.colorTextTertiary
                        wrapMode: Text.WordWrap
                    }

                    Item {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                    }
                }
            }
        }
    }
}
