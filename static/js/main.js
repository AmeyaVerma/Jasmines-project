// small helpers used across pages

// ---- script editor: word count + autosave ----
var body = document.getElementById("scriptBody");
if (body) {
  var countEl = document.getElementById("wordCount");
  var timeEl = document.getElementById("readTime");
  var stateEl = document.getElementById("saveState");
  var timer = null;

  function updateCount() {
    var words = body.value.trim().split(/\s+/).filter(function (w) { return w.length > 0; }).length;
    countEl.textContent = words + " words";
    // people speak roughly 150 words a minute on camera
    var secs = Math.round(words / 150 * 60);
    timeEl.textContent = secs < 60 ? secs + " sec to speak" : Math.floor(secs / 60) + " min " + (secs % 60) + " sec to speak";
  }

  function autosave() {
    stateEl.textContent = "saving...";
    fetch(body.dataset.autosave, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ body: body.value })
    }).then(function (r) {
      stateEl.textContent = r.ok ? "draft autosaved" : "could not autosave";
    }).catch(function () {
      stateEl.textContent = "offline, not saved";
    });
  }

  body.addEventListener("input", function () {
    updateCount();
    stateEl.textContent = "unsaved changes";
    clearTimeout(timer);
    timer = setTimeout(autosave, 3000);
  });
  updateCount();
}

// ---- moodboard tabs ----
document.querySelectorAll(".tab").forEach(function (tab) {
  tab.addEventListener("click", function () {
    document.querySelectorAll(".tab").forEach(function (t) { t.classList.remove("active"); });
    document.querySelectorAll(".tab-body").forEach(function (f) { f.classList.add("hidden"); });
    tab.classList.add("active");
    document.getElementById(tab.dataset.tab).classList.remove("hidden");
  });
});

// ---- invoice form: line items and totals ----
var itemsTable = document.getElementById("itemsTable");
if (itemsTable) {
  function money(n) {
    return n.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }

  function recalc() {
    var subtotal = 0;
    itemsTable.querySelectorAll(".item-row").forEach(function (row) {
      var qty = parseFloat(row.querySelector("[name=item_qty]").value) || 0;
      var rate = parseFloat(row.querySelector("[name=item_rate]").value) || 0;
      row.querySelector(".amt").textContent = money(qty * rate);
      subtotal += qty * rate;
    });
    var taxRate = parseFloat(document.getElementById("taxRate").value) || 0;
    var tax = subtotal * taxRate / 100;
    document.getElementById("subtotal").textContent = money(subtotal);
    document.getElementById("taxAmt").textContent = money(tax);
    document.getElementById("grandTotal").textContent = money(subtotal + tax);
  }

  document.getElementById("addRow").addEventListener("click", function () {
    var rows = itemsTable.querySelectorAll(".item-row");
    var copy = rows[rows.length - 1].cloneNode(true);
    copy.querySelectorAll("input").forEach(function (i) { i.value = i.name === "item_qty" ? "1" : ""; });
    itemsTable.querySelector("tbody").appendChild(copy);
    recalc();
  });

  itemsTable.addEventListener("click", function (e) {
    if (e.target.classList.contains("remove-row")) {
      if (itemsTable.querySelectorAll(".item-row").length > 1) {
        e.target.closest("tr").remove();
        recalc();
      }
    }
  });

  document.getElementById("invoiceForm").addEventListener("input", recalc);
  document.getElementById("taxRate").addEventListener("change", recalc);
  recalc();
}
