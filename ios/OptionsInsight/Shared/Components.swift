import SwiftUI

struct Pill: View {
    let text: String
    var color: Color = Theme.fgSoft
    var body: some View {
        Text(text)
            .font(.system(size: 11, weight: .semibold))
            .foregroundStyle(color)
            .padding(.horizontal, 6)
            .padding(.vertical, 2.5)
            .background(color.opacity(0.14), in: RoundedRectangle(cornerRadius: 5))
            .overlay(RoundedRectangle(cornerRadius: 5).strokeBorder(color.opacity(0.28), lineWidth: 0.5))
            .lineLimit(1)
            .fixedSize()
    }
}

struct SourcePill: View {
    let source: DataSource
    var body: some View { Pill(text: source.ko, color: source.color) }
}

struct Card<Content: View>: View {
    var padding: CGFloat = 14
    @ViewBuilder let content: Content
    var body: some View {
        content
            .padding(padding)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(Theme.panel, in: RoundedRectangle(cornerRadius: 14))
            .overlay(RoundedRectangle(cornerRadius: 14).strokeBorder(Theme.line, lineWidth: 1))
    }
}

struct SectionTitle: View {
    let title: String
    var trailing: AnyView? = nil
    var body: some View {
        HStack {
            Text(title).font(.system(size: 15, weight: .semibold)).foregroundStyle(Theme.fg)
            Spacer()
            trailing
        }
    }
}

/// A professional term with an ⓘ button that explains it in plain Korean.
struct TermLabel: View {
    let term: String
    let explanation: String
    @State private var shown = false

    var body: some View {
        Button {
            shown = true
        } label: {
            HStack(spacing: 3) {
                Text(term)
                Image(systemName: "info.circle").font(.system(size: 9))
            }
            .font(.system(size: 11))
            .foregroundStyle(Theme.muted)
        }
        .buttonStyle(.plain)
        .accessibilityHint(explanation)
        .popover(isPresented: $shown) {
            VStack(alignment: .leading, spacing: 6) {
                Text(term).font(.headline)
                Text(explanation).font(.subheadline).foregroundStyle(Theme.fgSoft)
                    .fixedSize(horizontal: false, vertical: true)
            }
            .padding()
            .frame(width: 280)
            .presentationCompactAdaptation(.popover)
        }
    }
}

struct StatTile: View {
    let label: String
    var explanation: String? = nil
    let value: String
    var sub: String? = nil
    var color: Color = Theme.fg

    var body: some View {
        VStack(alignment: .leading, spacing: 3) {
            if let explanation {
                TermLabel(term: label, explanation: explanation)
            } else {
                Text(label).font(.system(size: 11)).foregroundStyle(Theme.muted)
            }
            Text(value).font(.num(16, .semibold)).foregroundStyle(color)
                .lineLimit(1).minimumScaleFactor(0.7)
            if let sub {
                Text(sub).font(.system(size: 10.5)).foregroundStyle(Theme.muted).lineLimit(1)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}

/// Semicircle gauge for 0...1 values such as probability of profit.
struct ProbabilityGauge: View {
    let value: Double
    let label: String

    private var color: Color { value >= 0.6 ? Theme.bull : value >= 0.4 ? Theme.warn : Theme.bear }

    var body: some View {
        VStack(spacing: 2) {
            ZStack(alignment: .bottom) {
                Arc(fraction: 1).stroke(Theme.lineStrong, style: StrokeStyle(lineWidth: 7, lineCap: .round))
                Arc(fraction: max(0.001, min(1, value))).stroke(color, style: StrokeStyle(lineWidth: 7, lineCap: .round))
                Text("\(Int((value * 100).rounded()))%").font(.num(17, .bold)).foregroundStyle(color)
            }
            .frame(width: 84, height: 46)
            Text(label).font(.system(size: 11)).foregroundStyle(Theme.muted)
        }
        .accessibilityElement(children: .ignore)
        .accessibilityLabel("\(label) \(Int(value * 100))퍼센트")
    }

    nonisolated private struct Arc: Shape {
        let fraction: Double
        func path(in rect: CGRect) -> Path {
            var p = Path()
            let r = min(rect.width / 2, rect.height) - 4
            let c = CGPoint(x: rect.midX, y: rect.maxY - 2)
            p.addArc(center: c, radius: r, startAngle: .degrees(180), endAngle: .degrees(180 + 180 * fraction), clockwise: false)
            return p
        }
    }
}

struct Meter: View {
    let value: Double   // 0...100
    var color: Color = Theme.accent
    var body: some View {
        GeometryReader { geo in
            ZStack(alignment: .leading) {
                Capsule().fill(Color.white.opacity(0.06))
                Capsule().fill(color).frame(width: max(3, geo.size.width * min(1, max(0, value / 100))))
            }
        }
        .frame(height: 5)
    }
}

struct ErrorBanner: View {
    let message: String
    var retry: (() -> Void)? = nil
    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            Label(message, systemImage: "exclamationmark.triangle")
                .font(.footnote)
                .foregroundStyle(Theme.bear)
            if let retry {
                Button("다시 시도", action: retry).font(.footnote.weight(.semibold))
            }
        }
        .padding(12)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Theme.bear.opacity(0.08), in: RoundedRectangle(cornerRadius: 12))
    }
}

struct LoadingCard: View {
    var height: CGFloat = 120
    var body: some View {
        RoundedRectangle(cornerRadius: 14).fill(Color.white.opacity(0.04))
            .frame(height: height)
            .overlay(ProgressView().tint(Theme.muted))
    }
}

struct Disclaimer: View {
    var body: some View {
        Text("교육·연구용 모의 분석입니다. 투자 권유가 아니며 실제 매매 판단과 책임은 본인에게 있습니다.")
            .font(.system(size: 11))
            .foregroundStyle(Theme.muted)
            .frame(maxWidth: .infinity, alignment: .leading)
    }
}
