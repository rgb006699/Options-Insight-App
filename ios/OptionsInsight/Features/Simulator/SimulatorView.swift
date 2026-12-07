import Charts
import SwiftUI

struct SimulatorView: View {
    @Environment(AppState.self) private var app
    @State private var vm = SimulatorViewModel()
    @State private var scenarioPrice: Double?
    @State private var saving = false
    @State private var saveName = ""
    @State private var saveNote = ""
    @State private var savedToast = false
    @State private var showHeatmap = false

    private let tickers = ["SPY", "NVDA", "AAPL", "AMZN", "SPCX", "MSFT", "AMD", "META", "ORCL", "NFLX"]
    private var loadKey: String { "\(app.simulatorTicker)|\(app.preset?.id.uuidString ?? "")" }

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(spacing: 12) {
                    if let error = vm.error {
                        ErrorBanner(message: error) { vm.error = nil; Task { await vm.simulate() } }
                    }
                    if vm.loading && vm.legs.isEmpty {
                        LoadingCard(height: 300)
                    } else {
                        payoffCard
                        controlsCard
                        legsCard
                        if let r = vm.result { metricsCard(r) }
                        if let r = vm.result { heatmapCard(r) }
                    }
                    Disclaimer()
                }
                .padding(.horizontal, 14)
                .padding(.bottom, 24)
            }
            .scrollDismissesKeyboard(.immediately)
            .background(Theme.bg)
            .navigationTitle("옵션 전략 시뮬레이터")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .topBarLeading) {
                    Menu {
                        ForEach(tickers, id: \.self) { t in
                            Button(t) { app.preset = nil; app.simulatorTicker = t }
                        }
                    } label: {
                        HStack(spacing: 3) {
                            Text(app.simulatorTicker).font(.system(size: 16, weight: .bold))
                            Image(systemName: "chevron.down").font(.system(size: 10, weight: .bold))
                        }
                    }
                    .accessibilityLabel("종목 선택, 현재 \(app.simulatorTicker)")
                }
                ToolbarItem(placement: .topBarTrailing) {
                    Button {
                        saveName = vm.strategyName
                        saveNote = ""
                        saving = true
                    } label: { Label("모의 포지션 저장", systemImage: "tray.and.arrow.down") }
                        .disabled(vm.result == nil)
                }
            }
            .task(id: loadKey) {
                scenarioPrice = nil
                await vm.load(ticker: app.simulatorTicker, preset: app.preset)
            }
            .task(id: vm.simKey) {
                // debounce: drags fire many changes; only the last one in 150 ms hits the server
                do { try await Task.sleep(for: .milliseconds(150)) } catch { return }
                await vm.simulate()
            }
            .alert("모의 포지션 저장", isPresented: $saving) {
                TextField("전략 이름", text: $saveName)
                TextField("메모 (선택)", text: $saveNote)
                Button("저장") {
                    Task {
                        if await vm.save(name: saveName.isEmpty ? vm.strategyName : saveName,
                                         note: saveNote.isEmpty ? nil : saveNote) {
                            savedToast = true
                        }
                    }
                }
                Button("취소", role: .cancel) {}
            } message: {
                Text("현재 체결 가능 가격으로 \(vm.ticker) 전략을 기록합니다. 실제 주문은 나가지 않습니다.")
            }
            .sensoryFeedback(.success, trigger: savedToast) { _, new in new }
            .overlay(alignment: .top) {
                if savedToast {
                    Label("저장됨 · ‘내 모의 포지션’ 탭에서 확인", systemImage: "checkmark.circle.fill")
                        .font(.system(size: 13, weight: .semibold))
                        .padding(.horizontal, 14).padding(.vertical, 9)
                        .background(Theme.bull.opacity(0.2), in: Capsule())
                        .foregroundStyle(Theme.bull)
                        .padding(.top, 6)
                        .transition(.move(edge: .top).combined(with: .opacity))
                        .task {
                            try? await Task.sleep(for: .seconds(2.2))
                            withAnimation { savedToast = false }
                        }
                }
            }
            .animation(.snappy, value: savedToast)
        }
    }

    // MARK: Payoff chart (drag to scrub the scenario price)

    private var payoffCard: some View {
        Card(padding: 12) {
            VStack(alignment: .leading, spacing: 8) {
                HStack(alignment: .firstTextBaseline) {
                    VStack(alignment: .leading, spacing: 2) {
                        Text(vm.strategyName).font(.system(size: 15, weight: .semibold)).lineLimit(1)
                        Text(vm.legs.summary).font(.num(11.5)).foregroundStyle(Theme.muted).lineLimit(1)
                    }
                    Spacer()
                    if vm.simulating { ProgressView().controlSize(.small) }
                }
                if let r = vm.result {
                    readout(r)
                    PayoffChart(result: r, scenarioPrice: $scenarioPrice)
                        .frame(height: 230)
                    HStack(spacing: 12) {
                        legend(Theme.fg, "만기 시")
                        legend(Theme.accent, "오늘")
                        legend(Theme.warn, "손익분기")
                        Spacer()
                        Text("차트를 끌어 가격 시나리오 확인").font(.system(size: 10)).foregroundStyle(Theme.muted)
                    }
                } else if !vm.hasOptionLeg && !vm.loading {
                    Text("옵션 다리를 하나 이상 추가하세요.").font(.system(size: 13)).foregroundStyle(Theme.muted)
                        .frame(maxWidth: .infinity, minHeight: 200)
                } else {
                    ProgressView().frame(maxWidth: .infinity, minHeight: 260)
                }
            }
        }
    }

    private func readout(_ r: SimulateResponse) -> some View {
        let price = scenarioPrice ?? r.spot
        let pnl = r.curve.pnl(at: price)
        let move = (price / r.liveSpot - 1) * 100
        return HStack(alignment: .bottom) {
            VStack(alignment: .leading, spacing: 1) {
                Text(scenarioPrice == nil ? "현재가" : "시나리오 가격").font(.system(size: 10.5)).foregroundStyle(Theme.muted)
                Text(Fmt.price(price)).font(.num(19, .bold))
                    .contentTransition(.numericText(value: price))
                Text(Fmt.pct(move, digits: 1)).font(.num(11)).foregroundStyle(signColor(move))
            }
            Spacer()
            VStack(alignment: .trailing, spacing: 1) {
                Text("오늘 기준").font(.system(size: 10.5)).foregroundStyle(Theme.muted)
                Text(Fmt.money(pnl?.today, sign: true)).font(.num(19, .bold)).foregroundStyle(signColor(pnl?.today))
                    .contentTransition(.numericText(value: pnl?.today ?? 0))
            }
            VStack(alignment: .trailing, spacing: 1) {
                Text("만기 시").font(.system(size: 10.5)).foregroundStyle(Theme.muted)
                Text(Fmt.money(pnl?.expiry, sign: true)).font(.num(19, .bold)).foregroundStyle(signColor(pnl?.expiry))
                    .contentTransition(.numericText(value: pnl?.expiry ?? 0))
            }
            .padding(.leading, 10)
        }
        .animation(.snappy(duration: 0.15), value: price)
    }

    private func legend(_ c: Color, _ t: String) -> some View {
        HStack(spacing: 4) {
            RoundedRectangle(cornerRadius: 1).fill(c).frame(width: 12, height: 2.5)
            Text(t).font(.system(size: 10.5)).foregroundStyle(Theme.fgSoft)
        }
    }

    // MARK: Strategy-wide controls

    private var controlsCard: some View {
        Card(padding: 12) {
            VStack(alignment: .leading, spacing: 12) {
                VStack(alignment: .leading, spacing: 6) {
                    HStack {
                        Text("만기").font(.system(size: 11)).foregroundStyle(Theme.muted)
                        Spacer()
                        if vm.commonExpiration == nil && vm.hasOptionLeg {
                            Text("다리별 만기가 달라 아래에서 개별 조정").font(.system(size: 10)).foregroundStyle(Theme.warn)
                        }
                    }
                    ExpirationStrip(expirations: vm.expirations, selected: vm.commonExpiration) { exp in
                        Task { await vm.setExpiration(exp) }
                    }
                }
                if vm.legs.filter({ $0.type != .stock }).count > 1 {
                    StepScrubber(title: "전략 전체 행사가 이동 (모양 유지)",
                                 value: strikeRange) { dir in
                        vm.stepAllStrikes(by: dir)
                    }
                }
                VStack(alignment: .leading, spacing: 4) {
                    HStack {
                        TermLabel(term: "IV 시나리오",
                                  explanation: "내재변동성이 변하면 옵션 가격이 어떻게 바뀌는지 봅니다. 실적 발표 직후에는 보통 IV가 크게 떨어집니다(IV crush).")
                        Spacer()
                        Text(vm.ivShiftPts == 0 ? "변화 없음" : String(format: "%+.0f%%p", vm.ivShiftPts))
                            .font(.num(13, .semibold))
                            .foregroundStyle(vm.ivShiftPts == 0 ? Theme.fgSoft : vm.ivShiftPts > 0 ? Theme.warn : Theme.sky)
                    }
                    Slider(value: $vm.ivShiftPts, in: -50...50, step: 5)
                        .sensoryFeedback(.selection, trigger: vm.ivShiftPts)
                }
            }
        }
    }

    private var strikeRange: String {
        let ks = vm.legs.compactMap(\.strike)
        guard let lo = ks.min(), let hi = ks.max() else { return "—" }
        return lo == hi ? Fmt.strike(lo) : "\(Fmt.strike(lo)) – \(Fmt.strike(hi))"
    }

    // MARK: Legs

    private var legsCard: some View {
        Card(padding: 12) {
            VStack(alignment: .leading, spacing: 12) {
                HStack {
                    Text("구성 (다리)").font(.system(size: 15, weight: .semibold))
                    Spacer()
                    Menu {
                        Button("콜 매수") { vm.addLeg(.call, .long) }
                        Button("콜 매도") { vm.addLeg(.call, .short) }
                        Button("풋 매수") { vm.addLeg(.put, .long) }
                        Button("풋 매도") { vm.addLeg(.put, .short) }
                        Button("주식 100주 매수") { vm.addLeg(.stock, .long) }
                    } label: {
                        Label("추가", systemImage: "plus.circle.fill").font(.system(size: 13, weight: .semibold))
                    }
                    .disabled(vm.legs.count >= 8)
                }
                ForEach(Array(vm.legs.enumerated()), id: \.offset) { i, leg in
                    LegEditor(vm: vm, index: i, leg: leg)
                    if i < vm.legs.count - 1 { Divider().overlay(Theme.line) }
                }
            }
        }
    }

    // MARK: Metrics

    private func metricsCard(_ r: SimulateResponse) -> some View {
        Card(padding: 12) {
            VStack(alignment: .leading, spacing: 12) {
                HStack(alignment: .center, spacing: 14) {
                    ProbabilityGauge(value: r.probabilityOfProfit, label: "수익 확률")
                    Grid(alignment: .leading, horizontalSpacing: 10, verticalSpacing: 10) {
                        GridRow {
                            StatTile(label: "최대 이익", value: r.unlimitedProfit ? "무제한" : Fmt.money(r.maxProfit), color: Theme.bull)
                            StatTile(label: "최대 손실", value: r.unlimitedLoss ? "무제한" : Fmt.money(r.maxLoss), color: Theme.bear)
                        }
                        GridRow {
                            StatTile(label: r.costType == .credit ? "받는 돈" : "내는 돈", value: Fmt.money(abs(r.netCost)))
                            StatTile(label: "기대값", explanation: "모든 가격 시나리오를 확률로 가중 평균한 만기 손익입니다. 0보다 크면 통계적으로 유리한 구조입니다.",
                                     value: Fmt.money(r.expectedValue, sign: true), color: signColor(r.expectedValue))
                        }
                    }
                }
                if !r.breakevens.isEmpty {
                    Text("손익분기: " + r.breakevens.map { Fmt.price($0) }.joined(separator: " · ")
                         + " · 남은 기간 \(Int(r.daysToExpiry.rounded()))일")
                        .font(.num(11.5)).foregroundStyle(Theme.warn)
                }
                VStack(alignment: .leading, spacing: 6) {
                    Text("그릭스 쉽게 읽기").font(.system(size: 13, weight: .semibold))
                    ForEach([("Δ", r.greeksExplained.delta), ("Γ", r.greeksExplained.gamma),
                             ("Θ", r.greeksExplained.theta), ("V", r.greeksExplained.vega)], id: \.0) { sym, text in
                        HStack(alignment: .top, spacing: 8) {
                            Text(sym).font(.num(12, .bold)).foregroundStyle(Theme.accent).frame(width: 14)
                            Text(text).font(.system(size: 12)).foregroundStyle(Theme.fgSoft)
                                .fixedSize(horizontal: false, vertical: true)
                        }
                    }
                }
            }
        }
    }

    // MARK: Heatmap (price × date)

    private func heatmapCard(_ r: SimulateResponse) -> some View {
        Card(padding: 12) {
            VStack(alignment: .leading, spacing: 8) {
                Button {
                    withAnimation(.snappy) { showHeatmap.toggle() }
                } label: {
                    HStack {
                        Text("날짜별 손익표").font(.system(size: 15, weight: .semibold)).foregroundStyle(Theme.fg)
                        Spacer()
                        Image(systemName: showHeatmap ? "chevron.up" : "chevron.down").foregroundStyle(Theme.muted)
                    }
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                if showHeatmap { HeatmapGrid(heatmap: r.heatmap, spot: r.liveSpot) }
            }
        }
    }
}

