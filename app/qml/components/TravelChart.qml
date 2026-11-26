import QtQuick
import HuskarUI.Basic

Canvas {
    id: root
    property var samples: []
    property real maxMm: 4.0
    property real actuationMm: -1
    property real releaseMm: -1
    property bool rtOn: false
    property real rtPressMm: 0
    property real rtReleaseMm: 0
    property real topDeadzoneMm: 0
    property real bottomDeadzoneMm: 0
    readonly property bool darkMode: HusTheme.isDark
    property color topDeadzoneColor: darkMode ? "#722ed1" : "#6d28d9"
    property color bottomDeadzoneColor: darkMode ? "#2dd4bf" : "#0f766e"
    property color rtPressColor: darkMode ? "#2dd4bf" : "#0f766e"
    property color rtReleaseColor: darkMode ? "#f59e0b" : "#b45309"
    property int capacity: 120
    property color lineColor: HusTheme.Primary.colorPrimary
    property color gridColor: HusTheme.Primary.colorBorderSecondary
    property color textColor: HusTheme.Primary.colorTextTertiary
    property color triggerColor: darkMode ? "#4ba3ff" : "#1d4ed8"
    property color releaseColor: darkMode ? "#e06c75" : "#b91c1c"
    implicitHeight: 150

    onSamplesChanged: requestPaint()
    onWidthChanged: requestPaint()
    onHeightChanged: requestPaint()
    onMaxMmChanged: requestPaint()
    onActuationMmChanged: requestPaint()
    onReleaseMmChanged: requestPaint()
    onRtOnChanged: requestPaint()
    onRtPressMmChanged: requestPaint()
    onRtReleaseMmChanged: requestPaint()
    onTopDeadzoneMmChanged: requestPaint()
    onBottomDeadzoneMmChanged: requestPaint()
    onTopDeadzoneColorChanged: requestPaint()
    onBottomDeadzoneColorChanged: requestPaint()
    onRtPressColorChanged: requestPaint()
    onRtReleaseColorChanged: requestPaint()
    onTriggerColorChanged: requestPaint()
    onReleaseColorChanged: requestPaint()
    onLineColorChanged: requestPaint()
    onGridColorChanged: requestPaint()
    onTextColorChanged: requestPaint()

    onPaint: {
        var ctx = getContext("2d");
        ctx.clearRect(0, 0, width, height);
        var padL = 28, padR = 8, padT = 8, padB = 16;
        var cw = Math.max(1, width - padL - padR);
        var ch = Math.max(1, height - padT - padB);

        ctx.globalAlpha = 0.18;
        if (root.topDeadzoneMm > 0) {
            ctx.fillStyle = root.topDeadzoneColor;
            var topY = yFor(root.maxMm);
            var topEndY = yFor(root.maxMm - root.topDeadzoneMm);
            ctx.fillRect(padL, topY, cw, Math.max(0, topEndY - topY));
        }
        if (root.bottomDeadzoneMm > 0) {
            ctx.fillStyle = root.bottomDeadzoneColor;
            var botStartY = yFor(root.bottomDeadzoneMm);
            var botEndY = yFor(0);
            ctx.fillRect(padL, botStartY, cw, Math.max(0, botEndY - botStartY));
        }
        ctx.globalAlpha = 1.0;

        function yFor(mm) {
            var v = Math.max(0, Math.min(root.maxMm, mm));
            return padT + ch * (1 - v / root.maxMm);
        }
        function xFor(i) {
            var off = root.capacity - root.samples.length;
            return padL + ((off + i) / (root.capacity - 1)) * cw;
        }

        ctx.font = "9px sans-serif";
        ctx.textAlign = "right";
        ctx.textBaseline = "middle";
        for (var mm = 0; mm <= root.maxMm + 0.001; mm += 1) {
            ctx.fillStyle = root.textColor;
            ctx.fillText(mm.toFixed(0), padL - 5, yFor(mm));
        }

        ctx.lineWidth = 1.5;
        ctx.setLineDash([4, 4]);
        if (root.actuationMm > 0) {
            ctx.strokeStyle = root.triggerColor;
            ctx.beginPath(); ctx.moveTo(padL, yFor(root.actuationMm)); ctx.lineTo(width - padR, yFor(root.actuationMm)); ctx.stroke();
        }
        if (root.releaseMm > 0 && Math.abs(root.releaseMm - root.actuationMm) > 0.001) {
            ctx.strokeStyle = root.releaseColor;
            ctx.beginPath(); ctx.moveTo(padL, yFor(root.releaseMm)); ctx.lineTo(width - padR, yFor(root.releaseMm)); ctx.stroke();
        }
        if (root.rtOn && root.rtPressMm > 0) {
            ctx.strokeStyle = root.rtPressColor;
            ctx.beginPath(); ctx.moveTo(padL, yFor(root.rtPressMm)); ctx.lineTo(width - padR, yFor(root.rtPressMm)); ctx.stroke();
        }
        if (root.rtOn && root.rtReleaseMm > 0) {
            ctx.strokeStyle = root.rtReleaseColor;
            ctx.beginPath(); ctx.moveTo(padL, yFor(root.rtReleaseMm)); ctx.lineTo(width - padR, yFor(root.rtReleaseMm)); ctx.stroke();
        }
        ctx.setLineDash([]);

        if (root.samples.length > 1) {
            ctx.lineWidth = 2;
            ctx.globalAlpha = 0.14;
            ctx.fillStyle = root.lineColor;
            ctx.beginPath();
            for (var f = 0; f < root.samples.length; f++) {
                var fx = xFor(f);
                var fy = yFor(root.samples[f]);
                if (f === 0) ctx.moveTo(fx, fy);
                else ctx.lineTo(fx, fy);
            }
            ctx.lineTo(xFor(root.samples.length - 1), padT + ch);
            ctx.lineTo(xFor(0), padT + ch);
            ctx.closePath();
            ctx.fill();
            ctx.globalAlpha = 1.0;

            ctx.strokeStyle = root.lineColor;
            ctx.lineWidth = 2;
            ctx.lineJoin = "round";
            ctx.lineCap = "round";
            ctx.beginPath();
            for (var i = 0; i < root.samples.length; i++) {
                var x = xFor(i);
                var yy = yFor(root.samples[i]);
                if (i === 0) ctx.moveTo(x, yy);
                else ctx.lineTo(x, yy);
            }
            ctx.stroke();
        }
    }
}
