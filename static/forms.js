/* SAVE-button gating (spec: SAVE greyed out until the mandatory fields are
   complete) and the live "Already used" check on the price-list Menuref. */

document.addEventListener("DOMContentLoaded", function () {
  var form = document.querySelector("form[data-require]");
  if (!form) return;

  var names = form.dataset.require.split(",");
  var fields = names.map(function (n) { return form.elements[n]; })
                    .filter(Boolean);
  var save = form.querySelector(".btn-save");
  var menurefTaken = false;

  function update() {
    var complete = fields.every(function (f) {
      return f.value.trim() !== "";
    });
    save.disabled = !complete || menurefTaken;
  }

  fields.forEach(function (f) {
    f.addEventListener("input", update);
  });
  update();

  /* Menuref uniqueness: ask the server as the user types. */
  var checkUrl = form.dataset.menurefCheck;
  var refField = form.elements["menuref"];
  if (checkUrl && refField) {
    var warn = form.querySelector(".hint-menuref");
    var timer = null;
    refField.addEventListener("input", function () {
      clearTimeout(timer);
      timer = setTimeout(function () {
        var ref = refField.value.trim();
        if (!ref) { menurefTaken = false; warn.hidden = true; update(); return; }
        var q = "?ref=" + encodeURIComponent(ref) +
                "&exclude=" + encodeURIComponent(form.dataset.menurefExclude || "");
        fetch(checkUrl + q)
          .then(function (r) { return r.json(); })
          .then(function (d) {
            menurefTaken = !!d.exists;
            warn.hidden = !menurefTaken;
            update();
          })
          .catch(function () { /* offline check failure: server still validates */ });
      }, 250);
    });
  }
});

/* Price-list form extras: category drives default UOM + levy; the KES
   price box mirrors List price x rate (display only - server recomputes). */
document.addEventListener("DOMContentLoaded", function () {
  var form = document.querySelector("form[data-uom-map]");
  if (!form) return;
  var uomMap = JSON.parse(form.dataset.uomMap || "{}");
  var levyMap = JSON.parse(form.dataset.levyMap || "{}");
  var rateMap = JSON.parse(form.dataset.rateMap || "{}");
  var cat = form.elements["category_id"];
  var uom = form.elements["unit_of_measure"];
  var levy = form.elements["tourism_levy_applicable"];
  var price = form.elements["price"];
  var curSel = form.elements["currency"];
  var kesBox = document.getElementById("kes_price_shown");

  if (cat) cat.addEventListener("change", function () {
    if (uom && uomMap[cat.value]) uom.value = uomMap[cat.value];
    if (levy && levyMap[cat.value]) levy.value = levyMap[cat.value];
  });

  function showKes() {
    if (!kesBox || !price || !curSel) return;
    var p = parseInt(price.value, 10);
    if (isNaN(p)) { kesBox.value = ""; return; }
    var rate = rateMap[curSel.value];   // KES per unit
    kesBox.value = rate ? Math.round(p * rate).toLocaleString() + "/-" : "?";
  }
  if (price) price.addEventListener("input", showKes);
  if (curSel) curSel.addEventListener("change", showKes);
  showKes();
});
