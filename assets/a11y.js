/* Keyboard accessibility helper for clickable role="button" cards (WCAG 2.1.1) */
document.addEventListener("keydown", function (event) {
    if (event.key !== "Enter" && event.key !== " ") {
        return;
    }
    var target = event.target;
    if (target && target.getAttribute && target.getAttribute("role") === "button" && target.tabIndex >= 0) {
        if (target.tagName !== "BUTTON" && target.tagName !== "A" && target.tagName !== "INPUT") {
            event.preventDefault();
            target.click();
        }
    }
});

/* Fix broken ARIA references emitted by Dash Bootstrap Components Tabs (WCAG 4.1.2) */
(function () {
    var observerActive = false;

    function fixBrokenAria() {
        var tabContent = document.getElementById("tab-content");

        // 1. Point tab buttons whose aria-controls references a missing pane ID to #tab-content (or drop it)
        var tabs = document.querySelectorAll('[role="tab"][aria-controls]');
        for (var i = 0; i < tabs.length; i++) {
            var tab = tabs[i];
            var ac = tab.getAttribute("aria-controls");
            if (ac && !document.getElementById(ac)) {
                if (tabContent) {
                    if (ac !== "tab-content") {
                        tab.setAttribute("aria-controls", "tab-content");
                    }
                } else {
                    tab.removeAttribute("aria-controls");
                }
            }
        }

        // 2. Neutralise empty dbc.Tabs panes when content is rendered externally into #tab-content
        var panes = document.querySelectorAll('.tab-pane[role="tabpanel"]');
        for (var j = 0; j < panes.length; j++) {
            var pane = panes[j];
            if (pane.children.length === 0 && (pane.textContent || "").trim() === "") {
                pane.removeAttribute("role");
                pane.removeAttribute("aria-labelledby");
                if (pane.getAttribute("aria-hidden") !== "true") {
                    pane.setAttribute("aria-hidden", "true");
                }
            }
        }

        // 3. Filter dangling IDs from aria-labelledby and aria-describedby
        var attrs = ["aria-labelledby", "aria-describedby"];
        for (var a = 0; a < attrs.length; a++) {
            var attr = attrs[a];
            var els = document.querySelectorAll("[" + attr + "]");
            for (var k = 0; k < els.length; k++) {
                var el = els[k];
                var raw = el.getAttribute(attr);
                if (!raw) {
                    continue;
                }
                var ids = raw.trim().split(/\s+/);
                var valid = [];
                for (var m = 0; m < ids.length; m++) {
                    if (ids[m] && document.getElementById(ids[m])) {
                        valid.push(ids[m]);
                    }
                }
                if (valid.length === 0) {
                    el.removeAttribute(attr);
                } else {
                    var next = valid.join(" ");
                    if (next !== raw) {
                        el.setAttribute(attr, next);
                    }
                }
            }
        }
    }

    function startObserver() {
        if (observerActive || !document.body || typeof MutationObserver === "undefined") {
            return;
        }
        observerActive = true;
        var scheduled = false;
        var observer = new MutationObserver(function () {
            if (scheduled) {
                return;
            }
            scheduled = true;
            setTimeout(function () {
                scheduled = false;
                fixBrokenAria();
            }, 0);
        });
        observer.observe(document.body, {
            childList: true,
            subtree: true,
            attributes: true,
            attributeFilter: ["aria-controls", "aria-labelledby", "aria-describedby"]
        });
    }

    fixBrokenAria();
    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", function () {
            fixBrokenAria();
            startObserver();
        });
    } else {
        startObserver();
    }
})();
