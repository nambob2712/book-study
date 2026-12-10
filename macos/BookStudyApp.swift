// Book Study desktop app: a native window (WKWebView) around the local server.
// Launch makes sure the server runs (scripts/open-app.sh --no-browser) and shows it in the window;
// Quit, or closing the window, runs scripts/stop-app.sh. The repo path comes from the BookStudyRepoDir
// key (or legacy BSARepoDir) that scripts/install-mac-apps.sh writes into Info.plist.
import AppKit
import UniformTypeIdentifiers
import WebKit

@MainActor
final class AppDelegate: NSObject, NSApplicationDelegate, WKNavigationDelegate, WKUIDelegate {
    private let repoDir: String
    private var window: NSWindow?
    private var webView: WKWebView?
    private var serverStopped = false

    init(repoDir: String) {
        self.repoDir = repoDir
    }

    // MARK: - App lifecycle

    func applicationDidFinishLaunching(_ notification: Notification) {
        NSApp.mainMenu = buildMainMenu()

        let configuration = WKWebViewConfiguration()
        configuration.websiteDataStore = .default()
        let web = WKWebView(frame: .zero, configuration: configuration)
        web.navigationDelegate = self
        web.uiDelegate = self
        web.pageZoom = savedPageZoom()

        let win = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1400, height: 900),
                           styleMask: [.titled, .closable, .miniaturizable, .resizable],
                           backing: .buffered, defer: false)
        win.title = "Book Study"
        win.contentView = web
        win.center()
        win.contentMinSize = NSSize(width: 700, height: 500)
        win.setFrameAutosaveName("BookStudyMainWindow")
        win.makeKeyAndOrderFront(nil)
        window = win
        webView = web
        NSApp.activate(ignoringOtherApps: true)

        web.loadHTMLString(loadingPage, baseURL: nil)
        startServerThenLoad()
    }

    // Closing the only window quits the app, which stops the server.
    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool {
        true
    }

    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool {
        window?.makeKeyAndOrderFront(nil)
        return true
    }

    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        let busy = busyBookCount()
        if busy > 0 && !confirmQuitWhileBusy(count: busy) {
            return .terminateCancel
        }
        stopServer()
        return .terminateNow
    }

    // MARK: - Server

    private var appURL: URL {
        URL(string: "http://127.0.0.1:\(appPort())/")!
    }

    private func startServerThenLoad() {
        runScript("open-app.sh", arguments: ["--no-browser"], wait: false)
        Task { @MainActor in
            // First run may install dependencies and build the frontend: allow five minutes.
            for _ in 0..<600 {
                if await self.serverIsUp() {
                    self.webView?.load(URLRequest(url: self.appURL))
                    return
                }
                try? await Task.sleep(nanoseconds: 500_000_000)
            }
            self.showAlert("The server did not respond within 5 minutes. Open Help → View Log for details.")
        }
    }

    private func serverIsUp() async -> Bool {
        var request = URLRequest(url: appURL.appendingPathComponent("api/health"))
        request.timeoutInterval = 2
        guard let (_, response) = try? await URLSession.shared.data(for: request) else { return false }
        return (response as? HTTPURLResponse)?.statusCode == 200
    }

    private func stopServer() {
        guard !serverStopped else { return }
        serverStopped = true
        runScript("stop-app.sh", arguments: [], wait: true)
    }

    private func runScript(_ name: String, arguments: [String], wait: Bool) {
        let process = Process()
        process.executableURL = URL(fileURLWithPath: repoDir).appendingPathComponent("scripts/\(name)")
        process.arguments = arguments
        process.standardOutput = FileHandle.nullDevice
        process.standardError = FileHandle.nullDevice
        do {
            try process.run()
            if wait { process.waitUntilExit() }
        } catch {
            showAlert("Could not run scripts/\(name): \(error.localizedDescription)")
        }
    }

    /// Books whose indexing or analysis would be interrupted; 0 when the server does not answer.
    private func busyBookCount() -> Int {
        var request = URLRequest(url: appURL.appendingPathComponent("api/books"))
        request.timeoutInterval = 2
        let semaphore = DispatchSemaphore(value: 0)
        var body: Data?
        URLSession.shared.dataTask(with: request) { data, _, _ in
            body = data
            semaphore.signal()
        }.resume()
        _ = semaphore.wait(timeout: .now() + 3)
        guard let data = body,
              let books = try? JSONSerialization.jsonObject(with: data) as? [[String: Any]] else { return 0 }
        return books.filter { ["indexing", "processing"].contains($0["status"] as? String ?? "") }.count
    }

    /// Mirrors scripts/open-app.sh: last APP_PORT line in backend/.env, else 8765.
    private func appPort() -> String {
        let envFile = URL(fileURLWithPath: repoDir).appendingPathComponent("backend/.env")
        let text = (try? String(contentsOf: envFile, encoding: .utf8)) ?? ""
        let value = text.split(separator: "\n")
            .last { $0.hasPrefix("APP_PORT=") }?
            .dropFirst("APP_PORT=".count)
            .trimmingCharacters(in: .whitespaces)
        return (value?.isEmpty == false) ? value! : "8765"
    }

    // MARK: - Web view: keep the app inside the window, everything else in the browser

    func webView(_ webView: WKWebView, decidePolicyFor navigationAction: WKNavigationAction) async -> WKNavigationActionPolicy {
        guard let url = navigationAction.request.url else { return .cancel }
        if url.scheme == "about" || url.scheme == "data" || isAppURL(url) {
            return .allow
        }
        if url.scheme == "http" || url.scheme == "https" {
            NSWorkspace.shared.open(url)
        }
        // file:// drops outside the app's drop zone are ignored instead of replacing the app.
        return .cancel
    }

    // Links that ask for a new window (for example the original PDF) open in the default browser.
    func webView(_ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration,
                 for navigationAction: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? {
        if let url = navigationAction.request.url, url.scheme == "http" || url.scheme == "https" {
            NSWorkspace.shared.open(url)
        }
        return nil
    }

    private func isAppURL(_ url: URL) -> Bool {
        (url.host == "127.0.0.1" || url.host == "localhost") && url.port.map(String.init) == appPort()
    }

    // WKWebView shows no browser dialogs by itself; without these, confirm() always returns false
    // and the "Add book" file picker never opens.
    func webView(_ webView: WKWebView, runJavaScriptAlertPanelWithMessage message: String,
                 initiatedByFrame frame: WKFrameInfo) async {
        showAlert(message)
    }

    func webView(_ webView: WKWebView, runJavaScriptConfirmPanelWithMessage message: String,
                 initiatedByFrame frame: WKFrameInfo) async -> Bool {
        let alert = NSAlert()
        alert.messageText = message
        alert.addButton(withTitle: "OK")
        alert.addButton(withTitle: "Cancel")
        return alert.runModal() == .alertFirstButtonReturn
    }

    func webView(_ webView: WKWebView, runJavaScriptTextInputPanelWithPrompt prompt: String,
                 defaultText: String?, initiatedByFrame frame: WKFrameInfo) async -> String? {
        let alert = NSAlert()
        alert.messageText = prompt
        let field = NSTextField(frame: NSRect(x: 0, y: 0, width: 320, height: 24))
        field.stringValue = defaultText ?? ""
        alert.accessoryView = field
        alert.addButton(withTitle: "OK")
        alert.addButton(withTitle: "Cancel")
        return alert.runModal() == .alertFirstButtonReturn ? field.stringValue : nil
    }

    func webView(_ webView: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters,
                 initiatedByFrame frame: WKFrameInfo) async -> [URL]? {
        let panel = NSOpenPanel()
        panel.allowsMultipleSelection = parameters.allowsMultipleSelection
        panel.canChooseDirectories = false
        panel.allowedContentTypes = [.pdf]
        return panel.runModal() == .OK ? panel.urls : nil
    }

    // MARK: - Menus (an Edit menu is required for Cmd+C / Cmd+V / Cmd+A inside the web view)

    private func buildMainMenu() -> NSMenu {
        let main = NSMenu()

        let appMenu = NSMenu()
        appMenu.addItem(withTitle: "About Book Study",
                        action: #selector(NSApplication.orderFrontStandardAboutPanel(_:)), keyEquivalent: "")
        appMenu.addItem(.separator())
        appMenu.addItem(withTitle: "Hide Book Study", action: #selector(NSApplication.hide(_:)), keyEquivalent: "h")
        appMenu.addItem(.separator())
        appMenu.addItem(withTitle: "Quit and Stop Server", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        addSubmenu(appMenu, title: "Book Study", to: main)

        let file = NSMenu(title: "File")
        file.addItem(withTitle: "Close Window", action: #selector(NSWindow.performClose(_:)), keyEquivalent: "w")
        addSubmenu(file, title: "File", to: main)

        let edit = NSMenu(title: "Edit")
        edit.addItem(withTitle: "Undo", action: Selector(("undo:")), keyEquivalent: "z")
        let redo = edit.addItem(withTitle: "Redo", action: Selector(("redo:")), keyEquivalent: "z")
        redo.keyEquivalentModifierMask = [.command, .shift]
        edit.addItem(.separator())
        edit.addItem(withTitle: "Cut", action: #selector(NSText.cut(_:)), keyEquivalent: "x")
        edit.addItem(withTitle: "Copy", action: #selector(NSText.copy(_:)), keyEquivalent: "c")
        edit.addItem(withTitle: "Paste", action: #selector(NSText.paste(_:)), keyEquivalent: "v")
        edit.addItem(withTitle: "Select All", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a")
        addSubmenu(edit, title: "Edit", to: main)

        let view = NSMenu(title: "View")
        let zoomInItem = view.addItem(withTitle: "Zoom In", action: #selector(zoomIn), keyEquivalent: "=")
        zoomInItem.target = self
        let zoomOutItem = view.addItem(withTitle: "Zoom Out", action: #selector(zoomOut), keyEquivalent: "-")
        zoomOutItem.target = self
        let actualSizeItem = view.addItem(withTitle: "Actual Size", action: #selector(actualSize), keyEquivalent: "0")
        actualSizeItem.target = self
        view.addItem(.separator())
        let reload = view.addItem(withTitle: "Reload", action: #selector(reloadPage), keyEquivalent: "r")
        reload.target = self
        view.addItem(.separator())
        let fullScreen = view.addItem(withTitle: "Enter Full Screen", action: #selector(NSWindow.toggleFullScreen(_:)), keyEquivalent: "f")
        fullScreen.keyEquivalentModifierMask = [.command, .control]
        addSubmenu(view, title: "View", to: main)

        let windowMenu = NSMenu(title: "Window")
        windowMenu.addItem(withTitle: "Minimize", action: #selector(NSWindow.performMiniaturize(_:)), keyEquivalent: "m")
        addSubmenu(windowMenu, title: "Window", to: main)
        NSApp.windowsMenu = windowMenu

        let help = NSMenu(title: "Help")
        let log = help.addItem(withTitle: "View Log", action: #selector(openLog), keyEquivalent: "")
        log.target = self
        addSubmenu(help, title: "Help", to: main)
        NSApp.helpMenu = help

        return main
    }

    private func addSubmenu(_ menu: NSMenu, title: String, to main: NSMenu) {
        let item = NSMenuItem(title: title, action: nil, keyEquivalent: "")
        item.submenu = menu
        main.addItem(item)
    }

    @objc private func reloadPage() {
        webView?.reload()
    }

    // Page zoom for the web view, kept between launches and limited to 80–200 percent.
    private func savedPageZoom() -> CGFloat {
        let current = UserDefaults.standard.double(forKey: "BookStudyPageZoom")
        if current > 0 { return CGFloat(current) }
        let legacy = UserDefaults.standard.double(forKey: "BookKeeperPageZoom")
        return legacy > 0 ? CGFloat(legacy) : 1.0
    }

    private func setPageZoom(_ value: CGFloat) {
        let zoom = min(2.0, max(0.8, (value * 10).rounded() / 10))
        webView?.pageZoom = zoom
        UserDefaults.standard.set(Double(zoom), forKey: "BookStudyPageZoom")
    }

    @objc private func zoomIn() { setPageZoom((webView?.pageZoom ?? 1) + 0.1) }
    @objc private func zoomOut() { setPageZoom((webView?.pageZoom ?? 1) - 0.1) }
    @objc private func actualSize() { setPageZoom(1.0) }

    @objc private func openLog() {
        let home = URL(fileURLWithPath: NSHomeDirectory())
        let primary = home.appendingPathComponent("Library/Logs/BookStudy/app.log")
        let legacy = home.appendingPathComponent("Library/Logs/BookStudyAssistant/app.log")
        let target = FileManager.default.fileExists(atPath: primary.path) ? primary : legacy
        NSWorkspace.shared.open(target)
    }

    // MARK: - Dialogs and visuals

    private func confirmQuitWhileBusy(count: Int) -> Bool {
        NSApp.activate(ignoringOtherApps: true)
        let alert = NSAlert()
        let noun = count == 1 ? "book" : "books"
        alert.messageText = "Processing \(count) \(noun)"
        alert.informativeText = "Quitting now will pause processing. Next time you open the book, click Resume; completed chapters are kept."
        alert.addButton(withTitle: "Cancel")
        alert.addButton(withTitle: "Quit Anyway")
        return alert.runModal() == .alertSecondButtonReturn
    }

    private func showAlert(_ message: String) {
        let alert = NSAlert()
        alert.messageText = "Book Study"
        alert.informativeText = message
        alert.runModal()
    }

    private let loadingPage = """
    <!doctype html><html><head><meta charset="utf-8"><style>
    :root { color-scheme: light dark; }
    body { margin: 0; height: 100vh; display: grid; place-items: center;
           font: 15px -apple-system, system-ui, sans-serif; color: #16303F; background: #FBFAF4; }
    @media (prefers-color-scheme: dark) { body { color: #ECECEC; background: #0D0D0D; } }
    </style></head><body><p>Starting Book Study…</p></body></html>
    """
}

@main
enum BookStudyApp {
    @MainActor
    static func main() {
        let repoDir = (Bundle.main.object(forInfoDictionaryKey: "BookStudyRepoDir") as? String)
            ?? (Bundle.main.object(forInfoDictionaryKey: "BSARepoDir") as? String)
        guard let repoDir else {
            FileHandle.standardError.write(Data("Missing BookStudyRepoDir in Info.plist; rerun scripts/install-mac-apps.sh\n".utf8))
            exit(1)
        }
        let app = NSApplication.shared
        let delegate = AppDelegate(repoDir: repoDir)
        app.delegate = delegate
        app.setActivationPolicy(.regular)
        // NSApplication.delegate is weak; run() keeps this frame and the delegate alive.
        app.run()
    }
}
