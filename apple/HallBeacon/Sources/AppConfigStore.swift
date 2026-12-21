import Combine
import Foundation
import UIKit

@MainActor
final class AppConfigStore: ObservableObject {
    private enum Keys {
        static let serverURL = "hb_serverURL"
        static let orgSlug = "hb_orgSlug"
        static let roomId = "hb_roomId"
        static let isLocked = "hb_isLocked"
        static let isDemoMode = "hb_isDemoMode"
        static let managedConfig = "com.apple.configuration.managed"
    }

    @Published var serverURLInput: String
    @Published var orgSlugInput: String
    @Published var selectedRoomId: String
    @Published private(set) var isLocked: Bool
    @Published private(set) var isDemoMode: Bool

    @Published private(set) var managedServerURL: String?
    @Published private(set) var managedOrgSlug: String?
    @Published private(set) var managedRoomId: String?
    @Published private(set) var managedLocked: Bool?
    @Published private(set) var allowLocalUnlock: Bool = true
    @Published private(set) var managedAdminPin: String?
    @Published private(set) var useASAM: Bool = false

    static let defaultServerURL = "https://hallbeacon.app"

    @Published var pairedOrgName: String = ""
    @Published var rooms: [RoomItem] = []
    @Published var healthInfo: ServerHealthInfo?
    @Published var isLoadingRooms = false
    @Published var connectionError: String?

    private let defaults = UserDefaults.standard
    private let client = StateClient()
    private var managedObserver: NSObjectProtocol?

    init() {
        self.serverURLInput = defaults.string(forKey: Keys.serverURL) ?? Self.defaultServerURL
        self.orgSlugInput = defaults.string(forKey: Keys.orgSlug) ?? ""
        self.selectedRoomId = defaults.string(forKey: Keys.roomId) ?? ""
        self.isLocked = defaults.bool(forKey: Keys.isLocked)
        self.isDemoMode = defaults.bool(forKey: Keys.isDemoMode)

        loadManagedConfiguration()

        managedObserver = NotificationCenter.default.addObserver(
            forName: UserDefaults.didChangeNotification,
            object: nil,
            queue: .main
        ) { [weak self] _ in
            Task { @MainActor in
                self?.loadManagedConfiguration()
            }
        }
    }

    deinit {
        if let managedObserver {
            NotificationCenter.default.removeObserver(managedObserver)
        }
    }

    var isManagedByMDM: Bool {
        managedServerURL != nil || managedOrgSlug != nil || managedRoomId != nil || managedLocked != nil
    }

    var effectiveServerURLString: String {
        if let managedServerURL, !managedServerURL.isEmpty {
            return managedServerURL
        }
        let local = serverURLInput.trimmingCharacters(in: .whitespacesAndNewlines)
        return local.isEmpty ? Self.defaultServerURL : local
    }

    /// First launch should not call the multi-tenant root (`/api/state` is not a room list).
    /// Returning iPads, MDM, an organization slug, or demo mode reconnect on their own.
    var shouldAutoConnect: Bool {
        if isDemoMode { return true }
        if managedServerURL != nil { return true }
        if let managedRoomId, !managedRoomId.isEmpty { return true }
        if defaults.object(forKey: Keys.serverURL) != nil { return true }
        if !orgSlugInput.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty { return true }
        return false
    }

    var effectiveOrgSlug: String {
        if let managedOrgSlug {
            return managedOrgSlug.trimmingCharacters(in: .whitespacesAndNewlines)
        }
        return orgSlugInput.trimmingCharacters(in: .whitespacesAndNewlines)
    }

    var effectiveRoomId: String {
        if let managedRoomId, !managedRoomId.isEmpty {
            return managedRoomId
        }
        return selectedRoomId
    }

    var hasAdminPin: Bool {
        if let managedAdminPin, !managedAdminPin.isEmpty {
            return true
        }
        return !(KeychainHelper.loadPin() ?? "").isEmpty
    }

    func loadManagedConfiguration() {
        let dict = defaults.dictionary(forKey: Keys.managedConfig) ?? [:]

        managedServerURL = (dict["serverURL"] as? String)?.trimmingCharacters(in: .whitespacesAndNewlines)
        managedOrgSlug = (dict["orgSlug"] as? String)?.trimmingCharacters(in: .whitespacesAndNewlines)
        managedRoomId = (dict["roomId"] as? String)?.trimmingCharacters(in: .whitespacesAndNewlines)
        managedLocked = dict["locked"] as? Bool
        allowLocalUnlock = (dict["allowLocalUnlock"] as? Bool) ?? true
        managedAdminPin = (dict["adminPin"] as? String)?.trimmingCharacters(in: .whitespacesAndNewlines)
        useASAM = (dict["useASAM"] as? Bool) ?? false

        if let managedServerURL, !managedServerURL.isEmpty {
            serverURLInput = managedServerURL
        }
        if let managedOrgSlug {
            orgSlugInput = managedOrgSlug
        }
        if let managedRoomId, !managedRoomId.isEmpty {
            selectedRoomId = managedRoomId
        }
        if let managedLocked {
            if managedLocked && !effectiveRoomId.isEmpty {
                isDemoMode = false
                isLocked = true
                applyASAMIfNeeded(enabled: true)
            } else if !managedLocked {
                isLocked = false
                applyASAMIfNeeded(enabled: false)
            }
        }
    }

