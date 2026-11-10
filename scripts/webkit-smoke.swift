import AppKit
import WebKit

final class ReaderSmoke: NSObject, WKScriptMessageHandler, WKNavigationDelegate {
    private enum Phase { case library, book }

    private let url: URL
    private let bookID: String
    private let deadline = Date().addingTimeInterval(30)
    private var phase = Phase.library
    private var checking = false
    private var navigationFinished = false
    private var errors: [String] = []
    private var lastEvaluationError: String?
    private var web: WKWebView!

    init(url: URL, bookID: String) {
        self.url = url
        self.bookID = bookID
    }

    func start() {
        let config = WKWebViewConfiguration()
        config.websiteDataStore = .nonPersistent()
        let monitor = """
        window.addEventListener('error', event => webkit.messageHandlers.smoke.postMessage('ERROR: ' + event.message));
        window.addEventListener('unhandledrejection', event => webkit.messageHandlers.smoke.postMessage('REJECTION: ' + String(event.reason && (event.reason.stack || event.reason.message) || event.reason)));
        const originalError = console.error;
        console.error = (...args) => { webkit.messageHandlers.smoke.postMessage('CONSOLE.ERROR: ' + args.map(String).join(' | ')); originalError.apply(console, args); };
        """
        config.userContentController.addUserScript(WKUserScript(source: monitor, injectionTime: .atDocumentStart, forMainFrameOnly: true))
        config.userContentController.add(self, name: "smoke")
        web = WKWebView(frame: NSRect(x: 0, y: 0, width: 1400, height: 850), configuration: config)
        web.navigationDelegate = self
        web.load(URLRequest(url: url))
        Timer.scheduledTimer(withTimeInterval: 0.25, repeats: true) { [weak self] _ in self?.poll() }
    }

    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
        errors.append(String(describing: message.body))
    }

    func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) {
        fail("Navigation failed: \(error)")
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        navigationFinished = true
    }

    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        fail("Navigation failed: \(error)")
    }

    private func poll() {
        if let error = errors.first { fail("JavaScript error: \(error)") }
        if Date() > deadline {
            fail("Timed out waiting for the library and PDF text layer" +
                 (lastEvaluationError.map { ": \($0)" } ?? ""))
        }
        if checking || !navigationFinished { return }
        checking = true
        let script: String
        switch phase {
        case .library:
            script = "String(!!document.querySelector('.library-list .book-card') && !!document.body && document.body.innerText.includes('webkit-smoke'))"
        case .book:
            script = """
            JSON.stringify((() => {
              const reader = document.querySelector('.reader-document');
              const layer = reader?.querySelector('.react-pdf__Page__textContent');
              const text = layer?.textContent?.trim() || '';
              const spans = layer?.querySelectorAll('span').length || 0;
              const complete = !!layer?.querySelector('.endOfContent');
              const study = !!document.querySelector('[role="tab"]');
              let stability = window.__bookKeeperSmokeTextStability;
              if (!stability && text.includes('Cover') && spans > 0 && complete && study) {
                stability = { reader, layer, text, startedAt: Date.now(), mutations: 0 };
                const observer = new MutationObserver(records => { stability.mutations += records.length; });
                observer.observe(reader, { childList: true, subtree: true });
                stability.observer = observer;
                window.__bookKeeperSmokeTextStability = stability;
              }
              return {
                notice: !!document.querySelector('.reader-stage [role="alert"]'),
                workspaceError: (document.body?.innerText || '').includes('Không mở được sách.') || (document.body?.innerText || '').includes('Could not open the book.'),
                text, spans, complete, study,
                stability: stability ? {
                  elapsedMs: Date.now() - stability.startedAt,
                  mutations: stability.mutations,
                  sameReader: reader === stability.reader,
                  sameLayer: layer === stability.layer,
                  sameText: text === stability.text
                } : null
              };
            })())
            """
        }
        web.evaluateJavaScript(script) { [weak self] result, error in
            guard let self else { return }
            self.checking = false
            if let error {
                self.lastEvaluationError = String(describing: error)
                return
            }
            self.lastEvaluationError = nil
            switch self.phase {
            case .library:
                guard result as? String == "true" else { return }
                print("Library and fixture book visible")
                self.phase = .book
                self.web.evaluateJavaScript("window.location.hash = '#/book/\(self.bookID)'") { _, error in
                    if let error { self.fail("Could not open fixture book: \(error)") }
                }
            case .book:
                guard let json = result as? String,
                      let data = json.data(using: .utf8),
                      let state = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else { return }
                if state["notice"] as? Bool == true || state["workspaceError"] as? Bool == true {
                    self.fail("Reader or workspace error notice appeared")
                }
                let text = state["text"] as? String ?? ""
                guard let stability = state["stability"] as? [String: Any],
                      let elapsed = stability["elapsedMs"] as? NSNumber,
                      elapsed.doubleValue >= 1500 else { return }
                let mutations = (stability["mutations"] as? NSNumber)?.intValue ?? -1
                let spans = (state["spans"] as? NSNumber)?.intValue ?? 0
                if !text.contains("Cover") || spans == 0 || state["complete"] as? Bool != true ||
                    state["study"] as? Bool != true || mutations != 0 ||
                    stability["sameReader"] as? Bool != true ||
                    stability["sameLayer"] as? Bool != true ||
                    stability["sameText"] as? Bool != true {
                    self.fail("PDF text layer changed during idle sample: \(mutations) mutations, \(spans) spans")
                }
                if let error = self.errors.first { self.fail("JavaScript error: \(error)") }
                print("PDF text layer and study panel visible without idle mutations")
                print("WebKit smoke passed")
                exit(0)
            }
        }
    }

    private func fail(_ message: String) -> Never {
        fputs("WebKit smoke failed: \(message)\n", stderr)
        exit(1)
    }
}

guard CommandLine.arguments.count == 3,
      let url = URL(string: CommandLine.arguments[1]),
      CommandLine.arguments[2].range(of: "^[0-9a-f]{64}$", options: .regularExpression) != nil else {
    fputs("Usage: webkit-smoke URL BOOK_ID\n", stderr)
    exit(2)
}

let app = NSApplication.shared
app.setActivationPolicy(.prohibited)
let smoke = ReaderSmoke(url: url, bookID: CommandLine.arguments[2])
smoke.start()
app.run()
