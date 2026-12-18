/* Process script: dieu khien trang business.facebook.com de dang video.
 *
 * Chay trong TIEN TRINH NOI DUNG, cham thang vao document cua trang. KHONG dung
 * Cu.Sandbox: kieu do da lam crash tab hai lan truoc day khi gan doi tuong co
 * dac quyen vao sandbox mang nguyen tac cua trang.
 *
 * File nay KHONG doc ghi file. Tien trinh noi dung bi ho dieu hanh chan ghi dia
 * (da do: agent chay nhung khong file nao duoc tao). Moi viec doc ghi deu nho
 * tien trinh cha lam ho, noi chuyen qua message manager:
 *
 *   sendSyncMessage("qlfp:cmd")        -> cha doc <profile>/qlfp-upload.json
 *   sendAsyncMessage("qlfp:report")    -> cha ghi <profile>/qlfp-upload-result.json
 *   sendAsyncMessage("qlfp:dump")      -> cha ghi <profile>/qlfp-upload-dump.json
 *
 * Buoc chon file khong lam o day duoc: trang web mo hop thoai cua he dieu hanh,
 * JavaScript khong voi toi. Agent chi bam cho hop thoai hien ra roi bao cho tool
 * biet; tool go duong dan vao (xem core/winfile.py).
 */
"use strict";

