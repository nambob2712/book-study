// Diagnostic: load a URL in an off-screen WKWebView and print JavaScript errors.
import Cocoa
import WebKit

final class Probe: NSObject, WKScriptMessageHandler, WKNavigationDelegate {
    var web: WKWebView!
    func userContentController(_ c: WKUserContentController, didReceive m: WKScriptMessage) {
        print("JS> \(String(describing: m.body).prefix(1500))")
    }
    func start(_ url: URL) {
        let cfg = WKWebViewConfiguration()
        let js = """
        window.addEventListener('error', e => webkit.messageHandlers.log.postMessage('ERROR: ' + e.message + ' @ ' + e.filename + ':' + e.lineno + ':' + e.colno + ' ' + ((e.error && e.error.stack) || '')));
        window.addEventListener('unhandledrejection', e => webkit.messageHandlers.log.postMessage('REJECTION: ' + ((e.reason && (e.reason.stack || e.reason.message)) || e.reason)));
        const ce = console.error; console.error = (...a) => { webkit.messageHandlers.log.postMessage('CONSOLE.ERROR: ' + a.map(x => (x && x.stack) ? (x.message + ' ' + x.stack) : String(x)).join(' | ')); ce.apply(console, a); };
        """
        cfg.userContentController.addUserScript(WKUserScript(source: js, injectionTime: .atDocumentStart, forMainFrameOnly: true))
        cfg.userContentController.add(self, name: "log")
        web = WKWebView(frame: NSRect(x: 0, y: 0, width: 1400, height: 850), configuration: cfg)
        web.navigationDelegate = self
        web.load(URLRequest(url: url))
        DispatchQueue.main.asyncAfter(deadline: .now() + 9) {
            self.web.evaluateJavaScript("document.body.innerText.slice(0,160).replace(/\\n+/g,' | ') + ' || UA: ' + navigator.userAgent") { r, _ in
                print("BODY> \(r ?? "nil")"); exit(0)
            }
        }
    }
}
let app = NSApplication.shared
app.setActivationPolicy(.prohibited)
let probe = Probe()
probe.start(URL(string: CommandLine.arguments[1])!)
app.run()
