
import Foundation
import SwiftUI

public struct ApiConfig {
    public static var baseURL: String = "http://localhost:8000"
    public static var email: String = "test@example.com"
    public static var password: String = "demo1234"
}
public final class TokenStore: ObservableObject {
    @AppStorage("authToken") public var token: String = ""
    public init() {}
    public var isAuthenticated: Bool { !token.isEmpty }
    public func logout() { token = "" }
}
public struct LoginResponse: Codable { public let access_token: String }
public struct DailyOverview: Codable {
    public struct Cards: Codable { public let sleep_hours: Double?; public let steps: Int?; public let hrv_ms_avg: Double?; public let spo2_avg: Double?; public let vo2max_mlkgmin: Double? }
    public struct Action: Codable { public let type: String; public let title: String; public let tip: String?; public let target: Int?; public let current: Int?; public let target_hours: Double?; public let lastNight_hours: Double? }
    public let date: String; public let cards: Cards; public let readiness: Int; public let todayActions: [Action]
}
public struct TwinScenario: Codable { public var weeks:Int=8; public var plus_walk_min_per_day:Int=30; public var weight_change_percent:Double=-5; public var meditation_days_per_week:Int=3; public var sleep_schedule_shift_min:Int=-30 }
public struct TwinResponse: Codable {
    public struct Projections: Codable {
        public struct Point: Codable { public let hrv_ms: Double; public let vo2max: Double; public let sleep_hours: Double; public let resting_hr: Double }
        public struct CI50: Codable { public let hrv_ms: [Double]; public let vo2max: [Double]; public let sleep_hours: [Double]; public let resting_hr: [Double] }
        public let point: Point; public let ci50: CI50
    }
    public let weeks: Int; public let projections: Projections; public let notes: [String]; public let disclaimer: String
}
enum ApiError: Error { case badURL, badResponse }
public final class ApiClient: ObservableObject {
    @Published public var lastError: String?
    private func request(path: String, method: String = "GET", token: String? = nil, body: Data? = nil) async throws -> (Data, HTTPURLResponse) {
        guard let url = URL(string: ApiConfig.baseURL + path) else { throw ApiError.badURL }
        var req = URLRequest(url: url); req.httpMethod = method
        if let token = token, !token.isEmpty { req.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization") }
        if let body = body { req.httpBody = body; req.setValue("application/json", forHTTPHeaderField: "Content-Type") }
        let (data, resp) = try await URLSession.shared.data(for: req)
        guard let http = resp as? HTTPURLResponse else { throw ApiError.badResponse }
        if !(200...299).contains(http.statusCode) { throw NSError(domain:"API", code:http.statusCode, userInfo:[NSLocalizedDescriptionKey:String(data:data,encoding:.utf8) ?? "HTTP \(http.statusCode)"]) }
        return (data, http)
    }
    public func login(email: String, password: String) async throws -> String {
        let payload = ["email": email, "password": password]; let data = try JSONSerialization.data(withJSONObject: payload)
        let (res, _) = try await request(path: "/v1/auth/login", method: "POST", body: data)
        let r = try JSONDecoder().decode(LoginResponse.self, from: res); return r.access_token
    }
    public func dailyOverview(token: String) async throws -> DailyOverview {
        let (res, _) = try await request(path: "/v2/daily/overview", token: token); return try JSONDecoder().decode(DailyOverview.self, from: res)
    }
    public func twinSimulate(token: String, scenario: TwinScenario) async throws -> TwinResponse {
        let data = try JSONEncoder().encode(scenario); let (res, _) = try await request(path: "/v2/twin/simulate", method: "POST", token: token, body: data)
        return try JSONDecoder().decode(TwinResponse.self, from: res)
    }
}
