import SwiftUI

/// A thumb-friendly ruler: drag left/right and every `stepWidth` points moves the value one step.
/// `onStep` returns false at the edge so the ruler stops and no haptic fires.
struct StepScrubber: View {
    let title: String
    let value: String
    var tint: Color = Theme.accent
    var stepWidth: CGFloat = 22
    let onStep: (Int) -> Bool

    @State private var dragged: CGFloat = 0      // live translation, for ruler motion
    @State private var applied = 0               // steps already applied during this drag
    @State private var ticks = 0                 // haptic trigger
    @State private var bumped = 0                // edge haptic trigger

    var body: some View {
        VStack(spacing: 4) {
            HStack {
                Text(title).font(.system(size: 11)).foregroundStyle(Theme.muted)
                Spacer()
                Text(value).font(.num(15, .bold)).foregroundStyle(tint)
                    .contentTransition(.numericText())
            }
            HStack(spacing: 6) {
                stepButton("chevron.left", -1)
                ruler
                stepButton("chevron.right", 1)
            }
        }
        .sensoryFeedback(.selection, trigger: ticks)
        .sensoryFeedback(.impact(weight: .light), trigger: bumped)
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(title)
        .accessibilityValue(value)
        .accessibilityAdjustableAction { dir in
            switch dir {
            case .increment: step(1)
            case .decrement: step(-1)
            @unknown default: break
            }
        }
    }

    private var ruler: some View {
        GeometryReader { geo in
            Canvas { ctx, size in
                let offset = dragged.truncatingRemainder(dividingBy: stepWidth)
                let mid = size.width / 2
                var x = mid + offset - (mid / stepWidth).rounded(.up) * stepWidth
                while x <= size.width + stepWidth {
                    let major = Int(((x - mid - offset) / stepWidth).rounded()) % 5 == 0
                    var p = Path()
                    p.move(to: CGPoint(x: x, y: size.height * (major ? 0.2 : 0.38)))
                    p.addLine(to: CGPoint(x: x, y: size.height * (major ? 0.8 : 0.62)))
                    // fade towards the edges
                    let fade = 1 - min(1, abs(x - mid) / mid) * 0.85
                    ctx.stroke(p, with: .color(Theme.fgSoft.opacity(0.55 * fade)), lineWidth: major ? 1.5 : 1)
                    x += stepWidth
                }
                var center = Path()
                center.move(to: CGPoint(x: mid, y: 2))
                center.addLine(to: CGPoint(x: mid, y: size.height - 2))
                ctx.stroke(center, with: .color(tint), lineWidth: 2.5)
            }
            .frame(width: geo.size.width, height: geo.size.height)
            .contentShape(Rectangle())
            .gesture(
                DragGesture(minimumDistance: 2)
                    .onChanged { g in
                        // dragging right moves the ruler right, i.e. to a lower value (like a dial)
                        let target = -Int((g.translation.width / stepWidth).rounded(.towardZero))
                        while applied != target {
                            let dir = target > applied ? 1 : -1
                            if onStep(dir) {
                                applied += dir
                                ticks += 1
                            } else {
                                bumped += 1
                                break
                            }
                        }
                        // the ruler follows the finger, and freezes when the value hits an edge
                        if applied == target { dragged = g.translation.width }
                    }
                    .onEnded { _ in
                        applied = 0
                        withAnimation(.snappy) { dragged = 0 }
                    }
            )
        }
        .frame(height: 34)
        .background(Theme.panel2, in: RoundedRectangle(cornerRadius: 9))
        .clipShape(RoundedRectangle(cornerRadius: 9))
    }

    private func stepButton(_ icon: String, _ dir: Int) -> some View {
        Button { step(dir) } label: {
            Image(systemName: icon).font(.system(size: 13, weight: .semibold))
                .frame(width: 34, height: 34)
                .background(Theme.panel2, in: RoundedRectangle(cornerRadius: 9))
        }
        .buttonStyle(.plain)
        .foregroundStyle(Theme.fgSoft)
    }

    private func step(_ dir: Int) {
        if onStep(dir) { ticks += 1 } else { bumped += 1 }
    }
}

/// Expirations as a segmented strip you can slide a finger across.
struct ExpirationStrip: View {
    let expirations: [ExpirationInfo]
    let selected: String?
    let onSelect: (String) -> Void

    @State private var ticks = 0

    var body: some View {
        GeometryReader { geo in
            let w = geo.size.width / CGFloat(max(1, expirations.count))
            HStack(spacing: 0) {
                ForEach(expirations) { e in
                    let on = e.date == selected
                    VStack(spacing: 1) {
                        Text(Fmt.shortDate(e.date)).font(.num(12.5, .semibold))
                        Text("\(e.dte)일").font(.system(size: 10))
                    }
                    .foregroundStyle(on ? Theme.bg : Theme.fgSoft)
                    .frame(width: w, height: geo.size.height)
                    .background(on ? Theme.accent : Color.clear, in: RoundedRectangle(cornerRadius: 8))
                    .accessibilityElement(children: .combine)
                    .accessibilityAddTraits(on ? [.isButton, .isSelected] : .isButton)
                    .accessibilityAction { onSelect(e.date) }
                }
            }
            .contentShape(Rectangle())
            .gesture(
                DragGesture(minimumDistance: 0)
                    .onChanged { g in
                        let i = Int(g.location.x / w)
                        guard expirations.indices.contains(i), expirations[i].date != selected else { return }
                        ticks += 1
                        onSelect(expirations[i].date)
                    }
            )
            .animation(.snappy(duration: 0.2), value: selected)
        }
        .frame(height: 40)
        .padding(3)
        .background(Theme.panel2, in: RoundedRectangle(cornerRadius: 10))
        .sensoryFeedback(.selection, trigger: ticks)
    }
}
