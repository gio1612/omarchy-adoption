import QtQuick
import qs.Commons

// Daily WPM on a fixed zero floor, the window's average as a dashed guide,
// and the bursts of each day as bars under the same day slots. `chart` is
// StatsFormat.sparkline(): {points: [{x, y: 0..1|null}], bursts: [{x, h}],
// ceiling, first}. A null y is a day with no typing and breaks the line.
Item {
  id: root

  required property Tokens tokens
  property var chart: null
  property var average: null

  readonly property var points: chart ? chart.points : []
  readonly property bool hasLine: !!points && points.length >= 2
  readonly property int axisRoom: Style.space(26)
  readonly property int plotTop: Style.space(8)
  readonly property int plotHeight: Style.space(110)
  readonly property int burstsTop: plotTop + plotHeight + Style.space(8)
  readonly property int burstsHeight: Style.space(20)
  readonly property real plotWidth: width - axisRoom
  readonly property bool hasAverage: hasLine && average !== null && average !== undefined
                                     && chart.ceiling > 0
  readonly property real averageY: hasAverage
    ? plotTop + plotHeight * (1 - Math.min(1, average / chart.ceiling)) : 0

  implicitHeight: Style.space(160)

  onChartChanged: canvas.requestPaint()
  onAverageChanged: canvas.requestPaint()

  Canvas {
    id: canvas
    anchors.fill: parent

    onWidthChanged: requestPaint()
    onHeightChanged: requestPaint()

    onPaint: {
      var ctx = getContext("2d")
      ctx.reset()
      if (!root.hasLine) return
      var t = root.tokens
      var pw = root.plotWidth
      var top = root.plotTop
      var ph = root.plotHeight
      var slot = pw / root.points.length
      function px(pt) { return pt.x * pw }
      function py(pt) { return top + ph * (1 - pt.y) }
      function rgba(c, a) { return Qt.rgba(c.r, c.g, c.b, a) }

      ctx.fillStyle = rgba(t.foreground, 0.25)
      ctx.fillRect(0, top + ph, pw, 1)
      ctx.fillStyle = rgba(t.foreground, 0.08)
      ctx.fillRect(0, top, pw, 1)

      if (root.hasAverage) {
        ctx.fillStyle = rgba(t.foreground, 0.5)
        for (var d = 0; d < pw; d += 6) ctx.fillRect(d, Math.round(root.averageY), Math.min(3, pw - d), 1)
      }

      // Runs of typed days: a gradient under each, then the line.
      var runs = [], run = []
      for (var i = 0; i < root.points.length; i++) {
        var p = root.points[i]
        if (p.y === null || p.y === undefined) {
          if (run.length) runs.push(run)
          run = []
        } else {
          run.push(p)
        }
      }
      if (run.length) runs.push(run)

      var gradient = ctx.createLinearGradient(0, top, 0, top + ph)
      gradient.addColorStop(0, rgba(t.signal, 0.28))
      gradient.addColorStop(1, rgba(t.signal, 0))
      for (var r = 0; r < runs.length; r++) {
        var line = runs[r]
        ctx.beginPath()
        ctx.moveTo(px(line[0]), top + ph)
        for (var a = 0; a < line.length; a++) ctx.lineTo(px(line[a]), py(line[a]))
        ctx.lineTo(px(line[line.length - 1]), top + ph)
        ctx.closePath()
        ctx.fillStyle = gradient
        ctx.fill()

        ctx.beginPath()
        ctx.lineWidth = Style.space(2)
        ctx.strokeStyle = t.signal
        ctx.lineJoin = "round"
        ctx.lineCap = "round"
        ctx.moveTo(px(line[0]), py(line[0]))
        for (var b = 1; b < line.length; b++) ctx.lineTo(px(line[b]), py(line[b]))
        ctx.stroke()

        for (var c = 0; c < line.length; c++) {
          ctx.beginPath()
          ctx.arc(px(line[c]), py(line[c]), Style.spaceReal(2.2), 0, Math.PI * 2)
          ctx.fillStyle = t.card
          ctx.fill()
          ctx.lineWidth = Style.spaceReal(1.5)
          ctx.stroke()
        }
      }
      var lastRun = runs[runs.length - 1]
      var last = lastRun[lastRun.length - 1]
      ctx.beginPath()
      ctx.arc(px(last), py(last), Style.space(4), 0, Math.PI * 2)
      ctx.fillStyle = t.signal
      ctx.fill()

      var bursts = root.chart.bursts
      for (var s = 0; s < bursts.length; s++) {
        var h = bursts[s].h > 0 ? Math.max(2, root.burstsHeight * bursts[s].h) : 1
        ctx.fillStyle = rgba(t.neutral, bursts[s].h > 0 ? 0.75 : 0.3)
        ctx.fillRect(bursts[s].x * pw - slot / 2 + 3, root.burstsTop + root.burstsHeight - h,
                     Math.max(1, slot - 6), h)
      }
    }
  }

  PanelText {
    visible: root.hasLine
    anchors.right: parent.right
    y: root.plotTop - Math.round(implicitHeight / 2)
    tokens: root.tokens
    text: root.chart ? String(root.chart.ceiling) : ""
    color: root.tokens.secondary
  }

  PanelText {
    visible: root.hasLine
    anchors.right: parent.right
    y: root.plotTop + root.plotHeight - Math.round(implicitHeight / 2)
    tokens: root.tokens
    text: "0"
    color: root.tokens.secondary
  }

  PanelText {
    visible: root.hasAverage
    anchors.right: parent.right
    y: Math.round(root.averageY - implicitHeight / 2)
    tokens: root.tokens
    text: root.hasAverage ? String(Math.round(root.average)) : ""
  }

  Item {
    visible: root.hasLine
    width: root.plotWidth
    anchors.bottom: parent.bottom
    height: firstDay.implicitHeight

    PanelText {
      id: firstDay
      tokens: root.tokens
      text: root.chart ? root.chart.first : ""
      color: root.tokens.secondary
    }

    PanelText {
      anchors.horizontalCenter: parent.horizontalCenter
      tokens: root.tokens
      text: "bars = bursts per day"
      color: root.tokens.secondary
    }

    PanelText {
      anchors.right: parent.right
      tokens: root.tokens
      text: "today"
      color: root.tokens.secondary
    }
  }

  PanelText {
    visible: !root.hasLine
    anchors.centerIn: parent
    tokens: root.tokens
    text: "Needs two days of typing"
    color: root.tokens.secondary
  }
}
