import SwiftUI

@main
struct OptionsInsightApp: App {
    @State private var app = AppState()

    var body: some Scene {
        WindowGroup {
            RootView()
                .environment(app)
                .preferredColorScheme(.dark)
                .tint(Theme.accent)
        }
    }
}

enum AppTab: Hashable { case watchlist, news, simulator, positions }

/// Cross-tab state: which tab is shown and what the simulator should load.
@Observable
final class AppState {
    var tab: AppTab = .watchlist
    var simulatorTicker = "SPY"
    /// Incremented each time a strategy is sent to the simulator so it reloads even for the same ticker.
    var preset: SimulatorPreset?

    func openInSimulator(ticker: String, name: String, legs: [Leg]) {
        simulatorTicker = ticker
        preset = SimulatorPreset(ticker: ticker, name: name, legs: legs)
        tab = .simulator
    }
}

struct SimulatorPreset: Equatable {
    let id = UUID()
    let ticker: String
    let name: String
    let legs: [Leg]
}

struct RootView: View {
    @Environment(AppState.self) private var app

    var body: some View {
        @Bindable var app = app
        TabView(selection: $app.tab) {
            Tab("관심종목", systemImage: "list.bullet.rectangle", value: AppTab.watchlist) {
                WatchlistView()
            }
            Tab("AI 뉴스", systemImage: "newspaper", value: AppTab.news) {
                NewsView()
            }
            Tab("시뮬레이터", systemImage: "chart.xyaxis.line", value: AppTab.simulator) {
                SimulatorView()
            }
            Tab("모의 포지션", systemImage: "briefcase", value: AppTab.positions) {
                PositionsView()
            }
        }
    }
}

/// Server address settings (needed on a physical iPhone, where "localhost" is the phone itself).
struct SettingsSheet: View {
    @Environment(\.dismiss) private var dismiss
    @AppStorage(APIClient.baseKey) private var base = APIClient.defaultBase
    @AppStorage(APIClient.codeKey) private var code = ""
    @State private var status: String?
    @State private var checking = false

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    TextField("http://192.168.0.10:8000/api/v1", text: $base)
                        .keyboardType(.URL)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                        .font(.system(.body, design: .monospaced))
                    Button(checking ? "확인 중…" : "연결 확인") { Task { await check() } }
                        .disabled(checking)
                    if let status {
                        Text(status).font(.footnote).foregroundStyle(status.hasPrefix("✓") ? Theme.bull : Theme.bear)
                    }
                } header: {
                    Text("백엔드 서버 주소")
                } footer: {
                    Text("시뮬레이터에서는 기본값(localhost)을 그대로 쓰면 됩니다. 실제 iPhone에서는 Mac의 Wi-Fi IP 주소를 입력하고, 백엔드를 `--host 0.0.0.0`으로 실행하세요. 무료 호스팅(Render) 주소는 https://…onrender.com/api/v1 형식입니다.")
                }
                Section {
                    SecureField("비워두면 로컬 서버용", text: $code)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                } header: {
                    Text("접근 코드")
                } footer: {
                    Text("호스팅한 서버에 설정한 ACCESS_CODE 값입니다. 로컬 서버에는 필요 없습니다.")
                }
                Section {
                    Button("기본값으로 되돌리기") { base = APIClient.defaultBase }
                }
            }
            .navigationTitle("설정")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar { ToolbarItem(placement: .confirmationAction) { Button("완료") { dismiss() } } }
        }
    }

    private func check() async {
        checking = true
        defer { checking = false }
        do {
            let h = try await APIClient.shared.health()
            _ = try await APIClient.shared.expirations("SPY") // health is open; this one checks the access code
            status = "✓ 연결됨 · 데이터 모드 \(h.dataMode) · \(h.marketOpen ? "정규장" : "장 마감")"
        } catch {
            status = error.localizedDescription
        }
    }
}

struct SettingsButton: View {
    @State private var shown = false
    var body: some View {
        Button { shown = true } label: { Image(systemName: "gearshape") }
            .accessibilityLabel("설정")
            .sheet(isPresented: $shown) { SettingsSheet() }
    }
}
