import SwiftUI
import UIKit

@main
struct HallBeaconApp: App {
    @StateObject private var store = AppConfigStore()

    var body: some Scene {
        WindowGroup {
            Group {
                if store.isLocked && !store.effectiveRoomId.isEmpty {
                    KioskDisplayView(store: store)
                } else {
                    RoomSetupView(store: store)
                }
            }
            .onAppear {
                UIApplication.shared.isIdleTimerDisabled = store.isLocked
            }
            .onChange(of: store.isLocked) { locked in
                UIApplication.shared.isIdleTimerDisabled = locked
            }
        }
    }
}
