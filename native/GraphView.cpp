// Windows x64. Blender's UI thread already pumps messages and initializes OLE.
// All callbacks stay on that thread. Never spin a nested loop waiting for WebView2.
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <WebView2.h>
#include <wchar.h>

#define API extern "C" __declspec(dllexport)

using EnvironmentReady = ICoreWebView2CreateCoreWebView2EnvironmentCompletedHandler;
using ControllerReady = ICoreWebView2CreateCoreWebView2ControllerCompletedHandler;
using Navigating = ICoreWebView2NavigationStartingEventHandler;
using Navigated = ICoreWebView2NavigationCompletedEventHandler;
using Popup = ICoreWebView2NewWindowRequestedEventHandler;
using Failed = ICoreWebView2ProcessFailedEventHandler;
using ScriptDone = ICoreWebView2ExecuteScriptCompletedHandler;

class Page;
static Page *current = nullptr;

// Each open retains its own COM callbacks. Late completions after close must
// never install a controller into a different edit or touch a destroyed HWND.
class Page final : public EnvironmentReady, public ControllerReady, public Navigating,
                   public Navigated, public Popup, public Failed, public ScriptDone {
    LONG references = 1;
    int originLength = 0;
    RECT previous{};
    POINT position{};
    bool shown = false;

public:
    HWND parent;
    wchar_t url[4096]{};
    ICoreWebView2Controller *controller = nullptr;
    ICoreWebView2 *web = nullptr;
    int failure = 0;
    bool parked = false;

    explicit Page(HWND window) : parent(window) {}

    static void *operator new(size_t n) noexcept { return HeapAlloc(GetProcessHeap(), 0, n); }
    static void operator delete(void *p) noexcept { HeapFree(GetProcessHeap(), 0, p); }

    ULONG STDMETHODCALLTYPE AddRef() override { return InterlockedIncrement(&references); }
    ULONG STDMETHODCALLTYPE Release() override {
        LONG remaining = InterlockedDecrement(&references);
        if (!remaining) delete this;
        return remaining;
    }
    HRESULT STDMETHODCALLTYPE QueryInterface(REFIID id, void **out) override {
        if (!out) return E_POINTER;
        *out = nullptr;
        if (id == IID_IUnknown || id == IID_ICoreWebView2CreateCoreWebView2EnvironmentCompletedHandler)
            *out = static_cast<EnvironmentReady *>(this);
        else if (id == IID_ICoreWebView2CreateCoreWebView2ControllerCompletedHandler)
            *out = static_cast<ControllerReady *>(this);
        else if (id == IID_ICoreWebView2NavigationStartingEventHandler)
            *out = static_cast<Navigating *>(this);
        else if (id == IID_ICoreWebView2NavigationCompletedEventHandler)
            *out = static_cast<Navigated *>(this);
        else if (id == IID_ICoreWebView2NewWindowRequestedEventHandler)
            *out = static_cast<Popup *>(this);
        else if (id == IID_ICoreWebView2ProcessFailedEventHandler)
            *out = static_cast<Failed *>(this);
        else if (id == IID_ICoreWebView2ExecuteScriptCompletedHandler)
            *out = static_cast<ScriptDone *>(this);
        else return E_NOINTERFACE;
        AddRef();
        return S_OK;
    }

    bool prepare(const char *address) {
        if (!MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, address, -1, url, 4096))
            return false;
        const wchar_t *host = wcsncmp(url, L"http://", 7) == 0 ? url + 7 :
                              wcsncmp(url, L"https://", 8) == 0 ? url + 8 : nullptr;
        if (!host) return false;
        const wchar_t *path = wcschr(host, L'/');
        if (!path) return false;
        const wchar_t *port = host + wcscspn(host, L":/");
        if (wcsncmp(host, L"[::1]", 5) == 0) port = host + 5;
        else if (port - host != 9 || (_wcsnicmp(host, L"localhost", 9) &&
                                      wcsncmp(host, L"127.0.0.1", 9))) return false;
        if (port != path && (*port != L':' || port + 1 >= path ||
            port + 1 + wcsspn(port + 1, L"0123456789") != path)) return false;
        // Include the first slash so another port or a hostname suffix cannot match.
        originLength = static_cast<int>(path - url + 1);
        return true;
    }

    HRESULT STDMETHODCALLTYPE Invoke(HRESULT hr, ICoreWebView2Environment *env) override {
        if (current != this) return S_OK;
        ICoreWebView2Environment10 *modern = nullptr;
        ICoreWebView2ControllerOptions *options = nullptr;
        if (FAILED(hr) || !env || !IsWindow(parent) ||
            FAILED(env->QueryInterface(IID_ICoreWebView2Environment10, (void **)&modern)) ||
            FAILED(modern->CreateCoreWebView2ControllerOptions(&options)) ||
            FAILED(options->put_IsInPrivateModeEnabled(TRUE)) ||
            FAILED(modern->CreateCoreWebView2ControllerWithOptions(parent, options, this)))
            failure = 5;
        if (options) options->Release();
        if (modern) modern->Release();
        return S_OK;
    }

    HRESULT STDMETHODCALLTYPE Invoke(HRESULT hr, ICoreWebView2Controller *result) override {
        if (current != this || !IsWindow(parent) || FAILED(hr) || !result) {
            if (result) result->Close();
            failure = 5;
            return S_OK;
        }
        controller = result;
        controller->AddRef();
        EventRegistrationToken token{};
        if (FAILED(controller->put_IsVisible(FALSE)) ||
            FAILED(controller->get_CoreWebView2(&web)) ||
            FAILED(web->add_NavigationStarting(this, &token)) ||
            FAILED(web->add_FrameNavigationStarting(this, &token)) ||
            FAILED(web->add_NavigationCompleted(this, &token)) ||
            FAILED(web->add_NewWindowRequested(this, &token)) ||
            FAILED(web->add_ProcessFailed(this, &token)) ||
            FAILED(web->Navigate(url))) failure = 2;
        controller->put_ZoomFactor(0.85);
        SecureZeroMemory(url + originLength, sizeof(url) - originLength * sizeof(wchar_t));
        return S_OK;
    }

    HRESULT STDMETHODCALLTYPE Invoke(ICoreWebView2 *, ICoreWebView2NavigationStartingEventArgs *args) override {
        LPWSTR uri = nullptr;
        bool allowed = current == this && SUCCEEDED(args->get_Uri(&uri)) && uri &&
                       !_wcsnicmp(uri, url, originLength);
        CoTaskMemFree(uri);
        return allowed ? S_OK : args->put_Cancel(TRUE);
    }
    HRESULT STDMETHODCALLTYPE Invoke(ICoreWebView2 *, ICoreWebView2NavigationCompletedEventArgs *args) override {
        BOOL ok = FALSE;
        COREWEBVIEW2_WEB_ERROR_STATUS status{};
        if (FAILED(args->get_IsSuccess(&ok)) || (!ok &&
            (FAILED(args->get_WebErrorStatus(&status)) || status != COREWEBVIEW2_WEB_ERROR_STATUS_OPERATION_CANCELED)))
            failure = 2;
        return S_OK;
    }
    HRESULT STDMETHODCALLTYPE Invoke(ICoreWebView2 *, ICoreWebView2NewWindowRequestedEventArgs *args) override {
        return args->put_Handled(TRUE);
    }
    HRESULT STDMETHODCALLTYPE Invoke(ICoreWebView2 *, ICoreWebView2ProcessFailedEventArgs *) override {
        failure = 3;
        return S_OK;
    }
    HRESULT STDMETHODCALLTYPE Invoke(HRESULT hr, LPCWSTR json) override {
        if (FAILED(hr) || !json || wcscmp(json, L"true")) failure = 4;
        return S_OK;
    }

    void blur() {
        if (IsChild(parent, GetFocus())) SetFocus(parent);
    }

    int frame(int x, int y, int w, int h, int width, int height) {
        if (failure || !controller) return failure; // Still creating the controller.
        RECT client{};
        if (!GetClientRect(parent, &client)) return 1;
        bool visible = w > 0 && h > 0 && width > 0 && height > 0 &&
                       client.right > 0 && client.bottom > 0 && !IsIconic(parent);
        if (visible) {
            // Blender uses bottom-left coordinates. WebView2 uses top-left
            // client pixels. Scale edges separately for fractional DPI.
            RECT bounds{MulDiv(x, client.right, width), MulDiv(height-y-h, client.bottom, height),
                        MulDiv(x+w, client.right, width), MulDiv(height-y, client.bottom, height)};
            if (!EqualRect(&bounds, &previous)) {
                if (FAILED(controller->put_Bounds(bounds))) return 1;
                previous = bounds;
            }
            POINT now{};
            if (ClientToScreen(parent, &now) && (position.x != now.x || position.y != now.y)) {
                controller->NotifyParentWindowPositionChanged();
                position = now;
            }
        }
        if (visible != shown) {
            if (!visible) blur();
            if (FAILED(controller->put_IsVisible(visible))) return 1;
            shown = visible;
        }
        return 0;
    }
};

