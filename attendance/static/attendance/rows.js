// A row's Save button is clickable only while its times differ from what the page loaded.
// Without JavaScript the buttons simply stay clickable.
function refreshSaveButtons() {
  document.querySelectorAll("form[data-row]").forEach(function (form) {
    var changed = Array.from(form.elements).some(function (field) {
      return field.classList.contains("time") && field.value.trim() !== field.defaultValue;
    });
    form.querySelector("button").disabled = !changed;
    form.closest("tr").classList.toggle("unsaved", changed);
  });
}
// Same rule the server applies, so a typo is shown under its row without reloading the page.
var TIME = /^([01]?\d|2[0-3]):([0-5]\d)$/;
function checkRow(form) {
  var row = form.closest("tr"), bad = null, minutes = [], shown = [];
  Array.from(form.elements).forEach(function (field) {
    if (!field.classList.contains("time")) return;
    var value = field.value.trim(), wrong = value !== "" && !TIME.test(value);
    field.setAttribute("aria-invalid", wrong);
    if (wrong) bad = "'" + value + "' is not a time. Use 24-hour H:MM, like 9:14 or 18:45.";
    var parts = TIME.exec(value);
    minutes.push(parts ? Number(parts[1]) * 60 + Number(parts[2]) : null);
    shown.push(value);
  });
  // Clock-out has to be after clock-in (the same rule the server applies).
  if (bad === null && minutes.length === 2 && minutes[0] !== null && minutes[1] !== null && minutes[1] <= minutes[0]) {
    bad = "Clock-out " + shown[1] + " is not after clock-in " + shown[0] + ". Overtime into the next day is not allowed.";
    var later = minutes[1] + 720;
    if (minutes[1] < 720 && later > minutes[0]) {
      bad += " Times are 24-hour: for the afternoon, type " + Math.floor(later / 60) + ":" + ("0" + (later % 60)).slice(-2) + ".";
    }
  }
  var note = row.nextElementSibling;
  if (note && note.classList.contains("row-note")) note.remove();
  if (bad === null) return true;
  note = document.createElement("tr");
  note.className = "row-note";
  var cell = note.appendChild(document.createElement("td"));
  cell.colSpan = row.cells.length;
  var message = cell.appendChild(document.createElement("div"));
  message.className = "msg error";
  message.setAttribute("role", "alert");
  message.textContent = bad;
  row.after(note);
  return false;
}
document.addEventListener("change", function (event) {
  if (event.target.form && event.target.form.hasAttribute("data-row")) checkRow(event.target.form);
});
// Saving a row reloads the page, so remember what was typed (and not saved) in the other rows.
var KEPT = "kami-unsaved";
function keepOtherRows(savingForm) {
  var kept = {};
  document.querySelectorAll("form[data-row]").forEach(function (form) {
    if (form === savingForm) return;
    Array.from(form.elements).forEach(function (field) {
      if (field.classList.contains("time") && field.value !== field.defaultValue) {
        kept[field.name] = [field.defaultValue, field.value];
      }
    });
  });
  try { sessionStorage.setItem(KEPT, JSON.stringify(kept)); } catch (error) { /* storage blocked */ }
}
function restoreOtherRows() {
  var kept = {};
  try {
    kept = JSON.parse(sessionStorage.getItem(KEPT)) || {};
    sessionStorage.removeItem(KEPT);
  } catch (error) { return; }
  document.querySelectorAll("form[data-row]").forEach(function (form) {
    Array.from(form.elements).forEach(function (field) {
      var entry = kept[field.name];
      // Only if the saved time under it is still the one that was typed over.
      if (entry && field.defaultValue === entry[0]) field.value = entry[1];
    });
  });
}
document.addEventListener("submit", function (event) {
  if (!event.target.hasAttribute("data-row")) return;
  if (!checkRow(event.target)) event.preventDefault();
  else keepOtherRows(event.target);
});
document.addEventListener("input", refreshSaveButtons);
window.addEventListener("pageshow", refreshSaveButtons); // also after Back restores typed values
restoreOtherRows();
refreshSaveButtons();
