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
