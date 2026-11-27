/*
 * LSelect —— 清除按钮可点击区域加大版的 HusSelect。
 *
 * 组件库的清除 × 只在图标自身大小内响应点击，太小不好点。这里在控件右侧
 * 追加一个透明的命中层（仅当清除图标真正出现时生效），把可点击高度扩到整行、
 * 宽度按控件宽度自适应，点击行为与原清除按钮一致（currentIndex=-1 + clickClear）。
 */
import QtQuick
import HuskarUI.Basic

HusSelect {
    id: control

    // 右侧清除命中层宽度；<=0 时按控件宽度自适应（宽控件约 30px）。
    property real clearHitWidth: -1
    readonly property real effectiveClearHitWidth: {
        if (clearHitWidth > 0)
            return clearHitWidth;
        return Math.min(30, Math.max(16, control.width * 0.4));
    }

    MouseArea {
        id: clearHitArea
        objectName: "clearHitArea"
        z: 100
        anchors.top: parent.top
        anchors.bottom: parent.bottom
        anchors.right: parent.right
        width: control.effectiveClearHitWidth
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        // 与原清除按钮显示条件一致：有值、悬停、未在加载。
        visible: control.enabled && control.clearEnabled && !control.loading
                 && control.hovered
                 && (control.displayText.length > 0 || control.editText.length > 0)
        onClicked: {
            if (control.editable)
                control.editText = "";
            control.currentIndex = -1;
            control.clickClear();
        }
    }
}
