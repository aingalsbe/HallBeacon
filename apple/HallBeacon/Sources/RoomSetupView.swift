import SwiftUI

struct RoomSetupView: View {
    @ObservedObject var store: AppConfigStore

    @State private var searchQuery = ""
    @State private var newPinInput = ""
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
                if store.isManagedByMDM {
                    Section {
                        Label("Managed by Apple Business Manager / MDM", systemImage: "checkmark.seal.fill")
                            .foregroundStyle(.blue)
                    }
                }

                Section("Server Connection") {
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
                        TextField("Server URL (e.g. https://lbcsigns.hipfog.com)", text: $store.serverURLInput)
                            .keyboardType(.URL)
                            .textInputAutocapitalization(.never)
                            .autocorrectionDisabled()
                            .disabled(store.managedServerURL != nil)

                        TextField("Organization Slug (optional, for hallbeacon.app)", text: $store.orgSlugInput)
                            .textInputAutocapitalization(.never)
                            .autocorrectionDisabled()
                            .disabled(store.managedOrgSlug != nil)

                        HStack(spacing: 12) {
                            Button {
                                Task { await store.fetchRooms() }
                            } label: {
                                if store.isLoadingRooms {
                                    ProgressView()
                                } else {
                                    Label("Load Rooms", systemImage: "arrow.clockwise")
                                }
                            }
                            .buttonStyle(.borderedProminent)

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
                        Text("Tap Load Rooms (or Try Demo) to view available rooms.")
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
            }
            .navigationTitle("HallBeacon Setup")
            .task {
                if store.rooms.isEmpty && (!store.serverURLInput.isEmpty || store.managedServerURL != nil || store.isDemoMode) {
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
                Text("The scanned QR code did not contain a valid HallBeacon server URL or pairing payload.")
            }
        }
    }
}
