/**
 * Admin attendance add: 12-hour check-in / check-out inputs.
 */
(function () {
  "use strict";

  var DEFAULT_CHECK_IN = "09:30";
  var WORK_HOURS = 9;

  function pad2(n) {
    return String(n).padStart(2, "0");
  }

  function parseTime24(timeStr) {
    if (!timeStr || timeStr.indexOf(":") === -1) return null;
    var parts = timeStr.split(":");
    var h = parseInt(parts[0], 10);
    var m = parseInt(parts[1], 10);
    if (isNaN(h) || isNaN(m)) return null;
    return { h: h, m: m };
  }

  function to12HourDisplay(time24) {
    var t = parseTime24(time24);
    if (!t) return "";
    var h = t.h;
    var ampm = h >= 12 ? "PM" : "AM";
    var h12 = h % 12;
    if (h12 === 0) h12 = 12;
    return h12 + ":" + pad2(t.m) + " " + ampm;
  }

  function addHoursToTime(timeStr, hours) {
    var t = parseTime24(timeStr);
    if (!t) return "";
    var totalMins = t.h * 60 + t.m + hours * 60;
    var dayMins = 24 * 60;
    totalMins = ((totalMins % dayMins) + dayMins) % dayMins;
    return pad2(Math.floor(totalMins / 60)) + ":" + pad2(totalMins % 60);
  }

  function parse12hTo24(str) {
    if (!str) return "";
    var raw = str.trim().toUpperCase().replace(/\s+/g, " ");
    var match = raw.match(/^(\d{1,2}):(\d{2})\s*(AM|PM)$/);
    if (match) {
      var h = parseInt(match[1], 10);
      var m = parseInt(match[2], 10);
      if (m > 59 || h < 1 || h > 12) return "";
      if (match[3] === "AM") {
        if (h === 12) h = 0;
      } else if (h !== 12) {
        h += 12;
      }
      return pad2(h) + ":" + pad2(m);
    }
    match = raw.match(/^(\d{1,2}):(\d{2})$/);
    if (match) {
      var h24 = parseInt(match[1], 10);
      var m24 = parseInt(match[2], 10);
      if (h24 <= 23 && m24 <= 59) {
        return pad2(h24) + ":" + pad2(m24);
      }
    }
    return "";
  }

  function syncTimeDisplayFromHidden(fieldId) {
    var hidden = document.getElementById(fieldId);
    var display = document.getElementById(fieldId + "_display");
    if (hidden && display) {
      display.value = hidden.value ? to12HourDisplay(hidden.value) : "";
    }
  }

  function syncTimeHiddenFromDisplay(fieldId) {
    var hidden = document.getElementById(fieldId);
    var display = document.getElementById(fieldId + "_display");
    if (!hidden || !display) return false;
    if (!display.value.trim()) {
      hidden.value = "";
      return true;
    }
    var parsed = parse12hTo24(display.value);
    if (parsed) {
      hidden.value = parsed;
      display.value = to12HourDisplay(parsed);
      return true;
    }
    return false;
  }

  function initAttendanceCheckInOut() {
    var checkInHidden = document.getElementById("check_in");
    var checkOutHidden = document.getElementById("check_out");
    var checkInDisplay = document.getElementById("check_in_display");
    var checkOutDisplay = document.getElementById("check_out_display");
    if (!checkInHidden || !checkOutHidden || !checkInDisplay || !checkOutDisplay) {
      return;
    }

    var checkOutEditedManually = false;

    if (!checkInHidden.value) checkInHidden.value = DEFAULT_CHECK_IN;
    if (!checkOutHidden.value) {
      checkOutHidden.value = addHoursToTime(checkInHidden.value, WORK_HOURS);
    }

    syncTimeDisplayFromHidden("check_in");
    syncTimeDisplayFromHidden("check_out");

    function onCheckInChange() {
      syncTimeHiddenFromDisplay("check_in");
      if (!checkOutEditedManually && checkInHidden.value) {
        checkOutHidden.value = addHoursToTime(checkInHidden.value, WORK_HOURS);
        syncTimeDisplayFromHidden("check_out");
      }
    }

    function onCheckOutChange() {
      if (!checkOutDisplay.value.trim()) {
        checkOutHidden.value = "";
        return;
      }
      syncTimeHiddenFromDisplay("check_out");
      checkOutEditedManually = true;
    }

    checkInDisplay.addEventListener("change", onCheckInChange);
    checkInDisplay.addEventListener("blur", onCheckInChange);
    checkOutDisplay.addEventListener("change", onCheckOutChange);
    checkOutDisplay.addEventListener("blur", onCheckOutChange);

    var form = checkInHidden.closest("form");
    if (form) {
      form.addEventListener("submit", function (e) {
        var okIn = syncTimeHiddenFromDisplay("check_in");
        var okOut = true;
        if (checkOutDisplay.value.trim()) {
          okOut = syncTimeHiddenFromDisplay("check_out");
        } else {
          checkOutHidden.value = "";
        }
        if (!okIn || !okOut) {
          e.preventDefault();
          alert("Please enter check-in time like 09:30 AM. Check-out: 06:30 PM or leave empty.");
        }
      });
    }
  }

  document.addEventListener("DOMContentLoaded", function () {
    if (document.getElementById("attendance-add-page")) {
      initAttendanceCheckInOut();
    }
  });
})();
