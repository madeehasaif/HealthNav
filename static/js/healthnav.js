// HealthNav: tiny, dependency-free UI helpers.
(function () {
  var $ = function (s, r) { return (r || document).querySelector(s); };

  // Public site mobile menu
  var toggle = $("#navToggle"), nav = $("#mainNav");
  if (toggle && nav) {
    toggle.addEventListener("click", function () {
      var open = nav.classList.toggle("open");
      toggle.setAttribute("aria-expanded", open);
    });
  }

  // Dashboard sidebar (mobile)
  var menuBtn = $("#menuBtn"), sidebar = $("#sidebar"), scrim = $("#scrim");
  function setSidebar(open) {
    if (!sidebar) return;
    sidebar.classList.toggle("open", open);
    scrim.classList.toggle("open", open);
    menuBtn.setAttribute("aria-expanded", open);
  }
  if (menuBtn && sidebar) {
    menuBtn.addEventListener("click", function () { setSidebar(!sidebar.classList.contains("open")); });
    scrim.addEventListener("click", function () { setSidebar(false); });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape") setSidebar(false); });
  }

  // Dismiss flash messages
  document.addEventListener("click", function (e) {
    var btn = e.target.closest("[data-dismiss]");
    if (btn) btn.parentElement.remove();
    var confirmBtn = e.target.closest("[data-confirm]");
    if (confirmBtn && !window.confirm(confirmBtn.getAttribute("data-confirm"))) e.preventDefault();
  });

  // Prevent double submits
  document.querySelectorAll("form").forEach(function (f) {
    f.addEventListener("submit", function () {
      var b = f.querySelector("button[type=submit]:not([data-keep])");
      if (b && f.checkValidity()) { setTimeout(function () { b.disabled = true; }, 0); }
    });
  });

  // Auto-submit filter selects
  document.querySelectorAll("select[data-autosubmit]").forEach(function (s) {
    s.addEventListener("change", function () { s.form.submit(); });
  });
})();

// Show / hide password: adds an eye toggle to every password field on the site (login, registration,
// password reset, admin change-password...). Each field toggles independently. The value is never read,
// copied, stored or logged: only the input's type attribute is switched between "password" and "text".
(function () {
  var SVG = '<svg class="pw-ic" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">';
  var EYE = SVG + '<path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/></svg>';
  var EYE_OFF = SVG + '<path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24"/><line x1="1" y1="1" x2="23" y2="23"/></svg>';
  var revealed = [];

  function setState(input, btn, show) {
    var focused = document.activeElement === input, start, end;
    if (focused) { try { start = input.selectionStart; end = input.selectionEnd; } catch (e) {} }
    input.type = show ? "text" : "password";
    if (show) { input.setAttribute("spellcheck", "false"); input.setAttribute("autocapitalize", "off"); input.setAttribute("autocorrect", "off"); }
    else { input.removeAttribute("spellcheck"); input.removeAttribute("autocapitalize"); input.removeAttribute("autocorrect"); }
    btn.innerHTML = show ? EYE_OFF : EYE;
    btn.setAttribute("aria-label", show ? "Hide password" : "Show password");
    btn.title = show ? "Hide password" : "Show password";
    btn.classList.toggle("is-on", show);
    if (focused && start !== undefined) { try { input.setSelectionRange(start, end); } catch (e) {} }
    var i = revealed.indexOf(input);
    if (show && i < 0) revealed.push(input);
    if (!show && i >= 0) revealed.splice(i, 1);
  }

  function enhance(input) {
    if (input.hasAttribute("data-pw-toggle") || !input.parentNode) return;
    input.setAttribute("data-pw-toggle", "1");
    var host = input.parentNode;
    if (!host.classList.contains("input-icon")) {      // login pages already have an .input-icon wrapper
      var wrap = document.createElement("div");
      wrap.className = "pw-wrap";
      host.insertBefore(wrap, input);
      wrap.appendChild(input);
      host = wrap;
    }
    host.classList.add("has-pw-toggle");
    var btn = document.createElement("button");
    btn.type = "button";                               // never submits the form
    btn.className = "pw-toggle";
    if (input.id) btn.setAttribute("aria-controls", input.id);
    btn.addEventListener("mousedown", function (e) { e.preventDefault(); });  // keep focus/caret in the input
    btn.addEventListener("click", function () { setState(input, btn, input.type === "password"); });
    host.appendChild(btn);
    setState(input, btn, false);
    input._pwBtn = btn;
  }

  function hideAll() {
    revealed.slice().forEach(function (input) { setState(input, input._pwBtn, false); });
  }

  function init() {
    document.querySelectorAll("input[type=password]").forEach(enhance);
    // Hide again when a form is submitted and when the page is restored from the back/forward cache.
    document.addEventListener("submit", hideAll, true);
    window.addEventListener("pageshow", function (e) { if (e.persisted) hideAll(); });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init); else init();
})();
