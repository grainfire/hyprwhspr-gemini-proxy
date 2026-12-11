import QtQuick
import Quickshell
import Quickshell.Io
import qs.Commons
import qs.Ui

BarWidget {
  id: root
  moduleName: "grainfire.hyprwhspr"

  readonly property string runtimeDir: Quickshell.env("XDG_RUNTIME_DIR") || ""
  property bool serviceActive: true
  property string vizState: ""

  readonly property string state: {
    if (!serviceActive) return "stopped"
    if (vizState === "recording") return "recording"
    if (vizState === "processing") return "processing"
    if (vizState === "error") return "error"
    return "ready"
  }

  readonly property color fg: bar ? bar.foreground : Color.foreground
  readonly property color urgentColor: bar ? bar.urgent : Color.urgent
  readonly property color accentColor: Color.accent

  readonly property color triangleColor: {
    if (state === "recording") return urgentColor
    if (state === "error") return urgentColor
    if (state === "processing") return accentColor
    if (state === "stopped") return Qt.darker(fg, 1.8)
    return fg
  }

  readonly property string statusTooltip: {
    if (state === "recording") return "hyprwhspr: Recording (click to stop)"
    if (state === "processing") return "hyprwhspr: Transcribing..."
    if (state === "error") return "hyprwhspr: Error (right-click to restart)"
    if (state === "stopped") return "hyprwhspr: Stopped (right-click to start)"
    return "hyprwhspr: Ready (click to dictate · right-click to restart)"
  }

  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight

  function refreshService() {
    if (!serviceCheck.running) serviceCheck.running = true
  }

  function toggleDictation() {
    if (root.bar) root.bar.run("omarchy-dictation toggle")
  }

  function restartService() {
    if (root.bar) root.bar.run("systemctl --user restart hyprwhspr-gemini-proxy.service hyprwhspr.service")
    restartPoll.restart()
  }

  FileView {
    id: vizFile
    path: root.runtimeDir ? root.runtimeDir + "/hyprwhspr/visualizer_state" : ""
    watchChanges: path !== ""
    printErrors: false
    onLoaded: root.vizState = text().trim()
    onFileChanged: reload()
    onLoadFailed: root.vizState = ""
  }

  // Fallback poll while active so clearing/removal of visualizer_state is caught promptly
  Timer {
    interval: 400
    running: root.vizState !== "" || root.state === "recording" || root.state === "processing"
    repeat: true
    onTriggered: {
      if (vizFile.path !== "") vizFile.reload()
    }
  }

  Process {
    id: serviceCheck
    command: ["systemctl", "--user", "is-active", "--quiet", "hyprwhspr.service"]
    onExited: function(exitCode) {
      root.serviceActive = exitCode === 0
    }
  }

  Timer {
    interval: 5000
    running: true
    repeat: true
    triggeredOnStart: true
    onTriggered: root.refreshService()
  }

  Timer {
    id: restartPoll
    interval: 2000
    repeat: false
    onTriggered: root.refreshService()
  }

  BarIconButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    tooltipText: root.statusTooltip
    onPressed: function(b) {
      if (b === Qt.RightButton || b === Qt.MiddleButton) root.restartService()
      else root.toggleDictation()
    }

    iconComponent: Component {
      Item {
        id: iconRoot
        width: Style.bar.iconCanvas
        height: Style.bar.iconCanvas

        property color fillColor: root.triangleColor
        property bool pulsing: root.state === "recording" || root.state === "processing"

        onFillColorChanged: triCanvas.requestPaint()

        SequentialAnimation on opacity {
          running: iconRoot.pulsing && Style.duration(1) > 0
          loops: Animation.Infinite
          alwaysRunToEnd: false
          NumberAnimation {
            from: 1.0
            to: 0.4
            duration: Style.duration(280)
            easing.type: Easing.OutCubic
          }
          NumberAnimation {
            from: 0.4
            to: 1.0
            duration: Style.duration(280)
            easing.type: Easing.OutCubic
          }
          onRunningChanged: {
            if (!running) iconRoot.opacity = 1.0
          }
        }

        Canvas {
          id: triCanvas
          anchors.fill: parent
          antialiasing: true
          smooth: true

          onPaint: {
            var ctx = getContext("2d")
            ctx.reset()
            var w = width
            var h = height
            var padX = w * 0.14
            var padTop = h * 0.16
            var padBot = h * 0.16
            var r = Math.max(1.2, w * 0.08)

            // Equilateral-feeling clean upward triangle with subtly softened corners
            var ax = w / 2, ay = padTop
            var bx = w - padX, by = h - padBot
            var cx = padX, cy = h - padBot

            function lerpPt(x1, y1, x2, y2, dist) {
              var dx = x2 - x1, dy = y2 - y1
              var len = Math.sqrt(dx * dx + dy * dy) || 1
              var t = Math.min(0.45, dist / len)
              return [x1 + dx * t, y1 + dy * t]
            }

            var ab1 = lerpPt(ax, ay, bx, by, r)
            var ab2 = lerpPt(bx, by, ax, ay, r)
            var bc1 = lerpPt(bx, by, cx, cy, r)
            var bc2 = lerpPt(cx, cy, bx, by, r)
            var ca1 = lerpPt(cx, cy, ax, ay, r)
            var ca2 = lerpPt(ax, ay, cx, cy, r)

            ctx.beginPath()
            ctx.moveTo(ab1[0], ab1[1])
            ctx.lineTo(ab2[0], ab2[1])
            ctx.quadraticCurveTo(bx, by, bc1[0], bc1[1])
            ctx.lineTo(bc2[0], bc2[1])
            ctx.quadraticCurveTo(cx, cy, ca1[0], ca1[1])
            ctx.lineTo(ca2[0], ca2[1])
            ctx.quadraticCurveTo(ax, ay, ab1[0], ab1[1])
            ctx.closePath()

            ctx.fillStyle = iconRoot.fillColor.toString()
            ctx.fill()
          }
        }
      }
    }
  }
}
