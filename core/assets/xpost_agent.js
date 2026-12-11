/* Process script: DANG BAI len X.com (tuong acc, composer o /home).
 *
 * Cung khuon xlogin_agent.js: chay trong tien trinh noi dung, thao tac bang
 * su kien "nguoi that" (setHandlingUserInput), trinh duyet mo BINH THUONG.
 *
 * Bridge RIENG:
 *   sendSyncMessage("qlfpxp:cmd")      -> cha doc <profile>/qlfp-xpost.json
 *   sendAsyncMessage("qlfpxp:report")  -> cha ghi <profile>/qlfp-xpost-result.json
 *   sendAsyncMessage("qlfpxp:needfile", {path}) -> cha doc file media roi
 *   broadcast "qlfpxp:file" {ok, name, bytes} ve (tien trinh noi dung bi chan doc dia).
 *
 * Lenh: { action:"xpost", text, path, name, mime, delay, timeout }
 *   text: noi dung bai (co the rong khi chi dang media)
 *   path: duong dan media tren dia ("" = bai chi chu); name/mime kem theo.
 *
 * Trang thai bao ve cha (moi cai bao 1 lan):
 *   logged-out | x-locked | no-composer | text-filled | file-error |
 *   media-attached | post-clicked | post-done | post-error | upload-stuck
 * Cha quyet dinh thanh/bai; "seen" chi la chan doan de chinh selector khi X doi giao dien.
 */
"use strict";

/* ---- phan THUAN (test bang node): nhan biet man dang o dau -------------------------- */
/** xpPhanLoai(url, text) -> "x-home" | "x-login" | "x-locked" | "x" | "". THUAN. */
function xpPhanLoai(url, text) {
  url = (url || "").toLowerCase();
  text = text || "";
  if (/x\.com|twitter\.com/.test(url)) {
    // /i/jf/onboarding: X bat acc XAC MINH/onboarding lai (do that 12/10 acc hoheeh0719) -> khong co
    // o soan; truoc day bao chung chung "no-composer". Xep vao x-locked (phai mo profile lam tay).
    if (/account\/access|\/suspended|\/i\/jf\/onboarding|your account is (locked|suspended)|tài khoản.*(khoá|khóa|tạm khoá)/i.test(url + " " + text)) { return "x-locked"; }
    if (/i\/flow\/login|\/i\/flow\/signup|\/login(\b|$|\?)/.test(url)) { return "x-login"; }
    if (/\/home(\b|$|\?)/.test(url)) { return "x-home"; }
    return "x";
  }
  return "";
}
/** Bai da gui chua, doan tu chu tren man (toast). THUAN. */
var XP_SENT_RE = /your post was sent|đã gửi bài đăng|da gui bai dang|bài đăng của bạn đã được gửi/i;
function xpDaGui(text) { return XP_SENT_RE.test(text || ""); }
/** Toast X bao DA LEN LICH (dat lich thanh cong). THUAN. */
var XP_SCHED_RE = /your post was scheduled|post scheduled|đã được lên lịch|đã lên lịch|lên lịch thành công|will be sent on/i;
function xpDaLenLich(text) { return XP_SCHED_RE.test(text || ""); }
/** X gioi han dang trong ngay (banner hong tren dong thoi gian + toast xanh sau khi bam Post).
 *  Da gap that 29/09: "You've hit the daily post limit. Subscribe to Premium for higher limits." */
var XP_LIMIT_RE = /hit the daily (post|tweet) limit|daily (post|tweet) limit|giới hạn (bài )?đăng (hằng|hàng) ngày|đã đạt giới hạn đăng/i;
function xpGioiHan(text) { return XP_LIMIT_RE.test(text || ""); }
/** Cho video tai len TOI DA 15 phut (nguoi dung chot 29/09) roi moi bo, dong trinh duyet. */
/** O nao cua hop lich CHUA chon duoc, doc tu chuoi "thang=12 ngay=?..."; "" = du. THUAN. */
function lichThieu(ket) {
  return ["thang", "ngay", "nam", "gio", "phut"].filter(function (o) {
    var m = new RegExp("(?:^| )" + o + "=(\\S+)").exec(ket || "");
    return !m || m[1] === "?";
  }).concat(/(^| )buoi=\?/.test(ket || "") ? ["buoi"] : []).join(", ");
}
var CHO_UPLOAD_TOI_DA = 30 * 60 * 1000;   // nguoi dung chot 06/10: cho DU 30 phut moi bo cuoc
                                         // (video nang + mang yeu: 120 MB co the mat ca nua tieng)
/** "…: Uploading (20%)" / "Uploaded (100%)" / "Processing (45%)" (EN/VI) -> "Uploading 20%". THUAN. */
function phanTramUpload(text) {
  var m = /(uploading|uploaded|processing|đang tải lên|đã tải lên|đang xử lý)[^%\n]{0,20}?(\d{1,3})\s*%/i.exec(text || "");
  return m ? (m[1].charAt(0).toUpperCase() + m[1].slice(1).toLowerCase() + " " + m[2] + "%") : "";
}
if (typeof module !== "undefined" && module.exports) {
  module.exports = { phanLoai: xpPhanLoai, daGui: xpDaGui, phanTram: phanTramUpload, gioiHan: xpGioiHan,
                     daLenLich: xpDaLenLich, lichThieu: lichThieu, CHO_UPLOAD_TOI_DA: CHO_UPLOAD_TOI_DA };
}

