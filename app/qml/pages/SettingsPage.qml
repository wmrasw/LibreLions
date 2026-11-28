import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic
import HuskarUI.Basic
import "../components"

Item {
    id: root
    objectName: "settingsPage"
    signal closeRequested()
    signal sectionEntered(int index)

    property int section: 0
    property var sectionNames: [qsTr("界面设置"), qsTr("关于 LibreLions")]
    readonly property string githubUrl: "https://github.com/wmrasw/LibreLions"
    // 清空本地数据沿用「恢复出厂」的危险色，不跟随主题强调色。
    readonly property color dangerRed: "#E5484D"
    readonly property color dangerRedHover: "#F06A6A"
    readonly property color dangerRedActive: "#C93C42"

    function showToast(text) {
        var win = root.Window.window;
        if (win && win.showToast)
            win.showToast(text);
    }

    function requestLocalDataReset() {
        var r = backend.requestLocalDataReset();
        if (!r || r.ok !== true) {
            if (r && r.message)
                showToast(r.message);
            return;
        }
        if (!i18n.restartApplication())
            showToast(qsTr("自动重启失败，请手动重新启动 LibreLions。"));
    }

    function applyLanguage(index) {
        var languages = i18n.availableLanguages;
        if (index < 0 || index >= languages.length)
            return;
        var code = languages[index].code;
        if (code === i18n.language) {
            // 选择当前已生效语言：直接忽略，不保存、不重启、不闪加载框。
            languageSelect.currentIndex = i18n.indexOfLanguage(i18n.language);
            return;
        }
        var result = i18n.setLanguage(code);
        if (!result || result.ok !== true) {
            // 保存/装载失败：把下拉回退到实际生效的语言，并提示原因。
            languageSelect.currentIndex = i18n.indexOfLanguage(i18n.language);
            if (result && result.message)
                root.showToast(result.message);
            return;
        }
        if (!result.changed)
            return;
        // 语言变化必须重启才能让 backend 常量、模型数组等全部更新：
        // 直接释放单实例锁、拉起新进程（打开主页），然后退出当前进程。
        if (!i18n.restartApplication())
            root.showToast(qsTr("自动重启失败，请手动重新启动 LibreLions。"));
    }

    // 界面设置的分段选择器与外部状态双向同步：
    // themeModeIndex 跟随 HusTheme.darkMode（0=浅色 1=深色 2=跟随系统，与 HusTheme.DarkMode 枚举一致），
    // accentModeIndex 跟随 themeBridge.accentMode（0=跟随系统 1=自定义）。
    // HusSegmented.currentIndex 是内部 ListView.currentIndex 的别名，用户点击会断开其绑定，
    // 因此外部状态变化（标题栏主题按钮、系统配色、其它入口）统一由 onXxxChanged 命令式回写；
    // 用户点击只在选中值真正变化时保存一次，避免双向同步互相触发造成重复保存。
    readonly property int themeModeIndex: HusTheme.darkMode
    // 0=默认紫 1=跟随系统 2=自定义；模式由 ThemeBridge 持久化。
    readonly property int accentModeIndex: themeBridge.accentMode === "system" ? 1
                                           : (themeBridge.accentMode === "default" ? 0 : 2)

    onThemeModeIndexChanged: {
        if (themeSegmented && themeSegmented.currentIndex !== themeModeIndex)
            themeSegmented.currentIndex = themeModeIndex;
    }
    onAccentModeIndexChanged: {
        if (accentSegmented && accentSegmented.currentIndex !== accentModeIndex)
            accentSegmented.currentIndex = accentModeIndex;
    }

    // 主题/配色重算会卡主线程：统一交给 Main 先显示「应用中…」遮罩再执行。
    function runAppearance(action) {
        var win = root.Window.window;
        if (win && win.applyAppearance)
            win.applyAppearance(action);
        else
            action();
    }

    function applyThemeMode(index) {
        if (index < 0 || index > 2)
            return;
        runAppearance(function() {
            HusTheme.darkMode = index;
            backend.saveThemeMode(index);
        });
    }

    function applyAccentMode(index) {
        runAppearance(function() {
            if (index === 0)
                themeBridge.setAccentMode("default");
            else if (index === 1)
                themeBridge.setAccentMode("system");
            else
                themeBridge.setAccentMode("custom");
        });
    }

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

    // 设置层是盖在主页上的不透明全屏层：背景 Rectangle 本身不参与输入，
    // 不拦截时下面的 DeviceCard HoverHandler 仍会收到 hover，导致鼠标在
    // 卡片位置显示手型光标。这里吞掉空白区域的 hover/click/wheel。
    MouseArea {
        objectName: "settingsInputBlocker"
        anchors.fill: parent
        acceptedButtons: Qt.AllButtons
        hoverEnabled: true
        cursorShape: Qt.ArrowCursor
        onWheel: (wheel) => wheel.accepted = true
        onPressed: (mouse) => mouse.accepted = true
    }

    Shortcut {
        sequence: "Escape"
        enabled: root.visible && !licenseDialog.visible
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
                text: qsTr("首页")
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
                text: qsTr("软件设置")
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
                                text: qsTr("界面设置")
                                font.bold: true
                                font.pixelSize: HusTheme.Primary.fontPrimarySizeHeading4
                                color: HusTheme.Primary.colorTextPrimary
                            }

                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 18
                                HusText {
                                    Layout.preferredWidth: 80
                                    // 语言行的用户可见文案走 qsTr()，后续 i18n 任务补翻译。
                                    text: qsTr("语言")
                                    color: HusTheme.Primary.colorTextSecondary
                                }
                                HusSelect {
                                    id: languageSelect
                                    objectName: "languageSelect"
                                    Layout.preferredWidth: 260
                                    // 语言项由 i18n 桥数据驱动（zh_CN / en_US），不写死单个标签。
                                    model: i18n.availableLanguages
                                    currentIndex: i18n.indexOfLanguage(i18n.language)
                                    // 始终有值（至少一个支持语言），没有可清除的空状态。
                                    clearEnabled: false
                                    // onActivated 只在用户选择时触发；初始化绑定不会误触发切换。
                                    onActivated: (index) => root.applyLanguage(index)
                                }
                            }

                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 18
                                HusText {
                                    Layout.preferredWidth: 80
                                    text: qsTr("主题")
                                    color: HusTheme.Primary.colorTextSecondary
                                }
                                LSegmented {
                                    id: themeSegmented
                                    objectName: "themeSegmented"
                                    Layout.preferredWidth: 330
                                    Layout.alignment: Qt.AlignVCenter
                                    focusPolicy: Qt.NoFocus
                                    // 每段等宽铺满控件，避免整段点击区域只包裹文字。
                                    block: true
                                    options: [
                                        { "label": qsTr("浅色"), "value": 0 },
                                        { "label": qsTr("深色"), "value": 1 },
                                        { "label": qsTr("跟随系统"), "value": 2 }
                                    ]
                                    currentIndex: root.themeModeIndex
                                    onCurrentIndexChanged: {
                                        if (currentIndex === root.themeModeIndex)
                                            return;
                                        root.applyThemeMode(currentIndex);
                                    }
                                }
                            }

                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 18
                                HusText {
                                    Layout.preferredWidth: 80
                                    text: qsTr("配色")
                                    color: HusTheme.Primary.colorTextSecondary
                                }
                                LSegmented {
                                    id: accentSegmented
                                    objectName: "accentSegmented"
                                    Layout.preferredWidth: 330
                                    Layout.alignment: Qt.AlignVCenter
                                    focusPolicy: Qt.NoFocus
                                    // 每段等宽铺满控件，避免整段点击区域只包裹文字。
                                    block: true
                                    options: [
                                        { "label": qsTr("默认紫"), "value": "default" },
                                        { "label": qsTr("跟随系统"), "value": "system" },
                                        { "label": qsTr("自定义"), "value": "custom" }
                                    ]
                                    currentIndex: root.accentModeIndex
                                    onCurrentIndexChanged: {
                                        if (currentIndex === root.accentModeIndex)
                                            return;
                                        root.applyAccentMode(currentIndex);
                                    }
                                }
                                LColorPicker {
                                    id: accentPicker
                                    objectName: "accentPicker"
                                    Layout.alignment: Qt.AlignVCenter
                                    enabled: themeBridge.accentMode === "custom"
                                    value: themeBridge.customAccent
                                    alphaEnabled: false
                                    // 拖动取色时只更新面板，不实时重算主题；关闭取色器才应用最终颜色。
                                    onCommitted: (color) => {
                                        runAppearance(function() {
                                            themeBridge.setCustomAccent(color.toString());
                                        });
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
                                text: qsTr("关于 LibreLions")
                                font.bold: true
                                font.pixelSize: HusTheme.Primary.fontPrimarySizeHeading4
                                color: HusTheme.Primary.colorTextPrimary
                            }

                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 8

                                HusText {
                                    text: qsTr("当前版本：V ") + backend.appVersion()
                                    font.bold: true
                                    color: HusTheme.Primary.colorTextPrimary
                                }

                                HusText {
                                    objectName: "aboutCommitHash"
                                    text: qsTr("提交：") + backend.commitHash()
                                    font.pixelSize: 11
                                    color: HusTheme.Primary.colorTextTertiary
                                    Layout.alignment: Qt.AlignVCenter
                                }

                                Item { Layout.fillWidth: true }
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
                                        text: qsTr("项目许可证：Apache License 2.0")
                                        color: HusTheme.Primary.colorTextTertiary
                                        font.pixelSize: 12
                                    }
                                }
                            }

                            HusText {
                                Layout.fillWidth: true
                                text: qsTr("LibreLions 是 Madlions NANO68 的第三方开源本地驱动，非官方工具。协议由官方网页驱动逆向并实机验证，离线运行，不需要管理员权限。")
                                color: HusTheme.Primary.colorTextTertiary
                                font.pixelSize: 12
                                wrapMode: Text.WordWrap
                            }

                            HusText {
                                Layout.fillWidth: true
                                text: qsTr("本软件使用 Qt / PySide6（版权归各自的著作权人所有，详见其源码文件头部声明）。PySide6 / shiboken6 提供 LGPL-3.0、GPL-2.0、GPL-3.0 三种开源许可选项，本项目选择 LGPL-3.0 并按动态链接方式使用；Qt 库按 LGPL-3.0 使用。随包分发的 Qt/PySide6 共享库保持为独立可替换文件，可用接口兼容版本替换；完整许可证全文与源码获取方式见「开源许可声明」。")
                                color: HusTheme.Primary.colorTextQuaternary
                                font.pixelSize: 11
                                wrapMode: Text.WordWrap
                            }

                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 10
                                HusButton {
                                    focusPolicy: Qt.NoFocus
                                    sizeHint: "small"
                                    text: qsTr("GitHub 仓库")
                                    onClicked: Qt.openUrlExternally(root.githubUrl)
                                }
                                HusButton {
                                    focusPolicy: Qt.NoFocus
                                    sizeHint: "small"
                                    text: qsTr("查看日志")
                                    onClicked: backend.openLogFolder()
                                }
                                HusButton {
                                    objectName: "licenseNoticeButton"
                                    focusPolicy: Qt.NoFocus
                                    sizeHint: "small"
                                    text: qsTr("开源许可声明")
                                    onClicked: licenseDialog.open()
                                }
                                HusButton {
                                    objectName: "resetLocalDataButton"
                                    focusPolicy: Qt.NoFocus
                                    sizeHint: "small"
                                    text: qsTr("清空本地数据")
                                    onClicked: resetLocalDataDialog.open()
                                }
                                Item { Layout.fillWidth: true }
                            }
                        }
                    }
                }
            }
        }
    }

    // 清空本地数据：两步危险确认，逻辑与文案对齐「恢复出厂设置」。
    LModal {
        id: resetLocalDataDialog
        objectName: "resetLocalDataDialog"
        modal: true
        tone: "danger"
        colorIcon: root.dangerRed
        title: qsTr("清空本地数据")
        description: qsTr("将删除本机保存的全部 LibreLions 数据：配置档、设备名称、界面配色/语言、实验性与固件提示记录、日志和缓存。键盘本身的配置不会被修改；操作不可撤销，完成后应用会自动重启。继续？")

        footerDelegate: Item {
            height: resetLocalFooter.height

            Row {
                id: resetLocalFooter
                anchors.right: parent.right
                spacing: 10

                HusButton {
                    objectName: "resetLocalCancelButton"
                    focusPolicy: Qt.NoFocus
                    text: qsTr("取消")
                    type: HusButton.Type_Default
                    onClicked: resetLocalDataDialog.close()
                }

                HusButton {
                    id: resetLocalContinueButton
                    objectName: "resetLocalContinueButton"
                    focusPolicy: Qt.NoFocus
                    text: qsTr("继续")
                    type: HusButton.Type_Primary
                    colorText: "#ffffff"
                    colorBg: resetLocalContinueButton.active ? root.dangerRedActive
                             : (resetLocalContinueButton.hovered ? root.dangerRedHover : root.dangerRed)
                    borderBg: HusBorder { color: "transparent" }
                    onClicked: {
                        resetLocalDataDialog.closeForWork();
                        Qt.callLater(function() { finalResetLocalDataDialog.open(); });
                    }
                }
            }
        }
    }

    LModal {
        id: finalResetLocalDataDialog
        objectName: "finalResetLocalDataDialog"
        modal: true
        tone: "danger"
        colorIcon: root.dangerRed
        title: qsTr("二次确认")
        description: qsTr("本地配置档、日志、配色和提示记录将永久删除，无法恢复。确定清空并重启？")

        footerDelegate: Item {
            height: finalResetLocalFooter.height

            Row {
                id: finalResetLocalFooter
                anchors.right: parent.right
                spacing: 10

                HusButton {
                    objectName: "finalResetLocalCancelButton"
                    focusPolicy: Qt.NoFocus
                    text: qsTr("取消")
                    type: HusButton.Type_Default
                    onClicked: finalResetLocalDataDialog.close()
                }

                HusButton {
                    id: finalResetLocalContinueButton
                    objectName: "finalResetLocalContinueButton"
                    focusPolicy: Qt.NoFocus
                    text: qsTr("清空并重启")
                    type: HusButton.Type_Primary
                    colorText: "#ffffff"
                    colorBg: finalResetLocalContinueButton.active ? root.dangerRedActive
                             : (finalResetLocalContinueButton.hovered ? root.dangerRedHover : root.dangerRed)
                    borderBg: HusBorder { color: "transparent" }
                    onClicked: {
                        finalResetLocalDataDialog.closeForWork();
                        root.requestLocalDataReset();
                    }
                }
            }
        }
    }

    LModal {
        id: licenseDialog
        objectName: "licenseDialog"
        tone: "info"
        title: qsTr("开源许可声明")
        description: qsTr("LibreLions 使用了以下第三方开源项目，选择左侧条目可查看完整许可证文本。")
        confirmText: qsTr("关闭")
        cancelText: ""
        width: 940
        implicitWidth: 940
        onConfirm: close()

        // 打开时从 backend 读取（只读仓库文本，离线可用），并默认选中第一项。
        property var catalog: []
        property int selectedIndex: -1
        onAboutToShow: catalog = backend.licenseCatalog()

        bodyDelegate: RowLayout {
            id: licenseBody
            width: 880
            height: 520
            implicitHeight: 520
            spacing: 12
            // 当前已展示的条目下标；同一条目重复调用时跳过，避免把用户滚动位置拉回顶部。
            property int shownEntryIndex: -1

            function applyCatalog() {
                var items = licenseDialog.catalog || [];
                licenseModel.clear();
                for (var i = 0; i < items.length; ++i) {
                    var entry = items[i];
                    licenseModel.append({
                        "projectId": String(entry.id || ""),
                        "name": String(entry.name || ""),
                        "version": String(entry.version || ""),
                        "license": String(entry.license || ""),
                        "url": String(entry.url || ""),
                        "text": String(entry.text || "")
                    });
                }
                var target = items.length > 0 ? 0 : -1;
                // 每次打开都从第一项顶部重新展示（同一文本的不同条目也要复位滚动）。
                licenseBody.shownEntryIndex = -1;
                licenseDialog.selectedIndex = target;
                licenseList.currentIndex = target;
                licenseBody.showEntry(target);
            }

            function showEntry(index) {
                if (index < 0 || index >= licenseModel.count) {
                    licenseBody.shownEntryIndex = index;
                    licenseTextHost.showText("");
                    return;
                }
                var body = String(licenseModel.get(index).text || "");
                // 同一条目的重复调用（例如 applyCatalog 之后的二次触发）不重建查看器，
                // 保留用户已经滚动到的位置；不同条目即使文本完全相同也必须从顶部显示。
                if (index === licenseBody.shownEntryIndex && licenseTextHost.pendingText === body)
                    return;
                licenseBody.shownEntryIndex = index;
                licenseTextHost.showText(body);
            }

            function openContextMenu(mouseX, mouseY) {
                var textArea = licenseTextHost.currentTextArea;
                if (!textArea)
                    return;
                var selected = textArea.selectedText || "";
                var allSelected = textArea.length > 0
                        && selected.length === textArea.length;
                // 列表项：复制始终显示（无选中时置灰），已全选时不再显示「全选」。
                var items = [{
                    "key": "copy",
                    "label": qsTr("复制"),
                    "enabled": selected.length > 0
                }];
                if (!allSelected) {
                    items.push({
                        "key": "selectAll",
                        "label": qsTr("全选"),
                        "enabled": true
                    });
                }
                licenseContextMenu.initModel = items;
                // 先按估算尺寸定位；onOpened 内再按实际尺寸精确夹取到文本区内。
                var menuWidth = licenseContextMenu.defaultMenuWidth;
                var menuHeight = items.length > 1 ? 88 : 48;
                licenseContextMenu.x = Math.max(4, Math.min(mouseX,
                        licenseTextHost.width - menuWidth - 4));
                licenseContextMenu.y = Math.max(4, Math.min(mouseY,
                        licenseTextHost.height - menuHeight - 4));
                licenseContextMenu.open();
            }

            Connections {
                target: licenseDialog
                function onCatalogChanged() { licenseBody.applyCatalog(); }
                function onSelectedIndexChanged() {
                    licenseBody.showEntry(licenseDialog.selectedIndex);
                }
            }

            Rectangle {
                Layout.preferredWidth: 240
                Layout.fillHeight: true
                radius: 8
                color: HusTheme.Primary.colorFillQuaternary

                ListView {
                    id: licenseList
                    objectName: "licenseList"
                    anchors.fill: parent
                    anchors.margins: 6
                    clip: true
                    spacing: 2
                    boundsBehavior: Flickable.StopAtBounds
                    ScrollBar.vertical: ScrollBar {}
                    model: ListModel { id: licenseModel }
                    onCurrentIndexChanged: {
                        if (currentIndex >= 0 && currentIndex !== licenseDialog.selectedIndex)
                            licenseDialog.selectedIndex = currentIndex;
                    }

                    delegate: Rectangle {
                        id: licenseRow
                        required property int index
                        required property string name
                        required property string license

                        width: ListView.view.width
                        height: 54
                        radius: 6
                        color: licenseList.currentIndex === index
                               ? HusTheme.Primary.colorFillSecondary
                               : (licenseRowHover.hovered ? HusTheme.Primary.colorFillTertiary : "transparent")

                        HoverHandler {
                            id: licenseRowHover
                            cursorShape: Qt.PointingHandCursor
                        }

                        Rectangle {
                            visible: licenseList.currentIndex === index
                            width: 3
                            height: 18
                            radius: 2
                            anchors.left: parent.left
                            anchors.leftMargin: 5
                            anchors.verticalCenter: parent.verticalCenter
                            color: HusTheme.Primary.colorPrimary
                        }

                        Column {
                            anchors.left: parent.left
                            anchors.leftMargin: 18
                            anchors.right: parent.right
                            anchors.rightMargin: 8
                            anchors.verticalCenter: parent.verticalCenter
                            spacing: 3

                            HusText {
                                width: parent.width
                                text: licenseRow.name
                                font.pixelSize: 13
                                color: HusTheme.Primary.colorTextPrimary
                                elide: Text.ElideRight
                            }

                            HusText {
                                width: parent.width
                                text: licenseRow.license
                                font.pixelSize: 11
                                color: HusTheme.Primary.colorTextTertiary
                                elide: Text.ElideRight
                            }
                        }

                        MouseArea {
                            anchors.fill: parent
                            cursorShape: Qt.PointingHandCursor
                            onClicked: licenseList.currentIndex = licenseRow.index
                        }
                    }
                }
            }

            Item {
                id: licenseTextHost
                Layout.fillWidth: true
                Layout.fillHeight: true

                // 传给重建后的 HusTextArea 的初始文本。
                property string pendingText: ""
                // 重建期间显示小号「加载中…」占位；加载完成后淡入新文本。
                property bool loading: false
                // 查看器不透明度：切换时立刻置 0（占位期间不露出半透明文本），加载完成后 0→1 淡入。
                property real viewerOpacity: 0
                // 只有淡入阶段才允许 Behavior 动画；切换置 0 时瞬时完成。
                property bool fadeIn: false
                // 重建代次：快速连续切换时丢弃过期的 onLoaded 回调。
                property int loadGeneration: 0

                Behavior on viewerOpacity {
                    enabled: HusTheme.animationEnabled && licenseTextHost.fadeIn
                    NumberAnimation { duration: 160; easing.type: Easing.OutCubic }
                }

                readonly property var currentTextArea: licenseViewLoader.item
                                                      ? licenseViewLoader.item.textArea
                                                      : null

                // 每次切换条目都销毁并重建 HusTextArea：滚动/flick/渲染状态全部丢弃，
                // 新文本必然从顶部干净绘制，规避滚动态换 text 后白屏的 Qt 渲染问题。
                function showText(body) {
                    pendingText = body;
                    fadeIn = false;          // 先关动画开关
                    viewerOpacity = 0;       // 立刻隐藏新旧查看器，只留占位
                    loading = true;
                    loadGeneration += 1;
                    licenseViewLoader.active = false;
                    Qt.callLater(function() {
                        licenseViewLoader.active = true;
                    });
                }

                // 等新查看器完成布局后隐藏占位，并触发一次淡入。
                function finishLoading() {
                    fadeIn = true;
                    viewerOpacity = 1;
                    loading = false;
                }

                Loader {
                    id: licenseViewLoader
                    objectName: "licenseTextLoader"
                    anchors.fill: parent
                    active: true
                    // 占位期间为 0，加载完成后由 host.viewerOpacity 淡入到 1。
                    opacity: licenseTextHost.viewerOpacity
                    onLoaded: {
                        // 先让占位至少绘制一帧（长文本重建期间界面被阻塞），再启动淡入；
                        // 连续切换时用代次丢弃过期回调。
                        if (!licenseViewLoader.item)
                            return;
                        loadingFinishTimer.generation = licenseTextHost.loadGeneration;
                        loadingFinishTimer.restart();
                    }
                    sourceComponent: HusTextArea {
                        id: licenseTextView
                        objectName: "licenseTextArea"
                        readOnly: true
                        textFormat: TextEdit.PlainText
                        font.family: "Consolas"
                        font.pixelSize: 12
                        text: licenseTextHost.pendingText
                        // 亮色下选中文字反白，提高蓝/紫选区上的可读性；暗色保持主题默认选中文字色。
                        colorSelectedText: HusTheme.isDark
                                           ? licenseTextView.themeSource.colorTextSelected
                                           : "#ffffff"
                        // 边框始终使用主题灰色，hover/focus/选中文本时不再变为主色高亮。
                        borderBg: HusBorder {
                            color: HusTheme.Primary.colorBorder
                        }

                        Component.onCompleted: {
                            licenseTextView.textArea.wrapMode = TextEdit.Wrap;
                            // 右键菜单打开时保持选区可见（菜单是独立 Popup，会短暂让文本区失焦）。
                            licenseTextView.textArea.persistentSelection = true;
                        }
                    }
                }

                // 仅拦截右键；左键框选/滚轮滚动仍由 HusTextArea 正常处理。
                MouseArea {
                    objectName: "licenseTextMouseArea"
                    anchors.fill: parent
                    acceptedButtons: Qt.RightButton
                    cursorShape: Qt.IBeamCursor
                    onClicked: (mouse) => licenseBody.openContextMenu(mouse.x, mouse.y)
                }

                // 重建文本查看器期间的小号加载提示：无背景/无边框，只在文本区中间显示。
                Item {
                    id: licenseLoadingPlaceholder
                    objectName: "licenseLoadingPlaceholder"
                    anchors.fill: parent
                    visible: licenseTextHost.loading

                    Column {
                        anchors.centerIn: parent
                        spacing: 8
                        width: Math.max(loadingIcon.implicitWidth, loadingLabel.implicitWidth)

                        HusIconText {
                            id: loadingIcon
                            x: (parent.width - width) / 2
                            iconSource: HusIcon.LoadingOutlined
                            iconSize: 18
                            colorIcon: HusTheme.Primary.colorPrimary

                            NumberAnimation on rotation {
                                running: licenseLoadingPlaceholder.visible && HusTheme.animationEnabled
                                from: 0
                                to: 360
                                duration: 900
                                loops: Animation.Infinite
                            }
                        }

                        HusText {
                            id: loadingLabel
                            x: (parent.width - width) / 2
                            text: qsTr("加载中…")
                            font.pixelSize: 12
                            color: HusTheme.Primary.colorTextTertiary
                        }
                    }
                }

                // 占位最短展示时间：确保加载占位至少被绘制一帧后再淡入文本。
                Timer {
                    id: loadingFinishTimer
                    property int generation: -1
                    interval: 80
                    repeat: false
                    onTriggered: {
                        if (generation === licenseTextHost.loadGeneration)
                            licenseTextHost.finishLoading();
                    }
                }

                HusContextMenu {
                    id: licenseContextMenu
                    objectName: "licenseContextMenu"
                    parent: licenseTextHost
                    onClickMenu: (deep, key, keyPath, data) => {
                        var textArea = licenseTextHost.currentTextArea;
                        if (!textArea)
                            return;
                        if (key === "copy")
                            textArea.copy();
                        else if (key === "selectAll")
                            textArea.selectAll();
                    }
                    onOpened: {
                        // 跟随鼠标位置，同时保证菜单不越出右侧文本区（即弹窗内）。
                        var maxX = Math.max(4, parent.width - width - 4);
                        var maxY = Math.max(4, parent.height - height - 4);
                        x = Math.min(Math.max(4, x), maxX);
                        y = Math.min(Math.max(4, y), maxY);
                    }
                }
            }
        }
    }
}
