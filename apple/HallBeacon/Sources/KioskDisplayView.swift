import SwiftUI
import WebKit

struct KioskDisplayView: View {
    @ObservedObject var store: AppConfigStore

    @State private var showPinPrompt = false
    @State private var loadError: String?
    @State private var reloadToken = UUID()

    var body: some View {
        ZStack(alignment: .bottomLeading) {
            KioskWebViewRepresentable(
                url: store.kioskDisplayURL(),
                demoHTML: store.isDemoMode ? store.demoHTMLContent() : nil,
                reloadToken: reloadToken,
                onLoadError: { err in
                    loadError = err
                },
                onLoadSuccess: {
                    loadError = nil
                }
            )
            .ignoresSafeArea()

            if let loadError {
                VStack(spacing: 12) {
                    Image(systemName: "wifi.exclamationmark")
                        .font(.largeTitle)
                        .foregroundStyle(.orange)
                    Text("Unable to reach HallBeacon server")
                        .font(.headline)
                        .foregroundStyle(.white)
                    Text(loadError)
                        .font(.caption)
                        .foregroundStyle(.white.opacity(0.75))
                        .multilineTextAlignment(.center)
                    Button("Retry") {
                        reloadToken = UUID()
                    }
                    .buttonStyle(.borderedProminent)
                }
                .padding(24)
                .background(.black.opacity(0.85), in: RoundedRectangle(cornerRadius: 16))
                .frame(maxWidth: .infinity, maxHeight: .infinity)
            }

            if store.allowLocalUnlock {
                Color.black.opacity(0.001)
                    .frame(width: 160, height: 160)
                    .contentShape(Rectangle())
                    .onLongPressGesture(minimumDuration: 2.0, maximumDistance: 60) {
                        triggerUnlock()
                    }
                    .onTapGesture(count: 5) {
                        triggerUnlock()
                    }
            }
        }
        .statusBarHidden(true)
        .persistentSystemOverlays(.hidden)
        .sheet(isPresented: $showPinPrompt) {
            PinPromptView(
                onVerify: { store.verifyPin($0) },
                onSuccess: { store.unlockDisplay() }
            )
        }
    }

    private func triggerUnlock() {
        if store.hasAdminPin {
            showPinPrompt = true
        } else {
            store.unlockDisplay()
        }
    }
}

private struct KioskWebViewRepresentable: UIViewControllerRepresentable {
    let url: URL?
    let demoHTML: String?
    let reloadToken: UUID
    let onLoadError: (String) -> Void
    let onLoadSuccess: () -> Void

    func makeCoordinator() -> Coordinator {
        Coordinator(onLoadError: onLoadError, onLoadSuccess: onLoadSuccess)
    }

    func makeUIViewController(context: Context) -> KioskContainerViewController {
        let controller = KioskContainerViewController()
        controller.webView.navigationDelegate = context.coordinator
        loadContent(into: controller.webView, coordinator: context.coordinator)
        return controller
    }

    func updateUIViewController(_ uiViewController: KioskContainerViewController, context: Context) {
        if context.coordinator.lastReloadToken != reloadToken
            || context.coordinator.lastURL != url
            || context.coordinator.lastDemoHTML != demoHTML {
            loadContent(into: uiViewController.webView, coordinator: context.coordinator)
        }
    }

    private func loadContent(into webView: WKWebView, coordinator: Coordinator) {
        coordinator.lastReloadToken = reloadToken
        coordinator.lastURL = url
        coordinator.lastDemoHTML = demoHTML

        if let demoHTML {
            webView.loadHTMLString(demoHTML, baseURL: nil)
        } else if let url {
            let request = URLRequest(url: url, cachePolicy: .useProtocolCachePolicy, timeoutInterval: 15)
            webView.load(request)
        }
    }

    final class Coordinator: NSObject, WKNavigationDelegate {
        let onLoadError: (String) -> Void
        let onLoadSuccess: () -> Void
        var lastReloadToken: UUID?
        var lastURL: URL?
        var lastDemoHTML: String?

        init(onLoadError: @escaping (String) -> Void, onLoadSuccess: @escaping () -> Void) {
            self.onLoadError = onLoadError
            self.onLoadSuccess = onLoadSuccess
        }

        func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
            onLoadSuccess()
        }

        func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) {
            onLoadError(error.localizedDescription)
        }

        func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
            onLoadError(error.localizedDescription)
        }
    }
}

private final class KioskContainerViewController: UIViewController {
    let webView: WKWebView

    init() {
        let config = WKWebViewConfiguration()
        config.websiteDataStore = .default()
        config.allowsInlineMediaPlayback = true

        let wv = WKWebView(frame: .zero, configuration: config)
        wv.scrollView.bounces = false
        wv.scrollView.contentInsetAdjustmentBehavior = .never
        wv.isOpaque = false
        wv.backgroundColor = .black
        self.webView = wv
        super.init(nibName: nil, bundle: nil)
    }

    @available(*, unavailable)
    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    override var prefersStatusBarHidden: Bool { true }
    override var prefersHomeIndicatorAutoHidden: Bool { true }

    override func loadView() {
        view = webView
    }
}
