(function () {
  var API = "";

  function api(method, path, body) {
    var opts = { method: method, headers: { "Content-Type": "application/json" } };
    if (body !== undefined) opts.body = JSON.stringify(body);
    return fetch(API + path, opts).then(function (r) {
      return r.json().then(function (data) {
        if (!r.ok) throw new Error(data.error || "请求失败");
        return data;
      });
    });
  }

  var ownersCache = [];
  var petsCache = [];

  function $(id) { return document.getElementById(id); }

  function speciesIcon(s) {
    var map = { "狗": "🐕", "猫": "🐈", "兔": "🐇", "鸟": "🐦", "其他": "🐾" };
    return map[s] || "🐾";
  }

  function statusBadge(s) {
    var map = {
      "待就诊": "badge-pending",
      "就诊中": "badge-consulting",
      "已完成": "badge-completed",
      "已取消": "badge-cancelled",
    };
    return '<span class="badge ' + (map[s] || "") + '">' + s + '</span>';
  }

  function formatDateTime(dt) {
    if (!dt) return "";
    return dt.replace("T", " ").replace(/:\d{2}$/, "");
  }

  function init() {
    $("headerDate").textContent = new Date().toLocaleDateString("zh-CN", {
      year: "numeric", month: "long", day: "numeric", weekday: "long"
    });

    var now = new Date();
    now.setMinutes(now.getMinutes() - now.getTimezoneOffset());
    $("apptTime").value = now.toISOString().slice(0, 16);

    $("statsMonth").value = now.toISOString().slice(0, 7);

    initTabs();
    loadOwners();
    loadTodayList();
  }

  function initTabs() {
    var btns = document.querySelectorAll(".tab-btn");
    btns.forEach(function (btn) {
      btn.addEventListener("click", function () {
        btns.forEach(function (b) { b.classList.remove("active"); });
        btn.classList.add("active");
        var panels = document.querySelectorAll(".panel");
        panels.forEach(function (p) { p.classList.remove("active"); });
        $("panel-" + btn.dataset.tab).classList.add("active");
        onTabSwitch(btn.dataset.tab);
      });
    });
  }

  function onTabSwitch(tab) {
    switch (tab) {
      case "today": loadTodayList(); break;
      case "owners": loadOwners(); loadOwnerPetList(); break;
      case "appointments": loadOwners(); loadAppointments(); break;
      case "records": loadRecordList(); break;
      case "stats": loadMonthlyStats(); break;
    }
  }

  function populateOwnerSelect(selectId, selected) {
    var sel = $(selectId);
    sel.innerHTML = '<option value="">选择主人</option>';
    ownersCache.forEach(function (o) {
      sel.innerHTML += '<option value="' + o.id + '">' + o.name + ' (' + o.phone + ')</option>';
    });
    if (selected) sel.value = selected;
  }

  function populatePetSelect(ownerId, selected) {
    var sel = $("apptPet");
    if (!ownerId) {
      sel.innerHTML = '<option value="">先选择主人</option>';
      return;
    }
    sel.innerHTML = '<option value="">选择宠物</option>';
    petsCache.filter(function (p) { return p.owner_id == ownerId; }).forEach(function (p) {
      sel.innerHTML += '<option value="' + p.id + '">' + p.name + ' (' + p.species + ' - ' + p.breed + ')</option>';
    });
    if (selected) sel.value = selected;
  }

  function loadOwners() {
    api("GET", "/api/owners").then(function (data) {
      ownersCache = data;
      populateOwnerSelect("petOwner");
      populateOwnerSelect("apptOwner");
    }).catch(function () {});
    api("GET", "/api/pets").then(function (data) {
      petsCache = data;
    }).catch(function () {});
  }

  function loadOwnerPetList() {
    api("GET", "/api/pets").then(function (pets) {
      petsCache = pets;
      var grouped = {};
      ownersCache.forEach(function (o) { grouped[o.id] = { owner: o, pets: [] }; });
      pets.forEach(function (p) {
        if (grouped[p.owner_id]) grouped[p.owner_id].pets.push(p);
      });
      var html = "";
      var keys = Object.keys(grouped);
      if (keys.length === 0) {
        html = '<div class="empty-state">暂无主人信息，请先添加主人</div>';
      } else {
        html = '<table><thead><tr><th>主人</th><th>手机号</th><th>宠物</th></tr></thead><tbody>';
        keys.forEach(function (oid) {
          var g = grouped[oid];
          var petStr = g.pets.map(function (p) {
            return speciesIcon(p.species) + " " + p.name + "（" + p.species + "·" + p.breed + "·" + p.birth_year + "年生）";
          }).join("<br>");
          html += '<tr><td>' + g.owner.name + '</td><td>' + g.owner.phone + '</td><td>' + (petStr || "暂无宠物") + '</td></tr>';
        });
        html += '</tbody></table>';
      }
      $("ownerPetList").innerHTML = html;
    }).catch(function () {});
  }

  window.createOwner = function () {
    var name = $("ownerName").value.trim();
    var phone = $("ownerPhone").value.trim();
    if (!name || !phone) return alert("姓名和手机号不能为空");
    api("POST", "/api/owners", { name: name, phone: phone }).then(function () {
      $("ownerName").value = "";
      $("ownerPhone").value = "";
      loadOwners();
      loadOwnerPetList();
    }).catch(function (e) { alert(e.message); });
  };

  window.createPet = function () {
    var owner_id = $("petOwner").value;
    var name = $("petName").value.trim();
    var breed = $("petBreed").value.trim();
    var species = $("petSpecies").value;
    var birth_year = $("petBirthYear").value;
    if (!owner_id || !name || !breed || !species || !birth_year) return alert("所有字段都不能为空");
    api("POST", "/api/pets", { owner_id: +owner_id, name: name, breed: breed, species: species, birth_year: +birth_year }).then(function () {
      $("petName").value = "";
      $("petBreed").value = "";
      $("petSpecies").value = "";
      $("petBirthYear").value = "";
      loadOwners();
      loadOwnerPetList();
    }).catch(function (e) { alert(e.message); });
  };

  $("apptOwner").addEventListener("change", function () {
    populatePetSelect(this.value);
  });

  window.createAppointment = function () {
    var owner_id = $("apptOwner").value;
    var pet_id = $("apptPet").value;
    var appointment_time = $("apptTime").value;
    var symptoms = $("apptSymptoms").value.trim();
    if (!owner_id || !pet_id || !appointment_time) return alert("主人、宠物和预约时间不能为空");
    var dt = appointment_time.replace("T", " ") + ":00";
    api("POST", "/api/appointments", { owner_id: +owner_id, pet_id: +pet_id, appointment_time: dt, symptoms: symptoms }).then(function () {
      $("apptSymptoms").value = "";
      loadAppointments();
    }).catch(function (e) { alert(e.message); });
  };

  function loadAppointments() {
    api("GET", "/api/appointments").then(function (data) {
      renderAppointmentTable(data, "appointmentList", true);
    }).catch(function () {});
  }

  function loadTodayList() {
    api("GET", "/api/appointments/today").then(function (data) {
      renderAppointmentTable(data, "todayList", true);
    }).catch(function () {});
  }

  function renderAppointmentTable(data, containerId, showActions) {
    if (!data || data.length === 0) {
      $(containerId).innerHTML = '<div class="empty-state">暂无预约记录</div>';
      return;
    }
    var html = '<table><thead><tr><th>时间</th><th>主人</th><th>手机</th><th>宠物</th><th>种类/品种</th><th>症状</th><th>状态</th>';
    if (showActions) html += '<th>操作</th>';
    html += '</tr></thead><tbody>';
    data.forEach(function (a) {
      html += '<tr>';
      html += '<td>' + formatDateTime(a.appointment_time) + '</td>';
      html += '<td>' + a.owner_name + '</td>';
      html += '<td>' + a.owner_phone + '</td>';
      html += '<td>' + speciesIcon(a.pet_species) + ' ' + a.pet_name + '</td>';
      html += '<td>' + a.pet_species + '·' + a.pet_breed + '</td>';
      html += '<td>' + (a.symptoms || "-") + '</td>';
      html += '<td>' + statusBadge(a.status) + '</td>';
      if (showActions) {
        html += '<td class="actions-cell">';
        if (a.status === "待就诊") {
          html += '<button class="btn btn-primary btn-sm" onclick="updateStatus(' + a.id + ',\'就诊中\')">开始就诊</button>';
          html += '<button class="btn btn-danger btn-sm" onclick="updateStatus(' + a.id + ',\'已取消\')">取消</button>';
        }
        if (a.status === "就诊中") {
          html += '<button class="btn btn-success btn-sm" onclick="openRecordModal(' + a.id + ')">录入病历</button>';
        }
        if (a.status === "已完成") {
          html += '<button class="btn btn-warning btn-sm" onclick="viewRecord(' + a.id + ')">查看病历</button>';
        }
        html += '</td>';
      }
      html += '</tr>';
    });
    html += '</tbody></table>';
    $(containerId).innerHTML = html;
  }

  window.updateStatus = function (id, status) {
    var msg = status === "已取消" ? "确认取消该预约？" : "确认将状态变更为「" + status + "」？";
    if (!confirm(msg)) return;
    api("PUT", "/api/appointments/" + id + "/status", { status: status }).then(function () {
      loadTodayList();
      loadAppointments();
    }).catch(function (e) { alert(e.message); });
  };

  window.openRecordModal = function (appointmentId) {
    $("recordApptId").value = appointmentId;
    $("recordDiagnosis").value = "";
    $("recordMedication").value = "";
    $("recordAdvice").value = "";
    api("GET", "/api/appointments").then(function (appts) {
      var appt = appts.find(function (a) { return a.id === appointmentId; });
      if (appt) {
        $("recordApptInfo").innerHTML =
          speciesIcon(appt.pet_species) + " " + appt.pet_name + "（" + appt.pet_species + "·" + appt.pet_breed + "）<br>" +
          "主人：" + appt.owner_name + "｜症状：" + (appt.symptoms || "无");
      }
    }).catch(function () {});
    $("recordModal").classList.add("show");
  };

  window.closeRecordModal = function () {
    $("recordModal").classList.remove("show");
  };

  window.submitRecord = function () {
    var id = $("recordApptId").value;
    var diagnosis = $("recordDiagnosis").value.trim();
    var medication = $("recordMedication").value.trim();
    var advice = $("recordAdvice").value.trim();
    if (!diagnosis) return alert("诊断结果不能为空");
    api("POST", "/api/appointments/" + id + "/record", {
      diagnosis: diagnosis, medication: medication, advice: advice
    }).then(function () {
      closeRecordModal();
      loadTodayList();
      loadAppointments();
    }).catch(function (e) { alert(e.message); });
  };

  window.viewRecord = function (appointmentId) {
    api("GET", "/api/records/" + appointmentId).then(function (rec) {
      var html = "";
      html += '<div class="detail-row"><div class="detail-label">诊断结果</div><div class="detail-value">' + (rec.diagnosis || "-") + '</div></div>';
      html += '<div class="detail-row"><div class="detail-label">用药</div><div class="detail-value">' + (rec.medication || "-") + '</div></div>';
      html += '<div class="detail-row"><div class="detail-label">医嘱</div><div class="detail-value">' + (rec.advice || "-") + '</div></div>';
      html += '<div class="detail-row"><div class="detail-label">录入时间</div><div class="detail-value">' + (rec.created_at || "-") + '</div></div>';
      $("recordDetailContent").innerHTML = html;
      $("recordDetailModal").classList.add("show");
    }).catch(function (e) { alert(e.message); });
  };

  window.closeRecordDetailModal = function () {
    $("recordDetailModal").classList.remove("show");
  };

  function loadRecordList() {
    api("GET", "/api/appointments").then(function (appts) {
      var completed = appts.filter(function (a) { return a.status === "已完成"; });
      if (completed.length === 0) {
        $("recordList").innerHTML = '<div class="empty-state">暂无已完成就诊的病历记录</div>';
        return;
      }
      var html = '<table><thead><tr><th>就诊时间</th><th>主人</th><th>宠物</th><th>种类</th><th>症状</th><th>操作</th></tr></thead><tbody>';
      completed.forEach(function (a) {
        html += '<tr>';
        html += '<td>' + formatDateTime(a.appointment_time) + '</td>';
        html += '<td>' + a.owner_name + '</td>';
        html += '<td>' + speciesIcon(a.pet_species) + ' ' + a.pet_name + '</td>';
        html += '<td>' + a.pet_species + '·' + a.pet_breed + '</td>';
        html += '<td>' + (a.symptoms || "-") + '</td>';
        html += '<td><button class="btn btn-warning btn-sm" onclick="viewRecord(' + a.id + ')">查看病历</button></td>';
        html += '</tr>';
      });
      html += '</tbody></table>';
      $("recordList").innerHTML = html;
    }).catch(function () {});
  }

  window.loadMonthlyStats = function () {
    var month = $("statsMonth").value;
    if (!month) return;
    api("GET", "/api/stats/monthly?month=" + month).then(function (data) {
      var stats = data.stats || [];
      if (stats.length === 0) {
        $("monthlyStats").innerHTML = '<div class="empty-state">' + data.month + ' 暂无就诊记录</div>';
        return;
      }
      var total = 0;
      stats.forEach(function (s) { total += s.count; });
      var html = '<div class="stats-grid">';
      html += '<div class="stat-card"><div class="species">合计</div><div class="count">' + total + '</div><div class="label">就诊次数</div></div>';
      stats.forEach(function (s) {
        html += '<div class="stat-card"><div class="species">' + speciesIcon(s.species) + ' ' + s.species + '</div><div class="count">' + s.count + '</div><div class="label">就诊次数</div></div>';
      });
      html += '</div>';
      $("monthlyStats").innerHTML = html;
    }).catch(function () {});
  };

  document.addEventListener("click", function (e) {
    if (e.target.classList.contains("modal-overlay")) {
      e.target.classList.remove("show");
    }
  });

  init();
})();
