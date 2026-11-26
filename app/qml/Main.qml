import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic
import HuskarUI.Basic
import "pages"
import "components"

HusWindow {
    id: window
    width: 1400
    height: 880
    minimumWidth: 1120
    minimumHeight: 720
    visible: true
    title: "LibreLions · NANO68"
    color: HusTheme.Primary.colorBgBase
    property bool suppressPageTransition: false
    property bool settingsOpen: false
    property bool testOpen: false

    captionBar.visible: Qt.platform.os === "windows" || Qt.platform.os === "linux"
    captionBar.height: captionBar.visible ? 40 : 0
    captionBar.color: HusTheme.Primary.colorBgContainer
    captionBar.showWinIcon: false
    captionBar.showWinTitle: false
    captionBar.showThemeButton: true
    captionBar.showTopButton: false
    captionBar.themeCallback: () => {
        var mode = HusTheme.isDark ? HusTheme.Light : HusTheme.Dark;
        HusTheme.darkMode = mode;
        backend.saveThemeMode(mode);
    }

    captionBar.winNavButtonsDelegate: Component {
        Row {
            height: parent.height
            spacing: 8

            Item { width: 14; height: 1 }

            HusAvatar {
                size: 22
                anchors.verticalCenter: parent.verticalCenter
                iconSource: HusIcon.ThunderboltOutlined
                colorBg: HusTheme.Primary.colorPrimary
            }

            HusText {
                anchors.verticalCenter: parent.verticalCenter
                text: "LibreLions"
                font.bold: true
                font.pixelSize: 14
                color: HusTheme.Primary.colorTextPrimary
            }

            Rectangle {
                id: homeButton
                objectName: "captionHomeButton"
                visible: window.viewMode === "config" || window.settingsOpen || window.testOpen
                width: 58
                height: 30
                radius: 6
                anchors.verticalCenter: parent.verticalCenter
                color: captionHomeHover.hovered ? HusTheme.Primary.colorFillSecondary
                                                 : HusTheme.Primary.colorFillTertiary
                Behavior on color { ColorAnimation { duration: 100 } }

                HoverHandler {
                    id: captionHomeHover
                    cursorShape: Qt.PointingHandCursor
                }

                RowLayout {
                    anchors.centerIn: parent
                    spacing: 4
                    HusText {
                        text: "↶"
                        font.pixelSize: 14
                        color: HusTheme.Primary.colorTextSecondary
                    }
                    HusText {
                        text: "首页"
                        font.pixelSize: 12
                        color: HusTheme.Primary.colorTextSecondary
                    }
                }

                MouseArea {
                    anchors.fill: parent
                    cursorShape: Qt.PointingHandCursor
                    onClicked: {
                        if (window.testOpen)
                            window.closeTest();
                        else if (window.settingsOpen)
                            window.closeSettings();
                        else
                            window.leaveDevice();
                    }
                }

                Component.onCompleted: captionBar.addInteractionItem(homeButton)
            }

            Connections {
                target: captionBar
                function onWindowAgentChanged() {
                    captionBar.addInteractionItem(homeButton);
                }
            }

            Item { width: 10; height: 1 }
        }
    }

    property string currentKey: "remap"
    property int lightingTab: 0
    property int keysTab: 0
    readonly property bool inSubpage: (currentKey === "lighting" && lightingTab === 1)
                                      || (currentKey === "keys" && keysTab === 1)
    readonly property string subpageTitle: currentKey === "lighting" ? "自定义键灯"
                                          : (currentKey === "keys" ? "性能" : "")
    property string viewMode: "devices"
    property var dev: ({ ok: false })
    property bool initialLoading: true
    property string nameDraft: ""
    property var navItems: [
        { key: "remap", label: "改键", iconSource: HusIcon.IcoMoonKeyboard },
        { key: "lighting", label: "灯效", iconSource: HusIcon.BgColorsOutlined },
        { key: "keys", label: "行程", iconSource: HusIcon.ThunderboltOutlined },
        { key: "advanced", label: "高级键", iconSource: HusIcon.ExperimentOutlined },
        { key: "macro", label: "宏", iconSource: HusIcon.PlayCircleOutlined },
        { key: "calibration", label: "校准", iconSource: HusIcon.AimOutlined },
        { key: "config", label: "配置", iconSource: HusIcon.AppstoreOutlined }
    ]

    function showToast(text) {
        messenger.info(text);
    }

    function openDeviceRename() {
        window.nameDraft = backend.deviceName;
        nameDialog.open();
    }

    function enterDevice() {
        contentFadeIn.stop();
        suppressPageTransition = true;
        viewMode = "config";
        currentKey = "remap";
        lightingTab = 0;
        keysTab = 0;
        pageArea.opacity = 1;
        pageAreaSlide.y = 0;
        content.opacity = 0;
        contentFadeIn.restart();
        resetFocus();
        Qt.callLater(function() { window.suppressPageTransition = false; });
    }

    function leaveDevice() {
        if (viewMode !== "config")
            return;
        viewMode = "devices";
        content.opacity = 0;
        contentFadeIn.restart();
        resetFocus();
    }

    function openSettings() {
        if (testOpen)
            closeTest();
        if (settingsOpen)
            return;
        settingsPage.section = 0;
        settingsOpen = true;
        content.opacity = 0;
        contentFadeIn.restart();
        resetFocus();
    }

    function closeSettings() {
        if (!settingsOpen)
            return;
        settingsOpen = false;
        content.opacity = 0;
        contentFadeIn.restart();
        resetFocus();
    }

    function openTest() {
        if (settingsOpen)
            closeSettings();
        if (testOpen)
            return;
        testOpen = true;
        content.opacity = 0;
        contentFadeIn.restart();
        resetFocus();
    }

    function closeTest() {
        if (!testOpen)
            return;
        testOpen = false;
        content.opacity = 0;
        contentFadeIn.restart();
        resetFocus();
    }

    function syncHomePolling() {
        backend.setHomePolling(viewMode === "devices" && !window.dev.ok);
    }

    function resetFocus() {
        Qt.callLater(function() { content.forceActiveFocus(); });
    }

    onViewModeChanged: {
        syncHomePolling();
        resetFocus();
    }
    onCurrentKeyChanged: resetFocus()
    onLightingTabChanged: resetFocus()
    onKeysTabChanged: resetFocus()

    Connections {
        target: backend
        function onUpdated() {
            window.dev = backend.current();
            window.syncHomePolling();
        }
        function onDeviceLost() {
            if (window.viewMode === "config") {
                window.showToast("设备已断开");
                window.leaveDevice();
            }
        }
    }

    NumberAnimation {
        id: contentFadeIn
        target: content
        property: "opacity"
        from: 0
        to: 1
        duration: HusTheme.animationEnabled ? 120 : 0
        easing.type: Easing.OutCubic
    }

    BottomMessage {
        id: messenger
        anchors.fill: parent
        z: 20000
    }

    Connections {
        target: backend
        function onMessageChanged() {
            if (backend.message.length > 0)
                window.showToast(backend.message);
        }
    }

    Timer {
        id: initialLoadTimer
        interval: 60
        running: true
        repeat: false
        onTriggered: {
            window.dev = backend.refresh();
            window.initialLoading = false;
            window.syncHomePolling();
        }
    }

    function pageIndex(key) {
        switch (key) {
        case "lighting": return lightingTab === 1 ? 1 : 0;
        case "remap": return 2;
        case "keys": return keysTab === 1 ? 4 : 3;
        case "advanced": return 5;
        case "macro": return 6;
        case "calibration": return 7;
        case "config": return 8;
        }
        return 0;
    }

    function pageTitle(key) {
        switch (key) {
        case "lighting": return "灯效";
        case "remap": return "改键";
        case "keys": return "行程";
        case "advanced": return "高级键";
        case "macro": return "宏";
        case "calibration": return "校准";
        case "config": return "配置";
        }
        return "";
    }

    function playPageTransition() {
        if (!pageArea || !pageTransition || suppressPageTransition)
            return;
        pageArea.opacity = 0;
        pageAreaSlide.y = 8;
        pageTransition.restart();
    }


    Item {
        id: content
        objectName: "contentRoot"
        focus: true
        anchors.top: window.captionBar.bottom
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom

        DeviceLanding {
            id: landingView
            objectName: "landingView"
            anchors.fill: parent
            visible: window.viewMode === "devices"
            dev: window.dev
            onEnterRequested: window.enterDevice()
            onSettingsRequested: window.openSettings()
            onTestRequested: window.openTest()
        }

        RowLayout {
            id: configView
            anchors.fill: parent
            visible: window.viewMode === "config"
            spacing: 0

            Item {
                Layout.preferredWidth: 240
                Layout.fillHeight: true

                Rectangle {
                    anchors.fill: parent
                    color: HusTheme.Primary.colorBgContainer
                }

                ColumnLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 20
                    anchors.rightMargin: 14
                    anchors.topMargin: 16
                    anchors.bottomMargin: 12
                    spacing: 10

                    Rectangle {
                        Layout.fillWidth: true
                        Layout.preferredHeight: 64
                        radius: 10
                        color: HusTheme.Primary.colorFillQuaternary

                        MouseArea {
                            anchors.fill: parent
                            cursorShape: Qt.PointingHandCursor
                            onClicked: window.openDeviceRename()
                        }

                        RowLayout {
                            anchors.fill: parent
                            anchors.leftMargin: 12
                            anchors.rightMargin: 12
                            spacing: 10

                            HusIconText {
                                iconSource: HusIcon.IcoMoonKeyboard
                                iconSize: 20
                                color: HusTheme.Primary.colorPrimary
                                Layout.alignment: Qt.AlignVCenter
                            }

                            ColumnLayout {
                                spacing: 2
                                Layout.fillWidth: true
                                HusText {
                                    Layout.fillWidth: true
                                    elide: Text.ElideRight
                                    text: backend.deviceName
                                    font.bold: true
                                    font.pixelSize: 13
                                    color: HusTheme.Primary.colorTextPrimary
                                }
                                HusText {
                                    text: window.dev.ok ? ("已连接 · 固件 " + window.dev.version) : "未连接"
                                    font.pixelSize: 10
                                    color: HusTheme.Primary.colorTextTertiary
                                }
                            }
                        }
                    }

                    HusText {
                        Layout.leftMargin: 8
                        text: "键盘配置"
                        font.pixelSize: 11
                        color: HusTheme.Primary.colorTextQuaternary
                    }

                    ListView {
                        id: navList
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        clip: true
                        spacing: 2
                        boundsBehavior: Flickable.StopAtBounds
                        model: window.navItems
                        ScrollBar.vertical: ScrollBar {}

                        delegate: Item {
                            id: navItem
                            width: ListView.view.width
                            height: 42
                            readonly property bool active: window.currentKey === modelData.key

                            HoverHandler { id: navHover; cursorShape: Qt.PointingHandCursor }

                            Rectangle {
                                anchors.fill: parent
                                radius: 8
                                color: navItem.active ? HusTheme.Primary.colorFillSecondary
                                                      : (navHover.hovered ? HusTheme.Primary.colorFillTertiary
                                                                          : "transparent")
                                Behavior on color { ColorAnimation { duration: 100 } }
                            }

                            Rectangle {
                                visible: navItem.active
                                width: 3
                                height: 18
                                radius: 2
                                anchors.left: parent.left
                                anchors.leftMargin: 5
                                anchors.verticalCenter: parent.verticalCenter
                                color: HusTheme.Primary.colorPrimary
                            }

                            HusText {
                                x: 17
                                anchors.verticalCenter: parent.verticalCenter
                                text: String.fromCharCode(modelData.iconSource)
                                font.family: "HuskarUI-Icons"
                                font.pixelSize: 17
                                color: HusTheme.Primary.colorTextPrimary
                            }

                            HusText {
                                x: 44
                                anchors.verticalCenter: parent.verticalCenter
                                text: modelData.label
                                font.pixelSize: 14
                                color: HusTheme.Primary.colorTextPrimary
                            }

                            MouseArea {
                                anchors.fill: parent
                                cursorShape: Qt.PointingHandCursor
                                onClicked: {
                                    window.currentKey = modelData.key;
                                    if (modelData.key === "lighting") window.lightingTab = 0;
                                    if (modelData.key === "keys") window.keysTab = 0;
                                    window.resetFocus();
                                }
                            }
                        }
                    }
                }
            }

            Item {
                id: pageArea
                objectName: "pageArea"
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                opacity: 1
                transform: Translate { id: pageAreaSlide; y: 0 }

                ColumnLayout {
                    anchors.fill: parent
                    spacing: 0

                RowLayout {
                    Layout.fillWidth: true
                    Layout.leftMargin: 20
                    Layout.rightMargin: 20
                    Layout.topMargin: 14
                    spacing: 12

                    HusText {
                        id: breadcrumbParent
                        objectName: "breadcrumbParent"
                        text: window.pageTitle(window.currentKey)
                        font.bold: !window.inSubpage
                        font.pixelSize: HusTheme.Primary.fontPrimarySizeHeading3
                        color: window.inSubpage ? HusTheme.Primary.colorTextTertiary
                                                : HusTheme.Primary.colorTextPrimary

                        HoverHandler {
                            enabled: window.inSubpage
                            cursorShape: window.inSubpage ? Qt.PointingHandCursor : Qt.ArrowCursor
                        }

                        MouseArea {
                            anchors.fill: parent
                            enabled: window.inSubpage
                            cursorShape: Qt.PointingHandCursor
                            onClicked: {
                                if (window.currentKey === "lighting") window.lightingTab = 0;
                                else if (window.currentKey === "keys") window.keysTab = 0;
                            }
                        }
                    }

                    HusText {
                        visible: window.inSubpage
                        text: "›"
                        color: HusTheme.Primary.colorTextTertiary
                        font.pixelSize: HusTheme.Primary.fontPrimarySizeHeading3
                        Layout.alignment: Qt.AlignVCenter
                    }

                    HusText {
                        visible: window.inSubpage
                        text: window.subpageTitle
                        font.bold: true
                        font.pixelSize: HusTheme.Primary.fontPrimarySizeHeading3
                        color: HusTheme.Primary.colorTextPrimary
                        Layout.alignment: Qt.AlignVCenter
                    }

                    Item { Layout.fillWidth: true }

                    HusButton {
                        focusPolicy: Qt.NoFocus
                        text: "刷新"
                        onClicked: window.dev = backend.refresh()
                    }
                }

                Item {
                    id: pageHost
                    objectName: "pageHost"
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    Layout.topMargin: 10
                    clip: true

                    ParallelAnimation {
                        id: pageTransition
                        NumberAnimation {
                            target: pageArea
                            property: "opacity"
                            from: 0
                            to: 1
                            duration: HusTheme.animationEnabled ? 180 : 0
                            easing.type: Easing.OutCubic
                        }
                        NumberAnimation {
                            target: pageAreaSlide
                            property: "y"
                            from: 8
                            to: 0
                            duration: HusTheme.animationEnabled ? 220 : 0
                            easing.type: Easing.OutCubic
                        }
                    }

                    StackLayout {
                    anchors.fill: parent
                    currentIndex: window.pageIndex(window.currentKey)
                    onCurrentIndexChanged: if (!window.suppressPageTransition) window.playPageTransition()

                    LightingPage { dev: window.dev; onPerkeyRequested: window.lightingTab = 1 }
                    PerKeyPage { dev: window.dev }
                    RemapPage { dev: window.dev }
                    KeysPage { dev: window.dev; onPerformanceRequested: window.keysTab = 1 }
                    PerformancePage { dev: window.dev }
                    AdvancedPage { dev: window.dev }
                    MacroPage { dev: window.dev }
                    CalibrationPage { dev: window.dev }
                    ConfigPage { dev: window.dev }
                    }
                }
                }
            }
        }

        SettingsPage {
            id: settingsPage
            anchors.fill: parent
            visible: window.settingsOpen
            z: 100
            onCloseRequested: window.closeSettings()
            onSectionEntered: window.resetFocus()
        }

        TestPage {
            id: testPage
            anchors.fill: parent
            visible: window.testOpen
            z: 100
            dev: window.dev
            onCloseRequested: window.closeTest()
        }
    }

    HusModal {
        id: nameDialog
        objectName: "nameDialog"
        modal: true
        title: "设备名称"
        confirmText: "保存"
        cancelText: "取消"
        onConfirm: {
            var r = backend.renameDevice(window.nameDraft);
            if (r && r.ok === true) close();
            else if (r && r.message) window.showToast(r.message);
        }
        onCancel: close()


        bodyDelegate: ColumnLayout {
            width: 360
            spacing: 10

            HusText {
                text: "自定义名称会显示在侧栏设备卡和主页设备卡上。"
                color: HusTheme.Primary.colorTextTertiary
                font.pixelSize: 12
                wrapMode: Text.WordWrap
                Layout.fillWidth: true
            }

            HusInput {
                id: nameInput
                objectName: "nameInput"
                Layout.fillWidth: true
                placeholderText: "输入设备名称"
                onTextChanged: window.nameDraft = text
            }

            Timer {
                interval: 40
                running: nameDialog.visible
                repeat: false
                onTriggered: {
                    nameInput.text = backend.deviceName;
                    window.nameDraft = backend.deviceName;
                }
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: 8
                HusButton {
                    focusPolicy: Qt.NoFocus
                    text: "恢复默认名称"
                    sizeHint: "small"
                    onClicked: {
                        backend.resetDeviceName();
                        nameInput.text = backend.deviceName;
                        window.nameDraft = backend.deviceName;
                    }
                }
                Item { Layout.fillWidth: true }
                HusText {
                    text: "默认：MADLIONS Nano 68"
                    color: HusTheme.Primary.colorTextQuaternary
                    font.pixelSize: 10
                }
            }

            HusText {
                Layout.fillWidth: true
                elide: Text.ElideRight
                text: "设备标识：" + (backend.deviceId || "未连接")
                color: HusTheme.Primary.colorTextQuaternary
                font.pixelSize: 10
            }
        }
    }

    BusyOverlay {
        objectName: "busyOverlay"
        anchors.fill: parent
        forceVisible: window.initialLoading
        textOverride: window.initialLoading ? "正在读取设备配置…" : ""
    }
}
