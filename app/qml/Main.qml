import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic
import HuskarUI.Basic
import HuskarUI.Impl
import "pages"
import "components"

HusWindow {
    id: window
    width: 1400
    height: 880
    minimumWidth: 1120
    minimumHeight: 720
    visible: true
    readonly property string windowTitleSuffix: {
        if (settingsOpen)
            return qsTr("软件设置")
        if (testOpen)
            return qsTr("键盘测试")
        if (viewMode === "config")
            return pageTitle(currentKey)
        return ""
    }
    // Windows already appends " - <app name>" in the taskbar for non-home
    // windows, so keep just the page name here to avoid "LibreLions • 改键 - LibreLions".
    title: window.windowTitleSuffix ? window.windowTitleSuffix : "LibreLions"
    color: HusTheme.Primary.colorBgBase
    property bool suppressPageTransition: false
    property bool settingsOpen: false
    property bool testOpen: false
    // 未保存修改被拦截时，记录用户本来要去的目标（JS action）。
    property var pendingNavigationAction: null
    // 防重复点击「保存并离开」：写入进行中/已触发后置位。
    property bool savingGuard: false
    // 主题/配色切换会触发 HuskarUI 重新生成大量主题数据，主线程会卡一下；
    // 先显示一个无转圈的「应用中…」遮罩，再把重活放到下一拍执行。
    property bool applyingAppearance: false
    property var pendingAppearanceAction: null

    captionBar.visible: Qt.platform.os === "windows" || Qt.platform.os === "linux"
    captionBar.height: captionBar.visible ? 40 : 0
    captionBar.color: HusTheme.Primary.colorBgContainer
    captionBar.showWinIcon: false
    captionBar.showWinTitle: false
    captionBar.showThemeButton: true
    captionBar.showTopButton: false
    captionBar.themeCallback: () => {
        window.applyAppearance(function() {
            var mode = HusTheme.isDark ? HusTheme.Light : HusTheme.Dark;
            HusTheme.darkMode = mode;
            backend.saveThemeMode(mode);
        });
    }

    captionBar.winNavButtonsDelegate: Component {
        Row {
            height: parent.height
            spacing: 8

            Item { width: 14; height: 1 }

            Image {
                width: 28
                height: 28
                anchors.verticalCenter: parent.verticalCenter
                anchors.verticalCenterOffset: 6
                source: Qt.resolvedUrl("../../assets/app-icon.png")
                sourceSize: Qt.size(56, 56)
                fillMode: Image.PreserveAspectFit
                smooth: true
                mipmap: true
            }

            HusText {
                anchors.verticalCenter: parent.verticalCenter
                anchors.verticalCenterOffset: 6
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
                anchors.verticalCenterOffset: 6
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
                        text: qsTr("首页")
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
                            window.requestGuardedNavigation(function() { window.leaveDevice(); });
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

    // Keep the theme button on the same 2px-lower baseline as the other controls.
    captionBar.winPresetButtonsDelegate: Component {
        Row {
            id: captionPresetRow
            height: parent.height
            layoutDirection: captionBar.mirrored ? Qt.RightToLeft : Qt.LeftToRight

            function registerThemeButton() {
                captionBar.addInteractionItem(captionThemeButton);
            }

            Component.onCompleted: registerThemeButton()
            Connections {
                target: captionBar
                function onWindowAgentChanged() { captionPresetRow.registerThemeButton(); }
            }

            HusCaptionButton {
                id: captionThemeButton
                height: parent.height
                visible: captionBar.showThemeButton
                noDisabledState: true
                iconSource: HusTheme.isDark ? HusIcon.MoonOutlined : HusIcon.SunOutlined
                iconSize: 14
                topPadding: 10
                contentDescription: qsTr("明暗主题切换")
                onClicked: captionBar.themeCallback()
            }
        }
    }
    // Move the three caption buttons slightly inward: the stock delegate puts
    // the close button flush against the right edge.  The final 8px item is a
    // hit-area extension, not a layout spacer for the × itself.

    captionBar.winButtonsDelegate: Component {
        Row {
            id: captionButtonsRow
            height: parent.height
            layoutDirection: captionBar.mirrored ? Qt.RightToLeft : Qt.LeftToRight

            function registerSystemButtons() {
                if (!captionBar.windowAgent)
                    return;
                captionBar.windowAgent.setSystemButton(HusWindowAgent.Minimize, captionMinButton);
                captionBar.windowAgent.setSystemButton(HusWindowAgent.Maximize, captionMaxButton);
                captionBar.windowAgent.setSystemButton(HusWindowAgent.Close, captionCloseButton);
            }

            Component.onCompleted: registerSystemButtons()
            Connections {
                target: captionBar
                function onWindowAgentChanged() { captionButtonsRow.registerSystemButtons(); }
            }

            HusCaptionButton {
                id: captionMinButton
                height: parent.height
                visible: captionBar.showMinimizeButton
                noDisabledState: true
                iconSource: HusIcon.LineOutlined
                iconSize: 14
                topPadding: 10
                contentDescription: qsTr("最小化")
                onClicked: captionBar.minimizeCallback()
            }

            HusCaptionButton {
                id: captionMaxButton
                height: parent.height
                visible: captionBar.showMaximizeButton
                noDisabledState: true
                iconSize: 14
                topPadding: 10
                contentDescription: qsTr("最大化")
                onClicked: captionBar.maximizeCallback()
                contentItem: HusIconText {
                    iconSource: HusIcon.SwitcherTwotonePath3
                    iconSize: 14
                    colorIcon: captionMaxButton.colorIcon
                    verticalAlignment: Text.AlignVCenter
                }
            }

            HusCaptionButton {
                id: captionCloseButton
                height: parent.height
                visible: captionBar.showCloseButton
                noDisabledState: true
                iconSource: HusIcon.CloseOutlined
                iconSize: 14
                topPadding: 10
                isError: true
                contentDescription: qsTr("关闭")
                onClicked: captionBar.closeCallback()
            }

            // Extend only the close-button hit area to the window edge; the
            // visual × stays exactly where it was.
            Item {
                id: captionCloseEdgeHit
                objectName: "captionCloseEdgeHit"
                width: 8
                height: parent.height

                Component.onCompleted: captionBar.addInteractionItem(captionCloseEdgeHit)
                Connections {
                    target: captionBar
                    function onWindowAgentChanged() { captionBar.addInteractionItem(captionCloseEdgeHit); }
                }

                HoverHandler { id: captionCloseEdgeHover; cursorShape: Qt.ArrowCursor }
                Rectangle {
                    anchors.fill: parent
                    color: captionBar.themeSource.colorErrorBgHover
                    visible: captionCloseEdgeHover.hovered
                }
                MouseArea {
                    anchors.fill: parent
                    acceptedButtons: Qt.LeftButton
                    onClicked: captionBar.closeCallback()
                }
            }
        }
    }
    property string currentKey: "remap"
    property int lightingTab: 0
    property int keysTab: 0
    readonly property bool inSubpage: (currentKey === "lighting" && lightingTab === 1)
                                      || (currentKey === "keys" && keysTab === 1)
    readonly property string subpageTitle: currentKey === "lighting" ? qsTr("自定义键灯")
                                          : (currentKey === "keys" ? qsTr("性能") : "")
    property string viewMode: "devices"
    // Canonical-only shell: no flat dev compatibility map is kept here.
    property var canonical: backend.canonicalState

    function deviceReady() {
        var status = window.canonical ? window.canonical.status : null;
        return !!(status && status.ok === true);
    }
    property bool initialLoading: true
    property string nameDraft: ""
    // cap：该导航项需要的 HAL 能力键（DeviceCapabilities，可带点号细分）。
    // NANO68 全部为 true，导航与旧版完全一致；旧后端没有 dev.capabilities
    // 时 capabilityEnabled() 也返回 true，保持“全部显示”的兼容行为。
    property var navItems: [
        { key: "remap", label: qsTr("改键"), iconSource: HusIcon.IcoMoonKeyboard, cap: "remap" },
        { key: "lighting", label: qsTr("灯效"), iconSource: HusIcon.BgColorsOutlined, cap: "lighting" },
        { key: "keys", label: qsTr("行程"), iconSource: HusIcon.ThunderboltOutlined, cap: "travel" },
        { key: "advanced", label: qsTr("高级键"), iconSource: HusIcon.ExperimentOutlined, cap: "advanced" },
        { key: "macro", label: qsTr("宏"), iconSource: HusIcon.PlayCircleOutlined, cap: "macros" },
        { key: "calibration", label: qsTr("校准"), iconSource: HusIcon.AimOutlined, cap: "calibration" },
        { key: "config", label: qsTr("配置"), iconSource: HusIcon.AppstoreOutlined, cap: "profiles" }
    ]

    // 能力门控：caps 缺失（旧后端/未连接）时不算“不支持”，保持全部可见。
    // 细分键缺失时回退到粗粒度能力（例如 lighting.perkey -> lighting）。
    function capabilityEnabled(capKey) {
        var caps = window.canonical ? window.canonical.capabilities : null;
        if (!caps || typeof caps !== "object")
            return true;
        var value = caps[capKey];
        if (value === undefined && typeof capKey === "string" && capKey.indexOf(".") > 0)
            value = caps[capKey.split(".")[0]];
        if (value === undefined)
            return true;
        return value === true;
    }

    // 过滤后的导航模型：只在可见项真正变化时替换数组，避免每次 dev 刷新
    // （updated 信号）都重置 ListView；NANO68 全能力下数组内容恒等于 navItems，
    // 因此与旧版视觉完全一致。
    property var navItemsVisible: []
    readonly property var visibleNavItems: navItemsVisible

    function refreshVisibleNavItems() {
        var next = [];
        for (var i = 0; i < navItems.length; i++) {
            if (capabilityEnabled(navItems[i].cap))
                next.push(navItems[i]);
        }
        var same = next.length === navItemsVisible.length;
        if (same) {
            for (var j = 0; j < next.length; j++) {
                if (next[j].key !== navItemsVisible[j].key) {
                    same = false;
                    break;
                }
            }
        }
        if (!same)
            navItemsVisible = next;
    }

    Component.onCompleted: refreshVisibleNavItems()
    onCanonicalChanged: refreshVisibleNavItems()

    function navCapability(key) {
        for (var i = 0; i < navItems.length; i++) {
            if (navItems[i].key === key)
                return navItems[i].cap;
        }
        return "";
    }

    function firstVisibleNavKey() {
        return visibleNavItems.length > 0 ? visibleNavItems[0].key : "config";
    }

    // 当前页不可用（切换设备后能力变少）时回退到第一个可见项；NANO68 全能力
    // 下 capabilityEnabled 恒 true，这个函数是 no-op，视觉不变。
    function ensureCurrentPageVisible() {
        if (window.viewMode !== "config")
            return;
        if (window.capabilityEnabled(window.navCapability(window.currentKey)))
            return;
        var fallback = window.firstVisibleNavKey();
        if (window.currentKey !== fallback)
            window.currentKey = fallback;
    }

    onVisibleNavItemsChanged: Qt.callLater(function() { window.ensureCurrentPageVisible(); })

    function showToast(text) {
        messenger.info(text);
    }

    // 在「应用中…」遮罩下执行会重算主题的操作：先让遮罩绘制出来，再执行动作，
    // 动作返回后等一帧再关闭遮罩；期间重复调用直接忽略，避免叠加。
    function applyAppearance(action) {
        if (typeof action !== "function" || window.applyingAppearance)
            return;
        window.applyingAppearance = true;
        window.pendingAppearanceAction = action;
        appearanceStartTimer.restart();
    }

    // ---------------- 未保存修改统一拦截 ----------------
    // 当前可见、需要做未保存保护的页面；灯效子页/性能子页等不参与。
    function activeUnsavedPage() {
        if (window.viewMode !== "config" || window.settingsOpen || window.testOpen)
            return null;
        if (window.currentKey === "lighting" && window.lightingTab === 0)
            return lightingPage;
        if (window.currentKey === "macro")
            return macroPage;
        return null;
    }

    // 任何会带离当前页面的入口都走这里：dirty 时记录目标 action 并弹窗，否则直接执行。
    function requestGuardedNavigation(action) {
        if (typeof action !== "function")
            return;
        if (unsavedDialog.visible)
            return;
        var page = window.activeUnsavedPage();
        if (!page || page.dirty !== true) {
            action();
            return;
        }
        // 例如宏页正在实时录制：先停止录制再弹窗，避免弹窗期间按键继续追加步骤。
        if (page.prepareLeave)
            page.prepareLeave();
        window.pendingNavigationAction = action;
        unsavedDialog.open();
    }

    // 「留在此页」：关闭对话框，保留修改，不执行任何跳转。
    function stayOnUnsavedPage() {
        window.pendingNavigationAction = null;
        unsavedDialog.close();
    }

    // 「放弃并离开」：丢弃本页未保存修改，然后执行记录的跳转目标。
    function discardUnsavedAndNavigate() {
        var action = window.pendingNavigationAction;
        window.pendingNavigationAction = null;
        var page = window.activeUnsavedPage();
        if (page && page.discardPending)
            page.discardPending();
        unsavedDialog.close();
        if (action)
            Qt.callLater(action);
    }

    // 「保存并离开」：写入成功才执行记录的跳转目标；失败留在本页并保留未保存状态。
    function saveUnsavedAndNavigate() {
        // 防重复点击：无待执行目标或已有保存流程在跑时直接忽略。
        if (window.savingGuard || window.pendingNavigationAction === null)
            return;
        var action = window.pendingNavigationAction;
        window.pendingNavigationAction = null;
        var page = window.activeUnsavedPage();
        window.savingGuard = true;
        // 先立即关闭弹窗（无动画）再让出事件循环开始写入：
        // 否则「正在保存」全局忙碌遮罩会与弹窗同屏重叠。
        unsavedDialog.closeForWork();
        Qt.callLater(function() {
            var ok = false;
            try {
                if (page && page.savePending)
                    ok = page.savePending() === true;
            } finally {
                window.savingGuard = false;
            }
            if (ok) {
                if (action)
                    Qt.callLater(action);
            } else if (!backend.message || backend.message.length === 0) {
                // 具体失败原因由 backend.message 的现有 toast 展示。
                window.showToast(qsTr("写入失败，配置未保存"));
            }
        });
    }

    function openDeviceRename() {
        window.nameDraft = backend.deviceName;
        nameDialog.open();
    }

    function enterDevice() {
        // 多设备：DeviceLanding 已确认 selectDevice 成功（或本来就是 active）后才进入。
        // active 状态由 backend.updated -> canonical 绑定同步；不再复制 flat dev。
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
        // 回到首页时重新枚举设备，避免错过热插拔；refreshDevices 非破坏性，
        // 设备忙碌时后端只返回缓存，不会打断进行中的读写。
        if (typeof backend.refreshDevices === "function")
            backend.refreshDevices();
    }

    // 顶部刷新：新后端走后台读（不冻界面），旧后端退化为同步 refresh()。
    // 成功提示/失败原因由 backend.message 统一 toast；这里只提示请求被拒。
    function refreshActiveDevice() {
        if (typeof backend.refreshAsync === "function") {
            var pending = null;
            try {
                pending = backend.refreshAsync();
            } catch (err) {
                pending = null;
            }
            if (pending && pending.ok !== true && pending.message)
                window.showToast(pending.message);
            return;
        }
        backend.refresh();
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
        backend.setHomePolling(viewMode === "devices" && !window.deviceReady());
    }

    function resetFocus() {
        Qt.callLater(function() { content.forceActiveFocus(); });
    }

    onViewModeChanged: {
        syncHomePolling();
        resetFocus();
    }
    onCurrentKeyChanged: {
        resetFocus();
        // 允许程序化切换 currentKey（设备能力变化/首页进入）；不可见时回退。
        Qt.callLater(function() { window.ensureCurrentPageVisible(); });
    }
    onLightingTabChanged: resetFocus()
    onKeysTabChanged: resetFocus()

    Connections {
        target: backend
        function onUpdated() {
            window.syncHomePolling();
        }
        function onDeviceLost() {
            // 设备没了：不弹未保存对话框，直接丢弃页面状态并回首页。
            if (unsavedDialog.visible) {
                window.pendingNavigationAction = null;
                unsavedDialog.close();
            }
            if (window.viewMode === "config") {
                window.showToast(qsTr("设备已断开"));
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
            backend.refresh();
            // 启动时枚举设备，首页多卡片依赖 backend.devices；旧后端没有该槽时静默跳过。
            if (typeof backend.refreshDevices === "function")
                backend.refreshDevices();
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
        case "lighting": return qsTr("灯效");
        case "remap": return qsTr("改键");
        case "keys": return qsTr("行程");
        case "advanced": return qsTr("高级键");
        case "macro": return qsTr("宏");
        case "calibration": return qsTr("校准");
        case "config": return qsTr("配置");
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
            // 设置/测试层打开时主页不可交互，避免底层卡片 hover 光标穿透。
            enabled: !window.settingsOpen && !window.testOpen
            canonical: backend.canonicalState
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
                                    text: {
                                        var status = window.canonical ? window.canonical.status : null;
                                        return (status && status.ok === true)
                                               ? (qsTr("已连接 · 固件 ") + status.version)
                                               : qsTr("未连接");
                                    }
                                    font.pixelSize: 10
                                    color: HusTheme.Primary.colorTextTertiary
                                }
                            }
                        }
                    }

                    HusText {
                        Layout.leftMargin: 8
                        text: qsTr("键盘配置")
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
                        model: window.visibleNavItems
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
                                    var key = modelData.key;
                                    if (key === window.currentKey) {
                                        // 点击当前页不算跳转，不做未保存拦截。
                                        if (key === "lighting") window.lightingTab = 0;
                                        if (key === "keys") window.keysTab = 0;
                                        window.resetFocus();
                                        return;
                                    }
                                    window.requestGuardedNavigation(function() {
                                        window.currentKey = key;
                                        if (key === "lighting") window.lightingTab = 0;
                                        if (key === "keys") window.keysTab = 0;
                                        window.resetFocus();
                                    });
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
                                if (window.currentKey === "lighting")
                                    window.requestGuardedNavigation(function() { window.lightingTab = 0; });
                                else if (window.currentKey === "keys")
                                    window.requestGuardedNavigation(function() { window.keysTab = 0; });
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
                        text: qsTr("刷新")
                        onClicked: window.refreshActiveDevice()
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

                    LightingPage {
                        id: lightingPage
                        objectName: "lightingPage"
                        canonical: backend.canonicalState
                        onPerkeyRequested: window.requestGuardedNavigation(function() { window.lightingTab = 1; })
                    }
                    PerKeyPage {
                        canonical: backend.canonicalState
                    }
                    RemapPage {
                        objectName: "remapPage"
                        canonical: backend.canonicalState
                    }
                    KeysPage {
                        objectName: "keysPage"
                        canonical: backend.canonicalState
                        onPerformanceRequested: window.keysTab = 1
                    }
                    PerformancePage {
                        canonical: backend.canonicalState
                    }
                    AdvancedPage {
                        objectName: "advancedPage"
                        canonical: backend.canonicalState
                    }
                    MacroPage {
                        id: macroPage
                        objectName: "macroPage"
                        canonical: backend.canonicalState
                        onGuardNavigationRequested: (action) => window.requestGuardedNavigation(action)
                    }
                    CalibrationPage {
                        canonical: backend.canonicalState
                    }
                    ConfigPage {
                        objectName: "configPage"
                        canonical: backend.canonicalState
                    }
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
            canonical: backend.canonicalState
            onCloseRequested: window.closeTest()
        }
    }

    LModal {
        id: nameDialog
        objectName: "nameDialog"
        modal: true
        tone: "none"
        title: qsTr("设备名称")
        description: qsTr("自定义名称会显示在侧栏设备卡和主页设备卡上。")
        confirmText: qsTr("保存")
        cancelText: qsTr("取消")
        onConfirm: {
            var r = backend.renameDevice(window.nameDraft);
            if (r && r.ok === true) close();
            else if (r && r.message) window.showToast(r.message);
        }
        onCancel: close()

        bodyDelegate: ColumnLayout {
            width: 360
            spacing: 10

            HusInput {
                id: nameInput
                objectName: "nameInput"
                Layout.fillWidth: true
                placeholderText: qsTr("输入设备名称")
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
                    text: qsTr("恢复默认名称")
                    sizeHint: "small"
                    onClicked: {
                        backend.resetDeviceName();
                        nameInput.text = backend.deviceName;
                        window.nameDraft = backend.deviceName;
                    }
                }
                Item { Layout.fillWidth: true }
                HusText {
                    text: qsTr("默认：MADLIONS Nano 68")
                    color: HusTheme.Primary.colorTextQuaternary
                    font.pixelSize: 10
                }
            }

            HusText {
                Layout.fillWidth: true
                elide: Text.ElideRight
                text: qsTr("设备标识：") + (backend.deviceId || qsTr("未连接"))
                color: HusTheme.Primary.colorTextQuaternary
                font.pixelSize: 10
            }
        }
    }

    LModal {
        id: unsavedDialog
        objectName: "unsavedGuardDialog"
        modal: true
        closable: true
        maskClosable: true
        tone: "warning"
        title: qsTr("配置未保存")
        description: qsTr("当前页面有未写入设备的修改。可保存修改后离开，也可以放弃这些修改直接离开。")
        cancelText: qsTr("留在此页")
        extraText: qsTr("放弃并离开")
        confirmText: qsTr("保存并离开")
        cancelObjectName: "unsavedStayButton"
        extraObjectName: "unsavedDiscardButton"
        confirmObjectName: "unsavedSaveButton"
        buttonsEnabled: !window.savingGuard

        // Esc / 点击遮罩 / 右上角关闭都等同于「留在此页」：保留修改，不执行跳转。
        onClosed: window.pendingNavigationAction = null
        onCancel: window.stayOnUnsavedPage()
        onExtraTriggered: window.discardUnsavedAndNavigate()
        onConfirm: window.saveUnsavedAndNavigate()
    }

    BusyOverlay {
        objectName: "busyOverlay"
        forceVisible: window.initialLoading || window.applyingAppearance
        textOverride: window.initialLoading ? qsTr("正在读取设备配置…")
                                             : (window.applyingAppearance ? qsTr("应用中…") : "")
        // 只有「应用中…」（主题/配色重算）用无转圈遮罩；设备读取/写入等常规忙碌仍保留转圈。
        showSpinner: !window.applyingAppearance || window.initialLoading
    }

    // 主题/配色应用遮罩的时序：先让遮罩至少绘制一帧，再执行主题重算，
    // 返回后延迟一帧关闭（重算期间主线程阻塞，关闭由事件循环恢复后执行）。
    Timer {
        id: appearanceStartTimer
        interval: 30
        repeat: false
        onTriggered: {
            var action = window.pendingAppearanceAction;
            window.pendingAppearanceAction = null;
            if (action)
                action();
            appearanceEndTimer.restart();
        }
    }

    Timer {
        id: appearanceEndTimer
        interval: 40
        repeat: false
        onTriggered: window.applyingAppearance = false
    }
}
