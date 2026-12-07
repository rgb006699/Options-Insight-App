import SwiftUI

@Observable
final class PositionsViewModel {
    var resp: PositionsResponse?
    var error: String?

    var open: [Position] { resp?.items.filter { $0.status == .open } ?? [] }
    var closed: [Position] { resp?.items.filter { $0.status == .closed } ?? [] }

    func load() async {
        do {
            resp = try await APIClient.shared.positions()
            error = nil
        } catch is CancellationError {
        } catch {
            self.error = error.localizedDescription
        }
    }

    func close(_ p: Position) async {
        await act { _ = try await APIClient.shared.closePosition(p.id) }
    }

    func delete(_ p: Position) async {
        await act { try await APIClient.shared.deletePosition(p.id) }
    }

    private func act(_ work: () async throws -> Void) async {
        do {
            try await work()
            await load()
        } catch {
            self.error = error.localizedDescription
        }
    }
}

struct PositionsView: View {
    @State private var vm = PositionsViewModel()
    @State private var confirmClose: Position?
    @State private var confirmDelete: Position?

    var body: some View {
        NavigationStack {
            List {
                if let t = vm.resp?.totals {
                    Section {
                        HStack {
                            StatTile(label: "보유 중", value: "\(t.openCount)개")
                            StatTile(label: "평가 손익", value: Fmt.money(t.unrealizedPnl, sign: true), color: signColor(t.unrealizedPnl))
                            StatTile(label: "하루 시간가치", explanation: "세타 합계. 다른 조건이 같을 때 하루가 지나면 포트폴리오 가치가 이만큼 변합니다.",
                                     value: Fmt.money(t.dailyTheta, sign: true), color: signColor(t.dailyTheta))
                        }
                        .listRowBackground(Theme.panel)
                    }
                }
                if let error = vm.error {
                    ErrorBanner(message: error) { Task { await vm.load() } }.listRowBackground(Color.clear)
                }
                if vm.resp != nil && vm.open.isEmpty && vm.closed.isEmpty {
                    ContentUnavailableView("모의 포지션이 없습니다", systemImage: "briefcase",
                                           description: Text("시뮬레이터에서 전략을 만든 뒤 ‘모의 포지션 저장’을 누르세요."))
                        .listRowBackground(Color.clear)
                }
                if !vm.open.isEmpty {
                    Section("보유 중") {
                        ForEach(vm.open) { p in
                            PositionRow(p: p)
                                .listRowBackground(Theme.panel)
                                .swipeActions(edge: .trailing) {
                                    Button("삭제", role: .destructive) { confirmDelete = p }.tint(Theme.bear)
                                    Button("청산") { confirmClose = p }.tint(Theme.accent)
                                }
                        }
                    }
                }
                if !vm.closed.isEmpty {
                    Section("청산 완료") {
                        ForEach(vm.closed) { p in
                            PositionRow(p: p)
                                .listRowBackground(Theme.panel)
                                .swipeActions(edge: .trailing) {
                                    Button("삭제", role: .destructive) { confirmDelete = p }.tint(Theme.bear)
                                }
                        }
                    }
                }
                Disclaimer().listRowBackground(Color.clear)
            }
            .listStyle(.insetGrouped)
            .scrollContentBackground(.hidden)
            .background(Theme.bg)
            .navigationTitle("내 모의 포지션")
            .refreshable { await vm.load() }
            .task {
                while !Task.isCancelled {
                    await vm.load()
                    try? await Task.sleep(for: .seconds(60))
                }
            }
            .confirmationDialog("이 포지션을 현재 가격으로 청산할까요?", isPresented: binding($confirmClose), titleVisibility: .visible,
                                presenting: confirmClose) { p in
                Button("\(p.strategyName) 청산") { Task { await vm.close(p) } }
            } message: { p in
                Text("현재 평가 손익 \(Fmt.money(p.unrealizedPnl, sign: true))이 확정됩니다.")
            }
            .confirmationDialog("이 포지션을 삭제할까요?", isPresented: binding($confirmDelete), titleVisibility: .visible,
                                presenting: confirmDelete) { p in
                Button("\(p.strategyName) 삭제", role: .destructive) { Task { await vm.delete(p) } }
            } message: { _ in
                Text("기록이 완전히 지워지며 되돌릴 수 없습니다.")
            }
        }
    }

    private func binding(_ s: Binding<Position?>) -> Binding<Bool> {
        Binding(get: { s.wrappedValue != nil }, set: { if !$0 { s.wrappedValue = nil } })
    }
}

struct PositionRow: View {
    let p: Position

    var body: some View {
        VStack(alignment: .leading, spacing: 7) {
            HStack(alignment: .firstTextBaseline) {
                Text(p.ticker).font(.system(size: 15, weight: .bold))
                Text(p.strategyName).font(.system(size: 13)).foregroundStyle(Theme.fgSoft).lineLimit(1)
                Spacer()
                Text(Fmt.money(p.unrealizedPnl, sign: true)).font(.num(16, .bold)).foregroundStyle(signColor(p.unrealizedPnl))
            }
            Text(p.legs.summary).font(.num(11.5)).foregroundStyle(Theme.muted)
            HStack(spacing: 6) {
                Pill(text: Fmt.pct(p.pnlPct, digits: 1), color: signColor(p.pnlPct))
                if p.expired { Pill(text: "만기 지남", color: Theme.warn) }
                Text("진입 \(Fmt.price(p.entrySpot)) → \(Fmt.price(p.currentSpot))").font(.num(11)).foregroundStyle(Theme.fgSoft)
                Spacer()
                Text(String(format: "%.0f일", p.daysHeld)).font(.system(size: 11)).foregroundStyle(Theme.muted)
            }
            if let g = p.greeks, p.status == .open {
                Text("Δ \(Fmt.money(g.delta, sign: true))/$1 · Θ \(Fmt.money(g.theta, sign: true))/일 · V \(Fmt.money(g.vega))")
                    .font(.num(11)).foregroundStyle(Theme.muted)
            }
            if let note = p.note, !note.isEmpty {
                Text(note).font(.system(size: 11.5)).foregroundStyle(Theme.fgSoft)
            }
        }
        .padding(.vertical, 4)
    }
}
