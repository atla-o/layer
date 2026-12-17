import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Effects

Item {
    id: win
    // 16 Dec 2026: hosted inside a QWidget window (gfl.py Host) so the Reasoning UI can be embedded in Logic
    signal minimizeRequested()
    signal restoreRequested()
    signal fullscreenToggleRequested()
    function showMinimized() { win.minimizeRequested() }
    function showNormal() { win.restoreRequested() }

    readonly property color accent: "#1f5a3d"
    readonly property color panel: "#e6d8bc"
    readonly property color textHi: "#141110"
    readonly property color textLo: "#3a3633"

    property string page: "games"           // Games, then Films, then Audio
    property int cur: 0                    // keyboard / hover selection among tiles
    property var items: []
    property var menuGame: null
    property bool byKey: false

    function emuOf(id) { for (var i = 0; i < lib.emulators.length; i++) if (lib.emulators[i].id === id) return lib.emulators[i]; return null }
    function countFor(id) { var n = 0; for (var i = 0; i < lib.games.length; i++) if (lib.games[i].emu === id) n++; return n }

    function isSection(id) { return id === "games" || id === "films" || id === "audio" || id === "linux" || id === "logic" }
    readonly property int linuxCount: { var n = 0; for (var i = 0; i < lib.linux.length; i++) n += lib.linux[i].items.length; return n }
    property bool logicOpened: false
    function sectionCount(id) {
        if (id === "games") return lib.games.length
        if (id === "films") return lib.films.length
        if (id === "audio") return lib.audio.length
        if (id === "linux") return win.linuxCount
        return 0
    }
    function sectionSub(id) {
        var n = sectionCount(id)
        if (id === "games") return n === 0 ? "Library" : n + (n === 1 ? " game" : " games")
        if (id === "films") return n + (n === 1 ? " film" : " films")
        if (id === "audio") return n === 0 ? "No music yet" : n + (n === 1 ? " track" : " tracks")
        if (id === "linux") return n + (n === 1 ? " app" : " apps")
        if (id === "logic") return "Reasoning"
        return ""
    }
    readonly property var sections: [
        {id: "games", name: "Games", icon: "game-file-launchers.svg"},
        {id: "films", name: "Films", icon: "films.svg"},
        {id: "audio", name: "Audio", icon: "audio.svg"},
        {id: "linux", name: "Linux", icon: "linux.svg"},
        {id: "logic", name: "Logic", icon: "logic.svg"}
    ]

    function build() {
        var a = []
        var g = lib.games
        if (page === "games") {
            a.push({kind: "header", name: "Games"})
            a.push({kind: "add"})
            for (var i = 0; i < g.length; i++) if (g[i].system === "pc") a.push({kind: "game", game: g[i]})
            for (var i = 0; i < g.length; i++) if (g[i].system !== "pc") a.push({kind: "game", game: g[i]})
        } else if (page === "films") {
            a.push({kind: "header", name: "Films"})
            var f = lib.films
            for (var i = 0; i < f.length; i++) a.push({kind: "game", game: f[i]})
        } else if (page === "linux") {
            var lx = lib.linux
            for (var gi = 0; gi < lx.length; gi++) {
                a.push({kind: "header", name: lx[gi].title, sub: gi === 0 ? win.linuxCount + " apps and UIs" : ""})
                for (var li = 0; li < lx[gi].items.length; li++) a.push({kind: "game", game: lx[gi].items[li]})
            }
            a.push({kind: "header", name: "Launchers"})
            for (var j = 0; j < lib.emulators.length; j++) a.push({kind: "emu", emu: lib.emulators[j]})
        } else if (page === "logic") {
            // the Reasoning UI is embedded here by gfl.py
        } else if (page === "audio") {
            a.push({kind: "header", name: "Audio"})
            var tks = lib.audio
            for (var i = 0; i < tks.length; i++) a.push({kind: "game", game: tks[i]})
        } else {
            var e = emuOf(page)
            a.push({kind: "header", name: e.name, sub: e.systems})
            a.push({kind: "emu", emu: e, big: true})
            a.push({kind: "add"})
            for (var k = 0; k < g.length; k++) if (g[k].emu === page) a.push({kind: "game", game: g[k]})
        }
        items = a
        cur = Math.min(cur, a.length - 1)
        if (a[cur] && a[cur].kind === "header") cur = 1
    }
    Component.onCompleted: build()
    onPageChanged: {
        cur = 1; build(); flick.contentY = 0
        lib.setLogicVisible(page === "logic")        // Logic embeds the Reasoning UI
    }
    Connections { target: lib; function onGamesChanged() { win.build() } }

    function activate(i) {
        var it = items[i]; if (!it) return
        if (it.kind === "add") openAdd("", "", "")
        else if (it.kind === "emu") lib.launchEmulator(it.emu.id)
        else if (it.kind === "game") lib.launch(it.game.id)
        else if (it.kind === "logic") lib.openLogic()
    }

    // ── add / edit sheet ──
    property string editId: ""
    property string fPath: ""
    property string fIcon: ""         // "" = default, "keep" = unchanged, else new image path
    property string fIconShown: ""
    property bool fSure: true
    function sysIndex(id) { for (var i = 0; i < lib.systems.length; i++) if (lib.systems[i].id === id) return i; return -1 }
    function openAdd(path, sys, name) {
        editId = ""; fPath = path; fIcon = ""; fIconShown = ""
        sheet.title = "Add game"
        nameField.text = name
        sysBox.currentIndex = sys ? sysIndex(sys) : -1
        fSure = true
        sheet.open()
    }
    function openEdit(g) {
        editId = g.id; fPath = g.path; fIcon = "keep"; fIconShown = g.iconUrl
        sheet.title = "Edit game"
        nameField.text = g.name
        sysBox.currentIndex = sysIndex(g.system)
        fSure = true
        sheet.open()
    }
    function setPath(p) {
        if (!p) return
        var r = lib.guess(p)
        fPath = p
        if (r.system) sysBox.currentIndex = sysIndex(r.system)
        fSure = r.sure && !!r.system
        if (!nameField.text || editId === "") nameField.text = r.name
    }

    Connections {
        target: lib
        function onAddRequested(path, sys, name) { win.openAdd(path, sys, name); win.fSure = false }
        function onGameStarted(name) { win.showMinimized() }
        function onGameEnded() { win.showNormal(); lib.raiseWindow() }
        function onToast(msg) { toastText.text = msg; toastBox.opacity = 1; toastTimer.restart() }
    }

    Shortcut { sequence: "F11"; onActivated: win.fullscreenToggleRequested() }
    Shortcut { sequence: "Ctrl+N"; onActivated: win.openAdd("", "", "") }

    // ── backdrop ──
    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            orientation: Gradient.Vertical
            GradientStop { position: 0; color: "#f1e9d8" }
            GradientStop { position: 1; color: "#f1e9d8" }
        }
    }
    Rectangle {
        width: parent.width * 0.9; height: width; radius: width / 2
        x: -width * 0.35; y: -height * 0.62
        gradient: Gradient { GradientStop { position: 0; color: "#e6d8bc" } GradientStop { position: 1; color: "transparent" } }
        opacity: 0.55
    }

    RowLayout {
        anchors.fill: parent
        spacing: 0

        // ── left rail ──
        Rectangle {
            Layout.fillHeight: true
            Layout.preferredWidth: 290
            color: "#e6d8bc"
            Rectangle { anchors.right: parent.right; width: 1; height: parent.height; color: "#bec3c8" }

            ColumnLayout {
                anchors.fill: parent
                anchors.topMargin: 22; anchors.bottomMargin: 14
                spacing: 6

                RowLayout {
                    Layout.leftMargin: 22; Layout.bottomMargin: 14; spacing: 12
                    Image { source: appDir + "/icons/game-file-launchers.svg"; sourceSize: Qt.size(40, 40); Layout.preferredWidth: 38; Layout.preferredHeight: 38 }
                    Text { text: "Layer"; color: win.textHi; font.pixelSize: 17; font.weight: Font.DemiBold }
                }

                ListView {
                    id: rail
                    Layout.fillWidth: true; Layout.fillHeight: true
                    clip: true; spacing: 2
                    model: win.sections
                    delegate: Item {
                        id: row
                        width: rail.width
                        height: modelData.kind === "label" ? 32 : 54
                        readonly property bool sel: win.page === modelData.id
                        readonly property bool section: !!modelData.icon && modelData.kind !== "label" && !modelData.color
                        readonly property bool label: modelData.kind === "label"
                        Rectangle {
                            visible: !row.label
                            anchors.fill: parent; anchors.leftMargin: 10; anchors.rightMargin: 10; radius: 0
                            color: row.sel ? "#c4d9c9" : (ma.containsMouse ? "#f1e9d8" : "transparent")
                            Behavior on color { ColorAnimation { duration: 120 } }
                            Rectangle { visible: row.sel; width: 4; height: 26; radius: 0; color: win.accent; anchors.verticalCenter: parent.verticalCenter; x: -2 }
                        }
                        Text {
                            visible: row.label
                            text: modelData.name
                            color: win.textLo; font.pixelSize: 11; font.letterSpacing: 1.2
                            anchors.left: parent.left; anchors.leftMargin: 24; anchors.bottom: parent.bottom; anchors.bottomMargin: 4
                        }
                        Row {
                            visible: !row.label
                            anchors.verticalCenter: parent.verticalCenter; x: 24; spacing: 14
                            Item {
                                width: 34; height: 34
                                Image {
                                    anchors.fill: parent
                                    source: row.section ? (appDir + "/icons/" + modelData.icon) : modelData.icon
                                    sourceSize: Qt.size(96, 96); fillMode: Image.PreserveAspectFit; smooth: true
                                }
                            }
                            Column {
                                anchors.verticalCenter: parent.verticalCenter; spacing: 1
                                Text { text: modelData.name; color: row.sel ? win.textHi : "#2a2522"; font.pixelSize: 15; font.weight: row.sel ? Font.DemiBold : Font.Normal; elide: Text.ElideRight; width: 190 }
                                Text {
                                    text: row.section ? win.sectionSub(modelData.id) : (function(){ var n = win.countFor(modelData.id); return n === 0 ? "Launcher" : n + (n === 1 ? " game" : " games") })()
                                    color: win.textLo; font.pixelSize: 11
                                }
                            }
                        }
                        MouseArea { id: ma; anchors.fill: parent; hoverEnabled: true; enabled: !row.label; cursorShape: Qt.PointingHandCursor; onClicked: win.page = modelData.id }
                    }
                }

                Rectangle {
                    visible: win.page !== "films" && win.page !== "audio" && win.page !== "linux" && win.page !== "logic"
                    Layout.fillWidth: true; Layout.leftMargin: 14; Layout.rightMargin: 14
                    Layout.preferredHeight: visible ? 46 : 0; radius: 0
                    color: addMa.containsMouse ? "#17442e" : win.accent
                    Behavior on color { ColorAnimation { duration: 120 } }
                    Text { anchors.centerIn: parent; text: "+  Add game"; color: "#fbfbf9"; font.pixelSize: 15; font.weight: Font.Bold }
                    MouseArea { id: addMa; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: win.openAdd("", "", "") }
                }
            }
        }

        // ── main area ──
        Item {
            Layout.fillWidth: true; Layout.fillHeight: true

            Flickable {
                id: flick
                anchors.fill: parent
                contentWidth: width; contentHeight: flow.height + 80
                clip: true; boundsBehavior: Flickable.StopAtBounds
                visible: win.page !== "logic"
                // 17 Dec 2026: faster again (Devo: "The scroll on layer is so slow.") Previous 2.2 / 2.6 was still too slow.
                WheelHandler {
                    acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad | PointerDevice.TouchScreen
                    onWheel: function (event) {
                        var px = event.pixelDelta.y
                        var dy = px !== 0 ? px * 6.5 : (event.angleDelta.y / 120) * 110 * 7.5
                        var maxY = Math.max(0, flick.contentHeight - flick.height)
                        flick.contentY = Math.max(0, Math.min(maxY, flick.contentY - dy))
                        event.accepted = true
                    }
                }
                ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded; contentItem: Rectangle { implicitWidth: 6; radius: 0; color: "#bec3c8" } }

                FocusScope {
                    id: scope
                    x: 0; y: 0; width: flick.width; height: flow.height + 80
                    focus: true

                    Flow {
                        id: flow
                        x: 44; y: 38
                        width: parent.width - 88
                        spacing: 22

                        Repeater {
                            model: win.items
                            delegate: Item {
                                id: cell
                                required property int index
                                required property var modelData
                                readonly property bool isHeader: modelData.kind === "header"
                                readonly property bool isBig: modelData.big === true
                                readonly property bool selected: win.cur === index && !isHeader
                                width: isHeader ? flow.width : (isBig ? 466 : 222)
                                height: isHeader ? (index === 0 ? 74 : 70) : 262
                                z: selected ? 5 : 0

                                // section header
                                Column {
                                    visible: cell.isHeader
                                    anchors.left: parent.left; anchors.bottom: parent.bottom; anchors.bottomMargin: 8; spacing: 3
                                    Text { text: modelData.name || ""; color: win.textHi; font.pixelSize: index === 0 ? 30 : 22; font.weight: Font.DemiBold }
                                    Text { visible: !!modelData.sub; text: modelData.sub || ""; color: win.textLo; font.pixelSize: 13 }
                                }

                                // tile
                                Item {
                                    id: tile
                                    visible: !cell.isHeader
                                    width: parent.width; height: 248
                                    scale: cell.selected ? 1.045 : 1.0
                                    Behavior on scale { NumberAnimation { duration: 140; easing.type: Easing.OutCubic } }

                                    readonly property bool isAdd: modelData.kind === "add"
                                    readonly property bool isEmu: modelData.kind === "emu"
                                    readonly property bool isLogic: modelData.kind === "logic"
                                    readonly property var g: modelData.kind === "game" ? modelData.game : null
                                    readonly property color base: (isEmu || tile.isLogic) ? (isEmu ? modelData.emu.color : "#e6d8bc") : (g && win.emuOf(g.emu) ? win.emuOf(g.emu).color : "#e6d8bc")
                                    readonly property string art: g && g.iconUrl ? g.iconUrl : (isEmu ? modelData.emu.icon : (g && win.emuOf(g.emu) ? win.emuOf(g.emu).icon : (g && g.source === "film" ? appDir + "/icons/film-placeholder.svg" : (g && g.source === "audio" ? appDir + "/icons/audio-placeholder.svg" : (g && g.source === "linux" ? appDir + "/icons/linux.svg" : "")))))
                                    readonly property bool custom: g && !!g.iconUrl

                                    // shadow
                                    Rectangle { anchors.fill: parent; anchors.margins: -2; radius: 0; color: "#2a2522"; opacity: cell.selected ? 0.5 : 0.25; visible: !tile.isAdd
                                        Behavior on opacity { NumberAnimation { duration: 140 } } }

                                    Item {
                                        id: art
                                        anchors.fill: parent
                                        layer.enabled: GraphicsInfo.api !== GraphicsInfo.Software
                                        layer.effect: MultiEffect { maskEnabled: true; maskSource: maskItem; maskThresholdMin: 0.5; maskSpreadAtMin: 1.0 }

                                        Rectangle {
                                            anchors.fill: parent
                                            visible: !tile.isAdd
                                            gradient: Gradient {
                                                GradientStop { position: 0; color: Qt.lighter(tile.base, 1.9) }
                                                GradientStop { position: 1; color: Qt.lighter(tile.base, 1.25) }
                                            }
                                        }
                                        Rectangle { anchors.fill: parent; visible: tile.isAdd; color: cell.selected ? "#c4d9c9" : "#fbfbf9" }

                                        Image {
                                            visible: !tile.isAdd && !tile.isLogic
                                            anchors.fill: parent
                                            anchors.margins: tile.custom ? 0 : (cell.isBig ? 36 : 34)
                                            anchors.bottomMargin: tile.custom ? 0 : 62
                                            source: tile.art
                                            sourceSize: Qt.size(640, 640)
                                            fillMode: tile.custom ? Image.PreserveAspectCrop : Image.PreserveAspectFit
                                            smooth: true; mipmap: true
                                        }
                                        Image {
                                            visible: tile.isLogic
                                            anchors.fill: parent
                                            anchors.margins: 44; anchors.bottomMargin: 72
                                            source: appDir + "/icons/logic.svg"
                                            fillMode: Image.PreserveAspectFit; smooth: true
                                        }
                                        // caption gradient
                                        Rectangle {
                                            visible: !tile.isAdd
                                            anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
                                            height: 108
                                            gradient: Gradient { GradientStop { position: 0; color: "transparent" } GradientStop { position: 1; color: "#f2f1e9d8" } }
                                        }
                                        Column {
                                            visible: !tile.isAdd
                                            anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
                                            anchors.margins: 14; spacing: 2
                                            Text {
                                                width: parent.width; elide: Text.ElideRight
                                                text: tile.isLogic ? "Reasoning" : tile.isEmu ? (cell.isBig ? "Open " + modelData.emu.name : modelData.emu.name) : (tile.g ? tile.g.name : "")
                                                color: "#141110"; font.pixelSize: 16; font.weight: Font.DemiBold
                                            }
                                            Text {
                                                width: parent.width; elide: Text.ElideRight
                                                text: tile.isLogic ? "Open the Reasoning UI" : tile.isEmu ? "Launcher" : (tile.g ? (tile.g.exists ? tile.g.systemName : "File not found") : "")
                                                color: tile.g && !tile.g.exists ? "#7a2a2b" : "#3a3633"; font.pixelSize: 12
                                            }
                                        }
                                        // add tile
                                        Column {
                                            visible: tile.isAdd
                                            anchors.centerIn: parent; spacing: 10
                                            Text { anchors.horizontalCenter: parent.horizontalCenter; text: "+"; color: win.accent; font.pixelSize: 70; font.weight: Font.Light }
                                            Text { anchors.horizontalCenter: parent.horizontalCenter; text: "Add game"; color: win.textHi; font.pixelSize: 16; font.weight: Font.DemiBold }
                                            Text { anchors.horizontalCenter: parent.horizontalCenter; text: "Pick a file or folder"; color: win.textLo; font.pixelSize: 12 }
                                        }
                                        // hover sheen
                                        Rectangle { anchors.fill: parent; color: "#141110"; opacity: cell.selected && !tile.isAdd ? 0.07 : 0; Behavior on opacity { NumberAnimation { duration: 140 } } }
                                    }
                                    Item { id: maskItem; anchors.fill: parent; visible: false; layer.enabled: true
                                        Rectangle { anchors.fill: parent; radius: 0; color: "black" } }
                                    // outline
                                    Rectangle {
                                        anchors.fill: parent; radius: 0; color: "transparent"
                                        border.width: cell.selected ? 3 : 1
                                        border.color: cell.selected ? (tile.isAdd ? win.accent : "#141110") : (tile.isAdd ? "#bec3c8" : "#bec3c8")
                                        Behavior on border.color { ColorAnimation { duration: 140 } }
                                    }
                                }

                                MouseArea {
                                    visible: !cell.isHeader
                                    anchors.fill: tile
                                    hoverEnabled: true; acceptedButtons: Qt.LeftButton | Qt.RightButton
                                    cursorShape: Qt.PointingHandCursor
                                    onEntered: { win.cur = cell.index; scope.forceActiveFocus() }
                                    onClicked: function (m) {
                                        win.cur = cell.index
                                        if (m.button === Qt.RightButton) {
                                            if (modelData.kind === "game" && modelData.game && modelData.game.source === "library") {
                                                win.menuGame = modelData.game; ctx.x = cell.x + flow.x + m.x; ctx.y = cell.y + flow.y + m.y - flick.contentY + 0; ctx.popup()
                                            }
                                        } else win.activate(cell.index)
                                    }
                                }
                            }
                        }
                    }

                    Keys.onPressed: function (e) {
                        var n = win.items.length
                        win.byKey = true
                        function skip(i, d) { while (i >= 0 && i < n && win.items[i].kind === "header") i += d; return (i < 0 || i >= n) ? -1 : i }
                        function vertical(dir) {
                            var c = flow.children, here = null
                            var rep = null
                            for (var k = 0; k < c.length; k++) if (c[k].index === win.cur && c[k].modelData) here = c[k]
                            if (!here) return
                            var best = -1, bd = 1e9
                            for (var j = 0; j < c.length; j++) {
                                var o = c[j]; if (!o.modelData || o.isHeader) continue
                                var dy = (o.y - here.y) * dir
                                if (dy < 10) continue
                                var d = dy * 3 + Math.abs(o.x - here.x)
                                if (d < bd) { bd = d; best = o.index }
                            }
                            if (best >= 0) win.cur = best
                        }
                        if (e.key === Qt.Key_Right) { var r = skip(win.cur + 1, 1); if (r >= 0) win.cur = r; e.accepted = true }
                        else if (e.key === Qt.Key_Left) { var l = skip(win.cur - 1, -1); if (l >= 0) win.cur = l; e.accepted = true }
                        else if (e.key === Qt.Key_Down) { vertical(1); e.accepted = true }
                        else if (e.key === Qt.Key_Up) { vertical(-1); e.accepted = true }
                        else if (e.key === Qt.Key_Return || e.key === Qt.Key_Enter || e.key === Qt.Key_Space) { win.activate(win.cur); e.accepted = true }
                        else if (e.key === Qt.Key_Menu || e.key === Qt.Key_Delete) {
                            var it = win.items[win.cur]
                            if (it && it.kind === "game" && it.game && it.game.source === "library") { win.menuGame = it.game; ctx.x = 300; ctx.y = 200; ctx.popup() }
                            e.accepted = true
                        }
                        else if (e.key === Qt.Key_PageDown || e.key === Qt.Key_BracketRight) {
                            var ids = ["games", "films", "audio"]; for (var q = 0; q < lib.emulators.length; q++) ids.push(lib.emulators[q].id)
                            win.page = ids[(ids.indexOf(win.page) + 1) % ids.length]; e.accepted = true
                        }
                        else if (e.key === Qt.Key_PageUp || e.key === Qt.Key_BracketLeft) {
                            var ids2 = ["games", "films", "audio"]; for (var w = 0; w < lib.emulators.length; w++) ids2.push(lib.emulators[w].id)
                            win.page = ids2[(ids2.indexOf(win.page) - 1 + ids2.length) % ids2.length]; e.accepted = true
                        }
                    }
                }
            }

            // keep the selected tile in view
            Connections {
                target: win
                function onCurChanged() {
                    if (!win.byKey) return
                    win.byKey = false
                    var c = flow.children
                    for (var k = 0; k < c.length; k++) if (c[k].modelData && c[k].index === win.cur) {
                        var top = c[k].y + flow.y, bot = top + 262
                        if (top < flick.contentY + 10) flick.contentY = Math.max(0, top - 90)
                        else if (bot > flick.contentY + flick.height - 10) flick.contentY = bot - flick.height + 40
                    }
                }
            }

            // drop a game file anywhere
            DropArea {
                anchors.fill: parent
                onDropped: function (d) { if (d.hasUrls) lib.openPaths(d.urls.map(function (u) { return u.toString() })) }
            }

            Text {
                visible: (win.page === "games" && lib.games.length === 0) || (win.page === "films" && lib.films.length === 0) || (win.page === "audio" && lib.audio.length === 0)
                x: 44
                y: 130; width: 520; horizontalAlignment: Text.AlignLeft; wrapMode: Text.WordWrap
                text: win.page === "audio" ? "No music library yet. When finished audio files are added to Music, they will show up here." : (win.page === "films" ? "No films found." : "Add your first game with the + tile, or drop a game file or folder here.")
                color: win.textLo; font.pixelSize: 14
            }
        }
    }

    // ── right-click menu ──
    Popup {
        id: ctx
        padding: 6; width: 220
        background: Rectangle { radius: 0; color: "#fbfbf9"; border.color: "#bec3c8" }
        function popup() { open() }
        contentItem: Column {
            spacing: 2
            Repeater {
                model: [
                    {t: "Play", a: "play"},
                    {t: "Edit…", a: "edit"},
                    {t: "Remove from list", a: "remove"}
                ]
                delegate: Rectangle {
                    width: 208; height: 40; radius: 0
                    color: m.containsMouse ? "#c4d9c9" : "transparent"
                    Text { anchors.verticalCenter: parent.verticalCenter; x: 14; text: modelData.t; color: modelData.a === "remove" ? "#7a2a2b" : win.textHi; font.pixelSize: 14 }
                    MouseArea { id: m; anchors.fill: parent; hoverEnabled: true
                        onClicked: {
                            ctx.close()
                            if (!win.menuGame) return
                            if (modelData.a === "play") lib.launch(win.menuGame.id)
                            else if (modelData.a === "edit") win.openEdit(win.menuGame)
                            else lib.removeGame(win.menuGame.id)
                        } }
                }
            }
            Text { text: "Removing never deletes the game file."; color: win.textLo; font.pixelSize: 11; leftPadding: 8; topPadding: 4; bottomPadding: 4 }
        }
    }

    // ── add / edit sheet ──
    Popup {
        id: sheet
        property string title: "Add game"
        parent: Overlay.overlay
        modal: true; focus: true
        anchors.centerIn: parent
        width: Math.min(700, win.width - 60); padding: 0
        closePolicy: Popup.CloseOnEscape
        Overlay.modal: Rectangle { color: "#99f1e9d8" }
        enter: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: 140 } }
        background: Rectangle { radius: 0; color: "#f1e9d8"; border.color: "#bec3c8" }

        contentItem: ColumnLayout {
            spacing: 0
            Text { text: sheet.title; color: win.textHi; font.pixelSize: 26; font.weight: Font.DemiBold; Layout.margins: 30; Layout.bottomMargin: 18 }

            // file / folder
            ColumnLayout {
                Layout.leftMargin: 30; Layout.rightMargin: 30; spacing: 10
                Text { text: "GAME"; color: win.textLo; font.pixelSize: 11; font.letterSpacing: 1.5 }
                Rectangle {
                    Layout.fillWidth: true; Layout.preferredHeight: 54; radius: 0; color: "#fbfbf9"; border.color: "#bec3c8"
                    Text {
                        anchors.fill: parent; anchors.margins: 16; verticalAlignment: Text.AlignVCenter; elide: Text.ElideMiddle
                        text: win.fPath || "No file or folder chosen yet"; color: win.fPath ? win.textHi : win.textLo; font.pixelSize: 14
                    }
                }
                RowLayout {
                    spacing: 10
                    Repeater {
                        model: [{t: "Choose file…", f: true}, {t: "Choose folder…", f: false}]
                        delegate: Rectangle {
                            Layout.preferredWidth: 170; Layout.preferredHeight: 44; radius: 0
                            color: bm.containsMouse ? "#bec3c8" : "#e6d8bc"
                            Text { anchors.centerIn: parent; text: modelData.t; color: win.textHi; font.pixelSize: 14 }
                            MouseArea { id: bm; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                onClicked: win.setPath(modelData.f ? lib.pickFile() : lib.pickFolder()) }
                        }
                    }
                }
            }

            // system
            ColumnLayout {
                Layout.leftMargin: 30; Layout.rightMargin: 30; Layout.topMargin: 20; spacing: 8
                RowLayout {
                    Text { text: "SYSTEM"; color: win.textLo; font.pixelSize: 11; font.letterSpacing: 1.5 }
                    Text {
                        text: win.fPath === "" ? "" : (sysBox.currentIndex < 0 ? "  Couldn't tell. Pick the system." : (win.fSure ? "  Detected automatically. Change it if it's wrong." : "  Best guess. Check it."))
                        color: win.fSure ? win.accent : "#8e4221"; font.pixelSize: 12
                    }
                }
                ComboBox {
                    id: sysBox
                    Layout.fillWidth: true; Layout.preferredHeight: 50
                    model: lib.systems
                    textRole: "name"
                    displayText: currentIndex < 0 ? "Choose a system…" : (lib.systems[currentIndex].name + "  ·  " + lib.systems[currentIndex].emuName)
                    background: Rectangle { radius: 0; color: "#fbfbf9"; border.color: sysBox.activeFocus || sysBox.popup.visible ? win.accent : "#bec3c8" }
                    contentItem: Text { leftPadding: 16; text: sysBox.displayText; color: sysBox.currentIndex < 0 ? win.textLo : win.textHi; font.pixelSize: 14; verticalAlignment: Text.AlignVCenter; elide: Text.ElideRight }
                    indicator: Text { x: sysBox.width - 30; anchors.verticalCenter: parent.verticalCenter; text: "▾"; color: win.textLo; font.pixelSize: 16 }
                    onActivated: win.fSure = true
                    delegate: ItemDelegate {
                        width: sysBox.width; height: 42
                        contentItem: Row { spacing: 10; leftPadding: 8
                            Text { text: modelData.name; color: win.textHi; font.pixelSize: 14; anchors.verticalCenter: parent.verticalCenter }
                            Text { text: modelData.emuName; color: win.textLo; font.pixelSize: 12; anchors.verticalCenter: parent.verticalCenter } }
                        background: Rectangle { color: highlighted || hovered ? "#c4d9c9" : "transparent"; radius: 0 }
                        highlighted: sysBox.highlightedIndex === index
                    }
                    popup: Popup {
                        y: sysBox.height + 4; width: sysBox.width; height: Math.min(contentItem.implicitHeight + 12, 360); padding: 6
                        contentItem: ListView { clip: true; implicitHeight: contentHeight; model: sysBox.popup.visible ? sysBox.delegateModel : null; currentIndex: sysBox.highlightedIndex }
                        background: Rectangle { radius: 0; color: "#fbfbf9"; border.color: "#bec3c8" }
                    }
                }
            }

            // name + icon
            RowLayout {
                Layout.leftMargin: 30; Layout.rightMargin: 30; Layout.topMargin: 20; spacing: 20
                ColumnLayout {
                    Layout.fillWidth: true; Layout.alignment: Qt.AlignTop; spacing: 8
                    Text { text: "NAME"; color: win.textLo; font.pixelSize: 11; font.letterSpacing: 1.5 }
                    TextField {
                        id: nameField
                        Layout.fillWidth: true; Layout.preferredHeight: 50
                        color: win.textHi; font.pixelSize: 15; leftPadding: 16; placeholderText: "Game name"; placeholderTextColor: win.textLo
                        selectByMouse: true
                        background: Rectangle { radius: 0; color: "#fbfbf9"; border.color: nameField.activeFocus ? win.accent : "#bec3c8" }
                    }
                }
                ColumnLayout {
                    Layout.alignment: Qt.AlignTop; spacing: 8
                    Text { text: "ICON  (optional)"; color: win.textLo; font.pixelSize: 11; font.letterSpacing: 1.5 }
                    RowLayout {
                        spacing: 12
                        Rectangle {
                            Layout.preferredWidth: 70; Layout.preferredHeight: 70; radius: 0; color: "#e6d8bc"; clip: true
                            Image {
                                anchors.fill: parent
                                anchors.margins: win.fIconShown ? 0 : 8
                                fillMode: win.fIconShown ? Image.PreserveAspectCrop : Image.PreserveAspectFit
                                source: win.fIconShown ? win.fIconShown : (sysBox.currentIndex >= 0 && win.emuOf(lib.systems[sysBox.currentIndex].emu) ? win.emuOf(lib.systems[sysBox.currentIndex].emu).icon : "")
                            }
                        }
                        ColumnLayout {
                            spacing: 6
                            Rectangle {
                                Layout.preferredWidth: 140; Layout.preferredHeight: 32; radius: 0; color: im.containsMouse ? "#bec3c8" : "#e6d8bc"
                                Text { anchors.centerIn: parent; text: "Choose icon…"; color: win.textHi; font.pixelSize: 13 }
                                MouseArea { id: im; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                    onClicked: { var p = lib.pickIcon(); if (p) { win.fIcon = p; win.fIconShown = lib.fileUrl(p) } } }
                            }
                            Text { text: "Use system default"; color: win.textLo; font.pixelSize: 12; font.underline: true
                                MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: { win.fIcon = ""; win.fIconShown = "" } } }
                        }
                    }
                }
            }

            // actions
            RowLayout {
                Layout.margins: 30; Layout.topMargin: 28; spacing: 12
                Item { Layout.fillWidth: true }
                Rectangle {
                    Layout.preferredWidth: 110; Layout.preferredHeight: 48; radius: 0; color: cm.containsMouse ? "#bec3c8" : "#e6d8bc"
                    Text { anchors.centerIn: parent; text: "Cancel"; color: win.textHi; font.pixelSize: 15 }
                    MouseArea { id: cm; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: sheet.close() }
                }
                Rectangle {
                    readonly property bool ok: win.fPath !== "" && sysBox.currentIndex >= 0
                    Layout.preferredWidth: 170; Layout.preferredHeight: 48; radius: 0
                    color: ok ? (sm.containsMouse ? "#17442e" : win.accent) : "#bec3c8"
                    Text { anchors.centerIn: parent; text: win.editId ? "Save" : "Add game"; color: parent.ok ? "#fbfbf9" : win.textLo; font.pixelSize: 15; font.weight: Font.Bold }
                    MouseArea { id: sm; anchors.fill: parent; hoverEnabled: true; enabled: parent.ok; cursorShape: Qt.PointingHandCursor
                        onClicked: {
                            var sys = lib.systems[sysBox.currentIndex].id
                            if (win.editId) lib.editGame(win.editId, nameField.text, win.fPath, sys, win.fIcon)
                            else lib.addGame(nameField.text, win.fPath, sys, win.fIcon)
                            sheet.close()
                        } }
                }
            }
        }
        onClosed: scope.forceActiveFocus()
    }

    // ── toast ──
    Rectangle {
        id: toastBox
        anchors.horizontalCenter: parent.horizontalCenter; anchors.bottom: parent.bottom; anchors.bottomMargin: 32
        width: Math.min(640, toastText.implicitWidth + 48); height: 52; radius: 0
        color: "#fbfbf9"; border.color: "#bec3c8"; opacity: 0; visible: opacity > 0
        Behavior on opacity { NumberAnimation { duration: 200 } }
        Text { id: toastText; anchors.centerIn: parent; width: parent.width - 40; elide: Text.ElideRight; horizontalAlignment: Text.AlignHCenter; color: win.textHi; font.pixelSize: 14 }
        Timer { id: toastTimer; interval: 6000; onTriggered: toastBox.opacity = 0 }
    }
}
