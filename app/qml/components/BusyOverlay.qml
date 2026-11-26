import QtQuick
import QtQuick.Layouts
import HuskarUI.Basic

Item {
    id: root
    anchors.fill: parent
    z: 10000
    property bool forceVisible: false
    property string textOverride: ""
    visible: forceVisible || backend.busy

    Rectangle {
        anchors.fill: parent
        color: HusTheme.Primary.colorBgMask
    }

    MouseArea {
        anchors.fill: parent
        acceptedButtons: Qt.AllButtons
        preventStealing: true
        hoverEnabled: true
        onWheel: (wheel) => wheel.accepted = true
        onPressed: (mouse) => mouse.accepted = true
    }

    Rectangle {
        width: 300
        height: 150
        anchors.centerIn: parent
        radius: 12
        color: HusTheme.Primary.colorBgContainer
        border.color: HusTheme.Primary.colorBorderSecondary
        border.width: 1

        ColumnLayout {
            anchors.centerIn: parent
            spacing: 12

            HusIconText {
                Layout.alignment: Qt.AlignHCenter
                iconSource: HusIcon.LoadingOutlined
                iconSize: 34
                color: HusTheme.Primary.colorPrimary
                RotationAnimator on rotation {
                    from: 0
                    to: 360
                    duration: 900
                    loops: Animation.Infinite
                    running: root.visible
                }
            }

            HusText {
                Layout.alignment: Qt.AlignHCenter
                text: root.textOverride !== "" ? root.textOverride : backend.busyText
                color: HusTheme.Primary.colorTextPrimary
                font.pixelSize: 14
            }
        }
    }
}