    func fetchRooms() async {
        if isDemoMode {
            rooms = StateClient.demoRooms
            if selectedRoomId.isEmpty, let first = rooms.first {
                selectedRoomId = first.id
            }
            connectionError = nil
            return
        }

        guard let baseURL = StateClient.normalizeBaseURL(effectiveServerURLString) else {
            connectionError = StateClientError.invalidURL.localizedDescription
            return
        }

        isLoadingRooms = true
        connectionError = nil
        defer { isLoadingRooms = false }

        async let healthTask = client.fetchHealth(baseURL: baseURL)
        do {
            let fetched = try await client.fetchRooms(baseURL: baseURL, orgSlug: effectiveOrgSlug)
            let health = await healthTask
            self.rooms = fetched
            self.healthInfo = health
            if selectedRoomId.isEmpty, let first = fetched.first {
                selectedRoomId = first.id
            }
        } catch {
            self.healthInfo = await healthTask
            self.connectionError = error.localizedDescription
        }
    }

    func enableDemoMode() {
        isDemoMode = true
        defaults.set(true, forKey: Keys.isDemoMode)
        rooms = StateClient.demoRooms
        selectedRoomId = rooms.first?.id ?? "101"
        connectionError = nil
    }

    func exitDemoMode() {
        isDemoMode = false
        defaults.set(false, forKey: Keys.isDemoMode)
        rooms = []
    }

    func pairWithCode(_ raw: String) async -> Bool {
        if let managedRoomId, !managedRoomId.isEmpty {
            connectionError = "This iPad's room is assigned by Apple Business Manager."
            return false
        }
        if let managedOrgSlug, !managedOrgSlug.isEmpty {
            connectionError = "This iPad's organization is assigned by Apple Business Manager."
            return false
        }
        guard let baseURL = StateClient.normalizeBaseURL(effectiveServerURLString) else {
            connectionError = StateClientError.invalidURL.localizedDescription
            return false
        }
        do {
            let resolved = try await client.resolvePairingCode(baseURL: baseURL, code: raw)
            isDemoMode = false
            defaults.set(false, forKey: Keys.isDemoMode)
            if managedServerURL == nil {
                serverURLInput = effectiveServerURLString
            }
            orgSlugInput = resolved.orgSlug
            selectedRoomId = resolved.roomId
            pairedOrgName = resolved.orgName
            await fetchRooms()
            selectedRoomId = resolved.roomId
            return true
        } catch {
            connectionError = error.localizedDescription
            return false
        }
    }

    func applyScannedPairingPayload(_ raw: String) async -> Bool {
        let trimmed = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        if let data = trimmed.data(using: .utf8),
           let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any] {
            if let url = json["serverURL"] as? String, !url.isEmpty {
                serverURLInput = url
            }
            if let org = json["orgSlug"] as? String {
                orgSlugInput = org
            }
            if let code = json["code"] as? String, !code.isEmpty {
                return await pairWithCode(code)
            }
            if let room = json["roomId"] as? String, !room.isEmpty {
                selectedRoomId = room
            }
            isDemoMode = false
            defaults.set(false, forKey: Keys.isDemoMode)
            await fetchRooms()
            return true
        }

        let digits = trimmed.filter(\.isNumber)
        let compact = trimmed.filter { !$0.isWhitespace && $0 != "-" }
        if digits.count == 6 && !compact.isEmpty && compact.allSatisfy(\.isNumber) {
            return await pairWithCode(digits)
        }

        if let url = URL(string: trimmed),
           let components = URLComponents(url: url, resolvingAgainstBaseURL: false),
           let scheme = url.scheme?.lowercased(),
           (scheme == "https" || scheme == "http"),
           let host = url.host {
            let portPart = url.port.map { ":\($0)" } ?? ""
            serverURLInput = "\(scheme)://\(host)\(portPart)"

            let pathParts = url.pathComponents.filter { $0 != "/" }
            if pathParts.count >= 3 && pathParts[0] == "d" {
                orgSlugInput = pathParts[1]
                selectedRoomId = pathParts.dropFirst(2).joined(separator: "/")
                isDemoMode = false
                defaults.set(false, forKey: Keys.isDemoMode)
                await fetchRooms()
                return true
            }
            if pathParts.first == "pair",
               let code = components.queryItems?.first(where: { $0.name == "code" })?.value,
               !code.isEmpty {
                return await pairWithCode(code)
            }
            if let roomQuery = components.queryItems?.first(where: { $0.name == "room" })?.value, !roomQuery.isEmpty {
                orgSlugInput = ""
                selectedRoomId = roomQuery
            }

            isDemoMode = false
            defaults.set(false, forKey: Keys.isDemoMode)
            await fetchRooms()
            return true
        }

