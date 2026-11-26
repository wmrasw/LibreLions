import QtQuick
import QtQuick.Layouts
import HuskarUI.Basic

Rectangle {
    id: root
    property int iconSource: 0
    property string label: ""
    signal clicked()

    implicitHeight: 56
    radius: 8
    color: "transparent"
    border.color: cardMouse.pressed ? HusTheme.Primary.colorPrimaryBorderActive
                                    : cardHover.hovered ? HusTheme.Primary.colorPrimaryBorderHover
                                                        : HusTheme.Primary.colorBorder
    border.width: 1
    Behavior on border.color { ColorAnimation { duration: 120 } }

    HoverHandler {
        id: cardHover
        cursorShape: Qt.PointingHandCursor
    }

    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: 16
        anchors.rightMargin: 16
        spacing: 12

        HusIconText {
            iconSource: root.iconSource
            iconSize: 18
            color: HusTheme.Primary.colorTextPrimary
            Layout.alignment: Qt.AlignVCenter
        }

        HusText {
            text: root.label
            font.pixelSize: 14
            color: HusTheme.Primary.colorTextPrimary
            Layout.fillWidth: true
            elide: Text.ElideRight
        }

        HusText {
            text: "›"
            font.pixelSize: 20
            color: HusTheme.Primary.colorTextTertiary
            Layout.alignment: Qt.AlignVCenter
        }
    }

    MouseArea {
        id: cardMouse
        anchors.fill: parent
        cursorShape: Qt.PointingHandCursor
        onClicked: root.clicked()
    }
}
