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

struct PairingResolution {
    let orgSlug: String
    let orgName: String
    let roomId: String
    let displayPath: String
}

enum StateClientError: LocalizedError {
    case invalidURL
    case badResponse(Int)
    case decodingFailed
    case serverMessage(String)

    var errorDescription: String? {
        switch self {
        case .invalidURL:
            return "Please enter a valid https:// server URL."
        case .badResponse(let code):
            return "Server returned HTTP \(code). Check the server URL, organization slug, or pairing code."
        case .decodingFailed:
            return "Unable to read the HallBeacon response."
        case .serverMessage(let message):
            return message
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
            throw Self.errorFrom(data: data, status: http.statusCode)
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

    func resolvePairingCode(baseURL: URL, code: String) async throws -> PairingResolution {
        let digits = code.filter(\.isNumber)
        guard digits.count == 6 else {
            throw StateClientError.serverMessage("Enter the 6-digit pairing code from your organization admin.")
        }
        let endpoint = baseURL.appendingPathComponent("api").appendingPathComponent("pair")
        var request = URLRequest(url: endpoint)
        request.httpMethod = "POST"
        request.timeoutInterval = 10
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.setValue("application/json", forHTTPHeaderField: "Accept")
        request.httpBody = try JSONSerialization.data(withJSONObject: ["code": digits])

        let (data, response) = try await session.data(for: request)
        guard let http = response as? HTTPURLResponse else {
            throw StateClientError.decodingFailed
        }
        guard (200...299).contains(http.statusCode) else {
            throw Self.errorFrom(data: data, status: http.statusCode)
        }
        guard let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let orgSlug = json["orgSlug"] as? String, !orgSlug.isEmpty,
              let roomId = json["roomId"] as? String, !roomId.isEmpty else {
            throw StateClientError.decodingFailed
        }
        let orgName = (json["orgName"] as? String)?.trimmingCharacters(in: .whitespacesAndNewlines) ?? orgSlug
        let displayPath = (json["displayUrl"] as? String) ?? "/d/\(orgSlug)/\(roomId)"
        return PairingResolution(orgSlug: orgSlug, orgName: orgName, roomId: roomId, displayPath: displayPath)
    }

    private static func errorFrom(data: Data, status: Int) -> StateClientError {
        if let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
           let message = json["error"] as? String {
            let trimmed = message.trimmingCharacters(in: .whitespacesAndNewlines)
            if !trimmed.isEmpty {
                return .serverMessage(trimmed)
            }
        }
        return .badResponse(status)
    }

    static var demoRooms: [RoomItem] {
        [
            RoomItem(id: "101", name: "Room 101", note: "Community room", defaultAgeGroupId: "adults"),
            RoomItem(id: "204", name: "Room 204", note: "Classroom", defaultAgeGroupId: "kids"),
            RoomItem(id: "310", name: "Room 310", note: "Meeting room", defaultAgeGroupId: "students"),
        ]
    }
}
