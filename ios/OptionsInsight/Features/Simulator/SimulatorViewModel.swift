import Foundation

@Observable
final class SimulatorViewModel {
    var ticker = ""
    var strategyName = "나만의 전략"
    var expirations: [ExpirationInfo] = []
    var chains: [String: ChainResponse] = [:]
    var legs: [Leg] = []
    /// Scenario IV change in vol points (-50...+50); sent as decimals.
    var ivShiftPts: Double = 0
    var result: SimulateResponse?
    var error: String?
    var loading = false
    var simulating = false

    /// Everything that changes the server-side P&L. `.task(id:)` on this debounces /simulate.
    struct SimKey: Hashable { let ticker: String; let legs: [Leg]; let ivShift: Double }
    var simKey: SimKey { SimKey(ticker: ticker, legs: legs, ivShift: ivShiftPts) }

    var spot: Double? { result?.liveSpot ?? chains.values.first?.spot }
    var hasOptionLeg: Bool { legs.contains { $0.type != .stock } }

    // MARK: Loading

    func load(ticker: String, preset: SimulatorPreset?) async {
        loading = true
        defer { loading = false }
        self.ticker = ticker
        result = nil
        error = nil
        ivShiftPts = 0
        chains = [:]
        do {
            expirations = try await APIClient.shared.expirations(ticker).expirations
            if let preset, preset.ticker == ticker {
                strategyName = preset.name
                legs = preset.legs
            } else {
                strategyName = "\(ticker) 콜 매수"
                guard let exp = defaultExpiration else { legs = []; return }
                let chain = try await ensureChain(exp)
                legs = [Leg(type: .call, side: .long, strike: nearest(chain.spot, in: strikes(for: exp)),
                            expiration: exp, quantity: 1, premium: nil, iv: nil)]
            }
            for exp in Set(legs.compactMap(\.expiration)) { _ = try? await ensureChain(exp) }
        } catch is CancellationError {
        } catch {
            self.error = error.localizedDescription
        }
    }

    /// The expiration closest to 30 days, the usual sweet spot for these strategies.
    private var defaultExpiration: String? {
        expirations.min { abs($0.dte - 30) < abs($1.dte - 30) }?.date
    }

    @discardableResult
    func ensureChain(_ exp: String) async throws -> ChainResponse {
        if let c = chains[exp] { return c }
        let c = try await APIClient.shared.chain(ticker, expiration: exp)
        chains[exp] = c
        return c
    }

    func simulate() async {
        guard hasOptionLeg else { result = nil; return }
        simulating = true
        defer { simulating = false }
        do {
            result = try await APIClient.shared.simulate(
                SimulateRequest(ticker: ticker, legs: legs, ivShift: ivShiftPts / 100))
            error = nil
        } catch is CancellationError {
        } catch {
            self.error = error.localizedDescription
        }
    }

    // MARK: Strikes

    /// Listed strikes for an expiration, within ±30% of spot.
    func strikes(for exp: String?) -> [Double] {
        guard let exp, let c = chains[exp] else { return [] }
        let all = Set(c.calls.map(\.strike) + c.puts.map(\.strike))
        return all.filter { abs($0 / c.spot - 1) <= 0.3 }.sorted()
    }

    private func nearest(_ v: Double, in list: [Double]) -> Double? {
        list.min { abs($0 - v) < abs($1 - v) }
    }

    /// Moves one leg's strike by `steps` listed strikes. Returns false at the edge (no haptic then).
    @discardableResult
    func stepStrike(leg i: Int, by steps: Int) -> Bool {
        guard legs.indices.contains(i), legs[i].type != .stock, let k = legs[i].strike else { return false }
        let list = strikes(for: legs[i].expiration)
        guard let idx = list.firstIndex(of: k) ?? list.firstIndex(of: nearest(k, in: list) ?? k) else { return false }
        let next = idx + steps
        guard list.indices.contains(next) else { return false }
        setStrike(leg: i, list[next])
        return true
    }

