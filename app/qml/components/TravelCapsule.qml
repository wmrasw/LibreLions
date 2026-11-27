import QtQuick
import HuskarUI.Basic

Item {
    id: root
    property real totalMm: 4.0
    property string shaftName: ""
    property real actuationMm: 1.2
    property real releaseMm: 1.1
    property real depthMm: -1
    property bool rtOn: false
    property bool continuous: false
    property real rtPress: 0
    property real rtRelease: 0
    property real topDeadzoneMm: 0
    property real bottomDeadzoneMm: 0
    readonly property bool darkMode: HusTheme.isDark
    property color topDeadzoneColor: darkMode ? "#722ed1" : "#6d28d9"
    property color bottomDeadzoneColor: darkMode ? "#2dd4bf" : "#0f766e"
    property color triggerColor: darkMode ? "#4ba3ff" : "#1d4ed8"
    property color releaseColor: darkMode ? "#e06c75" : "#b91c1c"
    property color rtPressColor: darkMode ? "#2dd4bf" : "#0f766e"
    property color rtReleaseColor: darkMode ? "#f59e0b" : "#b45309"
    property color fillColor: HusTheme.Primary.colorPrimary
    property color trackColor: HusTheme.Primary.colorFillQuaternary
    property color borderColor: HusTheme.Primary.colorBorderSecondary
    implicitWidth: 300
    implicitHeight: 150

    Row {
        anchors.fill: parent
        spacing: 14

        Canvas {
            id: gauge
            width: 46
            height: parent.height

            onPaint: {
                var ctx = getContext("2d");
                ctx.clearRect(0, 0, width, height);

                var x = 11, w = 24, y = 8, h = height - 16, r = w / 2;
                function capsulePath() {
                    ctx.beginPath();
                    ctx.moveTo(x + r, y);
                    ctx.lineTo(x + w - r, y);
                    ctx.quadraticCurveTo(x + w, y, x + w, y + r);
                    ctx.lineTo(x + w, y + h - r);
                    ctx.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
                    ctx.lineTo(x + r, y + h);
                    ctx.quadraticCurveTo(x, y + h, x, y + h - r);
                    ctx.lineTo(x, y + r);
                    ctx.quadraticCurveTo(x, y, x + r, y);
                    ctx.closePath();
                }

                ctx.save();
                capsulePath();
                ctx.clip();

                ctx.fillStyle = root.trackColor;
                ctx.fillRect(x, y, w, h);

                if (root.topDeadzoneMm > 0) {
                    var th = h * Math.min(1, root.topDeadzoneMm / Math.max(0.01, root.totalMm));
                    ctx.globalAlpha = 0.22;
                    ctx.fillStyle = root.topDeadzoneColor;
                    ctx.fillRect(x, y, w, th);
                    ctx.globalAlpha = 1.0;
                }
                if (root.bottomDeadzoneMm > 0) {
                    var bh = h * Math.min(1, root.bottomDeadzoneMm / Math.max(0.01, root.totalMm));
                    ctx.globalAlpha = 0.22;
                    ctx.fillStyle = root.bottomDeadzoneColor;
                    ctx.fillRect(x, y + h - bh, w, bh);
                    ctx.globalAlpha = 1.0;
                }

                if (root.depthMm > 0.005) {
                    var dh = h * Math.min(1, root.depthMm / Math.max(0.01, root.totalMm));
                    ctx.globalAlpha = 0.85;
                    ctx.fillStyle = root.fillColor;
                    ctx.fillRect(x, y + h - dh, w, dh);
                    ctx.globalAlpha = 1.0;
                }

                function lineAt(mm, color) {
                    if (mm <= 0)
                        return;
                    var py = y + h * (1 - Math.min(1, mm / Math.max(0.01, root.totalMm)));
                    ctx.strokeStyle = color;
                    ctx.lineWidth = 1.5;
                    ctx.beginPath();
                    ctx.moveTo(x, py);
                    ctx.lineTo(x + w, py);
                    ctx.stroke();
                }

                lineAt(root.actuationMm, root.triggerColor);
                if (Math.abs(root.releaseMm - root.actuationMm) > 0.001)
                    lineAt(root.releaseMm, root.releaseColor);
                if (root.rtOn) {
                    lineAt(root.rtPress, root.rtPressColor);
                    lineAt(root.rtRelease, root.rtReleaseColor);
                }

                ctx.restore();

                ctx.strokeStyle = root.borderColor;
                ctx.lineWidth = 1;
                capsulePath();
                ctx.stroke();
            }

            onWidthChanged: requestPaint()
            onHeightChanged: requestPaint()
            Connections {
                target: root
                function onTotalMmChanged() { gauge.requestPaint(); }
                function onDepthMmChanged() { gauge.requestPaint(); }
                function onActuationMmChanged() { gauge.requestPaint(); }
                function onReleaseMmChanged() { gauge.requestPaint(); }
                function onRtOnChanged() { gauge.requestPaint(); }
                function onRtPressChanged() { gauge.requestPaint(); }
                function onRtReleaseChanged() { gauge.requestPaint(); }
                function onTopDeadzoneMmChanged() { gauge.requestPaint(); }
                function onBottomDeadzoneMmChanged() { gauge.requestPaint(); }
                function onTopDeadzoneColorChanged() { gauge.requestPaint(); }
                function onBottomDeadzoneColorChanged() { gauge.requestPaint(); }
                function onTriggerColorChanged() { gauge.requestPaint(); }
                function onReleaseColorChanged() { gauge.requestPaint(); }
                function onRtPressColorChanged() { gauge.requestPaint(); }
                function onRtReleaseColorChanged() { gauge.requestPaint(); }
                function onFillColorChanged() { gauge.requestPaint(); }
                function onTrackColorChanged() { gauge.requestPaint(); }
                function onBorderColorChanged() { gauge.requestPaint(); }
            }
        }

        Column {
            width: parent.width - 60
            spacing: 7

            HusText {
                text: qsTr("按下深度 ") + (root.depthMm >= 0 ? root.depthMm.toFixed(3) : "0.000") + " mm"
                color: HusTheme.Primary.colorTextPrimary
                font.bold: true
                font.pixelSize: 14
            }
            HusText {
                text: qsTr("轴体总行程 ") + root.totalMm.toFixed(2) + " mm" + (root.shaftName ? "（" + root.shaftName + "）" : "")
                color: HusTheme.Primary.colorTextSecondary
                font.pixelSize: 12
            }
            Row {
                spacing: 8
                Rectangle { width: 8; height: 8; radius: 2; color: root.triggerColor; anchors.verticalCenter: parent.verticalCenter }
                HusText { text: qsTr("触发 ") + root.actuationMm.toFixed(3) + " mm"; color: HusTheme.Primary.colorTextSecondary; font.pixelSize: 12 }
            }
            Row {
                spacing: 8
                Rectangle { width: 8; height: 8; radius: 2; color: root.releaseColor; anchors.verticalCenter: parent.verticalCenter }
                HusText { text: qsTr("释放 ") + root.releaseMm.toFixed(3) + " mm"; color: HusTheme.Primary.colorTextSecondary; font.pixelSize: 12 }
            }
            Row {
                visible: root.rtOn
                spacing: 8
                Rectangle { width: 8; height: 8; radius: 2; color: root.rtPressColor; anchors.verticalCenter: parent.verticalCenter }
                HusText { text: qsTr("按下 RT ") + root.rtPress.toFixed(2) + " mm"; color: HusTheme.Primary.colorTextSecondary; font.pixelSize: 12 }
            }
            Row {
                visible: root.rtOn
                spacing: 8
                Rectangle { width: 8; height: 8; radius: 2; color: root.rtReleaseColor; anchors.verticalCenter: parent.verticalCenter }
                HusText { text: qsTr("抬起 RT ") + root.rtRelease.toFixed(2) + " mm"; color: HusTheme.Primary.colorTextSecondary; font.pixelSize: 12 }
            }
        }
    }
}
