import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui

import "StatsFormat.js" as Fmt

// The bar widget's popup, loaded by BarWidget.qml's own Loader. Not named
// Panel.qml: qs.Ui exports a type called Panel, which BarWidget.qml would
// then see twice.
//
// A header, four pinned tiles that are both the scoreboard and the tabs
// (Habits, Typing, Keys, Layers), the selected tab's body, and a footer
// with the input health and the way into Diagnostics. It reads the
// BackendClient directly and owns the requests only the panel needs.
// Every number comes out of StatsFormat.js. Each derived value is one
// property here, so a stats push never hands a Repeater a fresh model.
Panel {
  id: root

  manageIpc: false

  required property Item anchorItem
  required property BackendClient backend

  signal windowSelected(string key)

  readonly property string fontFamily: bar ? bar.fontFamily : Style.font.family
  readonly property var num: Commons.I18n.formatNumber

  Tokens {
    id: theme
    foreground: root.barForeground
    fontFamily: root.fontFamily
  }

  // The selected tab, kept while the shell runs. Layers exists only with a
  // Vial layout configured.
  property string tab: "habits"
  property bool diagnosticsOpen: false
  property string vialLayout: ""
  readonly property var tabs: vialLayout !== ""
    ? ["habits", "typing", "keys", "layers"] : ["habits", "typing", "keys"]
  readonly property string shownTab: tabs.indexOf(tab) >= 0 ? tab : "habits"
  readonly property var tabNames: ({ habits: "Habits", typing: "Typing", keys: "Keys", layers: "Layers" })

  readonly property string status: Fmt.panelStatus(backend.connected, backend.lastStats)
  readonly property var view: Fmt.statsView(backend.lastStats, backend.lastRecords, num)
  readonly property var trend: Fmt.trendView(backend.lastHistory)
  readonly property var spark: Fmt.sparkline(backend.lastHistory)
  readonly property var best: Fmt.bestBurst(backend.lastRecords, backend.lastStats, num)
  readonly property var footer: Fmt.footerView(status, backend.lastStats ? backend.lastStats.input_health : null, num)
  readonly property var health: Fmt.inputHealthView(backend.lastStats, num)

  // The modifier filter only reshapes the last answer; the keyboard filter
  // is a new request. While a request is out the board is empty.
  property string keyFilter: "all"
  property string keyDevice: ""
  readonly property bool keysPending: backend.keyHeatmapInFlight > 0
  readonly property var shownHeatmap: keysPending ? null : backend.lastKeyHeatmap
  readonly property var keyView: Fmt.keyHeatmapView(shownHeatmap, keyFilter, 10, num)
  readonly property var allKeysView: keyFilter === "all" ? keyView
    : Fmt.keyHeatmapView(shownHeatmap, "all", 1, num)
  readonly property var keyHeadline: Fmt.keyHeadline(keyView.total, keyFilter, view.window, num, keysPending)
  readonly property var keyDeviceOptions: Fmt.keyDeviceOptions(backend.lastKeyHeatmap, keyDevice)
  readonly property var keyboardSplit: Fmt.keyboardSplit(shownHeatmap, num)
  readonly property bool hasKeys: keyView.total > 0

  readonly property var keymapView: Fmt.keymapView(backend.lastKeymap)
  readonly property bool layoutHeader: shownTab === "layers" && !diagnosticsOpen && backend.connected
                                       && keymapView.ok && backend.lastKeymapError === ""

  readonly property var tiles: Fmt.tiles(view, status, {
    total: shownHeatmap ? Number(shownHeatmap.total) || 0 : null,
    top: allKeysView.top.length > 0 ? allKeysView.top[0] : null,
    pending: keysPending,
    corne: Fmt.corneShare(shownHeatmap),
  }, {
    show: vialLayout !== "",
    ok: keymapView.ok,
    error: backend.lastKeymapError !== "",
    layers: keymapView.layers.length,
    day: Fmt.layoutDay(keymapView.generated, new Date()),
  }, num)

  function selectTab(id) {
    diagnosticsOpen = false
    tab = id
  }

  function cycleTab(step) {
    var at = tabs.indexOf(shownTab)
    selectTab(tabs[(at + step + tabs.length) % tabs.length])
  }

  // Records, history and the heatmap change on a day boundary or are a
  // window-long aggregate: fetched when the panel opens (or the daemon
  // comes back while it is open), never on a stats push.
  function refresh() {
    if (!opened || !backend.connected) return
    backend.requestRecords()
    backend.requestHistory(14)
    backend.requestKeyHeatmap(keyDevice)
  }

  onOpenedChanged: refresh()
  onKeyDeviceChanged: if (opened) backend.requestKeyHeatmap(keyDevice)
  onVialLayoutChanged: backend.requestKeymap(vialLayout)

  Connections {
    target: root.backend
    function onConnectedChanged() {
      // The LAYERS tile reads the layout even when its tab is closed.
      if (root.backend.connected && root.vialLayout !== "") root.backend.requestKeymap(root.vialLayout)
      root.refresh()
    }
    function onWindowChanged() { if (root.opened) root.backend.requestKeyHeatmap(root.keyDevice) }
  }

  component Body: Column {
    width: parent ? parent.width : 0
    spacing: Style.space(12)
  }

  KeyboardPanel {
    id: keyboardPanel
    anchorItem: root.anchorItem
    // `owner` is not optional. Without it KeyboardPanel.close() (an outside
    // click, or the bar handing the popout to another widget) assigns
    // `open = false`, destroying the `open: root.opened` binding below, and
    // the panel never reopens until the shell restarts. With an owner it
    // goes through Panel.close() and the binding survives.
    owner: root
    bar: root.bar
    open: root.opened
    // contentWidth is the card's, padding included: add it so the content
    // itself is 600 wide. The card's horizontal inset equals its vertical one.
    contentWidth: fittedContentWidth(Style.space(600) + verticalContentInset)
    contentHeight: fittedContentHeight(keyboardPanel.loadedContentHeight)
    focusTarget: keyboardPanel.loadedContent

    // Built the first time the panel opens, and kept after that.
    content: PanelKeyCatcher {
      anchors.fill: parent
      implicitHeight: layout.implicitHeight
      onCloseRequested: root.close()
      onTabRequested: function(direction) { root.cycleTab(direction) }
      onMoveRequested: function(dx, dy) {
        if (dx !== 0) root.cycleTab(dx)
        else if (root.shownTab === "layers" && !root.diagnosticsOpen) layersBody.cycle(dy)
        else root.windowSelected(Fmt.cycleWindow(root.backend.window, dy))
      }
      onTextKey: function(text) {
        var at = "1234".indexOf(text)
        if (at >= 0 && at < root.tabs.length) root.selectTab(root.tabs[at])
      }

      Column {
        id: layout
        width: parent.width
        spacing: Style.space(14)

        Item {
          id: header
          width: parent.width
          height: Math.max(Style.space(28), titleText.implicitHeight, windowButtons.implicitHeight)

          PanelText {
            id: titleText
            anchors.left: parent.left
            anchors.verticalCenter: parent.verticalCenter
            tokens: theme
            text: "Adoption Tracker"
            font.pixelSize: Style.font.subtitle
            font.bold: true
          }

          ButtonGroup {
            id: windowButtons
            visible: !root.layoutHeader
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            spacing: Style.spacing.sm
            options: Fmt.windowOptions()
            value: root.backend.window
            foreground: root.barForeground
            fontFamily: root.fontFamily
            fontSize: Style.font.bodySmall
            focusable: false
            onChanged: function(value) { root.windowSelected(value) }
          }

          // On Layers the window does not apply: the layout file and its age.
          Row {
            visible: root.layoutHeader
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            spacing: Style.space(6)

            PanelText {
              tokens: theme
              text: Fmt.GLYPH.keyboard
              color: theme.dim
              font.pixelSize: Style.font.bodySmall
            }

            PanelText {
              tokens: theme
              text: root.keymapView.file + " · day " + Fmt.layoutDay(root.keymapView.generated, new Date())
              color: theme.secondary
            }
          }
        }

        Row {
          id: tileRow
          width: parent.width
          spacing: Style.space(8)
          readonly property real tileWidth: (width - spacing * (root.tiles.length - 1)) / root.tiles.length

          TabTile {
            width: tileRow.tileWidth
            tokens: theme
            tile: root.tiles[0]
            selected: !root.diagnosticsOpen && root.shownTab === "habits"
            onClicked: root.selectTab("habits")
          }

          TabTile {
            width: tileRow.tileWidth
            tokens: theme
            tile: root.tiles[1]
            selected: !root.diagnosticsOpen && root.shownTab === "typing"
            onClicked: root.selectTab("typing")
          }

          TabTile {
            width: tileRow.tileWidth
            tokens: theme
            tile: root.tiles[2]
            selected: !root.diagnosticsOpen && root.shownTab === "keys"
            onClicked: root.selectTab("keys")
          }

          TabTile {
            visible: root.tiles.length > 3
            width: tileRow.tileWidth
            tokens: theme
            tile: root.tiles[root.tiles.length - 1]
            selected: !root.diagnosticsOpen && root.shownTab === "layers"
            onClicked: root.selectTab("layers")
          }
        }

        // The selected tab, as tall as its content. KeyboardPanel caps the
        // card at the screen's height.
        Item {
          id: body
          width: parent.width
          height: shown ? shown.implicitHeight : 0
          readonly property Item shown: root.diagnosticsOpen ? diagnosticsBody
            : root.shownTab === "typing" ? typingBody
            : root.shownTab === "keys" ? keysBody
            : root.shownTab === "layers" ? layersPage
            : habitsBody

          Body {
            id: habitsBody
            visible: body.shown === habitsBody

            StatusBanner {
              width: parent.width
              status: root.status
              inputHealth: root.backend.lastStats ? root.backend.lastStats.input_health : null
              inSpan: root.view.window.inSpan
              foreground: root.barForeground
              fontFamily: root.fontFamily
            }

            HabitsTab {
              width: parent.width
              visible: root.status === "ready"
              tokens: theme
              view: root.view
              trend: root.trend
            }
          }

          Body {
            id: typingBody
            visible: body.shown === typingBody

            StatusBanner {
              width: parent.width
              status: root.status
              inputHealth: root.backend.lastStats ? root.backend.lastStats.input_health : null
              inSpan: root.view.window.inSpan
              foreground: root.barForeground
              fontFamily: root.fontFamily
            }

            TypingTab {
              width: parent.width
              visible: root.status === "ready"
              tokens: theme
              view: root.view
              spark: root.spark
              best: root.best
            }
          }

          Body {
            id: keysBody
            visible: body.shown === keysBody

            readonly property bool banner: root.status === "offline" || root.status === "blocked"
              || (root.status === "empty" && !root.hasKeys && !root.keysPending)

            StatusBanner {
              width: parent.width
              visible: keysBody.banner
              status: root.status
              inputHealth: root.backend.lastStats ? root.backend.lastStats.input_health : null
              inSpan: root.view.window.inSpan
              foreground: root.barForeground
              fontFamily: root.fontFamily
            }

            KeysTab {
              width: parent.width
              visible: !keysBody.banner && root.status !== "loading"
              tokens: theme
              view: root.keyView
              headline: root.keyHeadline
              deviceOptions: root.keyDeviceOptions
              device: root.keyDevice
              filter: root.keyFilter
              split: root.keyboardSplit
              onFilterSelected: function(value) { root.keyFilter = value }
              onDeviceSelected: function(value) { root.keyDevice = value }
            }
          }

          Body {
            id: layersPage
            visible: body.shown === layersPage

            StatusBanner {
              width: parent.width
              visible: root.status === "offline"
              status: root.status
              foreground: root.barForeground
              fontFamily: root.fontFamily
            }

            CorneLayers {
              id: layersBody
              width: parent.width
              visible: root.backend.connected
              tokens: theme
              view: root.keymapView
              error: root.backend.lastKeymapError
              path: root.vialLayout
            }
          }

          Body {
            id: diagnosticsBody
            visible: body.shown === diagnosticsBody

            PanelText {
              tokens: theme
              text: "DIAGNOSTICS"
              color: theme.dim
              font.letterSpacing: Style.space(1)
            }

            BorderSurface {
              width: parent.width
              height: healthColumn.implicitHeight + 2 * Style.space(14)
              radius: Style.cornerRadius
              color: theme.fill

              Column {
                id: healthColumn
                x: Style.space(16)
                y: Style.space(14)
                width: parent.width - 2 * x
                spacing: Style.space(6)

                PanelText {
                  tokens: theme
                  text: "INPUT HEALTH"
                  color: theme.dim
                  font.letterSpacing: Style.space(1)
                }

                HealthRow { label: "Keyboards"; value: root.health.keyboards }
                HealthRow { label: "Devices readable"; value: root.health.readable }
                HealthRow { label: "Devices blocked"; value: root.health.blocked }
                HealthRow { label: "Mouse weight"; value: root.health.mouseWeight }
                HealthRow { label: "Navigation counted since"; value: root.health.since }
              }
            }

            BorderSurface {
              width: parent.width
              height: audit.implicitHeight + 2 * Style.space(14)
              radius: Style.cornerRadius
              color: theme.fill

              AuditLogSection {
                id: audit
                x: Style.space(16)
                y: Style.space(14)
                width: parent.width - 2 * x
                loggingEnabled: root.backend.loggingEnabled
                lines: root.backend.lastLog
                totalLines: root.backend.lastLogTotal
                foreground: root.barForeground
                fontFamily: root.fontFamily
                onToggleRequested: root.backend.setLogging(!root.backend.loggingEnabled)
                onRefreshRequested: root.backend.requestLog(root.auditLogLimit)
              }
            }
          }
        }

        PanelSeparator {
          foreground: root.barForeground
        }

        Item {
          width: parent.width
          height: Math.max(footerText.implicitHeight, diagnosticsButton.implicitHeight)

          Rectangle {
            id: footerDot
            anchors.verticalCenter: parent.verticalCenter
            width: Style.space(8)
            height: width
            radius: width / 2
            color: theme.tone(root.footer.tone === "neutral" ? "none" : root.footer.tone)
          }

          PanelText {
            id: footerText
            anchors.left: footerDot.right
            anchors.leftMargin: Style.space(8)
            anchors.right: diagnosticsButton.left
            anchors.rightMargin: Style.space(8)
            anchors.verticalCenter: parent.verticalCenter
            tokens: theme
            text: root.footer.text
            elide: Text.ElideRight
            color: theme.secondary
          }

          Button {
            id: diagnosticsButton
            visible: root.backend.connected
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            text: root.diagnosticsOpen ? Fmt.GLYPH.back + " Back to " + root.tabNames[root.shownTab]
              : "Diagnostics " + Fmt.GLYPH.next
            bordered: true
            foreground: root.barForeground
            fontFamily: root.fontFamily
            fontSize: Style.font.caption
            horizontalPadding: Style.spacing.lg
            verticalPadding: Style.spacing.xs
            onClicked: root.diagnosticsOpen = !root.diagnosticsOpen
          }
        }
      }
    }
  }

  component HealthRow: Row {
    property string label: ""
    property string value: ""
    spacing: 0

    PanelText {
      width: Style.space(200)
      tokens: theme
      text: parent.label
      color: theme.secondary
      font.pixelSize: Style.font.bodySmall
    }

    PanelText {
      tokens: theme
      text: parent.value
      font.pixelSize: Style.font.bodySmall
    }
  }

  readonly property int auditLogLimit: 120

  // Re-read the layout while the Layers tab is on screen, so a layout saved
  // from Vial shows up within one tick. The first tick is the fetch.
  Timer {
    interval: 10000
    running: root.opened && root.shownTab === "layers" && !root.diagnosticsOpen
             && root.backend.connected && root.vialLayout !== ""
    repeat: true
    triggeredOnStart: true
    onTriggered: root.backend.requestKeymap(root.vialLayout)
  }

  // Tail the audit log only while it is on screen and logging is on. The
  // first tick is the one place the log is fetched.
  Timer {
    interval: 2000
    running: root.opened && root.diagnosticsOpen && root.backend.connected
             && root.backend.loggingEnabled
    repeat: true
    triggeredOnStart: true
    onTriggered: root.backend.requestLog(root.auditLogLimit)
  }
}