    /// Shifts every option leg together, keeping the strategy's shape (spread widths stay the same).
    @discardableResult
    func stepAllStrikes(by steps: Int) -> Bool {
        let optionIdx = legs.indices.filter { legs[$0].type != .stock }
        // Only move if every leg can move, otherwise the shape would distort at the edge.
        let targets: [(Int, Double)] = optionIdx.compactMap { i in
            let list = strikes(for: legs[i].expiration)
            guard let k = legs[i].strike, let idx = list.firstIndex(of: nearest(k, in: list) ?? k),
                  list.indices.contains(idx + steps) else { return nil }
            return (i, list[idx + steps])
        }
        guard !optionIdx.isEmpty, targets.count == optionIdx.count else { return false }
        for (i, k) in targets { setStrike(leg: i, k) }
        return true
    }

    func setStrike(leg i: Int, _ k: Double) {
        legs[i].strike = k
        legs[i].premium = nil   // let the server price the new contract from the chain
        legs[i].iv = nil
    }

    // MARK: Expirations

    /// The expiration shared by the option legs, or nil when they differ (calendar spreads).
    var commonExpiration: String? {
        let exps = Set(legs.filter { $0.type != .stock }.compactMap(\.expiration))
        return exps.count == 1 ? exps.first : nil
    }

    func setExpiration(_ exp: String, leg: Int? = nil) async {
        let targets = leg.map { [$0] } ?? legs.indices.filter { legs[$0].type != .stock }
        guard (try? await ensureChain(exp)) != nil else { return }
        let list = strikes(for: exp)
        for i in targets where legs.indices.contains(i) {
            legs[i].expiration = exp
            if let k = legs[i].strike { legs[i].strike = nearest(k, in: list) ?? k }
            legs[i].premium = nil
            legs[i].iv = nil
        }
    }

    // MARK: Legs

    func addLeg(_ type: LegType, _ side: Side) {
        if type == .stock {
            legs.append(Leg(type: .stock, side: side, strike: nil, expiration: nil, quantity: 100, premium: nil, iv: nil))
            return
        }
        let exp = commonExpiration ?? legs.first(where: { $0.type != .stock })?.expiration ?? defaultExpiration
        let k = spot.flatMap { nearest($0, in: strikes(for: exp)) }
        legs.append(Leg(type: type, side: side, strike: k, expiration: exp, quantity: 1, premium: nil, iv: nil))
    }

    func removeLeg(_ i: Int) {
        guard legs.indices.contains(i) else { return }
        legs.remove(at: i)
    }

    func toggleSide(_ i: Int) {
        legs[i].side = legs[i].side == .long ? .short : .long
        legs[i].premium = nil
    }

    func toggleType(_ i: Int) {
        guard legs[i].type != .stock else { return }
        legs[i].type = legs[i].type == .call ? .put : .call
        legs[i].premium = nil
        legs[i].iv = nil
    }

    func setQuantity(_ i: Int, _ q: Int) {
        legs[i].quantity = max(1, q)
    }

    // MARK: Save

    func save(name: String, note: String?) async -> Bool {
        let filled = result?.legs ?? legs
        do {
            _ = try await APIClient.shared.createPosition(
                PositionCreate(ticker: ticker, strategyName: name, legs: filled, note: note))
            return true
        } catch {
            self.error = error.localizedDescription
            return false
        }
    }
}

nonisolated extension Array where Element == CurvePoint {
    /// Linear interpolation of the curve at a price (the curve is sorted by price).
    func pnl(at price: Double) -> (today: Double, expiry: Double)? {
        guard let first, let last else { return nil }
        if price <= first.price { return (first.pnlToday, first.pnlExpiry) }
        if price >= last.price { return (last.pnlToday, last.pnlExpiry) }
        guard let hi = firstIndex(where: { $0.price >= price }), hi > 0 else { return nil }
        let a = self[hi - 1], b = self[hi]
        let t = (price - a.price) / Swift.max(1e-9, b.price - a.price)
        return (a.pnlToday + (b.pnlToday - a.pnlToday) * t, a.pnlExpiry + (b.pnlExpiry - a.pnlExpiry) * t)
    }
}
