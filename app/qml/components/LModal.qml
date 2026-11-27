/*
 * LModal —— LibreLions 全项目统一弹窗外壳。
 *
 * 继承 PyHuskarUI HusModal（沿用其遮罩、动画、Esc/遮罩关闭、标题/描述主题字体），
 * 统一三件事：
 *   1. 语义色调 tone 决定标题前图标（规则见下）；
 *   2. 副标题只使用 description 属性，字体/颜色/行高全部沿用 HusModal 主题默认值；
 *      bodyDelegate 只放输入控件等特殊内容，不再承载说明文字；
 *   3. 底部按钮顺序统一为 [取消] → [次操作] → [确认(主色)]，取消在左、主操作在右。
 *
 * tone → 图标 / 颜色：
 *   "none"    无图标（iconSource = 0）
 *   "info"    HusIcon.InfoCircleFilled        HusTheme.Primary.colorInfo
 *   "warning" HusIcon.ExclamationCircleFilled HusTheme.Primary.colorWarning
 *   "danger"  HusIcon.CloseCircleFilled       HusTheme.Primary.colorError
 *
 * 三按钮用法：cancelText + extraText + confirmText，并监听 onExtraTriggered。
 */

import QtQuick
import QtQuick.Layouts
import HuskarUI.Basic

HusModal {
    id: control

    objectName: '__LModal__'

    // 语义色调：只能取 none / info / warning / danger。
    property string tone: "none"
    // 次操作按钮文字（为空则隐藏该按钮）。
    property string extraText: ""
    // 次操作按钮被点击。
    signal extraTriggered()
    // 三个底部按钮的统一可用性（例如写入进行中禁用）。
    property bool buttonsEnabled: true
    // 底部按钮的 objectName（为空时不命名，便于测试定位）。
    property string cancelObjectName: ""
    property string extraObjectName: ""
    property string confirmObjectName: ""

    // 立即关闭（无动画），用于「确认后要立刻开始设备 I/O」的弹窗：
    // 关闭动画若与全局忙碌遮罩同时出现会重叠。用法：
    //   onConfirm: { dialog.closeForWork(); Qt.callLater(function() { ...写入... }); }
    function closeForWork() {
        var was = animationEnabled;
        animationEnabled = false;
        close();
        animationEnabled = was;
    }

    // ---- 图标规则（显式覆盖 HusModal 的默认 iconSource/colorIcon）----
    iconSource: control.tone === "info" ? HusIcon.InfoCircleFilled
              : control.tone === "warning" ? HusIcon.ExclamationCircleFilled
              : control.tone === "danger" ? HusIcon.CloseCircleFilled
              : 0
    colorIcon: control.tone === "warning" ? HusTheme.Primary.colorWarning
             : control.tone === "danger" ? HusTheme.Primary.colorError
             : HusTheme.Primary.colorInfo

    // 未自定义 body 时使用 0 高度的空内容，避免 body 区域额外占位。
    property Component __emptyBodyDelegate: Component {
        Item {
            implicitHeight: 0
        }
    }
    readonly property bool __hasBody: bodyDelegate !== __emptyBodyDelegate
    bodyDelegate: __emptyBodyDelegate

    // ---- 统一内容布局：标题行（图标 + 标题）、副标题 + 自定义 body、底部按钮 ----
    contentDelegate: Item {
        height: __lColumn.implicitHeight + 40

        Column {
            id: __lColumn
            width: parent.width - 40
            anchors.centerIn: parent
            spacing: 10

            RowLayout {
                width: parent.width
                spacing: 10

                Loader {
                    id: __lIconLoader
                    Layout.alignment: Qt.AlignVCenter
                    visible: active
                    active: control.iconSource !== 0 && control.iconSource !== ''
                    sourceComponent: control.iconDelegate
                }

                Loader {
                    Layout.alignment: Qt.AlignVCenter
                    Layout.fillWidth: true
                    sourceComponent: control.titleDelegate
                }
            }

            // 副标题（description）与 bodyDelegate 共用同一缩进：有图标时与标题文字左对齐。
            Item {
                width: parent.width
                height: __lBodyColumn.implicitHeight

                Column {
                    id: __lBodyColumn
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.leftMargin: __lIconLoader.active ? (__lIconLoader.width + 10) : 0
                    spacing: 10

                    HusText {
                        width: parent.width
                        visible: control.description !== ''
                        font: control.descriptionFont
                        color: control.colorDescription
                        text: control.description
                        lineHeight: control.themeSource.fontLineHeightDescription
                        horizontalAlignment: Text.AlignLeft
                        wrapMode: Text.WrapAnywhere
                    }

                    Loader {
                        width: parent.width
                        active: control.__hasBody
                        visible: active
                        sourceComponent: control.bodyDelegate
                    }
                }
            }

            Loader {
                width: parent.width
                sourceComponent: control.footerDelegate
            }
        }

        // 右上角关闭按钮（沿用 HusModal 默认实现，仅 closable 时显示）。
        Loader {
            anchors.right: parent.right
            anchors.rightMargin: 2
            anchors.top: parent.top
            anchors.topMargin: 2
            sourceComponent: control.closeButtonDelegate
            active: control.closable
        }
    }

    // ---- 统一底部按钮：[取消] [次操作] [确认(主色)]，均右对齐 ----
    footerDelegate: Item {
        height: __lFooter.implicitHeight

        Row {
            id: __lFooter
            anchors.right: parent.right
            spacing: 10

            HusButton {
                objectName: control.cancelObjectName
                focusPolicy: Qt.NoFocus
                visible: control.cancelText !== ''
                enabled: control.buttonsEnabled
                text: control.cancelText
                type: HusButton.Type_Default
                onClicked: control.cancel()
            }

            HusButton {
                objectName: control.extraObjectName
                focusPolicy: Qt.NoFocus
                visible: control.extraText !== ''
                enabled: control.buttonsEnabled
                text: control.extraText
                type: HusButton.Type_Default
                onClicked: control.extraTriggered()
            }

            HusButton {
                objectName: control.confirmObjectName
                focusPolicy: Qt.NoFocus
                visible: control.confirmText !== ''
                enabled: control.buttonsEnabled
                text: control.confirmText
                type: HusButton.Type_Primary
                onClicked: control.confirm()
            }
        }
    }
}