// Trong tien trinh cha khong co ham nay -> khong lam gi ca.
if (typeof sendAsyncMessage === "function") {

  var lines = [];

  function report(state, detail) {
    lines.push(state + (detail ? ": " + detail : ""));
    try {
      sendAsyncMessage("qlfp:report", {
        state: state,
        detail: detail || "",
        log: lines.slice(-40),
      });
    } catch (e) {}
  }

  function getCommand() {
    try {
      var answer = sendSyncMessage("qlfp:cmd");
      var raw = answer && answer.length ? answer[0] : "";
      return raw ? JSON.parse(raw) : null;
    } catch (e) { return null; }
  }

  /* ------------------------------------------------------- doc trang co gi */

  function textOf(el) {
    var t = "";
    try { t = (el.innerText || el.textContent || "").trim(); } catch (e) {}
    return t.replace(/\s+/g, " ").slice(0, 60);
  }

  function describe(el) {
    function attr(n) {
      try { return el.getAttribute(n) || ""; } catch (e) { return ""; }
    }
    return {
      tag: el.tagName ? el.tagName.toLowerCase() : "?",
      type: attr("type"),
      role: attr("role"),
      aria: attr("aria-label").slice(0, 80),
      accept: attr("accept").slice(0, 60),
      placeholder: attr("placeholder").slice(0, 60),
      value: (function () { try { return (el.value || "").slice(0, 60); } catch (e) { return ""; } })(),
      editable: attr("contenteditable"),
      text: textOf(el),
      shown: !!el.offsetParent,
    };
  }

  /** Do KY: moi thuoc tinh cua tung nut, de tim dau hieu khong phu thuoc ngon ngu. */
  function dumpButtons(doc) {
    var list = [];
    try {
      list = Array.prototype.slice.call(doc.querySelectorAll('[role="button"], button'));
    } catch (e) {}
    var ra = [];
    for (var i = 0; i < list.length; i++) {
      var el = list[i];
      if (!el.offsetParent) { continue; }
      var attrs = {};
      try {
        for (var j = 0; j < el.attributes.length; j++) {
          var a = el.attributes[j];
          attrs[a.name] = String(a.value).slice(0, 90);
        }
      } catch (e) {}
      var to = [];
      try {
        var p = el.parentElement, n = 0;
        while (p && n < 14) {
          var pa = {};
          if (p.getAttribute("role")) { pa.role = p.getAttribute("role"); }
          if (p.getAttribute("data-testid")) { pa.testid = p.getAttribute("data-testid"); }
          if (p.getAttribute("aria-label")) { pa.aria = p.getAttribute("aria-label").slice(0, 50); }
          to.push(pa);
          p = p.parentElement; n += 1;
        }
      } catch (e) {}
      var r = { text: textOf(el), attrs: attrs, cha: to };
      try {
        var box = el.getBoundingClientRect();
        r.box = [Math.round(box.left), Math.round(box.top),
                 Math.round(box.width), Math.round(box.height)];
        var st = el.ownerDocument.defaultView.getComputedStyle(el);
        r.bg = st.backgroundColor;
      } catch (e) {}
      ra.push(r);
    }
    var files = [];
    try {
      var fi = doc.querySelectorAll('input[type="file"]');
      for (var k = 0; k < fi.length; k++) {
        files.push({ accept: fi[k].getAttribute("accept") || "",
                     multiple: fi[k].hasAttribute("multiple") });
      }
    } catch (e) {}
    try {
      sendAsyncMessage("qlfp:dump",
                       { url: doc.location.href, buttons: ra, files: files });
    } catch (e) {}
    report("dumped", ra.length + " nút, " + files.length + " ô chọn file");
  }

  function dumpPage(doc, im) {
    var out = { url: doc.location ? doc.location.href : "", found: {} };
    var groups = {
      fileInputs: 'input[type="file"]',
      buttons: '[role="button"], button',
      editables: '[contenteditable="true"], textarea',
      texts: 'input[type="text"], input:not([type])',
    };
    for (var key in groups) {
      var list = [];
      try {
        list = Array.prototype.slice.call(doc.querySelectorAll(groups[key]));
      } catch (e) {}
      out.found[key] = list.slice(0, 150).map(describe);
    }
    try { sendAsyncMessage("qlfp:dump", out); } catch (e) {}
    if (im) { return; }              // dump kem theo loi: khong de len trang thai
    report("dumped", out.found.fileInputs.length + " ô chọn file, "
      + out.found.buttons.length + " nút");
  }

  /* ------------------------------------------------------------- dang video */

  function findFileInput(doc) {
    var list = [];
    try {
      list = Array.prototype.slice.call(doc.querySelectorAll('input[type="file"]'));
    } catch (e) { return null; }
    for (var i = 0; i < list.length; i++) {
      var accept = (list[i].getAttribute("accept") || "").toLowerCase();
      if (accept.indexOf("video") !== -1) { return list[i]; }
    }
    return list[0] || null;
  }

  /** Nhet video vao o chon file, khong qua hop thoai he dieu hanh.
   *
   * Da thu duong "bam nut roi go duong dan vao hop thoai Open cua Windows":
   * bap benh -- hop thoai luc hien luc khong, nam o mot tien trinh rieng, va
   * WM_SETTEXT vao o nhap thi hop thoai khong ghi nhan.
   *
   * Duong nay chac chan hon: nho tien trinh CHA doc file (tien trinh noi dung bi
   * chan doc dia) roi dung mozSetFileArray gan vao o chon -- trang thay y het
   * nhu nguoi dung tu chon file. Day cung la cach WebDriver cua Firefox nap file.
   */
  /** Dung File do cha gui sang thanh File dung duoc cho o chon file.
   *
   * Cha co the gui MOT TRONG HAI:
   *   * ``data.file`` -- File tao tu DUONG DAN (do dia do, khong gioi han dung luong);
   *   * ``data.bytes`` -- noi dung nhi phan (duong du phong, toi da 400 MB).
   */
  function fileTuTin(win, data, mime) {
    if (data.file) { return data.file; }
    var bytes = Cu.cloneInto(data.bytes, win);
    return new win.File([bytes], data.name || "file",
                        { type: mime || "application/octet-stream" });
  }

  /** Gan danh sach File vao o chon. mozSetFileArray nhan File cua tien trinh cha;
   *  DataTransfer thi khong, nen uu tien mozSetFileArray.
   */
  function ganFile(win, input, files) {
    if (typeof input.mozSetFileArray === "function") {
      input.mozSetFileArray(files);
    } else {
      var dt = new win.DataTransfer();
      files.forEach(function (f) { dt.items.add(f); });
      input.files = dt.files;
    }
    input.dispatchEvent(new win.Event("input", { bubbles: true }));
    input.dispatchEvent(new win.Event("change", { bubbles: true }));
  }

  function attachFile(win, input, path, done, cmd_mime) {
    var xong = false;

    function nhan(msg) {
      if (xong) { return; }
      xong = true;
      try { removeMessageListener("qlfp:file", nhan); } catch (e) {}
      var data = msg.data || {};
      if (!data.ok) {
        report("file-read-error", data.error || "không đọc được file");
        done(false);
        return;
      }
      try {
        var file = fileTuTin(win, data, cmd_mime);
        ganFile(win, input, [file]);
        report("file-attached", file.name + " (" + file.size + " byte, "
               + (data.cach || "?") + ")");
        try {
          done(true, file);          // dua File ra: duong du phong keo-tha can no
        } catch (e2) {
          report("after-attach-error", String(e2));
        }
      } catch (e) {
        report("attach-error", String(e));
        done(false);
      }
    }

    try {
      addMessageListener("qlfp:file", nhan);
      sendAsyncMessage("qlfp:needfile", { path: path });
    } catch (e) {
      report("ask-file-error", String(e));
      done(false);
    }
  }

  /** Dinh NHIEU file (anh + video) vao mot o chon: doc tuan tu tung file (kenh
   * qlfp:file khong co id nen khong the doc song song), gom lai roi mozSetFileArray
   * mot lan -> thu FB co nhan anh + video chung mot bai khong. ``items`` la mang
   * {path, mime}. done(ok, soFile).
   */
  function attachMany(win, input, items, done) {
    var files = [], k = 0;
    function next() {
      if (k >= items.length) {
        if (!files.length) { done(false, 0); return; }
        try {
          ganFile(win, input, files);
          report("files-attached", files.length + " file");
          done(true, files.length);
        } catch (e) { report("attach-error", String(e)); done(false, 0); }
        return;
      }
      var it = items[k++];
      var got = false;
      function nhan(msg) {
        if (got) { return; } got = true;
        try { removeMessageListener("qlfp:file", nhan); } catch (e) {}
        var data = msg.data || {};
        if (data.ok) {
          try {
            files.push(fileTuTin(win, data, it.mime));
          } catch (e) { report("attach-error", String(e)); }
        } else {
          report("file-read-error", data.error || ("không đọc được " + it.path));
        }
        next();
      }
      try { addMessageListener("qlfp:file", nhan); sendAsyncMessage("qlfp:needfile", { path: it.path }); }
      catch (e) { report("ask-file-error", String(e)); next(); }
    }
    next();
  }

  /** O soan chu cua BAI VIET.
   *
   * Truyen ``hop`` (the hop thoai) thi chi lay o nam TRONG khung hop thoai. Bat
   * buoc phai loc nhu vay tren trang nhom: trang tin cua nhom day o binh luan
   * cung la contenteditable, lay o dau tien la go vao o binh luan cua mot bai
   * nguoi khac -- da do that: chu vao dung o binh luan, bai dang len trong khong.
   */
  function captionBox(doc, win, hop) {
    var list = [];
    try {
      list = Array.prototype.slice.call(
        doc.querySelectorAll('[contenteditable="true"], textarea'));
    } catch (e) { return null; }

    var khung = null;
    if (hop) {
      try { khung = hop.getBoundingClientRect(); } catch (e) {}
    }

    var ung = [];
    for (var i = 0; i < list.length; i++) {
      var el = list[i];
      if (!el.offsetParent) { continue; }
      var box = null;
      try { box = el.getBoundingClientRect(); } catch (e) { continue; }
      if (khung) {
        if (box.left < khung.left - 4 || box.right > khung.right + 4) { continue; }
        if (box.top < khung.top - 4 || box.bottom > khung.bottom + 4) { continue; }
      }
      ung.push({ el: el, top: box.top, left: box.left,
                 trong: boxText(el).trim() === "" });
    }
    if (!ung.length) { return null; }
    if (khung) {
      ung.sort(function (a, b) { return a.top - b.top; });   // tren cung truoc
      return ung[0].el;
    }
    // Fanpage (bulk composer): ban moi (9/2026, giao tung dot A/B) co them cot
    // "Tieu de" TRUOC cot "Mo ta" -- lay o dau tien la go nham vao Tieu de,
    // Mo ta trong tron (da gap tren acc giao dien tieng Viet). Chon o con
    // TRONG (Tieu de thi Facebook dien san ten file), trong so do lay o nam
    // PHAI nhat vi cot Mo ta dung sau cot Tieu de. Ban cu chi co mot o -> van
    // ra dung o do.
    var trong = ung.filter(function (x) { return x.trong; });
    var chon = (trong.length ? trong : ung);
    chon.sort(function (a, b) { return b.left - a.left; });
    return chon[0].el;
  }

  /** DANH SACH o soan ung vien, xep hang: o kha nang la "Mo ta" dung TRUOC.
   *
   * Truoc day chi lay DUNG MOT o -> page nao bay composer khac (cot Tieu de/Mo ta doi cho,
   * o chua kich hoat) la go vao o chet roi bao caption-failed du video da len
   * (nguoi dung bao 02/10). Gio go hong o nay thi sang o KE TIEP.
   */
  function captionUngVien(doc, win, hop) {
    var list = [];
    try {
      list = Array.prototype.slice.call(
        doc.querySelectorAll('[contenteditable="true"], textarea'));
    } catch (e) { return []; }
    var khung = null;
    if (hop) { try { khung = hop.getBoundingClientRect(); } catch (e) {} }

    var ung = [];
    for (var i = 0; i < list.length; i++) {
      var el = list[i], box = null;
      if (!el.offsetParent) { continue; }
      try { if (TT_HOP && !TT_HOP.contains(el)) { continue; } } catch (eT) {}
      try { box = el.getBoundingClientRect(); } catch (e) { continue; }
      if (box.width < 40 || box.height < 12) { continue; }
      if (khung) {
        if (box.left < khung.left - 4 || box.right > khung.right + 4) { continue; }
        if (box.top < khung.top - 4 || box.bottom > khung.bottom + 4) { continue; }
      }
      ung.push({ el: el, top: box.top, left: box.left, rong: box.width, cao: box.height,
                 trong: boxText(el).trim() === "" });
    }
    // BO UNG VIEN LONG NHAU: o ngoai chua o trong thi go vao o ngoai chu cung roi vao o
    // trong -> tinh la HAI o, go hai lan, mo ta bi LAP (nguoi dung bao 03/10). Giu o TRONG CUNG.
    ung = ung.filter(function (a) {
        for (var j = 0; j < ung.length; j++) {
          if (ung[j].el === a.el) { continue; }
          try {
            if (a.el.contains(ung[j].el)) { return false; }
          } catch (e) {}
        }
        return true;
      });
    // O TRONG truoc (o "Tieu de" thuong da co san ten file), trong do o PHAI nhat truoc
    // (cot Mo ta dung sau cot Tieu de); con lai xep sau de con duong thu tiep.
    ung.sort(function (a, b) {
      if (a.trong !== b.trong) { return a.trong ? -1 : 1; }
      return b.left - a.left;
    });
    return ung;
  }

  /** Mo ta mot o soan de ghi vao nhat ky (chan doan khi go nham o). */
  function taOSoan(x) {
    var el = x.el;
    var nhan = "";
    try {
      nhan = el.getAttribute("aria-label") || el.getAttribute("placeholder")
          || el.getAttribute("data-testid") || "";
    } catch (e) {}
    return (el.tagName || "?").toLowerCase() + (nhan ? "[" + nhan.slice(0, 30) + "]" : "")
        + " " + Math.round(x.rong) + "x" + Math.round(x.cao)
        + " @" + Math.round(x.left) + "," + Math.round(x.top)
        + (x.trong ? " (trống)" : " (có sẵn chữ)");
  }

  function boxText(box) {
    try {
      if (box.tagName.toLowerCase() === "textarea") { return box.value || ""; }
      return (box.innerText || box.textContent || "");
    } catch (e) { return ""; }
  }

  /** O soan co phai DraftJS (composer CU cua Facebook) khong.
   *  Dau hieu: div[data-contents="true"] / [data-editor] / class _5rpu ben trong. */
  function laDraft(box) {
    try {
      return !!(box.querySelector('[data-contents="true"], [data-block="true"]')
                || (box.className || "").indexOf("_5rpu") !== -1
                || box.getAttribute("data-editor"));
    } catch (e) { return false; }
  }

  /** Cho caret vao dung cho trong o soan DraftJS.
   *
   * Cau truc THAT (nguoi dung gui 02/10, o dang RONG):
   *   div[contenteditable] > div[data-contents] > div[data-block] > div._1mf
   *     > span[data-offset-key] > <br data-text="true">
   * Dat caret o cuoi div GOC, hay "sau" the <br>, thi DraftJS bo qua -> phai nam TRONG
   * span[data-offset-key]: co chu thi cuoi text node, rong (chi co <br>) thi offset 0 cua span.
   */
  function diemCaret(box) {
    var span = null;
    try {
      var ds = box.querySelectorAll('span[data-offset-key]');
      span = ds.length ? ds[ds.length - 1] : null;
    } catch (e) {}
    var goc = span || box;
    var n = goc;
    for (var b = 0; b < 12; b++) {
      if (!n || !n.lastChild) { break; }
      if (n.lastChild.nodeType === 1 && (n.lastChild.tagName || "").toLowerCase() === "br") {
        return { node: n, offset: 0 };          // o RONG: caret nam TRONG span, truoc <br>
      }
      n = n.lastChild;
    }
    if (n && n.nodeType === 3) { return { node: n, offset: n.length }; }
    return { node: goc, offset: (goc.childNodes ? goc.childNodes.length : 0) };
  }

  /** Dat con tro vao cuoi o soan. execCommand chi an khi vung chon nam trong o. */
  function focusEnd(win, doc, box) {
    try {
      box.focus();
      if (box.tagName.toLowerCase() === "textarea") {
        box.setSelectionRange(box.value.length, box.value.length);
        return;
      }
      var range = doc.createRange();
      try {
        var d = diemCaret(box);
        range.setStart(d.node, d.offset);
        range.setEnd(d.node, d.offset);
      } catch (e) {
        range.selectNodeContents(box);
        range.collapse(false);
      }
      var sel = win.getSelection();
      sel.removeAllRanges();
      sel.addRange(range);
    } catch (e) {}
  }

  /** XOA SACH o soan truoc khi go.
   *
   * Business Suite TU DIEN san o "Mô tả" = TEN FILE. Truoc day agent dat con tro o CUOI
   * roi chen them caption (cung la ten file) -> mo ta thanh HAI LAN -> Facebook bao
   * "Một bài viết của bạn có tiêu đề quá dài" va khoa nut Dang, trong khi KEO TAY cung
   * video do thi dang binh thuong (nguoi dung bao 01/10).
   */
  /** CLICK THAT vao o soan roi dat con tro: o Lexical cua Facebook co khi chi "song"
   *  sau khi duoc BAM — focus() suong thi go vao khong an (page bay composer khac, 02/10). */
  function bamVaoO(win, box) {
    try {
      var r = box.getBoundingClientRect();
      var cx = r.left + Math.min(40, r.width / 2), cy = r.top + r.height / 2;
      var handle = null;
      try { handle = win.windowUtils.setHandlingUserInput(true); } catch (e) {}
      try {
        ["pointerdown", "mousedown", "pointerup", "mouseup", "click"].forEach(function (t) {
          var E = (t.indexOf("pointer") === 0) ? win.PointerEvent : win.MouseEvent;
          box.dispatchEvent(new E(t, { bubbles: true, cancelable: true,
                                       clientX: cx, clientY: cy, button: 0 }));
        });
      } finally {
        if (handle) { try { handle.destruct(); } catch (e) {} }
      }
      box.focus();
    } catch (e) {}
  }

  /** O THAT se nhan chu: su kien dispatch tren o boc se NOI LEN editor that (DraftJS /
   *  Lexical mount o phan tu khac). Lay ``activeElement`` neu no soan duoc, khong thi lay o boc.
   */
  function oThat(win, doc, box) {
    try {
      var a = doc.activeElement;
      if (a && a !== box && a.offsetParent) {
        var the = (a.tagName || "").toLowerCase();
        if (the === "textarea" || the === "input"
            || a.getAttribute("contenteditable") === "true") {
          return a;
        }
      }
    } catch (e) {}
    return box;
  }

  function xoaOSoan(win, doc, box) {
    var the = (box.tagName || "").toLowerCase();
    // O DA TRONG thi KHONG dung vao: select-all + execCommand delete tren DraftJS sua DOM sau
    // lung React -> editor lech trang thai, bo qua moi thu chen sau do (do that 09/10).
    if (!boxText(box).replace(/\s+/g, "")) { return; }
    try {
      box.focus();
      if (the === "textarea" || the === "input") {
        box.value = "";
        box.dispatchEvent(new win.Event("input", { bubbles: true }));
        return;
      }
      var range = doc.createRange();
      range.selectNodeContents(box);
      var sel = win.getSelection();
      sel.removeAllRanges();
      sel.addRange(range);
      try { doc.execCommand("delete", false, null); } catch (e) {}
      if (boxText(box).trim()) {
        // O soan Lexical bo qua execCommand -> ban su kien xoa that.
        box.dispatchEvent(new win.InputEvent("beforeinput", {
          bubbles: true, cancelable: true, inputType: "deleteContentBackward" }));
        box.dispatchEvent(new win.InputEvent("input", {
          bubbles: true, inputType: "deleteContentBackward" }));
      }
    } catch (e) {}
  }

  /** Xoa SACH moi o ung vien VA o that dang nhan chu -- goi truoc khi go lai / doi o,
   *  khong thi chu cu con nam lai va mo ta bi LAP.
   */
  function xoaHetOSoan(win, doc, ds) {
    for (var i = 0; i < (ds || []).length; i++) {
      try { xoaOSoan(win, doc, ds[i].el); } catch (e) {}
    }
    try {
      var that = oThat(win, doc, null);
      if (that) { xoaOSoan(win, doc, that); }
    } catch (e) {}
  }

  /** ``moc`` xuat hien may lan trong CA KHUNG (hop thoai, khong co thi ca trang).
   *
   * Phai dem o khung chu khong chi trong mot o: chu co the da roi sang o khac (o long
   * nhau / Facebook soi guong) ma dem trong o nay van thay 1 lan.
   */
  function demLapKhung(doc, hop, moc) {
    var goc = hop || (doc && doc.body);
    var chu = "";
    try { chu = (goc && goc.innerText) || ""; } catch (e) { return 0; }
    chu = chu.replace(/\s+/g, " ").trim();
    if (!moc) { return 0; }
    var so = 0, i = chu.indexOf(moc);
    while (i !== -1) { so += 1; i = chu.indexOf(moc, i + moc.length); }
    return so;
  }

  /** So lan ``moc`` xuat hien trong O SOAN THAT (box + editor long ben trong), lay MAX de khong
   *  tinh trung khi long nhau. KHONG dem o XEM TRUOC bai (Business Suite hien song song) -> truoc
   *  day demLapKhung dem ca xem truoc = 2 -> tuong "lap" -> xoa het go lai (nguoi dung bao 08/10:
   *  "nhap mo ta xong lai xoa roi nhap lai"). */
  function lapTrongOSoan(win, doc, box, moc) {
    var a = demLap(box, moc), b = 0;
    try { b = demLap(oThat(win, doc, box), moc); } catch (e) {}
    return Math.max(a, b);
  }

  /** Doan ``moc`` xuat hien may lan trong o -- 2 lan tro len la mo ta bi LAP. */
  function demLap(box, moc) {
    var chu = boxText(box).replace(/\s+/g, " ").trim();
    if (!moc) { return 0; }
    var so = 0, i = chu.indexOf(moc);
    while (i !== -1) { so += 1; i = chu.indexOf(moc, i + moc.length); }
    return so;
  }

  /** Cach 1: go tung chu qua execCommand -- o soan cua Facebook (Lexical) nhan. */
  function typeInsert(win, doc, box, caption) {
    focusEnd(win, doc, box);
    var handle = null;
    try { handle = win.windowUtils.setHandlingUserInput(true); } catch (e) {}
    try {
      if (box.tagName.toLowerCase() === "textarea") {
        box.value = caption;
        box.dispatchEvent(new win.Event("input", { bubbles: true }));
      } else {
        doc.execCommand("insertText", false, caption);
      }
    } catch (e) {
      report("caption-error", String(e));
    } finally {
      if (handle) { try { handle.destruct(); } catch (e) {} }
    }
  }

  /** Cach 2: InputEvent beforeinput+input -- Lexical (o soan FB) NGHE beforeinput.
   * execCommand hay tra TRUE ma o van trong, cach nay moi that su lam chu vao. */
  function beforeInputInsert(win, doc, box, caption) {
    focusEnd(win, doc, box);
    var handle = null;
    try { handle = win.windowUtils.setHandlingUserInput(true); } catch (e) {}
    try {
      box.dispatchEvent(new win.InputEvent("beforeinput", {
        bubbles: true, cancelable: true, inputType: "insertText", data: caption }));
      box.dispatchEvent(new win.InputEvent("input", {
        bubbles: true, inputType: "insertText", data: caption }));
    } catch (e) {
      report("caption-error", String(e));
    } finally {
      if (handle) { try { handle.destruct(); } catch (e) {} }
    }
  }

  /** Cach 3: gia lam thao tac dan. Dung khi cach tren khong an. */
  function pasteInsert(win, doc, box, caption) {
    focusEnd(win, doc, box);
    var handle = null;
    try { handle = win.windowUtils.setHandlingUserInput(true); } catch (e) {}
    try {
      var dt = new win.DataTransfer();
      dt.setData("text/plain", caption);
      box.dispatchEvent(new win.ClipboardEvent("paste", {
        bubbles: true, cancelable: true, clipboardData: dt,
      }));
    } catch (e) {
      report("caption-error", String(e));
    } finally {
      if (handle) { try { handle.destruct(); } catch (e) {} }
    }
  }

  /** Cach 4: go TUNG KY TU (keydown + beforeinput + input + keyup). Cham nhung chac. */
  function perCharInsert(win, doc, box, caption) {
    focusEnd(win, doc, box);
    var handle = null;
    try { handle = win.windowUtils.setHandlingUserInput(true); } catch (e) {}
    try {
      for (var i = 0; i < caption.length; i++) {
        var c = caption[i];
        box.dispatchEvent(new win.KeyboardEvent("keydown", { bubbles: true, cancelable: true, key: c }));
        box.dispatchEvent(new win.InputEvent("beforeinput", { bubbles: true, cancelable: true, inputType: "insertText", data: c }));
        box.dispatchEvent(new win.InputEvent("input", { bubbles: true, inputType: "insertText", data: c }));
        box.dispatchEvent(new win.KeyboardEvent("keyup", { bubbles: true, cancelable: true, key: c }));
      }
    } catch (e) {
      report("caption-error", String(e));
    } finally {
      if (handle) { try { handle.destruct(); } catch (e) {} }
    }
  }

  /** Dien mo ta, ROI DOC LAI xem chu co that su nam trong o khong.
   *
   * Truoc day chi goi execCommand roi bao "xong": bai dang len khong co mot chu
   * nao ma nhat ky van bao dien duoc. O soan cua Facebook do Lexical dieu khien,
   * khong phai lam gi cung an, nen phai kiem lai va thu cach khac neu truot.
   */
  /** Cach 5 (DraftJS tren Firefox): go TUNG KY TU bang KEYPRESS.
   *
   * React dung cho composer cu (DraftJS) KHONG dung `beforeinput` tren Firefox — no dung
   * `keypress` (charCode) de dung ra su kien nhap. Thieu keypress thi go kieu gi o cung
   * tron tro (dung lo loi "go vao nhung o van trong" tren page bay composer cu, 02/10).
   */
  function keypressInsert(win, doc, box, caption) {
    focusEnd(win, doc, box);
    var handle = null;
    try { handle = win.windowUtils.setHandlingUserInput(true); } catch (e) {}
    try {
      for (var i = 0; i < caption.length; i++) {
        var c = caption[i], ma = caption.charCodeAt(i);
        box.dispatchEvent(new win.KeyboardEvent("keydown", {
          bubbles: true, cancelable: true, key: c, charCode: 0, keyCode: 229, which: 229 }));
        box.dispatchEvent(new win.KeyboardEvent("keypress", {
          bubbles: true, cancelable: true, key: c, charCode: ma, keyCode: ma, which: ma }));
        box.dispatchEvent(new win.InputEvent("beforeinput", {
          bubbles: true, cancelable: true, inputType: "insertText", data: c }));
        box.dispatchEvent(new win.InputEvent("input", {
          bubbles: true, inputType: "insertText", data: c }));
        box.dispatchEvent(new win.KeyboardEvent("keyup", {
          bubbles: true, cancelable: true, key: c, charCode: 0, keyCode: ma, which: ma }));
      }
    } catch (e) {
      report("caption-error", String(e));
    } finally {
      if (handle) { try { handle.destruct(); } catch (e) {} }
    }
  }

  /** Chen XUONG DONG bang PHIM Enter (cung ho su kien voi keypress/perChar).
   *
   * TUYET DOI khong dung execCommand o day: do that 09/10 — execCommand insertLineBreak la
   * sua DOM "sau lung" DraftJS, trang thai editor lech -> cac dong sau chen LON CHO
   * (box ra "1s65fs She Te..." dong 3 dung truoc dong 2).
   */
  function xuongDong(win, doc, box) {
    var handle = null;
    try { handle = win.windowUtils.setHandlingUserInput(true); } catch (e) {}
    try {
      box.dispatchEvent(new win.KeyboardEvent("keydown", { bubbles: true, cancelable: true, key: "Enter", keyCode: 13, which: 13 }));
      box.dispatchEvent(new win.KeyboardEvent("keypress", { bubbles: true, cancelable: true, key: "Enter", charCode: 13, keyCode: 13, which: 13 }));
      box.dispatchEvent(new win.InputEvent("beforeinput", { bubbles: true, cancelable: true, inputType: "insertLineBreak" }));
      box.dispatchEvent(new win.InputEvent("input", { bubbles: true, inputType: "insertLineBreak" }));
      box.dispatchEvent(new win.KeyboardEvent("keyup", { bubbles: true, cancelable: true, key: "Enter", keyCode: 13, which: 13 }));
    } catch (e4) {
    } finally {
      if (handle) { try { handle.destruct(); } catch (e5) {} }
    }
  }

  /** Go caption NHIEU DONG theo TUNG DONG mot.
   *
   * DO THAT 09/10 (page 1405714829281548, composer cu): mau thu 10 ky tu KHONG co \n thi
   * execCommand AN, nhung go ca caption 187 ky tu CO \n thi o van TRONG — composer tu choi
   * insertText chua xuong dong. Phai go tung dong + chen xuong dong that giua cac dong.
   * (textarea thi value = caption nhan \n san -> go mot phat.)
   */
  function goTheoDong(win, doc, box, caption, go, xongCb) {
    var laTextarea = false;
    try { laTextarea = box.tagName.toLowerCase() === "textarea"; } catch (e) {}
    // CHI cac cach go TUNG PHIM (keypress/tung-ky-tu) moi cat dong + Enter giua cac dong.
    // Cac cach MOT PHAT (dan that, execCommand, beforeinput, paste) day NGUYEN CUC co \n:
    // tron execCommand/insert voi Enter la DraftJS lech trang thai -> dong lon cho (09/10).
    if (go.batDongBo) {                     // cach tu bao xong (vd copy-dan phai cho khoa)
      go(win, doc, box, caption, function () { if (xongCb) { xongCb(); } });
      return;
    }
    if (caption.indexOf("\n") === -1 || laTextarea || !go.tachDong) {
      go(win, doc, box, caption);
      if (xongCb) { win.setTimeout(xongCb, 0); }
      return;
    }
    // BAT DONG BO tung dong: DraftJS/React ap chu vao state roi VE LAI DOM o nhip sau —
    // go dong ke ngay lap tuc la dat caret tren DOM CU, chu roi vao hu khong (do that 09/10:
    // mau 1 dong an, ca caption nhieu dong go lien tay thi o trong tron).
    var dong = caption.split("\n"), d = 0;
    function conSong() {
      try { if (box.isConnected) { return box; } } catch (e) {}
      try {
        var a = doc.activeElement, the = (a && a.tagName || "").toLowerCase();
        if (a && (a.isContentEditable || the === "textarea" || the === "input")) { box = a; }
      } catch (e2) {}
      return box;
    }
    (function buoc() {
      if (d >= dong.length) { if (xongCb) { win.setTimeout(xongCb, 250); } return; }
      var b = conSong();
      if (d > 0) { focusEnd(win, doc, b); xuongDong(win, doc, b); }
      var chuDong = dong[d];
      d += 1;
      win.setTimeout(function () {
        if (!chuDong || !chuDong.trim()) { win.setTimeout(buoc, 60); return; }
        // DraftJS hay NUOT PHIM DAU TIEN cua MOI dong (sau khi xoa o VA sau moi lan Enter —
        // do that 09/10: "est She Te..." thieu "t"; dong cuoi mat "f" nen moc cuoi truot).
        // -> go toi ky tu dau tien, KIEM ky tu CUOI O = ky tu vua go (2 nhip) roi moi go not.
        var c0 = chuDong.trim()[0];
        var dau = chuDong.slice(0, chuDong.indexOf(c0) + 1);
        var conLai = chuDong.slice(dau.length);
        function daVao() {
          var t = boxText(conSong()).replace(/\s+/g, " ").trim();
          return !!t.length && t.charAt(t.length - 1) === c0;
        }
        go(win, doc, conSong(), dau);
        win.setTimeout(function () {
          function goNot() {
            if (conLai) { go(win, doc, conSong(), conLai); }
            win.setTimeout(buoc, 200);
          }
          if (daVao()) { goNot(); return; }
          win.setTimeout(function () {
            if (!daVao()) { go(win, doc, conSong(), dau); }   // phim dau bi nuot that -> go lai
            goNot();
          }, 220);
        }, 200);
      }, d > 1 ? 200 : 0);
    })();
  }

  /** CHEN CA KHOI bang su kien `textInput` — KHONG dung clipboard (nguoi dung 09/10: chay 100-1000
   *  page thi clipboard chung ca may van co ty le dung nhau).
   *
   * React (ca ban DraftJS cu cua Facebook) dung su kien `textInput` cua trinh duyet de dung ra
   * onBeforeInput khi trinh duyet co TextEvent. Tao bang doc.createEvent tu code dac quyen thi
   * su kien la TRUSTED. Mot su kien mang NGUYEN noi dung .txt = mot lan dan.
   */
  function textInputInsert(win, doc, box, caption) {
    bamVaoO(win, box);
    focusEnd(win, doc, box);
    var handle = null;
    try { handle = win.windowUtils.setHandlingUserInput(true); } catch (eH) {}
    try {
      var ev = doc.createEvent("TextEvent");
      ev.initTextEvent("textInput", true, true, win, caption);
      var dich = doc.activeElement && doc.activeElement.isContentEditable ? doc.activeElement : box;
      dich.dispatchEvent(ev);
    } catch (e) {
      report("caption-error", "textInput: " + String(e).slice(0, 120));
    } finally {
      if (handle) { try { handle.destruct(); } catch (eH2) {} }
    }
  }
  textInputInsert.motLan = true;

  /** DAN BANG CTRL+V THAT (nguoi dung BAT BUOC 09/10: "copy dán hết vào 1 lần").
   *
   * Tien trinh chinh chep caption vao CLIPBOARD THAT, roi agent chay lenh dan cua Firefox
   * (sendContentCommandEvent "paste" = Ctrl+V) — editor (DraftJS/Lexical) tu chay luong dan
   * cua chinh no, nhan nguyen cuc nhieu dong. (Co ghi de clipboard cua may.)
   */
  function danCtrlV(win, doc, box, caption, xongCb) {
    var lanCho = 0;
    function nhaKhoa() { try { sendSyncMessage("qlfp:clipxong", {}); } catch (eN) {} }
    function ket() { if (xongCb) { xongCb(); } }
    (function thuCopy() {
      // 1) COPY: tien trinh chinh GIANH KHOA CHUNG roi chep noi dung .txt vao clipboard.
      var kq = {};
      try {
        var tl = sendSyncMessage("qlfp:copy", { text: caption });
        kq = (tl && tl[0]) || {};
      } catch (e) {
        report("caption-error", "copy: " + String(e).slice(0, 120));
        ket(); return;
      }
      if (kq.ban) {
        // Trinh duyet khac cua tool dang copy-dan -> XEP HANG, khong dan de len nhau.
        lanCho += 1;
        if (lanCho === 1) { report("caption-cho-clip", "trình duyệt khác đang dán — xếp hàng"); }
        if (lanCho <= 80) { win.setTimeout(thuCopy, 250); return; }
        report("caption-error", "chờ 20 giây vẫn chưa tới lượt dùng clipboard");
        ket(); return;
      }
      if (!kq.ok) {
        // Khong copy duoc thi TUYET DOI khong dan (se dan ra thu khac dang nam trong clipboard).
        report("caption-error", "copy vào clipboard hỏng: " + (kq.error || "không phản hồi — mở lại tool"));
        ket(); return;
      }
      // 2) DAN (Ctrl+V that cua Firefox) vao o mo ta, MOT LAN.
      bamVaoO(win, box);
      focusEnd(win, doc, box);
      var handle = null;
      try { handle = win.windowUtils.setHandlingUserInput(true); } catch (eH) {}
      try {
        win.windowUtils.sendContentCommandEvent("paste");
      } catch (eP) {
        report("caption-error", "dán: " + String(eP).slice(0, 120));
      } finally {
        if (handle) { try { handle.destruct(); } catch (eH2) {} }
      }
      // 3) Cho trinh duyet doc xong clipboard roi moi NHA KHOA + tra clipboard cu.
      win.setTimeout(function () { nhaKhoa(); ket(); }, 500);
    })();
  }
  danCtrlV.motLan = true;
  danCtrlV.batDongBo = true;
  typeInsert.motLan = true;
  pasteInsert.motLan = true;

  /** So lan XUONG DONG thuc co trong o soan (DraftJS: moi dong mot data-block; Lexical: moi
   *  dong mot <p>/<br>) -> doi chieu voi file .txt de biet xuong dong co giu nguyen khong. */
  function soDong(box) {
    try {
      var khoi = box.querySelectorAll('[data-block="true"]');
      if (khoi.length) {
        // Xuong dong co the la KHOI MOI hoac ky tu \n nam TRONG mot khoi (pre-wrap) — dem ca hai.
        var trong = 0;
        for (var k = 0; k < khoi.length; k++) {
          trong += ((khoi[k].textContent || "").match(/\n/g) || []).length;
        }
        return khoi.length - 1 + trong;
      }
      var t = (box.innerText || "").replace(/\n+$/, "");
      return (t.match(/\n/g) || []).length;
    } catch (e) { return -1; }
  }

  /** CHI DE GHI NHAT KY khi dan/go khong an: moc dau/cuoi nam o dau tren khung + trang, o con
   *  song khong, focus dang o dau. KHONG dung de quyet dinh go lai (xem lapTrongOSoan). */
  function chanDoanO(doc, hop, box, moc0, mocCuoi) {
    try {
      var ae = doc.activeElement;
      return " (khung chứa mốc đầu " + demLapKhung(doc, hop, moc0) + ", mốc cuối "
        + demLapKhung(doc, hop, mocCuoi) + " | cả trang: " + demLapKhung(doc, null, moc0)
        + " | box sống:" + (box.isConnected ? 1 : 0)
        + " | box='" + boxText(box).replace(/\s+/g, " ").slice(0, 50) + "'"
        + " | focus=" + (ae ? (ae.tagName || "?") + (ae.isContentEditable ? "/edit" : "") : "null") + ")";
    } catch (e) { return " (chẩn đoán lỗi: " + String(e).slice(0, 60) + ")"; }
  }

  function fillCaption(win, doc, caption, done, hop) {
    if (!caption) { done(false, "không có mô tả"); return; }

    // 4 cach go, XAC MINH sau moi cach (o soan Lexical hay bo qua execCommand -> phai doi cach):
    // execCommand -> beforeinput -> paste -> tung ky tu (giong o soan Messenger da fix).
    // Go hong HET 4 cach o mot o -> sang O KE TIEP (page bay composer khac: cot Tieu de/Mo ta
    // doi cho, hoac o chua kich hoat -> truoc day ket o mot o roi bao caption-failed oan).
    // DAN THAT dung dau: dan nguyen cuc mot lan nhu Ctrl+V (nguoi dung chot 09/10).
    // NGUOI DUNG BAT BUOC 09/10: KHONG go tung chu / tung dong — chi DAN NGUYEN KHOI mot lan.
    // COPY noi dung .txt vao clipboard roi Ctrl+V MOT LAN (nguoi dung bat buoc 09/10).
    // danThat (pasteTransferable) BO: do that no bo qua du lieu truyen vao, dan tu clipboard
    // cua may -> dan ra link nguoi dung dang chep. Du phong: chen ca khoi / su kien paste.
    // Copy-dan thu 3 LAN: dan ra sai (nguoi dung vua copy de / trinh duyet khac) thi kiem
    // dau+duoi khong khop -> xoa o -> copy-dan lai.
    var cach = [textInputInsert, typeInsert, danCtrlV, danCtrlV, pasteInsert];
    var ten = ["textInput", "chen-ca-khoi", "copy-ctrl-v", "copy-ctrl-v lần 2", "paste-event"];
    var muon = caption.replace(/\s+/g, " ").trim();
    var mocKiem = muon.slice(0, Math.min(20, muon.length));
    // Kiem ca DUOI: caption nhieu dong ma chi vao MOT PHAN (dut giua chung) thi dau khop
    // nhung duoi thieu -> truoc day van bao "da dien" (nguoi dung 09/10: phai lay TAT CA noi dung).
    var mocCuoi = muon.length > 30 ? muon.slice(-15) : "";
    var vong = 0, daTaUngVien = false;

    function chuaDu(t) {
      if (t.indexOf(mocKiem) === -1) { return true; }
      if (mocCuoi && t.indexOf(mocCuoi) === -1) { return true; }
      return false;
    }

    function coChu(box) {
      if (!chuaDu(boxText(box).replace(/\s+/g, " ").trim())) { return true; }
      // Chu co the da roi vao O THAT (editor long ben trong) -> do CA o do. KHONG do o xem truoc
      // (demLapKhung tren ca khung) nua: xem truoc co chu khong co nghia o soan da nhan.
      try {
        var ot = oThat(win, doc, box);
        if (ot && ot !== box && !chuaDu(boxText(ot).replace(/\s+/g, " ").trim())) {
          return true;
        }
      } catch (e) {}
      return false;
    }

    function thu() {
      var ds = captionUngVien(doc, win, hop);
      if (!ds.length && vong >= 3) { ds = captionUngVien(doc, win, null); }
      if (!ds.length) {
        if (vong < 10) { vong += 1; win.setTimeout(thu, 1000); return; }
        done(false, "không thấy ô soạn chữ");
        return;
      }
      if (!daTaUngVien) {
        daTaUngVien = true;
        report("caption-o-soan", ds.length + " ô ứng viên: "
               + ds.slice(0, 4).map(taOSoan).join(" | "));
      }

      var oi = 0;

      function moO() {
        if (oi >= ds.length) {
          vong += 1;
          if (vong < 3) { win.setTimeout(thu, 1200); return; }
          done(false, "gõ vào nhưng ô vẫn trống/thiếu sau " + ds.length + " ô × " + cach.length + " cách (ô cuối còn: "
               + boxText(ds[ds.length - 1].el).replace(/\s+/g, " ").slice(0, 40) + ")");
          return;
        }
        var box = ds[oi].el;
        var i = 0;
        // Sang o MOI -> xoa het cac o truoc da, khong thi chu cu con nam lai -> mo ta lap.
        if (oi > 0) { xoaHetOSoan(win, doc, ds); }
        // O DraftJS (composer CU cua Facebook): keypress la cach DUY NHAT an tren Firefox
        // -> thu NO TRUOC cho nhanh, khoi mat 4 vong go tron tro.
        if (laDraft(box) && oi === 0 && vong === 0) {
          report("caption-draftjs", "ô soạn là composer CŨ (DraftJS) — dán nguyên khối");
        }

        // Mo ta Facebook TU DIEN san (= ten file): ghi ra de chan doan va XOA truoc khi go.
        var san = boxText(box).replace(/\s+/g, " ").trim();
        if (san && vong === 0 && oi === 0) {
          report("caption-prefilled", "ô mô tả có sẵn " + san.length + " ký tự: "
                 + san.slice(0, 40) + " — sẽ xoá trước khi gõ");
        }

        function xong() {
          // KIEM LAN CUOI trong O SOAN (khong tinh o xem truoc): con lap THAT thi go lai.
          var lapc = lapTrongOSoan(win, doc, box, mocKiem);
          if (lapc >= 2 && vong < 3) {
            report("caption-doubled", "mô tả bị lặp " + lapc + " lần (kiểm cuối) — gõ lại");
            xoaHetOSoan(win, doc, ds);
            vong += 1;
            win.setTimeout(thu, 800);
            return;
          }
          var chu = boxText(box).replace(/\s+/g, " ").trim();
          var byte = 0;
          try { byte = unescape(encodeURIComponent(chu)).length; } catch (e) {}
          // Facebook do tieu de theo BYTE UTF-8: chu Thai moi chu 3 byte.
          done(true, ten[i] + " | ô " + (oi + 1) + "/" + ds.length + ": " + chu.length
               + " ký tự / " + byte + " byte | cần " + muon.length
               + " | xuống dòng " + soDong(box) + "/" + (caption.split(String.fromCharCode(10)).length - 1)
               + " | \"" + chu.slice(0, 160) + "\"");
        }

        // THU MAU truoc moi cach: cach khong an chi ton ~1 giay thay vi go ca caption dai
        // roi moi biet hong (do that 08/10: caption 2185 ky tu, keypress ~92s phi).
        // Caption NGAN (<=300 ky tu): MAU = CA CAPTION — an la XONG LUON, khong xoa-roi-go-lai.
        // (Do that 09/10 page 1405714829281548: composer cu VE LAI o sau lan go dau -> tham
        // chieu mo coi, go lai lan hai roi vao hu khong -> o trong du mau thu da an.)
        var goThang = true;   // luon dan CA caption mot lan, khong thu mau
        var mauThu = goThang ? caption : muon.slice(0, Math.min(10, muon.length));
        var mauKiem = goThang ? mocKiem : mauThu;
        var motLan = goThang;   // cach .motLan (dan-that) LUON dan ca caption mot phat
        function coMau() {
          if (motLan) { return coChu(box); }
          if (boxText(box).replace(/\s+/g, " ").trim().indexOf(mauKiem) !== -1) { return true; }
          try {
            var otm = oThat(win, doc, box);
            if (otm && otm !== box
                && boxText(otm).replace(/\s+/g, " ").trim().indexOf(mauKiem) !== -1) { return true; }
          } catch (eM) {}
          return false;
        }
        function oSong() {
          // Composer co the da VE LAI -> tham chieu cu MO COI: lay lai o dang song.
          try { if (box.isConnected) { return; } } catch (eS) {}
          var dsS = captionUngVien(doc, win, hop);
          if (!dsS.length) { dsS = captionUngVien(doc, win, null); }
          if (dsS.length) {
            box = dsS[Math.min(oi, dsS.length - 1)].el;
            report("caption-o-moi", "ô cũ mồ côi (composer vẽ lại) — lấy lại ô sống");
            bamVaoO(win, box);
          }
        }
        (function keTiep() {
          if (i >= cach.length) { oi += 1; moO(); return; }   // o nay chiu -> sang o ke tiep
          motLan = goThang || !!cach[i].motLan;
          oSong();
          bamVaoO(win, box);                                  // CLICK THAT: Lexical chi mount khi duoc bam
          xoaOSoan(win, doc, box);                            // XOA o boc...
          try { xoaOSoan(win, doc, oThat(win, doc, box)); } catch (eX) {}   // ...VA o that

          function goThat() {
            if (motLan) {
              // Da go CA caption va kiem du dau+duoi -> xong luon, khong xoa-go-lai.
              var lap0 = lapTrongOSoan(win, doc, box, mocKiem);
              if (lap0 >= 2 && vong < 3) {
                report("caption-doubled", "mô tả bị lặp " + lap0 + " lần — xoá hết rồi gõ lại");
                xoaHetOSoan(win, doc, ds);
                vong += 1; win.setTimeout(thu, 800); return;
              }
              xong(); return;
            }
            // Cach nay AN -> xoa mau roi go CA caption bang dung cach do.
            oSong();
            xoaOSoan(win, doc, box);
            try { xoaOSoan(win, doc, oThat(win, doc, box)); } catch (eX2) {}
            report("caption-go", "ô " + (oi + 1) + "/" + ds.length + " cách " + ten[i]
                   + " (mẫu ngắn đã ăn) · trước khi gõ ô còn " + boxText(box).length
                   + " ký tự: \"" + boxText(box).replace(/\s+/g, " ").slice(0, 40) + "\"");
            goTheoDong(win, doc, box, caption, cach[i], function () {
              // KIEM HAI NHIP: Lexical ve lai bat dong bo, kiem ngay la tuong trong.
              win.setTimeout(function () {
                var lap = lapTrongOSoan(win, doc, box, mocKiem);
                if (lap >= 2) {
                  report("caption-doubled", "mô tả bị lặp " + lap + " lần — xoá hết rồi gõ lại");
                  xoaHetOSoan(win, doc, ds);
                  i += 1; keTiep(); return;
                }
                if (coChu(box)) { xong(); return; }
                win.setTimeout(function () {                  // nhip SAU moi ket luan hong
                  if (coChu(box)) { xong(); return; }
                  report("caption-sau-go", "gõ cả caption xong vẫn thiếu"
                         + chanDoanO(doc, hop, box, mocKiem, mocCuoi));
                  i += 1; keTiep();
                }, 900);
              }, 700);
            });
          }

          goTheoDong(win, doc, box, motLan ? caption : mauThu, cach[i], function () {
            win.setTimeout(function () {
              if (coMau()) { goThat(); return; }
              win.setTimeout(function () {                    // nhip SAU: render tre
                if (coMau()) { goThat(); return; }
                report("caption-thu", "cách " + ten[i] + " không ăn"
                       + chanDoanO(doc, hop, box, motLan ? mocKiem : mauKiem, mocCuoi)
                       + " — sang cách kế");
                i += 1; keTiep();
              }, motLan ? 1300 : 500);
            }, 400);
          });
        })();
      }

      moO();
    }

    thu();
  }

  /** Nut nay co nen mau dac khong -- dau hieu cua nut hanh dong chinh.
   *
   * KHONG nhan dien nut Dang bang chu: acc doi sang tieng Viet, tieng Philippines
   * hay tieng Tay Ban Nha la hong ngay. Da do tren giao dien that: moi nut phu
   * ("Add videos", "Publish now", "Cancel") deu nen trong suot rgba(0,0,0,0),
   * rieng nut Dang co nen xanh dac rgb(10,120,190). Mau nen khong doi theo
   * ngon ngu, nen lay lam dau hieu.
   */
  function isPrimary(win, el) {
    var mau = "";
    try { mau = win.getComputedStyle(el).backgroundColor || ""; } catch (e) { return false; }
    var m = /rgba?\(([^)]+)\)/.exec(mau);
    if (!m) { return false; }
    var p = m[1].split(",").map(function (x) { return parseFloat(x); });
    var alpha = p.length > 3 ? p[3] : 1;
    if (!(alpha > 0.05)) { return false; }          // nen trong suot -> nut phu
    var sang = (p[0] + p[1] + p[2]) / 3;
    return sang < 235;                              // bo nen trang / xam rat nhat
  }

  /** Nut hanh dong chinh o cuoi form: nen mau, nam thap nhat, ben phai nhat. */
  function findPublish(win, doc) {
    var list = [];
    try {
      list = Array.prototype.slice.call(doc.querySelectorAll('[role="button"], button'));
    } catch (e) { return null; }

    var ung = [];
    for (var i = 0; i < list.length; i++) {
      var el = list[i];
      if (!el.offsetParent) { continue; }
      try {
        if (el.getAttribute("aria-disabled") === "true") { continue; }
      } catch (e) {}
      if (!isPrimary(win, el)) { continue; }
      var box = null;
      try { box = el.getBoundingClientRect(); } catch (e) { continue; }
      if (box.width < 40 || box.height < 20) { continue; }   // bo cham tron nho
      ung.push({ el: el, top: box.top, left: box.left });
    }
    if (!ung.length) { return null; }
    ung.sort(function (a, b) {
      // Thap nhat truoc; cung hang thi lay cai ben phai nhat.
      if (Math.abs(a.top - b.top) > 8) { return b.top - a.top; }
      return b.left - a.left;
    });
    return ung[0].el;
  }

  function describePublish(win, doc) {
    var nut = findPublish(win, doc);
    if (!nut) { return null; }
    var box = { l: 0, t: 0 };
    try {
      var r = nut.getBoundingClientRect();
      box = { l: Math.round(r.left), t: Math.round(r.top),
              w: Math.round(r.width), h: Math.round(r.height) };
    } catch (e) {}
    var bg = "";
    try { bg = win.getComputedStyle(nut).backgroundColor; } catch (e) {}
    return { el: nut, text: textOf(nut), box: box, bg: bg };
  }

  function clickPublish(win, doc, cmd) {
    var tim = describePublish(win, doc);
    if (!tim) {
      // Nut "Đăng" bi khoa (aria-disabled) nen findPublish khong thay. Hay gap nhat
      // la Facebook che TIEU DE QUA DAI -> bao dung ly do thay vi "khong thay nut".
      var td0 = loiTieuDeDai(doc);
      if (td0) { report("title-too-long", td0); return; }
      try { dumpPage(doc, true); } catch (eD) {}
      report("no-publish-button", "không thấy nút hành động chính (nút nền màu)");
      return;
    }
    var handle = null;
    try { handle = win.windowUtils.setHandlingUserInput(true); } catch (e) {}
    try {
      tim.el.click();
      report("published", tim.text + " | nền " + tim.bg);
    } catch (e) {
      report("publish-error", String(e));
      return;
    } finally {
      if (handle) { try { handle.destruct(); } catch (e) {} }
    }
    waitDone(win, doc, cmd, tim.el);
  }

  /** Nut hanh dong chinh NAM TRONG mot hop thoai (vd nut Done cua hop bao
   *  "Your bulk upload is processing!"). Van nhan dien bang nen mau, khong theo chu.
   */
  function dialogPrimary(win, doc, bo_qua) {
    var hop = [];
    try {
      hop = Array.prototype.slice.call(doc.querySelectorAll('[role="dialog"]'));
    } catch (e) { return null; }
    for (var i = hop.length - 1; i >= 0; i--) {          // hop moi nhat truoc
      if (!hop[i].offsetParent) { continue; }
      var nut = [];
      try {
        nut = Array.prototype.slice.call(
          hop[i].querySelectorAll('[role="button"], button'));
      } catch (e) { continue; }
      for (var j = nut.length - 1; j >= 0; j--) {
        if (nut[j] === bo_qua) { continue; }   // dung bam lai chinh nut vua bam
        if (nut[j].offsetParent && isPrimary(win, nut[j])) { return nut[j]; }
      }
    }
    return null;
  }

  /** Cho Facebook xac nhan da nhan bai, bam nut xac nhan, roi bao tool dong may.
   *
   * Da thay tren giao dien that: bam Dang xong Facebook hien hop "Your bulk
   * upload is processing!" kem mot nut xac nhan (Done). Composer phia sau van con
   * nguyen, nen khong the lay "composer bien mat" lam dau hieu xong duoc.
   */
  function waitDone(win, doc, cmd, vua_bam) {
    var giay = 0;
    var toi_da = Math.max(30, cmd.doneTimeout || 300);
    var timer = win.setInterval(function () {
      giay += 1;
      var nut = dialogPrimary(win, doc, vua_bam);
      if (nut) {
        win.clearInterval(timer);
        var handle = null;
        try { handle = win.windowUtils.setHandlingUserInput(true); } catch (e) {}
        try { nut.click(); } catch (e) {}
        finally { if (handle) { try { handle.destruct(); } catch (e) {} } }
        // Bao XONG NGAY: bam xac nhan xong Facebook CHUYEN TRANG (do that 09/10) -> moi viec
        // cho them trong trang nay deu chet, va agent se chay LAI lenh dang tu dau (nguy co
        // dang trung) neu tool chua dong trinh duyet.
        report("publish-done", "đã bấm xác nhận sau " + giay + " giây");
        return;
      }
      // Khong thay hop xac nhan nhung composer da don sach cung coi la xong.
      if (!captionBox(doc) && !findPublish(win, doc)) {
        win.clearInterval(timer);
        report("publish-done", "composer đã đóng sau " + giay + " giây");
        return;
      }
      if (giay >= toi_da) {
        win.clearInterval(timer);
        try { dumpPage(doc, true); } catch (eD) {}
        report("publish-timeout", "chờ " + giay + " giây mà chưa thấy Facebook xác nhận");
      }
    }, 1000);
  }

  /** Do sang cua nen mot nut. -1 neu nen trong suot. */
  function bgLevel(win, el) {
    var mau = "";
    try { mau = win.getComputedStyle(el).backgroundColor || ""; } catch (e) { return -1; }
    var m = /rgba?\(([^)]+)\)/.exec(mau);
    if (!m) { return -1; }
    var p = m[1].split(",").map(function (x) { return parseFloat(x); });
    var alpha = p.length > 3 ? p[3] : 1;
    if (!(alpha > 0.05)) { return -1; }
    return (p[0] + p[1] + p[2]) / 3;
  }

  /** O "Ban viet gi di..." tren trang nhom -- bam vao day de mo hop soan bai.
   *
   * KHONG tim theo chu: nhom nao cung co the mot ngon ngu. Da do tren nhom that
   * (giao dien tieng Viet): o do la mot [role=button] NEN XAM NHAT
   * rgb(240,242,245) va RONG 600px, trong khi moi nut khac nen trong suot va hep.
   * Nut hanh dong chinh thi nen dam (do sang ~106) nen khong lan voi nhau.
   */
  function findComposerEntry(win, doc) {
    var list = [];
    try {
      list = Array.prototype.slice.call(doc.querySelectorAll('[role="button"]'));
    } catch (e) { return null; }
    var ung = [];
    for (var i = 0; i < list.length; i++) {
      var el = list[i];
      if (!el.offsetParent) { continue; }
      var sang = bgLevel(win, el);
      if (sang < 200) { continue; }              // nen dam hoac trong suot
      var box = null;
      try { box = el.getBoundingClientRect(); } catch (e) { continue; }
      if (box.width < 300 || box.height < 24 || box.height > 90) { continue; }
      ung.push({ el: el, top: box.top, w: box.width });
    }
    if (!ung.length) { return null; }
    // Cai nam tren cung: hop soan bai o dau trang tin cua nhom.
    ung.sort(function (a, b) { return a.top - b.top; });
    return ung[0].el;
  }

  function clickIt(win, el) {
    var handle = null;
    try { handle = win.windowUtils.setHandlingUserInput(true); } catch (e) {}
    try { el.click(); return true; }
    catch (e) { report("click-error", String(e)); return false; }
    finally { if (handle) { try { handle.destruct(); } catch (e) {} } }
  }

  /** Phan tram Facebook dang bao tren trang. -1 neu khong thay cho nao bao.
   *
   * Doc theo ARIA va theo con so, KHONG theo chu: "Uploading" hay "Dang tai
   * len" doi theo ngon ngu, con aria-valuenow va "45%" thi khong.
   */
  /** Phan tram THAP NHAT con < 100 dang hien (-1 = khong co). Do that 09/10: tien do that
   *  ket 5% ma mot chu "100%" lac tren trang lam uploadPercent (lay MAX) tra 100 -> bam Dang
   *  khi video moi 5% -> Facebook bao "Không đăng được nội dung của bạn". */
  // ------------------------------------------------ COT KIEM TRA BAN QUYEN
  // Nguoi dung 13/10: video tai len 100% la du — dien mo ta va bam Dang NGAY, KHONG cho
  // cot "Kiểm tra bản quyền" chay xong. Cot do cung hien % rieng; truoc day phanTramDo lay
  // % THAP NHAT tren ca trang nen % ban quyen giu agent ngoi cho. Bo moi % nam trong cot nay.
  var BAN_QUYEN = /(bản quyền|ban quyen|copyright)/i;

  /** Khoang ngang [l, r] cua cot "Kiểm tra bản quyền" (theo o tieu de cot), hoac null. */
  function cotBanQuyen(doc) {
    try {
      var moi = doc.querySelectorAll("div, span, th");
      var dau = null;
      for (var i = 0; i < moi.length && i < 4000; i++) {
        var el = moi[i];
        if (el.children && el.children.length) { continue; }
        var t = (el.textContent || "").trim();
        if (t.length <= 40 && BAN_QUYEN.test(t) && /(kiểm tra|kiem tra|check)/i.test(t)) {
          dau = el; break;
        }
      }
      if (!dau) { return null; }
      var b = dau.getBoundingClientRect();
      var phai = b.right + 150;
      // Bien phai = o tieu de KE TIEP cung hang (cot "Tiêu đề").
      for (var j = 0; j < moi.length && j < 4000; j++) {
        var k = moi[j];
        if (k === dau || (k.children && k.children.length)) { continue; }
        if (!(k.textContent || "").trim()) { continue; }
        var r = k.getBoundingClientRect();
        if (Math.abs(r.top - b.top) <= 8 && r.left > b.left + 10 && r.left < phai) {
          phai = r.left;
        }
      }
      return { l: b.left - 4, r: phai };
    } catch (e) { return null; }
  }

  /** Phan tu nay thuoc phan kiem tra ban quyen (theo cot, hoac chu ngay quanh no). */
  function laBanQuyen(el, cot) {
    try {
      if (cot) {
        var b = el.getBoundingClientRect();
        var giua = (b.left + b.right) / 2;
        if (b.width > 0 && giua >= cot.l && giua < cot.r) { return true; }
      }
      var p = el;
      for (var i = 0; i < 4 && p; i++) {
        var t = p.textContent || "";
        if (t.length > 160) { break; }
        if (BAN_QUYEN.test(t)) { return true; }
        p = p.parentElement;
      }
    } catch (e) {}
    return false;
  }

  function phanTramDo(doc) {
    var thap = -1;
    var cot = cotBanQuyen(doc);
    function xet(so) { if (so >= 0 && so < 100 && (thap < 0 || so < thap)) { thap = so; } }
    try {
      var thanh = doc.querySelectorAll('[role="progressbar"]');
      for (var i = 0; i < thanh.length; i++) {
        if (laBanQuyen(thanh[i], cot)) { continue; }
        var v = parseFloat(thanh[i].getAttribute("aria-valuenow"));
        if (!isNaN(v)) { xet(v); }
      }
    } catch (e) {}
    try {
      var moi = doc.querySelectorAll("div, span");
      for (var j = 0; j < moi.length && j < 4000; j++) {
        var el = moi[j];
        if (el.children.length) { continue; }
        if (laBanQuyen(el, cot)) { continue; }
        var t = (el.textContent || "").trim();
        if (t.length <= 80) {
          var m = /(^|[^\d])(\d{1,3})\s*%/.exec(t);
          if (m) { xet(parseInt(m[2], 10)); }
        }
      }
    } catch (e2) {}
    return thap;
  }

  function uploadPercent(doc) {
    var cao = -1;
    var cot = cotBanQuyen(doc);
    try {
      var thanh = doc.querySelectorAll('[role="progressbar"]');
      for (var i = 0; i < thanh.length; i++) {
        if (laBanQuyen(thanh[i], cot)) { continue; }
        var v = parseFloat(thanh[i].getAttribute("aria-valuenow"));
        if (!isNaN(v) && v > cao) { cao = v; }
      }
    } catch (e) {}
    try {
      var moi = doc.querySelectorAll("div, span");
      for (var j = 0; j < moi.length && j < 4000; j++) {
        var el = moi[j];
        if (el.children.length) { continue; }            // chi lay o la
        if (laBanQuyen(el, cot)) { continue; }           // % cua kiem tra ban quyen: KHONG cho
        var t = (el.textContent || "").trim();
        // "100%" dung mot minh HOAC nam trong cau ngan ("Đã tải lên 100%") — Business Suite
        // hay hien kieu sau, truoc day khong doc duoc -> ngoi cho chet 60 giay (nguoi dung
        // bao 08/10: video 100% roi ma hon 1 phut sau moi dien mo ta).
        if (t.length <= 80) {
          var m = /(^|[^\d])(\d{1,3})\s*%/.exec(t);
          if (m) {
            var so = parseInt(m[2], 10);
            if (so <= 100 && so > cao) { cao = so; }
          }
        }
      }
    } catch (e) {}
    return cao;
  }

  /** Cho phan check cua Facebook chay len 100% roi moi cho dang.
   *
   * Sau khi gan video, Facebook chay mot vong kiem tra (ban quyen) va hien phan
   * tram. Bam Dang khi chua xong thi bai khong len. Cung o day bat luon truong
   * hop trang hong: dung yen o 0% mai khong nhuc nhich.
   */
  /** Trang da NHAN video chua -- nhin nhieu tin hieu, khong chi phan tram.
   *
   * The <video> hien khi video vao danh sach; thanh role="progressbar" CO SO
   * (aria-valuenow) hien khi dang tai. Doi hoi valuenow de khong nham voi vong
   * xoay cho trang (cung role="progressbar" nhung khong co so).
   */
  function uploadAlive(doc) {
    try {
      if (doc.querySelector("video")) { return true; }
      var thanh = doc.querySelectorAll('[role="progressbar"]');
      for (var i = 0; i < thanh.length; i++) {
        var v = parseFloat(thanh[i].getAttribute("aria-valuenow"));
        if (!isNaN(v)) { return true; }
      }
    } catch (e) {}
    return false;
  }

  /** Duong du phong: gia thao tac keo-tha file vao giua trang.
   *
   * Composer co vung "keo video vao day". Khi gan vao o chon file ma trang cam
   * lang (Facebook doi cach nghe su kien -- 3/9/2026 tung gap kieu loc mime),
   * tha thang file vao vung do. DataTransfer + DragEvent la y het nhung gi
   * trinh duyet tu tao khi nguoi that keo file tha vao.
   */
  function thaVao(win, doc, file) {
    try {
      var dt = new win.DataTransfer();
      dt.items.add(file);
      var giua = doc.elementFromPoint(
        Math.floor(win.innerWidth / 2), Math.floor(win.innerHeight / 2))
        || doc.body;
      ["dragenter", "dragover", "drop"].forEach(function (loai) {
        giua.dispatchEvent(new win.DragEvent(loai, {
          bubbles: true, cancelable: true, dataTransfer: dt }));
      });
      report("attach-fallback", "ô chọn file câm lặng — đã thả file thẳng vào trang");
    } catch (e) {
      report("attach-fallback-error", String(e));
    }
  }

  // ------------------------------------------------------- TIEU DE QUA DAI
  // Facebook tu choi bai vi TIEU DE (ten video) qua dai: hien thong bao goc duoi
  // phai "Một bài viết của bạn có tiêu đề quá dài." va nut "Đăng" KHONG BAO GIO
  // sang. Doi den het gio cung vo ich -> phai nhan ra ngay de bo qua video do.
  var TIEU_DE_DAI = new RegExp(
    "(ti\u00eau \u0111\u1ec1|tieu de|title|caption)[^.\n]{0,40}"
    + "(qu\u00e1 d\u00e0i|qua dai|too long)"
    + "|(qu\u00e1 d\u00e0i|too long)[^.\n]{0,40}(ti\u00eau \u0111\u1ec1|title)", "i");

  /** Cau thong bao "tieu de qua dai" dang hien tren trang, hoac "" neu khong co. */
  function loiTieuDeDai(doc) {
    var chu = "";
    try { chu = (doc.body && doc.body.innerText) || ""; } catch (e) { return ""; }
    var m = TIEU_DE_DAI.exec(chu);
    if (!m) { return ""; }
    var dau = chu.lastIndexOf("\n", m.index);
    var cuoi = chu.indexOf("\n", m.index);
    return chu.slice(dau < 0 ? 0 : dau + 1,
                    cuoi < 0 ? chu.length : cuoi).trim().slice(0, 160);
  }

  function waitReady(win, doc, cmd, file, done) {
    report("ready-start", "bắt đầu chờ check xong");
    var giay = 0;
    var cho_treo = Math.max(20, cmd.stuckTimeout || 60);
    var cho_xong = Math.max(60, cmd.readyTimeout || 300);
    var cao_nhat = 0;
    var lien100 = 0;          // so nhip lien tiep thay 100% ma khong con % nao < 100
    var conCu = -2, nhipCung = 0;
    var daDocPt = false;      // da tung doc duoc % nao chua (cac nhanh "khong doc duoc %")
    var song = false;         // da co dau hieu nao cho biet trang NHAN video chua
    var da_tha = false;       // da thu duong du phong keo-tha chua
    var timer = win.setInterval(function () {
      try {
      giay += 1;
      var pt = uploadPercent(doc);
      if (pt > cao_nhat) { cao_nhat = pt; }
      if (pt > 0) { daDocPt = true; }
      if (!song && (cao_nhat > 0 || uploadAlive(doc))) {
        song = true;
        report("upload-alive", "trang đã nhận video (giây " + giay + ")");
      }
      // Bao nhip deu: khong co dong nay thi khi trang dung im, nhat ky trong tron
      // khong biet agent con song hay da chet (da gap: im lang suot 9 phut).
      if (giay === 1 || giay % 15 === 0 || pt > 0) {
        report("checking", cao_nhat + "% (" + giay + "s)");
      }
      // Tieu de qua dai -> nut Dang se KHONG BAO GIO sang. Dung ngay, bao de
      // tool bo qua video nay va chuyen sang video ke tiep.
      var td = loiTieuDeDai(doc);
      if (td) {
        win.clearInterval(timer);
        report("title-too-long", td);
        done(false);
        return;
      }
      if (cao_nhat >= 100) {
        // Chi tin 100% khi KHONG con o % nao < 100 dang hien, 2 nhip lien (chu "100%" lac
        // tren trang khong duoc qua mat thanh tien do that dang o 5%).
        var con = phanTramDo(doc);
        if (con >= 0 && con === conCu) { nhipCung += 1; } else { nhipCung = 0; conCu = con; }
        if (con >= 0 && nhipCung >= 60 && findPublish(win, doc)) {
          // % thap DUNG IM 60s ma nut Dang da sang -> chu % lac, khong phai tien do that.
          report("checking", "chữ " + con + "% đứng im 60s, nút Đăng đã sáng — coi là xong");
          con = -1;
        }
        if (con >= 0) {
          lien100 = 0;
          cao_nhat = con;
          if (giay % 5 === 0) { report("checking", con + "% (" + giay + "s, bỏ qua chữ 100% lạc)"); }
        } else {
          lien100 += 1;
        }
      }
      if (lien100 >= 2) {
        win.clearInterval(timer);
        report("checked", "100%");
        done(true);
        return;
      }
      // 10 giay khong dong tinh gi -> thu duong du phong MOT lan roi cho tiep.
      if (!song && !da_tha && giay >= 10 && file) {
        da_tha = true;
        thaVao(win, doc, file);
      }
      if (!song && giay >= cho_treo) {
        win.clearInterval(timer);
        try { dumpPage(doc, true); } catch (e0) {}
        report("upload-stuck",
               "chờ " + giay + " giây mà không tải lên được phần trăm nào");
        done(false);
        return;
      }
      // Trang da nhan video, khong doc duoc % nhung NUT DANG DA SANG = video xu ly xong
      // -> di tiep NGAY, khong ngoi cho du 60 giay (nguoi dung bao 08/10).
      if (song && !daDocPt && giay >= 8 && findPublish(win, doc)) {
        win.clearInterval(timer);
        report("checked", "không đọc được % nhưng nút Đăng đã sáng (giây " + giay + ") — đi tiếp");
        done(true);
        return;
      }
      // Trang da nhan video nhung khong hien phan tram (co ban composer khong
      // hien %): cho mot doan roi di tiep. Khong so bam Dang som -- nut Dang
      // chi duoc bam khi no sang mau, tuc dang bam duoc that.
      if (song && !daDocPt && giay >= Math.max(45, cho_treo)) {
        win.clearInterval(timer);
        report("checked", "không đọc được %, nhưng trang đã nhận video — đi tiếp");
        done(true);
        return;
      }
      if (giay >= cho_xong) {
        win.clearInterval(timer);
        try { dumpPage(doc, true); } catch (e1) {}
        report("check-timeout", "dừng ở " + cao_nhat + "%, chờ " + giay + " giây");
        done(false);
      }
      } catch (e) {
        win.clearInterval(timer);
        report("check-error", String(e));
        done(false);
      }
    }, 1000);
  }

  // ---------------------------------------------------------------- ĐẶT LỊCH
  // Bai khong dang ngay ma HEN GIO: bat che do "Đặt lịch" trong composer, dien
  // ngay/gio cua khung roi bam nut (luc nay nut chinh doi chu thanh "Đặt lịch").
  var LICH_CHU = /(đặt lịch|dat lich|lên lịch|len lich|hẹn giờ|hen gio|schedule)/i;
  // DA THAY THAT (Business Suite 9/2026): hop "Lựa chọn lịch đăng" co BA o roi nhau
  // — o ngay placeholder "dd/mm/yyyy", o "giờ", o "phút" — roi nut "Cập nhật".
  var LICH_NGAY = /(dd\s*\/\s*mm\s*\/\s*yyyy|mm\s*\/\s*dd\s*\/\s*yyyy|ngày|ngay|date)/i;
  var LICH_GIO = /^(giờ|gio|hour|hh)$|(thời gian|thoi gian|\btime\b)/i;
  var LICH_PHUT = /^(phút|phut|minute|mm)$/i;
  var LICH_CAP_NHAT = /^(cập nhật|cap nhat|update|xong|done|lưu|luu|save|áp dụng|ap dung|apply)$/i;
  // "Đăng ngay / Share now / Publish now" -- KHONG duoc nham la nut dat lich.
  var LICH_NGAY_LUON = /(ngay bây giờ|ngay bay gio|đăng ngay|dang ngay|now)/i;

  function nhanCua(el) {
    var s = "";
    try { s = el.getAttribute("aria-label") || el.getAttribute("placeholder") || ""; } catch (e) {}
    if (!s) { try { s = textOf(el); } catch (e2) {} }
    return (s || "").replace(/\s+/g, " ").trim();
  }

  function _datValue(win, el, v) {
    var proto = win.HTMLInputElement && win.HTMLInputElement.prototype;
    var setter = proto && Object.getOwnPropertyDescriptor(proto, "value");
    if (setter && setter.set) { setter.set.call(el, v); } else { el.value = v; }
  }

  /** Dien gia tri vao o ngay/gio cua Business Suite.
   *
   *  DA DO THAT: chi set value + ban "input" thi FB NHAN CHU NHUNG KHONG DOI STATE
   *  -> luc bam "Cập nhật" no giu gio mac dinh (~1 tieng sau). O nay la input co
   *  mat na, phai GO TUNG KY TU nhu nguoi that (keydown/keypress/input/keyup) roi
   *  blur de FB chot gia tri.
   */
  /** Mo ta mot o nhap -- de biet no la input thuong hay combobox/readonly. */
  function taO(el) {
    var p = [];
    try {
      p.push(el.tagName);
      p.push("type=" + (el.getAttribute("type") || "-"));
      p.push("role=" + (el.getAttribute("role") || "-"));
      if (el.readOnly) { p.push("READONLY"); }
      if (el.disabled) { p.push("DISABLED"); }
      p.push("maxlen=" + (el.getAttribute("maxlength") || "-"));
      p.push("aria=" + (el.getAttribute("aria-label") || el.getAttribute("placeholder") || "-"));
    } catch (e) {}
    return p.join(" ");
  }

  /** O GIO/PHUT cua Business Suite la role="spinbutton": set .value KHONG an
   *  (da do that: o van rong). Cach dung la bam MUI TEN len/xuong tung nac.
   */
  //: Phim THAT qua nsIDOMWindowUtils: su kien co isTrusted=true nen React nhan.
  //: DA DO THAT: dispatchEvent(new KeyboardEvent(...)) KHONG lam spinbutton nhuc
  //: nhich (aria-valuenow y nguyen '13' = gio mac dinh cua Facebook).
  var VK_UP = 38, VK_DOWN = 40;

  var _phimLoi = "";          // vi sao phim that khong dung duoc (de chan doan)

  function phimThat(win, ma_phim, ma_chu) {
    try {
      var u = win.windowUtils;
      if (!u) { _phimLoi = "khong co windowUtils"; return false; }
      if (!u.sendKeyEvent) { _phimLoi = "windowUtils KHONG co sendKeyEvent"; return false; }
      u.sendKeyEvent("keydown", ma_phim, ma_chu || 0, 0);
      if (ma_chu) { u.sendKeyEvent("keypress", ma_phim, ma_chu, 0); }
      u.sendKeyEvent("keyup", ma_phim, ma_chu || 0, 0);
      _phimLoi = "";
      return true;
    } catch (e) {
      _phimLoi = "sendKeyEvent ném: " + String(e).slice(0, 90);
      return false;
    }
  }

  /** Go mot SO vao o (chon het -> go tung chu so bang InputEvent tong hop). */
  function _goSoVaoO(win, el, so) {
    try {
      el.focus();
      try { el.select(); } catch (e0) {}
      try { el.setSelectionRange(0, (el.value || "").length); } catch (e1) {}
      var s = String(so);
      if (String(so).length < 2) { s = "0" + s; }      // gio/phut la 2 chu so
      _datValue(win, el, "");
      try {
        el.dispatchEvent(new win.InputEvent("input", {
          bubbles: true, cancelable: false, inputType: "deleteContentBackward" }));
      } catch (e2) {}
      for (var i = 0; i < s.length; i++) {
        _datValue(win, el, (el.value || "") + s.charAt(i));
        try {
          el.dispatchEvent(new win.InputEvent("input", {
            bubbles: true, cancelable: false,
            inputType: "insertText", data: s.charAt(i) }));
        } catch (e3) {
          el.dispatchEvent(new win.Event("input", { bubbles: true }));
        }
      }
      el.dispatchEvent(new win.Event("change", { bubbles: true }));
      return true;          // ket qua that duoc XAC MINH o nhip sau (buoc 14)
    } catch (e4) { return false; }
  }

  /** O co MAT NA tu bo so 0 ("26/9/2026" cho "26/09/2026") -> so theo TUNG SO,
   *  khong so chuoi chu so tho (2692026 != 26092026 nhung van la cung mot ngay).
   */
  function _khopSo(co, can) {
    var a = String(co || "").match(/\d+/g) || [];
    var b = String(can || "").match(/\d+/g) || [];
    if (a.length !== b.length || !b.length) { return false; }
    for (var i = 0; i < b.length; i++) {
      if (parseInt(a[i], 10) !== parseInt(b[i], 10)) { return false; }
    }
    return true;
  }

  /** Dat AM/PM cho o "meridiem". Da do that: o nay KHONG nhan chu "AM" cung
   *  khong nhan so 0/1 qua value. Thu lan luot nhieu cach, moi nhip mot cach:
   *    0: mot ky tu "a"/"p" (time-picker thuong toggle bang phim nay)
   *    1: chu day du "AM"/"PM"
   *    2: so 0 (AM) / 1 (PM)
   */
  function _datBuoi(win, el, buoi, lan) {
    var chu = String(buoi || "AM").toUpperCase();
    if (lan === 0) { return _goChuVaoO(win, el, chu.charAt(0).toLowerCase()); }
    if (lan === 1) { return _goChuVaoO(win, el, chu); }
    return _goSoVaoO(win, el, chu === "PM" ? 1 : 0);
  }

  /** Go CHU vao o (vd "AM"/"PM"). KHONG dung datNative cho o AM/PM: datNative
   *  thay role="spinbutton" thi chuyen sang datSpin, ma datSpin chi xu ly SO
   *  (parseInt("AM") = NaN -> khong lam gi, o giu nguyen PM mac dinh -> 01:00
   *  thanh 1:00pm, sai 12 tieng — da do that).
   */
  function _goChuVaoO(win, el, chu) {
    var handle = null;
    try {
      try { handle = win.windowUtils.setHandlingUserInput(true); } catch (e) {}
      el.focus();
      try { el.select(); } catch (e0) {}
      var s = String(chu || "");
      _datValue(win, el, s);
      try {
        el.dispatchEvent(new win.InputEvent("input", {
          bubbles: true, cancelable: false, inputType: "insertReplacementText", data: s }));
      } catch (e1) {
        el.dispatchEvent(new win.Event("input", { bubbles: true }));
      }
      el.dispatchEvent(new win.Event("change", { bubbles: true }));
      return true;
    } catch (e2) {
      return false;
    } finally {
      if (handle) { try { handle.destruct(); } catch (e3) {} }
    }
  }

  function _spinNow(el) {
    var n = parseInt(el.getAttribute("aria-valuenow"), 10);
    if (isNaN(n)) { n = parseInt(el.value, 10); }
    return isNaN(n) ? null : n;
  }

  function datSpin(win, el, so) {
    var dich = parseInt(so, 10);
    if (isNaN(dich)) { return false; }
    var handle = null;
    try {
      try { handle = win.windowUtils.setHandlingUserInput(true); } catch (e) {}
      el.focus();
      var min = parseInt(el.getAttribute("aria-valuemin"), 10);
      var max = parseInt(el.getAttribute("aria-valuemax"), 10);
      if (isNaN(min)) { min = 0; }
      if (isNaN(max)) { max = 59; }
      var vong = max - min + 1;

      // Doc gia tri MOT LAN roi bam DU SO NAC theo huong ngan nhat.
      // KHONG doc lai giua chung: React cap nhat aria-valuenow BAT DONG BO, doc
      // ngay sau phim thi van thay so cu -> tuong "khong nhuc nhich" va thoat som
      // (da do that: 13 -> 14 roi dung, dang le phai toi 19).
      var hien = _spinNow(el);
      if (hien === null) { return false; }
      if (hien === dich) { return true; }
      var len = ((dich - hien) % vong + vong) % vong;
      var phim = len <= vong - len ? VK_UP : VK_DOWN;
      var so_nac = Math.min(len, vong - len);
      var xong_phim = true;
      for (var i = 0; i < so_nac; i++) {
        if (!phimThat(win, phim, 0)) { xong_phim = false; break; }
      }
      if (xong_phim) { return true; }   // xac minh o nhip sau (buoc 14)

      // KHONG co phim that (process-script: windowUtils khong lo sendKeyEvent) ->
      // go SO thang vao o nhu o ngay: set value + InputEvent. O ngay da chung minh
      // React cua Business Suite CO nghe InputEvent tong hop.
      return _goSoVaoO(win, el, dich);
    } catch (e2) {
      return false;
    } finally {
      if (handle) { try { handle.destruct(); } catch (e3) {} }
    }
  }

  function datNative(win, el, giatri) {
    var doc = null;
    try { doc = el.ownerDocument; } catch (eD) {}
    try {
      if ((el.getAttribute("role") || "") === "spinbutton") {
        return datSpin(win, el, giatri);
      }
    } catch (eR) {}
    var handle = null;
    try {
      try { handle = win.windowUtils.setHandlingUserInput(true); } catch (e) {}
      var s = String(giatri || "");
      el.focus();

      // CACH 1 (chinh): dat THANG ca chuoi roi ban InputEvent. React doc
      // event.target.value nen nhan nguyen gia tri moi -- khong phai xoa truoc.
      // XOA rieng roi go tung ky tu thi React HOAN NGUYEN gia tri cu giua chung
      // -> o ngay thanh '25/9/2026' + '26/09/2026' noi lien (da do that 25/09).
      _datValue(win, el, s);
      try {
        el.dispatchEvent(new win.InputEvent("input", {
          bubbles: true, cancelable: false, inputType: "insertReplacementText", data: s }));
      } catch (eA) {
        el.dispatchEvent(new win.Event("input", { bubbles: true }));
      }
      el.dispatchEvent(new win.Event("change", { bubbles: true }));

      // CACH 2 (du phong): xoa sach roi go tung ky tu.
      if (!_khopSo(el.value, s)) {
        try { el.select(); } catch (e0) {}
        try { el.setSelectionRange(0, (el.value || "").length); } catch (e1) {}
        try { doc.execCommand("delete", false, null); } catch (e1b) {}
        _datValue(win, el, "");
        try {
          el.dispatchEvent(new win.InputEvent("input", {
            bubbles: true, cancelable: false, inputType: "deleteContentBackward" }));
        } catch (e1c) {
          el.dispatchEvent(new win.Event("input", { bubbles: true }));
        }
        // GO TUNG KY TU, CHI su kien "input" -- TUYET DOI khong ban keydown/keypress/
        // keyup don dap: da lam CHET TRANG o luong add BM (xem NHO "CRASH do goTung").
        for (var i = 0; i < s.length; i++) {
          var ch = s.charAt(i);
          _datValue(win, el, (el.value || "") + ch);
          try {
            el.dispatchEvent(new win.InputEvent("input", {
              bubbles: true, cancelable: false, inputType: "insertText", data: ch }));
          } catch (e4) {
            el.dispatchEvent(new win.Event("input", { bubbles: true }));
          }
        }
        el.dispatchEvent(new win.Event("change", { bubbles: true }));
      }
      try { el.blur(); } catch (e6) {}
      return _khopSo(el.value, s);
    } catch (e) {
      return false;
    } finally {
      if (handle) { try { handle.destruct(); } catch (e7) {} }
    }
  }

  /** O nhap dau tien co nhan khop ``re``, bo qua cac o da dung (``tru``). */
  function oTheoNhan(doc, re, tru) {
    var os = [];
    try { os = Array.prototype.slice.call(doc.querySelectorAll("input")); } catch (e) { return null; }
    for (var i = 0; i < os.length; i++) {
      var o = os[i];
      if (!o.offsetParent) { continue; }
      if (tru && tru.indexOf(o) >= 0) { continue; }
      var t = "";
      try { t = (o.type || "").toLowerCase(); } catch (e2) {}
      if (t === "hidden" || t === "file" || t === "checkbox" || t === "radio") { continue; }
      if (re.test(nhanCua(o))) { return o; }
    }
    return null;
  }

  /** O NGAY trong hop lich: input co MAT NA chua "yyyy" (dd/mm/yyyy hoac
   *  mm/dd/yyyy). Do theo mat na, KHONG theo chu — giao dien tieng Anh la
   *  "mm/dd/yyyy", tieng Viet la "dd/mm/yyyy".
   */
  function _oNgay(doc) {
    var os = [];
    try { os = doc.querySelectorAll("input"); } catch (e) { return null; }
    for (var i = 0; i < os.length; i++) {
      if (!os[i].offsetParent) { continue; }
      if ((os[i].getAttribute("role") || "") === "spinbutton") { continue; }
      if (/y{2,4}/i.test(nhanCua(os[i]))) { return os[i]; }
    }
    return null;
  }

  /** Sap xep ngay theo MAT NA cua o. ``ngay`` vao luon la "dd/mm/yyyy". */
  function _ngayTheoMatNa(el, ngay) {
    var so = String(ngay || "").match(/\d+/g) || [];
    if (so.length < 3) { return String(ngay || ""); }
    var d = so[0], m = so[1], y = so[2];
    var mat_na = nhanCua(el).toLowerCase();
    // "mm/dd/yyyy" -> thang truoc; con lai coi la ngay truoc.
    if (mat_na.indexOf("mm") >= 0 && mat_na.indexOf("dd") >= 0
        && mat_na.indexOf("mm") < mat_na.indexOf("dd")) {
      return m + "/" + d + "/" + y;
    }
    return d + "/" + m + "/" + y;
  }

  /** O GIO / O PHUT: deu la role="spinbutton"; phan biet bang aria-valuemax
   *  (gio toi da 23 hoac 12, phut toi da 59) — KHONG do theo chu vi nhan doi
   *  theo ngon ngu ("giờ"/"hour"/"hh", "phút"/"minute"/"mm").
   */
  function _cacSpin(doc) {
    var ra = [];
    try {
      var ds = doc.querySelectorAll('[role="spinbutton"]');
      for (var i = 0; i < ds.length; i++) {
        if (!ds[i].offsetParent) { continue; }
        var mx = parseInt(ds[i].getAttribute("aria-valuemax"), 10);
        ra.push({ el: ds[i], max: isNaN(mx) ? -1 : mx });
      }
    } catch (e) {}
    return ra;
  }

  function _oGio(doc) {
    var sp = _cacSpin(doc);
    for (var i = 0; i < sp.length; i++) { if (sp[i].max >= 0 && sp[i].max <= 23) { return sp[i].el; } }
    return sp.length ? sp[0].el : null;      // du phong: o dau tien
  }

  function _oPhut(doc) {
    var sp = _cacSpin(doc);
    for (var i = 0; i < sp.length; i++) { if (sp[i].max >= 24) { return sp[i].el; } }
    return sp.length > 1 ? sp[1].el : null;  // du phong: o thu hai
  }

  /** Dong ho 12 GIO khong (giao dien My): o gio co aria-valuemax <= 12. */
  function _la12Gio(el) {
    try {
      var mx = parseInt(el.getAttribute("aria-valuemax"), 10);
      return !isNaN(mx) && mx <= 12;
    } catch (e) { return false; }
  }

  /** O AM/PM: spinbutton co aria-valuenow KHONG phai so, hoac phan tu chu AM/PM. */
  function _oBuoi(doc) {
    var ds = [];
    try { ds = doc.querySelectorAll('[role="spinbutton"], [role="combobox"], select, input'); }
    catch (e) { return null; }
    for (var i = 0; i < ds.length; i++) {
      if (!ds[i].offsetParent) { continue; }
      var vn = "";
      try { vn = String(ds[i].getAttribute("aria-valuenow") || ds[i].value || ""); } catch (e2) {}
      if (/^(am|pm|sa|ch)$/i.test(vn.trim())) { return ds[i]; }
      if (/\b(am\/pm|meridiem|buổi)\b/i.test(nhanCua(ds[i]))) { return ds[i]; }
    }
    return null;
  }

  /** Nut xac nhan cua hop lich ("Cập nhật"). Khong lay nut chinh cua composer. */
  function nutCapNhat(win, doc) {
    var chinh = findPublish(win, doc);
    var list = [];
    try {
      list = Array.prototype.slice.call(doc.querySelectorAll('[role="button"], button'));
    } catch (e) { return null; }
    for (var i = 0; i < list.length; i++) {
      var el = list[i];
      if (el === chinh || !el.offsetParent) { continue; }
      if (LICH_CAP_NHAT.test(nhanCua(el))) { return el; }
    }
    return null;
  }

  /** Cong tac / muc chon "Đặt lịch" (KHONG phai nut chinh, KHONG phai "Đăng ngay"). */
  function nutDatLich(win, doc) {
    var chinh = findPublish(win, doc);
    var list = [];
    try {
      list = Array.prototype.slice.call(doc.querySelectorAll(
        '[role="radio"], [role="menuitemradio"], [role="menuitem"], [role="switch"],'
        + ' [role="checkbox"], [role="tab"], [role="button"], button, label'));
    } catch (e) { return null; }
    for (var i = 0; i < list.length; i++) {
      var el = list[i];
      if (el === chinh || !el.offsetParent) { continue; }
      var nhan = nhanCua(el);
      if (!nhan || nhan.length > 60) { continue; }
      if (LICH_NGAY_LUON.test(nhan)) { continue; }
      if (LICH_CHU.test(nhan)) { return el; }
    }
    return null;
  }

  /** O CHON CHE DO DANG ("Đăng ngay") — bam vao day moi hien lua chon "Đặt lịch".
   *
   *  DA THAY THAT (Business Suite 9/2026, acc nguoi dung): composer khong he co
   *  san muc "Đặt lịch"; cac nut la: Thêm video | Thêm | Đăng ngay | Tùy chọn
   *  chỉnh sửa khác | Gỡ | Hủy | Đăng. "Đăng ngay" la o chon che do, bam vao no
   *  moi ra "Đặt lịch".
   *
   *  KHONG bao gio tra ve nut CHINH (nut "Đăng" nen mau) -> khong the bam nham
   *  thanh dang luon.
   */
  function nutCheDoDang(win, doc) {
    var chinh = findPublish(win, doc);
    var list = [];
    try {
      list = Array.prototype.slice.call(doc.querySelectorAll(
        '[role="radio"], [role="menuitemradio"], [role="switch"], [role="tab"],'
        + ' [aria-haspopup], [role="button"], button, label'));
    } catch (e) { return null; }
    var thuong = null;
    for (var i = 0; i < list.length; i++) {
      var el = list[i];
      if (el === chinh || !el.offsetParent) { continue; }
      if (isPrimary(win, el)) { continue; }        // nut nen mau = nut Dang that
      var nhan = nhanCua(el);
      if (!nhan || nhan.length > 40) { continue; }
      if (!LICH_NGAY_LUON.test(nhan)) { continue; }
      // Uu tien phan tu CO DAU HIEU la o chon (menu/radio/tab), roi moi den nut thuong.
      var vai = "";
      try { vai = (el.getAttribute("role") || "") + (el.getAttribute("aria-haspopup") || ""); } catch (e2) {}
      if (vai) { return el; }
      if (!thuong) { thuong = el; }
    }
    return thuong;
  }

  /** Nut mui ten canh nut Dang (che do dang nam trong menu xo xuong). */
  function nutMuiTen(win, doc) {
    var chinh = findPublish(win, doc);
    if (!chinh) { return null; }
    var hop = null;
    try { hop = chinh.getBoundingClientRect(); } catch (e) { return null; }
    var list = [];
    try {
      list = Array.prototype.slice.call(doc.querySelectorAll('[aria-haspopup], [role="button"]'));
    } catch (e2) { return null; }
    for (var i = 0; i < list.length; i++) {
      var el = list[i];
      if (el === chinh || !el.offsetParent) { continue; }
      var b = null;
      try { b = el.getBoundingClientRect(); } catch (e3) { continue; }
      // Cung hang voi nut Dang, nam ngay sat ben (nut nho hinh mui ten).
      if (Math.abs(b.top - hop.top) <= 12 && b.width <= 70
          && Math.abs(b.left - hop.right) <= 80) { return el; }
    }
    return null;
  }

  /** Liet ke nhan cac nut/o de chan doan khi khong tim thay phan dat lich. */
  function dumpNhanLich(win, doc) {
    var ra = [];
    try {
      var list = Array.prototype.slice.call(doc.querySelectorAll(
        '[role="radio"], [role="menuitemradio"], [role="switch"], [role="button"], button, input'));
      for (var i = 0; i < list.length && ra.length < 40; i++) {
        if (!list[i].offsetParent) { continue; }
        var n = nhanCua(list[i]);
        if (n && n.length <= 60) { ra.push(n); }
      }
    } catch (e) {}
    return ra.join(" | ");
  }

  /** Bat che do dat lich + dien ngay/gio. Goi ``xong(ok, chi_tiet)``.
   *
   *  THAT BAI THI KHONG BAM DANG: dang SAI GIO con te hon khong dang -- nguoi
   *  dung hen 20:00 ma bai len ngay bay gio la hong ca lich.
   */
  //: Thang theo ten (ca viet tat) — o ngay KHI CHUA DUOC CHON hien "Oct 14, 2026" (EN)
  //: hoac "14 thg 10, 2026" / "14 tháng 10, 2026" (VI); chi khi duoc chon moi doi sang
  //: dang go "10/14/2026" (DO THAT 14/10, nhat ky "trước='Oct 14, 2026'").
  var THANG_EN = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"];

  /** [ngay, thang, nam] doc tu chu HIEN THI cua o ngay, hoac null. Thuan (thuoc node kiem). */
  function ngayHienThi(chu) {
    var t = String(chu || "").trim().toLowerCase();
    var m = /^([a-z]{3,})\.?\s+(\d{1,2}),?\s+(\d{4})$/.exec(t);          // Oct 14, 2026
    if (m) {
      var th = THANG_EN.indexOf(m[1].slice(0, 3));
      return th >= 0 ? [parseInt(m[2], 10), th + 1, parseInt(m[3], 10)] : null;
    }
    m = /^(\d{1,2})\s+([a-z]{3,})\.?,?\s+(\d{4})$/.exec(t);              // 14 Oct 2026
    if (m) {
      var th2 = THANG_EN.indexOf(m[2].slice(0, 3));
      return th2 >= 0 ? [parseInt(m[1], 10), th2 + 1, parseInt(m[3], 10)] : null;
    }
    m = /^(\d{1,2})\s+(thg|tháng|thang)\s*(\d{1,2}),?\s+(\d{4})$/.exec(t);  // 14 thg 10, 2026
    if (m) { return [parseInt(m[1], 10), parseInt(m[3], 10), parseInt(m[4], 10)]; }
    return null;
  }

  /** Bam CHUOT vao o de no chuyen sang dang GO. Uu tien su kien chuot cap he thong
   *  (windowUtils.sendMouseEvent — that nhu nguoi bam, cho tieu diem that); khong co thi
   *  lui ve su kien DOM (bamVaoO). Tra ten cach da dung. */
  function bamThatVaoO(win, el) {
    try {
      var u = win.windowUtils;
      if (u && u.sendMouseEvent) {
        var r = el.getBoundingClientRect();
        var x = r.left + Math.min(20, r.width / 2), y = r.top + r.height / 2;
        u.sendMouseEvent("mousedown", x, y, 0, 1, 0);
        u.sendMouseEvent("mouseup", x, y, 0, 1, 0);
        return "chuột hệ thống";
      }
    } catch (e) {}
    bamVaoO(win, el);
    return "chuột DOM";
  }

  /** Trang khong co tieu diem -> goi window.focus() (Firefox gia lap nho testmode). Tra chu
   *  mo ta neu DA PHAI lay lai (de bao cao), "" neu trang van co tieu diem. */
  function layLaiTieuDiem(win, doc) {
    var co = true;
    try { co = doc.hasFocus(); } catch (e) { return ""; }
    if (co) { return ""; }
    try { win.focus(); } catch (e1) {}
    var sau = false;
    try { sau = doc.hasFocus(); } catch (e2) {}
    return "trang mất tiêu điểm — đã gọi window.focus(): " + (sau ? "lấy lại được" : "CHƯA lấy lại được");
  }

  //: Dien o ngay/gio/phut ma khong nhan -> thu lai toi ngan nay lan (moi nhip 1 giay).
  var LICH_THU_O = 5;
  //: O ngay con RONG (hop lich chua dung xong) -> cho toi ngan nay nhip roi moi dien.
  var LICH_CHO_O = 6;

  function datLich(win, doc, cmd, xong) {
    var lich = cmd.lich || {};
    var buoc = 0, giay = 0, moc = 0, daMoMenu = false;
    var can_buoi = "";        // "AM"/"PM" khi o gio la dong ho 12 tieng
    var lan_buoi = 0;         // da thu bao nhieu cach dat AM/PM
    var lan_o = 0;            // so lan da dien o ngay/gio/phut HIEN TAI ma chua nhan
    var lan_cho = 0;          // so nhip da cho hop lich dung xong (o ngay con rong)
    var lich_da_cuop = false, lich_cua_so_cuop = null;   // chi dung khi KIEM (thuMatTieuDiem)
    var toi_da = Math.max(25, cmd.scheduleTimeout || 70);
    var timer = win.setInterval(function () {
      giay += 1;
      function thoi(ok, chi_tiet) {
        win.clearInterval(timer);
        xong(ok, chi_tiet);
      }
      try {
        if (buoc === 0) {
          var nut = nutDatLich(win, doc);
          if (nut) {
            report("schedule-open", "bật chế độ đặt lịch: " + nhanCua(nut));
            clickIt(win, nut);
            buoc = 1; moc = giay;
            return;
          }
          // Chua thay muc "Đặt lịch" -> bam O CHON CHE DO ("Đăng ngay") de no hien ra.
          if (!daMoMenu && giay >= 2) {
            var che_do = nutCheDoDang(win, doc);
            if (che_do) {
              daMoMenu = true;
              report("schedule-mode", "bấm ô chế độ đăng: " + nhanCua(che_do));
              clickIt(win, che_do);
              return;
            }
            var caret = nutMuiTen(win, doc);
            if (caret) {
              daMoMenu = true;
              report("schedule-menu", "mở menu cạnh nút Đăng: " + nhanCua(caret));
              clickIt(win, caret);
              return;
            }
          }
          if (giay >= Math.min(20, toi_da - 5)) {
            thoi(false, "không thấy mục 'Đặt lịch' trong composer | " + dumpNhanLich(win, doc));
          }
          return;
        }
        // Ba o dien LAN LUOT, moi buoc TIM LAI o tu DOM: dien xong mot o thi
        // Business Suite render lai hop, giu tham chieu cu la dien vao phan tu
        // MO COI (da do that: o ngay vao duoc, o gio/phut van rong).
        if (buoc === 1 || buoc === 12 || buoc === 13) {
          if (giay < moc + 1) { return; }
          var hm = String(lich.gio || "").split(":");
          var o, gtri, ten_o;
          // Do theo CAU TRUC (mat na o ngay, aria-valuemax cua spinbutton), KHONG
          // theo chu: giao dien tieng Anh la "mm/dd/yyyy"/"hour"/"minute", tieng
          // Viet la "dd/mm/yyyy"/"giờ"/"phút".
          if (buoc === 1) {
            o = _oNgay(doc);
            gtri = o ? _ngayTheoMatNa(o, lich.ngay || "") : (lich.ngay || "");
            ten_o = "ngày";
          } else if (buoc === 12) {
            o = _oGio(doc);
            var h24 = parseInt(hm[0], 10);
            if (o && _la12Gio(o) && !isNaN(h24)) {
              // Giao dien My dung dong ho 12 GIO: 20:00 -> 8 PM. Dien thang 20 thi
              // o kep lai con 2 (da do that).
              var h12 = h24 % 12; if (h12 === 0) { h12 = 12; }
              gtri = String(h12);
              can_buoi = h24 >= 12 ? "PM" : "AM";
            } else {
              gtri = hm[0] || "";
            }
            ten_o = "giờ";
          } else {
            o = _oPhut(doc); gtri = hm[1] || "00"; ten_o = "phút";
          }
          if (!o) {
            if (buoc === 13) { buoc = 14; moc = giay; return; }   // khong co o phut
            if (giay >= toi_da - 6) {
              thoi(false, "không thấy ô " + ten_o + " trong hộp đặt lịch | "
                   + dumpNhanLich(win, doc));
            }
            return;
          }
          // HOP LICH CHUA DUNG XONG: o ngay vua hien ma con RONG (Facebook dien san ngay
          // hom nay khi hop san sang). Dien luc nay thi React xoa ve '' — DA GAP (14/10)
          // khi cua so trinh duyet bi cua so khac de len: trang chay cham, hop dung muon.
          if (buoc === 1 && lan_o === 0 && !String(o.value || "") && lan_cho < LICH_CHO_O) {
            lan_cho += 1;
            if (lan_cho === 1) { report("schedule-wait", "hộp lịch chưa dựng xong — chờ ô ngày có giá trị"); }
            return;
          }
          // CHI DE KIEM (lenh lichThu + thuMatTieuDiem): mo mot cua so khac cuop tieu diem ngay
          // truoc khi dien ngay -> tai tao dung luot loi 16:39 (focus=false).
          if (buoc === 1 && cmd.lichThu && cmd.thuMatTieuDiem && !lich_da_cuop) {
            lich_da_cuop = true;
            try { lich_cua_so_cuop = win.open("about:blank", "_blank", "width=420,height=300"); } catch (eCP) {}
            var sau_cuop = "?";
            try { sau_cuop = String(doc.hasFocus()); } catch (eCP2) {}
            report("schedule-test", "đã mở cửa sổ khác cướp tiêu điểm — trang focus=" + sau_cuop);
            return;
          }
          // Trang MAT TIEU DIEM (nguoi dung dang o cua so khac) -> lay lai truoc khi dien.
          // pref focusmanager.testmode lam viec nay GIA LAP trong Firefox, khong keo cua so len.
          var lay_td = layLaiTieuDiem(win, doc);
          if (lay_td) { report("schedule-focus", lay_td); }
          var truoc_dien = "";
          try { truoc_dien = String(o.value || ""); } catch (eTD) {}
          // NGAY DA DUNG SAN: o dang HIEN "Oct 14, 2026" ma can hen dung ngay 14/10 -> khong go
          // gi (go vao o chua duoc chon la bi xoa ve '' — goc loi 16:14 ngay 14/10).
          if (buoc === 1) {
            var can = String(lich.ngay || "").match(/\d+/g) || [];
            var dang = ngayHienThi(truoc_dien);
            if (dang && can.length >= 3 && dang[0] === parseInt(can[0], 10)
                && dang[1] === parseInt(can[1], 10) && dang[2] === parseInt(can[2], 10)) {
              report("schedule-fill-ngay", "ngày đã đúng sẵn ('" + truoc_dien + "') — không gõ lại");
              lan_o = 0;
              buoc = 12;
              moc = giay;
              return;
            }
          }
          var ok = datNative(win, o, gtri);
          var thay = "";
          // Chan doan cua so bi che (14/10): trang co dang AN / co TIEU DIEM khong, o nao dang chon.
          var cd = "";
          try {
            var ae = doc.activeElement;
            cd = " {hidden=" + doc.hidden + " focus=" + doc.hasFocus()
                 + " vis=" + doc.visibilityState + " active=" + (ae ? (ae === o ? "Ô-NÀY" : ae.tagName) : "-")
                 + " trước='" + truoc_dien + "'}";
          } catch (eCD) {}
          try {
            thay = (o.getAttribute("role") === "spinbutton")
              ? String(o.getAttribute("aria-valuenow") || o.value || "")
              : String(o.value || "");
          } catch (e8) {}
          report("schedule-fill-" + (buoc === 1 ? "ngay" : (buoc === 12 ? "gio" : "phut")),
                 ten_o + "=" + gtri + " -> ô '" + thay + "'" + (ok ? "" : "  ⚠ chưa vào")
                 + (lan_o ? " (lần " + (lan_o + 1) + ")" : "") + "  [" + taO(o) + "]" + cd);
          // O KHONG NHAN gia tri -> THU LAI o nhip sau (tim lai o, hop co the vua ve lai);
          // het LICH_THU_O lan van khong nhan -> DUNG HAN, khong bam. Bam tiep thi Facebook
          // giu gio mac dinh (~1 tieng sau) = bai len SAI GIO, te hon la khong dang.
          if (!ok) {
            lan_o += 1;
            if (lan_o < LICH_THU_O) {
              // Thu lai KHAC cach cu: bam chuot vao o de no chuyen sang dang go, nhip sau moi dien.
              var cach_bam = bamThatVaoO(win, o);
              report("schedule-fill-bam", "ô " + ten_o + " chưa nhận — bấm " + cach_bam
                     + " vào ô rồi điền lại" + cd);
              return;
            }
            thoi(false, "ô " + ten_o + " không nhận giá trị sau " + lan_o + " lần (" + gtri
                 + " -> '" + thay + "') [" + taO(o) + "]" + cd
                 + (_phimLoi ? " | PHÍM THẬT: " + _phimLoi : " | phím thật OK")
                 + " — không bấm để tránh đăng sai giờ");
            return;
          }
          lan_o = 0;
          buoc = (buoc === 1) ? 12 : (buoc === 12 ? 13 : (can_buoi ? 135 : 14));
          moc = giay;
          return;
        }
        if (buoc === 135) {
          if (giay < moc + 1) { return; }
          var ob = _oBuoi(doc);
          if (!ob) {
            report("schedule-fill-buoi", "không thấy ô AM/PM — bỏ qua");
            buoc = 14; moc = giay;
            return;
          }
          // O "meridiem" cua Business Suite la SPINBUTTON dung SO: 0 = AM, 1 = PM.
          // (Bang chung: go "AM" ra o '1' va Facebook nhan 1:00PM — lech 12 tieng.)
          _datBuoi(win, ob, can_buoi, lan_buoi);
          report("schedule-fill-buoi", "buổi=" + can_buoi + " (cách " + (lan_buoi + 1)
                 + ")  [" + taO(ob) + "]");
          lan_buoi += 1;
          // KHONG doc lai ngay: React cap nhat aria-valuenow BAT DONG BO (doc ngay
          // thi van thay so cu -> bao "chua vao" oan). Buoc 14 xac minh o nhip sau.
          buoc = 14; moc = giay;
          return;
        }
        if (buoc === 14) {
          // XAC MINH gio/phut o NHIP SAU: React cap nhat aria-valuenow bat dong bo,
          // doc ngay sau phim thi van thay so cu.
          if (giay < moc + 2) { return; }
          var hm2 = String(lich.gio || "").split(":");
          var oG = _oGio(doc);
          var oP = _oPhut(doc);
          var vG = oG ? _spinNow(oG) : null;
          var vP = oP ? _spinNow(oP) : null;
          var canG = parseInt(hm2[0], 10);
          var canP = parseInt(hm2[1] || "0", 10);
          if (oG && _la12Gio(oG) && !isNaN(canG)) {
            var c12 = canG % 12; if (c12 === 0) { c12 = 12; }
            canG = c12;              // o 12 gio thi so theo gio 12
          }
          var okG2 = (vG === canG);
          var okP2 = (oP == null) || (vP === canP);
          // O 12 gio: PHAI kiem ca AM/PM, khong thi lech dung 12 tieng (da do
          // that: hen 01:00 ma Facebook nhan 1:00pm).
          var buoi_hien = "";
          if (can_buoi) {
            var ob2 = _oBuoi(doc);
            try { buoi_hien = String(ob2 && (ob2.getAttribute("aria-valuenow") || ob2.value) || ""); }
            catch (eB2) {}
            var so_can = (can_buoi === "PM") ? 1 : 0;
            var so_co = ob2 ? _spinNow(ob2) : null;
            var khop_buoi = (so_co === so_can)
                            || new RegExp("^" + can_buoi + "$", "i").test(buoi_hien.trim());
            if (!khop_buoi) { okG2 = false; }
          }
          report("schedule-check", "giờ " + vG + "/" + canG + " · phút " + vP + "/" + canP
                 + (can_buoi ? " · buổi " + (buoi_hien || "?") + "/" + can_buoi : "")
                 + (okG2 && okP2 ? "  ✓" : "  ⚠"));
          if (okG2 && okP2) { buoc = 15; moc = giay; return; }
          if (giay >= toi_da - 8) {
            thoi(false, "giờ đặt lịch không vào đúng (cần " + canG + ":" + canP
                 + ", ô đang là " + vG + ":" + vP + ") — không bấm để tránh đăng sai giờ");
            return;
          }
          // Buoi sai ma con cach chua thu -> quay lai dat buoi bang CACH KHAC.
          if (can_buoi && !okG2 && lan_buoi < 3) { buoc = 135; moc = giay; return; }
          // Chua dung -> bam bu them (huong ngan nhat tu gia tri HIEN TAI).
          if (oG && !okG2) { datSpin(win, oG, canG); }
          if (oP && !okP2) { datSpin(win, oP, canP); }
          moc = giay;
          return;
        }
        if (buoc === 15) {
          // Hop lich co nut rieng ("Cập nhật") de chot gio truoc khi ve composer.
          if (giay < moc + 1) { return; }
          var capNhat = nutCapNhat(win, doc);
          if (capNhat) {
            report("schedule-confirm", "bấm '" + nhanCua(capNhat) + "' để chốt giờ");
            clickIt(win, capNhat);
            buoc = 2; moc = giay;
            return;
          }
          if (giay >= moc + 4) { buoc = 2; moc = giay; }   // khong co nut -> di tiep
          return;
        }
        if (buoc === 2 && giay >= moc + 3) {
          // BANG CHUNG da o che do hen gio. Hai dau hieu, co mot la du:
          //   1) nut chinh doi chu thanh "Đặt lịch"/"Lên lịch"; HOAC
          //   2) o chon che do khong con la "Đăng ngay" (da chuyen sang "Lên lịch").
          // DA THAY THAT: Business Suite GIU NGUYEN nut "Đăng", chi doi chip che do
          // -> neu chi soi chu nut thi khong bao gio hen duoc.
          var tim = describePublish(win, doc);
          var chu = tim ? tim.text : "";
          var conDangNgay = !!nutCheDoDang(win, doc);
          if (tim && LICH_CHU.test(chu)) { thoi(true, "nút chính đã là '" + chu + "'"); return; }
          if (tim && !conDangNgay) {
            thoi(true, "chế độ đã chuyển khỏi 'Đăng ngay' (nút chính: '" + chu + "')");
            return;
          }
          if (giay >= toi_da) {
            thoi(false, "đã điền lịch nhưng vẫn ở chế độ 'Đăng ngay' (nút chính '" + chu
                 + "') — không bấm để tránh đăng sai giờ | " + dumpNhanLich(win, doc));
          }
          return;
        }
        if (giay >= toi_da) { thoi(false, "quá " + giay + " giây"); }
      } catch (e) {
        thoi(false, String(e));
      }
    }, 1000);
  }

  /** Doi cho trang xu ly xong video roi dien mo ta, roi (neu duoc bao) bam Dang. */
  function afterAttach(win, doc, cmd) {
    win.setTimeout(function () {
      fillCaption(win, doc, cmd.caption || "", function (ok, chi_tiet) {
        if (cmd.dumpAfter) { dumpButtons(doc); }
        if (!ok) { try { dumpPage(doc, true); } catch (eD) {} }
        report(ok ? "caption-filled" : "caption-failed", chi_tiet || "");
        tiepTuc(win, doc, cmd);
      });
    }, cmd.captionDelay || 2500);   // fillCaption tu poll tim o soan -> khong can cho dai
  }

  /** Sau khi dien mo ta xong: tim nut Dang (de kiem chung) hoac bam Dang. */
  function tiepTuc(win, doc, cmd) {
    if (cmd.findAfter) {
      // Chi TIM nut Dang roi bao lai, khong bam -- dung de kiem chung ma khong
      // dang bai that len fanpage.
      win.setTimeout(function () {
        var tim = describePublish(win, doc);
        report(tim ? "publish-found" : "no-publish-button",
               tim ? (tim.text + " | nền " + tim.bg
                      + " | vị trí " + tim.box.l + "," + tim.box.t) : "");
      }, cmd.publishDelay || 6000);
    }
    if (cmd.lich && cmd.lichThu) {
      // CHE DO THU (kiem): dien + xac minh hop lich roi DUNG — khong bam Dang.
      win.setTimeout(function () {
        datLich(win, doc, cmd, function (ok, chi_tiet) {
          report(ok ? "schedule-dry" : "schedule-failed", chi_tiet || "");
        });
      }, cmd.publishDelay || 6000);
      return;
    }
    if (cmd.publish) {
      // Cho them mot nhip: Facebook chi bat nut Dang khi video da xu ly xong.
      win.setTimeout(function () {
        if (!cmd.lich) { clickPublish(win, doc, cmd); return; }
        // Bai HEN GIO: bat dat lich + dien ngay/gio TRUOC, xong moi bam.
        datLich(win, doc, cmd, function (ok, chi_tiet) {
          if (!ok) { report("schedule-failed", chi_tiet || ""); return; }
          report("scheduled", chi_tiet || "");
          clickPublish(win, doc, cmd);
        });
      }, cmd.publishDelay || 6000);
    }
  }

  /** Kham trang buoi sang: composer con nhung bo phan quen thuoc khong.
   *
   * KHONG dang gi ca -- chi mo composer roi cho o chon file hien ra. Muc dich:
   * biet Facebook vua doi giao dien tu 7 gio sang, truoc khi hang chuc trang
   * cung hong vao moc dang dau tien.
   */
  function khamTrang(win, doc, cmd) {
    var giay = 0;
    var toi_da = Math.max(15, cmd.healthTimeout || 40);
    var timer = win.setInterval(function () {
      giay += 1;
      var input = null;
      try { input = findFileInput(doc); } catch (e) {}
      if (input) {
        win.clearInterval(timer);
        var accept = "";
        try { accept = input.getAttribute("accept") || ""; } catch (e2) {}
        report("healthy",
               "có ô chọn file (accept=" + accept + ") sau " + giay + " giây");
        return;
      }
      if (giay >= toi_da) {
        win.clearInterval(timer);
        try { dumpPage(doc, true); } catch (e3) {}
        report("unhealthy", "chờ " + giay
               + " giây mà không thấy ô chọn file — Facebook có thể vừa đổi giao diện");
      }
    }, 1000);
  }

  // ------------------------------------------------------- DOI NGON NGU ACC
  //: Ten ngon ngu trong danh sach cua Facebook LUON viet bang chinh no
  //: ("English (US)" van la "English (US)" du giao dien dang la tieng Tay Ban Nha)
  //: -> do theo ten nay la BEN, khong phu thuoc ngon ngu dang hien.
  function _tenNgonNgu(ma) {
    if (String(ma).indexOf("vi") === 0) { return /tiếng việt/i; }
    return /english \(us\)/i;
  }

  function _mucCoChu(doc, re, toi_da) {
    var ra = [];
    var ds = [];
    // CHI trong vung noi dung chinh: quet ca trang thi bam nham thanh dieu huong
    // (thong bao / chat / menu) — da gap that.
    var goc = doc;
    try { goc = doc.querySelector('[role="main"]') || doc; } catch (eG) {}
    try {
      // Muc trong trang Cai dat khong phai lúc nao cung la role=button -> lay ca
      // phan tu co tabindex (FB dung div[tabindex] lam muc bam duoc).
      ds = goc.querySelectorAll('[role="button"], [role="link"], [role="radio"], '
                                + '[role="menuitem"], [role="option"], [role="row"], '
                                + '[tabindex], a, button, label');
    } catch (e) { return ra; }
    for (var i = 0; i < ds.length && ra.length < (toi_da || 8); i++) {
      if (!ds[i].offsetParent) { continue; }
      var t = "";
      try { t = String(ds[i].textContent || "").trim(); } catch (e2) { continue; }
      // Muc trong Cai dat gop ca DONG MO TA dai ("Idioma de la cuenta" + "Los
      // botones, titulos...") -> cat 60 la loai mat dung muc can bam.
      if (!t || t.length > 220 || !re.test(t)) { continue; }
      var trung = false;
      for (var k = 0; k < ra.length; k++) {
        try { if (ra[k].contains(ds[i]) || ds[i].contains(ra[k])) { trung = true; break; } }
        catch (e3) {}
      }
      if (!trung) { ra.push(ds[i]); }
    }
    return ra;
  }

  /** O nhap dau tien trong hop thoai (o "Buscar idiomas" — nhan o tieng la nen
   *  KHONG do theo chu, chi lay input dau tien trong dialog).
   */
  /** Hop thoai MOI NHAT dang hien (querySelector lay cai DAU TIEN -> sai hop). */
  function _hopHien(doc) {
    var hop = [];
    try { hop = doc.querySelectorAll('[role="dialog"]'); } catch (e) { return null; }
    for (var i = hop.length - 1; i >= 0; i--) {
      if (hop[i].offsetParent) { return hop[i]; }
    }
    return null;
  }

  function _oTimTrongHop(doc) {
    var hop = [];
    try { hop = doc.querySelectorAll('[role="dialog"]'); } catch (e) { return null; }
    for (var i = hop.length - 1; i >= 0; i--) {
      if (!hop[i].offsetParent) { continue; }
      var os = [];
      try { os = hop[i].querySelectorAll("input"); } catch (e2) { continue; }
      for (var k = 0; k < os.length; k++) {
        var t = "";
        try { t = (os[k].type || "").toLowerCase(); } catch (e3) {}
        if (t === "hidden" || t === "radio" || t === "checkbox") { continue; }
        if (os[k].offsetParent) { return os[k]; }
      }
    }
    return null;
  }

  function doiNgonNgu(win, doc, cmd) {
    var ma = cmd.ma || "en_US";
    var la_vi = String(ma).indexOf("vi") === 0;
    var tu_go = la_vi ? "tieng viet" : "english";
    // UU TIEN ban dung: go "english" ra ca English (UK) lan (US) — phai lay DUNG
    // (US), khong phai "cai dau tien" trong danh sach (da chon nham UK mot lan).
    var re_chinh = la_vi ? /tiếng việt/i : /english\s*\(us\)/i;
    var re_du = la_vi ? /tiếng việt/i : /english/i;
    var giay = 0, buoc = 0, moc = 0, da_bam = 0, da_tai_lai = false;
    var toi_da = Math.max(45, cmd.langTimeout || 100);

    function xong(ok, chi_tiet) {
      win.clearInterval(t);
      report(ok ? "lang-done" : "lang-failed", chi_tiet || "");
    }
    function langHienTai() {
      try { return String(doc.documentElement.getAttribute("lang") || ""); }
      catch (e) { return ""; }
    }
    function dat(ok) { return langHienTai().indexOf(String(ma).split("_")[0]) === 0; }

    var t = win.setInterval(function () {
      giay += 1;
      try {
        if (/(?:^|;\s*)i_user=/.test(doc.cookie || "")) {
          xong(false, "vẫn đang ở QUYỀN PAGE (cookie i_user) — phải về acc cá nhân trước");
          return;
        }
        if (dat() && buoc === 0) {
          xong(true, "ngôn ngữ đã là " + langHienTai() + " — không cần đổi");
          return;
        }

        // B0: bam muc "Ngon ngu cua tai khoan" -> hop thoai co O TIM hien ra.
        if (buoc === 0) {
          if (_oTimTrongHop(doc)) { buoc = 1; moc = giay; return; }
          if (giay < moc + 2) { return; }
          var mucs = _mucCoChu(doc, /\S/, 10);
          if (da_bam < mucs.length) {
            var el = mucs[da_bam];
            da_bam += 1;
            report("lang-step", "mở mục " + da_bam + ": «"
                   + String(el.textContent || "").trim()
                       .split(String.fromCharCode(10))[0].slice(0, 40) + "»");
            clickIt(win, el);
            moc = giay;
            return;
          }
          if (giay >= toi_da - 12) {
            xong(false, "không mở được hộp chọn ngôn ngữ | " + dumpNhanLich(win, doc));
          }
          return;
        }

        // B1: go tu khoa vao O TIM (nguoi dung chi: go "english" roi chon cai dau).
        if (buoc === 1) {
          var o = _oTimTrongHop(doc);
          if (!o) { buoc = 0; moc = giay; return; }
          datNative(win, o, tu_go);
          report("lang-step", "gõ '" + tu_go + "' vào ô tìm -> ô đang là '"
                 + String(o.value || "") + "'");
          buoc = 2; moc = giay;
          return;
        }

        // B2: chon KET QUA DAU TIEN khop ten ngon ngu (ten luon viet bang chinh no).
        if (buoc === 2 && giay >= moc + 2) {
          var goc_hop = _hopHien(doc) || doc;
          var chon = _mucCoChu(goc_hop, re_chinh, 3);
          if (!chon.length && giay >= moc + 5) {
            chon = _mucCoChu(goc_hop, re_du, 3);   // khong co (US) thi lay ban Anh nao cung duoc
          }
          if (!chon.length) {
            if (giay >= moc + 9) { xong(false, "gõ xong nhưng không thấy mục ngôn ngữ nào"); }
            return;
          }
          report("lang-step", "chọn «" + String(chon[0].textContent || "").trim()
                 .split(String.fromCharCode(10))[0].slice(0, 30) + "»");
          clickIt(win, chon[0]);
          buoc = 3; moc = giay;
          return;
        }

        // B3: khong co nut Luu — chon xong la FB ap dung ngay; cho trang doi ngon ngu.
        if (buoc === 3) {
          if (dat()) { xong(true, "đã đổi sang " + langHienTai()); return; }
          // Facebook AP DUNG NGAY nhung trang DANG MO khong doi <html lang> (da do
          // that: chon xong bao 'he'/'es', mo lai trang thi da la 'en'). -> TU TAI
          // LAI TRANG mot lan; agent chay lai se thay dung ngon ngu va bao xong.
          if (!da_tai_lai && giay >= moc + 4) {
            da_tai_lai = true;
            report("lang-step", "đã chọn — tải lại trang để xác minh");
            win.clearInterval(t);
            try { win.location.reload(); } catch (eR) {}
            return;
          }
          if (giay >= toi_da) {
            xong(false, "đã chọn nhưng ngôn ngữ vẫn là '" + langHienTai() + "'");
          }
          return;
        }
        if (giay >= toi_da) { xong(false, "quá " + giay + " giây (bước " + buoc + ")"); }
      } catch (e) {
        xong(false, String(e));
      }
    }, 1000);
  }

  /* ================================================== COMMENT LINK DUOI BAI (DUNG TEN PAGE)
   * Lenh {action:"comment", link, dau, chu, ma, thu} (core/fbbusiness.comment_bai): tool da mo
   * trang fanpage (profile.php?id=) voi cookie i_user = trang -> dang DUNG TEN PAGE. Tim BAI co
   * dau (link o dong dau caption / 10 chu dau caption), mo o binh luan cua CHINH bai do, go
   * ``chu``, Enter, roi kiem comment hien ra. Khong lay token, khong goi API: nhu nguoi bam tay.
   * ``thu`` = chi tim bai + o binh luan roi BAO, KHONG go gi (soi giao dien).
   */
  function chuanCmt(s) {
    // GIONG core/link_bai.chuan: bo dau, d -> d, chu thuong, moi thu khong phai chu/so -> 1 dau cach.
    var t = String(s || "").replace(/đ/g, "d").replace(/Đ/g, "D");
    try { t = t.normalize("NFD").replace(/\p{Mn}/gu, ""); } catch (e) {}
    try { return t.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, " ").trim(); }
    catch (e2) { return t.toLowerCase().replace(/[^a-z0-9]+/g, " ").trim(); }
  }

  /** Link khong scheme/www da chuan hoa: Facebook hien link trong caption la
   *  "newstoday.moicaucachep.com/6022/12/" (bo https://) -> do theo phan nay. */
  function linkTrongCmt(link) {
    return chuanCmt(String(link || "").replace(/^https?:\/\//i, "").replace(/^www\./i, ""));
  }


  function chuCuaCmt(el) {
    var t = "";
    try { t = (el.innerText || "") + " " + (el.textContent || ""); } catch (e) {}
    return t;
  }

  function coDauCmt(text, ds) {
    var t = " " + chuanCmt(text) + " ";
    for (var i = 0; i < ds.length; i++) {
      if (ds[i] && t.indexOf(" " + ds[i] + " ") !== -1) { return true; }
    }
    return false;
  }

  /** Bai nay co dung la bai can comment: PHAI co link (khi caption co link) VA chu dau bai (cmd.dau).
   *  Nhieu video dung chung 1 link (phan _01, _02) -> chi do link thi khop nham bai cu da co comment. */
  function khopChuCmt(chu, coHref, cmd) {
    var l = linkTrongCmt(cmd.link);
    if (cmd.coLink && !(coHref || (l && coDauCmt(chu, [l])))) { return false; }
    if (cmd.dau) { return coDauCmt(chu, [String(cmd.dau)]); }
    return !!cmd.coLink;
  }

  /** Link trong caption la the <a href="l.facebook.com/l.php?u=<link>"> -> do ca href. */
  function hrefCoLinkCmt(el, link) {
    var muon = linkTrongCmt(link);
    if (!muon) { return false; }
    var as = [];
    try { as = el.querySelectorAll("a[href]"); } catch (e) { return false; }
    for (var i = 0; i < as.length; i++) {
      var h = as[i].getAttribute("href") || "";
      try { h = decodeURIComponent(h); } catch (e2) {}
      if ((" " + chuanCmt(h) + " ").indexOf(" " + muon + " ") !== -1) { return true; }
    }
    return false;
  }

  /** Bai CAP NGOAI CUNG tren trang: comment cung la [role=article] nhung nam TRONG bai. */
  function baiTrenTrangCmt(doc) {
    var list = [];
    try { list = doc.querySelectorAll('[role="article"], [aria-posinset]'); } catch (e) { return []; }
    var ra = [];
    for (var i = 0; i < list.length; i++) {
      var el = list[i];
      if (!el.offsetParent) { continue; }
      var cha = null;
      try { cha = el.parentElement && el.parentElement.closest('[role="article"], [aria-posinset]'); } catch (e2) {}
      if (!cha) { ra.push(el); }
    }
    return ra;
  }

  /** Cac COMMENT (article long trong bai / hop thoai bai). */
  function commentTrongCmt(goc) {
    var ra = [];
    if (!goc) { return ra; }
    try {
      var list = goc.querySelectorAll('[role="article"]');
      for (var i = 0; i < list.length; i++) { if (list[i] !== goc) { ra.push(list[i]); } }
    } catch (e) {}
    return ra;
  }

  function daCoCmt(goc, cmd) {
    var l = linkTrongCmt(cmd.link);
    var ds = commentTrongCmt(goc);
    for (var i = 0; i < ds.length; i++) {
      if ((l && coDauCmt(chuCuaCmt(ds[i]), [l])) || hrefCoLinkCmt(ds[i], cmd.link)) { return true; }
    }
    return false;
  }

  var O_CMT = /(comment|bình luận|binh luan|trả lời|reply)/i;
  /** O soan BINH LUAN trong ``goc``: contenteditable co nhan "Write a comment / Viết bình luận". */
  function oCmt(goc) {
    if (!goc) { return null; }
    var list = [];
    try { list = goc.querySelectorAll('[contenteditable="true"]'); } catch (e) { return null; }
    var dau = null;
    for (var i = 0; i < list.length; i++) {
      var el = list[i];
      if (!el.offsetParent) { continue; }
      var nhan = (el.getAttribute("aria-label") || "") + " " + (el.getAttribute("aria-placeholder") || "")
                 + " " + (el.getAttribute("placeholder") || "");
      if (O_CMT.test(nhan)) { return el; }
      if (!dau) { dau = el; }
    }
    return dau;
  }

  // Nhan nut co duoi: "Comment on Beltway Brief's post, 1 comment" (12/2026). Khong khop "Comments",
  // "1 comment" (link dem so) hay o soan "Comment as ...", vi o soan la contenteditable chu khong phai nut.
  var NUT_CMT = /^(comment|bình luận|leave a comment|viết bình luận|write a comment)(?=$|[\s,.:])/i;
  /** Nut "Comment / Bình luận" cua bai (thanh Like - Comment - Share). */
  function nutCmt(goc) {
    if (!goc) { return null; }
    var list = [];
    try { list = goc.querySelectorAll('[role="button"], button'); } catch (e) { return null; }
    for (var i = 0; i < list.length; i++) {
      var el = list[i];
      if (!el.offsetParent) { continue; }
      var nhan = (el.getAttribute("aria-label") || "").trim();
      var chu = textOf(el);
      if (NUT_CMT.test(nhan) || NUT_CMT.test(chu)) { return el; }
    }
    return null;
  }

  /** So comment bai dang co, doc tu nhan nut ("..., 3 comments" / "..., 3 bình luận"). 0 = khong ro. */
  function soCmtCmt(nut) {
    var m = /(\d[\d.,]*)\s*(comments?|bình luận)\s*$/i.exec((nut && nut.getAttribute("aria-label")) || "");
    return m ? parseInt(m[1].replace(/[.,]/g, ""), 10) || 0 : 0;
  }

  function enterCmt(win, box) {
    var handle = null;
    try { handle = win.windowUtils.setHandlingUserInput(true); } catch (e) {}
    try {
      var o = { bubbles: true, cancelable: true, key: "Enter", code: "Enter", keyCode: 13, which: 13 };
      box.dispatchEvent(new win.KeyboardEvent("keydown", o));
      box.dispatchEvent(new win.KeyboardEvent("keypress", { bubbles: true, cancelable: true, key: "Enter",
                                                            code: "Enter", charCode: 13, keyCode: 13, which: 13 }));
      box.dispatchEvent(new win.KeyboardEvent("keyup", o));
    } catch (e2) {
    } finally {
      if (handle) { try { handle.destruct(); } catch (e3) {} }
    }
  }

  /** Nut GUI cua o binh luan (icon may bay giay) -- CHI tim trong form cua o, khong lay nham
   *  nut "Comment" cua thanh tuong tac bai. */
  function nutGuiCmt(box) {
    var form = null;
    try { form = box.closest("form"); } catch (e) {}
    if (!form) { return null; }
    var list = form.querySelectorAll('[role="button"], button');
    for (var i = 0; i < list.length; i++) {
      var el = list[i];
      if (!el.offsetParent || el.getAttribute("aria-disabled") === "true") { continue; }
      if (/^(comment|bình luận|post|đăng|gửi|send|submit)$/i.test((el.getAttribute("aria-label") || "").trim())) {
        return el;
      }
    }
    return null;
  }

  function moTaCmt(el) {
    if (!el) { return "-"; }
    var d = describe(el);
    return d.tag + "[" + (d.role || "") + "] aria='" + d.aria + "' text='" + d.text.slice(0, 40) + "'";
  }

  /** Chan doan khi khong comment duoc: cac khoi "bai" tren trang trong ra sao (Facebook doi giao dien). */
  function chanDoanCmt(doc, cmd) {
    var bai = baiTrenTrangCmt(doc);
    return bai.slice(0, 6).map(function (b, i) {
      var r = { height: 0 };
      try { r = b.getBoundingClientRect(); } catch (e) {}
      var soO = 0, soNut = 0, soCo = 0;
      try { soO = b.querySelectorAll('[contenteditable="true"]').length; } catch (e) {}
      try { soNut = b.querySelectorAll('[role="button"], button').length; } catch (e) {}
      try { soCo = b.querySelectorAll('[role="button"][aria-label], button[aria-label]').length; } catch (e) {}
      return "#" + (i + 1) + " " + b.tagName.toLowerCase() + "[" + (b.getAttribute("role") || "")
        + (b.getAttribute("aria-posinset") ? " pos=" + b.getAttribute("aria-posinset") : "") + "]"
        + " aria='" + (b.getAttribute("aria-label") || "").slice(0, 40) + "'"
        + " cao=" + Math.round(r.height || 0) + " khop=" + (khopBaiCmt(b, cmd) ? 1 : 0)
        + " cmt=" + commentTrongCmt(b).length + " o=" + soO + " nut=" + soNut + "/" + soCo
        + " link=" + (khopChuCmt(chuCuaCmt(b), hrefCoLinkCmt(b, cmd.link), { link: cmd.link, coLink: true }) ? 1 : 0)
        + " dau=" + (cmd.dau && coDauCmt(chuCuaCmt(b), [String(cmd.dau)]) ? 1 : 0)
        + " xemThem=" + (nutXemThemCmt(b) ? 1 : 0) + (b.getAttribute("data-lvc-xem") ? "/đã bấm" : "")
        // Bo chu "Facebook" lap (Facebook chen de chong do) -> doc duoc chu that cua bai.
        + " chu='" + chuanCmt(chuCuaCmt(b)).replace(/\b(facebook )+/g, "").slice(0, 90) + "'"
        + (khopBaiCmt(b, cmd) ? " NUT: " + nhanNutCmt(b) : "");
    }).join(" || ");
  }

  /** Nhan cac nut hien trong ``goc`` (aria-label hoac chu ngan) -- de biet Facebook dang goi nut gi. */
  function nhanNutCmt(goc) {
    var ra = [], thay = {};
    var list = [];
    try { list = goc.querySelectorAll('[role="button"], button, a[role="link"]'); } catch (e) { return ""; }
    for (var i = 0; i < list.length && ra.length < 30; i++) {
      var el = list[i];
      var n = (el.getAttribute("aria-label") || "").trim() || (el.textContent || "").replace(/\s+/g, " ").trim().slice(0, 25);
      if (!n || thay[n]) { continue; }
      thay[n] = 1;
      ra.push((el.offsetParent ? "" : "~") + n);
    }
    return ra.join(" | ");
  }

  // Facebook cat caption reel sau dong dau (dong link): chu cua bai nam sau "See more", CHUA co trong
  // trang -> phai bam mo ra moi do duoc dau (12/2026, page Beltway Brief).
  var XEM_THEM_CMT = /^(see more|xem thêm)$/i;
  /** Nut "See more" cua CAPTION bai (bo qua nut cua comment -- comment la [role=article] long trong). */
  function nutXemThemCmt(bai) {
    var els = [];
    try { els = bai.querySelectorAll('[role="button"]'); } catch (e) { return null; }
    for (var i = 0; i < els.length; i++) {
      var e = els[i], a = e.closest('[role="article"]');
      if (!e.offsetParent || (a && a !== bai)) { continue; }
      if (XEM_THEM_CMT.test(textOf(e))) { return e; }
    }
    return null;
  }

  /** Bai co LINK ma chua thay dau (chu bi cat): bam "See more" moi bai MOT lan. Tra so bai da bam. */
  function moXemThemCmt(win, bai, cmd) {
    var n = 0;
    if (!cmd.coLink || !cmd.dau) { return 0; }
    for (var i = 0; i < bai.length; i++) {
      var b = bai[i];
      if (b.getAttribute("data-lvc-xem")) { continue; }
      b.setAttribute("data-lvc-xem", "1");
      if (!khopChuCmt(chuCuaCmt(b), hrefCoLinkCmt(b, cmd.link), { link: cmd.link, coLink: true })) { continue; }
      var nut = nutXemThemCmt(b);
      if (nut) { bamVaoO(win, nut); n += 1; }
    }
    return n;
  }

  function khopBaiCmt(bai, cmd) {
    return khopChuCmt(chuCuaCmt(bai), hrefCoLinkCmt(bai, cmd.link), cmd);
  }

  function chayCmt(win, doc, cmd) {
    var lan = 0, toiDa = cmd.cuon || 12;
    if ((!cmd.dau && !cmd.coLink) || !cmd.chu) {
      report("comment-failed", "thiếu dấu tìm bài hoặc nội dung comment");
      return;
    }

    (function timBai() {
      var bai = baiTrenTrangCmt(doc);
      for (var i = 0; i < bai.length; i++) {
        if (khopBaiCmt(bai[i], cmd)) {
          report("comment-post-found", "bài thứ " + (i + 1) + "/" + bai.length + " trên trang");
          moO(bai[i]);
          return;
        }
      }
      var moThem = moXemThemCmt(win, bai, cmd);
      if (moThem) {
        report("comment-xem-them", "bấm 'See more' ở " + moThem + " bài có link để đọc hết caption");
        win.setTimeout(timBai, 1200);
        return;
      }
      if (lan >= toiDa) {
        report("comment-chan-doan", chanDoanCmt(doc, cmd));
        report("comment-no-post", "cuộn " + lan + " lần, " + bai.length
               + " bài trên trang, không bài nào có link/caption này");
        return;
      }
      lan += 1;
      try { win.scrollBy(0, Math.round((win.innerHeight || 800) * 0.9)); } catch (e) {}
      win.setTimeout(timBai, 1800);
    })();

    function moO(bai) {
      if (daCoCmt(bai, cmd)) { report("comment-exists", "bài đã có comment chứa link"); return; }
      var box = oCmt(bai);
      var nut = nutCmt(bai);
      if (box) { goVao(bai, box, nut); return; }
      if (!nut) {
        report("comment-chan-doan", chanDoanCmt(doc, cmd));
        report("comment-no-box", "bài không có ô/nút bình luận — nút trong bài: "
               + Array.prototype.slice.call(bai.querySelectorAll('[role="button"]'), 0, 12)
                   .map(function (b) { return (b.getAttribute("aria-label") || textOf(b)).slice(0, 30); }).join(" | "));
        return;
      }
      try { nut.scrollIntoView({ block: "center" }); } catch (e) {}
      bamVaoO(win, nut);
      var cho = 0;
      (function doiO() {
        var hop = openDialog(doc);
        if (hop && daCoCmt(hop, cmd)) { report("comment-exists", "bài đã có comment chứa link"); return; }
        var b = oCmt(bai) || oCmt(hop);
        if (b) { choCmtHien(hop || bai, b, bai, nut); return; }
        if (cho >= 8) { report("comment-no-box", "bấm " + moTaCmt(nut) + " mà không thấy ô bình luận"); return; }
        cho += 1;
        win.setTimeout(doiO, 1000);
      })();
    }

    // Bai DA CO comment: o soan hien truoc, comment tai sau -> doi comment hien (toi 6 giay) roi moi
    // xet link da co chua. Khong doi thi tool chay lai sau khi da comment se comment TRUNG.
    function choCmtHien(khung, b, bai, nut) {
      var can = soCmtCmt(nut) > 0, n = 0;
      (function lap() {
        if (daCoCmt(khung, cmd) || daCoCmt(bai, cmd)) { report("comment-exists", "bài đã có comment chứa link"); return; }
        if (can && !commentTrongCmt(khung).length && !commentTrongCmt(bai).length && n < 6) {
          n += 1;
          win.setTimeout(lap, 1000);
          return;
        }
        goVao(khung, b, nut);
      })();
    }

    // Che do THU (soi giao dien, khong gui): bao o/nut tim duoc; bat tag thi go thu @followers,
    // chon goi y, bao trong o hien gi roi XOA o. Khong bao gio gui comment.
    function moTaThu(khung, box, nut) {
      return "THỬ (không gửi): ô " + moTaCmt(box) + " | nút " + moTaCmt(nut)
             + " | " + commentTrongCmt(khung).length + " comment đang hiện";
    }

    function goVao(khung, box, nut) {
      // Che do THU: khong tag thi chi mo ta o; co tag thi chay tron (tag, go CTA) roi XOA, khong gui.
      if (cmd.thu && !cmd.tag) { report("comment-thu", moTaThu(khung, box, nut)); return; }
      try { box.scrollIntoView({ block: "center" }); } catch (e) {}
      var muon = String(cmd.chu).replace(/\s+/g, " ").trim();
      var moc = chuanCmt(muon.slice(0, 25));
      // coTag: trong o dang co tag @followers; tagBao: duoi bao cao cho Python (fbbusiness.DAU_TAG).
      var coTag = false, tagBao = "";
      function oHien() { return oThat(win, doc, box); }
      function daVao() { return chuanCmt(boxText(oHien())).indexOf(moc) !== -1; }
      function boTagBao(lyDo) {
        coTag = false;
        tagBao = " [không tag: " + lyDo + "]";
        report("comment-tag-bo", lyDo);
      }

      if (cmd.tag) {
        // Tag TRUOC cau CTA (nguoi dung chot 13/12). Facebook gioi han -> bo tag, van comment.
        ganTag(win, doc, box, function (ok, lyDo) {
          if (ok) { coTag = true; tagBao = " [tag @followers]"; }
          else { boTagBao(lyDo); }
          goChu();
        });
      } else {
        goChu();
      }

      function goChu() {
        var cach = [textInputInsert, typeInsert, pasteInsert];
        var i = 0;
        (function thuGo() {
          if (i >= cach.length) {
            if (coTag) {
              // Het cach ma chu khong vao sau tag: bo tag, go lai tu dau KHONG tag (van comment).
              xoaOSoan(win, doc, oHien());
              boTagBao("gõ chữ sau tag không vào ô");
              i = 0;
              thuGo();
              return;
            }
            report("comment-type-failed", "gõ " + cach.length + " cách mà ô vẫn trống: " + moTaCmt(box));
            return;
          }
          var chuTruoc = chuanCmt(boxText(oHien()));
          // Co tag: dau cach sau tag da duoc ganTag go THAT -> chi go cau CTA + link.
          try { cach[i](win, doc, box, muon); }
          catch (e) { report("comment-loi-go", String(e).slice(0, 80)); }
          i += 1;
          win.setTimeout(function () {
            if (!daVao()) {
              // O KHONG DOI (cach nay khong vao gi): thu cach sau, GIU tag (do that 13/12: textInput khong
              // vao o co tag). O da doi thi xoa truoc khi go lai (tranh chu doi) -> mat tag (neu co).
              if (chuanCmt(boxText(oHien())) === chuTruoc) {
                thuGo();
                return;
              }
              xoaOSoan(win, doc, oHien());
              if (coTag) { boTagBao("gõ chữ sau tag làm hỏng ô"); }
              thuGo();
              return;
            }
            if (cmd.thu) { thuXong(); return; }
            gui();
          }, 700);
        })();
      }

      function thuXong() {
        // Che do THU khong bao gio gui: da go xong (kem tag neu co) -> bao trang thai o roi xoa.
        var o = oHien();
        var kq = moTaThu(khung, box, nut) + " | " + (coTag ? "có tag @followers" : "không tag" + tagBao)
                 + " | ô: '" + boxText(o).slice(0, 90) + "' | lexical: " + tomTatLexical(o);
        xoaOSoan(win, doc, o);
        report("comment-thu", kq);
      }

      function gui() {
        // Danh dau TRUOC khi gui: trang tai lai giua chung -> onPage khong go/gui lan hai.
        try { win.sessionStorage.setItem("lvc_cmt", String(cmd.ma || "1")); } catch (e) {}
        enterCmt(win, oHien());
        var giay = 0, daBamNut = false;
        (function kiem() {
          giay += 1;
          var con = daVao();
          if (!con) {
            var thay = daCoCmt(khung, cmd) || daCoCmt(openDialog(doc), cmd);
            if (thay || giay >= 4) {
              report("comment-done", (thay ? "comment đã hiện dưới bài" : "ô bình luận đã trống sau khi gửi")
                     + tagBao);
              return;
            }
          } else if (giay === 4 && !daBamNut) {
            var n = nutGuiCmt(oHien());
            if (n) { daBamNut = true; bamVaoO(win, n); }
            else { enterCmt(win, oHien()); }
          }
          if (giay >= 15) {
            if (coTag) {
              // Facebook khong nhan comment kem tag (het luot trong ngay...): xoa, gui lai KHONG tag.
              boTagBao("gửi kèm tag không được, gửi lại không tag");
              xoaOSoan(win, doc, oHien());
              try { win.sessionStorage.removeItem("lvc_cmt"); } catch (e) {}
              win.setTimeout(goChu, 800);
              return;
            }
            report("comment-failed", "đã gõ nhưng Enter / nút gửi không gửi được (chữ còn trong ô)");
            return;
          }
          win.setTimeout(kiem, 1000);
        })();
      }
    }
  }

  // ---------------------------------------------------- tag @followers truoc cau CTA trong comment
  // Facebook gioi han (~1 lan/ngay/Page): khi do khong hien goi y, hoac goi y bao gioi han.
  // Goi y that (13/12): "@followers Some followers might receive..." dung dau, kem cac Page co chu
  // "94K followers" -> PHAI bat dau bang "@" moi la goi y tag.
  var TAG_FOLLOW = /^\s*@(followers|người theo dõi)/i;
  var TAG_GIOI_HAN = /(limit|giới hạn|can't|cannot|không thể)/i;

  /** Go "@followers" vao o binh luan roi CHON goi y cua Facebook (thanh tag that, khong phai chu).
   *  xong(true, "") khi da chon; xong(false, ly_do) khi khong tag duoc -- o da duoc xoa sach.
   *
   *  Do that 13/12: bam chuot gia (dispatchEvent), Tab gia, Enter gia deu KHONG chon duoc goi y (Facebook
   *  bo qua su kien gia). Firefox 154 khong cho process script chuot tong hop; chuot native thi dieu khien
   *  CHUOT WINDOWS THAT (bam nham cua so khac) -> cam. Chon bang Tab THAT (phimTip): Tab khong bao gio gui
   *  comment. Enter (phim GUI) bo han. Chon xong go them dau cach THAT de ra khoi tag (xem kiemSauChon). */
  function ganTag(win, doc, box, xong) {
    var cachGo = [textInputInsert, typeInsert, perCharInsert];
    var cho = 0, lanThu = 0;
    function oHien() { return oThat(win, doc, box); }
    function conChuThuong() { return boxText(oHien()).indexOf("@followers") !== -1; }
    function boTag(lyDo) {
      report("comment-tag-chan-doan", lyDo + " | " + chanDoanTag(doc, oHien(), goiYTag(doc)));
      xoaOSoan(win, doc, oHien());
      win.setTimeout(function () { xong(false, lyDo); }, 400);
    }

    // Goi y con dang tai / bam truot: xoa, go lai, thu them toi da 2 lan.
    function thuLai(lyDo) {
      if (lanThu < 2) {
        lanThu += 1;
        report("comment-tag-chan-doan", "thử lại " + lanThu + ": " + lyDo + " | " + chanDoanTag(doc, oHien(), goiYTag(doc)));
        xoaOSoan(win, doc, oHien());
        win.setTimeout(function () { goTag(0); }, 800);
        return;
      }
      boTag(lyDo);
    }

    function goTag(i) {
      if (i >= cachGo.length) { boTag("gõ @followers không vào ô"); return; }
      if (i > 0) { xoaOSoan(win, doc, oHien()); }
      try { cachGo[i](win, doc, box, "@followers"); } catch (e) {}
      win.setTimeout(function () {
        if (!conChuThuong()) { goTag(i + 1); return; }
        cho = 0;
        doiGoiY();
      }, 500);
    }
    goTag(0);

    function doiGoiY() {
      var op = goiYTag(doc);
      if (op) {
        var chu = textOf(op);
        if (TAG_GIOI_HAN.test(chu)) { boTag("Facebook báo giới hạn: " + chu.slice(0, 60)); return; }
        win.setTimeout(chonGoiY, 700);             // doi goi y tai xong roi moi bam
        return;
      }
      if (cho >= 10) {
        boTag("không thấy gợi ý @followers (Facebook giới hạn hoặc Page chưa dùng được)");
        return;
      }
      cho += 1;
      win.setTimeout(doiGoiY, 500);
    }

    function chonGoiY() {
      // Tab chon goi y DANG SANG: sang nham Page khac ("... Page · 94K followers") la tag nham Page.
      if (!laGoiYTag(goiYSang(doc))) { thuLai("gợi ý đang sáng không phải @followers — không dám chọn"); return; }
      var tieuDiem = layLaiTieuDiem(win, doc);
      if (tieuDiem) { report("comment-tag-chan-doan", tieuDiem); }
      var loi = phimTip(win, "Tab", 9);
      if (loi) { boTag(loi); return; }
      win.setTimeout(kiemSauChon, 900);
    }

    function kiemSauChon() {
      if (!daThanhTag(doc, oHien())) { thuLai("Tab thật không chọn được gợi ý"); return; }
      // Con tro Lexical dang dung SAU tag: go dau cach THAT de co text node thuong sau tag. Ham go chu
      // (focusEnd) dat con tro cuoi text node cuoi -- la tag thi chu khong vao (chay that 13/12, 2 page).
      var a = doc.activeElement;
      if (!a || !a.isContentEditable) { boTag("ô soạn mất tiêu điểm — không gõ dấu cách (Space sẽ bấm nhầm nút)"); return; }
      var loi = phimTip(win, " ", 32, "Space");
      if (loi) { boTag(loi); return; }
      win.setTimeout(function () {
        if (!coTagRoiCach(oHien())) { boTag("gõ dấu cách sau tag không được"); return; }
        report("comment-tag-chon", chanDoanTag(doc, oHien(), null));
        xong(true, "");
      }, 400);
    }
  }

  /** O soan da co TAG: hop goi y da dong va trinh soan Lexical co node KHONG phai "text" mang chu
   *  "followers". Do that 13/12: chua chon la `text '@followers'`; chon duoc la `actor '@followers'`
   *  (segmented, co entityType/id/uri). Khong doc duoc Lexical -> coi nhu chua tag (comment khong tag). */
  function daThanhTag(doc, o) {
    if (!o || goiYTag(doc)) { return false; }
    var ds = nutLexical(o) || [];
    for (var i = 0; i < ds.length; i++) { if (laNutTag(ds[i])) { return true; } }
    return false;
  }

  function laNutTag(n) { return n.type !== "text" && /followers|người theo dõi/i.test(n.text); }

  /** Sau tag da co text node THUONG bat dau bang dau cach -> chu go tiep vao do, khong vao trong tag. */
  function coTagRoiCach(o) {
    var ds = nutLexical(o) || [], tag = -1;
    for (var i = 0; i < ds.length; i++) { if (laNutTag(ds[i])) { tag = i; } }
    for (var j = tag + 1; tag >= 0 && j < ds.length; j++) {
      if (ds[j].type === "text" && /^\s/.test(ds[j].text)) { return true; }
    }
    return false;
  }

  /** Goi y dang sang (aria-selected) trong hop goi y. */
  function goiYSang(doc) {
    try {
      var list = doc.querySelectorAll('[role="option"][aria-selected="true"]');
      for (var i = 0; i < list.length; i++) { if (list[i].offsetParent) { return list[i]; } }
    } catch (e) {}
    return null;
  }

  function laGoiYTag(el) { return !!el && TAG_FOLLOW.test(textOf(el)); }

  /** Phim THAT (isTrusted) qua nsITextInputProcessor: di vao o dang co tieu diem cua TAB NAY nhu nguoi go,
   *  khong dung ban phim / chuot cua Windows. Tra "" khi da gui, khong thi ly do. */
  function phimTip(win, key, ma, code) {
    try {
      var tip = Components.classes["@mozilla.org/text-input-processor;1"]
        .createInstance(Components.interfaces.nsITextInputProcessor);
      if (!tip.beginInputTransactionForTests(win)) { return "bộ phím thật đang bận"; }
      var ev = new win.KeyboardEvent("", { key: key, code: code || key, keyCode: ma });
      tip.keydown(ev);
      tip.keyup(ev);
      return "";
    } catch (e) {
      return "phím thật ném lỗi: " + String((e && e.message) || e).slice(0, 160);
    }
  }

  /** Chan doan khi khong chon duoc goi y: trong o co gi, cac goi y (aria-selected), the goi y. */
  function chanDoanTag(doc, o, op) {
    var ds = [];
    try {
      var list = doc.querySelectorAll('[role="option"]');
      for (var i = 0; i < list.length && ds.length < 6; i++) {
        if (!list[i].offsetParent) { continue; }
        ds.push((list[i].getAttribute("aria-selected") === "true" ? "*" : "") + textOf(list[i]).slice(0, 40));
      }
    } catch (e) {}
    var the = "";
    try { the = String(op ? op.outerHTML : "").replace(/\s+/g, " ").slice(0, 260); } catch (e2) {}
    var html = "";
    try { html = String(o.innerHTML || "").replace(/\s+/g, " ").slice(0, 260); } catch (e3) {}
    return "ô='" + boxText(o).slice(0, 60) + "' | gợi ý: " + ds.join(" / ") + " | thẻ: " + the + " | html ô: " + html
      + " | lexical: " + tomTatLexical(o);
  }

  /** Cac node co chu trong trinh soan Lexical cua o (doc trang thai that qua __lexicalEditor cua goc
   *  trinh soan): [{type, text}], null neu khong doc duoc. */
  function nutLexical(o) {
    try {
      var el = o;
      while (el && !el.wrappedJSObject.__lexicalEditor) { el = el.parentElement; }
      if (!el) { return null; }
      var ra = [];
      (function di(n, sau) {
        if (!n || sau > 8) { return; }
        if (n.text != null) { ra.push({ type: String(n.type), text: String(n.text) }); }
        var c = n.children || [];
        for (var i = 0; i < c.length; i++) { di(c[i], sau + 1); }
      })(el.wrappedJSObject.__lexicalEditor.getEditorState().toJSON().root, 0);
      return ra;
    } catch (e) {
      return null;
    }
  }

  function tomTatLexical(o) {
    var ds = nutLexical(o);
    if (!ds) { return "không đọc được"; }
    return ds.map(function (n) { return n.type + "'" + n.text.slice(0, 24) + "'"; }).join(" ; ") || "(trống)";
  }

  /** Goi y "@followers" dang hien trong hop goi y cua o soan. */
  function goiYTag(doc) {
    var list = [];
    try { list = doc.querySelectorAll('[role="listbox"] [role="option"], [role="option"]'); } catch (e) { return null; }
    for (var i = 0; i < list.length; i++) {
      if (list[i].offsetParent && TAG_FOLLOW.test(textOf(list[i]))) { return list[i]; }
    }
    return null;
  }

  // ------------------------------------------------ KIEM NHAN AI (nguoi dung chot 18/12)
  // Lenh {action:"nhanai", ma, url, daKiem:[id], toiDa} (core/fbbusiness.kiem_nhan_ai): tool da mo dong
  // thoi gian cua page (dung ten Page qua cookie i_user) hoac trang ca nhan. Luot tu bai moi nhat: bai
  // video co chu "AI content" -> "co_san"; chua co -> "..." -> "Edit post" -> bat nhan AI -> luu.
  // Do that 18/12, Facebook co HAI kieu sua tuy page:
  //  A. chuyen sang trang /post/edit/?story_id=...: cong tac "Add AI label" (khong aria-label) + "Save".
  //  B. hop "Edit post": o [aria-label="AI label off"] -> bang "Labeling your content" (cong tac
  //     aria-label "Add AI label", nut "Got it") -> "Next" -> nut luu.
  // Ket qua giu trong sessionStorage "lvc_na_<ma>" (kieu A tai lai trang). Khong nghi ngau nhien:
  // cho Facebook luu xong roi moi sang bai sau.
  var NA_NHAN = /^(ai content|nội dung ai|thông tin ai|ai info|made with ai)$/i;
  var NA_NUT_BAI = '[aria-label^="Actions for this post"], [aria-label^="Hành động với bài viết"]';
  var NA_SUA = /^(edit post|edit reel|chỉnh sửa bài viết|chỉnh sửa thước phim)$/i;
  var NA_CONG_TAC = /^(add ai label|thêm nhãn ai|gắn nhãn ai)/i;
  var NA_O_AI = /^(ai label|nhãn ai)/i;
  var NA_LUU = /^(save|lưu)$/i;
  var NA_TIEP = /^(next|tiếp|tiếp tục)$/i;
  var NA_DA_HIEU = /^(got it|đã hiểu|ok)$/i;
  var NA_DONG = /^(close|đóng)$/i;
  var NA_BO = /^(discard|leave|leave page|bỏ|rời khỏi|rời trang)$/i;

  function naDoc(win, cmd) {
    var st = null;
    try { st = JSON.parse(win.sessionStorage.getItem("lvc_na_" + (cmd.ma || "1")) || "null"); } catch (e) {}
    return st || { kq: {}, dang: "", luu: "", goc: "", xong: false };
  }
  function naGhi(win, cmd, st) {
    try { win.sessionStorage.setItem("lvc_na_" + (cmd.ma || "1"), JSON.stringify(st)); } catch (e) {}
  }
  /** Nut hien va bam duoc (Facebook de nut "Save" mo cho toi khi co thay doi). */
  function naNut(goc, re, sel) {
    var els = goc ? goc.querySelectorAll(sel || '[role="button"], button') : [];
    for (var i = 0; i < els.length; i++) {
      if (ttHien(els[i]) && els[i].getAttribute("aria-disabled") !== "true" && !els[i].disabled
          && (re.test(els[i].getAttribute("aria-label") || "") || re.test(textOf(els[i])))) { return els[i]; }
    }
    return null;
  }
  function naKhoi(nut) {
    var p = nut.closest("[aria-posinset]");
    if (p) { return p; }
    for (p = nut; p; p = p.parentElement) {
      if (p.getAttribute && p.getAttribute("role") === "article") { return p; }
    }
    return null;
  }
  //: Id bai = id video. Do that 18/12: link /reel/<id> chi hien khi re chuot vao moc gio, con khung
  //: video co san data-video-id (trung id reel). Link de du phong.
  var NA_ID = [/\/(?:reel|videos)\/(?:[^\/?#]+\/)?(\d{6,})/, /[?&]v=(\d{6,})/,
               /[?&](?:story_fbid|fbid)=(\d{6,}|pfbid\w+)/, /\/posts\/(pfbid\w+|\d{6,})/];
  function naIdBai(bai) {
    var v = bai.querySelector("[data-video-id]");
    if (v && /^\d{6,}$/.test(v.getAttribute("data-video-id") || "")) { return v.getAttribute("data-video-id"); }
    var a = bai.querySelectorAll("a[href]");
    for (var k = 0; k < NA_ID.length; k++) {
      for (var i = 0; i < a.length; i++) {
        var m = NA_ID[k].exec(a[i].getAttribute("href") || "");
        if (m) { return m[1]; }
      }
    }
    return "";
  }
  function naCoNhan(bai) {
    var els = bai.querySelectorAll('[role="button"], a, span');
    for (var i = 0; i < els.length; i++) { if (NA_NHAN.test(textOf(els[i]))) { return true; } }
    return false;
  }
  function naGom(doc) {
    var nuts = doc.querySelectorAll(NA_NUT_BAI), ds = [], da = [];
    for (var i = 0; i < nuts.length; i++) {
      var bai = naKhoi(nuts[i]);
      if (!bai || da.indexOf(bai) !== -1) { continue; }
      da.push(bai);
      ds.push({ nut: nuts[i], id: naIdBai(bai), coNhan: naCoNhan(bai),
                video: !!bai.querySelector('[data-video-id], video, a[href*="/reel/"], a[href*="/videos/"], a[href*="watch/?v="]') });
    }
    return ds;
  }
  /** Bai thuoc luot nay: bai moi tu tren xuong, dung khi du toiDa hoac gap 3 bai lien nhau da kiem. */
  function naPham(ds, daKiem, toiDa) {
    var pham = [], lienTiep = 0;
    for (var i = 0; i < ds.length; i++) {
      if (ds[i].id && daKiem.indexOf(ds[i].id) !== -1) {
        lienTiep += 1;
        if (lienTiep >= 3) { return { pham: pham, du: true }; }
        continue;
      }
      lienTiep = 0;
      pham.push(ds[i]);
      if (pham.length >= toiDa) { return { pham: pham, du: true }; }
    }
    return { pham: pham, du: false };
  }
  function naQuet(win, doc, cmd, xong) {
    var daKiem = (cmd.daKiem || []).map(String), lan = 0, truoc = -1, yen = 0;
    (function buoc() {
      var ds = naGom(doc);
      if (naPham(ds, daKiem, cmd.toiDa || 30).du || lan >= 30 || yen >= 3) { xong(ds); return; }
      yen = ds.length === truoc ? yen + 1 : 0;
      truoc = ds.length;
      lan += 1;
      win.scrollBy(0, 1600);
      win.setTimeout(buoc, 3000);
    })();
  }
  /** Ghi ket qua bai khong can sua; tra bai dau tien can bat nhan. */
  function naChon(st, pham) {
    for (var i = 0; i < pham.length; i++) {
      var b = pham[i];
      if (!b.id || st.kq[b.id]) { continue; }
      if (!b.video) { st.kq[b.id] = "khong_video"; continue; }
      if (b.coNhan) { st.kq[b.id] = "co_san"; report("nhanai-bai", b.id + ": có nhãn sẵn"); continue; }
      return b;
    }
    return null;
  }
  function naDsNut(doc) {
    var dl = doc.querySelectorAll('[role="dialog"]'), ra = [];
    for (var d = 0; d < dl.length; d++) {
      if (!ttHien(dl[d])) { continue; }
      ra.push("<" + textOf(dl[d]).slice(0, 30) + ">");
      var bs = dl[d].querySelectorAll('[role="button"], button, [role="switch"]');
      for (var i = 0; i < bs.length && ra.length < 25; i++) { if (ttHien(bs[i])) { ra.push(ttNhan(bs[i]).slice(0, 30)); } }
    }
    return JSON.stringify(ra).slice(0, 700);
  }
  /** Cong tac nhan AI: kieu B co aria-label; kieu A thi chu cua dong chua no. */
  function naCongTac(doc) {
    var sw = doc.querySelectorAll('[role="switch"], input[type="checkbox"]');
    for (var i = 0; i < sw.length; i++) {
      if (NA_CONG_TAC.test(sw[i].getAttribute("aria-label") || "")) { return sw[i]; }
      for (var p = sw[i].parentElement, n = 0; p && n < 8; p = p.parentElement, n++) {
        var t = textOf(p);
        if (!t) { continue; }
        if (NA_CONG_TAC.test(t)) { return sw[i]; }
        break;
      }
    }
    return null;
  }
  function naBat(sw) { return !!sw && (sw.getAttribute("aria-checked") === "true" || sw.checked === true); }
  function naHopSua(doc) {
    var dl = doc.querySelectorAll('[role="dialog"]');
    for (var i = dl.length - 1; i >= 0; i--) {
      if (ttHien(dl[i]) && /^(edit post|chỉnh sửa bài viết)/i.test(textOf(dl[i]))) { return dl[i]; }
    }
    return null;
  }
  /** Hop dang mo co nut Save/Next (sau "Next" hop doi tieu de nen khong do theo "Edit post"). */
  function naHopLuu(doc) {
    var dl = doc.querySelectorAll('[role="dialog"]');
    for (var i = dl.length - 1; i >= 0; i--) {
      if (ttHien(dl[i]) && (ttNut(dl[i], NA_LUU) || ttNut(dl[i], NA_TIEP))) { return dl[i]; }
    }
    return null;
  }
  /** Dong hop sua bo do (bao loi giua chung), xac nhan "Discard" neu Facebook hoi. */
  function naDongHop(win, doc, xong) {
    var h = naHopLuu(doc) || naHopSua(doc), d = h && ttNut(h, NA_DONG);
    if (!d) { xong(); return; }
    clickIt(win, d);
    ttCho(win, 3, function () { return naNut(doc, NA_BO, '[role="dialog"] [role="button"], [role="dialog"] button'); },
      function (bo) {
        if (bo) { clickIt(win, bo); }
        win.setTimeout(xong, 1500);
      });
  }
  /** Ghi ket qua bai dang sua roi lam tiep: kieu A tai lai dong thoi gian, kieu B lam ngay tai cho. */
  function naKetQua(win, doc, cmd, st, kq) {
    if (st.dang) { st.kq[st.dang] = kq; report("nhanai-bai", st.dang + ": " + kq); }
    st.dang = "";
    st.luu = "";
    naGhi(win, cmd, st);
    naDongHop(win, doc, function () {
      if ((win.location.href || "").indexOf("/post/edit") !== -1) { win.location.href = st.goc; return; }
      win.setTimeout(function () { naChay(win, cmd); }, 2000);
    });
  }
  function naSua(win, doc, cmd, st, b) {
    if (naHopSua(doc) || naHopLuu(doc)) {
      // Hop sua bai truoc chua dong: doc o nhan AI trong do la doc nham bai. Tai lai trang cho sach.
      report("nhanai-tai-lai", "hộp sửa bài trước chưa đóng — " + naDsNut(doc));
      win.location.href = st.goc;
      return;
    }
    st.dang = b.id;
    st.luu = "";
    naGhi(win, cmd, st);
    report("nhanai-sua", b.id);
    try { b.nut.scrollIntoView({ block: "center" }); } catch (e) {}
    clickIt(win, b.nut);
    ttCho(win, 6, function () { return ttNut(doc, NA_SUA, '[role="menuitem"]'); }, function (sua) {
      if (!sua) {
        phimTip(win, "Escape", 27);
        naKetQua(win, doc, cmd, st, "loi: menu bài không có Edit post (chưa đứng tên Page?)");
        return;
      }
      clickIt(win, sua);
      ttCho(win, 20, function () {
        return (win.location.href || "").indexOf("/post/edit") !== -1 ? "A" : naHopSua(doc);
      }, function (x) {
        if (!x) { naKetQua(win, doc, cmd, st, "loi: bấm Edit post nhưng không mở chỗ sửa"); return; }
        if (x === "A") { naKieuA(win, doc, cmd, st); return; }
        naKieuB(win, doc, cmd, st, x);
      });
    });
  }
  function naKieuA(win, doc, cmd, st) {
    ttCho(win, 15, function () { return naCongTac(doc); }, function (sw) {
      if (!sw) { naKetQua(win, doc, cmd, st, "loi: trang sửa không có công tắc nhãn AI"); return; }
      if (naBat(sw)) { naKetQua(win, doc, cmd, st, "co_san"); return; }
      clickIt(win, sw);
      ttCho(win, 6, function () {
        var k = naNut(doc, NA_DA_HIEU, '[role="dialog"] [role="button"]');
        if (k) { clickIt(win, k); }
        return naBat(naCongTac(doc));
      }, function (bat) {
        if (!bat) { naKetQua(win, doc, cmd, st, "loi: bấm công tắc nhãn AI không ăn"); return; }
        ttCho(win, 8, function () { return naNut(doc, NA_LUU); }, function (luu) {
          if (!luu) { naKetQua(win, doc, cmd, st, "loi: không thấy nút Save — " + naDsNut(doc)); return; }
          st.luu = st.dang;       // trang tu chuyen di sau khi luu -> naChay biet la da luu
          naGhi(win, cmd, st);
          clickIt(win, luu);
          ttCho(win, 60, function () {
            return (win.location.href || "").indexOf("/post/edit") === -1 || !ttNut(doc, NA_LUU);
          }, function (ok) {
            naKetQua(win, doc, cmd, st, ok ? "da_bat" : "loi: bấm Save nhưng Facebook chưa lưu xong");
          });
        });
      });
    });
  }
  function naKieuB(win, doc, cmd, st, hop) {
    // Hop hien tieu de "Edit post" truoc, cac o ben trong tai sau vai giay (do that 18/12).
    ttCho(win, 15, function () {
      return naNut(hop, NA_O_AI, '[role="button"][aria-label]') || naNut(doc, NA_O_AI, '[role="button"][aria-label]');
    }, function (o) {
      if (!o) { naKetQua(win, doc, cmd, st, "loi: hộp Edit post không có ô nhãn AI — " + naDsNut(doc)); return; }
      naBatB(win, doc, cmd, st, o);
    });
  }
  function naBatB(win, doc, cmd, st, o) {
    var al = o.getAttribute("aria-label") || "";
    if (!/(\boff\b|tắt)/i.test(al) && /(\bon\b|bật)/i.test(al)) { naKetQua(win, doc, cmd, st, "co_san"); return; }
    clickIt(win, o);
    ttCho(win, 8, function () { return naCongTac(doc); }, function (sw) {
      if (!sw) { naKetQua(win, doc, cmd, st, "loi: không mở được bảng nhãn AI — " + naDsNut(doc)); return; }
      if (!naBat(sw)) { clickIt(win, sw); }
      ttCho(win, 5, function () { return naBat(naCongTac(doc)); }, function (bat) {
        if (!bat) { naKetQua(win, doc, cmd, st, "loi: bấm công tắc nhãn AI không ăn"); return; }
        var hieu = naNut(doc, NA_DA_HIEU, '[role="dialog"] [role="button"]');
        if (hieu) { clickIt(win, hieu); }
        var lan = 0;
        (function buoc() {
          // Sau "Next" la man "Reel settings" (nut Save + mot cong tac "Add AI label" nua). Uu tien Save.
          ttCho(win, 10, function () {
            var h = naHopLuu(doc), luu = h && naNut(h, NA_LUU);
            return luu ? { h: h, luu: luu } : (h && naNut(h, NA_TIEP) ? { h: h, tiep: naNut(h, NA_TIEP) } : null);
          }, function (x) {
            if (!x) { naKetQua(win, doc, cmd, st, "loi: không thấy nút Next/Save — " + naDsNut(doc)); return; }
            if (x.tiep) {
              lan += 1;
              if (lan > 3) { naKetQua(win, doc, cmd, st, "loi: bấm Next mãi không tới nút Save"); return; }
              report("nhanai-b", "bấm " + ttNhan(x.tiep).slice(0, 30));
              clickIt(win, x.tiep);
              win.setTimeout(buoc, 2500);
              return;
            }
            var sw2 = naCongTac(x.h);
            if (sw2 && !naBat(sw2)) { clickIt(win, sw2); }
            ttCho(win, 4, function () { return !sw2 || naBat(naCongTac(x.h)); }, function (bat2) {
              if (!bat2) { naKetQua(win, doc, cmd, st, "loi: công tắc nhãn AI ở màn Save không bật"); return; }
              st.luu = st.dang;
              naGhi(win, cmd, st);
              report("nhanai-b", "bấm " + ttNhan(x.luu).slice(0, 30));
              clickIt(win, x.luu);
              ttCho(win, 60, function () { return !naHopLuu(doc) && !naHopSua(doc); }, function (ok) {
                naKetQua(win, doc, cmd, st, ok ? "da_bat" : "loi: bấm Save nhưng hộp sửa chưa đóng — " + naDsNut(doc));
              });
            });
          });
        })();
      });
    });
  }
  /** Cung mot dong thoi gian? (so duong dan + ?id=, bo cac tham so Facebook tu them). */
  function naCho(win, href) {
    try { var u = new win.URL(href); return u.pathname.replace(/\/+$/, "") + "?" + (u.searchParams.get("id") || ""); }
    catch (e) { return href; }
  }
  function naChay(win, cmd) {
    var doc = win.document, st = naDoc(win, cmd), href = win.location.href || "";
    if (st.xong) { return; }
    // Lan dau = dong thoi gian that (facebook.com/me da chuyen huong xong).
    if (!st.goc) { st.goc = href; }
    if (st.dang) {
      if (href.indexOf("/post/edit") !== -1) { naGhi(win, cmd, st); naKieuA(win, doc, cmd, st); return; }
      // Trang tai lai giua chung: da bam Save thi Facebook luu xong roi moi chuyen trang.
      var kq = st.luu === st.dang ? "da_bat" : "loi: trang tải lại giữa chừng";
      st.kq[st.dang] = kq;
      report("nhanai-bai", st.dang + ": " + kq);
      st.dang = "";
      st.luu = "";
    }
    // Luu xong Facebook co the chuyen sang trang bai le -> ve dong thoi gian roi moi luot tiep.
    // Ve 2 lan van lac (chinh goc tu chuyen huong) -> nhan trang dang dung lam goc, khong lap mai.
    if (naCho(win, href) !== naCho(win, st.goc)) {
      st.ve = (st.ve || 0) + 1;
      if (st.ve <= 2) { naGhi(win, cmd, st); win.location.href = st.goc; return; }
      st.goc = href;
    }
    st.ve = 0;
    naGhi(win, cmd, st);
    naQuet(win, doc, cmd, function (ds) {
      var r = naPham(ds, (cmd.daKiem || []).map(String), cmd.toiDa || 30);
      var b = naChon(st, r.pham);
      if (b) { naSua(win, doc, cmd, st, b); return; }
      var khongId = 0;
      r.pham.forEach(function (x) { if (!x.id) { khongId += 1; st.kq["?" + khongId] = "loi: không đọc được id bài"; } });
      st.xong = true;
      naGhi(win, cmd, st);
      report("nhanai-quet", ds.length + " bài trên trang, " + r.pham.length + " bài mới");
      report("nhanai-done", JSON.stringify(st.kq));
    });
  }

  function runCommand(win, cmd) {
    var doc = win.document;
    if (cmd.action === "health") { khamTrang(win, doc, cmd); return; }
    if (cmd.action === "dump") { dumpPage(doc); return; }
    if (cmd.action === "dumpbuttons") { dumpButtons(doc); return; }
    if (cmd.action === "groupdump") {
      var o = findComposerEntry(win, doc);
      if (!o) { try { dumpPage(doc, true); } catch (eD) {} (function () {
        var dn2 = laTrangDangNhap(win, doc, win.location.href || "");
        if (dn2) { report("logged-out", dn2.slice(0, 160)); return; }
        report("no-composer", "không thấy ô soạn bài trên trang nhóm");
      })(); return; }
      report("composer-found", textOf(o) + " | " + Math.round(
        o.getBoundingClientRect().width) + "px");
      clickIt(win, o);
      win.setTimeout(function () { dumpButtons(doc); }, cmd.dumpDelay || 5000);
      return;
    }
    // CHAN NGON NGU LA: cac buoc dang bai do nut theo chu Viet/Anh. Giao dien dang
    // la thu tieng khac (da gap Tay Ban Nha, Hebrew) thi do sai nut -> phai doi
    // ngon ngu TRUOC, khong dang lieu.
    if (cmd.action === "upload" || cmd.action === "group" || cmd.action === "comment"
        || cmd.action === "nhanai") {
      var lg = "";
      try { lg = String(doc.documentElement.getAttribute("lang") || ""); } catch (eL) {}
      var goc_lg = lg.split("-")[0].toLowerCase();
      if (goc_lg && goc_lg !== "vi" && goc_lg !== "en") {
        report("lang-unsupported", lg);
        return;
      }
    }
    if (cmd.action === "setlang") {
      doiNgonNgu(win, doc, cmd);
      return;
    }
    if (cmd.action === "nhanai") { naChay(win, cmd); return; }
    if (cmd.action === "comment") {
      // Trang tai lai SAU KHI da bam gui -> khong go/gui lan hai (comment trung).
      var da = "";
      try { da = win.sessionStorage.getItem("lvc_cmt") || ""; } catch (eS) {}
      if (da && da === String(cmd.ma || "1")) {
        report("comment-done", "đã gửi comment trước khi trang tải lại");
        return;
      }
      chayCmt(win, doc, cmd);
      return;
    }
    if (cmd.action === "langscan") {
      // SOI NGON NGU: doc ngon ngu THAT dang hien (documentElement.lang) + cookie
      // locale + liet ke phan tu co ma ngon ngu (de bat giao dien trang doi ngon ngu).
      win.setTimeout(function () {
        var ra = [];
        try { ra.push("lang=" + (doc.documentElement.getAttribute("lang") || "?")); } catch (e) {}
        try { ra.push("url=" + String(doc.location.href).slice(0, 110)); } catch (e) {}
        try {
          var m = /(?:^|;\s*)locale=([^;]+)/.exec(doc.cookie || "");
          ra.push("cookie.locale=" + (m ? m[1] : "-"));
        } catch (e) {}
        try { ra.push("title=" + String(doc.title || "").slice(0, 60)); } catch (e) {}
        // DONG HO MA TRANG DANG THAY: Business Suite hieu gio hen theo dong ho NAY
        // (tool khop mui gio profile theo proxy -> tz shim tiem vao trang). Phai doc
        // o day moi biet co phai quy doi ve gio may hay khong.
        // PHAI doc qua wrappedJSObject: tu chrome code (process script) thi Xray cho
        // thay Date/Intl GOC cua engine, KHONG thay ban da bi tz shim va vao trang.
        // Doc sai cho la do ra gio MAY roi tuong shim khong chay (da bi lan 07/10).
        try {
          var g_ = new win.Date();
          ra.push("engine_lech_UTC_phut=" + (-g_.getTimezoneOffset()));
        } catch (e) {}
        // Hop "Welcome to Firefox / Terms of Use" bi tat chua: doc pref da KHOA trong
        // mozilla.cfg (pref duoc dong bo xuong tien trinh noi dung). Chi doc, de xac minh live.
        try {
          var P_ = Services.prefs;
          ra.push("tou_bypass=" + P_.getBoolPref("termsofuse.bypassNotification", false)
                  + " preonboarding=" + P_.getBoolPref("browser.preonboarding.enabled", true)
                  + " tou_khoa=" + P_.prefIsLocked("termsofuse.bypassNotification"));
        } catch (e) { ra.push("tou=loi " + String(e).slice(0, 40)); }
        try {
          var W = win.wrappedJSObject || win;
          var tz_ = "?";
          try { tz_ = W.Intl.DateTimeFormat().resolvedOptions().timeZone || "?"; } catch (e1) {}
          var d_ = new W.Date();
          ra.push("trang_mui_gio=" + tz_ + " | trang_bay_gio=" + String(d_).slice(0, 33)
                  + " | trang_lech_UTC_phut=" + (-d_.getTimezoneOffset()));
        } catch (e) { ra.push("trang_mui_gio=loi " + String(e).slice(0, 60)); }
        // c_user = acc ca nhan; i_user = DANG O QUYEN PAGE (phai ve ca nhan moi
        // doi duoc ngon ngu -- nguoi dung da chot).
        try {
          var cu_ = /(?:^|;\s*)c_user=([^;]+)/.exec(doc.cookie || "");
          var iu_ = /(?:^|;\s*)i_user=([^;]+)/.exec(doc.cookie || "");
          ra.push("c_user=" + (cu_ ? cu_[1] : "-") + " i_user=" + (iu_ ? iu_[1] : "-")
                  + (iu_ ? "  >>> DANG O QUYEN PAGE" : "  (dang la ca nhan)"));
        } catch (e) {}
        // Phan tu co dinh danh ngon ngu (href/name/value/id chua "locale" hoac "_US"/"_VN").
        var thay = [];
        try {
          var ds = doc.querySelectorAll("a, input, button, select, option, [role=radio], [role=button]");
          for (var i = 0; i < ds.length && thay.length < 30; i++) {
            var el = ds[i], mo = "";
            try {
              mo = (el.getAttribute("href") || "") + "|" + (el.getAttribute("name") || "")
                 + "|" + (el.getAttribute("value") || "") + "|" + (el.getAttribute("id") || "");
            } catch (e2) { continue; }
            if (!/locale|[a-z]{2}_[A-Z]{2}/.test(mo)) { continue; }
            thay.push(el.tagName + " " + mo.slice(0, 90)
                      + " «" + String(el.textContent || "").trim().slice(0, 28) + "»");
          }
        } catch (e3) {}
        ra.push("phan tu ngon ngu (" + thay.length + "): " + thay.join("  ///  "));
        report("lang-info", ra.join(" | ").slice(0, 3500));
      }, cmd.dumpDelay || 9000);
      return;
    }
    if (cmd.action === "readmain") {
      // Doc chu cua vung noi dung -- dung de XAC MINH gio da len lich tren FB.
      // Chi doc, khong bam gi.
      win.setTimeout(function () {
        var el = null;
        try { el = doc.querySelector('[role="main"]') || doc.body; } catch (e) {}
        var chu = "";
        try { chu = (el && el.innerText || "").replace(/\n{2,}/g, "\n"); } catch (e2) {}
        report("main-text", chu.slice(0, cmd.limit || 4000));
      }, cmd.dumpDelay || 12000);
      return;
    }
    if (cmd.action === "findpublish") {
      var tim = describePublish(win, doc);
      report(tim ? "publish-found" : "no-publish-button",
             tim ? (tim.text + " | nền " + tim.bg + " | vị trí "
                    + tim.box.l + "," + tim.box.t) : "");
      return;
    }
    if (cmd.action === "group") {
      if (!cmd.path) { report("no-path", "lệnh thiếu đường dẫn video"); return; }
      runGroup(win, doc, cmd);
      return;
    }
    if (cmd.action !== "upload") { return; }

    if (!cmd.path) {
      report("no-path", "lệnh thiếu đường dẫn video");
      return;
    }
    // Business Suite ve rat cham va tung nhip. CHO o chon file hien ra chu dung
    // bo cuoc ngay -- da gap: mo may lan thi mot lan trang chua kip ve xong.
    var cho = 0;
    var toi_da = Math.max(10, cmd.inputTimeout || 90);
    (function doiInput() {
      var input = findFileInput(doc);
      if (input) {
        report("attaching", cmd.path);
        attachFile(win, input, cmd.path, function (ok, file) {
          if (!ok) { return; }
          // Cho Facebook check xong (len 100%) roi moi dien mo ta va bam Dang.
          waitReady(win, doc, cmd, file, function (san_sang) {
            if (san_sang) { afterAttach(win, doc, cmd); }
          });
        }, cmd.mime);
        return;
      }
      cho += 1;
      if (cho >= toi_da) {
        try { dumpPage(doc, true); } catch (eD) {}
        // Het gio ma khong co o chon file: thuong la acc DA BI DANG XUAT (trang chi moi
        // dang nhap). Bao dung ly do de core goi mo-dun dang nhap roi dang lai.
        var dn1 = laTrangDangNhap(win, doc, win.location.href || "");
        if (dn1) { report("logged-out", dn1.slice(0, 160)); return; }
        report("no-file-input", "chờ " + cho + " giây mà trang chưa có ô chọn file");
        return;
      }
      win.setTimeout(doiInput, 1000);
    })();
  }

  /* ---------------------------------------------------------- dang vao nhom */

  /** Hop thoai soan bai dang mo (co nut dong hoac o chon file ben trong). */
  function openDialog(doc) {
    // Lay hop TO NHAT: trang con co cac hop nho (chu giai, menu) cung mang
    // role="dialog"; lay nham mot cai cao 60px thi loc theo khung ra rong khong
    // (da do -- nut Dang nam ngoai khung do nen tim mai khong thay).
    var hop = [];
    try { hop = Array.prototype.slice.call(doc.querySelectorAll('[role="dialog"]')); }
    catch (e) { return null; }
    var to = null, rong = 0;
    for (var i = 0; i < hop.length; i++) {
      if (!hop[i].offsetParent) { continue; }
      try {
        var r = hop[i].getBoundingClientRect();
        var dt = r.width * r.height;
        if (dt > rong) { rong = dt; to = hop[i]; }
      } catch (e) {}
    }
    return to;
  }

  /** O chon file nhan video trong hop thoai. Trang nhom co san 4 cai, khong
   *  phai bam nut "Anh/video" moi hien ra (da do tren nhom that). */
  function groupFileInput(root, kind) {
    var can = (kind === "image") ? "image" : "video";
    var list = [];
    try {
      list = Array.prototype.slice.call(root.querySelectorAll('input[type="file"]'));
    } catch (e) { return null; }
    var hop = [];
    for (var i = 0; i < list.length; i++) {
      var accept = (list[i].getAttribute("accept") || "").toLowerCase();
      if (accept.indexOf(can) !== -1) { hop.push(list[i]); }
    }
    // Uu tien o nhan nhieu file: do la o cua trinh chon anh/video cua bai viet.
    for (var j = 0; j < hop.length; j++) {
      if (hop[j].hasAttribute("multiple")) { return hop[j]; }
    }
    return hop[0] || list[0] || null;
  }

  /** Nut Dang cua hop thoai nhom.
   *
   * Khac Business Suite: luc bai con trong, nut Dang NEN TRONG SUOT (da do).
   * Co noi dung roi no moi doi mau. Nen tim theo nen mau truoc; khong thay thi
   * lay nut RONG NHAT nam thap nhat trong hop thoai -- van khong dung toi chu.
   */
  function groupPostButton(win, doc, hop) {
    var khung = null;
    try { khung = hop.getBoundingClientRect(); } catch (e) { return null; }

    var list = [];
    try {
      list = Array.prototype.slice.call(doc.querySelectorAll('[role="button"], button'));
    } catch (e) { return null; }

    var hien = [];
    for (var i = 0; i < list.length; i++) {
      var el = list[i];
      if (!el.offsetParent) { continue; }
      if (el.getAttribute("aria-disabled") === "true") { continue; }
      var box = null;
      try { box = el.getBoundingClientRect(); } catch (e) { continue; }
      if (box.width < 150 || box.height < 24 || box.height > 70) { continue; }
      // Loc theo VI TRI nam trong khung hop thoai, khong theo cay DOM: React dat
      // nhieu thu o nhanh khac nen "nam trong the hop thoai" khong dung duoc.
      if (box.left < khung.left - 4 || box.right > khung.right + 4) { continue; }
      if (box.top < khung.top - 4 || box.bottom > khung.bottom + 4) { continue; }
      hien.push({ el: el, top: box.top, mau: isPrimary(win, el) });
    }
    if (!hien.length) { return null; }
    var mau = hien.filter(function (x) { return x.mau; });
    var chon = (mau.length ? mau : hien);
    chon.sort(function (a, b) { return b.top - a.top; });     // thap nhat truoc
    return chon[0].el;
  }

  /** Nut "Tham gia nhom" tren trang nhom (acc CHUA la thanh vien). Nhieu ngon ngu. */
  function timNutThamGia(win, doc) {
    var list = [];
    try { list = Array.prototype.slice.call(doc.querySelectorAll('[role="button"],a[role="link"],button')); }
    catch (e) { return null; }
    for (var i = 0; i < list.length; i++) {
      var el = list[i];
      if (!el.offsetParent) { continue; }
      var t = (el.getAttribute("aria-label") || el.textContent || "").replace(/\s+/g, " ").trim();
      if (!t || t.length > 45) { continue; }
      var low = t.toLowerCase();
      // ĐÃ là thành viên / ĐÃ xin vào -> KHÔNG phải nút cần bấm.
      if (/đã tham gia|đã gia nhập|rời nhóm|rời khỏi nhóm|leave group|đã gửi|đã yêu cầu|requested|huỷ yêu cầu|hủy yêu cầu|đang chờ|cancel request/.test(low)) { continue; }
      // Nút vào nhóm: gồm cả "Yêu cầu tham gia nhóm" (nhóm cần duyệt), "Gia nhập", "Join".
      if (/tham gia|yêu cầu tham gia|gia nhập nhóm|request to join|ask to join|(^|\s)join(\s|$)|join group/.test(low)) {
        return el;
      }
    }
    return null;
  }
  /** Da bam Tham gia nhung nhom CAN DUYET -> nut doi thanh "Da gui yeu cau/Huy yeu cau/Requested". */
  function daXinVaoNhom(doc) {
    var b = "";
    try { b = (doc.body ? doc.body.innerText : "").toLowerCase(); } catch (e) {}
    return /đã gửi yêu cầu|đã yêu cầu|yêu cầu đang chờ|huỷ yêu cầu|hủy yêu cầu|đang chờ phê duyệt|requested|cancel request|request sent|pending approval|request to join/.test(b);
  }

  function runGroup(win, doc, cmd) {
    // Acc CHUA la thanh vien -> trang nhom co nut "Tham gia nhom"/"Yeu cau tham gia" (trang thanh vien
    // KHONG co). Phai kiem TRUOC findComposerEntry: nut Tham gia mau xanh, rong -> de bi nham la o soan.
    if (cmd._daThamGia !== true && !cmd.dich) {
      var nut = timNutThamGia(win, doc);
      if (nut) {
        cmd._daThamGia = true;
        report("group-joining", "acc chưa vào nhóm — bấm '" + (textOf(nut) || "Tham gia nhóm").slice(0, 30) + "' rồi mới đăng");
        clickIt(win, nut);
        // Nhom cong khai: vao ngay, o soan hien ra (khong reload) -> doi va dang.
        // Nhom can duyet: nut doi thanh "Da gui yeu cau" -> bao pending.
        var lan = 0;
        var doiVao = win.setInterval(function () {
          lan += 1;
          try {
            if (findComposerEntry(win, doc) && !timNutThamGia(win, doc)) {
              win.clearInterval(doiVao); runGroup(win, doc, cmd); return;   // da vao nhom -> dang
            }
            if (daXinVaoNhom(doc)) {
              win.clearInterval(doiVao);
              report("group-join-pending", "đã gửi yêu cầu vào nhóm — nhóm CẦN DUYỆT, chưa đăng được. Sẽ đăng khi được duyệt.");
              return;
            }
            if (lan >= 10) {   // ~20s van chua vao va chua thay yeu cau cho duyet
              win.clearInterval(doiVao);
              try { dumpPage(doc, true); } catch (eD) {}
              report("no-composer", "đã bấm Tham gia nhưng chưa vào được nhóm (chưa có ô soạn bài)");
            }
          } catch (e) { win.clearInterval(doiVao); report("error", "sau tham gia: " + e); }
        }, 2000);
        return;
      }
    }
    if (cmd.dich) {
      // Trang tai lai sau khi da bam Dang -> KHONG dang lan nua.
      try {
        if (cmd.ma && win.sessionStorage.getItem("lvc_tt") === String(cmd.ma)) {
          report("publish-done", "đã bấm Đăng trước khi trang tải lại"); return;
        }
      } catch (eS) {}
    }
    // Giao dien moi (do that 15/12, trang ca nhan): bam "What's on your mind?" -> Facebook mo CA TRANG
    // /post/create (khong phai hop thoai), trang tai lai -> agent chay lai O DAY. O soan da mo san.
    var trangSoan = !!cmd.dich && ttTrangSoan(win);
    var o = trangSoan ? null : findComposerEntry(win, doc);
    if (trangSoan) {
      report("composer-page", win.location.pathname + String.fromCharCode(10) + ttDump(win, doc));
    } else if (!o) {
      try { dumpPage(doc, true); } catch (eD) {} (function () {
        var dn2 = laTrangDangNhap(win, doc, win.location.href || "");
        if (dn2) { report("logged-out", dn2.slice(0, 160)); return; }
        report("no-composer", "không thấy ô soạn bài trên trang nhóm" + (cmd.dich ? " | " + win.location.href
          + " | " + String(doc.body.innerText || "").replace(/\s+/g, " ").slice(0, 300) : ""));
      })();
      return;
    }
    if (o) {
      report("composer-found", textOf(o));
      if (!clickIt(win, o)) { return; }
    }

    var giay = 0;
    var doiHop = win.setInterval(function () {
      giay += 1;
      var hop = openDialog(doc) || (trangSoan ? doc.body : null);
      // Bai chi co chu: khong gan file nao ca. Hop soan bai mo ra la dien chu
      // duoc luon -- gan file .txt vao thi bai lai co mot tep dinh kem.
      if (hop && cmd.kind === "text") {
        win.clearInterval(doiHop);
        afterGroupAttach(win, doc, cmd);
        return;
      }
      // Tim o chon file tren CA TRANG chu khong chi trong hop thoai: React dat
      // cac o do o mot nhanh khac cua cay DOM, khong nam trong the hop thoai
      // (da do: hop thoai mo roi ma tim ben trong van khong thay o nao).
      var input = hop ? ((cmd.dich && groupFileInput(hop, cmd.kind)) || groupFileInput(doc, cmd.kind)) : null;
      if (cmd.dich && giay < 4) { input = null; }
      if (input) {
        win.clearInterval(doiHop);
        // Nhieu media (anh + video gop 1 bai): cmd.medias = [{path,mime}]. Dinh het
        // vao o media (o nay accept ca image lan video).
        if (cmd.medias && cmd.medias.length) {
          report("attaching", cmd.medias.length + " media");
          attachMany(win, input, cmd.medias, function (ok) {
            if (ok) { afterGroupAttach(win, doc, cmd); }
          });
          return;
        }
        report("attaching", cmd.path);
        attachFile(win, input, cmd.path, function (ok) {
          if (ok) { afterGroupAttach(win, doc, cmd); }
        }, cmd.mime);
        return;
      }
      if (giay >= Math.max(15, cmd.inputTimeout || 60)) {
        win.clearInterval(doiHop);
        try { dumpPage(doc, true); } catch (eD) {}
        report("no-file-input", "hộp soạn bài không có ô chọn file");
      }
    }, 1000);
  }

  /** Bai CHI CHU: chon NGAU NHIEN mot mau nen (phong nen) cho noi bat.
   *
   * Swatch la DIV vuong ~32px, nen la gradient / anh / mau tuoi; xam (mac dinh /
   * khong nen) thi bo. To tien role=button la cho de click. Neu dai mau dang thu
   * gon thi bam nut "Hien thi cac tuy chon phong nen" roi quet lai.
   */
  function pickRandomBackground(win, doc, done) {
    var XAM = ["rgb(201, 204, 209)", "rgb(242, 244, 247)", "rgb(226, 229, 233)",
               "rgb(255, 255, 255)", "rgba(0, 0, 0, 0)"];
    function collect() {
      var seen = [], btns = [], els;
      try { els = doc.querySelectorAll('[role="dialog"] div'); } catch (e) { return []; }
      for (var i = 0; i < els.length; i++) {
        var el = els[i], r;
        try { r = el.getBoundingClientRect(); } catch (e) { continue; }
        if (r.width < 28 || r.width > 40 || r.height < 28 || r.height > 40) { continue; }
        var st = win.getComputedStyle(el);
        var bg = st.backgroundImage || "", bc = st.backgroundColor || "";
        var la_mau = /gradient|url\(/.test(bg) || XAM.indexOf(bc) < 0;
        if (!la_mau) { continue; }
        var anc = null;
        for (var p = el; p && p !== doc.body; p = p.parentElement) {
          if (p.getAttribute && p.getAttribute("role") === "button") { anc = p; break; }
        }
        if (anc && seen.indexOf(anc) < 0) { seen.push(anc); btns.push(anc); }
      }
      return btns;
    }
    function clickToggle() {
      try {
        var bs = doc.querySelectorAll('[role="dialog"] [role="button"][aria-label]');
        for (var j = 0; j < bs.length; j++) {
          if (/phông nền|background/i.test(bs[j].getAttribute("aria-label") || "")) {
            bs[j].click(); return true;
          }
        }
      } catch (e) {}
      return false;
    }
    function chon(btns) {
      var pick = btns[Math.floor(Math.random() * btns.length)];
      try {
        pick.scrollIntoView({ block: "center" });
        pick.click();
        report("background-picked", "có " + btns.length + " mẫu, chọn ngẫu nhiên 1");
      } catch (e) { report("background-error", String(e)); }
      win.setTimeout(done, 900);
    }
    // Dai mau thuong HIEN SAN khi co chu, nhung render tre -> POLL nhieu lan thay
    // vi thu mot lan. Chi bam nut "bung" khi mai khong thay (du phong).
    var tries = 0, toggled = false;
    (function attempt() {
      tries++;
      var btns = collect();
      if (btns.length) { chon(btns); return; }
      if (tries >= 4 && !toggled) { toggled = true; clickToggle(); }
      if (tries < 8) { win.setTimeout(attempt, 600); return; }
      report("background-none", "không thấy mẫu màu (chữ quá dài / FB đổi giao diện)");
      done();
    })();
  }

  /* ------------------------------------------- dang THANG (trang ca nhan / fanpage) */

  /** Moi thu bam duoc trong cac HOP THOAI / MENU dang hien (chi de soi giao dien). */
  /** Dang o trang soan bai rieng /post/create (khong phai hop thoai). */
  function ttTrangSoan(win) {
    try { return /^\/post\/create\/?$/.test(win.location.pathname || ""); } catch (e) { return false; }
  }

  /** Pham vi tim nut cua composer: hop thoai; o trang soan /post/create (khong co hop thoai) thi
   *  them vung main. */
  function ttD(doc) {
    return ttTrangSoan(doc.defaultView) ? ':is([role="dialog"],[role="main"])' : '[role="dialog"]';
  }

  function ttDump(win, doc) {
    var ra = [];
    var ds = doc.querySelectorAll('[role="dialog"], [role="menu"], [role="listbox"]'
                                  + (ttTrangSoan(win) ? ', [role="main"]' : ''));
    for (var d = 0; d < ds.length; d++) {
      var r0 = ds[d].getBoundingClientRect();
      if (r0.width < 10 || r0.height < 10) { continue; }
      ra.push("## " + ds[d].getAttribute("role") + " [" + (ds[d].getAttribute("aria-label") || "").slice(0, 40)
              + "] @" + [r0.left, r0.top, r0.width, r0.height].map(Math.round).join(","));
      var els = ds[d].querySelectorAll('[role="button"],[role="radio"],[role="checkbox"],[role="switch"],'
        + '[role="menuitem"],[role="menuitemradio"],[role="menuitemcheckbox"],[role="option"],button,input,'
        + '[contenteditable="true"],h2');
      for (var i = 0; i < els.length; i++) {
        var e = els[i], r = e.getBoundingClientRect();
        if (r.width < 4 && e.tagName !== "INPUT") { continue; }
        ra.push((e.getAttribute("role") || e.tagName.toLowerCase() + ":" + (e.getAttribute("type") || ""))
          + " | " + (e.getAttribute("aria-label") || "").slice(0, 90) + " | " + textOf(e).slice(0, 60)
          + " | " + [r.left, r.top, r.width, r.height].map(Math.round).join(",")
          + (e.getAttribute("aria-disabled") === "true" ? " KHOA" : "")
          + (e.getAttribute("aria-checked") ? " checked=" + e.getAttribute("aria-checked") : "")
          + (e.tagName === "INPUT" && e.checked ? " CHECKED" : "")
          + (e.tagName === "INPUT" && e.type === "text" && e.value ? " ='" + e.value.slice(0, 40) + "'" : ""));
      }
    }
    return ra.join(String.fromCharCode(10));
  }

  //: Dang dien mo ta cho luong dang THANG -> chi nhan o soan nam TRONG hop nay (trang co hop bong).
  var TT_HOP = null;

  function ttHien(el) {
    try { var r = el.getBoundingClientRect(); return r.width > 2 && r.height > 2; }
    catch (e) { return false; }
  }
  function ttNhan(el) { return ((el.getAttribute("aria-label") || "") + " " + textOf(el)).trim(); }

  /** Hop soan bai THAT. Gan file xong Facebook dung THEM mot hop "Create post" (hop cu thanh hop
   *  bong, rong, o duoi) -> hop that la hop CO MEDIA; bai chi chu thi hop co o soan. */
  function ttHop(doc, cmd) {
    var ds = doc.querySelectorAll(ttD(doc)), chon = null, trang = ttTrangSoan(doc.defaultView);
    for (var i = 0; i < ds.length; i++) {
      if (!ttHien(ds[i]) || !ds[i].querySelector('[contenteditable="true"]')) { continue; }
      // Trang /post/create: video xem truoc nam o cot "Preview" BEN NGOAI vung main.
      if (cmd.kind === "text" || ds[i].querySelector('video, img[src^="blob:"], img[src^="data:image/jp"]')
          || (trang && ds[i].getAttribute("role") === "main" && doc.querySelector("video"))) { chon = ds[i]; }
    }
    return chon;
  }

  var TT_NUT = /^(next|tiếp|tiếp tục|continue|post|đăng|share|chia sẻ|publish|share now|post now|đăng ngay|chia sẻ ngay)$/i;

  /** Cac nut Next / Dang bam duoc THAT (giua nut khong bi gi che) trong moi hop thoai. */
  function ttNutXanh(win, doc, lich) {
    var ra = [], els = doc.querySelectorAll(ttD(doc) + ' [role="button"], ' + ttD(doc) + ' button');
    for (var i = 0; i < els.length; i++) {
      var e = els[i];
      if (!ttHien(e) || e.getAttribute("aria-disabled") === "true") { continue; }
      // KHONG loc theo mau: nen xanh nam o LOP CON, chinh role=button thi trong suot.
      var chuNut = textOf(e) || e.getAttribute("aria-label") || "";
      if (!TT_NUT.test(chuNut) && !(lich && TT_LICH_NUT.test(chuNut))) { continue; }
      try { e.scrollIntoView({ block: "nearest" }); } catch (e1) {}
      var r = e.getBoundingClientRect();
      if (r.width < 90) { continue; }
      var tren = doc.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
      if (!tren || !e.contains(tren)) { continue; }
      ra.push({ el: e, top: r.top, chu: textOf(e) });
    }
    ra.sort(function (a, b) { return b.top - a.top; });
    return ra;
  }

  /** Hop goi y #hashtag / @tag cua o soan dang xo (mo ta ket thuc bang "#bodycam"), hoac null. No CHE
   *  dong "Scheduling options" / nut Post / Schedule (nguoi dung bao 16/12). Danh sach gio "12:15 PM"
   *  cua hop hen gio cung la listbox -> chi nhan muc bat dau bang # hoac @. */
  function ttGoiYMo(doc) {
    var ds = doc.querySelectorAll('[role="listbox"] [role="option"]');
    for (var i = 0; i < ds.length; i++) {
      if (ttHien(ds[i]) && /^\s*[#@]/.test(textOf(ds[i]))) { return ds[i].closest('[role="listbox"]'); }
    }
    return null;
  }

  /** Dong hop goi y nhu nguoi: go dau cach THAT sau #tag (tag ket thuc, goi y tu tat; mo ta chi them mot
   *  dau cach cuoi). O soan mat tieu diem thi KHONG go (Space bam nham nut). Thu that 16/12: mat tieu diem
   *  goi y van mo, hop soan khong co tieu de nao bam duoc, con bam BAT KY dau ngoai hop goi y la no dong
   *  -> bam vao body bang su kien trong trang (chuot that theo toa do co the trung lop nen, dong hop soan). */
  function ttDongGoiY(win, doc) {
    var lay = layLaiTieuDiem(win, doc), a = doc.activeElement;
    if (a && a.isContentEditable) {
      var loi = phimTip(win, " ", 32, "Space");
      return (loi ? "gõ dấu cách lỗi: " + loi : "gõ dấu cách") + (lay ? " (" + lay + ")" : "");
    }
    bamVaoO(win, doc.body);
    return "ô soạn mất tiêu điểm — bấm ra nền trang";
  }

  /** Cho ``tim()`` ra thu gi do (moi 500ms), het gio -> xong(null). */
  function ttCho(win, giay, tim, xong) {
    var n = 0, t = win.setInterval(function () {
      var x = null; n += 1;
      try { x = tim(); } catch (e) {}
      if (x || n >= giay * 2) { win.clearInterval(t); xong(x || null); }
    }, 500);
  }
  function ttNut(goc, re, sel) {
    var els = goc ? goc.querySelectorAll(sel || '[role="button"], button') : [];
    for (var i = 0; i < els.length; i++) {
      if (ttHien(els[i]) && (re.test(els[i].getAttribute("aria-label") || "") || re.test(textOf(els[i])))) {
        return els[i];
      }
    }
    return null;
  }

  var TT_RIENG_TU = /^(post audience|đối tượng của bài viết|đối tượng bài viết|edit privacy|edit audience|chỉnh sửa quyền riêng tư|chỉnh sửa đối tượng)/i;
  var TT_CONG_KHAI = /^\s*(?:post audience|đối tượng của bài viết|đối tượng bài viết)?\s*(public|công khai)/i;
  var TT_XONG = /^(done|xong|save|lưu)$/i;
  var TT_AI = /(ai label|nhãn ai)/i;

  /** Doi doi tuong sang CONG KHAI + tich "dat lam mac dinh" (nguoi dung 10/12). */
  function ttCongKhai(win, doc, cmd, xong) {
    var nut = ttNut(ttHop(doc, cmd), TT_RIENG_TU);
    if (!nut) { report("tt-congkhai", "không có nút chọn đối tượng"); xong(cmd.dich !== "canhan"); return; }
    if (TT_CONG_KHAI.test(textOf(nut))) { report("tt-congkhai", "đã Công khai sẵn"); xong(true); return; }
    var cu = textOf(nut);
    clickIt(win, nut);
    function dong() {
      // Dong chua radio ma chu bat dau bang "Public / Công khai".
      var rs = doc.querySelectorAll(ttD(doc) + ' input[type="radio"]');
      for (var i = 0; i < rs.length; i++) {
        for (var p = rs[i].parentElement, n = 0; p && n < 10; p = p.parentElement, n++) {
          var t = textOf(p);
          if (!t || !ttHien(rs[i])) { continue; }
          if (TT_CONG_KHAI.test(t) && p.querySelectorAll('input[type="radio"]').length === 1) { return rs[i]; }
          break;
        }
      }
      return null;
    }
    ttCho(win, 10, dong, function (rd) {
      if (!rd) { xong(false, "không thấy mục Công khai"); return; }
      report("tt-ds", "radio Công khai thấy, checked=" + rd.checked);
      if (!rd.checked) { clickIt(win, rd); }
      win.setTimeout(function () {
        var h = rd.closest(ttD(doc)) || ttHop(doc, cmd), cb = h && h.querySelector('input[type="checkbox"]');
        var macDinh = false;
        if (cb) {
          if (!cb.checked && cb.getAttribute("aria-disabled") !== "true") { clickIt(win, cb); }
          macDinh = true;
        }
        win.setTimeout(function () {
          var d = ttNut(h, TT_XONG) || ttNut(ttHop(doc, cmd), TT_XONG);
          if (!d) { xong(false, "không thấy nút Xong"); return; }
          if (cb) { macDinh = !!cb.checked; }
          clickIt(win, d);
          ttCho(win, 10, function () {
            var n2 = ttNut(ttHop(doc, cmd), TT_RIENG_TU);
            return n2 && TT_CONG_KHAI.test(textOf(n2));
          }, function (ok) {
            report("tt-congkhai", ok ? cu + " → Công khai" + (macDinh ? " (đặt làm mặc định)" : " (KHÔNG đặt được mặc định)")
                                     : "bấm rồi mà vẫn chưa Công khai");
            xong(!!ok, "chọn Công khai nhưng không ăn");
          });
        }, 1200);
      }, 1500);
    });
  }

  /** Bat "Gắn nhãn AI". Giao dien KHONG co nut nay -> bao roi di tiep. */
  function ttNhanAi(win, doc, cmd, xong) {
    if (!cmd.nhanAi) { xong(true); return; }
    var nut = ttNut(ttHop(doc, cmd), TT_AI);
    var sw0 = nut ? null : ttNut(ttHop(doc, cmd), TT_AI, '[role="switch"]');
    if (sw0) {
      var batAi = function () {
        var d = [sw0].concat(Array.prototype.slice.call(sw0.querySelectorAll('[role="switch"], input[type="checkbox"]')));
        return d.some(function (e) { return e.getAttribute("aria-checked") === "true" || e.checked; });
      };
      if (batAi()) { report("tt-ai", "nhãn AI đã bật sẵn"); xong(true); return; }
      clickIt(win, sw0);
      ttCho(win, 5, function () {
        var k = ttNut(doc, /^(got it|đã hiểu|ok)$/i, ttD(doc) + ' [role="button"]');
        if (k) { clickIt(win, k); }
        return batAi();
      }, function (b) {
        if (b) { report("tt-ai", "đã bật nhãn AI (công tắc trong composer)"); xong(true); return; }
        var con = sw0.querySelector('[role="switch"], input[type="checkbox"]');
        if (con) { clickIt(win, con); }
        ttCho(win, 5, batAi, function (b2) {
          report("tt-ai", b2 ? "đã bật nhãn AI (công tắc con)" : "bấm công tắc nhãn AI không ăn");
          xong(!!b2, "công tắc nhãn AI không bật");
        });
      });
      return;
    }
    if (!nut) { report("tt-ai", "composer này không có nút nhãn AI — bỏ qua"); xong(true); return; }
    if (/ai label on|đang bật|nhãn ai: bật/i.test(ttNhan(nut))) { report("tt-ai", "nhãn AI đã bật sẵn"); xong(true); return; }
    clickIt(win, nut);
    function cong() { return ttNut(doc, TT_AI, ttD(doc) + ' [role="switch"], ' + ttD(doc) + ' input[type="checkbox"]'); }
    ttCho(win, 10, cong, function (sw) {
      if (!sw) { xong(false, "không thấy công tắc nhãn AI"); return; }
      if (sw.getAttribute("aria-checked") !== "true" && !sw.checked) { clickIt(win, sw); }
      win.setTimeout(function () {
        var s2 = cong(), bat = !!s2 && (s2.getAttribute("aria-checked") === "true" || s2.checked);
        var ok = ttNut(doc, /^(got it|đã hiểu|ok|done|xong)$/i, ttD(doc) + ' [role="button"]');
        if (!bat || !ok) { xong(false, "công tắc nhãn AI bật=" + bat + " nút xong=" + !!ok); return; }
        clickIt(win, ok);
        ttCho(win, 8, function () { return !cong(); }, function (dong2) {
          win.setTimeout(function () {
            var n3 = ttNut(ttHop(doc, cmd), TT_AI);
            report("tt-ai", "đã bật nhãn AI (" + (n3 ? textOf(n3) : "?") + ")");
            xong(true);
          }, 1000);
        });
      }, 1500);
    });
  }

  // ------------------------------------------------ HEN GIO khi dang thang (nguoi dung 11/12)
  // Facebook co HAI giao dien, moi trang / acc mot kieu:
  //  A. Hop "Reel settings": mo ta o ngay duoi day.
  //  B. Ca trang /post/create ("Create reel"): nut "Schedule" nam canh "Post" ngay tu dau. Bam no
  //     -> o ngay / gio -> nut chot CHINH LA gui bai (hoac ve lai composer voi nut "Schedule" xanh).
  // Kieu A: buoc cuoi "Reel settings" -> dong "Scheduling options" -> o Date + o Time -> "Schedule for
  // later" -> ve lai "Reel settings": nut xanh "Post" doi thanh "Schedule".
  // Doi chieu HAI lan: gia tri o ngay/gio, roi dong chu Facebook hien lai ("Today at 12:15 PM") --
  // o nhap co khi nhan chu ma Facebook van giu gio cu. Lech mot chut la DUNG, khong bam.
  var TT_LICH_DONG = /^(scheduling options|(tùy|tuỳ|lựa) chọn (lên lịch|đặt lịch|lịch))/i;
  var TT_LICH_SAU = /^(schedule for later|(lên lịch|đặt lịch|hẹn giờ) .*sau.*)$/i;
  var TT_LICH_NUT = /^(schedule|schedule (post|reel)|lên lịch|đặt lịch|hẹn giờ|lên lịch đăng)$/i;
  function ttLichSel(doc) { return ttD(doc) + ' [role="button"], ' + ttD(doc) + ' button'; }
  //: Ban khac cua khung ngay/gio (gap 13/12, tieng Viet): 2 radio "Đăng ngay / Lên lịch" + nut "Xong".
  var TT_LICH_XONG = /^(done|xong)$/i;
  var THU_EN = ["sun", "mon", "tue", "wed", "thu", "fri", "sat"];
  var THU_VI = ["chủ nhật", "thứ hai", "thứ ba", "thứ tư", "thứ năm", "thứ sáu", "thứ bảy"];

  /** So phut trong ngay doc tu chu ("12:15 PM", "20:30", "8:30 CH"), hoac null. */
  function ttDocGio(chu) {
    var m = /(\d{1,2}):(\d{2})(?:\s*(am|pm|a\.m|p\.m|sa|ch)(?![a-z]))?/i.exec(String(chu || ""));
    if (!m) { return null; }
    var h = parseInt(m[1], 10), p = parseInt(m[2], 10), b = (m[3] || "").toLowerCase();
    if (h > 23 || p > 59) { return null; }
    if (b) { h = (h % 12) + (b.charAt(0) === "p" || b === "ch" ? 12 : 0); }
    return h * 60 + p;
  }

  /** [ngay, thang, nam | 0] doc tu chu (co the nam giua cau), hoac null.
   *  ``thangTruoc``: "12/11/2026" la thang 12 (My) hay ngay 12. */
  function ttDocNgay(chu, thangTruoc) {
    var t = String(chu || "").toLowerCase(), m, th, re;
    function so(x) { return x ? parseInt(x, 10) : 0; }
    m = /(\d{4})-(\d{1,2})-(\d{1,2})/.exec(t);
    if (m) { return [so(m[3]), so(m[2]), so(m[1])]; }
    m = /(\d{1,2})[\/.](\d{1,2})[\/.](\d{4})/.exec(t);
    if (m) {
      var a = so(m[1]), b = so(m[2]), mdy = a > 12 ? false : (b > 12 ? true : !!thangTruoc);
      return mdy ? [b, a, so(m[3])] : [a, b, so(m[3])];
    }
    m = /(\d{1,2})\s+(?:thg|tháng)\s*(\d{1,2})(?:,?\s*(?:năm\s*)?(\d{4}))?/.exec(t);
    if (m) { return [so(m[1]), so(m[2]), so(m[3])]; }
    re = /([a-z]{3,})\.?\s+(\d{1,2})(?![\d:])(?:,?\s+(\d{4}))?/g;         // Dec 11, 2026
    while ((m = re.exec(t))) {
      th = THANG_EN.indexOf(m[1].slice(0, 3));
      if (th >= 0) { return [so(m[2]), th + 1, so(m[3])]; }
    }
    re = /(\d{1,2})\s+([a-z]{3,})\.?(?:,?\s+(\d{4}))?/g;                   // 11 Dec 2026
    while ((m = re.exec(t))) {
      th = THANG_EN.indexOf(m[2].slice(0, 3));
      if (th >= 0) { return [so(m[1]), th + 1, so(m[3])]; }
    }
    return null;
  }

  function ttCungNgay(a, b) { return !!a && !!b && a[0] === b[0] && a[1] === b[1] && a[2] === b[2]; }

  /** Dong chu Facebook hien lai ("Today at 12:15 PM") co dung gio hen khong. Doc khong ra = KHONG. */
  function ttPhuDeDung(chu, lich) {
    if (ttDocGio(chu) !== ttDocGio(lich.gio)) { return false; }
    var can = ttDocNgay(lich.ngay), nay = ttDocNgay(lich.hom_nay), t = String(chu || "").toLowerCase();
    var n = ttDocNgay(chu, true);
    if (n) { return n[0] === can[0] && n[1] === can[1] && (!n[2] || n[2] === can[2]); }
    if (!nay) { return false; }
    var d = new Date(can[2], can[1] - 1, can[0]);
    var lech = Math.round((d - new Date(nay[2], nay[1] - 1, nay[0])) / 86400000);
    if (/today|hôm nay/.test(t)) { return lech === 0; }
    if (/tomorrow|ngày mai/.test(t)) { return lech === 1; }
    if (lech < 0 || lech > 7) { return false; }
    return t.indexOf(THU_VI[d.getDay()]) >= 0
           || new RegExp("\\b" + THU_EN[d.getDay()] + "[a-z]*\\b").test(t);
  }

  /** Chu se go vao o ngay, theo DUNG kieu o dang hien (``mau``). */
  function ttVietNgay(o, mau, ngay, thangTruoc) {
    var d = ngay[0], m = ngay[1], y = ngay[2], ten = THANG_EN[m - 1];
    function hai(x) { return (x < 10 ? "0" : "") + x; }
    ten = ten.charAt(0).toUpperCase() + ten.slice(1);
    if (o.type === "date" || /^\d{4}-/.test(mau)) { return y + "-" + hai(m) + "-" + hai(d); }
    var vi = /(thg|tháng)/i.exec(mau);
    if (vi) { return d + " " + vi[1] + " " + m + ", " + y; }
    if (/^\d{1,2}\s+[a-z]/i.test(mau)) { return d + " " + ten + " " + y; }
    if (/^\d{1,2}[\/.]/.test(mau) || (!mau && /y{2,4}/i.test(nhanCua(o)))) {
      return thangTruoc ? hai(m) + "/" + hai(d) + "/" + y : hai(d) + "/" + hai(m) + "/" + y;
    }
    return ten + " " + d + ", " + y;
  }

  function ttVietGio(o, mau, phut) {
    var h = Math.floor(phut / 60), p = phut % 60, pp = (p < 10 ? "0" : "") + p;
    if (o.type === "time" || (/\d/.test(mau) && !/[a-z]/i.test(mau))) { return (h < 10 ? "0" : "") + h + ":" + pp; }
    var vi = /\b(sa|ch)\b/i.test(mau);
    return (h % 12 || 12) + ":" + pp + " " + (h >= 12 ? (vi ? "CH" : "PM") : (vi ? "SA" : "AM"));
  }

  /** Giua phan tu KHONG bi thu khac che (buoc cu cua hop soan con nam trong trang). ``cap``: cho
   *  phep lop phu nam trong phan tu cha toi ngan nay cap (Facebook phu lop hover len chu). */
  function ttTren(doc, el, cap) {
    var r = el.getBoundingClientRect(), giua = r.left + r.width / 2;
    // Buoc cu bi day ra NGOAI man hinh theo chieu ngang: khong phai dang hien, cung khong cuon toi.
    if (giua < 0 || giua > doc.documentElement.clientWidth) { return false; }
    try { el.scrollIntoView({ block: "nearest" }); } catch (e) {}
    r = el.getBoundingClientRect();
    var x = doc.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    for (var p = el, n = 0; x && p && n <= cap; p = p.parentElement, n++) { if (p.contains(x)) { return true; } }
    return false;
  }

  /** Dong "Scheduling options" cua "Reel settings", hoac null. */
  function ttDongLich(doc) {
    var els = doc.querySelectorAll(ttLichSel(doc) + ', ' + ttD(doc) + ' [role="link"], ' + ttD(doc) + ' [role="listitem"]');
    for (var i = 0; i < els.length; i++) {
      var e = els[i];
      if (ttHien(e) && (TT_LICH_DONG.test(textOf(e)) || TT_LICH_DONG.test(e.getAttribute("aria-label") || ""))
          && ttTren(doc, e, 0)) { return e; }
    }
    // Dong khong mang role nao: bam thang vao chu (tieu de hop ngay/gio cung chu nay -> loai ra).
    els = doc.querySelectorAll(ttD(doc) + ' span, ' + ttD(doc) + ' div');
    for (i = 0; i < els.length; i++) {
      e = els[i];
      if (!e.children.length && ttHien(e) && TT_LICH_DONG.test(textOf(e))
          && !e.closest('h1, h2, h3, [role="heading"]') && ttTren(doc, e, 3)) { return e; }
    }
    return null;
  }

  /** Ca dong: "Scheduling options  Today at 12:15 PM". */
  function ttChuDong(el) {
    var t = "";
    for (var p = el, n = 0; p && n < 7; p = p.parentElement, n++) {
      t = String(p.innerText || p.textContent || "").replace(/\s+/g, " ").trim();
      if (t.replace(TT_LICH_DONG, "").trim().length > 8) { break; }
    }
    return t.slice(0, 120);
  }

  function ttGiaTri(o) { return String((o.tagName === "INPUT" ? o.value : textOf(o)) || "").trim(); }

  /** O ngay (``doc1`` = ttDocNgay) / o gio (ttDocGio) dang hien: theo gia tri, khong co thi theo nhan. */
  function ttONhap(doc, doc1, nhan) {
    var els = doc.querySelectorAll('input, ' + ttD(doc) + ' [role="combobox"]'), theoNhan = null;
    for (var i = 0; i < els.length; i++) {
      var o = els[i];
      if (!ttHien(o) || o.getAttribute("role") === "spinbutton"
          || /^(hidden|file|checkbox|radio|search)$/.test(o.type || "")) { continue; }
      if (doc1(ttGiaTri(o)) !== null) { return o; }
      var bao = o.closest("label"), id = o.getAttribute("aria-labelledby"), lb = id && doc.getElementById(id);
      if (!theoNhan && o.closest(ttD(doc))
          && (nhan.test(nhanCua(o)) || (bao && nhan.test(textOf(bao))) || (lb && nhan.test(textOf(lb))))) {
        theoNhan = o;
      }
    }
    return theoNhan;
  }
  function ttONgay(doc) { return ttONhap(doc, ttDocNgay, /^(date|ngày)/i) || _oNgay(doc); }
  function ttOGio(doc) { return ttONhap(doc, ttDocGio, /^(time|giờ|thời gian)/i); }

  /** Khung gio DANG HIEN (khong tinh khung an con sot trong trang). */
  function ttKhungHien(doc) { var o = ttONgay(doc); return !!o && ttTren(doc, o, 1); }

  /** Bam vao o. O dang bi lich / danh sach xo ra che thi khong dung chuot that (bam nham ngay khac). */
  function ttBamO(win, doc, o) {
    if (ttTren(doc, o, 1)) { bamThatVaoO(win, o); } else { bamVaoO(win, o); }
  }

  function ttGo(win, doc, o, s, lan) {
    if (o.tagName !== "INPUT") { return; }
    if (lan % 2 === 0) {
      try {
        o.focus(); o.select();
        if (doc.execCommand("insertText", false, s)) { o.blur(); return; }
      } catch (e) {}
    }
    datNative(win, o, s);
  }

  /** Dien mot o den khi ``c.dung(o)``: bam vao o -> muc dung co san trong lich / danh sach vua xo ra
   *  thi bam muc do, khong thi go; doc lai sau 1,5 giay. */
  function ttDienO(win, doc, c, xong) {
    var lan = 0;
    (function thu() {
      var o = c.tim();
      if (o && c.dung(o)) {
        report("tt-lich-o", c.ten + ": '" + ttGiaTri(o) + "'" + (lan ? " (sau " + lan + " lần)" : " (đúng sẵn)"));
        var bang = doc.querySelector('[role="grid"], [role="listbox"]'), h = null;
        // Tieu de GAN o nay nhat: bam ra ngoai khung hen gio la no dong mat.
        for (var p = o.parentElement, n = 0; p && n < 6 && !h; p = p.parentElement, n++) {
          h = p.querySelector('h1, h2, h3, [role="heading"]');
        }
        if (bang && ttHien(bang) && h) { bamVaoO(win, h); }     // dong lich / danh sach con xo
        win.setTimeout(function () { xong(true); }, 800);
        return;
      }
      if (lan >= 6) {
        xong(false, "ô " + c.ten + " không nhận '" + c.can + "' sau " + lan + " lần (ô đang là '"
             + (o ? ttGiaTri(o) : "không thấy ô") + "') [" + (o ? taO(o) : "-") + "]");
        return;
      }
      lan += 1;
      if (!o) { win.setTimeout(thu, 1500); return; }
      layLaiTieuDiem(win, doc);
      ttBamO(win, doc, o);
      win.setTimeout(function () {
        var muc = c.muc(), o2 = c.tim() || o;
        if (muc) { report("tt-lich-chon", c.ten + ": chọn '" + (textOf(muc) || nhanCua(muc)) + "'"); clickIt(win, muc); }
        else { c.go(o2, lan); }
        win.setTimeout(thu, 1500);
      }, 1000);
    })();
  }

  /** Muc cuoi (sau nhat) khop ``dung`` trong lich / danh sach dang xo. */
  function ttMuc(doc, sel, dung) {
    var els = doc.querySelectorAll(sel), chon = null;
    for (var i = 0; i < els.length; i++) {
      if (ttHien(els[i]) && els[i].getAttribute("aria-disabled") !== "true" && dung(els[i])) { chon = els[i]; }
    }
    return chon;
  }

  /** O gio kieu Business Suite: ba o xoay gio / phut / AM-PM. */
  function ttDienGioXoay(win, doc, phut, xong) {
    var lan = 0;
    function doc1() {
      var g = _oGio(doc), p = _oPhut(doc), b = g && _la12Gio(g) ? _oBuoi(doc) : null;
      if (!g || !p || (_la12Gio(g) && !b)) { return null; }
      var h = _spinNow(g), pp = _spinNow(p);
      if (h === null || pp === null) { return null; }
      if (b) {
        var chu = String(b.getAttribute("aria-valuetext") || b.getAttribute("aria-valuenow") || b.value || "");
        var chieu = /^(pm|ch|1)$/i.test(chu.trim()) ? 12 : (/^(am|sa|0)$/i.test(chu.trim()) ? 0 : null);
        if (chieu === null) { return null; }
        h = h % 12 + chieu;
      }
      return h * 60 + pp;
    }
    (function thu() {
      var co = doc1();
      if (co === phut) { report("tt-lich-o", "giờ (ô xoay): đúng"); xong(true); return; }
      if (lan >= 6) { xong(false, "ô xoay giờ/phút không vào đúng (cần " + phut + " phút, đang " + co + ")"); return; }
      var g = _oGio(doc), p = _oPhut(doc), h = Math.floor(phut / 60);
      if (g) { datSpin(win, g, _la12Gio(g) ? (h % 12 || 12) : h); }
      if (p) { datSpin(win, p, phut % 60); }
      var b = g && _la12Gio(g) ? _oBuoi(doc) : null;
      if (b) { _datBuoi(win, b, h >= 12 ? "PM" : "AM", lan % 3); }
      lan += 1;
      win.setTimeout(thu, 2000);
    })();
  }

  /** Danh dau da gui bai: trang tai lai giua chung thi khong dang lan nua (xem runGroup). */
  function ttDanhDau(win, cmd) {
    try { win.sessionStorage.setItem("lvc_tt", String(cmd.ma || "")); } catch (e) {}
  }

  var TT_CHOT = /^(schedule( for later| post| reel)?|save|done|update|apply|confirm|set|(lên lịch|đặt lịch|hẹn giờ).*|lưu|xong|cập nhật|áp dụng|xác nhận)$/i;

  /** Kieu B: nut chot o ngay / gio -- nut gan o ngay nhat. ``nutMo`` = nut "Schedule" da bam de mo
   *  khung; chi dung lai no khi chinh no bien thanh nut chot (khong con nut Post nao ben canh). */
  function ttNutChot(win, doc, nutMo) {
    function duoc(e) { return ttHien(e) && e.getAttribute("aria-disabled") !== "true" && !e.disabled; }
    var conPost = ttNutXanh(win, doc).length > 0;
    for (var p = ttONgay(doc), n = 0; p && p !== doc.body && n < 15; p = p.parentElement, n++) {
      var els = p.querySelectorAll('[role="button"], button'), chon = null;
      for (var i = 0; i < els.length; i++) {
        if (!duoc(els[i]) || (els[i] === nutMo && conPost)) { continue; }
        var chu = textOf(els[i]) || els[i].getAttribute("aria-label") || "";
        if (TT_CHOT.test(chu) && (!chon || /schedule|lịch|hẹn/i.test(chu))) { chon = els[i]; }
      }
      if (chon) { return chon; }
    }
    return null;
  }

  /** Nut "Xong / Done" chot khung ngay/gio, hoac null. Chu nay co o nhieu hop khac (doi tuong,
   *  cac buoc cu cua hop soan nam ngoai man hinh) -> chi lay nut GAN o ngay nhat va dang hien
   *  that. Bam nham cung khong sao: xacNhan con doi chieu dong Facebook ghi gio hen. */
  function ttNutXongLich(doc) {
    // 15 cap nhu ttNutChot: Facebook long rat nhieu lop div giua o ngay va nut.
    for (var p = ttONgay(doc), n = 0; p && p !== doc.body && n < 15; p = p.parentElement, n++) {
      var els = p.querySelectorAll('[role="button"], button');
      for (var i = 0; i < els.length; i++) {
        var e = els[i], chu = textOf(e) || e.getAttribute("aria-label") || "";
        if (TT_LICH_XONG.test(chu) && ttHien(e) && e.getAttribute("aria-disabled") !== "true"
            && ttTren(doc, e, 2)) { return e; }
      }
    }
    return null;
  }

  /** Trong composer co cho nao ghi dung gio hen khong (kieu B, sau khi chot). */
  function ttThayGio(doc, lich) {
    var els = doc.querySelectorAll(ttD(doc) + ' [role="button"], ' + ttD(doc) + ' span');
    for (var i = 0; i < els.length; i++) {
      if (ttHien(els[i]) && ttPhuDeDung(textOf(els[i]), lich)) { return true; }
    }
    return false;
  }

  /** Moi o nhap dang hien (chan doan khi khung hen gio la kieu chua biet). */
  function ttCacO(doc) {
    var ra = [], els = doc.querySelectorAll('input, select, [role="combobox"], [role="spinbutton"]');
    for (var i = 0; i < els.length && ra.length < 25; i++) {
      if (ttHien(els[i])) { ra.push(taO(els[i]) + " ='" + ttGiaTri(els[i]).slice(0, 40) + "'"); }
    }
    return ra.join(" ; ");
  }

  /** Hen gio cho bai dang soan: bam ``nutMo`` -> dien ngay / gio -> chot -> xong(ok, vi).
   *  Kieu A dung TRUOC nut dang cuoi cung; kieu B (``kieuB``) thi nut chot co the da gui bai. */
  function ttHenGio(win, doc, cmd, nutMo, kieuB, xong) {
    var lich = cmd.lich, ngay = ttDocNgay(lich.ngay), phut = ttDocGio(lich.gio), daXong = false;
    var mdy = !/^vi/i.test(doc.documentElement.lang || "");
    function het(ok, vi) { if (!daXong) { daXong = true; xong(ok, vi); } }
    if (!ngay || !ngay[2] || phut === null) { het(false, "giờ hẹn không hợp lệ: " + lich.ngay + " " + lich.gio); return; }
    win.setTimeout(function () { het(false, "hẹn giờ quá 2 phút chưa xong"); }, 120000);
    function ngayDung(o) { return ttCungNgay(ttDocNgay(ttGiaTri(o), mdy), ngay); }
    function coO() { return ttONgay(doc) && (ttOGio(doc) || _cacSpin(doc).length >= 2); }
    /** Nhu setTimeout / ttCho nhung loi bat ngo thi bao hong thay vi treo. */
    function an(f) { return function (x) { if (daXong) { return; } try { f(x); } catch (e) { het(false, String(e)); } }; }

    report("schedule-open", "bấm '" + (kieuB ? textOf(nutMo) : ttChuDong(nutMo)) + "'");
    clickIt(win, nutMo);
    ttCho(win, 15, coO, an(function (co) {
      if (!co) { het(false, "bấm nút hẹn giờ rồi mà không thấy ô ngày / giờ | các ô: " + ttCacO(doc)); return; }
      win.setTimeout(an(dienNgay), 1500);
    }));

    function dienNgay() {
      var dau = ttDocNgay(ttGiaTri(ttONgay(doc)), mdy);
      ttDienO(win, doc, {
        ten: "ngày", can: lich.ngay, tim: function () { return ttONgay(doc); }, dung: ngayDung,
        muc: function () {
          return ttMuc(doc, '[role="gridcell"], [role="grid"] [role="button"], [role="grid"] td, [role="grid"] button',
            function (e) { return ttCungNgay(ttDocNgay(e.getAttribute("aria-label") || "", mdy), ngay); });
        },
        go: function (o, lan) {
          // Bam vao thi o hay doi "Dec 11, 2026" -> "12/11/2026": do ra thang truoc hay ngay truoc.
          var s = /^(\d{1,2})[\/.](\d{1,2})[\/.]/.exec(ttGiaTri(o));
          if (s && dau && dau[0] !== dau[1]) {
            if (+s[1] === dau[1] && +s[2] === dau[0]) { mdy = true; }
            if (+s[1] === dau[0] && +s[2] === dau[1]) { mdy = false; }
          }
          ttGo(win, doc, o, ttVietNgay(o, ttGiaTri(o), ngay, mdy), lan);
        },
      }, an2(dienGio));
    }
    function dienGio() {
      if (!ttOGio(doc)) { ttDienGioXoay(win, doc, phut, an2(xacNhan)); return; }
      var mau = ttGiaTri(ttOGio(doc));
      ttDienO(win, doc, {
        ten: "giờ", can: lich.gio, tim: function () { return ttOGio(doc); },
        dung: function (o) { return ttDocGio(ttGiaTri(o)) === phut; },
        muc: function () {
          return ttMuc(doc, '[role="option"], [role="menuitem"], [role="menuitemradio"]', function (e) {
            return textOf(e).length <= 12 && ttDocGio(textOf(e)) === phut; });
        },
        go: function (o, lan) { ttGo(win, doc, o, ttVietGio(o, ttGiaTri(o) || mau, phut), lan); },
      }, an2(xacNhan));
    }
    /** ``tiep`` chi chay khi o vua dien da dung. */
    function an2(tiep) { return function (ok, vi) { if (!ok) { het(false, vi); return; } an(tiep)(); }; }

    function xacNhan() {
      var o = ttONgay(doc);
      if (!o || !ngayDung(o)) { het(false, "điền giờ xong thì ô ngày thành '" + (o ? ttGiaTri(o) : "?") + "'"); return; }
      if (kieuB) {
        ttCho(win, 15, function () { return ttNutChot(win, doc, nutMo); }, an(function (n) {
          if (!n) { het(false, "điền xong ngày / giờ mà không thấy nút chốt"); return; }
          // Kieu B: nut chot co the GUI bai luon -> che do thu dung TRUOC khi bam.
          if (cmd.lichThu) { het(true, "đã điền " + lich.ngay + " " + lich.gio + ", KHÔNG bấm '" + textOf(n) + "' (thử)"); return; }
          ttDanhDau(win, cmd);
          var chuNut = textOf(n);
          clickIt(win, n);
          het(true, "đã điền " + lich.ngay + " " + lich.gio + ", bấm '" + chuNut + "'");
        }));
        return;
      }
      function nut() {
        var n = ttNut(doc, TT_LICH_SAU, ttLichSel(doc));
        return n && n.getAttribute("aria-disabled") !== "true" ? n : ttNutXongLich(doc);
      }
      ttCho(win, 15, nut, an(function (n) {
        if (!n) { het(false, "không thấy nút chốt giờ ('Schedule for later' / 'Xong') bấm được"); return; }
        report("schedule-confirm", "bấm '" + textOf(n) + "'");
        clickIt(win, n);
        var chu = "";
        ttCho(win, 20, function () {
          // KHONG doi o ngay bien mat: ve "Reel settings" roi Facebook van giu khung gio an trong
          // trang (loi that 11/12). Dong nay hien ra lai = da ve.
          var d = ttDongLich(doc);
          chu = d ? ttChuDong(d) : chu;
          return d && ttPhuDeDung(chu, lich);
        }, an(function (ok) {
          het(!!ok, ok ? "Facebook ghi '" + chu + "'"
                       : "cần hẹn " + lich.ngay + " " + lich.gio + " mà Facebook ghi '" + (chu || "(chưa về Reel settings)") + "'");
        }));
      }));
    }
  }

  //: Bam Dang xong Facebook hay moi chao them ("Speak with people directly" -> nut "Call Now"...).
  //: Chua tu choi thi bai CHUA duoc gui (nguoi dung 11/12).
  var TT_TU_CHOI = /^(not now|lúc khác|để sau|không phải bây giờ)$/i;

  /** Nut tu choi cua hop moi chao dang hien, hoac null. */
  function ttNutTuChoi(doc) { return ttNut(doc, TT_TU_CHOI); }

  /** Bam Next/Tiep den khi gap nut Dang, bam Dang, cho hop soan dong.
   *  Bai HEN GIO (cmd.lich): hen xong roi bam "Schedule"; KHONG BAO GIO bam "Post". */
  function ttBamDang(win, doc, cmd) {
    var giay = 0, nghi = 0, daDang = 0, mat = 0, bao = "", tuChoi = 0, tuChoiKe = 0;
    var dangHen = false, daHen = false, thayDang = 0, kieuB = false, daGui = false, dongGoiY = 0;
    function henGio(nutMo, b) {
      dangHen = true; kieuB = b;
      ttHenGio(win, doc, cmd, nutMo, b, function (ok, vi) {
        dangHen = false; nghi = giay + 2;
        if (!ok) { henHong(vi); return; }
        // CHI DE KIEM: Facebook da ghi dung gio -> dung han, khong bam Schedule / Post.
        if (cmd.lichThu) { win.clearInterval(t); report("schedule-thu-ok", vi); return; }
        daHen = true; report("scheduled", vi);
        if (b) { daDang = giay; }
      });
    }
    function henHong(vi) {
      win.clearInterval(t);
      report("schedule-failed", vi + " — không bấm để tránh đăng sai giờ" + String.fromCharCode(10) + ttDump(win, doc));
    }
    var t = win.setInterval(function () {
      try {
        giay += 1;
        var spam = canhBaoSpam(doc);
        if (spam) { win.clearInterval(t); report("spam-limit", spam); return; }
        // Toi da 5 lan: nut "Not now" lac o cho khac cua trang khong duoc giu tool cho mai.
        var moiChao = daDang && tuChoi < 5 ? ttNutTuChoi(doc) : null;
        if (moiChao) {
          mat = 0;                                // hop con do = bai chua gui
          if (giay >= tuChoiKe) {
            tuChoi += 1; tuChoiKe = giay + 3;
            report("tt-tu-choi", "bấm '" + textOf(moiChao) + "' ở hộp mời chào");
            clickIt(win, moiChao);
          }
          return;
        }
        if (daDang && kieuB && !daGui && giay - daDang >= 6) {
          // Kieu B: chot gio xong hoac bai da gui (composer dong), hoac ve lai composer -> phai bam
          // "Schedule" lan nua. Con nguyen do qua mot phut = CHUA hen duoc, khong tinh la xong.
          var con = ttNutXanh(win, doc, true);
          var nutLich = con.filter(function (x) { return TT_LICH_NUT.test(x.chu); })[0];
          if (nutLich && con.length === 1 && !ttKhungHien(doc) && ttThayGio(doc, cmd.lich)) {
            daGui = true; daDang = giay; mat = 0;
            clickIt(win, nutLich.el); report("published", nutLich.chu);
            return;
          }
          if ((con.length || ttKhungHien(doc)) && giay - daDang >= 60) {
            henHong("đã chốt giờ mà bài vẫn chưa được hẹn");
            return;
          }
        }
        if (daDang) {
          mat = ttHop(doc, cmd) || (cmd.lich && ttNut(doc, TT_LICH_NUT, ttLichSel(doc))) ? 0 : mat + 1;
          if (mat >= 3) {
            win.clearInterval(t);
            // Cho them de Facebook gui not bai truoc khi tool dong trinh duyet.
            win.setTimeout(function () {
              report("publish-done", "hộp soạn bài đóng sau " + (giay - daDang) + " giây");
            }, 12000);
            return;
          }
          if (giay - daDang > Math.max(60, cmd.doneTimeout || 600)) {
            win.clearInterval(t); report("publish-timeout", "hộp soạn chưa đóng" + String.fromCharCode(10) + ttDump(win, doc));
          }
          return;
        }
        if (dangHen || giay < nghi) { return; }
        // Goi y hashtag xo ra che nut -> dong truoc (toi da 3 lan, roi de luong cu bao loi kem ttDump).
        var goiY = dongGoiY < 3 ? ttGoiYMo(doc) : null;
        if (goiY) {
          dongGoiY += 1; nghi = giay + 2;
          report("tt-dong-goi-y", "gợi ý '" + textOf(goiY).slice(0, 40) + "' che nút — " + ttDongGoiY(win, doc));
          return;
        }
        var dong = cmd.lich && !daHen ? ttDongLich(doc) : null;
        if (dong) { henGio(dong, false); return; }
        var ds = ttNutXanh(win, doc, !!cmd.lich);
        var lichSan = cmd.lich && !daHen ? ds.filter(function (x) { return TT_LICH_NUT.test(x.chu); })[0] : null;
        if (lichSan) { henGio(lichSan.el, true); return; }
        if (ds.length) {
          var n = ds[0];
          if (/^(next|tiếp|tiếp tục|continue)$/i.test(n.chu)) {
            report("tt-tiep", "bấm '" + n.chu + "'"); clickIt(win, n.el); nghi = giay + 4; return;
          }
          var nutCuoi = /^(post|đăng|share|chia sẻ|publish|share now|post now|đăng ngay|chia sẻ ngay)$/i.test(n.chu);
          if (cmd.lich && nutCuoi) {
            thayDang = thayDang || giay;
            if (giay - thayDang >= 20) {
              henHong(daHen ? "hẹn giờ xong mà nút vẫn là '" + n.chu + "'"
                            : "đã tới nút '" + n.chu + "' mà không thấy dòng 'Scheduling options'"
                              + (cmd.dich === "canhan" ? " (trang cá nhân chỉ hẹn giờ được khi acc đã bật chế độ chuyên nghiệp)" : ""));
              return;
            }
          }
          if (cmd.lich ? daHen && TT_LICH_NUT.test(n.chu) : nutCuoi) {
            ttDanhDau(win, cmd);
            clickIt(win, n.el); daDang = giay; report("published", n.chu); return;
          }
        }
        var moi = ds.map(function (x) { return x.chu; }).join(", ");
        if (moi !== bao || giay % 30 === 0) { bao = moi; report("waiting-publish", moi || "chưa có nút xanh bấm được"); }
        if (giay >= Math.max(60, cmd.publishWait || 300)) {
          win.clearInterval(t);
          report("no-publish-button", "nút xanh: " + (moi || "không có") + String.fromCharCode(10) + ttDump(win, doc));
        }
      } catch (e) { win.clearInterval(t); report(daDang ? "publish-timeout" : "error", String(e)); }
    }, 1000);
  }

  function ttChay(win, doc, cmd) {
    function hong(tt, vi) { report(tt, (vi || "") + String.fromCharCode(10) + ttDump(win, doc)); }
    var dem = 0, ganLai = false;
    ttCho(win, 180, function () {
      var h = ttHop(doc, cmd);
      dem += 1;
      if (!h && !ganLai && dem === 30 && cmd.kind !== "text" && cmd.path && !(cmd.medias && cmd.medias.length)) {
        ganLai = true;
        var hop = openDialog(doc), inp = hop && groupFileInput(hop, cmd.kind);
        if (inp) { report("gan-lai", "15 giây chưa thấy media — gắn file lại"); attachFile(win, inp, cmd.path, function () {}, cmd.mime); }
      }
      if (!h) { return null; }
      var v = h.querySelector("video");
      return (!v || cmd.kind !== "video" || v.readyState >= 2) ? h : null;
    }, function (h) {
      if (!h) { hong("video-slow", "chờ 180 giây hộp soạn chưa hiện video"); return; }
      report("video-ready", "hộp soạn đã có media");
      win.setTimeout(function () {
        ttCongKhai(win, doc, cmd, function (ok1, vi1) {
          if (!ok1) { hong("audience-failed", vi1); return; }
          win.setTimeout(function () {
            ttNhanAi(win, doc, cmd, function (ok2, vi2) {
              if (!ok2) { hong("ai-label-failed", vi2); return; }
              win.setTimeout(function () {
                function xong(ok3, vi3) {
                  TT_HOP = null;
                  if (!ok3) { hong("caption-failed", vi3); return; }
                  report("caption-filled", vi3 || "");
                  if (cmd.publish) { win.setTimeout(function () { ttBamDang(win, doc, cmd); }, 2500); }
                }
                if (!cmd.caption) { xong(true, "(không có mô tả)"); return; }
                TT_HOP = ttHop(doc, cmd);
                try { TT_HOP.querySelector('[contenteditable="true"]').scrollIntoView({ block: "center" }); } catch (eC) {}
                fillCaption(win, doc, cmd.caption, xong, TT_HOP);
              }, 1500);
            });
          }, 1500);
        });
      }, 3000);
    });
  }

  /** Soi: lan luot bam tung muc (regex theo aria-label / chu) trong hop thoai roi do cau truc. */
  function ttSoi(win, doc, cmd) {
    var i = -1;
    (function buoc() {
      report("soi-" + (i < 0 ? "dau" : i + ":" + cmd.soi[i]), win.innerWidth + "x" + win.innerHeight
             + String.fromCharCode(10) + ttDump(win, doc));
      i += 1;
      if (i >= cmd.soi.length) { win.setTimeout(function () { report("soi-xong", ""); }, 3000); return; }
      var re = new RegExp(cmd.soi[i], "i");
      var els = Array.prototype.slice.call(doc.querySelectorAll('[role="dialog"] *,[role="menu"] *'));
      var trung = els.filter(function (e) {
        if (!/^(button|radio|checkbox|switch|menuitem|menuitemradio|menuitemcheckbox|option)$/.test(
              e.getAttribute("role") || "") && e.tagName !== "BUTTON" && e.tagName !== "INPUT") { return false; }
        return re.test(e.getAttribute("aria-label") || "") || re.test(textOf(e));
      });
      var el = trung[trung.length - 1];
      if (el) { try { el.scrollIntoView({ block: "center" }); } catch (e1) {} clickIt(win, el); }
      win.setTimeout(buoc, 5000);
    })();
  }

  function afterGroupAttach(win, doc, cmd) {
    if (cmd.dich && !cmd.soi) { ttChay(win, doc, cmd); return; }
    if (cmd.soi) { waitVideoReady(win, doc, cmd, function () {
      win.setTimeout(function () { ttSoi(win, doc, cmd); }, 3000); }); return; }
    // Thu tu BAT BUOC: gan video -> CHO VIDEO NAP XONG -> moi dien tieu de ->
    // roi bam Dang. Dien tieu de trong luc video con dang nap thi hop soan bai
    // ve lai, chu vua go bi mat.
    //
    // Anh va bai chi co chu thi khong co the <video> de cho -- di thang sang
    // buoc dien chu.
    var cho = (cmd.kind === "video" || !cmd.kind)
      ? waitVideoReady
      : function (w, d, c, xong) { w.setTimeout(function () { xong(true); }, 2500); };
    cho(win, doc, cmd, function () {
      win.setTimeout(function () {
        // Chan doan (khi gop nhieu media): dem preview anh + the video trong hop
        // soan -> biet FB co GIU ca anh lan video khong.
        if (cmd.medias && cmd.medias.length) {
          try {
            var hop2 = openDialog(doc) || doc;
            var nImg = 0;
            var seen = {};
            for (var im of hop2.querySelectorAll('img')) {
              var s = im.currentSrc || im.src || "";
              if (/blob:|scontent|t39\./.test(s) && im.getBoundingClientRect().width > 40 && !seen[s]) { seen[s] = 1; nImg++; }
            }
            var nVid = hop2.querySelectorAll('video').length;
            report("media-in-composer", "anh~" + nImg + " video=" + nVid);
          } catch (eM) { report("media-in-composer", "loi dem: " + eM); }
        }
        var capText = cmd.caption || "";
        var coMedia = (cmd.kind === "image" || cmd.kind === "video" || !cmd.kind
                       || (cmd.medias && cmd.medias.length));

        function sauCaption(ok, chi_tiet) {
          if (!ok) { report("caption-failed", chi_tiet || ""); return; }
          if (cmd.dumpBeforePublish) { dumpVisibleButtons(win, doc); }
          // Bai CHI CHU (khong media) + bat randomBg -> chon mau nen ngau nhien
          // cho noi bat, ROI moi bao caption-filled + dang. Bao caption-filled SAU
          // khi chon nen de che do test (publish=false) van chay buoc chon nen.
          var la_text = (cmd.kind === "text") && !(cmd.medias && cmd.medias.length);
          function xong() {
            report("caption-filled", chi_tiet || "");
            if (!cmd.publish) { return; }
            win.setTimeout(function () { groupPublish(win, doc, cmd); },
                           cmd.publishDelay || 3000);
          }
          if (la_text && cmd.randomBg) { pickRandomBackground(win, doc, xong); }
          else { xong(); }
        }

        // Bai co ANH/VIDEO nhung KHONG co mo ta -> VAN DANG (bai chi media, khong kem chu),
        // KHONG coi la loi (truoc day caption rong -> caption-failed -> ket ca hang doi, nhat la
        // file le khong co .txt di kem). Bai CHI CHU ma rong thi van la loi (khong co gi de dang).
        if (!capText) {
          if (coMedia) {
            report("caption-empty", "bài không có mô tả — đăng ảnh/video không kèm chữ");
            sauCaption(true, "(không có mô tả — đăng không kèm chữ)");
          } else {
            report("caption-failed", "bài chỉ chữ nhưng không có nội dung");
          }
        } else {
          fillCaption(win, doc, capText, sauCaption, openDialog(doc));
        }
      }, cmd.captionDelay || 3000);
    });
  }

  /** Liet ke nut trong khung hop thoai, kem trang thai khoa -- de soi khi hong. */
  /** Cac nut co the la nut Dang: dang HIEN TREN MAN HINH, rong, khong bi khoa.
   *
   * Loc theo man hinh chu khong theo cay DOM hay khung hop thoai. Da do tren
   * nhom that: nut Dang o [398,703,468x36] trong man hinh cao 851, con o soan
   * bai va nut khac deu nam ngoai man hinh (top am hoac lon hon chieu cao).
   * Khong dung toi chu nen doi ngon ngu van chay.
   */
  function dialogButtons(win, doc) {
    var list = [];
    try {
      list = Array.prototype.slice.call(doc.querySelectorAll('[role="button"], button'));
    } catch (e) { return []; }
    var cao = win.innerHeight || 900;
    var ra = [];
    for (var i = 0; i < list.length; i++) {
      var el = list[i];
      if (!el.offsetParent) { continue; }
      var box = null;
      try { box = el.getBoundingClientRect(); } catch (e) { continue; }
      if (box.width < 300 || box.height < 24 || box.height > 70) { continue; }
      if (box.top < 0 || box.top > cao) { continue; }      // ngoai man hinh
      ra.push({
        el: el, top: box.top,
        khoa: el.getAttribute("aria-disabled") === "true",
        mau: isPrimary(win, el),
        chu: textOf(el),
      });
    }
    return ra;
  }

  /** Trang thai video trong hop soan bai -- de biet Facebook nap xong chua.
   *
   * Doc thang tu the <video>: readyState 4 la du du lieu de phat, duration co so
   * la da doc duoc thong tin video. Toan so, khong dinh chu nghia nao nen doi
   * ngon ngu van chay. Da do tren nhom that: sau khi gan file thi ready=4,
   * duration=18.
   */
  function videoState(doc) {
    var ra = { so: 0, ready: -1, duration: 0, percent: -1 };
    try {
      var vs = doc.querySelectorAll("video");
      ra.so = vs.length;
      for (var i = 0; i < vs.length; i++) {
        if (vs[i].readyState > ra.ready) { ra.ready = vs[i].readyState; }
        var d = vs[i].duration;
        if (!isNaN(d) && d > ra.duration) { ra.duration = Math.round(d); }
      }
    } catch (e) {}
    ra.percent = uploadPercent(doc);
    return ra;
  }

  /** Do het cac nut dang hien -- chi dung khi can soi giao dien. */
  function dumpVisibleButtons(win, doc) {
    var list = [];
    try {
      list = Array.prototype.slice.call(doc.querySelectorAll('[role="button"], button'));
    } catch (e) {}
    var ra = [];
    for (var i = 0; i < list.length; i++) {
      var el = list[i];
      if (!el.offsetParent) { continue; }
      var box = null;
      try { box = el.getBoundingClientRect(); } catch (e) { continue; }
      if (box.width < 100) { continue; }
      ra.push({
        text: textOf(el),
        aria: (el.getAttribute("aria-label") || "").slice(0, 40),
        khoa: el.getAttribute("aria-disabled") === "true",
        mau: isPrimary(win, el),
        box: [Math.round(box.left), Math.round(box.top),
              Math.round(box.width), Math.round(box.height)],
      });
    }
    var hop = openDialog(doc);
    var khung = null;
    if (hop) {
      try {
        var r = hop.getBoundingClientRect();
        khung = [Math.round(r.left), Math.round(r.top),
                 Math.round(r.width), Math.round(r.height)];
      } catch (e) {}
    }
    // Liet ke ca cac o soan chu kem vi tri -- de biet o nao la o cua bai viet.
    var soan = [];
    try {
      var eds = doc.querySelectorAll('[contenteditable="true"], textarea');
      for (var j = 0; j < eds.length; j++) {
        var e2 = eds[j];
        if (!e2.offsetParent) { continue; }
        var b2 = e2.getBoundingClientRect();
        soan.push({
          tag: e2.tagName.toLowerCase(),
          role: e2.getAttribute("role") || "",
          aria: (e2.getAttribute("aria-label") || "").slice(0, 60),
          chu: (e2.innerText || e2.value || "").slice(0, 40),
          box: [Math.round(b2.left), Math.round(b2.top),
                Math.round(b2.width), Math.round(b2.height)],
        });
      }
    } catch (e) {}
    try {
      sendAsyncMessage("qlfp:dump", {
        url: doc.location.href, buttons: ra, dialog: khung, editables: soan,
        video: videoState(doc), viewport: [win.innerWidth, win.innerHeight],
      });
    } catch (e) {}
  }

  /** Cho Facebook nap xong video trong hop soan bai.
   *
   * Do thang tu the <video>: readyState >= 3 la da du du lieu de phat, va
   * duration > 0 la da doc duoc thong tin video. Da do tren nhom that: sau khi
   * gan file mot lat thi ready=4, duration=18. Toan so, khong dinh chu nghia nao.
   */
  function waitVideoReady(win, doc, cmd, xong) {
    var giay = 0;
    var toi_da = Math.max(20, cmd.videoWait || 180);
    var timer = win.setInterval(function () {
      giay += 1;
      var v = videoState(doc);
      if (v.so > 0 && v.ready >= 3 && v.duration > 0) {
        win.clearInterval(timer);
        report("video-ready", "ready=" + v.ready + " dài " + v.duration + "s sau "
                              + giay + " giây");
        xong(true);
        return;
      }
      if (giay % 10 === 0) {
        report("video-loading", "ready=" + v.ready + " duration=" + v.duration
                                + " (" + giay + "s)");
      }
      if (giay >= toi_da) {
        win.clearInterval(timer);
        report("video-slow", "chờ " + giay + " giây video vẫn chưa nạp xong");
        xong(false);
      }
    }, 1000);
  }

  function groupPublish(win, doc, cmd) {
    var giay = 0;
    var toi_da = Math.max(30, cmd.publishWait || 240);
    var bao = "";
    var timer = win.setInterval(function () {
      giay += 1;
      if (!openDialog(doc)) {
        win.clearInterval(timer);
        report("no-publish-button", "hộp soạn bài đã đóng trước khi kịp bấm Đăng");
        return;
      }
      var spam = canhBaoSpam(doc);
      if (spam) {
        win.clearInterval(timer);
        report("spam-limit", spam);
        return;
      }
      var nut = dialogButtons(win, doc);
      var dung = nut.filter(function (x) { return !x.khoa; });
      var mau = dung.filter(function (x) { return x.mau; });
      var chon = (mau.length ? mau : dung);
      if (chon.length) {
        chon.sort(function (a, b) { return b.top - a.top; });   // thap nhat truoc
        win.clearInterval(timer);
        if (!clickIt(win, chon[0].el)) { return; }
        report("published", chon[0].chu + (chon[0].mau ? " (nền màu)" : ""));
        waitGroupDone(win, doc, cmd);
        return;
      }
      // Chua bam duoc: bao mot lan cho biet dang cho cai gi.
      var moi = nut.map(function (x) {
        return x.chu + (x.khoa ? "[khoá]" : "");
      }).join(", ").slice(0, 90);
      if (moi !== bao) {
        bao = moi;
        report("waiting-publish", moi || "chưa có nút nào trong hộp");
      }
      if (giay >= toi_da) {
        win.clearInterval(timer);
        try { dumpPage(doc, true); } catch (eD) {}
        report("no-publish-button",
               "chờ " + giay + " giây, nút vẫn khoá: " + (moi || "không thấy nút"));
      }
    }, 1000);
  }

  // Facebook chan dang vi SPAM: hop soan bai hien dong chu do, nut Dang van bam duoc
  // nhung bai KHONG len. Bat ca tieng Viet lan tieng Anh; phai co CA "spam" lan cum
  // "gioi han tan suat" de khong nham voi chu spam o cho khac trong trang nhom.
  var SPAM_CHU = new RegExp(
    "(t\u1ea7n su\u1ea5t b\u1ea1n \u0111\u0103ng|gi\u1edbi h\u1ea1n t\u1ea7n su\u1ea5t"
    + "|limit how often|limit how frequently|limit the rate)", "i");

  /** Dong canh bao SPAM dang hien (hoac "" neu khong co). */
  function canhBaoSpam(doc) {
    var chu = "";
    try {
      var goc = openDialog(doc) || doc.body;
      chu = (goc && goc.innerText) || "";
    } catch (e) { return ""; }
    if (!/spam/i.test(chu) || !SPAM_CHU.test(chu)) { return ""; }
    var dong = chu.split("\n");
    for (var i = 0; i < dong.length; i++) {
      if (/spam/i.test(dong[i]) || SPAM_CHU.test(dong[i])) {
        return dong[i].trim().slice(0, 200);
      }
    }
    return chu.trim().slice(0, 200);
  }

  function waitGroupDone(win, doc, cmd) {
    var giay = 0;
    var timer = win.setInterval(function () {
      giay += 1;
      if (!openDialog(doc)) {
        win.clearInterval(timer);
        report("publish-done", "hộp soạn bài đã đóng sau " + giay + " giây");
        return;
      }
      var spam2 = canhBaoSpam(doc);
      if (spam2) {
        win.clearInterval(timer);
        report("spam-limit", spam2);
        return;
      }
      if (giay >= Math.max(30, cmd.doneTimeout || 300)) {
        win.clearInterval(timer);
        try { dumpPage(doc, true); } catch (eD) {}
        report("publish-timeout", "chờ " + giay + " giây mà hộp soạn bài chưa đóng");
      }
    }, 1000);
  }

  /* -------------------------------------------------------------- khoi dong */

  /** Lay document cua cua so (co the chua san sang). */
  function doc0(win) {
    try { return win.document; } catch (e) { return null; }
  }

  /** Trang dang mo CO PHAI trang dang nhap khong -> tra ly do, "" la khong.
   *
   * Khong chi do mot chuoi URL: Facebook da vang acc ra nhieu dia chi khac nhau --
   * /login, /login.php, va "/index.php?next=..." (anh nguoi dung 02/10). Chac an nhat
   * la do CHINH CAI FORM dang nhap (o email + o mat khau) dang hien tren trang.
   */
  // Business Suite KHONG dua ve /login khi het phien: no giu nguyen URL composer va hien
  // trang chao "Đăng nhập vào công cụ kinh doanh của Meta / Tiếp tục bằng Facebook"
  // (da do that 02/10). Khong co o email/mat khau nen phai do theo CHU.
  var BS_DANG_NHAP = new RegExp(
    "\u0111\u0103ng nh\u1eadp v\u00e0o c\u00f4ng c\u1ee5 kinh doanh"
    + "|ti\u1ebfp t\u1ee5c b\u1eb1ng facebook"
    + "|log in to .{0,24}business tools|continue with facebook", "i");

  function laTrangDangNhap(win, doc, href) {
    href = href || "";
    if (href.indexOf("facebook.com") === -1) { return ""; }
    if (href.indexOf("facebook.com/login") !== -1) { return href; }
    if (!doc) { return ""; }
    try {
      var email = doc.querySelector('input[name="email"], input#email');
      var pass = doc.querySelector('input[name="pass"], input#pass');
      if (email && pass && email.offsetParent && pass.offsetParent) {
        return href + " (có form đăng nhập)";
      }
    } catch (e) {}
    try {
      var chu = (doc.body && doc.body.innerText) || "";
      if (BS_DANG_NHAP.test(chu)) {
        return href + " (trang mời đăng nhập của Business Suite)";
      }
    } catch (e) {}
    return "";
  }

  function onPage(win) {
    var href = "";
    try { href = win.location.href || ""; } catch (e) { return; }
    // Acc bi Facebook giu lai: trang nao cung co the bi nem ve checkpoint hoac
    // trang dang nhap. Bao ngay de tool biet day la chuyen cua ACC chu khong
    // phai tool hong -- va khoi ngoi cho het gio vo ich.
    if (href.indexOf("facebook.com") !== -1 && href.indexOf("/checkpoint") !== -1) {
      // AN HAN 12s: agent fbskip tu bam "Bo qua" neu la checkpoint MEM -> trang chuyen tiep
      // (onPage chay lai o trang moi). Van ke checkpoint sau 12s -> checkpoint CUNG, bao.
      win.setTimeout(function () {
        try {
          if ((win.location.href || "").indexOf("/checkpoint") !== -1 && getCommand()) {
            report("checkpoint", (win.location.href || "").slice(0, 160));
          }
        } catch (e) {}
      }, 12000);
      return;
    }
    var dn = laTrangDangNhap(win, doc0(win), href);
    if (dn) {
      if (getCommand()) { report("logged-out", dn.slice(0, 160)); }
      return;
    }
    var cmd = getCommand();
    if (!cmd || !cmd.action) { return; }

    // Chay tren Business Suite (fanpage) va trang nhom. Rieng cac lenh CHI DOC
    // (soi ngon ngu) duoc chay tren MOI trang facebook/mbasic -- ngon ngu phai
    // doc o trang chu / trang cai dat, khong phai o Business Suite.
    // PHAI la trang facebook that: process-script con chay o trang nen cua
    // extension (moz-extension://...) -- cai do bao ve truoc va lam nhieu.
    var lenh_moi_noi = ((cmd.action === "langscan" || cmd.action === "readmain"
                          || cmd.action === "setlang")
                        && href.indexOf("facebook.com") !== -1);
    // Dang THANG len trang ca nhan / trang fanpage (cmd.dich): chay tren www.facebook.com.
    var truc_tiep = (cmd.action === "group" && cmd.dich
                     && /^https:\/\/(www|web)\.facebook\.com\//.test(href)
                     && href.indexOf("facebook.com/groups/") === -1);
    // Comment link duoi bai fanpage (dung ten Page): chay tren trang fanpage o www.facebook.com.
    var binh_luan = (cmd.action === "comment"
                     && /^https:\/\/(www|web)\.facebook\.com\//.test(href));
    // Kiem nhan AI: dong thoi gian page / trang ca nhan va trang /post/edit (kieu A) o www.facebook.com.
    var kiem_nhan = (cmd.action === "nhanai"
                     && /^https:\/\/(www|web)\.facebook\.com\//.test(href));
    if (!lenh_moi_noi && !truc_tiep && !binh_luan && !kiem_nhan
        && href.indexOf("business.facebook.com") === -1
        && href.indexOf("facebook.com/groups/") === -1) { return; }

    // Trang nay dung ra rat lau sau khi "load"; cho mot nhip cho no ve xong.
    win.setTimeout(function () {
      try { runCommand(win, cmd); }
      catch (e) { report("error", String(e)); }
    }, cmd.delay || 8000);
  }

  var observer = {
    observe: function (subject, topic) {
      if (topic !== "content-document-global-created") { return; }
      var win = subject;
      try {
        if (win.top !== win) { return; }      // chi khung ngoai cung
        win.addEventListener("load", function onload() {
          win.removeEventListener("load", onload);
          onPage(win);
        }, { once: true });
      } catch (e) {}
    },
  };

  Services.obs.addObserver(observer, "content-document-global-created");
}