// MARK: - Payoff chart

private struct PayoffChart: View {
    let result: SimulateResponse
    @Binding var scenarioPrice: Double?
    @State private var lastTick: Int = 0

    private var yDomain: ClosedRange<Double> {
        let vals = result.curve.flatMap { [$0.pnlExpiry, $0.pnlToday] }
        let lo = min(vals.min() ?? 0, 0), hi = max(vals.max() ?? 0, 0)
        let pad = max(1, (hi - lo) * 0.08)
        return (lo - pad)...(hi + pad)
    }

    var body: some View {
        let curve = result.curve
        Chart {
            ForEach(curve, id: \.price) { p in
                AreaMark(x: .value("가격", p.price), yStart: .value("0", 0), yEnd: .value("만기", max(0, p.pnlExpiry)),
                         series: .value("영역", "이익"))
                    .foregroundStyle(Theme.bull.opacity(0.16))
                AreaMark(x: .value("가격", p.price), yStart: .value("0", 0), yEnd: .value("만기", min(0, p.pnlExpiry)),
                         series: .value("영역", "손실"))
                    .foregroundStyle(Theme.bear.opacity(0.16))
            }
            ForEach(curve, id: \.price) { p in
                LineMark(x: .value("가격", p.price), y: .value("손익", p.pnlExpiry), series: .value("s", "만기"))
                    .foregroundStyle(Theme.fg)
                    .lineStyle(StrokeStyle(lineWidth: 1.8))
                LineMark(x: .value("가격", p.price), y: .value("손익", p.pnlToday), series: .value("s", "오늘"))
                    .foregroundStyle(Theme.accent)
                    .lineStyle(StrokeStyle(lineWidth: 1.6, dash: [5, 3]))
            }
            RuleMark(y: .value("0", 0)).foregroundStyle(Theme.lineStrong)
            ForEach(result.breakevens, id: \.self) { b in
                RuleMark(x: .value("손익분기", b))
                    .foregroundStyle(Theme.warn.opacity(0.55))
                    .lineStyle(StrokeStyle(lineWidth: 1, dash: [3, 3]))
            }
            RuleMark(x: .value("현재가", result.liveSpot))
                .foregroundStyle(Theme.muted.opacity(0.7))
                .annotation(position: .top, spacing: 2) {
                    Text("현재").font(.system(size: 9)).foregroundStyle(Theme.muted)
                }
            if let s = scenarioPrice, let pnl = curve.pnl(at: s) {
                RuleMark(x: .value("시나리오", s)).foregroundStyle(Theme.fg.opacity(0.8)).lineStyle(StrokeStyle(lineWidth: 1))
                PointMark(x: .value("시나리오", s), y: .value("오늘", pnl.today))
                    .foregroundStyle(Theme.accent).symbolSize(50)
                PointMark(x: .value("시나리오", s), y: .value("만기", pnl.expiry))
                    .foregroundStyle(Theme.fg).symbolSize(50)
            }
        }
        .chartXScale(domain: (curve.first?.price ?? 0)...(curve.last?.price ?? 1))
        .chartYScale(domain: yDomain)
        .chartYAxis {
            AxisMarks(position: .trailing) { v in
                AxisGridLine().foregroundStyle(Theme.line)
                AxisValueLabel { if let d = v.as(Double.self) { Text(Fmt.money(d)).font(.system(size: 9)) } }
            }
        }
        .chartXAxis {
            AxisMarks { v in
                AxisValueLabel { if let d = v.as(Double.self) { Text("$\(Int(d))").font(.system(size: 9)) } }
            }
        }
        .chartOverlay { proxy in
            GeometryReader { geo in
                Rectangle().fill(.clear).contentShape(Rectangle())
                    .gesture(
                        DragGesture(minimumDistance: 0)
                            .onChanged { g in
                                guard let plot = proxy.plotFrame else { return }
                                let x = g.location.x - geo[plot].origin.x
                                if let price: Double = proxy.value(atX: x) {
                                    let lo = curve.first?.price ?? price, hi = curve.last?.price ?? price
                                    let p = min(hi, max(lo, price))
                                    scenarioPrice = p
                                    // a light tick every 1% of spot travelled
                                    let tick = Int((p / result.liveSpot * 100).rounded())
                                    if tick != lastTick { lastTick = tick }
                                }
                            }
                            .onEnded { _ in }
                    )
                    .onTapGesture(count: 2) { scenarioPrice = nil }
            }
        }
        .sensoryFeedback(.selection, trigger: lastTick)
        .accessibilityLabel("손익 차트")
        .accessibilityValue(accessibilitySummary)
    }

