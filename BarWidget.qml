import QtQuick
import Quickshell
import qs.Commons
import qs.Commons as Commons
import qs.Ui

import "StatsFormat.js" as Fmt

// kind: "bar-widget". `opened`, `popoutSwitchClosing`, open()/close()/
// toggle()/closeForPopoutSwitch() are NOT part of the BarWidget base type:
// plugin authors implement them, forwarding to the loaded StatsPanel so
// "opened" stays in sync ("panel opens once but not again" if this
// forwarding is skipped).
BarWidget {
  id: root

  moduleName: "io.github.gio1612.omarchy-adoption"

  readonly property bool opened: panelLoader.item ? panelLoader.item.opened : false
  property bool popoutSwitchClosing: false

  function open() { if (panelLoader.item) panelLoader.item.open() }
  function close() { if (panelLoader.item) panelLoader.item.close() }
  function toggle() { root.opened ? root.close() : root.open() }
  function closeForPopoutSwitch() {
    if (panelLoader.item) panelLoader.item.closeForPopoutSwitch()
  }

  readonly property string windowKey: Fmt.windowFor(root.setting("window", "Today")).key
  readonly property string vialLayout: String(root.setting("vialLayout", "") || "")
  readonly property var label: Fmt.barLabel(client.connected, client.lastStats,
                                            Commons.I18n.formatNumber, root.vialLayout !== "")

  // Right-click opens the panel on the Corne layers, when there are any.
  function openLayers() {
    var panel = panelLoader.item as StatsPanel
    if (panel && root.vialLayout !== "") panel.tab = "layers"
    root.toggle()
  }

  // The panel's window buttons write the same setting the settings panel
  // edits. Applied locally first so the panel follows the click; the
  // shell.json write comes back through the bar as the same value.
  function selectWindow(key) {
    var entry = { id: root.moduleName }
    for (var name in root.settings) if (name !== "id") entry[name] = root.settings[name]
    entry.window = Fmt.windowFor(key).label
    root.settings = entry
    if (root.bar && root.bar.shell && typeof root.bar.shell.updateEntryInline === "function")
      root.bar.shell.updateEntryInline(root.moduleName, entry)
  }

  BackendClient {
    id: client
    window: root.windowKey
  }

  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight

  // A bare MouseArea is not reliably clickable here: the bar's own per-slot
  // MouseArea (drag-to-reorder) sits on top of every widget and only
  // forwards presses to a target that registers through WidgetButton.
  WidgetButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: root.label.text
    tooltipText: root.label.tooltip
    dimmed: root.label.status === "offline"
    active: root.label.status === "blocked"

    onPressed: function(b) {
      if (b === Qt.LeftButton) root.toggle()
      else if (b === Qt.RightButton) root.openLayers()
    }
  }

  // The keyboard share as a 2 px meter under the label. Drawn only: input
  // stays on the WidgetButton.
  Rectangle {
    id: meter
    visible: root.label.frac >= 0 && !(root.bar && root.bar.vertical)
    anchors.horizontalCenter: parent.horizontalCenter
    anchors.bottom: parent.bottom
    anchors.bottomMargin: Style.space(4)
    width: button.labelWidth
    height: Style.space(2)
    color: Util.alpha(Commons.Color.muted, 0.45)

    Rectangle {
      width: Math.round(parent.width * Math.max(0, root.label.frac))
      height: parent.height
      color: root.label.frac < 0.5 ? Commons.Color.warning : meterTokens.signal
    }
  }

  Tokens {
    id: meterTokens
  }

  Loader {
    id: panelLoader
    active: true
    sourceComponent: Component {
      StatsPanel {
        anchorItem: root
        bar: root.bar
        moduleName: root.moduleName
        backend: client
        vialLayout: root.vialLayout
        onWindowSelected: function(key) { root.selectWindow(key) }
      }
    }
  }
}
