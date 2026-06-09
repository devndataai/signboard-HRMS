/**
 * Employee add/edit: simple time inputs and editable CTC payslip rows.
 */
(function () {
  "use strict";

  var DEFAULT_CHECK_IN = "09:30";
  var WORK_HOURS = 9;
  var MONTHLY_WORKING_DAYS = 26;
  var CONVEYANCE = 1600;
  var MEDICAL = 1250;

  /** Payslip rows generated from CTC — replaced on recalc, not duplicated. */
  var STANDARD_CTC_ITEM_NAMES = {
    HRA: true,
    "Conveyance Allowance": true,
    "Medical Allowance": true,
    "Special Allowance": true,
    PF: true,
    PT: true,
    TDS: true,
  };

  function round2(n) {
    return Math.round(n * 100) / 100;
  }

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
    var parsed = parse12hTo24(display.value);
    if (parsed) {
      hidden.value = parsed;
      display.value = to12HourDisplay(parsed);
      return true;
    }
    return false;
  }

  function calcAgeFromDob(dobStr) {
    if (!dobStr) return "";
    var dob = new Date(dobStr);
    if (isNaN(dob.getTime())) return "";
    var today = new Date();
    var age = today.getFullYear() - dob.getFullYear();
    var monthDiff = today.getMonth() - dob.getMonth();
    if (
      monthDiff < 0 ||
      (monthDiff === 0 && today.getDate() < dob.getDate())
    ) {
      age--;
    }
    return age >= 0 ? String(age) : "";
  }

  function updateAgeField() {
    var dobInput = document.getElementById("dob");
    var ageInput = document.getElementById("employee_age");
    if (!dobInput || !ageInput) return;
    var age = calcAgeFromDob(dobInput.value);
    ageInput.value = age ? age + " years" : "";
  }

  function initAgeFromDob() {
    var dobInput = document.getElementById("dob");
    if (!dobInput) return;
    updateAgeField();
    dobInput.addEventListener("change", updateAgeField);
    dobInput.addEventListener("input", updateAgeField);
  }

  function initCheckInOut() {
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
        var okOut = syncTimeHiddenFromDisplay("check_out");
        if (!okIn || !okOut) {
          e.preventDefault();
          alert("Please enter times like 09:30 AM and 06:30 PM.");
        }
      });
    }
  }

  function professionalTax(monthlyGross) {
    if (monthlyGross <= 7500) return 0;
    if (monthlyGross <= 10000) return 175;
    return 200;
  }

  function calculateTds(monthlyGross) {
    var annual = monthlyGross * 12;
    if (annual <= 250000) return 0;
    if (annual <= 500000) {
      return round2(Math.max(0, (monthlyGross - 250000 / 12) * 0.05));
    }
    return round2(monthlyGross * 0.1);
  }

  function calculateCtcBreakdown(monthlyCtc) {
    var ctc = parseFloat(monthlyCtc) || 0;
    if (ctc <= 0) return { basic: 0, items: [] };

    var basic = round2(ctc);
    var hra = round2(basic * 0.5);
    var specialAllowance = round2(
      Math.max(0, ctc - basic - hra - CONVEYANCE - MEDICAL),
    );
    var pf = round2(Math.min(basic * 0.12, 1800));
    var monthlyGross = basic + hra + CONVEYANCE + MEDICAL + specialAllowance;
    var pt = professionalTax(monthlyGross);
    var tds = calculateTds(monthlyGross);

    return {
      basic: basic,
      items: [
        { name: "HRA", amount: hra, amtType: "Fixed", itemType: "Earning" },
        {
          name: "Conveyance Allowance",
          amount: CONVEYANCE,
          amtType: "Fixed",
          itemType: "Earning",
        },
        {
          name: "Medical Allowance",
          amount: MEDICAL,
          amtType: "Fixed",
          itemType: "Earning",
        },
        {
          name: "Special Allowance",
          amount: specialAllowance,
          amtType: "Fixed",
          itemType: "Earning",
        },
        { name: "PF", amount: pf, amtType: "Fixed", itemType: "Deduction" },
        { name: "PT", amount: pt, amtType: "Fixed", itemType: "Deduction" },
        { name: "TDS", amount: tds, amtType: "Fixed", itemType: "Deduction" },
      ],
    };
  }

  function escapeHtml(str) {
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function isHourlySalaryType() {
    var el = document.getElementById("salary_type");
    return el && el.value === "Hourly";
  }

  function getDailyWorkHours() {
    var checkIn = document.getElementById("check_in");
    var checkOut = document.getElementById("check_out");
    if (checkIn && checkOut && checkIn.value && checkOut.value) {
      var cin = parseTime24(checkIn.value);
      var cout = parseTime24(checkOut.value);
      if (cin && cout) {
        var mins = cout.h * 60 + cout.m - (cin.h * 60 + cin.m);
        if (mins > 0) return round2(mins / 60);
      }
    }
    return WORK_HOURS;
  }

  function estimatedMonthlyFromHourly(hourlyRate) {
    var rate = parseFloat(hourlyRate) || 0;
    if (rate <= 0) return 0;
    return round2(rate * getDailyWorkHours() * MONTHLY_WORKING_DAYS);
  }

  function setSalaryDetailsColumns(hourly) {
    document.querySelectorAll(".hourly-only-col").forEach(function (el) {
      el.style.display = hourly ? "" : "none";
    });
    document.querySelectorAll(".monthly-only-col").forEach(function (el) {
      el.style.display = hourly ? "none" : "";
    });
  }

  function updateMultiLoginField() {
    var hourly = isHourlySalaryType();
    var select = document.getElementById("multi_login");
    var fallback = document.getElementById("multi_login_fallback");

    setSalaryDetailsColumns(hourly);
    if (select && fallback) {
      if (hourly) {
        select.name = "multi_login";
        fallback.removeAttribute("name");
      } else {
        select.removeAttribute("name");
        select.value = "OFF";
        fallback.name = "multi_login";
        fallback.value = "OFF";
      }
    }
  }

  function updateLateFeeDisplay() {
    var lateAuto = document.getElementById("late_fee_auto");
    var lateDisplay = document.getElementById("late_fee_display");
    var lateAmount = document.getElementById("late_fee_amount");
    var lateInfo = document.getElementById("late_fee_info");
    var lateUnit = document.getElementById("late_fee_unit");
    var ctcInput = document.getElementById("ctc_amount");
    var hourly = isHourlySalaryType();

    if (!lateAuto) return;

    var rate = parseFloat(ctcInput && ctcInput.value ? ctcInput.value : 0) || 0;
    var autoOn = lateAuto.value === "ON";
    var feeRate = 0;
    var unitLabel = hourly ? "/hr" : "/day";
    var infoText = "";

    if (autoOn && rate > 0) {
      if (hourly) {
        feeRate = rate;
        infoText =
          "Auto: ₹" +
          feeRate.toLocaleString("en-IN") +
          " per hour late. Deducted on payslip for Late attendance.";
      } else {
        feeRate = round2(rate / MONTHLY_WORKING_DAYS);
        infoText =
          "Auto: ₹" +
          feeRate.toLocaleString("en-IN") +
          " per late day (monthly salary ÷ " +
          MONTHLY_WORKING_DAYS +
          " days). Deducted on payslip for Late attendance.";
      }
    }

    if (lateDisplay) {
      lateDisplay.textContent =
        autoOn && feeRate > 0 ? feeRate.toLocaleString("en-IN") : "0";
    }
    if (lateUnit) {
      lateUnit.textContent = unitLabel;
    }
    if (lateAmount) {
      lateAmount.value = autoOn && feeRate > 0 ? feeRate : "";
    }
    if (lateInfo) {
      lateInfo.style.display = autoOn && infoText ? "" : "none";
      lateInfo.textContent = infoText;
    }
  }

  function updateSalaryBasisUI() {
    var hourly = isHourlySalaryType();
    var ctcLabel = document.getElementById("ctc_amount_label");
    var ctcInput = document.getElementById("ctc_amount");
    var hint = document.getElementById("salary_type_hint");
    var summary = document.getElementById("salary_amount_summary");

    if (ctcLabel) {
      ctcLabel.textContent = hourly
        ? "Hourly Rate (₹) *"
        : "CTC / Basic Salary (Monthly) *";
    }
    if (ctcInput) {
      ctcInput.placeholder = hourly
        ? "Enter hourly rate"
        : "Enter amount (CTC = Basic Salary)";
    }
    if (hint) {
      hint.textContent = hourly
        ? "Hourly: payslip = hourly rate × worked hours from attendance. Below shows estimated monthly (" +
          getDailyWorkHours() +
          " hrs × " +
          MONTHLY_WORKING_DAYS +
          " days)."
        : "Monthly: fixed salary per month (CTC = Basic Salary).";
    }
    if (summary) {
      summary.innerHTML = hourly
        ? 'Hourly rate saved: ₹<span id="basic_salary_display">0</span> &nbsp;|&nbsp; Est. monthly: ₹<span id="hourly_monthly_estimate">0</span>'
        : 'Same value saved as Basic Salary: ₹<span id="basic_salary_display">0</span>';
    }
    updateMultiLoginField();
    updateLateFeeDisplay();
    if (ctcInput && ctcInput.value) {
      applyCtcBreakdown(ctcInput.value);
    }
  }

  function initSalaryBasisToggle() {
    var salaryType = document.getElementById("salary_type");
    if (!salaryType) return;
    updateSalaryBasisUI();
    salaryType.addEventListener("change", updateSalaryBasisUI);
    var lateAuto = document.getElementById("late_fee_auto");
    if (lateAuto) lateAuto.addEventListener("change", updateLateFeeDisplay);
    var checkIn = document.getElementById("check_in");
    var checkOut = document.getElementById("check_out");
    if (checkIn) checkIn.addEventListener("change", function () {
      if (isHourlySalaryType()) applyCtcBreakdown(document.getElementById("ctc_amount").value);
    });
    if (checkOut) checkOut.addEventListener("change", function () {
      if (isHourlySalaryType()) applyCtcBreakdown(document.getElementById("ctc_amount").value);
    });
  }

  function buildBasicSalaryOnlyRow(amount, label) {
    var rowLabel = label || "Basic Salary";
    var amt = amount != null && amount !== "" ? amount : "";
    return (
      '<tr class="item-row ctc-auto-row ctc-basic-row">' +
      '<td><input type="text" class="form-control bg-light" value="' +
      escapeHtml(rowLabel) +
      '" readonly /></td>' +
      '<td><input type="number" class="form-control bg-light" step="0.01" value="' +
      amt +
      '" readonly /></td>' +
      '<td><input type="text" class="form-control bg-light" value="Fixed" readonly /></td>' +
      '<td><input type="text" class="form-control bg-light" value="Earning" readonly /></td>' +
      '<td class="text-center text-muted align-middle"><small>From CTC</small></td></tr>'
    );
  }

  function buildItemRow(item, rowClass) {
    var amt = item.amount != null && item.amount !== "" ? item.amount : "";
    var name = escapeHtml(item.name || "");
    var amtType = item.amtType || "Fixed";
    var itemType = item.itemType || "Earning";
    var cls = rowClass || "item-row";

    function sel(current, val, label) {
      return (
        '<option value="' +
        val +
        '"' +
        (current === val ? " selected" : "") +
        ">" +
        label +
        "</option>"
      );
    }

    return (
      '<tr class="' +
      cls +
      '">' +
      '<td><input type="text" name="item_name[]" class="form-control" value="' +
      name +
      '" placeholder="Enter Name" /></td>' +
      '<td><input type="number" name="item_amt[]" class="form-control" step="0.01" value="' +
      amt +
      '" placeholder="Amount" /></td>' +
      '<td><select name="item_amt_type[]" class="form-control">' +
      '<option value="">Select</option>' +
      sel(amtType, "Fixed", "Fixed") +
      sel(amtType, "Percentage", "Percentage") +
      "</select></td>" +
      '<td><select name="item_type[]" class="form-control">' +
      '<option value="">Select</option>' +
      sel(itemType, "Earning", "Earning") +
      sel(itemType, "Deduction", "Deduction") +
      "</select></td>" +
      '<td class="text-center text-nowrap align-middle">' +
      '<button type="button" class="add-row-btn hrms-btn-add" title="Add row" ' +
      'style="background-color:#28a745;border:2px solid #1e7e34;color:#fff;">' +
      '<i class="fas fa-plus" style="color:#fff;"></i></button>' +
      '<button type="button" class="remove-row hrms-btn-del" title="Delete row" ' +
      'style="background-color:#dc3545;border:2px solid #bd2130;color:#fff;">' +
      '<i class="fas fa-trash" style="color:#fff;"></i></button></td></tr>'
    );
  }

  function insertRowAfter(row, preset) {
    var itemType = "Earning";
    if (preset === "PF" || preset === "PT" || preset === "TDS") {
      itemType = "Deduction";
    }
    var temp = document.createElement("tbody");
    temp.innerHTML = buildItemRow(
      {
        name: preset || "",
        amount: "",
        amtType: "Fixed",
        itemType: itemType,
      },
      "item-row manual-row",
    );
    var newRow = temp.firstChild;
    if (row && row.parentNode) {
      row.parentNode.insertBefore(newRow, row.nextSibling);
    }
    toggleEmptyMessage();
    fixItemActionButtons();
  }

  function isStandardCtcItemName(name) {
    return !!STANDARD_CTC_ITEM_NAMES[(name || "").trim()];
  }

  function isStandardCtcRow(row) {
    if (!row) return false;
    if (row.classList.contains("ctc-auto-row")) return true;
    var inp = row.querySelector('input[name="item_name[]"]');
    return inp ? isStandardCtcItemName(inp.value) : false;
  }

  function toggleEmptyMessage() {
    var tbody = document.getElementById("itemsTableBody");
    var emptyMsg = document.getElementById("itemsTableEmpty");
    if (!tbody || !emptyMsg) return;
    emptyMsg.style.display =
      tbody.querySelectorAll("tr").length === 0 ? "block" : "none";
  }

  function getCtcCalcMode() {
    var modeEl = document.getElementById("ctc_calc_mode");
    return modeEl && modeEl.value === "full_breakdown" ? "full_breakdown" : "basic_only";
  }

  function applyCtcBreakdown(monthlyCtc) {
    var ctc = parseFloat(monthlyCtc) || 0;
    var hourly = isHourlySalaryType();
    var basicOnly = hourly || getCtcCalcMode() === "basic_only";
    var breakdown = basicOnly
      ? { basic: ctc > 0 ? round2(ctc) : 0, items: [] }
      : calculateCtcBreakdown(monthlyCtc);
    var salaryInput = document.getElementById("salary_amount");
    var basicDisplay = document.getElementById("basic_salary_display");
    var monthlyEst = document.getElementById("hourly_monthly_estimate");
    var tbody = document.getElementById("itemsTableBody");
    if (!tbody) return;

    if (salaryInput) {
      salaryInput.value = breakdown.basic > 0 ? breakdown.basic : "";
    }
    if (basicDisplay) {
      basicDisplay.textContent =
        breakdown.basic > 0
          ? breakdown.basic.toLocaleString("en-IN")
          : "0";
    }
    if (monthlyEst) {
      var est = hourly ? estimatedMonthlyFromHourly(breakdown.basic) : 0;
      monthlyEst.textContent = est > 0 ? est.toLocaleString("en-IN") : "0";
    }
    updateLateFeeDisplay();

    if (basicOnly) {
      tbody.innerHTML = "";
      if (breakdown.basic > 0) {
        tbody.insertAdjacentHTML(
          "beforeend",
          buildBasicSalaryOnlyRow(
            breakdown.basic,
            hourly ? "Hourly Rate" : "Basic Salary",
          ),
        );
      }
      toggleEmptyMessage();
      fixItemActionButtons();
      return;
    }

    var manualHtml = "";
    tbody.querySelectorAll("tr.item-row").forEach(function (row) {
      if (row.classList.contains("manual-row") && !isStandardCtcRow(row)) {
        manualHtml += row.outerHTML;
      }
    });

    tbody.querySelectorAll("tr.item-row").forEach(function (row) {
      if (isStandardCtcRow(row) || row.classList.contains("ctc-basic-row")) {
        row.remove();
      }
    });

    if (breakdown.items.length === 0) {
      if (!tbody.querySelectorAll("tr").length && manualHtml) {
        tbody.innerHTML = manualHtml;
      }
      toggleEmptyMessage();
      fixItemActionButtons();
      return;
    }

    breakdown.items.forEach(function (item) {
      tbody.insertAdjacentHTML("beforeend", buildItemRow(item, "item-row ctc-auto-row"));
    });

    if (manualHtml) {
      tbody.insertAdjacentHTML("beforeend", manualHtml);
    }

    toggleEmptyMessage();
    fixItemActionButtons();
  }

  function addEmptyRow(preset) {
    var tbody = document.getElementById("itemsTableBody");
    if (!tbody) return;

    var itemType = "Earning";
    if (preset === "PF" || preset === "PT" || preset === "TDS") {
      itemType = "Deduction";
    }

    tbody.insertAdjacentHTML(
      "beforeend",
      buildItemRow(
        {
          name: preset || "",
          amount: "",
          amtType: "Fixed",
          itemType: itemType,
        },
        "item-row manual-row",
      ),
    );
    toggleEmptyMessage();
    fixItemActionButtons();
  }

  function fixItemActionButtons() {
    document.querySelectorAll(".hrms-btn-add").forEach(function (btn) {
      btn.style.setProperty("background-color", "#28a745", "important");
      btn.style.setProperty("border", "2px solid #1e7e34", "important");
      btn.style.setProperty("color", "#ffffff", "important");
      var icon = btn.querySelector("i");
      if (icon) icon.style.setProperty("color", "#ffffff", "important");
    });
    document.querySelectorAll(".hrms-btn-del").forEach(function (btn) {
      btn.style.setProperty("background-color", "#dc3545", "important");
      btn.style.setProperty("border", "2px solid #bd2130", "important");
      btn.style.setProperty("color", "#ffffff", "important");
      var icon = btn.querySelector("i");
      if (icon) icon.style.setProperty("color", "#ffffff", "important");
    });
  }

  function initItemTable() {
    var tbody = document.getElementById("itemsTableBody");
    if (!tbody) return;

    var addFirst = document.getElementById("addFirstRowBtn");
    if (addFirst) {
      addFirst.addEventListener("click", function () {
        addEmptyRow("");
      });
    }

    tbody.addEventListener("click", function (e) {
      var addBtn = e.target.closest(".add-row-btn");
      var delBtn = e.target.closest(".remove-row");
      if (addBtn) {
        var row = addBtn.closest("tr");
        insertRowAfter(row, "");
        return;
      }
      if (delBtn) {
        var rowDel = delBtn.closest("tr");
        if (rowDel) rowDel.remove();
        toggleEmptyMessage();
        fixItemActionButtons();
      }
    });

    toggleEmptyMessage();
    fixItemActionButtons();
  }

  function initCtcCalculator() {
    var ctcInput = document.getElementById("ctc_amount");
    var salaryInput = document.getElementById("salary_amount");
    var modeSelect = document.getElementById("ctc_calc_mode");
    if (!ctcInput) return;

    var runCalc = function () {
      applyCtcBreakdown(ctcInput.value);
    };

    ctcInput.addEventListener("input", runCalc);
    ctcInput.addEventListener("change", runCalc);
    if (modeSelect) {
      modeSelect.addEventListener("change", runCalc);
    }

    var form = ctcInput.closest("form");
    if (form) {
      form.addEventListener("submit", function (e) {
        applyCtcBreakdown(ctcInput.value);
        if (
          salaryInput &&
          (!salaryInput.value || parseFloat(salaryInput.value) <= 0)
        ) {
          e.preventDefault();
          alert("Please enter CTC / Basic Salary in Additional Details.");
          ctcInput.focus();
        }
      });
    }
  }

  function estimateCtcFromBasic(basic) {
    var b = parseFloat(basic) || 0;
    if (b <= 0) return "";
    return Math.round(b);
  }

  function prefillCtcFromSavedSalary(salaryAmount, salaryType) {
    var b = parseFloat(salaryAmount) || 0;
    if (b <= 0) return "";
    if (salaryType === "Hourly") return String(b);
    return String(Math.round(b));
  }

  window.EmployeeForm = {
    init: function () {
      initAgeFromDob();
      initCheckInOut();
      initSalaryBasisToggle();
      initCtcCalculator();
      initItemTable();
    },
    updateAgeField: updateAgeField,
    estimateCtcFromBasic: estimateCtcFromBasic,
    prefillCtcFromSavedSalary: prefillCtcFromSavedSalary,
    applyCtcBreakdown: applyCtcBreakdown,
    updateSalaryBasisUI: updateSalaryBasisUI,
  };

  document.addEventListener("DOMContentLoaded", function () {
    if (document.getElementById("employee-form-page")) {
      window.EmployeeForm.init();
    }
  });
})();