    private var accessibilitySummary: String {
        let be = result.breakevens.map { Fmt.price($0) }.joined(separator: ", ")
        return "최대 이익 \(result.unlimitedProfit ? "무제한" : Fmt.money(result.maxProfit)), 최대 손실 \(result.unlimitedLoss ? "무제한" : Fmt.money(result.maxLoss)), 손익분기 \(be)"
    }
}

// MARK: - Leg editor

private struct LegEditor: View {
    let vm: SimulatorViewModel
    let index: Int
    let leg: Leg

    private var color: Color { leg.side == .long ? Theme.bull : Theme.bear }

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack(spacing: 6) {
                Button(leg.side == .long ? "매수" : "매도") { vm.toggleSide(index) }
                    .font(.system(size: 12, weight: .bold))
                    .padding(.horizontal, 10).padding(.vertical, 5)
                    .background(color.opacity(0.16), in: Capsule())
                    .foregroundStyle(color)
                    .buttonStyle(.plain)
                    .accessibilityHint("눌러서 매수/매도 전환")
                if leg.type == .stock {
                    Text("주식").font(.system(size: 13, weight: .semibold))
                } else {
                    Button(leg.type == .call ? "콜" : "풋") { vm.toggleType(index) }
                        .font(.system(size: 12, weight: .bold))
                        .padding(.horizontal, 10).padding(.vertical, 5)
                        .background(Theme.panel2, in: Capsule())
                        .foregroundStyle(Theme.fg)
                        .buttonStyle(.plain)
                        .accessibilityHint("눌러서 콜/풋 전환")
                }
                Stepper(value: Binding(get: { leg.quantity }, set: { vm.setQuantity(index, $0) }),
                        in: 1...(leg.type == .stock ? 1000 : 50), step: leg.type == .stock ? 100 : 1) {
                    Text("× \(leg.quantity)\(leg.type == .stock ? "주" : "계약")").font(.num(12.5, .semibold))
                }
                .fixedSize()
                Spacer()
                if let p = vm.result?.legs[safe: index]?.premium, leg.type != .stock {
                    Text(Fmt.price(p)).font(.num(12)).foregroundStyle(Theme.muted)
                }
                Button(role: .destructive) { vm.removeLeg(index) } label: {
                    Image(systemName: "trash").font(.system(size: 13))
                }
                .buttonStyle(.plain)
                .foregroundStyle(Theme.muted)
                .accessibilityLabel("이 다리 삭제")
            }
            if leg.type != .stock {
                StepScrubber(title: "행사가", value: leg.strike.map(Fmt.strike) ?? "—", tint: color) { dir in
                    vm.stepStrike(leg: index, by: dir)
                }
                if vm.commonExpiration == nil {
                    ExpirationStrip(expirations: vm.expirations, selected: leg.expiration) { exp in
                        Task { await vm.setExpiration(exp, leg: index) }
                    }
                }
            }
        }
    }
}

