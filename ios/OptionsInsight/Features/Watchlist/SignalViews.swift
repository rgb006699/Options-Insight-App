import SwiftUI

private let signalTip = "주가 추세, MACD, RSI, 옵션 거래량과 거래대금, 이상 거래, 감마, 뉴스가 콜과 풋 중 어느 쪽으로 기울었는지 합친 값입니다. 50%면 균형이고, 수익이 날 확률이 아닙니다."

private struct SplitTrack: View {
    let callPct: Int
    var height: CGFloat = 10
    var body: some View {
        GeometryReader { g in
            HStack(spacing: 2) {
                Rectangle().fill(Theme.bull).frame(width: max(0, g.size.width - 2) * CGFloat(callPct) / 100)
                Rectangle().fill(Theme.bear)
            }
        }
        .frame(height: height)
        .clipShape(Capsule())
        .accessibilityHidden(true)
    }
}

/// Small call/put bar for a watchlist row.
struct MiniSplit: View {
    let split: CallPutSplit
    var body: some View {
        if let c = split.callPct, let p = split.putPct {
            HStack(spacing: 8) {
                Text("콜 \(c)%").foregroundStyle(Theme.bull)
                SplitTrack(callPct: c, height: 6)
                Text("풋 \(p)%").foregroundStyle(Theme.bear)
            }
            .font(.num(11, .semibold))
        }
    }
}

private struct SplitBlock: View {
    let split: CallPutSplit
    var body: some View {
        if let c = split.callPct, let p = split.putPct {
            VStack(spacing: 6) {
                HStack(alignment: .firstTextBaseline) {
                    Text("콜 ").font(.system(size: 13)) + Text("\(c)%").font(.num(26, .semibold))
                    Spacer()
                    Text("풋 ").font(.system(size: 13)).foregroundStyle(Theme.bear)
                        + Text("\(p)%").font(.num(26, .semibold)).foregroundStyle(Theme.bear)
                }
                .foregroundStyle(Theme.bull)
                SplitTrack(callPct: c)
            }
            .accessibilityElement(children: .combine)
        } else {
            Text("계산할 데이터가 부족합니다.").font(.system(size: 13)).foregroundStyle(Theme.muted)
        }
    }
}

/// Main screen: the average reading over the watchlist.
struct SignalSummaryCard: View {
    let data: SignalsResponse
    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack {
                TermLabel(term: "콜·풋 신호 종합 · \(data.tickers.count)종목 평균", explanation: signalTip)
                Spacer()
                Pill(text: data.overall.verdict.sideKo, color: data.overall.verdict.color)
            }
            SplitBlock(split: data.overall)
            Text("신호가 기운 정도이며, 수익이 날 확률이 아닙니다.")
                .font(.system(size: 12)).foregroundStyle(Theme.fgSoft)
        }
        .padding(.vertical, 4)
    }
}

/// Ticker screen: the same reading with every signal behind it and what followed similar charts in the past.
struct TickerSignalCard: View {
    let signal: TickerSignal
    let record: SignalRecord

    private var past: String? {
        guard let lean = signal.chartLean, let g = record.byLean[lean.rawValue], let base = record.baseUpPct else { return nil }
        let end = abs(g.upPct - base) < 3 ? "거의 같았습니다." : "차이가 있었습니다."
        return "과거 이런 차트 뒤 \(record.horizon)거래일 후 주가가 오른 비율은 \(String(format: "%.1f", g.upPct))%로, 평소 \(String(format: "%.1f", base))%와 \(end)"
    }

    var body: some View {
        Card {
            VStack(alignment: .leading, spacing: 10) {
                HStack {
                    TermLabel(term: "콜·풋 신호 종합", explanation: signalTip)
                    Spacer()
                    Pill(text: signal.verdict.sideKo, color: signal.verdict.color)
                }
                SplitBlock(split: signal.split)
                ForEach(signal.signals) { s in
                    HStack(alignment: .top) {
                        VStack(alignment: .leading, spacing: 1) {
                            Text(s.label).font(.system(size: 13, weight: .medium)).foregroundStyle(Theme.fg)
                            Text(s.detail).font(.system(size: 12)).foregroundStyle(Theme.muted)
                        }
                        Spacer()
                        Pill(text: s.lean.sideKo, color: s.lean.color)
                    }
                    .accessibilityElement(children: .combine)
                }
                Text("수익이 날 확률이 아닙니다. " + (past ?? ""))
                    .font(.system(size: 12)).foregroundStyle(Theme.fgSoft)
                    .fixedSize(horizontal: false, vertical: true)
                if signal.earningsWarning, let d = signal.earningsDays {
                    Text("실적 발표 D-\(d): 신호와 상관없이 크게 움직일 수 있습니다.")
                        .font(.system(size: 12)).foregroundStyle(Theme.warn)
                }
            }
        }
    }
}
