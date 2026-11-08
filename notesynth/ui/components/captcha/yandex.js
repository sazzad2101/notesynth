// Yandex SmartCaptcha widget for the NoteSynth robot check (index.html loads this when CAPTCHA_PROVIDER=yandex).
// To remove Yandex: delete this file and services/captcha_yandex.py (see that file).
(function () {
  var C = window.NS_CAPTCHA, a = C.args;
  window.nsYandexReady = function () {
    if (!window.smartCaptcha) { C.error(); return; }
    try {
      // Yandex's widget fills the width it's given; keep it Turnstile-sized (Turnstile is a fixed 300 px)
      C.el.style.width = "300px"; C.el.style.maxWidth = "100%";
      var id = window.smartCaptcha.render(C.el, {sitekey: a.site_key, hl: "en"});
      window.smartCaptcha.subscribe(id, "success", function (t) { C.token(t); });
      window.smartCaptcha.subscribe(id, "token-expired", function () { C.token(""); window.smartCaptcha.reset(id); });
      window.smartCaptcha.subscribe(id, "network-error", function () { C.token(""); });
    } catch (err) { C.error(); }
    setTimeout(C.height, 300); setTimeout(C.height, 1500);
  };
  C.loadScript("https://smartcaptcha.cloud.yandex.ru/captcha.js?render=onload&onload=nsYandexReady");
})();