// MARK: - Heatmap grid

private struct HeatmapGrid: View {
    let heatmap: Heatmap
    let spot: Double

    private var maxAbs: Double { max(1, heatmap.pnl.flatMap { $0 }.map(abs).max() ?? 1) }

    var body: some View {
        let rows = Array(heatmap.prices.enumerated()).filter { $0.offset % 2 == 0 }   // 11 rows fit a phone
        Grid(horizontalSpacing: 2, verticalSpacing: 2) {
            GridRow {
                Text("가격").font(.system(size: 9)).foregroundStyle(Theme.muted)
                ForEach(heatmap.dates, id: \.self) { d in
                    Text(Fmt.shortDate(d)).font(.num(9)).foregroundStyle(Theme.muted)
                }
            }
            ForEach(rows, id: \.offset) { i, price in
                GridRow {
                    Text("$\(Int(price.rounded()))")
                        .font(.num(9.5, abs(price - spot) / spot < 0.01 ? .bold : .regular))
                        .foregroundStyle(abs(price - spot) / spot < 0.01 ? Theme.fg : Theme.fgSoft)
                        .gridColumnAlignment(.trailing)
                    ForEach(Array(heatmap.pnl[i].enumerated()), id: \.offset) { _, v in
                        Text(short(v))
                            .font(.num(8.5, .semibold))
                            .foregroundStyle(Theme.fg.opacity(0.9))
                            .frame(maxWidth: .infinity, minHeight: 20)
                            .background((v >= 0 ? Theme.bull : Theme.bear).opacity(0.12 + 0.6 * min(1, abs(v) / maxAbs)),
                                        in: RoundedRectangle(cornerRadius: 3))
                    }
                }
            }
        }
    }

    private func short(_ v: Double) -> String {
        let a = abs(v)
        let s = a >= 1000 ? String(format: "%.1fK", a / 1000) : "\(Int(a.rounded()))"
        return v < -0.5 ? "-" + s : s
    }
}

extension Array {
    subscript(safe i: Int) -> Element? { indices.contains(i) ? self[i] : nil }
}
