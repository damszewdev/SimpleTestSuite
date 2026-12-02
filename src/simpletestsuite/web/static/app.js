/* Small, dependency-free behaviours: confirmations, answer rows, pickers, preview. */
(function () {
  "use strict";

  function confirmForms() {
    document.querySelectorAll("form[data-confirm]").forEach(function (form) {
      form.addEventListener("submit", function (event) {
        if (!window.confirm(form.getAttribute("data-confirm") || "Czy na pewno?")) {
          event.preventDefault();
        }
      });
    });
  }

  function initAnswerRows() {
    var container = document.getElementById("answer-rows");
    var add = document.getElementById("add-answer");
    var template = document.getElementById("answer-row-template");
    if (!container || !add || !template) return;

    function renumber() {
      Array.prototype.forEach.call(container.querySelectorAll(".answer-row"), function (row, index) {
        var letter = row.querySelector(".answer-letter");
        var checkbox = row.querySelector('input[name="answer_correct"]');
        if (letter) letter.textContent = String.fromCharCode(65 + (index % 26));
        if (checkbox) checkbox.value = String(index);
      });
    }

    function bindRemove(row) {
      var button = row.querySelector(".remove-answer");
      if (!button) return;
      button.addEventListener("click", function () {
        if (container.querySelectorAll(".answer-row").length <= 2) return;
        row.remove();
        renumber();
      });
    }

    add.addEventListener("click", function () {
      var row = template.content.firstElementChild.cloneNode(true);
      container.appendChild(row);
      bindRemove(row);
      renumber();
      var input = row.querySelector('input[name="answer_text"]');
      if (input) input.focus();
    });

    Array.prototype.forEach.call(container.querySelectorAll(".answer-row"), bindRemove);
    renumber();
  }

  window.initExamPicker = function () {
    var form = document.querySelector('form[action*="/exams/"]');
    if (!form) form = document;
    var boxes = Array.prototype.slice.call(form.querySelectorAll('input[name="question_ids"]'));
    var count = document.getElementById("selected-count");
    var all = document.getElementById("select-all");
    var none = document.getElementById("select-none");
    if (!boxes.length) return;

    function update() {
      var selected = boxes.filter(function (box) { return box.checked; }).length;
      if (count) count.textContent = "(wybrano: " + selected + ")";
    }

    boxes.forEach(function (box) { box.addEventListener("change", update); });
    if (all) all.addEventListener("click", function () { boxes.forEach(function (b) { b.checked = true; }); update(); });
    if (none) none.addEventListener("click", function () { boxes.forEach(function (b) { b.checked = false; }); update(); });
    update();
  };

  window.initTemplatePreview = function () {
    var button = document.getElementById("refresh-preview");
    var form = document.getElementById("template-form");
    var testImage = document.getElementById("preview-test");
    var answerImage = document.getElementById("preview-answer");
    if (!button || !form) return;

    function setImage(image, blob) {
      if (!image) return;
      var previous = image.getAttribute("data-object-url");
      if (previous) URL.revokeObjectURL(previous);
      var url = URL.createObjectURL(blob);
      image.setAttribute("data-object-url", url);
      image.src = url;
      var link = image.closest("a");
      if (link) link.href = url;
    }

    function render(target, image) {
      var data = new FormData(form);
      var id = button.getAttribute("data-template");
      return fetch("/templates/" + id + "/preview.png?target=" + target, {
        method: "POST",
        body: data
      }).then(function (response) {
        if (!response.ok) throw new Error(response.statusText);
        return response.blob();
      }).then(function (blob) {
        setImage(image, blob);
      });
    }

    button.addEventListener("click", function () {
      button.disabled = true;
      button.textContent = "Rysuję…";
      Promise.all([render("test", testImage), render("answer", answerImage)])
        .catch(function (error) {
          window.alert("Nie udało się odświeżyć podglądu: " + error.message);
        })
        .finally(function () {
          button.disabled = false;
          button.textContent = "Odśwież podgląd";
        });
    });
  };

  function initVariables() {
    var lastField = null;
    var candidates = document.querySelectorAll("#template-form input[type='text'], #template-form input:not([type]), #template-form textarea");
    Array.prototype.forEach.call(candidates, function (field) {
      field.addEventListener("focus", function () { lastField = field; });
    });
    Array.prototype.forEach.call(document.querySelectorAll("[data-variable]"), function (button) {
      button.addEventListener("click", function () {
        var token = button.getAttribute("data-variable");
        var field = lastField || document.getElementById("header_title");
        if (!field) return;
        var start = field.selectionStart == null ? field.value.length : field.selectionStart;
        var end = field.selectionEnd == null ? field.value.length : field.selectionEnd;
        field.value = field.value.slice(0, start) + token + field.value.slice(end);
        field.selectionStart = field.selectionEnd = start + token.length;
        field.focus();
      });
    });
  }

  function initMobileNav() {
    var toggle = document.getElementById("nav-toggle");
    var nav = document.getElementById("main-nav");
    if (!toggle || !nav) return;
    toggle.addEventListener("click", function () {
      var open = nav.classList.toggle("open");
      toggle.setAttribute("aria-expanded", open ? "true" : "false");
      toggle.textContent = open ? "Zamknij" : "Menu";
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    confirmForms();
    initAnswerRows();
    initMobileNav();
    initVariables();
    if (document.getElementById("selected-count")) window.initExamPicker();
  });
})();
