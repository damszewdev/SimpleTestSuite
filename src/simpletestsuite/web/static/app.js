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
    var rows = Array.prototype.slice.call(form.querySelectorAll("[data-picker-row]"));
    var boxes = Array.prototype.slice.call(form.querySelectorAll('input[name="question_ids"]'));
    var count = document.getElementById("selected-count");
    var all = document.getElementById("select-all");
    var none = document.getElementById("select-none");
    var search = document.getElementById("picker-search");
    var category = document.getElementById("picker-category");
    var topic = document.getElementById("picker-topic");
    var randomCount = document.getElementById("picker-count");
    var randomButton = document.getElementById("picker-random");
    var visibleLabel = document.getElementById("picker-visible");
    if (!boxes.length) return;

    function visibleRows() {
      return rows.filter(function (row) { return row.style.display !== "none"; });
    }

    function update() {
      var selected = boxes.filter(function (box) { return box.checked; }).length;
      if (count) count.textContent = "(wybrano: " + selected + ")";
      if (visibleLabel) {
        visibleLabel.textContent = "widoczne: " + visibleRows().length + " z " + rows.length;
      }
    }

    function applyFilter() {
      var needle = search ? search.value.trim().toLowerCase() : "";
      var wantedCategory = category ? category.value : "";
      var wantedTopic = topic ? topic.value : "";
      rows.forEach(function (row) {
        var text = (row.getAttribute("data-text") || "").toLowerCase();
        var tags = (row.getAttribute("data-tags") || "").split("|");
        var matches = (!needle || text.indexOf(needle) !== -1)
          && (!wantedCategory || row.getAttribute("data-category") === wantedCategory)
          && (!wantedTopic || tags.indexOf(wantedTopic) !== -1);
        row.style.display = matches ? "" : "none";
      });
      update();
    }

    boxes.forEach(function (box) { box.addEventListener("change", update); });
    if (all) all.addEventListener("click", function () {
      visibleRows().forEach(function (row) {
        var box = row.querySelector('input[name="question_ids"]');
        if (box) box.checked = true;
      });
      update();
    });
    if (none) none.addEventListener("click", function () {
      boxes.forEach(function (box) { box.checked = false; });
      update();
    });
    if (search) search.addEventListener("input", applyFilter);
    if (category) category.addEventListener("change", applyFilter);
    if (topic) topic.addEventListener("change", applyFilter);
    if (randomButton) randomButton.addEventListener("click", function () {
      var pool = visibleRows().slice();
      for (var i = pool.length - 1; i > 0; i--) {
        var j = Math.floor(Math.random() * (i + 1));
        var swap = pool[i]; pool[i] = pool[j]; pool[j] = swap;
      }
      var wanted = randomCount ? Math.max(1, parseInt(randomCount.value, 10) || 1) : 5;
      boxes.forEach(function (box) { box.checked = false; });
      pool.slice(0, Math.min(wanted, pool.length)).forEach(function (row) {
        var box = row.querySelector('input[name="question_ids"]');
        if (box) box.checked = true;
      });
      update();
    });
    applyFilter();
  };

  window.initTemplatePreview = function () {
    var button = document.getElementById("refresh-preview");
    var form = document.getElementById("template-form");
    var testImage = document.getElementById("preview-test");
    var answerImage = document.getElementById("preview-answer");
    var status = document.getElementById("preview-status");
    if (!button || !form) return;

    var timer = null;
    var generation = 0;
    var running = false;
    var dirty = false;

    function setStatus(text) {
      if (status) status.textContent = text;
    }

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

    function render(target, image, current) {
      var data = new FormData(form);
      var id = button.getAttribute("data-template");
      return fetch("/templates/" + id + "/preview.png?target=" + target, {
        method: "POST",
        body: data
      }).then(function (response) {
        if (!response.ok) throw new Error(response.statusText || ("HTTP " + response.status));
        return response.blob();
      }).then(function (blob) {
        if (current === generation) setImage(image, blob);
      });
    }

    function refresh() {
      if (running) {
        dirty = true;
        return;
      }
      running = true;
      generation += 1;
      var current = generation;
      button.disabled = true;
      button.textContent = "Rysuję…";
      setStatus("Aktualizuję podgląd…");
      Promise.all([
        render("test", testImage, current),
        render("answer", answerImage, current)
      ]).then(function () {
        if (current === generation) {
          var now = new Date();
          setStatus("Podgląd zaktualizowany " + now.toLocaleTimeString());
        }
      }).catch(function (error) {
        if (current === generation) setStatus("Błąd podglądu: " + error.message);
      }).finally(function () {
        button.disabled = false;
        button.textContent = "Odśwież podgląd";
        running = false;
        if (dirty) {
          dirty = false;
          schedule();
        }
      });
    }

    function schedule() {
      if (timer) clearTimeout(timer);
      timer = setTimeout(function () {
        timer = null;
        refresh();
      }, 650);
    }

    button.addEventListener("click", function () {
      if (timer) clearTimeout(timer);
      timer = null;
      refresh();
    });
    form.addEventListener("input", schedule);
    form.addEventListener("change", schedule);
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

  function initTagInputs() {
    document.querySelectorAll("[data-tag-field]").forEach(function (field) {
      var single = field.getAttribute("data-tag-single") === "true";
      var hidden = field.querySelector('input[type="hidden"]');
      var text = field.querySelector("[data-tag-text]");
      var add = field.querySelector("[data-tag-add]");
      var list = field.querySelector("[data-tag-list]");
      if (!hidden || !text || !add || !list) return;

      function values() {
        return hidden.value.split(",").map(function (value) {
          return value.trim();
        }).filter(Boolean);
      }

      function render() {
        list.innerHTML = "";
        values().forEach(function (value) {
          var pill = document.createElement("span");
          pill.className = "tag-pill";
          var label = document.createElement("span");
          label.textContent = value;
          var remove = document.createElement("button");
          remove.type = "button";
          remove.textContent = "×";
          remove.setAttribute("aria-label", "Usuń " + value);
          remove.addEventListener("click", function () {
            hidden.value = values().filter(function (item) {
              return item !== value;
            }).join(",");
            render();
          });
          pill.appendChild(label);
          pill.appendChild(remove);
          list.appendChild(pill);
        });
      }

      function commit() {
        var value = text.value.trim();
        if (!value) return;
        var current = values();
        if (single) {
          current = [value];
        } else if (current.indexOf(value) === -1) {
          current.push(value);
        }
        hidden.value = current.join(",");
        text.value = "";
        render();
        text.focus();
      }

      add.addEventListener("click", commit);
      text.addEventListener("keydown", function (event) {
        if (event.key === "Enter") {
          event.preventDefault();
          commit();
        }
      });
      render();
    });
  }

  function initTheme() {
    var root = document.documentElement;
    var button = document.getElementById("theme-toggle");
    if (!button) return;

    function apply(theme) {
      if (theme === "dark" || theme === "light") {
        root.dataset.theme = theme;
      } else {
        delete root.dataset.theme;
      }
      var dark = root.dataset.theme === "dark";
      button.textContent = dark ? "☀" : "◐";
      button.setAttribute("aria-pressed", dark ? "true" : "false");
      button.setAttribute("title", dark ? "Tryb jasny" : "Tryb ciemny");
      button.setAttribute("aria-label", dark ? "Przełącz tryb jasny" : "Przełącz tryb ciemny");
    }

    apply(root.dataset.theme);
    button.addEventListener("click", function () {
      var next = root.dataset.theme === "dark" ? "light" : "dark";
      try {
        localStorage.setItem("sts-theme", next);
      } catch (e) {}
      apply(next);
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
    initTagInputs();
    initTheme();
    initMobileNav();
    initVariables();
    if (document.getElementById("selected-count")) window.initExamPicker();
  });
})();
