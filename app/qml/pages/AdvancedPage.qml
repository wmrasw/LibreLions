import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic
import HuskarUI.Basic
import "../components"

Item {
    id: root
    clip: true
    // Canonical-only page: all device state comes from this nested
    // CanonicalState.to_dict() view.  The old flat dev map is no longer read.
    property var canonical: ({})
    // 设备就绪：绑定用（orphanVisible / 标题栏）。命令式函数在同一拍里读
    // 派生绑定可能还是旧值，改用 statusOk() 直读 canonical。
    readonly property bool deviceReady: root.statusOk()
    readonly property int sidePanelWidth: 380
    readonly property int keyboardPanelWidth: Math.max(0, width - sidePanelWidth - 54)

    property int currentLayer: 0
    property int selectedIdx: -1
    property int partnerIdx: -1
    property bool pickingPartner: false
    property var selectedItem: null
    property var keyOptions: []
    property var generalOptions: []
    property var dksActionOptions: []

    property int bindType: 0
    property var bindTypes: [
        { "label": qsTr("MT 按住/单击") },
        { "label": qsTr("DKS 动态键程") },
        { "label": qsTr("TGL 切换开关") },
        { "label": qsTr("RS 快速触发") },
        { "label": qsTr("OKS 单键") },
        { "label": qsTr("SOCD 配对") },
        { "label": qsTr("宏") }
    ]
    property var socdModes: [
        { "label": qsTr("最后输入优先 (last)") },
        { "label": qsTr("按键1优先 (key1)") },
        { "label": qsTr("按键2优先 (key2)") },
        { "label": qsTr("抵消 (neutral)") }
    ]
    property var socdModeKeys: ["last", "key1", "key2", "neutral"]

    property int mtTapIndex: -1
    property int mtHoldIndex: -1
    property int mtDelay: 10
    property int dksA1: -1
    property int dksA2: -1
    property int dksA3: -1
    property int dksA4: -1
    property real dksD1: 1.0
    property real dksD2: 3.5
    property real dksD3: 3.5
    property real dksD4: 1.0
    property int dksM1: 0
    property int dksM2: 0
    property int dksM3: 0
    property int dksM4: 0
    property var dksOriginalMasks: []
    property bool dksMasksDirty: false
    property int dragRow: -1
    property int dragStartCol: 0
    property int dragEndCol: 0
    property bool dragActive: false
    readonly property bool hasDksMask: (dksM1 | dksM2 | dksM3 | dksM4) !== 0
    readonly property int nonCanonicalMaskBits: (dksM1 | dksM2 | dksM3 | dksM4) & 0x124
    readonly property bool hasAction: dksA1 >= 0 || dksA2 >= 0 || dksA3 >= 0 || dksA4 >= 0
    readonly property var dksDepthIcons: ["↓", "⤓", "↑", "⤒"]
    readonly property var dksDepthNames: [qsTr("开下"), qsTr("下底"), qsTr("开上"), qsTr("上顶")]

    function dksDepthValue(i) {
        return [dksD1, dksD2, dksD3, dksD4][i];
    }

    function dksDepthName(i) {
        return dksDepthIcons[i] + " " + dksDepthNames[i];
    }

    function dksDepthHeader(i) {
        return dksDepthIcons[i] + " " + dksDepthValue(i).toFixed(2);
    }

    function dksActionIndexForRow(i) {
        return [dksA1, dksA2, dksA3, dksA4][i];
    }

    function dksActionLabel(i) {
        var idx = dksActionIndexForRow(i);
        return idx >= 0 ? dksActionOptions[idx].label : "";
    }

    function dksActionToken(i) {
        var idx = dksActionIndexForRow(i);
        return idx >= 0 ? dksActionOptions[idx].token : "NONE";
    }

    function optionIndexForLabelOrToken(label) {
        for (var i = 0; i < dksActionOptions.length; i++) {
            var o = dksActionOptions[i];
            if (o.label === label || String(o.token).toUpperCase() === String(label).toUpperCase())
                return i;
        }
        return -1;
    }
    property int tglIndex: -1
    property int socdModeIndex: 0
    property var liveBinding: null
    property int macroNumber: 1

    property int orphanMtCount: 0
    property int orphanTglCount: 0
    property int orphanDskCount: 0
    property int orphanTotal: 0
    property bool orphanChecking: false
    property bool orphanCleaning: false
    property string orphanCheckedSlotKey: ""
    readonly property bool orphanVisible: root.deviceReady && root.orphanTotal > 0

    // 键盘布局条目只读 nested canonical.layout；空 canonical / 无设备时为 []。
    readonly property var layoutEntries: {
        var entries = root.canonicalList("layout");
        return entries ? entries : [];
    }

    // 层名 / 层数只读 nested canonical.catalogs.layerNames 与 canonical.limits.layers；
    // 缺失时回退 NANO68 的 4 层常量（安全兜底）。
    readonly property var layerNames: {
        var out = [];
        var catalog = root.canonicalSection("catalogs");
        var src = catalog ? catalog.layerNames : null;
        if (src && typeof src !== "string" && typeof src.length === "number") {
            for (var i = 0; i < src.length; i++)
                out.push(String(src[i]));
        }
        if (out.length === 0)
            out = [qsTr("普通层"), "FN1", "FN2(Mac)", "FN3"];
        return out;
    }
    readonly property int layerCount: {
        var n = 0;
        var layers = root.limitValue("layers");
        if (typeof layers === "number" && layers > 0)
            n = Math.floor(layers);
        if (n <= 0)
            n = root.layerNames.length;
        return Math.max(1, Math.min(n, root.layerNames.length));
    }

    // 键盘几何只读 nested canonical.board；缺失时回退 NANO68 的 16 × 5 常量。
    readonly property int boardW: {
        var board = root.canonicalSection("board");
        if (board && typeof board.boardW === "number")
            return board.boardW;
        return 16;
    }
    readonly property int boardH: {
        var board = root.canonicalSection("board");
        if (board && typeof board.boardH === "number")
            return board.boardH;
        return 5;
    }

    // 直接读 canonical.status.ok（不走派生绑定）：onCanonicalChanged 同一拍内
    // 派生绑定可能尚未刷新，该函数返回最新状态。
    function statusOk() {
        var status = root.canonicalSection("status");
        return !!(status && status.ok === true);
    }

    // Nested canonical 安全读取：只接受 object（数组由 canonicalList 读取）；
    // 空 canonical / 无设备时返回 null，由各取值函数回退 NANO68 常量。
    function canonicalSection(name) {
        var canonical = root.canonical;
        if (!canonical || typeof canonical !== "object")
            return null;
        var section = canonical[name];
        return (section && typeof section === "object") ? section : null;
    }

    function canonicalList(name) {
        var section = root.canonicalSection(name);
        if (!section || typeof section.length !== "number" || section.length <= 0)
            return null;
        return section;
    }

    // limits 逐键读取：canonical.limits 缺该键时返回 undefined，由调用方兜底。
    function limitValue(key) {
        var limits = root.canonicalSection("limits");
        if (limits && typeof limits === "object")
            return limits[key];
        return undefined;
    }

    // 槽位 used/total 只读 nested canonical.slots；缺失 total 时按 NANO68 的
    // 32 槽回退（见 slotTotal）。
    function slotInfo(name) {
        return slotEntry(root.canonicalSection("slots"), name);
    }

    function slotEntry(slots, name) {
        if (!slots || typeof slots !== "object")
            return null;
        var info = slots[name];
        return (info && typeof info === "object") ? info : null;
    }

    // 是否拿到任何槽位数据（canonical.slots）：孤儿检测在完全没有槽位数据时
    // 保持不读设备。
    function slotDataAvailable() {
        var slots = root.canonicalSection("slots");
        return !!(slots && (slots.mt !== undefined || slots.dks !== undefined
                            || slots.tgl !== undefined));
    }

    // Phase 0 能力门控：只读 canonical.capabilities；缺该键时保持可见
    // （NANO68 全能力 → 视觉不变）。
    function featureEnabled(capKey) {
        var value = capabilityFlag(root.canonicalSection("capabilities"), capKey);
        return value === undefined ? true : value === true;
    }

    function capabilityFlag(caps, capKey) {
        if (!caps || typeof caps !== "object")
            return undefined;
        var value = caps[capKey];
        if (value === undefined && typeof capKey === "string" && capKey.indexOf(".") > 0)
            value = caps[capKey.split(".")[0]];
        return value;
    }

    function slotUsed(name) {
        var info = slotInfo(name);
        return (info && typeof info.used === "number") ? info.used : 0;
    }

    function slotTotal(name) {
        var info = slotInfo(name);
        return (info && typeof info.total === "number" && info.total > 0) ? info.total : 32;
    }

    // 设备层数可能少于 NANO68 的 4 层：把当前层夹在 [0, layerCount-1]。
    function clampCurrentLayer() {
        if (root.currentLayer >= root.layerCount)
            root.currentLayer = root.layerCount - 1;
        else if (root.currentLayer < 0)
            root.currentLayer = 0;
    }

    // 直接读 canonical.layout（不走 layoutEntries 派生绑定）：onCanonicalChanged
    // 同一拍内派生绑定可能尚未刷新，会读到上一次的布局。
    function findLayoutEntry(idx) {
        var entries = root.canonicalList("layout");
        if (!entries)
            return null;
        for (var i = 0; i < entries.length; i++) {
            if (entries[i].idx === idx)
                return entries[i];
        }
        return null;
    }

    function currentBinding() {
        if (liveBinding && liveBinding.index === selectedIdx && liveBinding.layer === currentLayer)
            return liveBinding.binding || { "kind": "none" };
        if (!selectedItem || !selectedItem.adv) return { "kind": "none" };
        var b = selectedItem.adv[currentLayer];
        return b ? b : { "kind": "none" };
    }

    function reloadSelectedBinding() {
        liveBinding = null;
        if (selectedIdx < 0) {
            refreshSelected();
            return;
        }
        var result = backend.readAdvancedKey(currentLayer, selectedIdx);
        if (result && result.ok === true)
            liveBinding = result;
        refreshSelected();
    }

    function optionIndexForLabel(label) {
        for (var i = 0; i < generalOptions.length; i++) {
            if (generalOptions[i].label === label) return i;
        }
        return -1;
    }

    function bindTypeDescription(type) {
        switch (type) {
        case 0:
            return qsTr("MT：单击和长按可以绑定不同功能。长按目标也可以是切层；因为需要等待判定单击，单击触发会比普通按键稍慢。");
        case 1:
            return qsTr("DKS：根据按压深度和松开程度，把一个按键绑定到 1 至 4 种功能，可为不同深度区间设置不同动作。");
        case 2:
            return qsTr("TGL：按一次持续触发该键，再按一次取消触发。");
        case 3:
            return qsTr("RS：监控两个键的按压深度。例如 A 与 D 绑定，按住 A 后若 D 比 A 按得更深，D 会立即触发；释放 D 后恢复 A。");
        case 4:
            return qsTr("OKS：两个键互相绑定，释放其中一个时触发另一个。例如 A 与 D 绑定，释放 D 会触发 A，释放 A 也会触发 D。");
        case 5:
            return qsTr("SOCD：处理两个对立键同时按下时的输入冲突。例如同时按 A 和 D，会根据所选模式决定最终输出。");
        case 6:
            return qsTr("宏：按下该键时执行已保存的宏步骤。");
        }
        return "";
    }

    function bindingText() {
        var b = currentBinding();
        switch (b.kind) {
        case "key": return qsTr("普通键：") + b.label;
        case "mt": return qsTr("MT：单击 ") + b.tap + qsTr(" / 按住 ") + b.hold + " (" + b.delay + "ms)";
        case "dks": return qsTr("DKS：4 段（掩码 ") + maskHex(dksM1) + " / " + maskHex(dksM2) + " / " + maskHex(dksM3) + " / " + maskHex(dksM4) + ")";
        case "tgl": return qsTr("TGL：切换 ") + b.target;
        case "rs": return qsTr("RS 快速触发：与 #") + b.partner + " (" + b.partnerLabel + qsTr(") 配对");
        case "oks": return qsTr("OKS 单键：与 #") + b.partner + " (" + b.partnerLabel + qsTr(") 配对");
        case "socd": return qsTr("SOCD：与 #") + b.partner + " (" + b.partnerLabel + qsTr(") 配对");
        case "macro": return qsTr("宏：M") + b.number;
        case "fn": return qsTr("FN 功能：") + b.label;
        default: return "—";
        }
    }

    function dksMaskValue(i) {
        if (i === 0) return dksM1;
        if (i === 1) return dksM2;
        if (i === 2) return dksM3;
        return dksM4;
    }

    function setDksMaskValue(i, v) {
        dksMasksDirty = true;
        v = v & 0x3FF;
        if (i === 0) dksM1 = v;
        else if (i === 1) dksM2 = v;
        else if (i === 2) dksM3 = v;
        else dksM4 = v;
    }

    readonly property var dksColMasks: [0x3, 0x18, 0xC0, 0x200]

    function dksColMask(col) {
        return dksColMasks[col];
    }

    function colFromX(x, w) {
        var c = Math.floor(x / (w / 4));
        if (c < 0) c = 0;
        if (c > 3) c = 3;
        return c;
    }

    function beginMaskDrag(row, x, w) {
        dragRow = row;
        dragStartCol = colFromX(x, w);
        dragEndCol = dragStartCol;
        dragActive = true;
    }

    function updateMaskDrag(x, w) {
        if (!dragActive) return;
        dragEndCol = colFromX(x, w);
    }

    function endMaskDrag() {
        if (!dragActive) return;
        var lo = Math.min(dragStartCol, dragEndCol);
        var hi = Math.max(dragStartCol, dragEndCol);
        var mask = 0;
        for (var i = lo; i <= hi; i++) mask |= dksColMask(i);
        setDksMaskValue(dragRow, mask);
        dragActive = false;
        dragRow = -1;
    }

    function cancelMaskDrag() {
        dragActive = false;
        dragRow = -1;
    }

    function resetDksMasks() {
        dksMasksDirty = true;
        dksM1 = 0;
        dksM2 = 0;
        dksM3 = 0;
        dksM4 = 0;
    }

    function maskHex(v) {
        var s = (v & 0x3FF).toString(16).toUpperCase();
        while (s.length < 3) s = "0" + s;
        return "0x" + s;
    }

    function kindToBindType(kind) {
        switch (kind) {
        case "mt": return 0;
        case "dks": return 1;
        case "tgl": return 2;
        case "rs": return 3;
        case "oks": return 4;
        case "socd": return 5;
        case "macro": return 6;
        }
        return 0;
    }

    function syncSocdSelect() {
        if (socdModeSelect && socdModeSelect.currentIndex !== socdModeIndex)
            socdModeSelect.currentIndex = socdModeIndex;
    }

    function snapMtDelay(value) {
        var snapped = Math.round(Number(value) / 10) * 10;
        return Math.max(10, Math.min(1000, snapped));
    }

    function resetForm() {
        pickingPartner = false;
        partnerIdx = -1;
        mtTapIndex = -1;
        mtHoldIndex = -1;
        mtDelay = 10;
        dksA1 = dksA2 = dksA3 = dksA4 = -1;
        dksD1 = 1.0; dksD2 = 3.5; dksD3 = 3.5; dksD4 = 1.0;
        dksM1 = 0; dksM2 = 0; dksM3 = 0; dksM4 = 0;
        dksOriginalMasks = [];
        dksMasksDirty = false;
        tglIndex = -1;
        socdModeIndex = 0;
        macroNumber = 1;
    }

    // 用户点选或清除后，HusSelect.currentIndex 上原有的绑定会被断开；
    // 切换按键 / 重新读取绑定（refreshSelected）时用命令式回写，保证下拉框始终显示页面状态。
    // 回写与 onCurrentIndexChanged 的守卫配合，不会反向触发保存或死循环。
    function syncFormSelects() {
        if (mtTapSelect && mtTapSelect.currentIndex !== mtTapIndex)
            mtTapSelect.currentIndex = mtTapIndex;
        if (mtHoldSelect && mtHoldSelect.currentIndex !== mtHoldIndex)
            mtHoldSelect.currentIndex = mtHoldIndex;
        if (tglSelect && tglSelect.currentIndex !== tglIndex)
            tglSelect.currentIndex = tglIndex;
        var dksSelects = [dksAction0, dksAction1, dksAction2, dksAction3];
        var dksIndices = [dksA1, dksA2, dksA3, dksA4];
        for (var i = 0; i < dksSelects.length; ++i) {
            if (dksSelects[i] && dksSelects[i].currentIndex !== dksIndices[i])
                dksSelects[i].currentIndex = dksIndices[i];
        }
    }

    function refreshSelected() {
        if (selectedIdx < 0) {
            selectedItem = null;
            resetForm();
            syncFormSelects();
            return;
        }
        selectedItem = findLayoutEntry(selectedIdx);
        resetForm();
        var b = currentBinding();
        if (b.kind !== "key")
            bindType = kindToBindType(b.kind);
        if (bindTypeSelect)
            bindTypeSelect.currentIndex = bindType;
        pickingPartner = false;
        partnerIdx = (b.kind === "rs" || b.kind === "oks" || b.kind === "socd") ? b.partner : -1;
        if (b.kind === "socd") {
            var modeIndex = root.socdModeKeys.indexOf(b.socdMode);
            socdModeIndex = modeIndex >= 0 ? modeIndex : 0;
            syncSocdSelect();
        }
        if (b.kind === "mt") {
            mtDelay = b.delay;
            mtTapIndex = optionIndexForLabel(b.tap);
            mtHoldIndex = optionIndexForLabel(b.hold);
        } else if (b.kind === "dks") {
            if (b.depths.length === 4) {
                dksD1 = b.depths[0] / 10.0;
                dksD2 = b.depths[1] / 10.0;
                dksD3 = b.depths[2] / 10.0;
                dksD4 = b.depths[3] / 10.0;
            }
            if (b.masks && b.masks.length === 4) {
                dksOriginalMasks = b.masks.slice();
                dksM1 = b.masks[0];
                dksM2 = b.masks[1];
                dksM3 = b.masks[2];
                dksM4 = b.masks[3];
            }
            if (b.actions && b.actions.length === 4) {
                dksA1 = optionIndexForLabelOrToken(b.actions[0]);
                dksA2 = optionIndexForLabelOrToken(b.actions[1]);
                dksA3 = optionIndexForLabelOrToken(b.actions[2]);
                dksA4 = optionIndexForLabelOrToken(b.actions[3]);
            }
        } else if (b.kind === "tgl") {
            tglIndex = optionIndexForLabel(b.target);
        } else if (b.kind === "macro") {
            macroNumber = b.number;
        }
        syncFormSelects();
    }

    function onKeyClicked(idx) {
        if (pickingPartner) {
            partnerIdx = idx;
            pickingPartner = false;
        } else {
            selectedIdx = idx;
            reloadSelectedBinding();
        }
    }

    function bindingKindName(kind) {
        switch (kind) {
        case "mt": return "MT";
        case "dks": return "DKS";
        case "tgl": return "TGL";
        case "rs": return "RS";
        case "oks": return "OKS";
        case "socd": return "SOCD";
        case "macro": return qsTr("宏");
        case "fn": return qsTr("FN 功能");
        }
        return "";
    }

    function bindingAt(idx) {
        if (idx < 0)
            return null;
        var entries = root.layoutEntries;
        for (var i = 0; i < entries.length; i++) {
            if (entries[i].idx === idx && entries[i].adv)
                return entries[i].adv[currentLayer];
        }
        return null;
    }

    function selectedConflictText() {
        if (selectedIdx < 0) return "";
        var b = currentBinding();
        if (!b || b.kind === "key" || b.kind === "none") return "";
        if (kindToBindType(b.kind) === bindType) return "";
        var name = bindingKindName(b.kind);
        if (name === "") return "";
        return qsTr("该键已被 ") + name + qsTr(" 占用，应用新绑定会先解除旧高级键。");
    }

    function partnerConflictText() {
        if (selectedIdx < 0 || partnerIdx < 0 || bindType < 3 || bindType > 5) return "";
        var requested = bindType === 3 ? "rs" : (bindType === 4 ? "oks" : "socd");
        var b = currentBinding();
        if (b && b.kind === requested && b.partner === partnerIdx) return "";
        var pb = bindingAt(partnerIdx);
        if (!pb || pb.kind === "key" || pb.kind === "none") return "";
        var name = bindingKindName(pb.kind);
        if (name === "") return "";
        return qsTr("搭档键 #") + partnerIdx + qsTr(" 已被 ") + name + qsTr(" 占用，请先解除该搭档键的高级键。");
    }

    function conflictText() {
        var parts = [];
        var selected = selectedConflictText();
        var partner = partnerConflictText();
        if (selected !== "") parts.push(selected);
        if (partner !== "") parts.push(partner);
        return parts.join(" ");
    }

    function applyBinding() {
        if (selectedIdx < 0) return;
        if (conflictText() !== "") {
            conflictConfirm.open();
            return;
        }
        doApplyBinding();
    }

    // 异步高级键绑定：新后端提供 *Async（后台写入，立即返回 {pending:true}），
    // 完成/失败由 operationFinished("advancedBind") 复位 applyingBinding；
    // 旧后端没有 *Async 时回退同步槽，行为/消息与之前完全一致。
    property bool applyingBinding: false

    function startBinding(pending) {
        if (pending && pending.ok === true) {
            root.applyingBinding = true;
            return;
        }
        // 请求当场被拒绝（已有操作进行中 / 线程不可用）：提示并复位。
        root.applyingBinding = false;
        if (pending && pending.message)
            backend.showToast(pending.message);
    }

    function doApplyBinding() {
        var b = currentBinding();
        if (bindType === 0) {
            if (mtTapIndex < 0 || mtHoldIndex < 0) return;
            var tapToken = generalOptions[mtTapIndex].token;
            var holdToken = generalOptions[mtHoldIndex].token;
            var delay = Math.round(mtDelay);
            if (typeof backend.bindMTAsync === "function") {
                startBinding(backend.bindMTAsync(currentLayer, selectedIdx,
                                                 tapToken, holdToken, delay));
                return;
            }
            backend.bindMT(currentLayer, selectedIdx, tapToken, holdToken, delay);
        } else if (bindType === 1) {
            if (!hasAction) return;
            if (!hasDksMask) return;
            var tokens = [dksActionToken(0), dksActionToken(1), dksActionToken(2), dksActionToken(3)];
            var masks = [dksM1, dksM2, dksM3, dksM4];
            if (!dksMasksDirty && dksOriginalMasks.length === 4)
                masks = dksOriginalMasks.slice();
            for (var i = 0; i < 4; i++)
                if (tokens[i] === "NONE") masks[i] = 0;
            if (typeof backend.bindDKSAsync === "function") {
                startBinding(backend.bindDKSAsync(currentLayer, selectedIdx,
                                                  tokens[0], tokens[1], tokens[2], tokens[3],
                                                  dksD1, dksD2, dksD3, dksD4,
                                                  masks[0], masks[1], masks[2], masks[3]));
                return;
            }
            backend.bindDKS(currentLayer, selectedIdx,
                            tokens[0], tokens[1], tokens[2], tokens[3],
                            dksD1, dksD2, dksD3, dksD4,
                            masks[0], masks[1], masks[2], masks[3]);
        } else if (bindType === 2) {
            if (tglIndex < 0) return;
            var tglToken = generalOptions[tglIndex].token;
            if (typeof backend.bindTGLAsync === "function") {
                startBinding(backend.bindTGLAsync(currentLayer, selectedIdx, tglToken));
                return;
            }
            backend.bindTGL(currentLayer, selectedIdx, tglToken);
        } else if (bindType === 3 || bindType === 4 || bindType === 5) {
            if (partnerIdx < 0) return;
            var kind = bindType === 3 ? "rs" : (bindType === 4 ? "oks" : "socd");
            var modeIndex = (socdModeSelect && socdModeSelect.currentIndex >= 0)
                            ? socdModeSelect.currentIndex : socdModeIndex;
            var mode = socdModeKeys[modeIndex];
            if (typeof backend.bindPairAsync === "function") {
                startBinding(backend.bindPairAsync(currentLayer, selectedIdx,
                                                   partnerIdx, kind, mode));
                return;
            }
            backend.bindPair(currentLayer, selectedIdx, partnerIdx, kind, mode);
        } else {
            if (typeof backend.bindMacroAsync === "function") {
                startBinding(backend.bindMacroAsync(currentLayer, selectedIdx, macroNumber));
                return;
            }
            backend.bindMacro(currentLayer, selectedIdx, macroNumber);
        }
    }

    function notifyOrphanResult(r) {
        if (!r || !r.message) return;
        var text = String(r.message);
        if (backend.message !== text && backend.message.indexOf(text) < 0)
            backend.showToast(text);
    }

    function clearOrphanState() {
        orphanMtCount = 0;
        orphanTglCount = 0;
        orphanDskCount = 0;
        orphanTotal = 0;
    }

    // 直接读 root.canonical 而不是派生绑定：onCanonicalChanged 里依赖绑定可能
    // 尚未刷新，读到上一次的状态。槽位数据只读 canonical.slots（见 slotInfo）。
    function orphanSlotsInUseNow() {
        if (!root.statusOk() || !root.slotDataAvailable()) return false;
        return root.slotUsed("mt") > 0 || root.slotUsed("dks") > 0 || root.slotUsed("tgl") > 0;
    }

    function orphanSlotKeyNow() {
        if (!root.statusOk() || !root.slotDataAvailable()) return "";
        return root.slotUsed("mt") + "/" + root.slotUsed("dks") + "/" + root.slotUsed("tgl");
    }

    // 只有「页面可见 + 设备在线 + 确有槽位被占用 + 占用情况和上次检测不同」时
    // 才值得新开 HID 会话读整机；其余情况直接跳过，避免主线程无谓卡顿。
    function scheduleOrphanCheck() {
        if (!visible) {
            orphanCheckTimer.stop();
            return;
        }
        if (!root.statusOk()) {
            orphanCheckTimer.stop();
            clearOrphanState();
            orphanCheckedSlotKey = "";
            return;
        }
        if (!orphanSlotsInUseNow()) {
            // used 全为 0：不打开设备读取，直接判定无孤儿
            orphanCheckTimer.stop();
            clearOrphanState();
            orphanCheckedSlotKey = orphanSlotKeyNow();
            return;
        }
        if (orphanSlotKeyNow() === root.orphanCheckedSlotKey) {
            // 槽位占用没变化，复用上次结论，不做设备读取
            orphanCheckTimer.stop();
            return;
        }
        orphanCheckTimer.restart();
    }

    function refreshOrphanReport() {
        if (orphanChecking) return;
        if (!visible || !root.statusOk()) {
            clearOrphanState();
            orphanCheckedSlotKey = "";
            return;
        }
        if (!orphanSlotsInUseNow()) {
            clearOrphanState();
            orphanCheckedSlotKey = orphanSlotKeyNow();
            return;
        }
        var key = orphanSlotKeyNow();
        orphanChecking = true;
        var r = backend.orphanReport();
        orphanChecking = false;
        if (!r || r.ok !== true) {
            clearOrphanState();
            orphanCheckedSlotKey = "";
            return;
        }
        orphanCheckedSlotKey = key;
        orphanMtCount = r.mt ? r.mt.length : 0;
        orphanTglCount = r.tgl ? r.tgl.length : 0;
        orphanDskCount = r.dsk ? r.dsk.length : 0;
        orphanTotal = orphanMtCount + orphanTglCount + orphanDskCount;
    }

    function performOrphanClean() {
        if (orphanCleaning) return;
        orphanCleaning = true;
        var r = backend.cleanOrphanSlots();
        orphanCleaning = false;
        if (r && r.ok === true) {
            // cleanOrphanSlots 内部已 _refresh_after_write() 触发 updated（backend.py:1377），
            // Main 会据此刷新 canonical；这里只立即重读一次孤儿报告并取消待执行的防抖检测。
            orphanCheckTimer.stop();
            refreshOrphanReport();
        } else {
            notifyOrphanResult(r);
        }
    }

    onCanonicalChanged: {
        clampCurrentLayer();
        liveBinding = null;
        refreshSelected();
        scheduleOrphanCheck();
    }
    onLayerCountChanged: clampCurrentLayer()
    onSelectedIdxChanged: refreshSelected()
    onVisibleChanged: {
        if (!visible) {
            selectedIdx = -1;
            liveBinding = null;
            refreshSelected();
            orphanCheckTimer.stop();
        } else {
            // 重新进入页面时回到普通层；选中键在离开页面时已清空。
            currentLayer = 0;
            if (advancedPanelFlick)
                advancedPanelFlick.contentY = 0;
            scheduleOrphanCheck();
        }
    }

    Component.onCompleted: {
        keyOptions = backend.keyOptions();
        var out = [];
        for (var i = 0; i < keyOptions.length; i++) {
            var g = keyOptions[i].group;
            if (g === qsTr("字母") || g === qsTr("数字") || g === qsTr("功能") || g === qsTr("功能键") || g === qsTr("修饰键"))
                out.push(keyOptions[i]);
        }
        generalOptions = out;
        dksActionOptions = out;
        clampCurrentLayer();
        refreshSelected();
        scheduleOrphanCheck();
    }

    // 后台高级键绑定结束（成功/失败）后复位本地“应用中”状态：结果消息与
    // canonical（成功回读后 apply）都由 backend 完成，这里只收尾瞬时状态。
    Connections {
        // 旧后端没有该信号时 target 置空，避免 QML 对不存在的信号产生告警。
        target: typeof backend.operationFinished !== "undefined" ? backend : null
        function onOperationFinished(op, result) {
            if (op !== "advancedBind")
                return;
            root.applyingBinding = false;
        }
    }


    RowLayout {
        anchors.fill: parent
        anchors.margins: 20
        spacing: 6

        HusRectangle {
            Layout.fillHeight: true
            Layout.fillWidth: true
            Layout.preferredWidth: root.keyboardPanelWidth
            Layout.maximumWidth: root.keyboardPanelWidth
            Layout.minimumWidth: 0
            color: "transparent"
            border.width: 0

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 14
                spacing: 10

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 10
                    HusText {
                        Layout.fillWidth: true
                        Layout.minimumWidth: 80
                        elide: Text.ElideRight
                        text: root.deviceReady ? (qsTr("键盘图 · MT ") + root.slotUsed("mt") + "/" + root.slotTotal("mt")
                                                + " · DKS " + root.slotUsed("dks") + "/" + root.slotTotal("dks")
                                                + " · TGL " + root.slotUsed("tgl") + "/" + root.slotTotal("tgl"))
                                               : qsTr("键盘图")
                        font.bold: true
                        color: HusTheme.Primary.colorTextPrimary
                    }
                    Repeater {
                        model: root.layerCount
                        delegate: HusButton {
                            focusPolicy: Qt.NoFocus
                            text: root.layerNames[index]
                            type: root.currentLayer === index ? HusButton.Type_Primary : HusButton.Type_Default
                            onClicked: {
                                root.currentLayer = index;
                                root.reloadSelectedBinding();
                            }
                        }
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8
                    visible: root.orphanVisible

                    HusText {
                        Layout.fillWidth: true
                        Layout.minimumWidth: 0
                        text: qsTr("⚠ 检测到 ") + root.orphanTotal + qsTr(" 个未被键位引用的高级键槽位")
                        color: HusTheme.isDark ? HusTheme.Primary.colorWarning : HusTheme.Primary.colorWarningText
                        font.pixelSize: 11
                        wrapMode: Text.WordWrap
                    }
                    HusButton {
                        objectName: "orphanCleanButton"
                        focusPolicy: Qt.NoFocus
                        text: qsTr("清理")
                        sizeHint: "small"
                        onClicked: orphanCleanConfirm.open()
                    }
                }

                HusText {
                    Layout.fillWidth: true
                    text: root.pickingPartner
                          ? qsTr("请点击键盘图选择搭档键（ESC 取消）")
                          : qsTr("点击键盘图选择按键 → 右侧设置高级键；黄色边框为当前配对搭档键。")
                    color: root.pickingPartner
                           ? (HusTheme.isDark ? HusTheme.Primary.colorWarning : HusTheme.Primary.colorWarningText)
                           : HusTheme.Primary.colorTextTertiary
                    font.pixelSize: 11
                    wrapMode: Text.WordWrap
                }

                KeyboardView {
                    objectName: "kbView"
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    Layout.minimumWidth: 0
                    layout: root.layoutEntries
                    boardW: root.boardW
                    boardH: root.boardH
                    currentLayer: root.currentLayer
                    selectedIdx: root.selectedIdx
                    partnerIdx: root.partnerIdx
                    onKeyClicked: (idx) => root.onKeyClicked(idx)
                    onBackgroundClicked: {
                        root.selectedIdx = -1;
                        root.pickingPartner = false;
                        root.refreshSelected();
                    }
                }
            }
        }

        Rectangle {
            Layout.fillHeight: true
            Layout.preferredWidth: 1
            color: HusTheme.Primary.colorBorder
        }

        HusRectangle {
            Layout.fillHeight: true
            Layout.preferredWidth: root.sidePanelWidth
            Layout.minimumWidth: 250
            Layout.maximumWidth: 380
            color: HusTheme.Primary.colorBgContainer
            radius: HusTheme.Primary.radiusPrimaryLG
            border.width: 0

            Flickable {
                id: advancedPanelFlick
                anchors.fill: parent
                contentWidth: width
                contentHeight: panel.implicitHeight + 28
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: ScrollBar {}

                ColumnLayout {
                    id: panel
                    width: parent.width - 28
                    x: 14
                    y: 14
                    spacing: 10

                    HusText {
                        text: qsTr("高级键设置")
                        font.bold: true
                        color: HusTheme.Primary.colorTextPrimary
                    }

                    HusText {
                        Layout.fillWidth: true
                        text: root.selectedItem === null
                              ? qsTr("未选择按键（点击左侧键盘图选择）")
                              : (qsTr("物理键：") + root.selectedItem.display + qsTr(" · 矩阵 #") + root.selectedIdx + " · " + root.layerNames[root.currentLayer])
                        color: HusTheme.Primary.colorTextSecondary
                        wrapMode: Text.WordWrap
                    }

                    HusText {
                        Layout.fillWidth: true
                        text: qsTr("当前绑定：") + root.bindingText()
                        color: HusTheme.Primary.colorTextPrimary
                        wrapMode: Text.WordWrap
                        font.bold: true
                    }

                    
                    HusSelect {
                        id: bindTypeSelect
                        objectName: "bindSelect"
                        Layout.fillWidth: true
                        visible: root.selectedItem !== null
                        model: root.bindTypes
                        currentIndex: root.bindType
                        // 高级键必须属于 7 种绑定类型之一，类型决定下方表单；清除会造成「无类型」的模糊状态。
                        clearEnabled: false
                        onActivated: (index) => root.bindType = index
                    }

                    HusText {
                        Layout.fillWidth: true
                        visible: root.selectedItem !== null
                        text: root.bindTypeDescription(root.bindType)
                        color: HusTheme.Primary.colorTextTertiary
                        font.pixelSize: 12
                        wrapMode: Text.WordWrap
                    }

                    HusText {
                        Layout.fillWidth: true
                        visible: root.selectedItem === null
                        text: qsTr("请先在键盘图上点击一个按键。")
                        color: HusTheme.Primary.colorTextTertiary
                        wrapMode: Text.WordWrap
                    }

                    // ---- MT ----
                    GridLayout {
                        columns: 2
                        Layout.fillWidth: true
                        columnSpacing: 10
                        rowSpacing: 8
                        visible: root.selectedItem !== null && root.bindType === 0
                        HusText { text: qsTr("单击"); color: HusTheme.Primary.colorTextSecondary }
                        LSelect { id: mtTapSelect; objectName: "mtTapSelect"
                            Layout.fillWidth: true
                            placeholderText: qsTr("请选择按键")
                            model: root.generalOptions
                            currentIndex: root.mtTapIndex
                            onCurrentIndexChanged: if (currentIndex !== root.mtTapIndex) root.mtTapIndex = currentIndex
                            onActivated: (index) => root.mtTapIndex = index
                        }
                        HusText { text: qsTr("按住"); color: HusTheme.Primary.colorTextSecondary }
                        LSelect { id: mtHoldSelect; objectName: "mtHoldSelect"
                            Layout.fillWidth: true
                            placeholderText: qsTr("请选择按键")
                            model: root.generalOptions
                            currentIndex: root.mtHoldIndex
                            onCurrentIndexChanged: if (currentIndex !== root.mtHoldIndex) root.mtHoldIndex = currentIndex
                            onActivated: (index) => root.mtHoldIndex = index
                        }
                        HusText { text: qsTr("判定延迟"); color: HusTheme.Primary.colorTextSecondary }
                        HusInputNumber {
                            Layout.fillWidth: true
                            min: 10
                            max: 1000
                            step: 10
                            value: root.mtDelay
                            onValueChanged: {
                                var snapped = root.snapMtDelay(value);
                                if (root.mtDelay !== snapped)
                                    root.mtDelay = snapped;
                            }
                        }
                    }

                    // ---- DKS ----
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 8
                        visible: root.selectedItem !== null && root.bindType === 1

                        HusText { text: qsTr("4 个深度点（mm）与动作"); color: HusTheme.Primary.colorTextTertiary; font.pixelSize: 12 }

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 6
                            Item { Layout.preferredWidth: 32 }
                            Repeater {
                                model: 4
                                delegate: HusText {
                                    Layout.fillWidth: true
                                    horizontalAlignment: Text.AlignHCenter
                                    text: root.dksDepthName(index)
                                    color: HusTheme.Primary.colorTextTertiary
                                    font.pixelSize: 10
                                }
                            }
                        }

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 6
                            HusText { text: qsTr("深度"); color: HusTheme.Primary.colorTextTertiary; Layout.preferredWidth: 32 }
                            HusInputNumber { Layout.fillWidth: true; Layout.minimumWidth: 36; min: 0.1; max: 3.5; step: 0.1; precision: 1; value: root.dksD1; onValueChanged: if (Math.abs(root.dksD1 - value) > 0.001) root.dksD1 = value }
                            HusInputNumber { Layout.fillWidth: true; Layout.minimumWidth: 36; min: 0.1; max: 3.5; step: 0.1; precision: 1; value: root.dksD2; onValueChanged: if (Math.abs(root.dksD2 - value) > 0.001) root.dksD2 = value }
                            HusInputNumber { Layout.fillWidth: true; Layout.minimumWidth: 36; min: 0.1; max: 3.5; step: 0.1; precision: 1; value: root.dksD3; onValueChanged: if (Math.abs(root.dksD3 - value) > 0.001) root.dksD3 = value }
                            HusInputNumber { Layout.fillWidth: true; Layout.minimumWidth: 36; min: 0.1; max: 3.5; step: 0.1; precision: 1; value: root.dksD4; onValueChanged: if (Math.abs(root.dksD4 - value) > 0.001) root.dksD4 = value }
                        }

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 6
                            HusText { text: qsTr("动作"); color: HusTheme.Primary.colorTextTertiary; Layout.preferredWidth: 32 }
                            LSelect { id: dksAction0; objectName: "dksAction0"; Layout.fillWidth: true; Layout.minimumWidth: 36; placeholderText: qsTr("空"); model: root.dksActionOptions; currentIndex: root.dksA1; onCurrentIndexChanged: if (currentIndex !== root.dksA1) root.dksA1 = currentIndex; onActivated: (index) => root.dksA1 = index }
                            LSelect { id: dksAction1; objectName: "dksAction1"; Layout.fillWidth: true; Layout.minimumWidth: 36; placeholderText: qsTr("空"); model: root.dksActionOptions; currentIndex: root.dksA2; onCurrentIndexChanged: if (currentIndex !== root.dksA2) root.dksA2 = currentIndex; onActivated: (index) => root.dksA2 = index }
                            LSelect { id: dksAction2; objectName: "dksAction2"; Layout.fillWidth: true; Layout.minimumWidth: 36; placeholderText: qsTr("空"); model: root.dksActionOptions; currentIndex: root.dksA3; onCurrentIndexChanged: if (currentIndex !== root.dksA3) root.dksA3 = currentIndex; onActivated: (index) => root.dksA3 = index }
                            LSelect { id: dksAction3; objectName: "dksAction3"; Layout.fillWidth: true; Layout.minimumWidth: 36; placeholderText: qsTr("空"); model: root.dksActionOptions; currentIndex: root.dksA4; onCurrentIndexChanged: if (currentIndex !== root.dksA4) root.dksA4 = currentIndex; onActivated: (index) => root.dksA4 = index }
                        }

                        
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 8
                            HusText {
                                text: qsTr("区间（按住格左右拖选）")
                                color: HusTheme.Primary.colorTextTertiary
                                font.pixelSize: 12
                            }
                            Item { Layout.fillWidth: true }
                            HusButton {
                                focusPolicy: Qt.NoFocus
                                text: qsTr("清空全部")
                                sizeHint: "small"
                                onClicked: root.resetDksMasks()
                            }
                        }

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 4
                            Item { Layout.preferredWidth: 56 }
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 3
                                Repeater {
                                    model: 4
                                    delegate: HusText {
                                        Layout.fillWidth: true
                                        horizontalAlignment: Text.AlignHCenter
                                        text: root.dksDepthHeader(index)
                                        color: HusTheme.Primary.colorTextTertiary
                                        font.pixelSize: 10
                                    }
                                }
                            }
                            Item { Layout.preferredWidth: 44 }
                            Item { Layout.preferredWidth: 28 }
                        }

                        Repeater {
                            model: 4
                            delegate: RowLayout {
                                id: maskRow
                                property int actionIndex: index
                                Layout.fillWidth: true
                                spacing: 4

                                HusText {
                                    Layout.preferredWidth: 56
                                    text: (maskRow.actionIndex + 1) + "." + (root.dksActionLabel(maskRow.actionIndex) !== ""
                                           ? " " + root.dksActionLabel(maskRow.actionIndex) : "")
                                    color: root.dksActionLabel(maskRow.actionIndex) !== ""
                                           ? HusTheme.Primary.colorTextPrimary
                                           : HusTheme.Primary.colorTextTertiary
                                    font.pixelSize: 11
                                    elide: Text.ElideRight
                                }

                                Item {
                                    Layout.fillWidth: true
                                    Layout.preferredHeight: 28
                                    Row {
                                        anchors.fill: parent
                                        spacing: 3
                                        Repeater {
                                            model: 4
                                            delegate: Rectangle {
                                                width: (parent.width - 9) / 4
                                                height: parent.height
                                                radius: 4
                                                // 保留浅灰底但去掉常驻边框；选中/拖选时换成主色块。
                                                readonly property bool cellActive: {
                                                    if (root.dragActive && root.dragRow === maskRow.actionIndex) {
                                                        var lo = Math.min(root.dragStartCol, root.dragEndCol);
                                                        var hi = Math.max(root.dragStartCol, root.dragEndCol);
                                                        return index >= lo && index <= hi;
                                                    }
                                                    return (root.dksMaskValue(maskRow.actionIndex) & root.dksColMask(index)) !== 0;
                                                }
                                                color: cellActive ? HusTheme.Primary.colorPrimary
                                                                  : HusTheme.Primary.colorFillQuaternary
                                                border.width: 0
                                                HusText {
                                                    anchors.centerIn: parent
                                                    text: (index + 1)
                                                    color: parent.cellActive ? "#ffffff" : HusTheme.Primary.colorTextTertiary
                                                    font.pixelSize: 10
                                                }
                                            }
                                        }
                                    }
                                    MouseArea {
                                        anchors.fill: parent
                                        preventStealing: true
                                        onPressed: (mouse) => root.beginMaskDrag(maskRow.actionIndex, mouse.x, width)
                                        onPositionChanged: (mouse) => root.updateMaskDrag(mouse.x, width)
                                        onReleased: root.endMaskDrag()
                                        onCanceled: root.cancelMaskDrag()
                                    }
                                }

                                HusText {
                                    Layout.preferredWidth: 44
                                    text: root.maskHex(root.dksMaskValue(maskRow.actionIndex))
                                    color: HusTheme.Primary.colorTextSecondary
                                    font.pixelSize: 10
                                }

                                HusButton {
                                    focusPolicy: Qt.NoFocus
                                    text: "×"
                                    sizeHint: "small"
                                    onClicked: root.setDksMaskValue(maskRow.actionIndex, 0)
                                }
                            }
                        }

                        HusText {
                            Layout.fillWidth: true
                            visible: !root.hasAction
                            text: qsTr("⚠ 至少选择一个动作（最多 4 个，未用的动作留空即可）。")
                            color: HusTheme.isDark ? HusTheme.Primary.colorWarning
                                                   : HusTheme.Primary.colorWarningText
                            font.pixelSize: 11
                            wrapMode: Text.WordWrap
                        }

                        HusText {
                            Layout.fillWidth: true
                            visible: root.hasAction && !root.hasDksMask
                            text: qsTr("⚠ 至少拖选一个区间，否则这个键不会触发。")
                            color: HusTheme.isDark ? HusTheme.Primary.colorWarning
                                                   : HusTheme.Primary.colorWarningText
                            font.pixelSize: 11
                            wrapMode: Text.WordWrap
                        }

                        HusText {
                            Layout.fillWidth: true
                            visible: root.nonCanonicalMaskBits !== 0 && !root.dksMasksDirty
                            text: qsTr("当前掩码含非标准位 0x") + root.nonCanonicalMaskBits.toString(16).toUpperCase() + qsTr("，不拖区间时原样保留。")
                            color: HusTheme.isDark ? HusTheme.Primary.colorWarning
                                                   : HusTheme.Primary.colorWarningText
                            font.pixelSize: 11
                            wrapMode: Text.WordWrap
                        }

                        HusText {
                            Layout.fillWidth: true
                            text: qsTr("按住区间格左右拖动选择，方向不限；至少填一个动作和一个区间才能保存。")
                            color: HusTheme.Primary.colorTextTertiary
                            font.pixelSize: 11
                            wrapMode: Text.WordWrap
                        }
                    }

                    // ---- TGL ----
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 10
                        visible: root.selectedItem !== null && root.bindType === 2
                        HusText { text: qsTr("切换目标"); color: HusTheme.Primary.colorTextSecondary }
                        LSelect {
                            id: tglSelect
                            objectName: "tglSelect"
                            Layout.fillWidth: true
                            placeholderText: qsTr("请选择按键")
                            model: root.generalOptions
                            currentIndex: root.tglIndex
                            onCurrentIndexChanged: if (currentIndex !== root.tglIndex) root.tglIndex = currentIndex
                            onActivated: (index) => root.tglIndex = index
                        }
                    }

                    // ---- RS / OKS / SOCD ----
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 8
                        visible: root.selectedItem !== null && (root.bindType === 3 || root.bindType === 4 || root.bindType === 5)
                        HusText {
                            Layout.fillWidth: true
                            text: root.partnerIdx >= 0 ? (qsTr("搭档键：#") + root.partnerIdx + qsTr("（黄色边框）")) : qsTr("搭档键：未选择")
                            color: root.partnerIdx >= 0
                                   ? (HusTheme.isDark ? HusTheme.Primary.colorWarning : HusTheme.Primary.colorWarningText)
                                   : HusTheme.Primary.colorTextSecondary
                        }
                        RowLayout {
                            spacing: 8
                            HusButton {
                                focusPolicy: Qt.NoFocus
                                text: root.pickingPartner ? qsTr("点键盘取消...") : qsTr("在键盘上选择搭档键")
                                type: root.pickingPartner ? HusButton.Type_Primary : HusButton.Type_Default
                                onClicked: root.pickingPartner = !root.pickingPartner
                            }
                            HusButton {
                                focusPolicy: Qt.NoFocus
                                text: qsTr("清除")
                                visible: root.partnerIdx >= 0
                                onClicked: root.partnerIdx = -1
                            }
                        }
                        HusSelect {
                            id: socdModeSelect
                            objectName: "socdModeSelect"
                            Layout.fillWidth: true
                            visible: root.bindType === 5
                            model: root.socdModes
                            // SOCD 必须从 4 种模式里选一种（默认第 1 种），没有可清除的空状态。
                            clearEnabled: false
                            onActivated: (index) => root.socdModeIndex = index
                        }
                    }

                    // ---- 宏 ----
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 10
                        visible: root.selectedItem !== null && root.bindType === 6
                        HusText { text: qsTr("宏编号"); color: HusTheme.Primary.colorTextSecondary }
                        HusSelect {
                            objectName: "macroNumberSelect"
                            Layout.fillWidth: true
                            model: [
                                { "label": "M1" }, { "label": "M2" }, { "label": "M3" },
                                { "label": "M4" }, { "label": "M5" }, { "label": "M6" },
                                { "label": "M7" }, { "label": "M8" }, { "label": "M9" },
                                { "label": "M10" }
                            ]
                            currentIndex: root.macroNumber - 1
                            // 宏编号固定为 M1–M10，写入时必须有一个有效编号，无空状态。
                            clearEnabled: false
                            onActivated: (index) => root.macroNumber = index + 1
                        }
                    }

                    HusText {
                        Layout.fillWidth: true
                        visible: root.conflictText() !== ""
                        text: root.conflictText()
                        color: HusTheme.isDark ? HusTheme.Primary.colorWarning
                                               : HusTheme.Primary.colorWarningText
                        font.pixelSize: 11
                        wrapMode: Text.WordWrap
                    }

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 10
                        HusButton {
                            focusPolicy: Qt.NoFocus
                            text: qsTr("应用绑定")
                            type: HusButton.Type_Primary
                            enabled: root.selectedIdx >= 0
                                     && root.partnerConflictText() === ""
                                     && !root.applyingBinding
                            onClicked: root.applyBinding()
                        }
                        HusButton {
                            focusPolicy: Qt.NoFocus
                            text: qsTr("解除高级键")
                            enabled: root.selectedIdx >= 0
                            onClicked: backend.resetKey(root.currentLayer, root.selectedIdx)
                        }
                        Item { Layout.fillWidth: true }
                    }

                    HusText {
                        Layout.fillWidth: true
                        text: qsTr("解除高级键会恢复出厂普通键并释放对应槽位；配对键的搭档键也会恢复出厂普通键。")
                        color: HusTheme.Primary.colorTextTertiary
                        font.pixelSize: 11
                        wrapMode: Text.WordWrap
                    }

                    Item { Layout.preferredHeight: 8 }
                }
            }
        }
    }


    LModal {
        id: conflictConfirm
        modal: true
        tone: "warning"
        title: qsTr("高级键冲突")
        description: root.conflictText() + qsTr(" 确定继续？")
        confirmText: qsTr("解除并应用")
        cancelText: qsTr("取消")
        onConfirm: {
            conflictConfirm.closeForWork();
            Qt.callLater(function() { root.doApplyBinding(); });
        }
        onCancel: close()
    }

    Timer {
        id: orphanCheckTimer
        interval: 350
        repeat: false
        onTriggered: root.refreshOrphanReport()
    }

    LModal {
        id: orphanCleanConfirm
        objectName: "orphanCleanDialog"
        modal: true
        tone: "info"
        title: qsTr("清理孤儿槽位")
        description: qsTr("将把 ") + root.orphanTotal + qsTr(" 个未被键位引用的高级键槽位（MT ") + root.orphanMtCount
                     + " / TGL " + root.orphanTglCount + " / DKS " + root.orphanDskCount
                     + qsTr("）清零，不影响任何按键。继续？")
        confirmText: qsTr("清理")
        cancelText: qsTr("取消")
        onConfirm: {
            orphanCleanConfirm.closeForWork();
            Qt.callLater(function() { root.performOrphanClean(); });
        }
        onCancel: close()
    }
}
