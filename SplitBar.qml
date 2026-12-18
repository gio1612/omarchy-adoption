import QtQuick
import qs.Commons

// One share of a whole as a filled track: the keyboard side in `fillColor`,
// the rest in `restColor`, each labelled when its segment has room for it.
// `halfMark` draws a dashed line at 50% with its caption above the bar.
// Children are drawn over the track (ticks).
Item {
  id: root

  required property Tokens tokens
  property real frac: 0
  property color fillColor: tokens.signal
  property color restColor: Util.alpha(tokens.neutral, 0.38)
  property string fillText: ""
  property string restText: ""
  property bool halfMark: false

  readonly property real fillWidth: Math.round(width * Math.max(0, Math.min(1, frac)))
  readonly property int inset: Style.space(10)
  // A label sits inside its own segment when it fits there; the fill label
  // otherwise moves just past the fill, onto the rest of the track. The rest
  // label shows only in the room left after the fill label.
  readonly property bool fillLabelInside: fillLabel.implicitWidth + 2 * inset <= fillWidth
  readonly property real fillLabelEnd: fillText === "" ? fillWidth
    : (fillLabelInside ? fillWidth : fillWidth + inset + fillLabel.implicitWidth)

  implicitHeight: Style.space(6)

  Rectangle {
    anchors.fill: parent
    radius: Math.min(height / 2, Style.space(3))
    color: root.restColor
  }

  Rectangle {
    width: root.fillWidth
    height: parent.height
    radius: Math.min(height / 2, Style.space(3))
    color: root.fillColor
  }

  PanelText {
    id: fillLabel
    tokens: root.tokens
    visible: root.fillText !== "" && root.fillLabelEnd + root.inset <= root.width
    x: root.fillLabelInside ? root.inset : root.fillWidth + root.inset
    anchors.verticalCenter: parent.verticalCenter
    text: root.fillText
    color: root.fillLabelInside ? root.tokens.onFill(root.fillColor) : root.tokens.foreground
    font.pixelSize: Style.font.bodySmall
    font.bold: true
  }

  PanelText {
    id: restLabel
    tokens: root.tokens
    visible: root.restText !== ""
      && root.width - root.fillLabelEnd >= restLabel.implicitWidth + 3 * root.inset
    anchors.right: parent.right
    anchors.rightMargin: root.inset
    anchors.verticalCenter: parent.verticalCenter
    text: root.restText
    font.pixelSize: Style.font.bodySmall
  }

  DashedRule {
    visible: root.halfMark
    vertical: true
    x: Math.round(root.width / 2)
    y: -halfLabel.implicitHeight
    height: root.height + halfLabel.implicitHeight
    color: Util.alpha(root.tokens.foreground, 0.55)
  }

  PanelText {
    id: halfLabel
    tokens: root.tokens
    visible: root.halfMark
    x: Math.round(root.width / 2) + Style.space(4)
    anchors.bottom: parent.top
    text: "50%"
    color: root.tokens.secondary
  }
}
