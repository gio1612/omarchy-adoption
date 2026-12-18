import QtQuick
import qs.Commons
import qs.Ui

// One of the pinned tiles that are both the scoreboard and the tabs.
// `tile` is one entry of StatsFormat.tiles().
BorderSurface {
  id: root

  required property Tokens tokens
  required property var tile
  property bool selected: false

  signal clicked()

  readonly property int padX: Style.space(10)
  readonly property int padY: Style.space(8)

  implicitHeight: Style.space(72)
  radius: Style.cornerRadius
  color: selected || mouse.containsMouse
    ? Util.alpha(tokens.foreground, Style.hoverFillAlpha) : tokens.fill

  PanelText {
    id: label
    tokens: root.tokens
    x: root.padX
    y: root.padY
    text: root.tile.label
    color: root.tokens.dim
    font.letterSpacing: Style.space(1)
  }

  PanelText {
    tokens: root.tokens
    anchors.right: parent.right
    anchors.rightMargin: root.padX
    anchors.baseline: label.baseline
    text: root.tile.delta
    color: root.tokens.tone(root.tile.tone)
  }

  PanelText {
    id: value
    tokens: root.tokens
    x: root.padX
    anchors.top: label.bottom
    text: root.tile.value
    font.pixelSize: Style.font.display - Style.space(2)
    font.bold: true
  }

  PanelText {
    tokens: root.tokens
    anchors.left: value.right
    anchors.leftMargin: Style.space(5)
    anchors.right: parent.right
    anchors.rightMargin: root.padX
    anchors.baseline: value.baseline
    text: root.tile.unit
    elide: Text.ElideRight
    color: root.tokens.secondary
  }

  Row {
    id: caption
    x: root.padX
    anchors.top: value.bottom
    width: root.width - 2 * root.padX
    readonly property color tint: root.selected ? root.tokens.secondary : root.tokens.dim

    // Elided only when it is the whole caption: a caption with a bold part
    // ends in a space, which elision would count as overflow.
    PanelText {
      tokens: root.tokens
      width: root.tile.strong === "" ? Math.min(implicitWidth, caption.width) : implicitWidth
      text: root.tile.caption
      elide: root.tile.strong === "" ? Text.ElideRight : Text.ElideNone
      color: caption.tint
    }

    PanelText {
      id: strong
      tokens: root.tokens
      text: root.tile.strong
      color: root.tokens.hue(175)
      font.bold: true
    }

    PanelText {
      id: tail
      tokens: root.tokens
      text: root.tile.tail
      color: caption.tint
    }
  }

  Rectangle {
    visible: root.selected
    anchors.left: parent.left
    anchors.right: parent.right
    anchors.bottom: parent.bottom
    height: Style.space(3)
    color: root.tokens.signal
  }

  MouseArea {
    id: mouse
    anchors.fill: parent
    hoverEnabled: true
    cursorShape: Qt.PointingHandCursor
    onClicked: root.clicked()
  }
}
