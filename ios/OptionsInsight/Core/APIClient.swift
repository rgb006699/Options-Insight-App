import Foundation

struct APIError: LocalizedError, Sendable {
    let status: Int
    let message: String
    var errorDescription: String? { message }
}

/// Thin async client for the backend REST API (see /shared/API_SCHEMA.md).
final class APIClient {
    static let shared = APIClient()
    /// Same list and order as WATCHLIST in backend/app/config.py.
    nonisolated static let tickers = ["SPY", "NVDA", "AAPL", "AMZN", "SPCX", "MSFT", "AMD", "META", "ORCL", "NFLX",
                          "QQQ", "IWM", "MU", "TSLA"]

    static let defaultBase = "http://localhost:8000/api/v1"
    static let baseKey = "apiBaseURL"
    /// Access code for a hosted backend (sent as X-Access-Code); empty for a local backend.
    static let codeKey = "apiAccessCode"

    /// The Simulator reaches the Mac at localhost; a physical iPhone needs the Mac's LAN address
    /// (set in the app's settings sheet).
    var baseURL: String {
        let saved = UserDefaults.standard.string(forKey: Self.baseKey)?.trimmingCharacters(in: .whitespaces)
        return (saved?.isEmpty == false ? saved! : Self.defaultBase).trimmingCharacters(in: CharacterSet(charactersIn: "/"))
    }

    private let session: URLSession
    private let decoder: JSONDecoder = {
        let d = JSONDecoder()
        d.keyDecodingStrategy = .convertFromSnakeCase
        return d
    }()
    private let encoder: JSONEncoder = {
        let e = JSONEncoder()
        e.keyEncodingStrategy = .convertToSnakeCase
        return e
    }()

    init(session: URLSession = .shared) {
        self.session = session
    }

    // MARK: Endpoints

    func health() async throws -> HealthResponse { try await get("/health") }
    func watchlist() async throws -> WatchlistResponse { try await get("/watchlist") }
    func overview(_ t: String) async throws -> OverviewResponse { try await get("/tickers/\(t)/overview") }
    func history(_ t: String, days: Int = 130) async throws -> HistoryResponse { try await get("/tickers/\(t)/history?days=\(days)") }
    func expirations(_ t: String) async throws -> ExpirationsResponse { try await get("/tickers/\(t)/expirations") }
    func chain(_ t: String, expiration: String) async throws -> ChainResponse { try await get("/tickers/\(t)/chain?expiration=\(expiration)") }
    func gex(_ t: String) async throws -> GexResponse { try await get("/tickers/\(t)/gex") }
    func flow(_ t: String) async throws -> FlowResponse { try await get("/tickers/\(t)/flow") }
    func unusual(limit: Int = 40) async throws -> UnusualFeedResponse { try await get("/flow/unusual?limit=\(limit)") }
    func callPut(top: Int = 10) async throws -> CallPutResponse { try await get("/flow/call-put?top=\(top)") }
    func signals() async throws -> SignalsResponse { try await get("/signals") }
    func strategies(_ t: String, expiration: String? = nil) async throws -> StrategiesResponse {
        try await get("/tickers/\(t)/strategies" + (expiration.map { "?expiration=\($0)" } ?? ""))
    }
    func simulate(_ body: SimulateRequest) async throws -> SimulateResponse { try await send("POST", "/simulate", body: body) }
    func positions() async throws -> PositionsResponse { try await get("/positions") }
    func createPosition(_ body: PositionCreate) async throws -> Position { try await send("POST", "/positions", body: body) }
    func closePosition(_ id: Int) async throws -> Position { try await send("POST", "/positions/\(id)/close", body: Optional<String>.none) }
    func deletePosition(_ id: Int) async throws {
        let _: EmptyResponse = try await send("DELETE", "/positions/\(id)", body: Optional<String>.none)
    }
    func news(ticker: String? = nil, category: NewsCategory? = nil, hours: Int = 48, limit: Int = 60) async throws -> NewsResponse {
        var q = ["hours=\(hours)", "limit=\(limit)"]
        if let ticker { q.append("ticker=\(ticker)") }
        if let category { q.append("category=\(category.rawValue)") }
        return try await get("/news?" + q.joined(separator: "&"))
    }
    func refreshNews() async throws {
        let _: EmptyResponse = try await send("POST", "/news/refresh", body: Optional<String>.none)
    }

    // MARK: Transport

    /// Placeholder for endpoints whose body we ignore (204, or a small status object).
    struct EmptyResponse: Decodable { init() {} }
    private struct ErrorBody: Decodable { let detail: String? }

    private func get<T: Decodable>(_ path: String) async throws -> T {
        try await send("GET", path, body: Optional<String>.none)
    }

    private func send<T: Decodable, B: Encodable>(_ method: String, _ path: String, body: B?) async throws -> T {
        guard let url = URL(string: baseURL + path) else {
            throw APIError(status: 0, message: "서버 주소가 올바르지 않습니다: \(baseURL)")
        }
        var req = URLRequest(url: url, timeoutInterval: 90)
        req.httpMethod = method
        if let code = UserDefaults.standard.string(forKey: Self.codeKey)?.trimmingCharacters(in: .whitespaces),
           !code.isEmpty {
            req.setValue(code, forHTTPHeaderField: "X-Access-Code")
        }
        if let body {
            req.setValue("application/json", forHTTPHeaderField: "Content-Type")
            req.httpBody = try encoder.encode(body)
        }
        let data: Data
        let response: URLResponse
        do {
            (data, response) = try await session.data(for: req)
        } catch is CancellationError {
            throw CancellationError()
        } catch let e as URLError where e.code == .cancelled {
            throw CancellationError()
        } catch {
            throw APIError(status: 0, message: "서버(\(baseURL))에 연결할 수 없습니다. 백엔드가 실행 중인지, 설정의 서버 주소가 맞는지 확인하세요.")
        }
        let status = (response as? HTTPURLResponse)?.statusCode ?? 0
        if status == 401 {
            throw APIError(status: 401, message: "접근 코드가 없거나 틀렸습니다. 설정(⚙︎)에서 접근 코드를 입력하세요.")
        }
        guard (200..<300).contains(status) else {
            let detail = (try? decoder.decode(ErrorBody.self, from: data))?.detail
            throw APIError(status: status, message: detail ?? "요청 실패 (\(status))")
        }
        if let empty = EmptyResponse() as? T { return empty }
        do {
            return try decoder.decode(T.self, from: data)
        } catch {
            throw APIError(status: status, message: "응답 형식이 API_SCHEMA.md와 다릅니다: \(error)")
        }
    }
}
