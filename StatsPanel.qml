import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui

import "StatsFormat.js" as Fmt

// The bar widget's popup, loaded by BarWidget.qml's own Loader. Not named
// Panel.qml: qs.Ui exports a type called Panel, which BarWidget.qml would
// then see twice.
//
// It reads the BackendClient directly and owns the requests only the panel
// needs (records, history, key heatmap, audit log). Every number comes out
// of StatsFormat.js. Scalars come from one statsView binding; arrays from
// history, records and the heatmap are kept in their own properties, so a
// stats push never hands a Repeater a fresh model.
Panel {
  id: root

  manageIpc: false

  required property Item anchorItem
  required property BackendClient backend

  signal windowSelected(string key)

  readonly property string fontFamily: bar ? bar.fontFamily : Style.font.family
  readonly property string status: Fmt.panelStatus(backend.connected, backend.lastStats)
  readonly property bool hasData: backend.connected && !!backend.lastStats
                                  && !!backend.lastStats.has_data
  readonly property var view: Fmt.statsView(backend.lastStats, Commons.I18n.formatNumber)

  readonly property var trendBars: Fmt.trendBars(backend.lastHistory)
  readonly property var spark: Fmt.sparkline(backend.lastHistory)
  readonly property int historyDays: Fmt.historySeries(backend.lastHistory).length
  readonly property string oldestDay: trendBars.length > 0 ? Fmt.shortDay(trendBars[0].day) : ""
  readonly property var recordCards: Fmt.recordCards(backend.lastRecords, Commons.I18n.formatNumber)

  // The modifier filter only reshapes the last answer; the keyboard filter
  // is a new request.
  property string keyFilter: "all"
  property string keyDevice: ""
  readonly property var keyView: Fmt.keyHeatmapView(backend.lastKeyHeatmap, keyFilter, 10,
                                                    Commons.I18n.formatNumber)
  readonly property var keyDeviceOptions: Fmt.keyDeviceOptions(backend.lastKeyHeatmap, keyDevice)
  readonly property bool hasKeys: backend.connected && keyView.total > 0

  // The Vial layout the cheat sheet reads (the `vialLayout` setting); empty
  // hides the section.
  property string vialLayout: ""
  property bool layersOpen: true
  readonly property var keymapView: Fmt.keymapView(backend.lastKeymap)

  property bool diagnosticsOpen: false
  readonly property int auditLogLimit: 120

  // Records and history change on a day boundary and the heatmap is a
  // window-long aggregate: all three are fetched when the panel opens (or
  // the daemon comes back while it is open), never on a stats push.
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
    function onConnectedChanged() { root.refresh() }
    function onWindowChanged() { if (root.opened) root.backend.requestKeyHeatmap(root.keyDevice) }
  }

  component SectionHeader: Item {
    id: sectionHeader
    property string text: ""
    property string note: ""
    width: parent ? parent.width : 0
    height: Math.max(headerLabel.implicitHeight, noteLabel.implicitHeight)

    PanelSectionHeader {
      id: headerLabel
      anchors.left: parent.left
      anchors.verticalCenter: parent.verticalCenter
      text: sectionHeader.text
      foreground: root.barForeground
      fontFamily: root.fontFamily
    }

    Text {
      id: noteLabel
      anchors.right: parent.right
      anchors.verticalCenter: parent.verticalCenter
      textFormat: Text.PlainText
      text: sectionHeader.note
      color: Qt.darker(root.barForeground, 1.5)
      font.family: root.fontFamily
      font.pixelSize: Style.font.caption
    }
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
    contentWidth: fittedContentWidth(Style.space(600))
    contentHeight: fittedContentHeight(keyboardPanel.loadedContentHeight)
    focusTarget: keyboardPanel.loadedContent

    // Built the first time the panel opens, and kept after that.
    content: PanelKeyCatcher {
      anchors.fill: parent
      implicitHeight: header.height + Style.spacing.xl + contentColumn.implicitHeight
      onCloseRequested: root.close()

      // Pinned outside the scroll area so the window choice stays visible.
      Item {
        id: header
        anchors.top: parent.top
        anchors.left: parent.left
        anchors.right: parent.right
        height: Math.max(titleText.implicitHeight, windowButtons.implicitHeight)

        Text {
          id: titleText
          anchors.left: parent.left
          anchors.verticalCenter: parent.verticalCenter
          textFormat: Text.PlainText
          text: "Adoption Tracker"
          color: root.barForeground
          font.family: root.fontFamily
          font.bold: true
          font.pixelSize: Style.font.subtitle
        }

        ButtonGroup {
          id: windowButtons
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
      }

      // The body scrolls: with every section shown it can be taller than
      // the screen, and KeyboardPanel clips at that point.
      Flickable {
        id: body
        anchors.top: header.bottom
        anchors.topMargin: Style.spacing.xl
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        contentWidth: width
        contentHeight: contentColumn.implicitHeight
        boundsBehavior: Flickable.StopAtBounds
        clip: true

        Column {
          id: contentColumn
          width: body.width
          spacing: Style.spacing.xl

          StatusBanner {
            width: parent.width
            status: root.status
            inputHealth: root.backend.lastStats ? root.backend.lastStats.input_health : null
            inSpan: root.view.window.inSpan
            foreground: root.barForeground
            fontFamily: root.fontFamily
          }

          // Adoption
          Column {
            width: parent.width
            visible: root.hasData
            spacing: Style.spacing.lg

            SectionHeader {
              text: "ADOPTION · " + root.view.window.title.toUpperCase()
              note: root.view.since !== "" ? "since " + root.view.since : ""
            }

            Row {
              id: tiles
              width: parent.width
              spacing: Style.spacing.lg
              readonly property real tileWidth: (width - spacing) / 2
              readonly property real tileHeight: Math.max(navTile.implicitHeight,
                                                          launchTile.implicitHeight)

              StatTile {
                id: navTile
                width: tiles.tileWidth
                height: tiles.tileHeight
                label: "Keyboard navigation"
                value: root.view.nav.value
                delta: root.view.nav.delta
                caption: root.view.nav.caption
                foreground: root.barForeground
                fontFamily: root.fontFamily
              }

              StatTile {
                id: launchTile
                width: tiles.tileWidth
                height: tiles.tileHeight
                label: "Keybind launches"
                value: root.view.launch.value
                delta: root.view.launch.delta
                caption: root.view.launch.caption
                foreground: root.barForeground
                fontFamily: root.fontFamily
              }
            }

            Text {
              width: parent.width
              textFormat: Text.PlainText
              text: root.view.cheatsheet
              wrapMode: Text.WordWrap
              color: Qt.darker(root.barForeground, 1.2)
              font.family: root.fontFamily
              font.pixelSize: Style.font.bodySmall
            }

            TrendBars {
              width: parent.width
              animated: root.opened
              bars: root.trendBars
              title: "Keyboard navigation share by day · last " + root.historyDays + " days"
              oldestLabel: root.oldestDay
              foreground: root.barForeground
              fontFamily: root.fontFamily
            }
          }

          PanelSeparator {
            visible: root.hasData
            foreground: root.barForeground
          }

          // Typing
          Column {
            width: parent.width
            visible: root.hasData
            spacing: Style.spacing.lg

            SectionHeader {
              text: "TYPING · " + root.view.window.title.toUpperCase()
            }

            Row {
              id: typingRow
              width: parent.width
              spacing: Style.spacing.lg

              StatTile {
                id: wpmTile
                width: (typingRow.width - typingRow.spacing) / 2
                label: "Average speed, WPM"
                value: root.view.typing.value
                delta: root.view.typing.delta
                caption: root.view.typing.caption
                foreground: root.barForeground
                fontFamily: root.fontFamily
              }

              Column {
                width: (typingRow.width - typingRow.spacing) / 2
                spacing: Style.spacing.sm

                Text {
                  id: sparkTitle
                  width: parent.width
                  textFormat: Text.PlainText
                  text: "Daily average · last " + root.historyDays + " days"
                  elide: Text.ElideRight
                  color: Qt.darker(root.barForeground, 1.3)
                  font.family: root.fontFamily
                  font.pixelSize: Style.font.caption
                }

                Sparkline {
                  id: sparkChart
                  width: parent.width
                  height: Math.max(sparkChart.implicitHeight,
                                   wpmTile.height - sparkTitle.implicitHeight
                                   - sparkCaption.implicitHeight - 2 * parent.spacing)
                  visible: sparkChart.hasLine
                  chart: root.spark
                  foreground: root.barForeground
                  fontFamily: root.fontFamily
                }

                Text {
                  id: sparkCaption
                  width: parent.width
                  textFormat: Text.PlainText
                  text: root.spark.points.length > 0
                    ? "low " + Math.round(root.spark.low) + " · high " + Math.round(root.spark.high) + " WPM"
                    : "Needs two days of typing"
                  elide: Text.ElideRight
                  color: Qt.darker(root.barForeground, 1.5)
                  font.family: root.fontFamily
                  font.pixelSize: Style.font.caption
                }
              }
            }
          }

          PanelSeparator {
            visible: root.hasKeys
            foreground: root.barForeground
          }

          // Keys
          Column {
            width: parent.width
            visible: root.hasKeys
            spacing: Style.spacing.lg

            SectionHeader {
              text: "KEYS · " + root.view.window.title.toUpperCase()
              note: root.keyView.layoutName
            }

            KeyHeatmap {
              width: parent.width
              view: root.keyView
              filters: Fmt.KEY_FILTERS
              filter: root.keyFilter
              deviceOptions: root.keyDeviceOptions
              device: root.keyDevice
              caption: Fmt.formatKeyTotal(root.keyView.total, root.keyFilter,
                                          Commons.I18n.formatNumber)
              foreground: root.barForeground
              fontFamily: root.fontFamily
              onFilterSelected: function(value) { root.keyFilter = value }
              onDeviceSelected: function(value) { root.keyDevice = value }
            }
          }

          PanelSeparator {
            visible: layersSection.visible
            foreground: root.barForeground
          }

          // Layer cheat sheet, from the configured Vial layout.
          Column {
            id: layersSection
            width: parent.width
            visible: root.backend.connected && root.vialLayout !== ""
            spacing: Style.spacing.lg

            Button {
              width: parent.width
              leftAlign: true
              text: "Corne layers"
              iconText: root.layersOpen ? Fmt.GLYPH.expand : Fmt.GLYPH.collapse
              iconSize: Style.font.bodySmall
              foreground: root.barForeground
              fontFamily: root.fontFamily
              fontSize: Style.font.bodySmall
              onClicked: root.layersOpen = !root.layersOpen
            }

            CorneLayers {
              width: parent.width
              visible: root.layersOpen
              view: root.keymapView
              error: root.backend.lastKeymapError
              foreground: root.barForeground
              fontFamily: root.fontFamily
            }
          }

          PanelSeparator {
            visible: records.visible
            foreground: root.barForeground
          }

          // Personal bests
          Column {
            id: records
            width: parent.width
            visible: root.backend.connected && root.recordCards.length > 0
            spacing: Style.spacing.lg

            SectionHeader {
              text: "PERSONAL BESTS"
            }

            RecordsList {
              width: parent.width
              cards: root.recordCards
              foreground: root.barForeground
              fontFamily: root.fontFamily
            }
          }

          PanelSeparator {
            visible: root.backend.connected
            foreground: root.barForeground
          }

          // Diagnostics, collapsed by default.
          Column {
            width: parent.width
            visible: root.backend.connected
            spacing: Style.spacing.lg

            Button {
              width: parent.width
              leftAlign: true
              text: "Diagnostics"
              iconText: root.diagnosticsOpen ? Fmt.GLYPH.expand : Fmt.GLYPH.collapse
              iconSize: Style.font.bodySmall
              foreground: root.barForeground
              fontFamily: root.fontFamily
              fontSize: Style.font.bodySmall
              onClicked: root.diagnosticsOpen = !root.diagnosticsOpen
            }

            Text {
              width: parent.width
              visible: root.diagnosticsOpen
              textFormat: Text.PlainText
              text: Fmt.inputHealthLine(root.backend.lastStats ? root.backend.lastStats.input_health : null,
                                        Commons.I18n.formatNumber)
              wrapMode: Text.WordWrap
              color: Qt.darker(root.barForeground, 1.3)
              font.family: root.fontFamily
              font.pixelSize: Style.font.caption
            }

            AuditLogSection {
              width: parent.width
              visible: root.diagnosticsOpen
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
    }
  }

  // Re-read the layout while the cheat sheet is on screen, so a layout saved
  // from Vial shows up within one tick. The first tick is the fetch.
  Timer {
    interval: 10000
    running: root.opened && root.layersOpen && root.backend.connected && root.vialLayout !== ""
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