if (typeof sendAsyncMessage === "function") {

  var lines = [];
  var DA_CHAY_LENH = "";                 // lenh dang da chay trong TIEN TRINH nay
  // Ma rieng cua BAN agent nay (moi tien trinh noi dung mot ban) -> xin giay phep chay o cha.
  var TOK = "p" + Date.now().toString(36) + Math.random().toString(36).slice(2, 8);
  /** Chi MOT ban agent (trong moi tien trinh noi dung) duoc chay mot lenh dang. */
  function xinQuyen() {
    try {
      var a = sendSyncMessage("qlfpxp:claim", { tok: TOK });
      var kq = a && a.length ? a[0] : null;
      return !kq || kq.ok !== false;       // cha cu (chua co claim) -> cho chay nhu truoc
    } catch (e) { return true; }
  }
  function report(state, detail) {
    lines.push(state + (detail ? ": " + detail : ""));
    try {
      sendAsyncMessage("qlfpxp:report", { state: state, detail: detail || "", log: lines.slice(-30), tok: TOK });
    } catch (e) {}
  }
  function getCommand() {
    try {
      var a = sendSyncMessage("qlfpxp:cmd");
      var raw = a && a.length ? a[0] : "";
      return raw ? JSON.parse(raw) : null;
    } catch (e) { return null; }
  }

  function vis(el) {
    try { var b = el.getBoundingClientRect(); return b.width > 12 && b.height > 8 && el.offsetParent !== null; }
    catch (e) { return false; }
  }
  function clickReal(win, el) {
    var handle = null;
    try { handle = win.windowUtils.setHandlingUserInput(true); } catch (e) {}
    try {
      var b = el.getBoundingClientRect(), cx = b.left + b.width / 2, cy = b.top + b.height / 2;
      function pe(t) { return new win.PointerEvent(t, { bubbles: true, cancelable: true, clientX: cx, clientY: cy, button: 0, pointerType: "mouse", isPrimary: true }); }
      function me(t) { return new win.MouseEvent(t, { bubbles: true, cancelable: true, clientX: cx, clientY: cy, button: 0 }); }
      el.dispatchEvent(pe("pointerover")); el.dispatchEvent(me("mouseover"));
      el.dispatchEvent(pe("pointerdown")); el.dispatchEvent(me("mousedown"));
      try { el.focus(); } catch (e) {}
      el.dispatchEvent(pe("pointerup")); el.dispatchEvent(me("mouseup"));
      // DUNG MOT su kien click: click GOC (React cua X chi chac an voi .click() that). Truoc day
      // ban THEM mot click gia lap TRUOC no = HAI click -> nut Post dang HAI bai giong het
      // (nguoi dung bao 12/10: "co video thi bi trung co video thi khong").
      try { el.click(); } catch (e) {}
      return true;
    } catch (e) { report("click-error", String(e)); return false; }
    finally { if (handle) { try { handle.destruct(); } catch (e) {} } }
  }
  function q(doc, sel) { try { return doc.querySelector(sel); } catch (e) { return null; } }
  function txt(doc) { try { return doc.body ? doc.body.innerText : ""; } catch (e) { return ""; } }

  // ---- cac manh giao dien cua composer x.com (data-testid kha on dinh nhieu nam) ------
  //
  // KHUNG SOAN: X co the co HAI o soan giong het nhau (cung testid, ca o chon file): o dau trang
  // /home va o trong HOP THOAI (/compose/post). Lay nham cai dau tien trong trang = go chu vao o
  // nay ma bam nut Post cua o kia (rong -> tat mai mai). Nen chot MOT khung roi chi tim trong do.
  var CHE_DO = "";          // "" = chua chot | "hop" = trong hop thoai | "trang" = o dau trang
  var CHU_NUT_DANG = /^(post|post all|đăng|đăng tất cả|schedule|lên lịch)$/i;   // KHONG co "Promote"
  function qa(goc, sel) {
    try { return Array.prototype.slice.call(goc.querySelectorAll(sel)); } catch (e) { return []; }
  }
  function chuNut(el) { return ((el && el.innerText) || "").replace(/\s+/g, " ").trim(); }
  /** Chu dang co trong o soan: X cu la contenteditable, X moi (12/2026) la <textarea>. */
  function chuO(el) { return !el ? "" : el.tagName === "TEXTAREA" ? el.value : (el.innerText || el.textContent || ""); }
  function nutDangTrong(goc) {
    var ds = qa(goc, '[data-testid="tweetButton"]').concat(qa(goc, '[data-testid="tweetButtonInline"]')).filter(vis);
    if (ds.length) { return ds[0]; }
    return qa(goc, '[role="button"],button').filter(function (e) {
      // Hop lich kieu moi cung co nut "Schedule" -- do la nut cua HOP LICH, khong phai nut dang bai.
      return vis(e) && CHU_NUT_DANG.test(chuNut(e)) && !(CHU_LEN_LICH.test(chuNut(e)) && lichQuanh(e)); })[0] || null;
  }
  /** To tien GAN NHAT cua o soan co chua nut Post = ca khoi soan bai. */
  function khoiSoan(el) {
    for (var e = el && el.parentElement, i = 0; e && i < 18; e = e.parentElement, i++) {
      if (/^(BODY|MAIN)$/.test(e.tagName) || e.getAttribute("role") === "main") { return null; }
      if (nutDangTrong(e)) { return e; }
    }
    return null;
  }
  function timOSoan(goc) {
    var chinh = qa(goc, '[data-testid="tweetTextarea_0"]').filter(vis)[0];
    if (chinh) { return chinh.isContentEditable ? chinh : (q(chinh, '[contenteditable="true"]') || chinh); }
    // X doi testid: o go chu nao nam cung khoi voi nut Post (o chat/tim kiem khong co nut do).
    return qa(goc, 'textarea,[contenteditable="true"]').filter(function (e) {
      return vis(e) && !e.closest('article,[role="search"],[data-testid^="dm"],[data-testid^="DM"]') && khoiSoan(e);
    })[0] || null;
  }
  function hopSoan(doc) {
    return qa(doc, '[role="dialog"],[aria-modal="true"]').reverse().filter(timOSoan)[0] || null;
  }
  /** Goc de tim moi manh cua o soan. null = dang soan trong hop ma hop khong con. */
  function khung(doc) {
    if (CHE_DO === "trang") { return doc; }
    return hopSoan(doc) || (CHE_DO === "hop" ? null : doc);
  }
  function oSoan(doc) {
    var k = khung(doc);
    return k ? timOSoan(k) : null;
  }
  /** Nut mo o soan khi /home khong ve san (X dang doi giao dien: luc co luc khong). */
  function nutMoSoan(doc) {
    var el = qa(doc, '[data-testid="SideNav_NewTweet_Button"],a[href="/compose/post"],a[href="/compose/tweet"]').filter(vis)[0];
    return el || qa(doc, '[role="button"],button').filter(function (e) {
      return vis(e) && !e.closest("article") && /^(what.s happening\??|có gì mới\??|chuyện gì đang xảy ra\??|có chuyện gì\??|new post|compose)$/i
        .test(chuNut(e) || e.getAttribute("aria-label") || "");
    })[0] || null;
  }
  /** Ban do trang cho ho so loi: X doi giao dien thi nhin day la biet sua o dau. */
  function banDo(doc) {
    var thay = {}, ra = [];
    var SEL = '[data-testid],[contenteditable="true"],[role="dialog"],[role="textbox"],textarea,input,button,[role="button"],[role="option"],select';
    var trong = [].concat.apply([], qa(doc, '[role="dialog"]').map(function (d) { return qa(d, SEL); }));
    trong.concat(qa(doc, SEL)).forEach(function (e) {     // hop thoai truoc: dang ket thuong ket o do
      if (ra.length >= 150 || !(vis(e) || e.type === "file")) { return; }
      var t = [e.tagName.toLowerCase(), e.getAttribute("data-testid") || "", e.getAttribute("role") || e.getAttribute("type") || "",
               (e.getAttribute("aria-label") || (e.closest("article") ? "" : chuNut(e))).slice(0, 24),
               (e.getAttribute("contenteditable") ? "ce" : "") + (e.disabled ? "tat" : "") + (e.getAttribute("aria-selected") || e.getAttribute("data-state") || "")].join("/");
      if (!thay[t]) { thay[t] = 1; ra.push(t); }
    });
    return ra.join(" ");
  }
  function nutDang(doc) {
    // UU TIEN tweetButton (composer TOAN TRANG /compose/post hoac modal) roi moi den
    // tweetButtonInline (composer tren /home). LOI THAT 05/10: tren /compose/post CA HAI cung ton tai;
    // ban cu lay Inline truoc -> do nut cua o soan trang chu (luon RONG -> disabled vinh vien)
    // -> tool cho mai khong bam duoc. Va neu nut dau KHONG hien thi ban cu tra null luon, khong thu nut kia.
    var k = khung(doc);
    if (!k) { return null; }
    var ds = [q(k, '[data-testid="tweetButton"]'), q(k, '[data-testid="tweetButtonInline"]')];
    for (var i = 0; i < ds.length; i++) {
      if (ds[i] && vis(ds[i])) { return ds[i]; }
    }
    return nutDangTrong(khoiSoan(oSoan(doc)) || doc.createElement("div"));
  }
  var CHU_LEN_LICH = /schedule|lên lịch|len lich|hẹn giờ|hen gio/i;
  function laNutLenLich(doc) {
    // Sau khi Confirm, X doi chu nut "Post" -> "Schedule". Chua doi = lich CHUA AP.
    var el = nutDang(doc);
    if (!el) { return false; }
    return CHU_LEN_LICH.test((el.innerText || "").replace(/\s+/g, " ").trim());
  }
  function nutDangBam(doc) {
    var el = nutDang(doc);
    if (!el) { return null; }
    if (el.disabled || el.getAttribute("aria-disabled") === "true") { return null; }
    return el;
  }
  function oChonFile(doc) {
    var k = khung(doc);
    if (!k) { return null; }
    var khoi = khoiSoan(oSoan(doc));       // X moi: o file khong con testid -> uu tien o nam trong khoi soan
    return q(k, 'input[data-testid="fileInput"]') || (khoi && q(khoi, 'input[type="file"]')) || q(k, 'input[type="file"][accept]');
  }
  function coMediaDinhKem(doc) {
    var k = khung(doc);
    if (!k) { return false; }
    if (q(k, '[data-testid="attachments"]')) { return true; }
    var khoi = khoiSoan(oSoan(doc));      // testid doi -> xem trong khoi soan co video/anh vua gan khong
    return !!khoi && !!q(khoi, 'video,img[src^="blob:"],[aria-label^="Remove media"],[aria-label^="Edit media"]');
  }
  // Chu cua cac thong bao X hien (toast / alert / dialog loi) -- de biet vi sao X tu choi media.
  function thongBaoTrang(doc) {
    var ds = Array.prototype.slice.call(doc.querySelectorAll('[data-testid="toast"],[role="alert"],[role="alertdialog"],[role="dialog"] [role="heading"]'));
    return ds.map(function (e) { return (e.innerText || "").replace(/\s+/g, " ").trim(); })
      .filter(function (t) { return t; }).join(" / ").slice(0, 300);
  }
  function dump(doc) {
    try {
      var ids = ["tweetTextarea_0", "tweetButtonInline", "tweetButton", "fileInput", "attachments", "toast"];
      var ra = ids.map(function (t) {
        var e = q(doc, '[data-testid="' + t + '"]') || (t === "fileInput" ? oChonFile(doc) : null);
        return t + "=" + (e ? (vis(e) ? "1" : "an") : "0");
      });
      return ra.join(" ");
    } catch (e) { return "(dump loi)"; }
  }

  // ---- dien chu vao composer (contenteditable, khong phai input thuong) ---------------
  // So lan caption xuat hien trong o soan (so theo doan dau, bo khac biet khoang trang/xuong dong).
  function demLap(composer, text) {
    var gon = function (x) { return (x || "").replace(/\s+/g, " ").trim(); };
    var noi = gon(chuO(composer)), mau = gon(text).slice(0, 24);
    if (!mau) { return 0; }
    var dem = 0, vt = noi.indexOf(mau);
    while (vt >= 0) { dem++; vt = noi.indexOf(mau, vt + mau.length); }
    return dem;
  }
  function xoaOSoan(win, doc, composer) {
    var handle = null;
    try { handle = win.windowUtils.setHandlingUserInput(true); } catch (e) {}
    try {
      composer.focus();
      doc.execCommand("selectAll", false, null);
      doc.execCommand("delete", false, null);
    } catch (e) { report("seen", "xoa o soan loi: " + e); }
    finally { if (handle) { try { handle.destruct(); } catch (e) {} } }
  }
  function dienChu(win, doc, composer, text) {
    var handle = null;
    try { handle = win.windowUtils.setHandlingUserInput(true); } catch (e) {}
    try {
      clickReal(win, composer);
      composer.focus();
      // DraftJS nghe beforeinput/textInput -> execCommand("insertText") la duong
      // an toan nhat trong trang that (da dung o fbchat_agent).
      var ok = doc.execCommand("insertText", false, text);
      if (!ok) {
        // Duong lui: su kien paste gia co du lieu text/plain.
        var dt = new win.DataTransfer();
        dt.setData("text/plain", text);
        var ev = new win.ClipboardEvent("paste", { bubbles: true, cancelable: true, clipboardData: dt });
        composer.dispatchEvent(ev);
      }
      return true;
    } catch (e) { report("text-error", String(e)); return false; }
    finally { if (handle) { try { handle.destruct(); } catch (e) {} } }
  }

  // ---- dinh kem media: xin file tu cha roi gan vao input[type=file] -------------------
  var fileDangCho = null;   // {path, resolve} dang doi cha tra bytes
  try {
    addMessageListener("qlfpxp:file", function (msg) {
      var d = msg.data || {};
      if (fileDangCho) { var f = fileDangCho; fileDangCho = null; f(d); }
    });
  } catch (e) {}

  function xinFile(path, notify) {
    fileDangCho = notify;
    try { sendAsyncMessage("qlfpxp:needfile", { path: path }); }
    catch (e) { fileDangCho = null; notify({ ok: false, error: String(e) }); }
  }

  function ganFile(win, doc, data, cmd) {
    try {
      var mime = cmd.mime || "application/octet-stream";
      var file = new win.File([data.bytes], data.name || cmd.name || "media", { type: mime });
      var dt = new win.DataTransfer();
      dt.items.add(file);
      var input = oChonFile(doc);
      if (input) {
        try {
          input.files = dt.files;
          input.dispatchEvent(new win.Event("change", { bubbles: true }));
          return true;
        } catch (e) { report("seen", "input.files loi: " + String(e)); }
      }
      // Duong lui: tha file vao o soan (X nhan drop tren composer).
      var composer = oSoan(doc);
      if (!composer) { return false; }
      var over = new win.DragEvent("dragover", { bubbles: true, cancelable: true, dataTransfer: dt });
      var drop = new win.DragEvent("drop", { bubbles: true, cancelable: true, dataTransfer: dt });
      composer.dispatchEvent(over);
      composer.dispatchEvent(drop);
      return true;
    } catch (e) { report("file-error", String(e)); return false; }
  }

  // ---- dat lich X: nut lich -> hop chon ngay/gio (cac <select>) -> Confirm -> nut Schedule -----
  var THANG_EN = ["january", "february", "march", "april", "may", "june", "july",
                  "august", "september", "october", "november", "december"];
  function nutTheoChu(doc, re) {
    var ds = Array.prototype.slice.call(doc.querySelectorAll('[role="button"],button'));
    for (var i = 0; i < ds.length; i++) {
      var t = (ds[i].innerText || "").replace(/\s+/g, " ").trim();
      if (t && re.test(t) && vis(ds[i])) { return ds[i]; }
    }
    return null;
  }
  function nutMoLich(doc) {
    // Nut lich trong thanh cong cu composer (icon dong ho). Uu tien testid, fallback aria-label/title
    // (EN "Schedule post" / VI "Lên lịch" / "Hẹn giờ") phong khi acc khac ngon ngu.
    var k = khung(doc);
    if (!k) { return null; }
    var el = qa(k, '[data-testid="scheduleOption"]').filter(vis)[0];
    if (el) { return el; }
    var ds = qa(k, '[role="button"],button,[aria-label]');
    for (var i = 0; i < ds.length; i++) {
      var lb = ((ds[i].getAttribute("aria-label") || ds[i].getAttribute("title") || "") + "").toLowerCase();
      if (/schedule|lên lịch|len lich|hẹn giờ|hen gio/.test(lb) && vis(ds[i])) { return ds[i]; }
    }
    // Nam trong menu "..." da bung ra.
    return qa(doc, '[role="menuitem"]').filter(function (e) {
      return vis(e) && /^(schedule( post)?|lên lịch( bài đăng)?|hẹn giờ)$/i.test(chuNut(e));
    })[0] || null;
  }
  /** Nut "..." cua thanh cong cu o soan -- X co the giau nut lich trong do. */
  function nutThem(doc) {
    var khoi = khoiSoan(oSoan(doc));
    return khoi ? qa(khoi, 'button,[role="button"]').filter(function (e) {
      return vis(e) && /^(more|more options|thêm|xem thêm|tùy chọn khác)$/i.test(e.getAttribute("aria-label") || "");
    })[0] || null : null;
  }
  function dumpToolbar(doc) {
    // Liet ke nut trong thanh cong cu composer de biet acc nay hien gi (testid + aria-label).
    var tb = q(doc, '[data-testid="toolBar"]');
    var goc = tb || doc;
    var ds = Array.prototype.slice.call(goc.querySelectorAll('[data-testid],[aria-label]'));
    var ra = [];
    for (var i = 0; i < ds.length && ra.length < 24; i++) {
      var e = ds[i];
      var tid = e.getAttribute("data-testid") || "";
      var al = (e.getAttribute("aria-label") || "").slice(0, 20);
      if (tid || al) { ra.push((tid ? tid : "") + (al ? "(" + al + ")" : "") + (vis(e) ? "" : "·an")); }
    }
    return (tb ? "toolBar: " : "noToolBar: ") + ra.join(" ");
  }
  function nutXacNhanLich(doc) {
    return q(doc, '[data-testid="scheduledConfirmationPrimaryAction"]')
        || nutTheoChu(doc, /^(confirm|xác nhận|xac nhan|cập nhật|cap nhat|update|done|xong)$/i);
  }
  function dumpNutLich(doc) {
    // Liet ke nut trong hop lich (testid + chu) de biet dau la Confirm that.
    var hop = q(doc, '[role="dialog"]') || q(doc, '[aria-modal="true"]') || doc;
    var ds = Array.prototype.slice.call(hop.querySelectorAll('[role="button"],button'));
    var ra = [];
    for (var i = 0; i < ds.length && ra.length < 14; i++) {
      var e = ds[i];
      var t = (e.innerText || "").replace(/\s+/g, " ").trim().slice(0, 18);
      var tid = e.getAttribute("data-testid") || "";
      var al = (e.getAttribute("aria-label") || "").slice(0, 18);
      if (t || tid || al) {
        ra.push((tid ? tid + ":" : "") + (t || al) + (vis(e) ? "" : "·an"));
      }
    }
    return (q(doc, '[role="dialog"]') ? "dlg[" : "nodlg[") + ra.join(" | ") + "]";
  }
  function selectsLich(doc) {
    // Hop lich X dung cac <select> that (Month/Day/Year/Hour/Minute/AM-PM).
    return Array.prototype.slice.call(doc.querySelectorAll('select'));
  }
  function moTaSelects(sels) {
    return sels.map(function (s) {
      var opts = Array.prototype.slice.call(s.options || []);
      var lb = s.getAttribute("aria-label") || s.getAttribute("id") || s.name || "?";
      var dau = opts[0] ? (opts[0].value + "/" + (opts[0].text || "").slice(0, 6)) : "";
      var cuoi = opts[opts.length - 1] ? opts[opts.length - 1].value : "";
      return lb.slice(0, 16) + "[" + opts.length + ":" + dau + ".." + cuoi + "]";
    }).join(" ");
  }
  function dumpLich(doc) {
    var sels = selectsLich(doc);
    return "selects=" + sels.length + " | " + moTaSelects(sels)
      + " | confirm=" + (nutXacNhanLich(doc) ? "1" : "0");
  }
  function datSelect(win, sel, val) {
    try {
      var set = Object.getOwnPropertyDescriptor(win.HTMLSelectElement.prototype, "value").set;
      set.call(sel, String(val));
    } catch (e) { try { sel.value = String(val); } catch (e2) {} }
    try { sel.dispatchEvent(new win.Event("input", { bubbles: true })); } catch (e) {}
    try { sel.dispatchEvent(new win.Event("change", { bubbles: true })); } catch (e) {}
  }
  function chonSo(win, sel, so) {
    var opts = Array.prototype.slice.call(sel.options || []);
    for (var i = 0; i < opts.length; i++) {
      var o = opts[i];
      if (String(o.value) === String(so) || parseInt(o.value, 10) === so
          || (o.text || "").trim() === String(so) || parseInt(o.text, 10) === so) {
        datSelect(win, sel, o.value); return o.value;
      }
    }
    return "";
  }
  function chonChu(win, sel, re) {
    var opts = Array.prototype.slice.call(sel.options || []);
    for (var i = 0; i < opts.length; i++) {
      if (re.test(opts[i].value) || re.test((opts[i].text || "").trim())) {
        datSelect(win, sel, opts[i].value); return opts[i].value;
      }
    }
    return "";
  }
  function loaiSelect(sel) {
    // X dung <select id="SELECTOR_1..6"> (khong nhan Month/Day/...). Moi select co 1 option TRONG
    // o dau -> so option lech +1; phan loai theo GIA TRI LON NHAT (bo qua option trong):
    //   co ten thang -> Month; 2 option (am/pm) -> AM/PM; max>=2000 -> Year; max 1..12 -> Hour
    //   (Month da loc truoc bang ten thang); max 13..31 -> Day; max 32..59 -> Minute.
    // DA DO THAT (05/10, ReginaldVevadh): Day 32 option -> truot "n<=31" cu; Hour n=13 -> lot nham
    // nhanh "ngay" cu. Nen KHONG dua vao SO LUONG option nua.
    var lb = ((sel.getAttribute("aria-label") || sel.getAttribute("id") || sel.name || "") + "").toLowerCase();
    var opts = Array.prototype.slice.call(sel.options || []);
    var maxv = 0, coTenThang = false, coAmPm = false;
    for (var k = 0; k < opts.length; k++) {
      var vv = parseInt(opts[k].value, 10); if (!isNaN(vv) && vv > maxv) { maxv = vv; }
      if (/jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|thá/i.test(opts[k].text || "")) { coTenThang = true; }
      var tv = ((opts[k].value || "") + " " + (opts[k].text || "")).toLowerCase();
      if (/\bam\b|\bpm\b|a\.m|p\.m/.test(tv)) { coAmPm = true; }
    }
    if (/month|tháng/.test(lb)) { return "thang"; }
    if (/\bday\b|ngày/.test(lb)) { return "ngay"; }
    if (/year|năm/.test(lb)) { return "nam"; }
    if (/hour|giờ/.test(lb)) { return "gio"; }
    if (/min|phút/.test(lb)) { return "phut"; }
    if (/am\s*\/?\s*pm|meridi/.test(lb)) { return "buoi"; }
    if (coTenThang) { return "thang"; }
    if (coAmPm || opts.length === 2) { return "buoi"; }
    if (maxv >= 2000) { return "nam"; }
    if (maxv >= 32) { return "phut"; }
    if (maxv >= 13) { return "ngay"; }
    if (maxv >= 1) { return "gio"; }
    return "";
  }
  function docMacDinh(sels) {
    // Gia tri X DIEN SAN (truoc khi tool ghi de) = "bay gio" theo MUI GIO cua tai khoan X.
    var ra = [];
    for (var i = 0; i < sels.length; i++) {
      var s0 = sels[i], k = loaiSelect(s0);
      var o0 = s0.options && s0.selectedIndex >= 0 ? s0.options[s0.selectedIndex] : null;
      ra.push((k || "?") + "=" + (o0 ? ((o0.text || o0.value || "").trim().slice(0, 10)) : ""));
    }
    return ra.join(" ");
  }
  function dienLich(win, doc, sels, lich) {
    var ra = [];
    for (var i = 0; i < sels.length; i++) {
      var s = sels[i], kind = loaiSelect(s), got = "";
      if (kind === "thang") {
        got = chonChu(win, s, new RegExp("^\\s*" + THANG_EN[lich.thang - 1], "i"));
        if (!got && s.options && s.options.length >= lich.thang) {   // fallback: value 0-based -> theo vi tri
          got = s.options[lich.thang - 1].value; datSelect(win, s, got);
        }
      } else if (kind === "ngay") { got = chonSo(win, s, lich.ngay); }
      else if (kind === "nam") { got = chonSo(win, s, lich.nam); }
      else if (kind === "gio") { got = chonSo(win, s, lich.gio12); }
      else if (kind === "phut") { got = chonSo(win, s, lich.phut); }
      else if (kind === "buoi") { got = chonChu(win, s, new RegExp("^" + lich.buoi + "$", "i")); }
      ra.push((kind || "?") + "=" + (got || "?"));
    }
    return ra.join(" ");
  }

  // ---- hop lich KIEU MOI (X doi 12/2026): bang lich thang + danh sach gio + nut Schedule ------
  function hien(e) { try { return e.getClientRects().length > 0; } catch (x) { return false; } }
  function gonChu(e) { return ((e && e.textContent) || "").replace(/\s+/g, " ").trim(); }
  /** Cac o ngay 1..cuoi thang, theo thu tu. Bang co lan ngay thang truoc/sau nen lay day 1,2,3... dau tien. */
  function oNgay(goc) {
    var la = qa(goc, "*").filter(function (e) {
      var t = gonChu(e);
      return /^\d{1,2}$/.test(t) && !Array.prototype.some.call(e.children, function (c) { return gonChu(c) === t; }) && hien(e);
    });
    for (var i = 0; i + 28 <= la.length; i++) {
      var n = 0;
      while (n < 31 && i + n < la.length && Number(gonChu(la[i + n])) === n + 1) { n++; }
      if (n >= 28) { return la.slice(i, i + n); }
    }
    return [];
  }
  /** Bang lich chua nut e (leo len toi da 12 cap), null neu e khong nam trong hop lich. */
  function lichQuanh(e) {
    for (var i = 0; e && i < 12 && !/^(BODY|MAIN)$/.test(e.tagName); e = e.parentElement, i++) {
      if (oNgay(e).length) { return e; }
    }
    return null;
  }
  function nutChotLich(hop) {
    return qa(hop, 'button,[role="button"]').filter(function (e) {
      return vis(e) && /^(schedule|confirm|update|lên lịch|xác nhận|cập nhật)$/i.test(chuNut(e));
    }).pop() || null;
  }
  function hopLichMoi(doc) {
    var ds = qa(doc, 'button,[role="button"]').filter(function (e) {
      return vis(e) && /^(schedule|confirm|update|lên lịch|xác nhận|cập nhật)$/i.test(chuNut(e));
    });
    for (var i = ds.length - 1; i >= 0; i--) { var h = lichQuanh(ds[i]); if (h) { return h; } }
    return null;
  }
  /** Chu "December 2026" / "Tháng 12 2026" tren dau bang lich -> {thang, nam, el}. */
  function docThangNam(hop) {
    var ds = qa(hop, "*");
    for (var i = ds.length - 1; i >= 0; i--) {
      var t = gonChu(ds[i]).toLowerCase(), m = /^([a-z]{3,9})\.?,? ?(\d{4})$/.exec(t), th = 0;
      if (m) { for (var k = 0; k < 12; k++) { if (THANG_EN[k].indexOf(m[1]) === 0) { th = k + 1; } } }
      else { m = /^tháng (\d{1,2}),?(?: năm)? (\d{4})$/.exec(t); if (m) { th = Number(m[1]); } }
      if (m && th && hien(ds[i])) { return { thang: th, nam: Number(m[2]), el: ds[i] }; }
    }
    return null;
  }
  function muiTen(hop, dau, toi) {
    var r = dau.getBoundingClientRect(), re = toi ? /next|tiếp|sau/i : /prev|trước/i;
    var ds = qa(hop, 'button,[role="button"]').filter(function (e) { return hien(e) && !e.contains(dau) && !dau.contains(e); });
    var nhan = ds.filter(function (e) { return re.test(e.getAttribute("aria-label") || ""); })[0];
    return nhan || ds.filter(function (e) {
      var b = e.getBoundingClientRect();
      return Math.abs(b.top + b.height / 2 - r.top - r.height / 2) < 20 && (toi ? b.left >= r.right - 2 : b.right <= r.left + 2);
    }).sort(function (a, b) {
      var d = a.getBoundingClientRect().left - b.getBoundingClientRect().left; return toi ? d : -d;
    })[0] || null;
  }
  function nutCua(e) { return e.closest('button,[role="button"],[role="option"],[role="gridcell"],li,td') || e; }
  function mau(win, e, gia) {
    // Nen mo duoi 50% (vet re chuot) khong tinh la mau -> khong nham o dang re chuot voi o duoc chon.
    var c = win.getComputedStyle(e, gia).backgroundColor || "", s = (c.match(/-?[\d.]+(?:e-?\d+)?/g) || []).map(Number);
    if (s.length < 3 || (s.length > 3 && s[3] < 0.5)) { return null; }
    if (/^rgb/.test(c)) { return s.slice(0, 3); }
    if (/^color\(srgb/.test(c)) { return s.slice(0, 3).map(function (x) { return x * 255; }); }
    var l = /^okl/.test(c) ? s[0] * 255 : /^l(ab|ch)/.test(c) ? s[0] * 2.55 : -1;
    if (l < 0) { return null; }
    var dam = (/ch\(/.test(c) ? s[1] : Math.sqrt(s[1] * s[1] + s[2] * s[2])) * (/^okl/.test(c) ? 800 : 2);
    return [l + dam, l, l];                // chi can biet DAM hay NHAT mau, khong can dung sac
  }
  /** O dang duoc CHON khong (ngay / gio): theo aria, khong co thi theo nen mau noi bat. */
  function noiBat(win, hop, el) {
    var t = gonChu(el), ds = [];
    for (var e = el; e && e !== hop && gonChu(e) === t; e = e.parentElement) { ds.push(e); }
    if (ds.length) { qa(ds[ds.length - 1], "*").forEach(function (c) { if (ds.indexOf(c) < 0) { ds.push(c); } }); }
    var nen = null;
    for (var p = hop; p && !nen; p = p.parentElement) { nen = mau(win, p, null); }
    var sang = function (c) { return (c[0] + c[1] + c[2]) / 3; };
    return ds.some(function (x) {
      if (["aria-selected", "aria-checked", "aria-pressed", "data-selected"].some(function (a) { return x.getAttribute(a) === "true"; })
          || /^(checked|on|active|selected)$/.test(x.getAttribute("data-state") || "")) { return true; }
      return [mau(win, x, null), mau(win, x, "::before"), mau(win, x, "::after")].some(function (c) {
        return c && (Math.max(c[0], c[1], c[2]) - Math.min(c[0], c[1], c[2]) >= 60 || (nen && Math.abs(sang(c) - sang(nen)) > 120));
      });
    });
  }
  function dongGio(hop) {
    return qa(hop, "*").filter(function (e) {
      var t = gonChu(e);
      return /^\d{1,2}:\d{2}( ?[AP]\.?M\.?)?$/i.test(t) && hien(e) &&
        !Array.prototype.some.call(e.children, function (c) { return gonChu(c) === t; });
    });
  }
  /** "09:05 pm" / "21:05" -> phut trong ngay. null neu thieu AM/PM ma danh sach dung AM/PM. */
  function phutCua(t, co12) {
    var m = /^(\d{1,2}):(\d{2}) ?(?:([AP])\.?M\.?)?$/i.exec(t);
    if (!m || (co12 && !m[3])) { return null; }
    return (m[3] ? Number(m[1]) % 12 + (/p/i.test(m[3]) ? 12 : 0) : Number(m[1])) * 60 + Number(m[2]);
  }
  function datO(win, o, gt) {
    try { o.focus(); } catch (e) {}
    try { Object.getOwnPropertyDescriptor(win.HTMLInputElement.prototype, "value").set.call(o, gt); } catch (e) { o.value = gt; }
    ["input", "change"].forEach(function (t) { o.dispatchEvent(new win.Event(t, { bubbles: true })); });
    try { o.blur(); } catch (e) {}
  }
  /** MOT nhip dien hop lich. "" = lam tiep nhip sau, "ok" = da dung ngay + gio, khac = ly do hong. */
  function nhipLichMoi(win, doc, lich, st) {
    var hop = hopLichMoi(doc);
    if (!hop) { st.mat++; return st.mat > 5 ? "hộp lịch tự đóng mất" : ""; }
    st.mat = 0;
    var tn = docThangNam(hop);
    if (!tn) { return "không đọc được tháng trên hộp lịch"; }
    var lech = lich.nam * 12 + lich.thang - tn.nam * 12 - tn.thang;
    if (lech) {
      var mt = muiTen(hop, tn.el, lech > 0);
      if (!mt || mt.disabled || st.thang++ > 24) { return "không chuyển được lịch sang tháng " + lich.thang + "/" + lich.nam; }
      clickReal(win, mt);
      return "";
    }
    var o = oNgay(hop)[lich.ngay - 1];
    if (!o) { return "không thấy ngày " + lich.ngay + " trên hộp lịch"; }
    if (!noiBat(win, hop, o)) {
      var nut = nutCua(o);
      if (nut.disabled || nut.getAttribute("aria-disabled") === "true") { return "ngày " + lich.ngay + "/" + lich.thang + " đã qua, X không cho chọn"; }
      if (st.ngay++ >= 3) { return "bấm ngày " + lich.ngay + " mà hộp lịch không nhận"; }
      clickReal(win, nut);
      return "";
    }
    var h24 = lich.gio12 % 12 + (lich.buoi === "PM" ? 12 : 0), dich = h24 * 60 + lich.phut;
    var hai = function (n) { return (n < 10 ? "0" : "") + n; };
    var ds = dongGio(hop), co12 = ds.some(function (e) { return /m/i.test(gonChu(e)); });
    var chon = ds.filter(function (e) { return noiBat(win, hop, e); })[0];
    var oin = qa(hop, "input").filter(function (e) { return hien(e) && !/^(checkbox|radio|file|hidden)$/.test(e.type); });
    var dung = chon ? phutCua(gonChu(chon), co12) === dich
                    : !!(oin[0] && oin[0].type === "time" && oin[0].value.slice(0, 5) === hai(h24) + ":" + hai(lich.phut));
    if (dung) { return "ok"; }
    if (st.gio++ >= 5) { return "không chọn được giờ " + hai(h24) + ":" + hai(lich.phut) + " (hộp lịch đang để " + (chon ? gonChu(chon) : "?") + ")"; }
    var san = ds.filter(function (e) { return phutCua(gonChu(e), co12) === dich; })[0];
    var kieu12 = st.gio % 2 === 0;        // o chu khong ro kieu 24h hay AM/PM -> lan luot thu hai kieu
    if (san) { clickReal(win, nutCua(san)); }
    else if (oin.length === 1) {
      datO(win, oin[0], oin[0].type === "time" || !kieu12 ? hai(h24) + ":" + hai(lich.phut)
                                                          : lich.gio12 + ":" + hai(lich.phut) + " " + lich.buoi);
    } else if (oin.length === 2) {
      datO(win, oin[0], hai(kieu12 ? lich.gio12 : h24)); datO(win, oin[1], hai(lich.phut));
    }
    return "";
  }

  // ---- luong chinh ---------------------------------------------------------------------
  function onPage(win) {
    var cmd = getCommand();
    if (!cmd || cmd.action !== "xpost") { return; }
    // Chi chay tren x.com: truoc do tool mo trang KIEM VPN (ipinfo) -- o do khong co
    // o soan, de chay thi sau 30s bao nham "no-composer".
    if (!/x\.com|twitter\.com/i.test(win.location.href)) { return; }
    // MOT LENH DANG CHI CHAY MOT LAN: (a) trong tien trinh nay — trang x.com tai lai khong lam lai
    // tu dau; (b) giua cac tien trinh — Firefox mo them tien trinh noi dung cho x.com, ban agent
    // thu hai gan video + bam Post lan nua = BAI TRUNG. Cha giu giay phep (qlfpxp:claim).
    var khoaLenh = JSON.stringify(cmd);
    if (DA_CHAY_LENH === khoaLenh) { return; }
    if (!xinQuyen()) { return; }
    DA_CHAY_LENH = khoaLenh;
    CHE_DO = "";
    // Trang nay bi THAY (chuyen huong / tai lai) TRUOC khi bam Post -> nha quyen cho trang moi
    // lam tiep. Da bam Post roi thi GIU (cha cam moi ban khac chay lai lenh nay -> khong dang trung).
    var daBamPost = false;
    try {
      win.addEventListener("pagehide", function () {
        if (daBamPost) { return; }
        DA_CHAY_LENH = "";
        try { sendAsyncMessage("qlfpxp:nha", { tok: TOK }); } catch (e) {}
      }, { once: true });
    } catch (eP) {}
    var doc = win.document;
    var step = cmd.delay || 1200, waited = 0, cap = cmd.timeout || 300000;
    var buoc = "cho-composer";      // -> dien-chu -> xin-file -> cho-media -> bam-dang -> cho-xong
    var choComposer = 0, choMedia = 0, choNut = 0, choXong = 0, daBaoDump = false;
    var lanDienChu = 0;
    var thuCho = 0;
    var ptCuoi = "";
    var tbCuoi = "";
    var daDien = false, choKiem = 0;
    var choLich = 0;
    var choSau = 0;
    var daDatLich = false;
    var ketLich = "";
    var daMoSoan = false, daMoThem = false;
    var kieuMoi = false, daGan = false, choChot = 0;      // hop lich kieu moi: dinh video TRUOC, hen gio SAU
    var stLich = { mat: 0, thang: 0, ngay: 0, gio: 0 };
    function tiepTheo() {
      // CO LICH -> dat lich TRUOC khi dinh video: chuyen sang man lich ca trang roi quay lai se
      // lam RUNG media da dinh (da do that 05/10). Dat lich xong, composer ve, moi dinh video.
      if (cmd.lich && !daDatLich && !kieuMoi) { return "mo-lich"; }
      if (cmd.path) { return "xin-file"; }
      if (cmd.dry) { return "thu-doc"; }
      return "bam-dang";
    }
    function sauKhiDatLich() {
      if (cmd.path) { return "xin-file"; }
      if (cmd.dry) { return "thu-doc"; }
      return "bam-dang";
    }

    win.setTimeout(function tick() {
      try {
        var url = win.location.href;
        var man = xpPhanLoai(url, txt(doc));
        if (man === "x-login") { report("logged-out", url.slice(0, 70)); return; }
        if (man === "x-locked") { report("x-locked", url.slice(0, 70)); return; }
        // GIOI HAN DANG TRONG NGAY: kiem MOI nhip (banner co san tren trang -> khong phi cong tai
        // video; hien ra sau khi bam Post -> bai KHONG len, tuyet doi khong coi la da dang).
        if (xpGioiHan(txt(doc))) { report("daily-limit", "X: You've hit the daily post limit (buoc " + buoc + ")"); return; }

        if (buoc === "cho-composer") {
          var composer = oSoan(doc), hop = hopSoan(doc);
          // /compose/post: o dau trang co the ve TRUOC hop thoai -> doi hop, khong vo nham o duoi.
          if (composer && !hop && /\/compose\//.test(url) && choComposer < 8000) { composer = null; }
          if (!composer) {
            choComposer += step;
            var mo = !daMoSoan && choComposer >= 10000 ? nutMoSoan(doc) : null;
            if (mo) {
              daMoSoan = true;
              report("seen", "trang không vẽ sẵn ô soạn bài -> bấm nút mở ô soạn");
              clickReal(win, mo);
            }
            if (choComposer > 35000) {
              if (!daBaoDump) { daBaoDump = true; report("seen", man + " | " + url.slice(0, 70) + " | " + dump(doc)); }
              report("no-composer", dump(doc) + " | " + banDo(doc));
              return;
            }
          } else {
            CHE_DO = hop ? "hop" : "trang";
            report("seen", "composer ok (" + CHE_DO + ") | " + dump(doc));
            buoc = "dien-chu";
          }
        } else if (buoc === "dien-chu") {
          // GO MOT LAN, KIEM O NHIP SAU. LOI CU (do that 29/09, 2/2 lan): kiem NGAY sau khi go,
          // DraftJS chua ve lai -> tuong chua vao -> go lan 2 -> caption LAP. Gio: cho nhip sau
          // moi dem; 1 lan = xong; >=2 lan = xoa sach go lai; van trong sau 3 nhip = xoa roi go lai.
          var c2 = oSoan(doc);
          var nd = (cmd.text || "").trim();
          if (c2 && nd) {
            if (!daDien) {
              if (lanDienChu > 0) { xoaOSoan(win, doc, c2); }
              dienChu(win, doc, c2, cmd.text);
              lanDienChu++; daDien = true; choKiem = 0;
            } else {
              choKiem++;
              var dem2 = demLap(c2, nd);
              if (dem2 === 1) {
                report("text-filled", "lần gõ " + lanDienChu);
                buoc = tiepTheo();
              } else if (lanDienChu >= 4) {
                report("text-filled", "không xác minh được (" + dem2 + " lần) sau " + lanDienChu + " lần gõ");
                buoc = tiepTheo();
              } else if (dem2 >= 2 || choKiem >= 3) {
                report("seen", (dem2 >= 2 ? "caption LẶP " + dem2 + " lần" : "chữ chưa vào") +
                  " -> xoá sạch, gõ lại (lần " + (lanDienChu + 1) + ")");
                daDien = false;
              }
            }
          } else {
            buoc = tiepTheo();
          }
        } else if (buoc === "thu-doc") {
          // CHE DO THU (khong dang): cho DraftJS ve xong roi doc lai o soan, dem so lan chu lap.
          thuCho++;
          if (thuCho >= 3) {
            var c3 = oSoan(doc), noi = chuO(c3);
            var mau3 = (cmd.text || "").trim().slice(0, 20), dem = 0, vt = noi.indexOf(mau3);
            while (mau3 && vt >= 0) { dem++; vt = noi.indexOf(mau3, vt + mau3.length); }
            report("dry-done", JSON.stringify({ lan: dem, lan_dien: lanDienChu, noi_dung: noi.slice(0, 400) }));
            return;
          }
        } else if (buoc === "xin-file") {
          buoc = "cho-file";
          report("seen", "xin file: " + (cmd.path || "").slice(-60));
          xinFile(cmd.path, function (d) {
            if (!d.ok) { report("file-error", d.error || "khong doc duoc file"); return; }
            if (!ganFile(win, doc, d, cmd)) { report("file-error", "khong gan duoc file vao composer"); return; }
            buoc = "cho-media";
          });
        } else if (buoc === "cho-media") {
          if (coMediaDinhKem(doc)) {
            report("media-attached", "");
            daGan = true;
            buoc = "bam-dang";
          } else {
            choMedia += step;
            var tb = thongBaoTrang(doc);
            if (tb && tb !== tbCuoi) { tbCuoi = tb; report("seen", "cho-media thong bao: " + tb); }
            // X TU CHOI media (vd video dai hon 2:20 voi acc thuong): bao NGAY, khong ngoi cho 90s.
            if (/media failed to load|couldn.?t upload|video is too long|too long|không tải được|quá dài/i.test(tb)) {
              report("media-rejected", tb);
              return;
            }
            if (choMedia > 90000) {
              report("file-error", "media khong hien trong composer" + (tbCuoi ? " — X báo: " + tbCuoi : "") + " | " + dump(doc) + " | " + banDo(doc));
              return;
            }
          }
        } else if (buoc === "mo-lich") {
          var nutL = nutMoLich(doc);
          if (hopLichMoi(doc)) { buoc = "dien-lich"; choLich = 0; }     // dang mo san: bam nua la dong
          else if (nutL) {
            clickReal(win, nutL);
            report("schedule-open", dumpLich(doc));
            buoc = "dien-lich"; choLich = 0;
          } else {
            choLich += step;
            var nutT = !daMoThem && choLich >= 6000 ? nutThem(doc) : null;
            if (nutT) { daMoThem = true; report("seen", "không thấy nút lịch -> mở menu ..."); clickReal(win, nutT); }
            if (choLich > 30000) { report("schedule-failed", "không thấy nút lịch | " + dumpToolbar(doc) + " | " + dump(doc)); return; }
            else if (choLich % 10000 < step) { report("seen", "chờ nút lịch " + Math.round(choLich / 1000) + "s | " + dumpToolbar(doc)); }
          }
        } else if (buoc === "dien-lich") {
          var sels = selectsLich(doc);
          if (sels.length >= 5) {
            var macDinh = docMacDinh(sels);
            var ket = dienLich(win, doc, sels, cmd.lich);
            ketLich = ket + " || X điền sẵn: " + macDinh;
            report("schedule-filled", ketLich + " || " + moTaSelects(sels));
            var thieu = lichThieu(ket);
            if (thieu) {
              // Bam Confirm luc nay = hen SAI GIO ma khong ai biet.
              report("schedule-failed", "hộp lịch của X không chọn được: " + thieu + " (" + ket + ") — không đặt để khỏi sai giờ");
              return;
            }
            buoc = "xac-nhan-lich"; choLich = 0;
          } else if (hopLichMoi(doc)) {
            // Nut Schedule cua hop nay co the DAT LUON bai -> chua dinh video ma bam la len bai chi co chu.
            kieuMoi = true; choLich = 0;
            buoc = cmd.path && !daGan ? "xin-file" : "lich-moi";
            report("seen", "hộp lịch kiểu mới -> " + (buoc === "xin-file" ? "đính video trước" : "điền ngày giờ"));
          } else {
            choLich += step;
            if (choLich > 15000) { report("schedule-failed", "không thấy ô chọn ngày/giờ (selects=" + sels.length + ") | " + dump(doc) + " | " + banDo(doc)); return; }
          }
        } else if (buoc === "lich-moi") {
          var ketM = nhipLichMoi(win, doc, cmd.lich, stLich);
          if (ketM === "ok") {
            var hopM = hopLichMoi(doc), nutM = nutChotLich(hopM);
            var tz = (/(GMT|UTC)\s?[+\-\u2212]?\s?\d*(:\d+)?/.exec(hopM.innerText || "") || ["?"])[0];
            if (cmd.dry) { report("dry-done", JSON.stringify({ lich: cmd.lich, mui_gio: tz })); return; }
            if (nutM.disabled || nutM.getAttribute("aria-disabled") === "true") {
              choChot += step;
              if (choChot > 12000) { report("schedule-failed", "nút Schedule trong hộp lịch không bấm được (giờ hẹn đã qua theo múi giờ " + tz + "?)"); return; }
            } else {
              // Bam la co the LEN LICH LUON -> khoa lai nhu da bam Post, khong de ban khac lam lai.
              daBamPost = true; daDatLich = true;
              try { sendSyncMessage("qlfpxp:dabam", { tok: TOK }); } catch (eM) {}
              clickReal(win, nutM);
              report("schedule-confirmed", cmd.lich.nhan + " || múi giờ của trang: " + tz);
              buoc = "sau-lich-moi"; choSau = 0;
            }
          } else if (ketM) {
            report("schedule-failed", ketM + " | " + banDo(doc));
            return;
          }
        } else if (buoc === "sau-lich-moi") {
          // Bam Schedule trong hop: hoac X dat luon (o soan trong), hoac chi doi nut Post -> Schedule.
          choSau += step;
          var het = !chuO(oSoan(doc)).trim() && !coMediaDinhKem(doc);
          if (choSau >= step * 2 && (het || xpDaLenLich(thongBaoTrang(doc)))) { report("scheduled-done", ""); return; }
          if (!het && !hopLichMoi(doc) && nutDangBam(doc) && laNutLenLich(doc)) {
            clickReal(win, nutDang(doc));
            report("post-clicked", "bấm Schedule");
            buoc = "cho-xong";
          } else if (choSau > 30000) {
            report("schedule-failed", (hopLichMoi(doc) ? "bấm Schedule mà hộp lịch không đóng"
              : "bấm Schedule xong mà nút vẫn là \"" + chuNut(nutDang(doc)) + "\" — lịch chưa được áp, KHÔNG bấm để khỏi đăng ngay")
              + " | " + thongBaoTrang(doc) + " | " + banDo(doc));
            return;
          }
        } else if (buoc === "xac-nhan-lich") {
          var xn = nutXacNhanLich(doc);
          if (xn) {
            var nutDS = dumpNutLich(doc);
            var xnMo = (xn.getAttribute("data-testid") || "") + "/" +
              (xn.innerText || "").replace(/\s+/g, " ").trim().slice(0, 18);
            clickReal(win, xn);
            var nd1 = nutDang(doc);
            report("schedule-confirmed", ketLich + " || đã bấm: " + xnMo + " || nút sau Confirm: "
              + (nd1 ? (nd1.innerText || "").replace(/\s+/g, " ").trim().slice(0, 20) : "?")
              + " || nút trong hộp: " + nutDS);
            daDatLich = true;
            buoc = cmd.dry ? "thu-lich" : "sau-lich"; choLich = 0; choSau = 0;
          } else {
            choLich += step;
            if (choLich > 12000) { report("schedule-failed", "không thấy nút Confirm hộp lịch | " + dump(doc)); return; }
          }
        } else if (buoc === "thu-lich") {
          // CHE DO THU + lich: da dien va Confirm, KHONG bam Schedule.
          var nd0 = nutDang(doc);
          report("dry-done", JSON.stringify({ lich: cmd.lich, nut: nd0 ? (nd0.innerText || "").replace(/\s+/g, " ").trim() : "" }));
          return;
        } else if (buoc === "sau-lich") {
          // Hop lich la MAN HINH CA TRANG -> sau Confirm phai CHO composer ve lai moi doc duoc
          // media/nut. Doc ngay lap tuc se thay "trong" va phan nham la mat video.
          choSau += step;
          var coSoan = !!oSoan(doc);
          if (choSau % 5000 < step) {
            report("seen", "sau đặt lịch " + Math.round(choSau / 1000) + "s | soạn=" + (coSoan ? 1 : 0)
              + " | " + dump(doc));
          }
          if (coSoan) {
            var ndSau = (cmd.text || "").trim();
            if (ndSau && demLap(oSoan(doc), ndSau) < 1) {
              // Man lich dung lai composer -> chu cung bay. Go lai roi moi dinh video.
              report("seen", "composer quay lại nhưng MẤT CHỮ — gõ lại trước khi đính video");
              daDien = false; choKiem = 0;
              buoc = "dien-chu";
            } else {
              report("seen", "composer đã quay lại sau đặt lịch — giờ mới đính video");
              buoc = sauKhiDatLich();
            }
          } else if (choSau > 25000) {
            report("schedule-failed", "sau khi đặt lịch, composer không quay lại sau 25s ("
              + dump(doc) + ")");
            return;
          }
        } else if (buoc === "bam-dang") {
          var nut = nutDangBam(doc);
          if (nut && cmd.lich && kieuMoi && !daDatLich) {
            buoc = "mo-lich"; choLich = 0;            // video len xong roi -> gio moi hen gio
          } else if (nut && cmd.dry) {
            // CHE DO THU co video: video da tai xong (nut Post bat) -> bao lai, KHONG bam dang.
            report("dry-done", JSON.stringify({ post_bat: true, pt_cuoi: ptCuoi, giay_cho: Math.round(choNut / 1000),
              lan: demLap(oSoan(doc) || doc.body, cmd.text || ""), lan_dien: lanDienChu }));
            return;
          } else if (nut && cmd.lich && !laNutLenLich(doc)) {
            // Nut da BAT nhung van la "Post" -> lich chua ap. BAM = DANG NGAY (sai hoan toan) -> DUNG.
            report("schedule-failed", "nút vẫn là \"" +
              ((nutDang(doc) || {}).innerText || "").replace(/\s+/g, " ").trim().slice(0, 20) +
              "\" chứ không đổi thành Schedule — lịch chưa được áp, KHÔNG bấm để khỏi đăng ngay.");
            return;
          } else if (nut) {
            daBamPost = true;
            try { sendSyncMessage("qlfpxp:dabam", { tok: TOK }); } catch (eB) {}
            clickReal(win, nut);
            report("post-clicked", cmd.lich ? "bấm Schedule" : "");
            buoc = "cho-xong";
          } else {
            // Nut Post CHUA BAT = video dang tai len / X dang xu ly. Mang yeu co the rat lau:
            // DOC % X hien ("Uploading (20%)") bao ve tool; CHI khi nut Post bat moi bam; khong
            // thi cho TOI DA 15 PHUT (nguoi dung chot 29/09) roi moi bo. Truoc day 4 phut la tat.
            choNut += step;
            var pt = phanTramUpload(txt(doc));
            if (pt && pt !== ptCuoi) { ptCuoi = pt; report("upload-progress", pt); }
            // X co luc HIEN video trong o soan roi moi bao loi (da gap 29/09, video 14.7 phut) ->
            // kiem ca o buoc cho nut Post, khong thi dung cho het 15 phut.
            var tb2 = thongBaoTrang(doc);
            if (/media failed to load|couldn.?t upload|video is too long|too long|không tải được|quá dài/i.test(tb2)) {
              report("media-rejected", tb2);
              return;
            }
            if (choNut % 20000 < step) {
              // Chan doan: chu quanh video + thong bao loi (vd video qua dai voi acc thuong).
              var vung = q(doc, '[data-testid="attachments"]'), bao = q(doc, '[role="alert"]');
              report("seen", "cho-post " + Math.round(choNut / 1000) + "s | " +
                ((vung && vung.innerText) || "").replace(/\s+/g, " ").slice(0, 200) + " | alert: " +
                ((bao && bao.innerText) || "").replace(/\s+/g, " ").slice(0, 200));
            }
            if (choNut > CHO_UPLOAD_TOI_DA) {
              if (cmd.lich) {
                report("schedule-failed", "nút Schedule không bật sau "
                  + Math.round(CHO_UPLOAD_TOI_DA / 60000) + " phút — thường do GIỜ HẸN không hợp lệ với "
                  + "múi giờ của tài khoản X (giờ đã qua) hoặc X chặn đặt lịch. Xem 'X điền sẵn' ở "
                  + "schedule-filled để biết giờ hiện tại theo múi giờ acc.");
                return;
              }
              report("upload-stuck", "chờ " + Math.round(CHO_UPLOAD_TOI_DA / 60000) + " phút nút Post vẫn chưa bật" +
                (ptCuoi ? " (lần cuối: " + ptCuoi + ")" : "") + " | " + dump(doc));
              return;
            }
          }
        } else if (buoc === "cho-xong") {
          choXong += step;
          var body = txt(doc);
          var composer3 = oSoan(doc);
          var trong = !chuO(composer3).trim();
          if (cmd.lich) {
            if (xpDaLenLich(body) || (trong && !coMediaDinhKem(doc) && choXong >= step * 2)) {
              report("scheduled-done", "");
              return;
            }
          } else if (xpDaGui(body) || (trong && !coMediaDinhKem(doc) && choXong >= step * 2)) {
            report("post-done", "");
            return;
          }
          if (/something went wrong|đã xảy ra lỗi|da xay ra loi|whoops/i.test(body)) {
            report("post-error", "X báo lỗi sau khi bấm Đăng");
            return;
          }
          if (choXong > 120000) { report("publish-timeout", "không thấy xác nhận sau khi bấm Đăng"); return; }
        }
      } catch (e) { report("tick-error", String(e)); }
      waited += step;
      if (waited < cap) { win.setTimeout(tick, step); }
    }, 1200);
  }

  var observer = {
    observe: function (subject, topic) {
      if (topic !== "content-document-global-created") { return; }
      var win = subject;
      try {
        if (win.top !== win) { return; }        // composer chi o cua so tren cung
        win.addEventListener("load", function onload() {
          win.removeEventListener("load", onload);
          onPage(win);
        }, { once: true });
      } catch (e) {}
    },
  };
  Services.obs.addObserver(observer, "content-document-global-created");
}
