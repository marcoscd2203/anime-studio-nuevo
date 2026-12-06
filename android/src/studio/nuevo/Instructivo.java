package studio.nuevo;

import android.content.Context;
import android.app.Dialog;
import android.content.Intent;
import android.net.Uri;
import android.view.KeyEvent;
import android.view.Window;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

/** Instructivo empaquetado en la APK (assets/instructivo.html), a pantalla completa y sin red. */
final class Instructivo {
    private Instructivo() { }

    static void abrir(Context a, String seccion) {
        Dialog d = new Dialog(a, android.R.style.Theme_DeviceDefault_NoActionBar);
        d.requestWindowFeature(Window.FEATURE_NO_TITLE);
        WebView w = new WebView(a);
        w.setBackgroundColor(0xFF0F1020);
        WebSettings s = w.getSettings();
        s.setJavaScriptEnabled(true);
        s.setAllowFileAccess(true);
        s.setBuiltInZoomControls(true);
        s.setDisplayZoomControls(false);
        w.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                Uri u = r.getUrl();
                if ("file".equals(u.getScheme())) return false;
                try { a.startActivity(new Intent(Intent.ACTION_VIEW, u).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)); } catch (Exception ignored) { }
                return true;
            }
        });
        d.setOnKeyListener((dialog, code, ev) -> {
            if (code == KeyEvent.KEYCODE_BACK && ev.getAction() == KeyEvent.ACTION_UP && w.canGoBack()) {
                w.goBack();
                return true;
            }
            return false;
        });
        d.setOnDismissListener(x -> w.destroy());
        d.setContentView(w);
        w.loadUrl("file:///android_asset/instructivo.html" + (seccion == null || seccion.isEmpty() ? "" : "#" + seccion));
        d.show();
    }
}
