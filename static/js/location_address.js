(function (window) {
  "use strict";

  var cache = {};

  function resolveAddress(lat, lng) {
    var key = String(lat) + "," + String(lng);
    if (cache[key]) {
      return Promise.resolve(cache[key]);
    }
    return fetch(
      "/reverse_geocode/?lat=" + encodeURIComponent(lat) + "&lng=" + encodeURIComponent(lng),
      { headers: { Accept: "application/json" } }
    )
      .then(function (response) {
        return response.json();
      })
      .then(function (data) {
        var address = (data && data.address) || "-";
        cache[key] = address;
        return address;
      });
  }

  function fillAddressCells() {
    var cells = document.querySelectorAll(".hrms-location-address[data-lat][data-lng]");
    var queue = Array.prototype.slice.call(cells);

    function processNext() {
      if (!queue.length) {
        return;
      }
      var cell = queue.shift();
      var lat = cell.getAttribute("data-lat");
      var lng = cell.getAttribute("data-lng");
      if (!lat || !lng || lat === "0" || lng === "0") {
        cell.textContent = "-";
        processNext();
        return;
      }

      var key = lat + "," + lng;
      if (cache[key]) {
        cell.textContent = cache[key];
        processNext();
        return;
      }

      cell.textContent = "Loading place...";
      resolveAddress(lat, lng)
        .then(function (address) {
          cell.textContent = address;
        })
        .catch(function () {
          cell.textContent = lat + ", " + lng;
        })
        .finally(function () {
          setTimeout(processNext, 1100);
        });
    }

    processNext();
  }

  window.hrmsResolveAddress = resolveAddress;
  window.hrmsFillAddressCells = fillAddressCells;

  document.addEventListener("DOMContentLoaded", fillAddressCells);
})(window);
