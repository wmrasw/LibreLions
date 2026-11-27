import QtQuick
import HuskarUI.Basic

Item {
    id: root
    property var layout: []
    property int boardW: 16
    property int boardH: 5
    property int currentLayer: 0
    property int selectedIdx: -1
    property int partnerIdx: -1
    property bool multiSelect: false
    property var selectedIndices: []
    property var perkey: []
    // 可选的测试页三态可视化：testPressed[idx] === true 时键帽缩小并高亮；
    // testTested[idx] === true 表示已释放（浅主色填充）。默认空 map，
    // 不传这两个属性时现有页面的外观与交互完全不变。
    property var testPressed: ({})
    property var testTested: ({})
    property bool calActive: false
    property bool calDetail: false
    property var calDepths: []
    property var calStates: []
    property bool showValues: false
    property var keyDetails: []
    property int hoveredIdx: -1
    property real hoverX: -1
    property real hoverY: -1
    signal keyClicked(int idx)
    signal backgroundClicked()

    readonly property real unit: Math.min(width / (boardW + 0.5), height / (boardH + 0.5))
    readonly property real ox: (width - unit * boardW) / 2
    readonly property real oy: (height - unit * boardH) / 2

    function calDepth(idx) {
        if (!calDepths || idx < 0 || idx >= calDepths.length) return 0.0;
        return calDepths[idx] || 0.0;
    }

    function isMultiSelected(idx) {
        if (!selectedIndices || !selectedIndices.length) return false;
        var arr = selectedIndices;
        for (var i = 0; i < arr.length; i++)
            if (arr[i] === idx) return true;
        return false;
    }

    function calState(idx) {
        if (!calStates || idx < 0 || idx >= calStates.length) return 0;
        return calStates[idx] || 0;
    }

    function perkeyColor(idx) {
        if (!perkey || idx < 0 || idx >= perkey.length) return null;
        var c = perkey[idx];
        if (!c || c.length < 3) return null;
        return c;
    }

    function isTestPressed(idx) {
        if (!testPressed || idx < 0) return false;
        return testPressed[idx] === true;
    }

    function isTestTested(idx) {
        if (!testTested || idx < 0) return false;
        return testTested[idx] === true;
    }

    function perkeyContrast(idx) {
        var c = perkeyColor(idx);
        if (!c || c.length < 3) return null;
        // 与 face 的取色规则保持一致：全黑视为“未设置”，回退到主题底色
        if ((c[0] + c[1] + c[2]) <= 0) return null;
        var lum = (0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]) / 255.0;
        return lum > 0.62 ? "#1f1f1f" : "#f2f2f2";
    }

    function detailFor(idx) {
        if (!keyDetails) return null;
        for (var i = 0; i < keyDetails.length; i++) {
            if (keyDetails[i].index === idx) return keyDetails[i];
        }
        return null;
    }

    function layoutEntry(idx) {
        for (var i = 0; i < layout.length; i++) {
            if (layout[i].idx === idx) return layout[i];
        }
        return null;
    }

    function hitKey(px, py) {
        for (var i = 0; i < layout.length; i++) {
            var k = layout[i];
            var kx = ox + k.x * unit;
            var ky = oy + k.y * unit;
            if (px >= kx && px <= kx + k.w * unit && py >= ky && py <= ky + unit)
                return true;
        }
        return false;
    }

    Rectangle {
        id: keyFrame
        x: root.ox - root.unit * 0.22
        y: root.oy - root.unit * 0.22
        width: root.unit * (root.boardW + 0.44)
        height: root.unit * (root.boardH + 0.44)
        radius: root.unit * 0.28
        color: HusTheme.Primary.colorBgLayout
        border.color: HusTheme.Primary.colorBorder
        border.width: 2
    }

    TapHandler {
        id: bgTap
        onTapped: (eventPoint) => {
            if (!root.hitKey(eventPoint.position.x, eventPoint.position.y))
                root.backgroundClicked();
        }
    }

    Repeater {
        model: root.layout

        delegate: Item {
            id: keyItem
            x: root.ox + modelData.x * root.unit
            y: root.oy + modelData.y * root.unit
            width: modelData.w * root.unit - root.unit * 0.05
            height: root.unit - root.unit * 0.05
            transformOrigin: Item.Center
            scale: root.isTestPressed(modelData.idx) ? 0.93 : 1.0
            Behavior on scale {
                NumberAnimation {
                    duration: HusTheme.animationEnabled ? 70 : 0
                    easing.type: Easing.OutCubic
                }
            }

            Rectangle {
                id: face
                anchors.fill: parent
                radius: Math.min(width, height) * 0.13
                color: {
                    if (root.calActive) {
                        var st = root.calState(modelData.idx);
                        if (!root.calDetail || st === 0)
                            return HusTheme.isDark ? "#3a3a3a" : HusTheme.Primary.colorFillTertiary;
                        if (HusTheme.isDark) {
                            switch (st) {
                            case 1: return "#b8860b";
                            case 2: return "#2f7d5a";
                            case 3: return "#b3261e";
                            default: return "#3a3a3a";
                            }
                        }
                        switch (st) {
                        case 1: return "#f5d06f";
                        case 2: return "#8fd3a7";
                        case 3: return "#e9a29a";
                        default: return HusTheme.Primary.colorFillTertiary;
                        }
                    }
                    var c = root.perkeyColor(modelData.idx);
                    if (c && (c[0] + c[1] + c[2]) > 0)
                        return Qt.rgba(c[0] / 255, c[1] / 255, c[2] / 255, 1);
                    return HusTheme.Primary.colorBgContainer;
                }
                border.width: (modelData.idx === root.selectedIdx || modelData.idx === root.partnerIdx
                               || (root.multiSelect && root.isMultiSelected(modelData.idx))
                               || root.isTestPressed(modelData.idx)) ? 2 : 1
                border.color: (modelData.idx === root.selectedIdx
                               || (root.multiSelect && root.isMultiSelected(modelData.idx))
                               || root.isTestPressed(modelData.idx))
                              ? HusTheme.Primary.colorPrimary
                              : (modelData.idx === root.partnerIdx
                                 ? (HusTheme.isDark ? HusTheme.Primary.colorWarning
                                                    : HusTheme.Primary.colorWarningText)
                                 : HusTheme.Primary.colorBorderSecondary)

                // hover / selected fill is an overlay so the fade animates opacity,
                // not RGBA (animating alpha caused a bright flash at the start)
                Rectangle {
                    anchors.fill: parent
                    anchors.margins: 1
                    radius: Math.max(0, face.radius - 1)
                    color: HusTheme.Primary.colorFillSecondary
                    opacity: (!root.calActive && (keyHover.hovered || modelData.idx === root.selectedIdx
                                                  || (root.multiSelect && root.isMultiSelected(modelData.idx)))) ? 1 : 0
                    Behavior on opacity { NumberAnimation { duration: HusTheme.Primary.durationFast } }
                }

                // 测试页三态填充：按下为主色浅填充，已释放为更浅的主色；
                // 未传 testPressed/testTested 时 opacity 恒为 0，不影响其他页面。
                Rectangle {
                    anchors.fill: parent
                    anchors.margins: 1
                    radius: Math.max(0, face.radius - 1)
                    color: HusTheme.Primary.colorPrimary
                    opacity: root.isTestPressed(modelData.idx) ? 0.22
                             : (root.isTestTested(modelData.idx) ? 0.10 : 0)
                    Behavior on opacity {
                        NumberAnimation { duration: HusTheme.animationEnabled ? 70 : 0 }
                    }
                }

                Rectangle {
                    visible: root.calActive && root.calDepth(modelData.idx) > 0.02
                    anchors.left: parent.left
                    anchors.bottom: parent.bottom
                    anchors.margins: 2
                    height: Math.max(2, parent.height * 0.10)
                    width: Math.max(2, (parent.width - 4) * Math.min(1.0, root.calDepth(modelData.idx) / 4.0))
                    radius: 1
                    color: HusTheme.isDark ? "#ffffff" : HusTheme.Primary.colorPrimary
                }
            }

            Rectangle {
                visible: root.multiSelect && !root.calActive && root.isMultiSelected(modelData.idx)
                width: Math.max(10, root.unit * 0.22)
                height: width
                radius: width / 2
                anchors.right: parent.right
                anchors.top: parent.top
                anchors.margins: Math.max(2, root.unit * 0.05)
                color: HusTheme.Primary.colorPrimary
                border.color: "#ffffff"
                border.width: 1
                HusText {
                    text: "✓"
                    anchors.centerIn: parent
                    color: "#ffffff"
                    font.pixelSize: Math.max(7, parent.width * 0.65)
                    font.bold: true
                }
            }

            HusText {
                visible: root.showValues && !root.calActive && modelData.idx >= 0 && root.detailFor(modelData.idx) !== null
                anchors.left: parent.left
                anchors.top: parent.top
                anchors.margins: 3
                text: {
                    var d = root.detailFor(modelData.idx);
                    return d ? Number(d.act).toFixed(2) : "";
                }
                color: HusTheme.isDark ? "#4ba3ff" : "#1d4ed8"
                font.pixelSize: Math.max(5, root.unit * 0.13)
                font.bold: true
            }
            HusText {
                visible: root.showValues && !root.calActive && modelData.idx >= 0 && root.detailFor(modelData.idx) !== null
                         && (Number(root.detailFor(modelData.idx).trigger_type || 0) !== 0)
                anchors.right: parent.right
                anchors.top: parent.top
                anchors.topMargin: 3
                anchors.rightMargin: (root.multiSelect && root.isMultiSelected(modelData.idx))
                                     ? Math.max(3, root.unit * 0.26) : 3
                text: "RT"
                color: HusTheme.isDark ? "#2dd4bf" : "#0f766e"
                font.pixelSize: Math.max(5, root.unit * 0.12)
                font.bold: true
            }

            HusText {
                visible: root.showValues && !root.calActive && modelData.idx >= 0
                         && root.detailFor(modelData.idx) !== null
                         && (Number(root.detailFor(modelData.idx).trigger_type || 0) !== 0)
                anchors.left: parent.left
                anchors.bottom: parent.bottom
                anchors.margins: 3
                text: {
                    var d = root.detailFor(modelData.idx);
                    return d ? Number(d.prt).toFixed(2) : "";
                }
                color: HusTheme.isDark ? "#2dd4bf" : "#0f766e"
                font.pixelSize: Math.max(5, root.unit * 0.13)
                font.bold: true
            }
            HusText {
                visible: root.showValues && !root.calActive && modelData.idx >= 0
                         && root.detailFor(modelData.idx) !== null
                         && (Number(root.detailFor(modelData.idx).trigger_type || 0) !== 0)
                anchors.right: parent.right
                anchors.bottom: parent.bottom
                anchors.margins: 3
                text: {
                    var d = root.detailFor(modelData.idx);
                    return d ? Number(d.rrt).toFixed(2) : "";
                }
                color: HusTheme.isDark ? "#f59e0b" : "#b45309"
                font.pixelSize: Math.max(5, root.unit * 0.13)
                font.bold: true
            }

            HusText {
                id: layerLabel
                anchors.centerIn: parent
                width: parent.width - 3
                text: modelData.idx < 0 ? "" : (modelData.labels[root.currentLayer] || "")
                horizontalAlignment: Text.AlignHCenter
                elide: Text.ElideRight
                maximumLineCount: 1
                color: {
                    if (root.calActive)
                        return HusTheme.isDark ? "#ffffff" : HusTheme.Primary.colorTextPrimary;
                    var cc = root.perkeyContrast(modelData.idx);
                    if (cc) return cc;
                    if (modelData.idx < 0)
                        return HusTheme.Primary.colorTextQuaternary;
                    return HusTheme.Primary.colorTextPrimary;
                }
                font.pixelSize: {
                    var t = text;
                    if (t.length > 8) return Math.max(5, root.unit * 0.13);
                    if (t.length > 4) return Math.max(6, root.unit * 0.17);
                    if (t.length > 2) return Math.max(6, root.unit * 0.21);
                    return Math.max(7, root.unit * 0.28);
                }
                font.bold: true
            }

            HoverHandler {
                id: keyHover
                onHoveredChanged: {
                    if (hovered) {
                        root.hoveredIdx = modelData.idx;
                    } else if (root.hoveredIdx === modelData.idx) {
                        root.hoveredIdx = -1;
                        root.hoverX = -1;
                        root.hoverY = -1;
                    }
                }
                onPointChanged: {
                    if (hovered) {
                        root.hoverX = root.ox + modelData.x * root.unit + point.position.x;
                        root.hoverY = root.oy + modelData.y * root.unit + point.position.y;
                    }
                }
            }
            TapHandler {
                onTapped: {
                    if (modelData.idx >= 0)
                        root.keyClicked(modelData.idx);
                }
            }
        }
    }

    Rectangle {
        id: hoverTip
        visible: !root.calActive && root.hoveredIdx >= 0 && root.detailFor(root.hoveredIdx) !== null
        readonly property var entry: root.layoutEntry(root.hoveredIdx)
        readonly property var detail: root.detailFor(root.hoveredIdx)
        width: 176
        height: tipColumn.implicitHeight + 12
        x: {
            if (root.hoverX >= 0)
                return Math.max(4, Math.min(root.width - width - 4, root.hoverX + 14));
            if (!entry) return 4;
            return Math.max(4, Math.min(root.width - width - 4,
                                       root.ox + (entry.x + entry.w / 2) * root.unit - width / 2));
        }
        y: {
            if (root.hoverY >= 0) {
                if (root.hoverY + height + 18 <= root.height - 4)
                    return root.hoverY + 18;
                return Math.max(4, root.hoverY - height - 10);
            }
            if (!entry) return 4;
            if (root.oy + entry.y * root.unit - height - 8 >= 4)
                return root.oy + entry.y * root.unit - height - 8;
            return root.oy + (entry.y + 1) * root.unit + 8;
        }
        radius: 6
        color: HusTheme.Primary.colorBgElevated ? HusTheme.Primary.colorBgElevated : "#252525"
        border.color: HusTheme.Primary.colorBorder
        border.width: 1
        z: 200

        Column {
            id: tipColumn
            anchors.fill: parent
            anchors.margins: 6
            spacing: 2
            HusText {
                text: hoverTip.detail ? (qsTr("触发行程：") + Number(hoverTip.detail.act).toFixed(2) + " mm") : ""
                color: HusTheme.isDark ? "#4ba3ff" : "#1d4ed8"
                font.pixelSize: 11
            }
            HusText {
                text: hoverTip.detail ? (qsTr("按下 RT：") + Number(hoverTip.detail.prt).toFixed(2) + " mm") : ""
                color: HusTheme.isDark ? "#2dd4bf" : "#0f766e"
                font.pixelSize: 11
            }
            HusText {
                text: hoverTip.detail ? (qsTr("抬起 RT：") + Number(hoverTip.detail.rrt).toFixed(2) + " mm") : ""
                color: HusTheme.isDark ? "#f59e0b" : "#b45309"
                font.pixelSize: 11
            }
            HusText {
                text: hoverTip.detail ? (qsTr("触发死区：") + Number(hoverTip.detail.pdz).toFixed(2) + " mm") : ""
                color: HusTheme.Primary.colorTextSecondary
                font.pixelSize: 11
            }
            HusText {
                text: hoverTip.detail ? (qsTr("重置死区：") + Number(hoverTip.detail.rdz).toFixed(2) + " mm") : ""
                color: HusTheme.Primary.colorTextSecondary
                font.pixelSize: 11
            }
            HusText {
                text: hoverTip.detail
                      ? ("RT：" + ((hoverTip.detail.trigger_type || 0) !== 0 ? qsTr("开启") : qsTr("关闭"))
                         + ((hoverTip.detail.trigger_type || 0) === 2 ? qsTr(" · 连续") : ""))
                      : ""
                color: HusTheme.Primary.colorTextSecondary
                font.pixelSize: 11
            }
        }
    }
}
