import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic
import HuskarUI.Basic
import "../components"

// v1.85 键盘测试页：键盘图使用 backend.testLayout() 的固定物理布局（只读读取
// app/layout.json），与设备 keymap / labels / 连接状态无关，未连接设备也能正常测试。
// 按键只在本机窗口捕获，不向键盘发送任何命令；布局 idx 即固定布局数组下标。
Item {
    id: root
    objectName: "testPage"
    signal closeRequested()

    // Canonical-only page: the only device fact read here is the board geometry
    // from the nested CanonicalState view (the fixed test layout comes from
    // backend.testLayout() and needs no device state at all).  The flat dev map
    // is no longer read.
    property var canonical: ({})
    function canonicalBoard() {
        var board = root.canonical ? root.canonical.board : null;
        return (board && typeof board === "object") ? board : null;
    }
    // 固定布局本身没有尺寸字段；canonical 缺失 / 无设备时回退 NANO68 16×5。
    readonly property int boardWidth: {
        var board = canonicalBoard();
        var value = board ? board.boardW : undefined;
        return (typeof value === "number" && value > 0) ? Math.floor(value) : 16;
    }
    readonly property int boardHeight: {
        var board = canonicalBoard();
        var value = board ? board.boardH : undefined;
        return (typeof value === "number" && value > 0) ? Math.floor(value) : 5;
    }

    // 本地按键测试状态：map 的 key 为固定布局的数组下标
    property var testPressed: ({})   // idx -> true，当前按住
    property var testTested: ({})    // idx -> true，至少按下过一次（已释放状态）
    property int totalPresses: 0
    property int maxSimultaneous: 0
    property string lastKeyName: "—"
    property var apmTimes: []        // 最近按键的时间戳（毫秒），APM 直接由它计算
    property int apm: 0

    readonly property int pressedCount: root.countKeys(root.testPressed)
    readonly property int testedCount: root.countKeys(root.testTested)
    // 固定布局 68 键，去掉由硬件处理的 FN 键后固定可测 67 键
    readonly property int testableCount: root.countMapKeys(root.vkMap)
    readonly property bool isWindows: Qt.platform.os === "windows"

    // 窗口切到后台时 activeFocus 可能丢失，这里同时监听窗口激活状态，
    // 保证“按住键切走”不会在键帽上留下卡键。
    readonly property bool windowActive: root.Window.window ? root.Window.window.active : true

    // 固定物理布局：来自 backend.testLayout()（只读读取 app/layout.json），
    // 与设备 keymap / labels / 连接状态无关，未连接设备也能完整显示并测试。
    readonly property var fixedLayout: root.normalizeLayout(backend.testLayout())
    // KeyboardView 固定显示第 0 层，为每个键提供 4 层相同的固定物理键名
    readonly property var keyLayout: root.buildKeyLayout(root.fixedLayout)

    // 依据固定布局 match 字段生成的 VK -> 布局 idx 映射；@FN 不参与按键映射。
    readonly property var vkMap: root.buildVkMap(root.fixedLayout)

    // 特殊键 VK 表（固定布局项的 match 字段 -> Windows 虚拟键码）。
    // 字母/数字由 matchToVk() 按 ASCII 范围生成（A-Z: 0x41-0x5A，0-9: 0x30-0x39）。
    readonly property var specialVk: ({
        "ESCAPE": 0x1B, "TAB": 0x09, "CAPSLOCK": 0x14, "ENTER": 0x0D,
        "BSPACE": 0x08, "DELETE": 0x2E, "INSERT": 0x2D, "HOME": 0x24,
        "END": 0x23, "PGUP": 0x21, "PGDOWN": 0x22, "LEFT": 0x25,
        "UP": 0x26, "RIGHT": 0x27, "DOWN": 0x28, "SPACE": 0x20,
        "SCOLON": 0xBA, "EQUAL": 0xBB, "COMMA": 0xBC, "MINUS": 0xBD,
        "DOT": 0xBE, "SLASH": 0xBF, "GRAVE": 0xC0, "LBRACKET": 0xDB,
        "BSLASH": 0xDC, "RBRACKET": 0xDD, "QUOTE": 0xDE,
        "LShift": 0xA0, "RShift": 0xA1, "LCtrl": 0xA2, "RCtrl": 0xA3,
        "LAlt": 0xA4, "RAlt": 0xA5, "LWin": 0x5B, "RWin": 0x5C
    })

    // ---- 小工具 ----
    function emptyMap() {
        return ({});
    }

    function copyMap(src) {
        var out = ({});
        if (src) {
            for (var k in src)
                out[k] = src[k];
        }
        return out;
    }

    // 统计 true 值的数量（testPressed / testTested 用）
    function countKeys(map) {
        var n = 0;
        if (map) {
            for (var k in map) {
                if (map[k] === true)
                    n += 1;
            }
        }
        return n;
    }

    // 统计条目数量（map 的 value 是 idx，不是 true）
    function countMapKeys(map) {
        var n = 0;
        if (map) {
            for (var k in map) {
                if (map[k] !== undefined)
                    n += 1;
            }
        }
        return n;
    }

    // backend.testLayout() 的固定布局条目 -> KeyboardView 需要的条目：
    // idx 直接用数组下标，labels 提供 4 层同名物理键名（KeyboardView 取 labels[currentLayer]）。
    function normalizeLayout(src) {
        var out = [];
        if (!src)
            return out;
        for (var i = 0; i < src.length; i++) {
            var e = src[i];
            if (!e)
                continue;
            var name = e.display;
            if (name === undefined || name === null || name === "")
                name = String(e.match);
            out.push({
                match: String(e.match),
                display: String(name),
                idx: out.length,
                x: e.x,
                y: e.y,
                w: e.w
            });
        }
        return out;
    }

    function buildKeyLayout(src) {
        var out = [];
        if (!src)
            return out;
        for (var i = 0; i < src.length; i++) {
            var e = src[i];
            out.push({
                match: e.match,
                display: e.display,
                idx: e.idx,
                x: e.x,
                y: e.y,
                w: e.w,
                labels: [e.display, e.display, e.display, e.display]
            });
        }
        return out;
    }

    // ---- 固定布局 match -> VK ----
    function matchToVk(match) {
        if (!match || match.length === 0)
            return -1;
        if (match.length === 1) {
            var c = match.charCodeAt(0);
            if ((c >= 0x41 && c <= 0x5A) || (c >= 0x30 && c <= 0x39))
                return c;
            return -1;
        }
        var vk = root.specialVk[match];
        return (typeof vk === "number") ? vk : -1;
    }

    // ---- VK -> 固定布局 idx ----
    function buildVkMap(layout) {
        var map = root.emptyMap();
        if (!layout || !layout.length)
            return map;
        for (var i = 0; i < layout.length; i++) {
            var entry = layout[i];
            if (!entry || entry.idx === undefined || entry.idx < 0)
                continue;
            var vk = root.matchToVk(entry.match);
            if (vk <= 0)
                continue;
            if (typeof map[vk] !== "number")
                map[vk] = entry.idx;
        }
        return map;
    }

    function idxForVk(vk) {
        if (!vk || vk <= 0)
            return -1;
        var idx = root.vkMap[vk];
        return (typeof idx === "number") ? idx : -1;
    }

    // 事件 -> VK。QML 的 KeyEvent 在不同 Qt/PySide6 版本暴露的原生字段不同：
    // 优先 nativeVirtualKey；当前 PySide6 构建只暴露 nativeScanCode（Windows 扫描码），
    // 因此按 VK -> 扫描码 -> Qt 键码 的优先级解析，最终都归一到 VK 空间再查 vkMap。
    function vkOfEvent(event) {
        if (!event)
            return -1;
        var vk = event.nativeVirtualKey;
        if (typeof vk === "number" && vk > 0)
            return vk;
        if (root.isWindows) {
            var sc = event.nativeScanCode;
            if (typeof sc === "number" && sc > 0) {
                vk = root.scanToVk(sc);
                if (vk > 0)
                    return vk;
            }
        }
        var qtKey = event.key;
        if (typeof qtKey === "number")
            return root.qtKeyToVk(qtKey);
        return -1;
    }

    // Windows 扫描码 -> VK。Qt 6.6+ 的扩展键扫描码带 0xE000 前缀，
    // 旧版 Qt 把扩展标志并入扫描码（0x100），两种编码都兼容。
    function scanToVk(sc) {
        if (sc <= 0)
            return -1;
        var ext = sc > 0xFF;
        var code = ext ? (sc & 0xFF) : sc;
        if (ext) {
            switch (code) {
            case 0x1C: return 0x0D;   // 小键盘 Enter
            case 0x1D: return 0xA3;   // 右 Ctrl
            case 0x35: return 0xBF;   // 小键盘 /
            case 0x38: return 0xA5;   // 右 Alt
            case 0x47: return 0x24;   // Home
            case 0x48: return 0x26;   // ↑
            case 0x49: return 0x21;   // PgUp
            case 0x4B: return 0x25;   // ←
            case 0x4D: return 0x27;   // →
            case 0x4F: return 0x23;   // End
            case 0x50: return 0x28;   // ↓
            case 0x51: return 0x22;   // PgDn
            case 0x52: return 0x2D;   // Insert
            case 0x53: return 0x2E;   // Delete
            case 0x5B: return 0x5B;   // 左 Win
            case 0x5C: return 0x5C;   // 右 Win
            }
            return -1;
        }
        switch (code) {
        case 0x01: return 0x1B;       // Esc
        case 0x02: return 0x31;       // 1
        case 0x03: return 0x32;       // 2
        case 0x04: return 0x33;       // 3
        case 0x05: return 0x34;       // 4
        case 0x06: return 0x35;       // 5
        case 0x07: return 0x36;       // 6
        case 0x08: return 0x37;       // 7
        case 0x09: return 0x38;       // 8
        case 0x0A: return 0x39;       // 9
        case 0x0B: return 0x30;       // 0
        case 0x0C: return 0xBD;       // -
        case 0x0D: return 0xBB;       // =
        case 0x0E: return 0x08;       // Backspace
        case 0x0F: return 0x09;       // Tab
        case 0x10: return 0x51;       // Q
        case 0x11: return 0x57;       // W
        case 0x12: return 0x45;       // E
        case 0x13: return 0x52;       // R
        case 0x14: return 0x54;       // T
        case 0x15: return 0x59;       // Y
        case 0x16: return 0x55;       // U
        case 0x17: return 0x49;       // I
        case 0x18: return 0x4F;       // O
        case 0x19: return 0x50;       // P
        case 0x1A: return 0xDB;       // [
        case 0x1B: return 0xDD;       // ]
        case 0x1C: return 0x0D;       // Enter
        case 0x1D: return 0xA2;       // 左 Ctrl
        case 0x1E: return 0x41;       // A
        case 0x1F: return 0x53;       // S
        case 0x20: return 0x44;       // D
        case 0x21: return 0x46;       // F
        case 0x22: return 0x47;       // G
        case 0x23: return 0x48;       // H
        case 0x24: return 0x4A;       // J
        case 0x25: return 0x4B;       // K
        case 0x26: return 0x4C;       // L
        case 0x27: return 0xBA;       // ;
        case 0x28: return 0xDE;       // '
        case 0x29: return 0xC0;       // `
        case 0x2A: return 0xA0;       // 左 Shift
        case 0x2B: return 0xDC;       // \
        case 0x2C: return 0x5A;       // Z
        case 0x2D: return 0x58;       // X
        case 0x2E: return 0x43;       // C
        case 0x2F: return 0x56;       // V
        case 0x30: return 0x42;       // B
        case 0x31: return 0x4E;       // N
        case 0x32: return 0x4D;       // M
        case 0x33: return 0xBC;       // ,
        case 0x34: return 0xBE;       // .
        case 0x35: return 0xBF;       // /
        case 0x36: return 0xA1;       // 右 Shift
        case 0x38: return 0xA4;       // 左 Alt
        case 0x39: return 0x20;       // Space
        case 0x3A: return 0x14;       // CapsLock
        }
        return -1;
    }

    // Qt 键码 -> VK 兜底表（扫描码不可用时使用，例如非 Windows 平台或合成事件）。
    function qtKeyToVk(qtKey) {
        if (qtKey >= 0x41 && qtKey <= 0x5A)
            return qtKey;                       // A-Z
        if (qtKey >= 0x30 && qtKey <= 0x39)
            return qtKey;                       // 0-9
        switch (qtKey) {
        case 0x01000000: return 0x1B;           // Esc
        case 0x01000001: return 0x09;           // Tab
        case 0x01000003: return 0x08;           // Backspace
        case 0x01000004: return 0x0D;           // Return
        case 0x01000005: return 0x0D;           // Enter（小键盘）
        case 0x01000006: return 0x2D;           // Insert
        case 0x01000007: return 0x2E;           // Delete
        case 0x01000010: return 0x24;           // Home
        case 0x01000011: return 0x23;           // End
        case 0x01000012: return 0x25;           // ←
        case 0x01000013: return 0x26;           // ↑
        case 0x01000014: return 0x27;           // →
        case 0x01000015: return 0x28;           // ↓
        case 0x01000016: return 0x21;           // PgUp
        case 0x01000017: return 0x22;           // PgDn
        case 0x01000020: return 0xA0;           // Shift（无左右信息时记为左 Shift）
        case 0x01000021: return 0xA2;           // Ctrl
        case 0x01000022: return 0x5B;           // Meta / Win
        case 0x01000023: return 0xA4;           // Alt
        case 0x01000024: return 0x14;           // CapsLock
        case 0x20: return 0x20;                 // Space
        // 标点：带 Shift 时 Qt 给出符号键码，统一归到同一物理键的 VK
        case 0x3B: case 0x3A: return 0xBA;      // ; :
        case 0x3D: case 0x2B: return 0xBB;      // = +
        case 0x2C: case 0x3C: return 0xBC;      // , <
        case 0x2D: case 0x5F: return 0xBD;      // - _
        case 0x2E: case 0x3E: return 0xBE;      // . >
        case 0x2F: case 0x3F: return 0xBF;      // / ?
        case 0x60: case 0x7E: return 0xC0;      // ` ~
        case 0x5B: case 0x7B: return 0xDB;      // [ {
        case 0x5C: case 0x7C: return 0xDC;      // \ |
        case 0x5D: case 0x7D: return 0xDD;      // ] }
        case 0x27: case 0x22: return 0xDE;      // ' "
        // Shift + 数字在 Qt 里是符号键码，映射回对应数字 VK
        case 0x21: return 0x31;                 // ! 1
        case 0x40: return 0x32;                 // @ 2
        case 0x23: return 0x33;                 // # 3
        case 0x24: return 0x34;                 // $ 4
        case 0x25: return 0x35;                 // % 5
        case 0x5E: return 0x36;                 // ^ 6
        case 0x26: return 0x37;                 // & 7
        case 0x2A: return 0x38;                 // * 8
        case 0x28: return 0x39;                 // ( 9
        case 0x29: return 0x30;                 // ) 0
        }
        return -1;
    }

    function keyName(idx) {
        var layout = root.fixedLayout;
        for (var i = 0; i < layout.length; i++) {
            var entry = layout[i];
            if (!entry || entry.idx !== idx)
                continue;
            // 缺失只按空串/undefined 判断：MINUS 的 display 是 "-"，属于正常按键名
            if (entry.display === undefined || entry.display === null || entry.display === "")
                return "#" + idx;
            return String(entry.display);
        }
        return "#" + idx;
    }

    // ---- 本地按键状态 ----
    function pressKey(idx) {
        if (idx < 0)
            return;
        var pressed = root.copyMap(root.testPressed);
        if (pressed[idx] === true)
            return;
        pressed[idx] = true;
        root.testPressed = pressed;

        var tested = root.copyMap(root.testTested);
        if (tested[idx] !== true) {
            tested[idx] = true;
            root.testTested = tested;
        }

        root.totalPresses = root.totalPresses + 1;
        root.maxSimultaneous = Math.max(root.maxSimultaneous, root.countKeys(pressed));
        root.lastKeyName = root.keyName(idx);

        var times = root.apmTimes ? root.apmTimes.slice() : [];
        times.push(Date.now());
        root.apmTimes = times;
        root.refreshApm();
    }

    function unpressKey(idx) {
        if (root.testPressed[idx] !== true)
            return;
        var pressed = root.copyMap(root.testPressed);
        delete pressed[idx];
        root.testPressed = pressed;
    }

    function clearPressed() {
        if (root.countKeys(root.testPressed) > 0)
            root.testPressed = root.emptyMap();
    }

    function clearAll() {
        root.testPressed = root.emptyMap();
        root.testTested = root.emptyMap();
        root.totalPresses = 0;
        root.maxSimultaneous = 0;
        root.lastKeyName = "—";
        root.apmTimes = [];
        root.apm = 0;
        root.takeFocus();
    }

    // APM = 最近 3 秒内的按下次数 × 20；按键/焦点变化时按时间戳数组重算，
    // 另由页面可见时运行的 500ms 低频 Timer 兜底刷新（空闲超 3s 归 0），不做逐帧刷新。
    function refreshApm() {
        var now = Date.now();
        var cutoff = now - 3000;
        var src = root.apmTimes ? root.apmTimes : [];
        var kept = [];
        for (var i = 0; i < src.length; i++) {
            if (src[i] > cutoff)
                kept.push(src[i]);
        }
        if (kept.length !== src.length)
            root.apmTimes = kept;
        root.apm = kept.length * 20;
    }

    function takeFocus() {
        if (root.visible)
            root.forceActiveFocus();
    }

    // ---- 生命周期 / 焦点 ----
    Component.onCompleted: root.refreshApm()

    onVisibleChanged: {
        if (visible) {
            // 每次重新进入测试页都清空上一次的测试内容（按下/已测试/统计/APM），
            // 复用 clearAll()，只改本页属性、不触发任何 toast；页面内部焦点变化不会走到这里。
            root.clearAll();
            root.forceActiveFocus();
            // Main.qml 的 openTest() 在本页显示后还会 resetFocus() 把焦点还给 content，
            // 这里延迟两个事件循环再抢回焦点，保证按键事件稳定落到本页。
            Qt.callLater(function() {
                Qt.callLater(root.takeFocus);
            });
        } else {
            // 隐藏时只清 pressed，避免按住键切走留下卡键；统计内容保留到下次进入时再清空。
            root.clearPressed();
        }
    }

    onActiveFocusChanged: {
        if (!activeFocus)
            root.clearPressed();
        else
            root.refreshApm();
    }

    onWindowActiveChanged: {
        if (!root.windowActive)
            root.clearPressed();
    }

    // APM 兜底刷新：只在页面可见时每 500ms 重算一次 3 秒时间戳窗口，
    // 保证空闲超过 3 秒后显示 0；不是逐帧/高频定时器。
    Timer {
        objectName: "testApmTimer"
        interval: 500
        repeat: true
        running: root.visible
        onTriggered: root.refreshApm()
    }

    // ---- 本地按键事件捕获（不做任何设备通信） ----
    Keys.onPressed: (event) => {
        // 忽略系统自动重复：只有真正的按下才计入统计/触发按下态
        if (!event.isAutoRepeat)
            root.pressKey(root.idxForVk(root.vkOfEvent(event)));
        event.accepted = true;
    }

    Keys.onReleased: (event) => {
        if (!event.isAutoRepeat)
            root.unpressKey(root.idxForVk(root.vkOfEvent(event)));
        event.accepted = true;
    }

    // 注意：本页不再注册 Esc Shortcut。Esc 也属于可测键位（固定布局中 ESCAPE），
    // 必须作为普通按键事件计入统计；退出请用左上角「首页」或标题栏首页按钮。

    Rectangle {
        anchors.fill: parent
        color: HusTheme.Primary.colorBgBase
    }

    // 覆盖层点击拦截：TestPage 是 content 之上的全屏覆盖层，若空白区域的鼠标事件
    // 不在此消费，事件会穿透到下层 DeviceLanding（例如设置齿轮），可能导致测试页
    // 与设置页同时打开。放在本页最底层，键盘图 / 按钮等上层交互不受影响；
    // 点击空白区域时顺便把焦点还给本页，保证按键捕获不中断。
    MouseArea {
        objectName: "testOverlayGuard"
        anchors.fill: parent
        acceptedButtons: Qt.AllButtons
        onClicked: root.takeFocus()
        onWheel: (wheel) => { wheel.accepted = true; }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 26
        spacing: 16

        RowLayout {
            Layout.fillWidth: true
            Layout.leftMargin: 10
            spacing: 8

            HusText {
                objectName: "testHomeCrumb"
                text: qsTr("首页")
                font.pixelSize: HusTheme.Primary.fontPrimarySizeHeading3
                color: HusTheme.Primary.colorTextTertiary

                HoverHandler { cursorShape: Qt.PointingHandCursor }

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
                text: qsTr("键盘测试")
                font.bold: true
                font.pixelSize: HusTheme.Primary.fontPrimarySizeHeading3
                color: HusTheme.Primary.colorTextPrimary
                Layout.alignment: Qt.AlignVCenter
            }

            Item { Layout.fillWidth: true }

            HusText {
                objectName: "testFocusState"
                text: root.activeFocus ? qsTr("● 本地按键已就绪") : qsTr("○ 等待窗口焦点")
                color: root.activeFocus
                       ? (HusTheme.isDark ? HusTheme.Primary.colorSuccess
                                          : HusTheme.Primary.colorSuccessText)
                       : (HusTheme.isDark ? HusTheme.Primary.colorWarning
                                          : HusTheme.Primary.colorWarningText)
                font.pixelSize: 12
                Layout.alignment: Qt.AlignVCenter
            }

        }

        RowLayout {
            Layout.fillWidth: true
            // 标题块相对页面内容右移，与面包屑/卡片内边距视觉对齐
            Layout.leftMargin: 14
            spacing: 16

            ColumnLayout {
                spacing: 6

                HusText {
                    text: qsTr("键盘测试")
                    font.bold: true
                    font.pixelSize: HusTheme.Primary.fontPrimarySizeHeading2
                    color: HusTheme.Primary.colorTextPrimary
                }
                HusText {
                    Layout.fillWidth: true
                    text: qsTr("按下键盘上的按键进行测试。")
                    font.pixelSize: 13
                    color: HusTheme.Primary.colorTextTertiary
                }
            }

            Item { Layout.fillWidth: true }
        }

        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 20

            HusRectangle {
                objectName: "testKeyboardPanel"
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.minimumWidth: 0
                color: HusTheme.Primary.colorBgContainer
                radius: HusTheme.Primary.radiusPrimaryLG
                border.width: 0

                ColumnLayout {
                    anchors.fill: parent
                    anchors.margins: 16
                    spacing: 10

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 10

                        HusText {
                            text: qsTr("键位状态")
                            font.bold: true
                            font.pixelSize: 15
                            color: HusTheme.Primary.colorTextPrimary
                        }

                        Item { Layout.fillWidth: true }

                        HusText {
                            objectName: "testTestedValue"
                            text: qsTr("已测试 ") + root.testedCount + " / " + root.testableCount
                            font.pixelSize: 11
                            color: HusTheme.Primary.colorTextTertiary
                            Layout.alignment: Qt.AlignVCenter
                        }
                    }

                    HusText {
                        Layout.fillWidth: true
                        text: qsTr("三态：按下（主色高亮 + 轻微缩小）、已释放（浅主色）、未测试（默认键帽）。")
                        color: HusTheme.Primary.colorTextTertiary
                        font.pixelSize: 11
                        wrapMode: Text.WordWrap
                    }

                    Item {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        Layout.minimumWidth: 0

                        KeyboardView {
                            id: kbView
                            objectName: "testKbView"
                            anchors.fill: parent
                            layout: root.keyLayout
                            boardW: root.boardWidth
                            boardH: root.boardHeight
                            currentLayer: 0
                            selectedIdx: -1
                            testPressed: root.testPressed
                            testTested: root.testTested
                        }
                    }
                }
            }

            HusRectangle {
                objectName: "testControlCard"
                Layout.fillHeight: true
                Layout.preferredWidth: 340
                Layout.minimumWidth: 300
                Layout.maximumWidth: 380
                color: HusTheme.Primary.colorBgContainer
                radius: HusTheme.Primary.radiusPrimaryLG
                border.width: 0

                ColumnLayout {
                    anchors.fill: parent
                    anchors.margins: 18
                    spacing: 12

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 8

                        HusText {
                            text: qsTr("统计")
                            font.bold: true
                            font.pixelSize: 16
                            color: HusTheme.Primary.colorTextPrimary
                            Layout.alignment: Qt.AlignVCenter
                        }

                        Item { Layout.fillWidth: true }

                        HusButton {
                            objectName: "testClearButton"
                            focusPolicy: Qt.NoFocus
                            text: qsTr("清空")
                            sizeHint: "small"
                            onClicked: root.clearAll()
                        }
                    }

                    HusRectangle {
                        Layout.fillWidth: true
                        implicitHeight: statsGrid.implicitHeight + 24
                        radius: 8
                        color: HusTheme.Primary.colorFillQuaternary

                        GridLayout {
                            id: statsGrid
                            anchors.fill: parent
                            anchors.margins: 12
                            columns: 2
                            columnSpacing: 12
                            rowSpacing: 10

                            HusText {
                                text: qsTr("当前按下")
                                font.pixelSize: 12
                                color: HusTheme.Primary.colorTextSecondary
                                Layout.alignment: Qt.AlignVCenter
                            }
                            HusText {
                                objectName: "testPressedValue"
                                Layout.fillWidth: true
                                horizontalAlignment: Text.AlignRight
                                text: root.pressedCount + qsTr(" 键")
                                font.bold: true
                                font.pixelSize: 15
                                color: root.pressedCount > 0
                                       ? HusTheme.Primary.colorPrimary
                                       : HusTheme.Primary.colorTextPrimary
                            }

                            HusText {
                                text: qsTr("最大同时按下")
                                font.pixelSize: 12
                                color: HusTheme.Primary.colorTextSecondary
                                Layout.alignment: Qt.AlignVCenter
                            }
                            HusText {
                                objectName: "testMaxValue"
                                Layout.fillWidth: true
                                horizontalAlignment: Text.AlignRight
                                text: root.maxSimultaneous + qsTr(" 键")
                                font.bold: true
                                font.pixelSize: 15
                                color: HusTheme.Primary.colorTextPrimary
                            }

                            HusText {
                                text: qsTr("累计按键次数")
                                font.pixelSize: 12
                                color: HusTheme.Primary.colorTextSecondary
                                Layout.alignment: Qt.AlignVCenter
                            }
                            HusText {
                                objectName: "testTotalValue"
                                Layout.fillWidth: true
                                horizontalAlignment: Text.AlignRight
                                text: root.totalPresses + qsTr(" 次")
                                font.bold: true
                                font.pixelSize: 15
                                color: HusTheme.Primary.colorTextPrimary
                            }

                            HusText {
                                text: qsTr("已测试键数")
                                font.pixelSize: 12
                                color: HusTheme.Primary.colorTextSecondary
                                Layout.alignment: Qt.AlignVCenter
                            }
                            HusText {
                                objectName: "testTestedCountValue"
                                Layout.fillWidth: true
                                horizontalAlignment: Text.AlignRight
                                text: root.testedCount + " / " + root.testableCount + qsTr(" 键")
                                font.bold: true
                                font.pixelSize: 15
                                color: HusTheme.Primary.colorTextPrimary
                            }

                            HusText {
                                text: qsTr("最近按键")
                                font.pixelSize: 12
                                color: HusTheme.Primary.colorTextSecondary
                                Layout.alignment: Qt.AlignVCenter
                            }
                            HusText {
                                objectName: "testLastKeyValue"
                                Layout.fillWidth: true
                                horizontalAlignment: Text.AlignRight
                                text: root.lastKeyName
                                font.bold: true
                                font.pixelSize: 15
                                color: HusTheme.Primary.colorTextPrimary
                            }

                            HusText {
                                text: qsTr("APM（3 秒）")
                                font.pixelSize: 12
                                color: HusTheme.Primary.colorTextSecondary
                                Layout.alignment: Qt.AlignVCenter
                            }
                            HusText {
                                objectName: "testApmValue"
                                Layout.fillWidth: true
                                horizontalAlignment: Text.AlignRight
                                text: root.apm + qsTr(" 次/分")
                                font.bold: true
                                font.pixelSize: 15
                                color: HusTheme.Primary.colorTextPrimary
                            }
                        }
                    }

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 16

                        RowLayout {
                            spacing: 6
                            Rectangle {
                                Layout.alignment: Qt.AlignVCenter
                                width: 14
                                height: 14
                                radius: 3
                                color: HusTheme.Primary.colorPrimary
                                border.width: 2
                                border.color: HusTheme.Primary.colorPrimary
                            }
                            HusText {
                                text: qsTr("按下")
                                font.pixelSize: 12
                                color: HusTheme.Primary.colorTextSecondary
                            }
                        }

                        RowLayout {
                            spacing: 6
                            Rectangle {
                                Layout.alignment: Qt.AlignVCenter
                                width: 14
                                height: 14
                                radius: 3
                                color: HusTheme.Primary.colorPrimary
                                opacity: 0.12
                                border.width: 1
                                border.color: HusTheme.Primary.colorBorderSecondary
                            }
                            HusText {
                                text: qsTr("已释放")
                                font.pixelSize: 12
                                color: HusTheme.Primary.colorTextSecondary
                            }
                        }

                        RowLayout {
                            spacing: 6
                            Rectangle {
                                Layout.alignment: Qt.AlignVCenter
                                width: 14
                                height: 14
                                radius: 3
                                color: HusTheme.Primary.colorBgContainer
                                border.width: 1
                                border.color: HusTheme.Primary.colorBorderSecondary
                            }
                            HusText {
                                text: qsTr("未测试")
                                font.pixelSize: 12
                                color: HusTheme.Primary.colorTextSecondary
                            }
                        }

                        Item { Layout.fillWidth: true }
                    }

                    // 成对 warning 色：硬件处理的按键 / 改键后可能无法捕获 / 需窗口在前台
                    HusRectangle {
                        Layout.fillWidth: true
                        implicitHeight: tipsColumn.implicitHeight + 20
                        radius: 8
                        color: HusTheme.isDark ? "#3b2a12" : HusTheme.Primary.colorWarningBg

                        ColumnLayout {
                            id: tipsColumn
                            anchors.left: parent.left
                            anchors.right: parent.right
                            anchors.verticalCenter: parent.verticalCenter
                            anchors.leftMargin: 10
                            anchors.rightMargin: 10
                            spacing: 4

                            HusText {
                                Layout.fillWidth: true
                                text: qsTr("部分按键可能由硬件处理，这些按键无法被捕获。")
                                color: HusTheme.isDark ? "#ffd8a8" : HusTheme.Primary.colorWarningText
                                font.pixelSize: 12
                                wrapMode: Text.WordWrap
                            }
                            HusText {
                                Layout.fillWidth: true
                                text: qsTr("如果您更改过某个按键的绑定，该按键可能无法被正常捕获。")
                                color: HusTheme.isDark ? "#ffd8a8" : HusTheme.Primary.colorWarningText
                                font.pixelSize: 12
                                wrapMode: Text.WordWrap
                            }
                            HusText {
                                Layout.fillWidth: true
                                text: qsTr("测试时需窗口在前台，本页只读本地按键，不与键盘通信。")
                                color: HusTheme.isDark ? "#ffd8a8" : HusTheme.Primary.colorWarningText
                                font.pixelSize: 12
                                wrapMode: Text.WordWrap
                            }
                        }
                    }

                    Item {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                    }
                }
            }
        }
    }
}
