/*
 * LSegmented —— Settings 用分段选择器。
 *
 * 在 HusSegmented 基础上统一项目内的视觉：
 *   - 轨道背景使用比卡片略深的灰色（暗色主题为淡灰填充）；
 *   - 当前选中的胶囊使用项目强调色，文字反白；
 *   - 其余行为（options/currentIndex/block/动画）沿用 HusSegmented。
 */
import QtQuick
import HuskarUI.Basic

HusSegmented {
    id: control

    colorBg: HusTheme.Primary.colorFillSecondary
    colorIndicatorBg: HusTheme.Primary.colorPrimary

    itemDelegate: Item {
        id: __itemDelegate
        width: __row.implicitWidth + (control.orientation === Qt.Horizontal ? 20 * control.sizeRatio : 0)
        height: __row.implicitHeight + (control.orientation === Qt.Horizontal ? 0 : 8 * control.sizeRatio)

        property bool hasIcon: model.iconSource !== 0 && model.iconSource !== ''

        Row {
            id: __row
            anchors.centerIn: parent
            spacing: control.iconSpacing

            Loader {
                id: __icon
                height: Math.max(__icon.implicitHeight, __label.implicitHeight)
                anchors.verticalCenter: parent.verticalCenter
                active: __itemDelegate.hasIcon
                sourceComponent: control.iconDelegate
                property int index: __itemDelegate.parent.index
                property var model: __itemDelegate.parent.model
                property bool hovered: __itemDelegate.parent.hovered
                property bool pressed: __itemDelegate.parent.pressed
                property bool isCurrent: __itemDelegate.parent.isCurrent
            }

            HusText {
                id: __label
                anchors.verticalCenter: parent.verticalCenter
                text: model.label
                font: control.font
                color: {
                    if (!enabled)
                        return control.themeSource.colorTextDisabled;
                    if (isCurrent)
                        return "#ffffff";
                    return hovered ? control.themeSource.colorTextSelected
                                   : control.themeSource.colorText;
                }
            }
        }
    }
}
