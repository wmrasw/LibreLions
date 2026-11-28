import QtQuick
import QtQuick.Layouts
import HuskarUI.Basic

/*
 * DeviceCard —— 首页单台键盘卡片（可单列大卡，也可多设备紧凑卡）。
 *
 * 纯展示组件：不访问 backend，设备名/型号/固件/序列/连接状态/active 均由
 * DeviceLanding 计算后传入；点击只发 clicked()，由 DeviceLanding 执行
 * selectDevice -> enterRequested 流程。
 */
Rectangle {
    id: card

    // 设备名（主标题）
    property string displayName: ""
    // 型号（副标题，如 MADLIONS NANO68）
    property string modelText: ""
    // 固件版本（可为空）
    property string firmwareText: ""
    // 序列号（可为空）
    property string serialText: ""
    // 连接状态：false 时整卡变暗且不可点击
    property bool connected: true
    // active 高亮（仅多设备模式使用；单设备保持原有观感）
    property bool active: false
    // 是否可交互（backend.busy / 正在切换设备时为 false）
    property bool interactive: true
    // 该卡正在执行 selectDevice
    property bool switching: false
    // 紧凑卡（多设备两列布局）；false = 与旧版单设备大卡一致
    property bool compact: false
    // active 角标（单设备模式不显示，保持旧观感）
    property bool showActiveBadge: false
    // 键盘产品图 URL（backend.officialImageUrl()）
    property string imageSource: ""
    // 身份提醒（重复 HID serial 等），空串表示正常
    property string identityWarning: ""
    // 未充分验证的型号（Pro/Plus）：左上角「实验性」角标，始终显示
    property bool experimental: false

    signal clicked()
    // 断连占位卡右上角 ×；已连接设备不显示也不允许移除
    signal dismissRequested()

    readonly property bool hoverable: interactive && connected && !switching
    readonly property bool dimmed: !connected
    readonly property string statusText: connected ? qsTr("已连接") : qsTr("未连接")
    readonly property string detailText: {
        var parts = [];
        if (firmwareText !== "")
            parts.push(qsTr("固件 %1").arg(firmwareText));
        if (serialText !== "")
            parts.push(qsTr("序列 %1").arg(serialText));
        return parts.join(" · ");
    }

    radius: 16
    gradient: Gradient {
        GradientStop { position: 0.0; color: HusTheme.isDark ? "#2b2b2b" : "#ffffff" }
        GradientStop { position: 0.58; color: HusTheme.isDark ? "#1e1e1e" : "#f4f4f4" }
        GradientStop { position: 1.0; color: HusTheme.isDark ? "#151515" : "#ededed" }
    }
    border.color: card.active ? HusTheme.Primary.colorPrimary
                              : (cardMouse.pressed && card.hoverable ? HusTheme.Primary.colorPrimaryBorderActive
                                                                    : (cardHover.hovered && card.hoverable ? HusTheme.Primary.colorPrimaryBorderHover
                                                                                                         : HusTheme.Primary.colorBorder))
    border.width: card.active ? 2 : 1
    opacity: card.dimmed ? 0.66 : (card.switching ? 0.82 : 1.0)
    scale: cardMouse.pressed && card.hoverable ? 0.996 : 1.0

    Behavior on border.color { ColorAnimation { duration: 120 } }
    Behavior on border.width { NumberAnimation { duration: 120 } }
    Behavior on scale { NumberAnimation { duration: 100 } }
    Behavior on opacity { NumberAnimation { duration: 140 } }

    // hover/pressed 的极淡主色着色（旧卡片同款）
    Rectangle {
        anchors.fill: parent
        radius: card.radius
        color: HusTheme.Primary.colorPrimary
        opacity: card.dimmed ? 0.0
                 : card.active ? (cardMouse.pressed ? 0.055 : 0.045)
                 : (cardMouse.pressed ? 0.045 : (cardHover.hovered ? 0.025 : 0.0))
        Behavior on opacity { NumberAnimation { duration: 140 } }
    }

    HoverHandler {
        id: cardHover
        enabled: card.hoverable
        cursorShape: card.hoverable ? Qt.PointingHandCursor : Qt.ArrowCursor
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.leftMargin: card.compact ? 20 : 24
        anchors.rightMargin: card.compact ? 20 : 24
        anchors.topMargin: card.compact ? 16 : 18
        anchors.bottomMargin: card.compact ? 16 : 18
        spacing: 0

        // ---------------- 键盘预览 ----------------
        Item {
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.bottomMargin: 8

            Rectangle {
                width: card.compact ? Math.min(parent.width - 12, 330)
                                    : Math.min(parent.width - 20, 430)
                height: width * 278 / 721
                anchors.horizontalCenter: parent.horizontalCenter
                anchors.verticalCenter: parent.verticalCenter
                radius: card.compact ? 8 : 10
                color: "#000000"
                clip: true
                visible: officialImage.status === Image.Ready

                Image {
                    id: officialImage
                    anchors.fill: parent
                    source: card.imageSource
                    fillMode: Image.PreserveAspectFit
                    asynchronous: true
                    mipmap: true
                }
            }

            HusIconText {
                anchors.centerIn: parent
                visible: officialImage.status !== Image.Ready
                iconSource: HusIcon.IcoMoonKeyboard
                iconSize: card.compact ? 40 : 64
                color: HusTheme.Primary.colorTextQuaternary
            }
        }

        Rectangle {
            Layout.fillWidth: true
            height: 1
            color: HusTheme.Primary.colorBorderSecondary
        }

        RowLayout {
            Layout.fillWidth: true
            Layout.topMargin: card.compact ? 12 : 18
            spacing: 10

            ColumnLayout {
                Layout.fillWidth: true
                spacing: card.compact ? 3 : 4

                HusText {
                    Layout.fillWidth: true
                    elide: Text.ElideRight
                    text: card.displayName
                    font.bold: true
                    font.pixelSize: card.compact ? 17 : 20
                    color: HusTheme.Primary.colorTextPrimary
                }

                HusText {
                    Layout.fillWidth: true
                    elide: Text.ElideRight
                    text: card.modelText
                    font.pixelSize: 12
                    color: HusTheme.Primary.colorTextTertiary
                }

                HusText {
                    Layout.fillWidth: true
                    elide: Text.ElideRight
                    visible: card.compact && card.detailText !== ""
                    text: card.detailText
                    font.pixelSize: 11
                    color: HusTheme.Primary.colorTextQuaternary
                }

                HusText {
                    Layout.fillWidth: true
                    visible: card.identityWarning !== ""
                    text: card.identityWarning
                    font.pixelSize: 11
                    color: HusTheme.isDark ? HusTheme.Primary.colorWarning
                                           : HusTheme.Primary.colorWarningText
                    wrapMode: Text.WordWrap
                    maximumLineCount: 2
                    elide: Text.ElideRight
                }
            }

            RowLayout {
                Layout.alignment: Qt.AlignVCenter | Qt.AlignRight
                spacing: 6

                Rectangle {
                    width: 8
                    height: 8
                    radius: 4
                    Layout.alignment: Qt.AlignVCenter
                    color: card.connected ? HusTheme.Primary.colorSuccess
                                          : HusTheme.Primary.colorError
                }

                HusText {
                    Layout.alignment: Qt.AlignVCenter
                    text: card.compact
                          ? card.statusText
                          : (card.connected
                             ? (card.firmwareText !== ""
                                ? qsTr("已连接 · 固件 %1").arg(card.firmwareText)
                                : qsTr("已连接"))
                             : qsTr("未连接"))
                    font.pixelSize: 13
                    color: card.connected ? HusTheme.Primary.colorTextSecondary
                                          : HusTheme.Primary.colorTextTertiary
                }
            }

            Rectangle {
                width: card.compact ? 30 : 36
                height: width
                radius: width / 2
                color: HusTheme.Primary.colorFillSecondary
                border.width: 0

                HusText {
                    anchors.centerIn: parent
                    text: "→"
                    color: HusTheme.Primary.colorTextSecondary
                    font.pixelSize: card.compact ? 15 : 17
                }
            }
        }
    }

    // 实验性型号角标：左上角，避免与右上角 active 角标 / × 冲突
    Rectangle {
        id: experimentalBadge
        objectName: "experimentalBadge"
        visible: card.experimental
        anchors.top: parent.top
        anchors.left: parent.left
        anchors.topMargin: 12
        anchors.leftMargin: 12
        height: 22
        width: experimentalRow.implicitWidth + 16
        radius: 11
        z: 2
        color: HusTheme.isDark ? "#3b2a12" : HusTheme.Primary.colorWarningBg

        RowLayout {
            id: experimentalRow
            anchors.centerIn: parent
            spacing: 4

            HusIconText {
                iconSource: HusIcon.ExclamationCircleFilled
                iconSize: 12
                color: HusTheme.isDark ? "#ffd8a8" : HusTheme.Primary.colorWarningText
            }

            HusText {
                text: qsTr("实验性")
                font.pixelSize: 11
                color: HusTheme.isDark ? "#ffd8a8" : HusTheme.Primary.colorWarningText
            }
        }
    }

    // 断连卡片右上角 ×：只移除占位卡，已连接设备不显示
    Rectangle {
        id: dismissButton
        objectName: "dismissDeviceButton"
        visible: !card.connected && !card.switching
        anchors.top: parent.top
        anchors.right: parent.right
        anchors.topMargin: 12
        anchors.rightMargin: 12
        width: 26
        height: 26
        radius: 13
        z: 3
        color: dismissMouse.containsMouse ? HusTheme.Primary.colorFillSecondary
                                          : "transparent"

        HusIconText {
            anchors.centerIn: parent
            iconSource: HusIcon.CloseOutlined
            iconSize: 13
            color: dismissMouse.containsMouse ? HusTheme.Primary.colorTextSecondary
                                              : HusTheme.Primary.colorTextTertiary
        }

        MouseArea {
            id: dismissMouse
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: card.dismissRequested()
        }
    }

    // active 角标（多设备时标出当前 active 设备）
    Rectangle {
        visible: card.active && card.showActiveBadge
        anchors.top: parent.top
        anchors.right: parent.right
        anchors.topMargin: 12
        anchors.rightMargin: 12
        width: activeBadgeRow.implicitWidth + 16
        height: 22
        radius: 11
        color: HusTheme.Primary.colorPrimary

        RowLayout {
            id: activeBadgeRow
            anchors.centerIn: parent
            spacing: 4
            HusText {
                text: "\u25cf"
                font.pixelSize: 7
                color: "#ffffff"
            }
            HusText {
                text: qsTr("当前设备")
                font.pixelSize: 10
                color: "#ffffff"
            }
        }
    }

    // 切换设备时的轻量遮罩 + 文案
    Rectangle {
        anchors.fill: parent
        radius: card.radius
        visible: card.switching
        color: HusTheme.isDark ? "#66000000" : "#40ffffff"

        HusText {
            anchors.centerIn: parent
            text: qsTr("正在切换…")
            font.pixelSize: 13
            color: HusTheme.Primary.colorTextSecondary
        }
    }

    MouseArea {
        id: cardMouse
        objectName: "deviceCardMouse"
        anchors.fill: parent
        enabled: card.interactive && card.connected && !card.switching
        hoverEnabled: true
        cursorShape: card.hoverable ? Qt.PointingHandCursor : Qt.ArrowCursor
        onClicked: card.clicked()
    }
}
