// Test-only helpers for our disposable foreground Blender process. Never packaged.
#import <AppKit/AppKit.h>
#import <WebKit/WebKit.h>

static WKWebView *probe(int number) {
    for (NSView *v in [NSApp windowWithWindowNumber:number].contentView.subviews)
        if ([v isKindOfClass:WKWebView.class]) return (WKWebView *)v;
    return nil;
}

static NSString *answer;
void probeJS(int number, const char *js) {
    answer = nil;
    [probe(number) evaluateJavaScript:[NSString stringWithUTF8String:js]
        completionHandler:^(id result, NSError *error) {
            answer = error ? error.description : [result description];
        }];
}
const char *probeResult(void) { return answer.UTF8String; }

void probeClick(int number, double x, double y) {
    WKWebView *v = probe(number);
    NSPoint p = [v convertPoint:NSMakePoint(x*v.bounds.size.width, (v.flipped ? y : 1-y)*v.bounds.size.height) toView:nil];
    for (NSNumber *type in @[@(NSEventTypeLeftMouseDown),@(NSEventTypeLeftMouseUp)]) {
        [v.window sendEvent:[NSEvent mouseEventWithType:type.integerValue location:p modifierFlags:0
            timestamp:NSProcessInfo.processInfo.systemUptime windowNumber:number context:nil
            eventNumber:1 clickCount:1 pressure:1]];
    }
}

void probeKey(int number) {
    for (NSNumber *type in @[@(NSEventTypeKeyDown),@(NSEventTypeKeyUp)]) {
        [NSApp sendEvent:[NSEvent keyEventWithType:type.integerValue location:NSZeroPoint modifierFlags:0
            timestamp:NSProcessInfo.processInfo.systemUptime windowNumber:number context:nil
            characters:@"g" charactersIgnoringModifiers:@"g" isARepeat:NO keyCode:5]];
    }
}