API HWND cb_window() {
    HWND window = GetActiveWindow();
    return window && GetWindowThreadProcessId(window, nullptr) == GetCurrentThreadId()
               ? window : nullptr;
}

API void cb_close() {
    Page *page = current;
    if (!page) return;
    current = nullptr;
    page->blur();
    if (page->controller) {
        page->controller->Close();
        page->controller->Release();
    }
    if (page->web) page->web->Release();
    page->Release();
}

API int cb_open(HWND window, const char *address) {
    if (current || !window || !address ||
        GetWindowThreadProcessId(window, nullptr) != GetCurrentThreadId()) return 1;
    wchar_t data[32768];
    DWORD size = GetEnvironmentVariableW(L"LOCALAPPDATA", data, 32768);
    if (!size || size >= 32768 - 32) return 5;
    wcscpy(data + size, L"\\ComfyForBlender.WebView2");
    current = new Page(window);
    if (!current || !current->prepare(address)) {
        cb_close();
        return 1;
    }
    if (FAILED(CreateCoreWebView2EnvironmentWithOptions(nullptr, data, nullptr, current))) {
        cb_close();
        return 5;
    }
    return 0;
}

API int cb_frame(int x, int y, int w, int h, int width, int height) {
    return current ? current->frame(x, y, w, h, width, height) : 1;
}

API void cb_park() {
    if (!current || !current->web || current->parked) return;
    current->blur();
    current->parked = true;
    if (FAILED(current->web->ExecuteScript(L"document.body.inert = true", current)))
        current->failure = 4;
    current->frame(0, 0, 0, 0, 0, 0);
}

API int cb_resume(HWND window, const char *key) {
    if (!current || current->parent != window || !current->parked || !current->web ||
        current->failure || !key || strlen(key) != 43 ||
        strspn(key, "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-") != 43)
        return 1;
    wchar_t ticket[44], script[256];
    if (!MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, key, -1, ticket, 44)) return 1;
    swprintf(script, 256, L"document.body.inert=false;window.comfyBlenderResume?.('%ls')", ticket);
    current->parked = false;
    if (FAILED(current->web->ExecuteScript(script, current))) current->failure = 4;
    return 0;
}

API void cb_control(int command) {
    if (!current || !current->web || current->parked || command < 0 || command > 3) return;
    wchar_t script[64];
    swprintf(script, 64, L"window.comfyBlenderControl?.(%d)", command);
    if (FAILED(current->web->ExecuteScript(script, nullptr))) current->failure = 4;
}
