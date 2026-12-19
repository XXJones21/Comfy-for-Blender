// macOS only. Loaded lazily from the Blender extension on the UI thread.
#import <AppKit/AppKit.h>
#import <WebKit/WebKit.h>

@interface ComfyGraphHost : NSObject <WKNavigationDelegate>
@property(nonatomic,strong) WKWebView *view;
@property(nonatomic,strong) NSURL *origin;
@property(nonatomic,weak) NSResponder *previous;
@property(nonatomic) int failure;
@end

@implementation ComfyGraphHost
- (void)webView:(WKWebView *)view decidePolicyForNavigationAction:(WKNavigationAction *)action
 decisionHandler:(void (^)(WKNavigationActionPolicy))reply {
    NSURL *url = action.request.URL;
    BOOL local = [url.scheme isEqual:_origin.scheme] && [url.host isEqual:_origin.host]
        && ((url.port == _origin.port) || [url.port isEqual:_origin.port]);
    reply(local && action.targetFrame ? WKNavigationActionPolicyAllow : WKNavigationActionPolicyCancel);
}
- (void)webView:(WKWebView *)view didFailProvisionalNavigation:(WKNavigation *)nav
      withError:(NSError *)error {
    if (error.code != NSURLErrorCancelled) _failure = 2;
}
- (void)webView:(WKWebView *)view didFailNavigation:(WKNavigation *)nav withError:(NSError *)error {
    if (error.code != NSURLErrorCancelled) _failure = 2;
}
- (void)webViewWebContentProcessDidTerminate:(WKWebView *)view { _failure = 3; }
@end

static ComfyGraphHost *host;

int cb_window(void) {
    NSWindow *window = NSApp.keyWindow ?: NSApp.mainWindow;
    // AppKit sometimes reports neither when Blender is in the background.
    if (!window) {
        for (NSWindow *candidate in NSApp.windows) {
            if (!candidate.visible || !candidate.canBecomeMainWindow) continue;
            if (window) return -1;
            window = candidate;
        }
    }
    return window && window.contentView ? (int)window.windowNumber : -1;
}

void cb_close(void) {
    if (!host) return;
    WKWebView *view = host.view;
    NSWindow *window = view.window;
    NSResponder *focus = window.firstResponder;
    if ([focus isKindOfClass:NSView.class] && [(NSView *)focus isDescendantOf:view])
        [window makeFirstResponder:host.previous ?: window.contentView];
    view.navigationDelegate = nil;
    [view stopLoading];
    [view removeFromSuperview];
    host = nil;
}

// Blender coordinates are relative to the bottom-left corner of the content area.
int cb_frame(int x, int y, int w, int h, int width, int height) {
    WKWebView *view = host.view;
    NSView *content = view.superview;
    if (!content.window) return 1;
    if (host.failure) return host.failure;
    if (width <= 0 || height <= 0 || w <= 0 || h <= 0) {
        view.hidden = YES;
        return 0;
    }
    CGFloat sx = content.bounds.size.width / (width * content.window.backingScaleFactor);
    CGFloat sy = content.bounds.size.height / (height * content.window.backingScaleFactor);
    NSRect rect = NSIntegralRect(NSMakeRect(x*sx, (content.flipped ? height-y-h : y)*sy, w*sx, h*sy));
    if (!NSEqualRects(view.frame, rect)) view.frame = rect;
    view.hidden = NO;
    return 0;
}

int cb_open(int number, const char *address) {
    @try {
        NSWindow *window = [NSApp windowWithWindowNumber:number];
        NSURL *url = [NSURL URLWithString:[NSString stringWithUTF8String:address]];
        if (!window.contentView || !url || host || !NSThread.isMainThread) return 1;
        WKWebViewConfiguration *config = [WKWebViewConfiguration new];
        config.websiteDataStore = WKWebsiteDataStore.nonPersistentDataStore;
        WKWebView *view = [[WKWebView alloc] initWithFrame:window.contentView.bounds configuration:config];
        host = [ComfyGraphHost new];
        host.origin = url;
        host.previous = window.firstResponder;
        host.view = view;
        view.navigationDelegate = host;
        view.allowsBackForwardNavigationGestures = NO;
        view.pageZoom = 0.85;
        [window.contentView addSubview:view positioned:NSWindowAbove relativeTo:nil];
        [window makeFirstResponder:view];
        [view loadRequest:[NSURLRequest requestWithURL:url]];
        return 0;
    } @catch (NSException *exception) {
        cb_close();
        return 4;
    }
}

// A successful send parks the same graph until it is reopened or released.
void cb_park(void) {
    WKWebView *view = host.view;
    if (!view) return;
    NSWindow *window = view.window;
    if ([window.firstResponder isKindOfClass:NSView.class] &&
        [(NSView *)window.firstResponder isDescendantOf:view])
        [window makeFirstResponder:host.previous ?: window.contentView];
    // A dock keeps the accepted graph visible while Blender edits its form.
    // Disable the page until the next link is established.
    [view evaluateJavaScript:@"document.body.inert = true" completionHandler:nil];
    view.hidden = YES;
}

int cb_resume(int number, const char *key) {
    WKWebView *view = host.view;
    NSWindow *window = [NSApp windowWithWindowNumber:number];
    if (!view || !window || !view.window || host.failure || !view.hidden) return 1;
    if (window != view.window) return 1;
    host.previous = window.firstResponder;
    view.hidden = NO;
    [window makeFirstResponder:view];
    ComfyGraphHost *current = host;
    [view callAsyncJavaScript:@"document.body.inert = false; return typeof window.comfyBlenderResume === 'function' && window.comfyBlenderResume(ticket)"
        arguments:@{@"ticket":[NSString stringWithUTF8String:key]} inFrame:nil
        inContentWorld:WKContentWorld.pageWorld completionHandler:^(id result, NSError *error) {
            if (host == current && (error || ![result isEqual:@YES])) current.failure = 4;
        }];
    return 0;
}

// Only fixed graph controls are exposed. Blender never evaluates page-supplied code.
void cb_control(int command) {
    if (!host || host.view.hidden) return;
    [host.view callAsyncJavaScript:@"window.comfyBlenderControl?.(command)"
        arguments:@{@"command":@(command)} inFrame:nil
        inContentWorld:WKContentWorld.pageWorld completionHandler:nil];
}
