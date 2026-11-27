/*
 * BusyOverlay —— 全局忙碌遮罩（纯遮罩 + 居中忙碌卡片）。
 *
 * 通过 Overlay 层的 Popup 实现（参考 HusModal/LModal 的做法），因此和弹窗遮罩
 * 处于同一层级：覆盖包括 HusWindow 自绘标题栏在内的整个窗口，而不是像普通
 * content 内的 Item 那样只盖住标题栏以下的内容区。
 *
 * 行为约定：
 *   - 对外仍只有 forceVisible（例如初始加载）与 textOverride 两个属性；
 *   - 实际可见性 = forceVisible || backend.busy，由 onWantVisibleChanged 同步 open()/close()；
 *   - 不使用 Popup 自带的 modal 遮罩，自己绘制全窗口 colorBgMask Rectangle；
 *   - 全窗口 MouseArea 吞掉点击/滚轮（含标题栏区域），忙碌期间不能误点窗口按钮；
 *   - 无自身背景、无内边距、无进出动画，保持原来"纯遮罩 + 居中卡片"的观感。
 */

import QtQuick
import QtQuick.Layouts
import QtQuick.Templates as T
import HuskarUI.Basic

T.Popup {
    id: root

    // 外部强制可见（初始加载等），与 backend.busy 一起决定遮罩是否显示。
    property bool forceVisible: false
    property string textOverride: ""
    // 主题/配色切换时用无转圈的纯文字遮罩（"应用中…"）。
    property bool showSpinner: true

    // 期望的可见状态；变化时同步到 Popup 的 open()/close()。
    readonly property bool wantVisible: forceVisible || backend.busy

    function syncVisible() {
        if (wantVisible) {
            if (!opened)
                open();
        } else if (opened) {
            close();
        }
    }

    onWantVisibleChanged: syncVisible()

    Component.onCompleted: {
        if (wantVisible)
            open();
    }

    // Overlay 层：与 LModal 的遮罩一致，覆盖整个窗口（含自绘标题栏）。
    parent: T.Overlay.overlay
    x: 0
    y: 0
    width: parent ? parent.width : 0
    height: parent ? parent.height : 0

    // 纯遮罩：无自带背景/内边距/动画，不抢焦点，不允许 Esc/点外部关闭。
    padding: 0
    background: null
    modal: false
    focus: false
    closePolicy: T.Popup.NoAutoClose

    contentItem: Item {
        // 全窗口遮罩色（含标题栏），主题不变。
        Rectangle {
            anchors.fill: parent
            color: HusTheme.Primary.colorBgMask
        }

        // 全窗口吞掉点击/滚轮：忙碌期间包括标题栏按钮在内的操作都不生效。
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
            height: root.showSpinner ? 150 : 96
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
                    visible: root.showSpinner
                    iconSource: HusIcon.LoadingOutlined
                    iconSize: 34
                    color: HusTheme.Primary.colorPrimary
                    RotationAnimator on rotation {
                        from: 0
                        to: 360
                        duration: 900
                        loops: Animation.Infinite
                        running: root.visible && root.showSpinner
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
}
