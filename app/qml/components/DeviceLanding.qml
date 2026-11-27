import QtQuick
import QtQuick.Layouts
import HuskarUI.Basic

Item {
    id: root
    property var dev: ({})

    signal enterRequested()
    signal settingsRequested()
    signal testRequested()

    readonly property string officialImageSource: backend.officialImageUrl()
    readonly property bool emptyState: !root.dev.ok && !backend.deviceSeenThisSession

    Rectangle {
        anchors.fill: parent
        color: HusTheme.Primary.colorBgBase
    }

    RowLayout {
        id: pageHeader
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.leftMargin: 88
        anchors.rightMargin: 88
        anchors.topMargin: 48
        spacing: 16

        ColumnLayout {
            spacing: 8

            HusText {
                text: root.emptyState ? qsTr("设备") : qsTr("已连接的设备")
                font.bold: true
                font.pixelSize: HusTheme.Primary.fontPrimarySizeHeading2
                color: HusTheme.Primary.colorTextPrimary
            }
            HusText {
                text: root.emptyState ? qsTr("连接兼容的键盘后即可开始配置。") : qsTr("点击设备卡片进入设置。")
                font.pixelSize: 15
                color: HusTheme.Primary.colorTextTertiary
            }
        }

        Item { Layout.fillWidth: true }

        RowLayout {
            spacing: 8
            Layout.alignment: Qt.AlignVCenter | Qt.AlignRight

            Rectangle {
                width: 8
                height: 8
                radius: 4
                color: root.dev.ok ? HusTheme.Primary.colorSuccess
                                  : (backend.deviceSeenThisSession ? HusTheme.Primary.colorError
                                                                  : HusTheme.Primary.colorTextTertiary)
            }
            HusText {
                text: root.dev.ok ? qsTr("1 台设备已连接")
                                  : (backend.deviceSeenThisSession ? qsTr("未连接设备") : qsTr("未检测到设备"))
                font.pixelSize: 13
                color: HusTheme.Primary.colorTextTertiary
            }
        }
    }

    Rectangle {
        id: deviceCard
        width: 480
        height: 410
        visible: !root.emptyState
        anchors.centerIn: parent
        anchors.verticalCenterOffset: 0
        radius: 16
        gradient: Gradient {
            GradientStop { position: 0.0; color: HusTheme.isDark ? "#2b2b2b" : "#ffffff" }
            GradientStop { position: 0.58; color: HusTheme.isDark ? "#1e1e1e" : "#f4f4f4" }
            GradientStop { position: 1.0; color: HusTheme.isDark ? "#151515" : "#ededed" }
        }
        border.color: cardMouse.pressed ? HusTheme.Primary.colorPrimaryBorderActive
                                       : cardHover.hovered ? HusTheme.Primary.colorPrimaryBorderHover
                                                            : HusTheme.Primary.colorBorder
        border.width: 1
        opacity: root.dev.ok ? 1.0 : 0.72

        Behavior on border.color { ColorAnimation { duration: 120 } }
        Behavior on border.width { NumberAnimation { duration: 120 } }
        scale: cardMouse.pressed ? 0.996 : 1.0
        Behavior on scale { NumberAnimation { duration: 100 } }

        Rectangle {
            anchors.fill: parent
            radius: parent.radius
            color: HusTheme.Primary.colorPrimary
            opacity: cardHover.hovered ? (cardMouse.pressed ? 0.045 : 0.025) : 0.0
            Behavior on opacity { NumberAnimation { duration: 140 } }
        }

        HoverHandler {
            id: cardHover
            enabled: root.dev.ok
            cursorShape: root.dev.ok ? Qt.PointingHandCursor : Qt.ArrowCursor
        }

        ColumnLayout {
            anchors.fill: parent
            anchors.leftMargin: 24
            anchors.rightMargin: 24
            anchors.topMargin: 18
            anchors.bottomMargin: 18
            spacing: 0

            Item {
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.bottomMargin: 8

                Rectangle {
                    width: Math.min(parent.width - 20, 430)
                    height: width * 278 / 721
                    anchors.horizontalCenter: parent.horizontalCenter
                    anchors.verticalCenter: parent.verticalCenter
                    radius: 10
                    color: "#000000"
                    clip: true
                    visible: officialImage.status === Image.Ready

                    Image {
                        id: officialImage
                        anchors.fill: parent
                        source: root.officialImageSource
                        fillMode: Image.PreserveAspectFit
                        asynchronous: true
                        mipmap: true
                    }
                }

                KeyboardView {
                    anchors.fill: parent
                    anchors.margins: 12
                    layout: root.dev.ok ? root.dev.layout : []
                    boardW: root.dev.ok ? root.dev.boardW : 16
                    boardH: root.dev.ok ? root.dev.boardH : 5
                    currentLayer: 0
                    selectedIdx: -1
                    enabled: false
                    visible: officialImage.status !== Image.Ready
                }

                HusText {
                    anchors.centerIn: parent
                    visible: !root.dev.ok
                    text: qsTr("未连接设备")
                    color: HusTheme.Primary.colorTextTertiary
                    font.pixelSize: 15
                }
            }

            Rectangle {
                Layout.fillWidth: true
                height: 1
                color: HusTheme.Primary.colorBorderSecondary
            }

            RowLayout {
                Layout.fillWidth: true
                Layout.topMargin: 18
                spacing: 12

                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 4
                    HusText {
                        Layout.fillWidth: true
                        elide: Text.ElideRight
                        text: backend.deviceName
                        font.bold: true
                        font.pixelSize: 20
                        color: HusTheme.Primary.colorTextPrimary
                    }
                    HusText {
                        text: "Madlions · 373B:1064"
                        font.pixelSize: 12
                        color: HusTheme.Primary.colorTextTertiary
                    }
                }

                Item { Layout.fillWidth: true }

                RowLayout {
                    spacing: 6
                    Rectangle {
                        width: 8
                        height: 8
                        radius: 4
                        Layout.alignment: Qt.AlignVCenter
                        color: root.dev.ok ? HusTheme.Primary.colorSuccess : HusTheme.Primary.colorError
                    }
                    HusText {
                        text: root.dev.ok ? (qsTr("已连接 · 固件 ") + root.dev.version) : qsTr("未连接")
                        font.pixelSize: 13
                        color: root.dev.ok ? HusTheme.Primary.colorTextSecondary : HusTheme.Primary.colorTextTertiary
                        Layout.alignment: Qt.AlignVCenter
                    }
                }

                Rectangle {
                    width: 36
                    height: 36
                    radius: 18
                    color: HusTheme.Primary.colorFillSecondary
                    border.width: 0
                    HusText {
                        anchors.centerIn: parent
                        text: "→"
                        color: HusTheme.Primary.colorTextSecondary
                        font.pixelSize: 17
                    }
                }
            }
        }

        MouseArea {
            id: cardMouse
            objectName: "deviceCardMouse"
            anchors.fill: parent
            enabled: root.dev.ok
            hoverEnabled: true
            onClicked: root.enterRequested()
        }
    }

    Rectangle {
        id: dismissDisconnected
        objectName: "dismissDisconnected"
        visible: deviceCard.visible && !root.dev.ok
        width: 26
        height: 26
        radius: 13
        anchors.right: deviceCard.right
        anchors.top: deviceCard.top
        anchors.rightMargin: 14
        anchors.topMargin: 14
        color: dismissMouse.containsMouse ? HusTheme.Primary.colorFillSecondary : "transparent"
        border.color: "transparent"
        z: 2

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
            onClicked: backend.dismissDisconnectedDevice()
        }
    }

    RowLayout {
        id: refreshRow
        visible: deviceCard.visible && !(root.dev && root.dev.ok === true)
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.top: deviceCard.bottom
        anchors.topMargin: 22
        spacing: 8

        HusText {
            text: qsTr("未识别到设备？请点击")
            color: HusTheme.Primary.colorTextTertiary
            font.pixelSize: 13
            Layout.alignment: Qt.AlignVCenter
        }

        HusButton {
            text: qsTr("刷新设备")
            sizeHint: "small"
            onClicked: backend.refresh()
        }
    }

    Item {
        id: emptyStateView
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: pageHeader.bottom
        anchors.bottom: parent.bottom
        anchors.topMargin: 22
        visible: root.emptyState

        ColumnLayout {
            anchors.centerIn: parent
            // 视觉重心略高于几何中心（键盘图形偏重，文字组相应上移）。
            anchors.verticalCenterOffset: -24
            width: Math.min(parent.width - 160, 760)
            spacing: 18

            Item {
                Layout.fillWidth: true
                Layout.preferredHeight: 260

                Column {
                    anchors.centerIn: parent
                    spacing: 0

                    Item {
                        width: 34
                        height: 30
                        anchors.horizontalCenter: parent.horizontalCenter

                        Rectangle {
                            width: 24
                            height: 8
                            x: 5
                            y: -4
                            radius: 2
                            color: HusTheme.Primary.colorBorderSecondary
                        }
                        Rectangle {
                            anchors.fill: parent
                            radius: 5
                            color: HusTheme.Primary.colorFillTertiary
                            border.color: HusTheme.Primary.colorBorderSecondary
                            border.width: 1

                            Rectangle {
                                width: 6
                                height: 6
                                x: 8
                                y: 7
                                radius: 1
                                color: HusTheme.Primary.colorBorderSecondary
                            }
                            Rectangle {
                                width: 6
                                height: 6
                                x: 20
                                y: 7
                                radius: 1
                                color: HusTheme.Primary.colorBorderSecondary
                            }
                        }
                    }

                    Rectangle {
                        width: 4
                        height: 42
                        anchors.horizontalCenter: parent.horizontalCenter
                        color: HusTheme.Primary.colorBorderSecondary
                    }

                    Rectangle {
                        id: emptyBoard
                        width: Math.min(root.width - 240, 680)
                        height: 174
                        radius: 12
                        color: HusTheme.Primary.colorFillQuaternary
                        border.color: HusTheme.Primary.colorTextTertiary
                        border.width: 1
                        opacity: 0.7

                        Column {
                            anchors.fill: parent
                            anchors.margins: 14
                            spacing: 6

                            Repeater {
                                model: 5
                                Row {
                                    width: parent.width
                                    spacing: 6
                                    Repeater {
                                        model: 16
                                        Rectangle {
                                            width: (parent.width - 15 * 6) / 16
                                            height: 24
                                            radius: 3
                                            color: "transparent"
                                            border.color: HusTheme.Primary.colorTextTertiary
                                            border.width: 1
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }

            HusText {
                Layout.alignment: Qt.AlignHCenter
                text: qsTr("未找到兼容的键盘")
                font.bold: true
                font.pixelSize: 20
                color: HusTheme.Primary.colorTextPrimary
            }
            HusText {
                Layout.alignment: Qt.AlignHCenter
                text: qsTr("请连接 NANO68 或其他兼容键盘后重试。")
                font.pixelSize: 13
                color: HusTheme.Primary.colorTextTertiary
            }
            HusButton {
                Layout.alignment: Qt.AlignHCenter
                text: qsTr("刷新设备")
                type: HusButton.Type_Primary
                onClicked: backend.refresh()
            }
        }
    }

    // 键盘测试入口：与右下角设置齿轮同一行，位于齿轮左侧
    Rectangle {
        id: homeTestButton
        objectName: "homeTestButton"
        height: 40
        radius: 10
        width: testButtonRow.implicitWidth + 28
        anchors.right: homeSettingsButton.left
        anchors.rightMargin: 12
        anchors.verticalCenter: homeSettingsButton.verticalCenter
        color: "transparent"
        border.color: homeTestHover.hovered ? HusTheme.Primary.colorPrimaryBorderHover
                                            : HusTheme.Primary.colorBorder
        border.width: 1
        Behavior on border.color { ColorAnimation { duration: 100 } }

        HoverHandler {
            id: homeTestHover
            cursorShape: Qt.PointingHandCursor
        }

        RowLayout {
            id: testButtonRow
            anchors.centerIn: parent
            spacing: 6

            HusIconText {
                iconSource: HusIcon.ExperimentOutlined
                iconSize: 16
                color: HusTheme.Primary.colorTextSecondary
                Layout.alignment: Qt.AlignVCenter
            }

            HusText {
                text: qsTr("键盘测试")
                font.pixelSize: 13
                color: HusTheme.Primary.colorTextSecondary
                Layout.alignment: Qt.AlignVCenter
            }
        }

        MouseArea {
            anchors.fill: parent
            cursorShape: Qt.PointingHandCursor
            onClicked: root.testRequested()
        }
    }

    Rectangle {
        id: homeSettingsButton
        objectName: "homeSettingsButton"
        width: 40
        height: 40
        radius: 10
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.margins: 24
        color: "transparent"
        border.color: homeSettingsHover.hovered ? HusTheme.Primary.colorPrimaryBorderHover
                                                : HusTheme.Primary.colorBorder
        border.width: 1
        Behavior on border.color { ColorAnimation { duration: 100 } }

        HoverHandler {
            id: homeSettingsHover
            cursorShape: Qt.PointingHandCursor
        }

        HusIconText {
            anchors.centerIn: parent
            iconSource: HusIcon.SettingOutlined
            iconSize: 18
            color: HusTheme.Primary.colorTextSecondary
        }

        MouseArea {
            anchors.fill: parent
            cursorShape: Qt.PointingHandCursor
            onClicked: root.settingsRequested()
        }
    }

}
