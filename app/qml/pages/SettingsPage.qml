import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic
import HuskarUI.Basic
import "../components"

Item {
    id: root
    signal closeRequested()
    signal sectionEntered(int index)

    property int section: 0
    property var sectionNames: ["界面设置", "关于 LibreLions"]
    readonly property string githubUrl: "https://github.com/wmrasw/LibreLions"

    onSectionChanged: {
        if (visible) {
            settingsFlick.opacity = 0;
            sectionSlide.y = 8;
            sectionAnim.restart();
        }
    }


    Rectangle {
        anchors.fill: parent
        color: HusTheme.Primary.colorBgBase
    }

    Shortcut {
        sequence: "Escape"
        enabled: root.visible
        onActivated: root.closeRequested()
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 26
        spacing: 18

        RowLayout {
            Layout.fillWidth: true
            Layout.leftMargin: 10
            spacing: 8

            HusText {
                objectName: "settingsHomeCrumb"
                text: "首页"
                font.pixelSize: HusTheme.Primary.fontPrimarySizeHeading3
                color: HusTheme.Primary.colorTextTertiary

                HoverHandler { id: homeCrumbHover; cursorShape: Qt.PointingHandCursor }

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
                text: "软件设置"
                font.bold: true
                font.pixelSize: HusTheme.Primary.fontPrimarySizeHeading3
                color: HusTheme.Primary.colorTextPrimary
                Layout.alignment: Qt.AlignVCenter
            }

            Item { Layout.fillWidth: true }
        }

        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 26

            ListView {
                objectName: "settingsNavList"
                Layout.preferredWidth: 200
                Layout.minimumWidth: 200
                Layout.maximumWidth: 200
                Layout.preferredHeight: 90
                Layout.alignment: Qt.AlignTop
                interactive: false
                clip: false
                spacing: 6
                model: root.sectionNames

                delegate: Rectangle {
                    width: ListView.view.width
                    height: 42
                    radius: 8
                    color: root.section === index ? HusTheme.Primary.colorFillSecondary
                           : (navHover.hovered ? HusTheme.Primary.colorFillTertiary : "transparent")

                    HoverHandler { id: navHover; cursorShape: Qt.PointingHandCursor }

                    Rectangle {
                        visible: root.section === index
                        width: 3
                        height: 18
                        radius: 2
                        anchors.left: parent.left
                        anchors.leftMargin: 5
                        anchors.verticalCenter: parent.verticalCenter
                        color: HusTheme.Primary.colorPrimary
                    }

                    HusText {
                        anchors.verticalCenter: parent.verticalCenter
                        x: 19
                        text: modelData
                        font.pixelSize: 14
                        color: HusTheme.Primary.colorTextPrimary
                    }

                    MouseArea {
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        onClicked: {
                            root.section = index;
                            root.sectionEntered(index);
                        }
                    }
                }
            }

            Flickable {
                id: settingsFlick
                objectName: "settingsFlick"
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                contentWidth: width
                contentHeight: contentCol.implicitHeight
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: ScrollBar {}
                opacity: 1
                transform: Translate { id: sectionSlide; y: 0 }

                ParallelAnimation {
                    id: sectionAnim
                    NumberAnimation {
                        target: settingsFlick
                        property: "opacity"
                        from: 0
                        to: 1
                        duration: HusTheme.animationEnabled ? 180 : 0
                        easing.type: Easing.OutCubic
                    }
                    NumberAnimation {
                        target: sectionSlide
                        property: "y"
                        from: 8
                        to: 0
                        duration: HusTheme.animationEnabled ? 220 : 0
                        easing.type: Easing.OutCubic
                    }
                }

                ColumnLayout {
                    id: contentCol
                    width: parent.width
                    spacing: 16

                    Rectangle {
                        objectName: "interfaceCard"
                        Layout.fillWidth: true
                        Layout.maximumWidth: 900
                        visible: root.section === 0
                        implicitHeight: interfaceCol.implicitHeight + 40
                        radius: 10
                        color: HusTheme.Primary.colorBgContainer
                        border.color: HusTheme.Primary.colorBorder
                        border.width: 1

                        ColumnLayout {
                            id: interfaceCol
                            anchors.left: parent.left
                            anchors.right: parent.right
                            anchors.top: parent.top
                            anchors.margins: 20
                            spacing: 18

                            HusText {
                                text: "界面设置"
                                font.bold: true
                                font.pixelSize: HusTheme.Primary.fontPrimarySizeHeading4
                                color: HusTheme.Primary.colorTextPrimary
                            }

                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 18
                                HusText {
                                    Layout.preferredWidth: 80
                                    text: "语言"
                                    color: HusTheme.Primary.colorTextSecondary
                                }
                                HusSelect {
                                    Layout.preferredWidth: 260
                                    model: [{ "label": "简体中文" }]
                                    currentIndex: 0
                                }
                            }

                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 18
                                HusText {
                                    Layout.preferredWidth: 80
                                    text: "主题"
                                    color: HusTheme.Primary.colorTextSecondary
                                }
                                HusButton {
                                    focusPolicy: Qt.NoFocus
                                    text: "浅色"
                                    type: HusTheme.darkMode === 0 ? HusButton.Type_Primary : HusButton.Type_Default
                                    onClicked: { HusTheme.darkMode = 0; backend.saveThemeMode(0); }
                                }
                                HusButton {
                                    focusPolicy: Qt.NoFocus
                                    text: "深色"
                                    type: HusTheme.darkMode === 1 ? HusButton.Type_Primary : HusButton.Type_Default
                                    onClicked: { HusTheme.darkMode = 1; backend.saveThemeMode(1); }
                                }
                                HusButton {
                                    focusPolicy: Qt.NoFocus
                                    text: "跟随系统"
                                    type: HusTheme.darkMode === 2 ? HusButton.Type_Primary : HusButton.Type_Default
                                    onClicked: { HusTheme.darkMode = 2; backend.saveThemeMode(2); }
                                }
                            }

                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 18
                                HusText {
                                    Layout.preferredWidth: 80
                                    text: "配色"
                                    color: HusTheme.Primary.colorTextSecondary
                                }
                                HusButton {
                                    focusPolicy: Qt.NoFocus
                                    text: "跟随系统"
                                    type: themeBridge.accentMode === "system" ? HusButton.Type_Primary : HusButton.Type_Default
                                    onClicked: themeBridge.setAccentMode("system")
                                }
                                HusButton {
                                    focusPolicy: Qt.NoFocus
                                    text: "自定义"
                                    type: themeBridge.accentMode === "custom" ? HusButton.Type_Primary : HusButton.Type_Default
                                    onClicked: themeBridge.setAccentMode("custom")
                                }
                                LColorPicker {
                                    id: accentPicker
                                    enabled: themeBridge.accentMode === "custom"
                                    value: themeBridge.customAccent
                                    alphaEnabled: false
                                    onChanged: (color) => {
                                        if (themeBridge.accentMode === "custom")
                                            themeBridge.setCustomAccent(color.toString())
                                    }
                                }
                            }
                        }
                    }

                    Rectangle {
                        objectName: "aboutCard"
                        Layout.fillWidth: true
                        Layout.maximumWidth: 900
                        visible: root.section === 1
                        implicitHeight: aboutCol.implicitHeight + 40
                        radius: 10
                        color: HusTheme.Primary.colorBgContainer
                        border.color: HusTheme.Primary.colorBorder
                        border.width: 1

                        ColumnLayout {
                            id: aboutCol
                            anchors.left: parent.left
                            anchors.right: parent.right
                            anchors.top: parent.top
                            anchors.margins: 20
                            spacing: 16

                            HusText {
                                text: "关于 LibreLions"
                                font.bold: true
                                font.pixelSize: HusTheme.Primary.fontPrimarySizeHeading4
                                color: HusTheme.Primary.colorTextPrimary
                            }

                            HusText {
                                text: "当前版本：V " + backend.appVersion()
                                font.bold: true
                                color: HusTheme.Primary.colorTextPrimary
                            }

                            Rectangle {
                                Layout.fillWidth: true
                                implicitHeight: 64
                                radius: 8
                                color: HusTheme.Primary.colorFillQuaternary

                                ColumnLayout {
                                    anchors.fill: parent
                                    anchors.margins: 14
                                    spacing: 4
                                    HusText {
                                        text: "© 2026 wmrasw"
                                        color: HusTheme.Primary.colorTextSecondary
                                        font.pixelSize: 12
                                    }
                                    HusText {
                                        text: "Apache-2.0"
                                        color: HusTheme.Primary.colorTextTertiary
                                        font.pixelSize: 12
                                    }
                                }
                            }

                            HusText {
                                Layout.fillWidth: true
                                text: "LibreLions 是 Madlions NANO68 的第三方开源本地驱动，非官方工具。协议由官方网页驱动逆向并实机验证，离线运行，不需要管理员权限。"
                                color: HusTheme.Primary.colorTextTertiary
                                font.pixelSize: 12
                                wrapMode: Text.WordWrap
                            }

                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 10
                                HusButton {
                                    focusPolicy: Qt.NoFocus
                                    sizeHint: "small"
                                    text: "GitHub 仓库"
                                    onClicked: Qt.openUrlExternally(root.githubUrl)
                                }
                                HusButton {
                                    focusPolicy: Qt.NoFocus
                                    sizeHint: "small"
                                    text: "查看日志"
                                    onClicked: backend.openLogFolder()
                                }
                                Item { Layout.fillWidth: true }
                            }
                        }
                    }
                }
            }
        }
    }
}
