// Cloudflare Turnstile widget for the NoteSynth robot check (index.html loads this when CAPTCHA_PROVIDER=turnstile).
(function () {
  var C = window.NS_CAPTCHA, a = C.args;
  window.nsTurnstileReady = function () {
    try {
      window.turnstile.render(C.el, {
        sitekey: a.site_key, theme: "auto", action: a.action || "",
        callback: function (t) { C.token(t); },
        "expired-callback": function () { C.token(""); },
        "error-callback": function () { C.token(""); }
      });
    } catch (err) { C.error(); }
    setTimeout(C.height, 300); setTimeout(C.height, 1500);
  };
  C.loadScript("https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit&onload=nsTurnstileReady");
})();
