import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic
import HuskarUI.Basic
import "../components"

Item {
    id: root
    property var dev: ({})
    // Nested CanonicalState.to_dict() view (pilot).  Empty/old backend ->
    // the page falls back to the existing flat dev map.
    property var canonical: ({})
    signal perkeyRequested()

    property int modeIndex: 0
    property int brightness: 60
    property int speed: 2
    property int colorR: 114
    property int colorG: 46
    property int colorB: 209
    property bool fullColor: false
    property int sideIndex: 4
    property int sideBrightness: 60
    property int sideSpeed: 4
    property int sideR: 255
    property int sideG: 0
    property int sideB: 0
    property bool sideFullColor: false

    // 模式列表 / 熄灭索引 / 滑杆范围优先取 dev.modes、dev.sideNames 与
    // dev.limits（含 limits.lighting）；旧后端或设备未连接时回退 NANO68 常量
    // （backend.modeNames()/backend.sideNames()、熄灭 23/4、范围 0-100 / 0-4）。
    readonly property int offIndex: {
        var value = root.lightingLimitValue("offIndex");
        return (typeof value === "number" && value >= 0) ? Math.floor(value) : 23;
    }
    readonly property int sideOffIndex: {
        var value = root.lightingLimitValue("sideOffIndex");
        return (typeof value === "number" && value >= 0) ? Math.floor(value) : 4;
    }
    readonly property int brightnessMin: {
        var range = root.limitRange("brightness");
        return range ? Math.round(range.min) : 0;
    }
    readonly property int brightnessMax: {
        var range = root.limitRange("brightness");
        return range ? Math.round(range.max) : 100;
    }
    readonly property int speedMin: {
        var range = root.limitRange("speed");
        return range ? Math.round(range.min) : 0;
    }
    readonly property int speedMax: {
        var range = root.limitRange("speed");
        return range ? Math.round(range.max) : 4;
    }
    readonly property var modeOptions: {
        var names = [];
        var catalog = canonicalSection("catalogs");
        var src = catalog ? catalog.modes : null;
        if (!src || typeof src === "string" || typeof src.length !== "number")
            src = root.dev ? root.dev.modes : null;
        if (src && typeof src !== "string" && typeof src.length === "number") {
            for (var i = 0; i < src.length; i++)
                names.push(String(src[i]));
        }
        if (names.length === 0) {
            var fallback = backend.modeNames();
            if (fallback && typeof fallback !== "string" && typeof fallback.length === "number") {
                for (var j = 0; j < fallback.length; j++)
                    names.push(String(fallback[j]));
            }
        }
        var out = [];
        for (var k = 0; k < names.length; k++)
            out.push({ "label": names[k], "value": k === root.offIndex ? 255 : k });
        return out;
    }
    readonly property var sideOptions: {
        var names = [];
        var catalog = canonicalSection("catalogs");
        var src = catalog ? catalog.sideNames : null;
        if (!src || typeof src === "string" || typeof src.length !== "number")
            src = root.dev ? root.dev.sideNames : null;
        if (src && typeof src !== "string" && typeof src.length === "number") {
            for (var i = 0; i < src.length; i++)
                names.push(String(src[i]));
        }
        if (names.length === 0) {
            var fallback = backend.sideNames();
            if (fallback && typeof fallback !== "string" && typeof fallback.length === "number") {
                for (var j = 0; j < fallback.length; j++)
                    names.push(String(fallback[j]));
            }
        }
        var out = [];
        for (var k = 0; k < names.length; k++)
            out.push({ "label": names[k], "value": k });
        return out;
    }

    function canonicalSection(name) {
        var canonical = root.canonical;
        if (!canonical || typeof canonical !== "object")
            return null;
        var section = canonical[name];
        return (section && typeof section === "object") ? section : null;
    }

    function lightingLimitValue(key) {
        var limits = canonicalSection("limits");
        if (!limits || typeof limits !== "object")
            limits = root.dev ? root.dev.limits : null;
        if (!limits || typeof limits !== "object") return undefined;
        var lighting = limits.lighting;
        if (!lighting || typeof lighting !== "object") return undefined;
        return lighting[key];
    }

    function limitRange(name) {
        var limits = canonicalSection("limits");
        if (!limits || typeof limits !== "object")
            limits = root.dev ? root.dev.limits : null;
        if (!limits || typeof limits !== "object") return null;
        var range = limits[name];
        if (!range || typeof range !== "object") return null;
        if (typeof range.min !== "number" || typeof range.max !== "number" || range.max <= range.min)
            return null;
        return range;
    }

    function lightingModeList(key, fallback) {
        var value = root.lightingLimitValue(key);
        if (value && typeof value !== "string" && typeof value.length === "number")
            return value;
        return fallback;
    }

    function lightingModeHas(key, index, fallback) {
        var list = root.lightingModeList(key, fallback);
        for (var i = 0; i < list.length; i++) {
            if (Number(list[i]) === Number(index))
                return true;
        }
        return false;
    }

    // Phase 0 能力门控：细分能力缺失时回退粗粒度能力；旧后端无 capabilities
    // 映射时保持可见（NANO68 全能力 → 视觉完全不变）。
    readonly property bool perkeyEnabled: featureEnabled("lighting.perkey")

    function featureEnabled(capKey) {
        var caps = root.dev ? root.dev.capabilities : null;
        if (!caps || typeof caps !== "object")
            return true;
        var value = caps[capKey];
        if (value === undefined && typeof capKey === "string" && capKey.indexOf(".") > 0)
            value = caps[capKey.split(".")[0]];
        if (value === undefined)
            return true;
        return value === true;
    }

    // 未写入修改保护：dirty 由“当前表单 vs 上次从设备同步的快照”计算得出。
    property bool dirty: false
    property var deviceSnapshot: null

    readonly property bool mainForcedFullColor: root.lightingModeHas(
                                                  "mainForcedFullColor", modeIndex, [1, 5])
    readonly property bool mainNoSpeed: root.lightingModeHas(
                                          "mainNoSpeed", modeIndex, [2, 3])
    readonly property bool mainOff: modeIndex === root.offIndex
    readonly property bool sideSpectrum: root.lightingModeHas(
                                           "sideSpectrum", sideIndex, [1])
    readonly property bool sideOff: sideIndex === root.sideOffIndex
    readonly property bool sideUsesSpeed: root.lightingModeHas(
                                            "sideUsesSpeed", sideIndex, [0, 1, 3])
    readonly property bool sideUsesColor: root.lightingModeHas(
                                            "sideUsesColor", sideIndex, [0, 2, 3])

    function syncFromDev() {
        if (!dev || dev.ok !== true) return;
        var lighting = canonicalSection("lighting");
        if (lighting && typeof lighting === "object") {
            var color = lighting.color || [114, 46, 209];
            var sideColor = lighting.sideColor || [255, 0, 0];
            modeIndex = (lighting.mode === 255 ? root.offIndex : lighting.mode);
            brightness = lighting.brightness;
            speed = lighting.speed;
            colorR = color[0];
            colorG = color[1];
            colorB = color[2];
            fullColor = lighting.fullColor === true;
            sideIndex = lighting.sideMode;
            sideBrightness = lighting.sideBrightness;
            sideSpeed = lighting.sideSpeed;
            sideR = sideColor[0];
            sideG = sideColor[1];
            sideB = sideColor[2];
            sideFullColor = lighting.sideFullColor === true;
        } else {
            modeIndex = (dev.mode === 255 ? root.offIndex : dev.mode);
            brightness = dev.brightness;
            speed = dev.speed;
            colorR = dev.color[0];
            colorG = dev.color[1];
            colorB = dev.color[2];
            fullColor = dev.fullColor;
            sideIndex = dev.sideMode;
            sideBrightness = dev.sideBrightness;
            sideSpeed = dev.sideSpeed;
            sideR = dev.sideColor[0];
            sideG = dev.sideColor[1];
            sideB = dev.sideColor[2];
            sideFullColor = dev.sideFullColor === true;
        }
        // 设备快照是“已写入”的基准，表单与它不同即视为有未保存修改。
        deviceSnapshot = formSnapshot();
        refreshDirty();
    }

    function formSnapshot() {
        return {
            "modeIndex": root.modeIndex,
            "brightness": root.brightness,
            "speed": root.speed,
            "colorR": root.colorR,
            "colorG": root.colorG,
            "colorB": root.colorB,
            "fullColor": root.fullColor,
            "sideIndex": root.sideIndex,
            "sideBrightness": root.sideBrightness,
            "sideSpeed": root.sideSpeed,
            "sideR": root.sideR,
            "sideG": root.sideG,
            "sideB": root.sideB,
            "sideFullColor": root.sideFullColor
        };
    }

    function snapshotEquals(a, b) {
        if (!a || !b)
            return false;
        return a.modeIndex === b.modeIndex
                && a.brightness === b.brightness
                && a.speed === b.speed
                && a.colorR === b.colorR
                && a.colorG === b.colorG
                && a.colorB === b.colorB
                && a.fullColor === b.fullColor
                && a.sideIndex === b.sideIndex
                && a.sideBrightness === b.sideBrightness
                && a.sideSpeed === b.sideSpeed
                && a.sideR === b.sideR
                && a.sideG === b.sideG
                && a.sideB === b.sideB
                && a.sideFullColor === b.sideFullColor;
    }

    function refreshDirty() {
        root.dirty = !!root.deviceSnapshot && !snapshotEquals(root.formSnapshot(), root.deviceSnapshot);
    }

    function applyAll() {
        var res = backend.applyLight(modeIndex === root.offIndex ? 255 : modeIndex, brightness, speed,
                                     colorR, colorG, colorB, root.fullColor || root.mainForcedFullColor,
                                     sideIndex, sideBrightness, sideSpeed, sideR, sideG, sideB,
                                     root.sideFullColor || root.sideSpectrum);
        if (res && res.ok === true) {
            // applyLight 同步写设备并回读；成功后等 dev 刷新即可视为已保存。
            root.deviceSnapshot = root.formSnapshot();
            root.dirty = false;
            return true;
        }
        return false;
    }

    function savePending() {
        return root.applyAll();
    }

    function discardPending() {
        root.syncFromDev();
        root.dirty = false;
    }

    onDevChanged: syncFromDev()

    // 每次进入灯效主页面都重置为设备当前状态（不主动 refresh，避免“已连接”toast）。
    onVisibleChanged: {
        if (!visible)
            return;
        root.syncFromDev();
        root.dirty = false;
        // 窗口较小时灯效页需要滚动；每次重新进入都回到顶部。
        if (pageFlick)
            pageFlick.contentY = 0;
    }

    onModeIndexChanged: refreshDirty()
    onBrightnessChanged: refreshDirty()
    onSpeedChanged: refreshDirty()
    onColorRChanged: refreshDirty()
    onColorGChanged: refreshDirty()
    onColorBChanged: refreshDirty()
    onFullColorChanged: refreshDirty()
    onSideIndexChanged: refreshDirty()
    onSideBrightnessChanged: refreshDirty()
    onSideSpeedChanged: refreshDirty()
    onSideRChanged: refreshDirty()
    onSideGChanged: refreshDirty()
    onSideBChanged: refreshDirty()
    onSideFullColorChanged: refreshDirty()

    Component.onCompleted: syncFromDev()

    Flickable {
        id: pageFlick
        anchors.fill: parent
        contentWidth: width
        contentHeight: col.height + 32
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar {}

        ColumnLayout {
            id: col
            x: 20
            y: 16
            width: parent.width - 40
            spacing: 14

            HusCard {
                Layout.fillWidth: true
                title: qsTr("背光灯")
                bodyDelegate: ColumnLayout {
                    spacing: 12

                    RowLayout {
                        Layout.leftMargin: 15
                        Layout.rightMargin: 15
                        Layout.topMargin: 12
                        Layout.fillWidth: true
                        spacing: 12
                        HusText {
                            text: qsTr("选择模式")
                            color: HusTheme.Primary.colorTextSecondary
                            Layout.preferredWidth: 60
                        }
                        Flow {
                            Layout.fillWidth: true
                            spacing: 8
                            Repeater {
                                model: root.modeOptions
                                delegate: HusButton {
                                    focusPolicy: Qt.NoFocus
                                    text: modelData.label
                                    type: modelData.value === (root.modeIndex === root.offIndex ? 255 : root.modeIndex)
                                          ? HusButton.Type_Primary : HusButton.Type_Default
                                    onClicked: root.modeIndex = modelData.value === 255 ? root.offIndex : modelData.value
                                }
                            }
                        }
                    }

                    RowLayout {
                        Layout.leftMargin: 15
                        Layout.rightMargin: 15
                        Layout.fillWidth: true
                        spacing: 12
                        visible: !root.mainOff && !root.mainForcedFullColor
                        HusText {
                            text: qsTr("全彩")
                            color: HusTheme.Primary.colorTextSecondary
                            Layout.preferredWidth: 60
                        }
                        HusSwitch {
                            id: mainFullSwitch
                            focusPolicy: Qt.NoFocus
                            checked: root.fullColor
                            onCheckedChanged: if (checked !== root.fullColor) root.fullColor = checked
                        }
                    }

                    RowLayout {
                        Layout.leftMargin: 15
                        Layout.rightMargin: 15
                        Layout.fillWidth: true
                        spacing: 16
                        visible: !root.mainOff
                        HusText {
                            text: qsTr("亮度")
                            color: HusTheme.Primary.colorTextSecondary
                            Layout.preferredWidth: 60
                        }
                        HusSlider {
                            id: mainBrightnessSlider
                            Layout.fillWidth: true
                            Layout.preferredHeight: 32
                            min: root.brightnessMin
                            max: root.brightnessMax
                            value: root.brightness
                            onFirstMoved: root.brightness = Math.round(currentValue)
                            onFirstReleased: root.brightness = Math.round(currentValue)
                            onValueChanged: if (root.brightness !== Math.round(value)) root.brightness = Math.round(value)
                        }
                        HusText { text: root.brightness + "%"; Layout.preferredWidth: 48; horizontalAlignment: Text.AlignRight }
                    }

                    HusText {
                        Layout.leftMargin: 15
                        Layout.rightMargin: 15
                        Layout.fillWidth: true
                        visible: root.brightness > 60 && !root.mainOff
                        text: qsTr("背光灯亮度高于 60%，可能出现断触等不稳定现象，请谨慎设置")
                        color: HusTheme.isDark ? HusTheme.Primary.colorWarning
                                               : HusTheme.Primary.colorWarningText
                        font.pixelSize: 11
                        wrapMode: Text.WordWrap
                    }

                    RowLayout {
                        Layout.leftMargin: 15
                        Layout.rightMargin: 15
                        Layout.fillWidth: true
                        spacing: 16
                        visible: !root.mainOff && !root.mainNoSpeed
                        HusText {
                            text: qsTr("速度")
                            color: HusTheme.Primary.colorTextSecondary
                            Layout.preferredWidth: 60
                        }
                        HusSlider {
                            id: mainSpeedSlider
                            Layout.fillWidth: true
                            Layout.preferredHeight: 32
                            min: root.speedMin
                            max: root.speedMax
                            stepSize: 1
                            snapMode: HusSlider.SnapAlways
                            value: root.speed
                            onFirstMoved: root.speed = Math.round(currentValue)
                            onFirstReleased: root.speed = Math.round(currentValue)
                            onValueChanged: if (root.speed !== Math.round(value)) root.speed = Math.round(value)
                        }
                        HusText { text: Math.round(root.speed / root.speedMax * 100) + "%"; Layout.preferredWidth: 48; horizontalAlignment: Text.AlignRight }
                    }

                    RowLayout {
                        Layout.leftMargin: 15
                        Layout.rightMargin: 15
                        Layout.bottomMargin: 14
                        Layout.fillWidth: true
                        spacing: 16
                        visible: !root.mainOff
                        HusText {
                            text: qsTr("颜色")
                            color: HusTheme.Primary.colorTextSecondary
                            Layout.preferredWidth: 60
                        }
                        LColorPicker {
                            id: mainColorPicker
                            enabled: !root.mainForcedFullColor
                            value: Qt.rgba(root.colorR / 255, root.colorG / 255, root.colorB / 255, 1)
                            alphaEnabled: false
                            onChanged: (color) => {
                                root.colorR = Math.round(color.r * 255);
                                root.colorG = Math.round(color.g * 255);
                                root.colorB = Math.round(color.b * 255);
                            }
                        }
                    }

                    Connections {
                        target: root
                        function onBrightnessChanged() { mainBrightnessSlider.value = root.brightness; }
                        function onSpeedChanged() { mainSpeedSlider.value = root.speed; }
                        function onFullColorChanged() { mainFullSwitch.checked = root.fullColor; }
                        function syncMainColor() {
                            mainColorPicker.value = Qt.rgba(root.colorR / 255, root.colorG / 255, root.colorB / 255, 1);
                        }
                        function onColorRChanged() { syncMainColor(); }
                        function onColorGChanged() { syncMainColor(); }
                        function onColorBChanged() { syncMainColor(); }
                    }

                    HusText {
                        Layout.leftMargin: 15
                        Layout.rightMargin: 15
                        Layout.bottomMargin: 14
                        Layout.fillWidth: true
                        visible: root.mainOff
                        text: qsTr("背光灯已关闭。")
                        color: HusTheme.Primary.colorTextTertiary
                        font.pixelSize: 11
                    }
                }
            }

            HusCard {
                Layout.fillWidth: true
                title: qsTr("箱灯")
                bodyDelegate: ColumnLayout {
                    spacing: 12

                    RowLayout {
                        Layout.leftMargin: 15
                        Layout.rightMargin: 15
                        Layout.topMargin: 12
                        Layout.fillWidth: true
                        spacing: 12
                        HusText {
                            text: qsTr("选择模式")
                            color: HusTheme.Primary.colorTextSecondary
                            Layout.preferredWidth: 60
                        }
                        Flow {
                            Layout.fillWidth: true
                            spacing: 8
                            Repeater {
                                model: root.sideOptions
                                delegate: HusButton {
                                    focusPolicy: Qt.NoFocus
                                    text: modelData.label
                                    type: modelData.value === root.sideIndex
                                          ? HusButton.Type_Primary : HusButton.Type_Default
                                    onClicked: root.sideIndex = modelData.value
                                }
                            }
                        }
                    }

                    RowLayout {
                        Layout.leftMargin: 15
                        Layout.rightMargin: 15
                        Layout.fillWidth: true
                        spacing: 12
                        visible: !root.sideOff && !root.sideSpectrum
                        HusText {
                            text: qsTr("全彩")
                            color: HusTheme.Primary.colorTextSecondary
                            Layout.preferredWidth: 60
                        }
                        HusSwitch {
                            id: sideFullSwitch
                            focusPolicy: Qt.NoFocus
                            checked: root.sideFullColor
                            onCheckedChanged: if (checked !== root.sideFullColor) root.sideFullColor = checked
                        }
                    }

                    RowLayout {
                        Layout.leftMargin: 15
                        Layout.rightMargin: 15
                        Layout.fillWidth: true
                        spacing: 16
                        visible: !root.sideOff
                        HusText {
                            text: qsTr("亮度")
                            color: HusTheme.Primary.colorTextSecondary
                            Layout.preferredWidth: 60
                        }
                        HusSlider {
                            id: sideBrightnessSlider
                            Layout.fillWidth: true
                            Layout.preferredHeight: 32
                            min: root.brightnessMin
                            max: root.brightnessMax
                            value: root.sideBrightness
                            onFirstMoved: root.sideBrightness = Math.round(currentValue)
                            onFirstReleased: root.sideBrightness = Math.round(currentValue)
                            onValueChanged: if (root.sideBrightness !== Math.round(value)) root.sideBrightness = Math.round(value)
                        }
                        HusText { text: root.sideBrightness + "%"; Layout.preferredWidth: 48; horizontalAlignment: Text.AlignRight }
                    }

                    HusText {
                        Layout.leftMargin: 15
                        Layout.rightMargin: 15
                        Layout.fillWidth: true
                        visible: root.sideBrightness > 60 && !root.sideOff
                        text: qsTr("箱灯亮度高于 60%，可能出现不稳定现象，请谨慎设置")
                        color: HusTheme.isDark ? HusTheme.Primary.colorWarning
                                               : HusTheme.Primary.colorWarningText
                        font.pixelSize: 11
                        wrapMode: Text.WordWrap
                    }

                    RowLayout {
                        Layout.leftMargin: 15
                        Layout.rightMargin: 15
                        Layout.fillWidth: true
                        spacing: 16
                        visible: root.sideUsesSpeed
                        HusText {
                            text: qsTr("速度")
                            color: HusTheme.Primary.colorTextSecondary
                            Layout.preferredWidth: 60
                        }
                        HusSlider {
                            id: sideSpeedSlider
                            Layout.fillWidth: true
                            Layout.preferredHeight: 32
                            min: root.speedMin
                            max: root.speedMax
                            stepSize: 1
                            snapMode: HusSlider.SnapAlways
                            value: root.sideSpeed
                            onFirstMoved: root.sideSpeed = Math.round(currentValue)
                            onFirstReleased: root.sideSpeed = Math.round(currentValue)
                            onValueChanged: if (root.sideSpeed !== Math.round(value)) root.sideSpeed = Math.round(value)
                        }
                        HusText { text: Math.round(root.sideSpeed / root.speedMax * 100) + "%"; Layout.preferredWidth: 48; horizontalAlignment: Text.AlignRight }
                    }

                    RowLayout {
                        Layout.leftMargin: 15
                        Layout.rightMargin: 15
                        Layout.bottomMargin: 14
                        Layout.fillWidth: true
                        spacing: 16
                        visible: !root.sideOff
                        HusText {
                            text: qsTr("颜色")
                            color: HusTheme.Primary.colorTextSecondary
                            Layout.preferredWidth: 60
                        }
                        LColorPicker {
                            id: sideColorPicker
                            enabled: !root.sideSpectrum
                            value: Qt.rgba(root.sideR / 255, root.sideG / 255, root.sideB / 255, 1)
                            alphaEnabled: false
                            onChanged: (color) => {
                                root.sideR = Math.round(color.r * 255);
                                root.sideG = Math.round(color.g * 255);
                                root.sideB = Math.round(color.b * 255);
                            }
                        }
                    }

                    Connections {
                        target: root
                        function onSideBrightnessChanged() { sideBrightnessSlider.value = root.sideBrightness; }
                        function onSideSpeedChanged() { sideSpeedSlider.value = root.sideSpeed; }
                        function onSideFullColorChanged() { sideFullSwitch.checked = root.sideFullColor; }
                        function syncSideColor() {
                            sideColorPicker.value = Qt.rgba(root.sideR / 255, root.sideG / 255, root.sideB / 255, 1);
                        }
                        function onSideRChanged() { syncSideColor(); }
                        function onSideGChanged() { syncSideColor(); }
                        function onSideBChanged() { syncSideColor(); }
                    }

                    HusText {
                        Layout.leftMargin: 15
                        Layout.rightMargin: 15
                        Layout.bottomMargin: 14
                        Layout.fillWidth: true
                        visible: root.sideOff
                        text: qsTr("箱灯已关闭。")
                        color: HusTheme.Primary.colorTextTertiary
                        font.pixelSize: 11
                    }
                }
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: 10
                HusButton {
                    focusPolicy: Qt.NoFocus
                    text: qsTr("应用灯效")
                    type: HusButton.Type_Primary
                    onClicked: root.applyAll()
                }
                HusButton {
                    focusPolicy: Qt.NoFocus
                    text: qsTr("从设备重新读取")
                    onClicked: backend.refresh()
                }
                Item { Layout.fillWidth: true }
            }

            HusText {
                Layout.fillWidth: true
                Layout.topMargin: 8
                visible: root.perkeyEnabled
                text: qsTr("相关设置")
                color: HusTheme.Primary.colorTextTertiary
                font.pixelSize: 12
            }

            SettingsLinkCard {
                objectName: "perkeyLink"
                Layout.fillWidth: true
                visible: root.perkeyEnabled
                iconSource: HusIcon.BulbOutlined
                label: qsTr("自定义键灯")
                onClicked: root.perkeyRequested()
            }
        }
    }
}
