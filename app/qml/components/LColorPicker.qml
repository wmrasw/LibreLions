import QtQuick
import HuskarUI.Basic

// HusColorPicker 只在创建时用 defaultValue 初始化取色面板；
// 这里在外部颜色变化（且面板未打开）时重建控件，保证面板显示当前颜色。
Item {
    id: root
    property color value: "#722ed1"
    opacity: enabled ? 1.0 : 0.45
    Behavior on opacity { NumberAnimation { duration: 120 } }
    property bool alphaEnabled: false
    // changed 是拖动过程中的实时颜色；committed 只在取色器关闭时发出，
    // 供需要重算主题的场景延后到用户完成选择后一次性应用。
    signal changed(color c)
    signal committed(color c)

    implicitWidth: pickerLoader.item ? pickerLoader.item.implicitWidth : 160
    implicitHeight: pickerLoader.item ? pickerLoader.item.implicitHeight : 40

    Loader {
        id: pickerLoader
        anchors.fill: parent
        sourceComponent: pickerComp
    }

    Component {
        id: pickerComp
        HusColorPicker {
            id: picker
            defaultValue: root.value
            changeValue: root.value
            showText: true
            alphaEnabled: root.alphaEnabled
            onChange: (color) => root.changed(color)

            function repositionPopup() {
                var win = picker.Window.window;
                if (!win)
                    return;
                var popupW = picker.popup.width;
                var popupH = picker.popup.height;
                if (popupW <= 0)
                    return;
                var right = picker.mapToItem(null, picker.width, 0).x;
                var x = 0;
                if (win.width - right < popupW + 12) {
                    x = picker.width - popupW;
                    var absLeft = right - popupW;
                    if (absLeft < 12)
                        x += 12 - absLeft;
                }
                picker.popup.x = x;

                var bottom = picker.mapToItem(null, 0, picker.height).y;
                var y = picker.height + 6;
                if (win.height - bottom < popupH + 12)
                    y = -popupH - 6;
                var absTop = picker.mapToItem(null, 0, 0).y + y;
                if (absTop < 12)
                    y += 12 - absTop;
                picker.popup.y = y;
            }

            property bool wasOpen: false

            Connections {
                target: picker.popup
                function onVisibleChanged() {
                    if (picker.popup.visible) {
                        picker.wasOpen = true;
                        Qt.callLater(picker.repositionPopup);
                    } else if (picker.wasOpen) {
                        picker.wasOpen = false;
                        root.committed(picker.value);
                    }
                }
            }
        }
    }

    Timer {
        id: rebuildTimer
        interval: 0
        onTriggered: {
            pickerLoader.active = false;
            pickerLoader.active = true;
        }
    }

    onValueChanged: {
        if (pickerLoader.item && !pickerLoader.item.open)
            rebuildTimer.restart();
    }
}
