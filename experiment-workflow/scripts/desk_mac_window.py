"""Native macOS host for the shared loopback workbench."""
import AppKit as A
import WebKit as W
import objc
from Foundation import NSObject, NSURL, NSURLRequest


def dialog(message, cancel=False, field=None):
    alert = A.NSAlert.alloc().init()
    alert.setMessageText_('Labfolio')
    alert.setInformativeText_(message)
    alert.addButtonWithTitle_('确定')
    if cancel:
        alert.addButtonWithTitle_('取消')
    if field is not None:
        alert.setAccessoryView_(field)
        alert.window().setInitialFirstResponder_(field)
    return alert.runModal() == A.NSAlertFirstButtonReturn


class LabfolioDelegate(NSObject, protocols=[objc.protocolNamed('WKUIDelegate'),
                                           objc.protocolNamed('WKNavigationDelegate'),
                                           objc.protocolNamed('NSWindowDelegate')]):
    def windowWillClose_(self, notification):
        A.NSApplication.sharedApplication().stop_(None)

    def webView_decidePolicyForNavigationAction_decisionHandler_(self, view, action, finish):
        url = str(action.request().URL().absoluteString())
        finish(W.WKNavigationActionPolicyAllow if url.split('#', 1)[0] == self.page
               else W.WKNavigationActionPolicyCancel)

    def webView_runJavaScriptAlertPanelWithMessage_initiatedByFrame_completionHandler_(
            self, view, message, frame, finish):
        dialog(message)
        finish()

    def webView_runJavaScriptConfirmPanelWithMessage_initiatedByFrame_completionHandler_(
            self, view, message, frame, finish):
        finish(dialog(message, True))

    def webView_runJavaScriptTextInputPanelWithPrompt_defaultText_initiatedByFrame_completionHandler_(
            self, view, prompt, default, frame, finish):
        field = A.NSTextField.alloc().initWithFrame_(((0, 0), (320, 26)))
        field.setStringValue_(default or '')
        finish(field.stringValue() if dialog(prompt, True, field) else None)

    def webView_runOpenPanelWithParameters_initiatedByFrame_completionHandler_(
            self, view, params, frame, finish):
        panel = A.NSOpenPanel.openPanel()
        panel.setAllowsMultipleSelection_(params.allowsMultipleSelection())
        finish(panel.URLs() if panel.runModal() == A.NSModalResponseOK else None)


def menu(app):
    bar = A.NSMenu.alloc().init()
    for name, actions in [
        ('Labfolio', [('退出 Labfolio', 'terminate:', 'q')]),
        ('编辑', [('撤销', 'undo:', 'z'), ('重做', 'redo:', 'Z'), ('剪切', 'cut:', 'x'),
                ('复制', 'copy:', 'c'), ('粘贴', 'paste:', 'v'), ('全选', 'selectAll:', 'a')]),
        ('窗口', [('最小化', 'performMiniaturize:', 'm'), ('关闭', 'performClose:', 'w')]),
    ]:
        item = bar.addItemWithTitle_action_keyEquivalent_(name, None, '')
        submenu = A.NSMenu.alloc().initWithTitle_(name)
        item.setSubmenu_(submenu)
        for title, selector, key in actions:
            submenu.addItemWithTitle_action_keyEquivalent_(title, selector, key)
    app.setMainMenu_(bar)


def show(url):
    app = A.NSApplication.sharedApplication()
    app.setActivationPolicy_(A.NSApplicationActivationPolicyRegular)
    menu(app)
    size = A.NSScreen.mainScreen().visibleFrame().size
    rect = ((0, 0), (min(1440, size.width - 40), min(940, size.height - 60)))
    style = (A.NSWindowStyleMaskTitled | A.NSWindowStyleMaskClosable |
             A.NSWindowStyleMaskMiniaturizable | A.NSWindowStyleMaskResizable)
    window = A.NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
        rect, style, A.NSBackingStoreBuffered, False)
    window.setReleasedWhenClosed_(False)
    window.setTitle_('Labfolio · 实验工作台')
    window.center()
    delegate = LabfolioDelegate.alloc().init()
    delegate.page = url.split('#', 1)[0]
    window.setDelegate_(delegate)
    config = W.WKWebViewConfiguration.alloc().init()
    config.setWebsiteDataStore_(W.WKWebsiteDataStore.nonPersistentDataStore())
    view = W.WKWebView.alloc().initWithFrame_configuration_(rect, config)
    view.setUIDelegate_(delegate)
    view.setNavigationDelegate_(delegate)
    window.setContentView_(view)
    window.makeKeyAndOrderFront_(None)
    app.activateIgnoringOtherApps_(True)
    view.loadRequest_(NSURLRequest.requestWithURL_(NSURL.URLWithString_(url)))
    app.run()