        return false
    }

    func lockDisplay(newPin: String?) {
        guard !effectiveRoomId.isEmpty else { return }

        if let newPin, !newPin.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
            _ = KeychainHelper.savePin(newPin.trimmingCharacters(in: .whitespacesAndNewlines))
        }

        defaults.set(effectiveServerURLString, forKey: Keys.serverURL)
        defaults.set(effectiveOrgSlug, forKey: Keys.orgSlug)
        defaults.set(effectiveRoomId, forKey: Keys.roomId)
        defaults.set(true, forKey: Keys.isLocked)
        defaults.set(isDemoMode, forKey: Keys.isDemoMode)

        isLocked = true
        applyASAMIfNeeded(enabled: true)
    }

    func verifyPin(_ attempt: String) -> Bool {
        let trimmed = attempt.trimmingCharacters(in: .whitespacesAndNewlines)
        if let managedAdminPin, !managedAdminPin.isEmpty {
            return trimmed == managedAdminPin
        }
        guard let saved = KeychainHelper.loadPin(), !saved.isEmpty else {
            return true
        }
        return trimmed == saved
    }

    func unlockDisplay() {
        guard allowLocalUnlock else { return }
        defaults.set(false, forKey: Keys.isLocked)
        isLocked = false
        applyASAMIfNeeded(enabled: false)
    }

    func kioskDisplayURL() -> URL? {
        guard !isDemoMode,
              let baseURL = StateClient.normalizeBaseURL(effectiveServerURLString),
              !effectiveRoomId.isEmpty else {
            return nil
        }

        if !effectiveOrgSlug.isEmpty {
            return baseURL
                .appendingPathComponent("d")
                .appendingPathComponent(effectiveOrgSlug)
                .appendingPathComponent(effectiveRoomId)
        }

        var components = URLComponents(url: baseURL, resolvingAgainstBaseURL: false)
        components?.path = "/"
        components?.queryItems = [
            URLQueryItem(name: "room", value: effectiveRoomId),
            URLQueryItem(name: "kiosk", value: "1"),
        ]
        return components?.url
    }

    func demoHTMLContent() -> String {
        let room = rooms.first(where: { $0.id == effectiveRoomId }) ?? StateClient.demoRooms[0]
        return """
        <!DOCTYPE html>
        <html lang="en">
        <head>
          <meta charset="utf-8" />
          <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover" />
          <title>HallBeacon Demo</title>
          <style>
            * { box-sizing: border-box; margin: 0; padding: 0; }
            html, body { height: 100%; width: 100%; background: #0f172a; color: #f8fafc; font-family: -apple-system, BlinkMacSystemFont, "SF Pro Display", sans-serif; }
            .screen { display: flex; flex-direction: column; height: 100dvh; width: 100%; }
            .banner { background: #2563eb; padding: 3.5vmin 5vmin; display: flex; justify-content: space-between; align-items: center; }
            .room { font-size: clamp(28px, 6vmin, 56px); font-weight: 800; letter-spacing: -0.02em; }
            .badge { background: rgba(255,255,255,0.2); padding: 1vmin 2.2vmin; border-radius: 999px; font-size: clamp(14px, 2.2vmin, 22px); font-weight: 700; }
            .body { flex: 1; display: flex; flex-direction: column; justify-content: center; padding: 5vmin; gap: 2.5vmin; }
            .label { text-transform: uppercase; letter-spacing: 0.12em; color: #93c5fd; font-size: clamp(14px, 2.2vmin, 20px); font-weight: 700; }
            .title { font-size: clamp(32px, 7vmin, 68px); font-weight: 800; line-height: 1.1; }
            .sub { font-size: clamp(18px, 3vmin, 30px); color: #cbd5e1; }
            .progress-track { height: 1.6vmin; background: #1e293b; border-radius: 999px; overflow: hidden; margin-top: 2vmin; }
            .progress-fill { width: 62%; height: 100%; background: #3b82f6; border-radius: 999px; }
            .footer { padding: 3vmin 5vmin; background: #1e293b; display: flex; justify-content: space-between; align-items: center; font-size: clamp(14px, 2.2vmin, 22px); color: #cbd5e1; }
          </style>
        </head>
        <body>
          <div class="screen">
            <div class="banner">
              <div class="room">\(room.id) · \(room.name)</div>
              <div class="badge">DEMO MODE · IN SESSION</div>
            </div>
            <div class="body">
              <div class="label">Now In Session · 9:30 AM – 10:45 AM</div>
              <div class="title">\(room.note.isEmpty ? "Sunday Morning Class" : room.note)</div>
              <div class="sub">HallBeacon Preview · Hold the bottom-left corner for 2 seconds, or tap it 5 times, to unlock</div>
              <div class="progress-track"><div class="progress-fill"></div></div>
            </div>
            <div class="footer">
              <span>Up Next · 11:00 AM Service</span>
              <span>28 min left</span>
            </div>
          </div>
        </body>
        </html>
        """
    }

    private func applyASAMIfNeeded(enabled: Bool) {
        guard useASAM else { return }
        UIAccessibility.requestGuidedAccessSession(enabled: enabled) { _ in }
    }
}
