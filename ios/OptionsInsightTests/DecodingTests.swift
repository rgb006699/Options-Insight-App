import XCTest
@testable import OptionsInsight

/// Decodes real backend responses (recorded in mock mode) into the Swift models,
/// so any drift between API_SCHEMA.md and Models.swift fails here.
final class DecodingTests: XCTestCase {
    private func decode<T: Decodable>(_ type: T.Type, _ name: String) throws -> T {
        let url = try XCTUnwrap(Bundle(for: Self.self).url(forResource: name, withExtension: "json", subdirectory: "Fixtures")
                                ?? Bundle(for: Self.self).url(forResource: name, withExtension: "json"),
                                "missing fixture \(name).json")
        let d = JSONDecoder()
        d.keyDecodingStrategy = .convertFromSnakeCase
        return try d.decode(T.self, from: Data(contentsOf: url))
    }

    func testHealth() throws { XCTAssertFalse(try decode(HealthResponse.self, "health").watchlist.isEmpty) }
    func testWatchlist() throws { XCTAssertEqual(try decode(WatchlistResponse.self, "watchlist").items.map(\.ticker), APIClient.tickers) }
    func testOverview() throws { XCTAssertGreaterThan(try decode(OverviewResponse.self, "overview").quote.price, 0) }
    func testHistory() throws { XCTAssertFalse(try decode(HistoryResponse.self, "history").bars.isEmpty) }
    func testExpirations() throws { XCTAssertFalse(try decode(ExpirationsResponse.self, "expirations").expirations.isEmpty) }
    func testChain() throws {
        let c = try decode(ChainResponse.self, "chain")
        XCTAssertFalse(c.calls.isEmpty)
        XCTAssertFalse(c.puts.isEmpty)
    }
    func testGex() throws { XCTAssertFalse(try decode(GexResponse.self, "gex").strikes.isEmpty) }
    func testFlow() throws { _ = try decode(FlowResponse.self, "flow") }
    func testUnusual() throws { _ = try decode(UnusualFeedResponse.self, "unusual") }
    func testCallPut() throws {
        let r = try decode(CallPutResponse.self, "callput")
        XCTAssertEqual(r.tickers.count, APIClient.tickers.count)
        XCTAssertTrue(r.popularCalls.allSatisfy { $0.type == .call })
        XCTAssertTrue(r.popularPuts.allSatisfy { $0.type == .put })
    }
    func testSignals() throws {
        let r = try decode(SignalsResponse.self, "signals")
        XCTAssertEqual(r.tickers.count, APIClient.tickers.count)
        for t in r.tickers { XCTAssertEqual((t.callPct ?? 0) + (t.putPct ?? 0), 100) }
        XCTAssertFalse(r.record.byLean.isEmpty)
    }
    func testStrategies() throws {
        let s = try decode(StrategiesResponse.self, "strategies")
        XCTAssertFalse(s.strategies.isEmpty)
        XCTAssertEqual(s.strategies.first?.curve.isEmpty, false)
    }
    func testSimulate() throws {
        let s = try decode(SimulateResponse.self, "simulate")
        XCTAssertEqual(s.heatmap.pnl.count, s.heatmap.prices.count)
    }
    func testPositions() throws {
        let p = try decode(PositionsResponse.self, "positions")
        XCTAssertTrue(p.items.contains { $0.status == .open })
        XCTAssertTrue(p.items.contains { $0.status == .closed })
    }
    func testNews() throws { _ = try decode(NewsResponse.self, "news") }

    func testUnknownEnumFallsBack() throws {
        let json = #"{"type":"call","side":"sideways","strike":100,"expiration":"2026-12-18","quantity":1}"#
        let d = JSONDecoder()
        d.keyDecodingStrategy = .convertFromSnakeCase
        let leg = try d.decode(Leg.self, from: Data(json.utf8))
        XCTAssertEqual(leg.side, .long)
        XCTAssertNil(leg.premium)
    }

    func testSimulateRequestEncodesSnakeCase() throws {
        let e = JSONEncoder()
        e.keyEncodingStrategy = .convertToSnakeCase
        let body = SimulateRequest(ticker: "SPY", legs: [], ivShift: -0.1)
        let obj = try XCTUnwrap(JSONSerialization.jsonObject(with: e.encode(body)) as? [String: Any])
        XCTAssertEqual(obj["iv_shift"] as? Double, -0.1)
    }

    func testCurveInterpolation() {
        let c = [CurvePoint(price: 100, pnlExpiry: -100, pnlToday: -50), CurvePoint(price: 110, pnlExpiry: 100, pnlToday: 50)]
        let mid = c.pnl(at: 105)
        XCTAssertEqual(mid?.expiry ?? .nan, 0, accuracy: 1e-9)
        XCTAssertEqual(c.pnl(at: 90)?.today, -50)
    }
}
