import Foundation

struct RoomItem: Identifiable, Hashable {
    let id: String
    let name: String
    let note: String
    let defaultAgeGroupId: String
}

struct ServerHealthInfo {
    let ok: Bool
    let buildId: String
    let stateVersion: Int
}

enum StateClientError: LocalizedError {
    case invalidURL
    case badResponse(Int)
    case decodingFailed

    var errorDescription: String? {
        switch self {
        case .invalidURL:
            return "Please enter a valid https:// server URL."
        case .badResponse(let code):
            return "Server returned HTTP \(code)."
        case .decodingFailed:
            return "Unable to read room list from server."
        }
    }
}

final class StateClient {
    private let session: URLSession

    init() {
        let config = URLSessionConfiguration.default
        config.timeoutIntervalForRequest = 10
        config.requestCachePolicy = .reloadIgnoringLocalCacheData
        self.session = URLSession(configuration: config)
    }

    static func normalizeBaseURL(_ raw: String) -> URL? {
        var trimmed = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        if trimmed.isEmpty { return nil }
        if !trimmed.contains("://") {
            trimmed = "https://\(trimmed)"
        }
        while trimmed.hasSuffix("/") {
            trimmed.removeLast()
        }
        guard let url = URL(string: trimmed),
              let scheme = url.scheme?.lowercased(),
              scheme == "https" || scheme == "http",
              url.host != nil else {
            return nil
        }
        return url
    }

    func fetchHealth(baseURL: URL) async -> ServerHealthInfo? {
        let endpoint = baseURL.appendingPathComponent("api/health")
        guard let (data, response) = try? await session.data(from: endpoint),
              let http = response as? HTTPURLResponse,
              (200...299).contains(http.statusCode),
              let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else {
            return nil
        }
        return ServerHealthInfo(
            ok: json["ok"] as? Bool ?? false,
            buildId: json["buildId"] as? String ?? "unknown",
            stateVersion: json["stateVersion"] as? Int ?? 0
        )
    }

    func fetchRooms(baseURL: URL, orgSlug: String) async throws -> [RoomItem] {
        let trimmedOrg = orgSlug.trimmingCharacters(in: .whitespacesAndNewlines)
        let endpoint: URL
        if trimmedOrg.isEmpty {
            endpoint = baseURL.appendingPathComponent("api/state")
        } else {
            endpoint = baseURL
                .appendingPathComponent("api/t")
                .appendingPathComponent(trimmedOrg)
                .appendingPathComponent("state")
        }

        let (data, response) = try await session.data(from: endpoint)
        guard let http = response as? HTTPURLResponse else {
            throw StateClientError.decodingFailed
        }
        guard (200...299).contains(http.statusCode) else {
            throw StateClientError.badResponse(http.statusCode)
        }
        guard let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let roomsMap = json["roomsMap"] as? [String: [String: Any]] else {
            throw StateClientError.decodingFailed
        }

        let rooms = roomsMap.map { key, value in
            RoomItem(
                id: key,
                name: (value["name"] as? String)?.trimmingCharacters(in: .whitespacesAndNewlines) ?? "Room \(key)",
                note: (value["note"] as? String)?.trimmingCharacters(in: .whitespacesAndNewlines) ?? "",
                defaultAgeGroupId: (value["defaultAgeGroupId"] as? String) ?? ""
            )
        }

        return rooms.sorted { lhs, rhs in
            lhs.id.localizedStandardCompare(rhs.id) == .orderedAscending
        }
    }

    static var demoRooms: [RoomItem] {
        [
            RoomItem(id: "WC 101", name: "Worship Center 101", note: "Preschool & Early Childhood", defaultAgeGroupId: "preschool"),
            RoomItem(id: "204", name: "Room 204", note: "Elementary 1st–3rd Grade", defaultAgeGroupId: "elementary"),
            RoomItem(id: "310", name: "Student Commons 310", note: "Middle School Ministry", defaultAgeGroupId: "students"),
        ]
    }
}
