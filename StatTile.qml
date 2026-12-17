import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui

import "StatsFormat.js" as Fmt

// One headline figure: what it is, the value, its change against the
// previous period, and the counts behind it. `delta` is {dir, text} from
// StatsFormat.statsView, or null when there is no previous period.
BorderSurface {
  id: root

  property string label: ""
  property string value: ""
  property var delta: null
  property string caption: ""
  property color foreground: Commons.Color.foreground
  property string fontFamily: Style.font.family

  readonly property int inset: Style.spacing.xl

  implicitHeight: column.implicitHeight + 2 * inset
  radius: Style.cornerRadius
  color: Style.normalFill
  borderSpec: Border.none()

  Column {
    id: column
    x: root.inset
    y: root.inset
    width: root.width - 2 * root.inset
    spacing: Style.spacing.xs

    Text {
      width: parent.width
      textFormat: Text.PlainText
      text: root.label
      elide: Text.ElideRight
      color: Qt.darker(root.foreground, 1.3)
      font.family: root.fontFamily
      font.pixelSize: Style.font.bodySmall
    }

    Text {
      textFormat: Text.PlainText
      text: root.value
      color: Commons.Color.accent
      font.family: root.fontFamily
      font.bold: true
      font.pixelSize: Style.font.display
    }

    Text {
      width: parent.width
      visible: root.delta !== null
      textFormat: Text.PlainText
      text: root.delta === null ? ""
        : (root.delta.dir > 0 ? Fmt.GLYPH.up + " " : root.delta.dir < 0 ? Fmt.GLYPH.down + " " : "")
          + root.delta.text
      wrapMode: Text.WordWrap
      color: root.delta !== null && root.delta.dir > 0
        ? Commons.Color.accent : Qt.darker(root.foreground, 1.3)
      font.family: root.fontFamily
      font.pixelSize: Style.font.caption
    }

    Text {
      width: parent.width
      visible: root.caption !== ""
      textFormat: Text.PlainText
      text: root.caption
      wrapMode: Text.WordWrap
      color: Qt.darker(root.foreground, 1.5)
      font.family: root.fontFamily
      font.pixelSize: Style.font.caption
    }
  }
}
