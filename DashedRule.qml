import QtQuick
import qs.Commons

// A dashed 1 px line along the item's width, or its height when vertical.
Item {
  id: root

  property color color: "white"
  property bool vertical: false
  property int dash: Style.space(3)

  readonly property real length: vertical ? height : width

  implicitWidth: vertical ? Math.max(1, Style.space(1)) : 0
  implicitHeight: vertical ? 0 : Math.max(1, Style.space(1))

  Repeater {
    model: root.dash > 0 ? Math.ceil(root.length / (2 * root.dash)) : 0

    Rectangle {
      required property int index
      readonly property real start: index * 2 * root.dash
      x: root.vertical ? 0 : start
      y: root.vertical ? start : 0
      width: root.vertical ? root.width : Math.min(root.dash, root.length - start)
      height: root.vertical ? Math.min(root.dash, root.length - start) : root.height
      color: root.color
    }
  }
}
