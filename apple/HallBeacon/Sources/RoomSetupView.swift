import SwiftUI

struct RoomSetupView: View {
    @ObservedObject var store: AppConfigStore

    @State private var searchQuery = ""
    @State private var newPinInput = ""
    @State private var pairingCode = ""
    @State private var isPairing = false
    @State private var showQRScanner = false
    @State private var scanErrorAlert = false

    private var filteredRooms: [RoomItem] {
        let query = searchQuery.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !query.isEmpty else { return store.rooms }
        return store.rooms.filter {
            $0.id.localizedCaseInsensitiveContains(query)
                || $0.name.localizedCaseInsensitiveContains(query)
                || $0.note.localizedCaseInsensitiveContains(query)
        }
    }

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    Text("HallBeacon shows a live classroom door sign on this iPad. Pair with a code from your organization, scan a setup QR code, or preview the built-in demo. No account is required to try the demo.")
                        .font(.subheadline)
                        .foregroundStyle(.secondary)
                }

                if store.isManagedByMDM {
                    Section {
                        Label("Managed by Apple Business Manager / MDM", systemImage: "checkmark.seal.fill")
                            .foregroundStyle(.blue)
                        if let managed = store.managedServerURL, !managed.isEmpty {
                            Text(managed)
                                .font(.caption)
                                .foregroundStyle(.secondary)
                        }
                    }
                }

                Section("Pair this iPad") {
                    if store.isDemoMode {
                        HStack {
                            Label("Demo Mode Active", systemImage: "sparkles")
                                .foregroundStyle(.orange)
                            Spacer()
                            Button("Exit Demo") {
                                store.exitDemoMode()
                            }
                            .buttonStyle(.bordered)
                        }
                    } else {
                        TextField("6-digit pairing code", text: $pairingCode)
                            .keyboardType(.numberPad)
                            .textInputAutocapitalization(.never)
                            .disabled(store.managedRoomId != nil || isPairing)

                        Button {
                            Task { await submitPairingCode() }
                        } label: {
                            if isPairing {
                                ProgressView()
                            } else {
                                Label("Pair Display", systemImage: "link")
                            }
                        }
                        .buttonStyle(.borderedProminent)
                        .disabled(pairingCode.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty || isPairing)

                        HStack(spacing: 12) {
                            Button {
                                showQRScanner = true
                            } label: {
                                Label("Scan QR", systemImage: "qrcode.viewfinder")
                            }
                            .buttonStyle(.bordered)

                            Button("Try Demo") {
                                store.enableDemoMode()
                            }
                            .buttonStyle(.bordered)
                        }

                        Text("Pairing codes come from the organization admin and expire quickly. A QR code can be a display link (/d/organization/room), a /pair?code= link, or a 6-digit code.")
                            .font(.caption)
                            .foregroundStyle(.secondary)
                    }

                    if !store.pairedOrgName.isEmpty && !store.isDemoMode {
                        Text("Paired with \(store.pairedOrgName)")
                            .font(.caption)
                            .foregroundStyle(.green)
                    }
                }

                Section("Server Connection") {
                    if !store.isDemoMode {
                        TextField(AppConfigStore.defaultServerURL, text: $store.serverURLInput)
                            .keyboardType(.URL)
                            .textInputAutocapitalization(.never)
                            .autocorrectionDisabled()
                            .disabled(store.managedServerURL != nil)

                        TextField("Organization slug (required on hallbeacon.app)", text: $store.orgSlugInput)
                            .textInputAutocapitalization(.never)
                            .autocorrectionDisabled()
                            .disabled(store.managedOrgSlug != nil)

                        Button {
                            Task { await store.fetchRooms() }
                        } label: {
                            if store.isLoadingRooms {
                                ProgressView()
                            } else {
                                Label("Load Rooms", systemImage: "arrow.clockwise")
                            }
                        }
                        .buttonStyle(.bordered)

                        Text("Leave the organization slug blank only for a legacy single-tenant server. HallBeacon uses the slug in /d/<slug>/<room>.")
                            .font(.caption)
                            .foregroundStyle(.secondary)
                    }

                    if let health = store.healthInfo, health.ok, !store.isDemoMode {
                        Text("Connected · Build \(health.buildId) · State v\(health.stateVersion)")
                            .font(.caption)
                            .foregroundStyle(.green)
                    }

                    if let err = store.connectionError {
                        Text(err)
                            .font(.caption)
                            .foregroundStyle(.red)
                    }
                }

                Section("Select Classroom") {
                    if store.rooms.isEmpty {
                        Text(store.isDemoMode
                             ? "Choose a sample room below."
                             : "Pair a code, load rooms, or try the demo to see classrooms.")
                            .foregroundStyle(.secondary)
                    } else {
                        TextField("Search rooms...", text: $searchQuery)
                            .textInputAutocapitalization(.never)

                        ForEach(filteredRooms) { room in
                            Button {
                                store.selectedRoomId = room.id
                            } label: {
                                HStack {
                                    VStack(alignment: .leading, spacing: 3) {
                                        Text(room.id)
                                            .font(.headline)
                                            .foregroundStyle(.primary)
                                        Text(room.name)
                                            .font(.subheadline)
                                            .foregroundStyle(.secondary)
                                        if !room.note.isEmpty {
                                            Text(room.note)
                                                .font(.caption)
                                                .foregroundStyle(.secondary)
                                        }
                                    }
                                    Spacer()
                                    if store.effectiveRoomId == room.id {
                                        Image(systemName: "checkmark.circle.fill")
                                            .foregroundStyle(.blue)
                                            .font(.title3)
                                    }
                                }
                            }
                            .disabled(store.managedRoomId != nil)
                        }
                    }
                }

                Section("Kiosk Lock & App Management") {
                    SecureField(
                        store.hasAdminPin ? "Update Local Admin PIN (optional)" : "Set Local Admin PIN (recommended)",
                        text: $newPinInput
                    )
                    .keyboardType(.numberPad)

                    Button {
                        store.lockDisplay(newPin: newPinInput)
                        newPinInput = ""
                    } label: {
                        Label("Lock Room & Start Display", systemImage: "lock.fill")
                            .frame(maxWidth: .infinity)
                    }
                    .buttonStyle(.borderedProminent)
                    .controlSize(.large)
                    .disabled(store.effectiveRoomId.isEmpty)

                    Text("When locked, hold the bottom-left corner for 2 seconds (or tap it 5 times) to open the PIN prompt and return here.")
                        .font(.caption)
                        .foregroundStyle(.secondary)
                }

                Section {
                    Link("Privacy Policy", destination: URL(string: "https://hallbeaconsigns.com/privacy")!)
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                }
            }
            .navigationTitle("HallBeacon Setup")
            .task {
                if store.shouldAutoConnect {
                    await store.fetchRooms()
                }
            }
            .sheet(isPresented: $showQRScanner) {
                QRScannerView { scanned in
                    Task {
                        let ok = await store.applyScannedPairingPayload(scanned)
                        if !ok {
                            scanErrorAlert = true
                        }
                    }
                }
            }
            .alert("Invalid QR Code", isPresented: $scanErrorAlert) {
                Button("OK", role: .cancel) {}
            } message: {
                Text("The scanned code was not a HallBeacon display link, pairing code, or setup payload.")
            }
        }
    }

    private func submitPairingCode() async {
        isPairing = true
        defer { isPairing = false }
        let ok = await store.pairWithCode(pairingCode)
        if ok {
            pairingCode = ""
        }
    }
}
