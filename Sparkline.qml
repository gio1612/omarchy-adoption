import QtQuick
import qs.Commons
import qs.Commons as Commons

// Daily WPM line on a fixed zero floor. `chart` is StatsFormat.sparkline():
// {points: [{x, y: 0..1|null}], low, high, ceiling}. A null y is a day with
// no typing and breaks the line. The scale's ends are labelled on the right.
Item {
  id: root

  property var chart: null
  property color lineColor: Commons.Color.accent
  property color foreground: Commons.Color.foreground
  property string fontFamily: Style.font.family
  property int strokeWidth: Style.space(2)
  property int dotRadius: Style.space(3)

  readonly property var points: chart ? chart.points : []
  readonly property bool hasLine: !!points && points.length >= 2

  implicitHeight: Style.space(56)

  Text {
    id: ceilingLabel
    anchors.right: parent.right
    anchors.top: parent.top
    textFormat: Text.PlainText
    text: root.chart ? String(root.chart.ceiling) : ""
    color: Qt.darker(root.foreground, 1.6)
    font.family: root.fontFamily
    font.pixelSize: Style.font.caption
  }

  Text {
    anchors.right: parent.right
    anchors.bottom: parent.bottom
    textFormat: Text.PlainText
    text: "0"
    color: Qt.darker(root.foreground, 1.6)
    font.family: root.fontFamily
    font.pixelSize: Style.font.caption
  }

  Rectangle {
    anchors.left: parent.left
    anchors.right: canvas.right
    anchors.bottom: canvas.bottom
    height: Math.max(1, Style.space(1))
    color: Util.alpha(root.foreground, 0.25)
  }

  Canvas {
    id: canvas
    anchors.left: parent.left
    anchors.right: ceilingLabel.left
    anchors.rightMargin: Style.spacing.sm
    anchors.top: parent.top
    anchors.bottom: parent.bottom
    anchors.topMargin: Math.round(ceilingLabel.implicitHeight / 2)
    anchors.bottomMargin: Math.round(ceilingLabel.implicitHeight / 2)

    onWidthChanged: requestPaint()
    onHeightChanged: requestPaint()

    Connections {
      target: root
      function onPointsChanged() { canvas.requestPaint() }
      function onLineColorChanged() { canvas.requestPaint() }
    }

    onPaint: {
      var ctx = getContext("2d")
      ctx.reset()
      var series = root.points
      if (!root.hasLine) return

      var pad = root.dotRadius
      var w = width - 2 * pad
      var h = height
      function px(pt) { return pad + pt.x * w }
      function py(pt) { return h * (1 - pt.y) }

      ctx.lineWidth = root.strokeWidth
      ctx.strokeStyle = root.lineColor
      ctx.lineCap = "round"
      ctx.lineJoin = "round"
      ctx.beginPath()
      var started = false
      for (let i = 0; i < series.length; i++) {
        const pt = series[i]
        if (pt.y === null || pt.y === undefined) { started = false; continue }
        if (started) ctx.lineTo(px(pt), py(pt))
        else { ctx.moveTo(px(pt), py(pt)); started = true }
      }
      ctx.stroke()

      for (let j = series.length - 1; j >= 0; j--) {
        const last = series[j]
        if (last.y === null || last.y === undefined) continue
        ctx.beginPath()
        ctx.arc(px(last), py(last), root.dotRadius, 0, Math.PI * 2)
        ctx.fillStyle = root.lineColor
        ctx.fill()
        break
      }
    }
  }
}
