import QtQuick
import qs.Commons

// The per-key press heatmap board: the reported layout's keys, each shaded
// in five levels of the signal colour by how often it was pressed.
//
// `view` is StatsFormat.keyHeatmapView(): each cell carries its position in
// key units and a level 0..5, so this file only turns units into pixels
// and levels into colour. `hoverText` is the pointed key's count line.
Item {
  id: root

  required property Tokens tokens
  property var view: null
  property string hoverText: ""

  readonly property var levels: [0, 0.14, 0.3, 0.5, 0.72, 1]
  readonly property real unit: view && view.units > 0 ? width / view.units : 0
  readonly property int rowHeight: Style.space(36)
  readonly property int keyGap: Math.max(1, Style.space(2))

  function levelColor(level) {
    return Util.alpha(tokens.signal, levels[level])
  }

  height: view ? view.rows * rowHeight - keyGap : 0

  Repeater {
    model: root.view ? root.view.cells : []

    Rectangle {
      id: key
      required property var modelData

      readonly property bool pressed: modelData.level > 0

      x: modelData.x * root.unit
      y: modelData.y * root.rowHeight
      width: modelData.w * root.unit - root.keyGap
      height: root.rowHeight - (modelData.joinBelow ? 0 : root.keyGap)
      radius: Style.cornerRadius > 0 ? Style.space(3) : 0
      color: pressed ? root.levelColor(modelData.level) : "transparent"
      border.width: pressed ? 0 : Style.normalBorderWidth
      border.color: Util.alpha(root.tokens.foreground, 0.12)

      PanelText {
        anchors.fill: parent
        anchors.leftMargin: 1
        anchors.rightMargin: 1
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        tokens: root.tokens
        text: key.modelData.label
        elide: Text.ElideRight
        font.pixelSize: Style.font.bodySmall
        font.bold: key.modelData.level >= 4
        color: key.modelData.level >= 4
          ? root.tokens.onFill(Util.mix(root.tokens.card, root.tokens.signal, root.levels[key.modelData.level]))
          : key.pressed ? root.tokens.foreground : Util.alpha(root.tokens.foreground, 0.4)
      }

      MouseArea {
        anchors.fill: parent
        hoverEnabled: true
        onContainsMouseChanged: {
          if (containsMouse) root.hoverText = key.modelData.hover
          else if (root.hoverText === key.modelData.hover) root.hoverText = ""
        }
      }
    }
  }
}
