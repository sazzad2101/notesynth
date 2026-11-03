/* NoteSynth service worker (29 Oct 2026): shows push notifications ("Live questions started") and opens
   the right page when one is clicked. It caches nothing and never touches the app's pages. */
self.addEventListener("install", function () { self.skipWaiting(); });
self.addEventListener("activate", function (e) { e.waitUntil(self.clients.claim()); });

self.addEventListener("push", function (e) {
  var d = {};
  try { d = e.data ? e.data.json() : {}; } catch (err) { d = {body: e.data ? e.data.text() : ""}; }
  e.waitUntil(self.registration.showNotification(d.title || "NoteSynth", {
    body: d.body || "",
    tag: d.tag || "notesynth",           // a second "started" for the same class replaces the first
    renotify: true,
    icon: "/app/static/notesynth-icon.png",
    badge: "/app/static/notesynth-icon.png",
    data: {url: d.url || "/"}
  }));
});

self.addEventListener("notificationclick", function (e) {
  e.notification.close();
  var url = (e.notification.data && e.notification.data.url) || "/";
  e.waitUntil(self.clients.matchAll({type: "window", includeUncontrolled: true}).then(function (list) {
    for (var i = 0; i < list.length; i++) {               // NoteSynth already open: go there
      var c = list[i];
      if (new URL(c.url).origin === new URL(url, self.location.origin).origin && "navigate" in c) {
        return c.navigate(url).then(function (w) { return (w || c).focus(); });
      }
    }
    return self.clients.openWindow(url);
  }));
});
