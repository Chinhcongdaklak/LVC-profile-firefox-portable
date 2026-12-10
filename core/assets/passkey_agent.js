/* Bo giu PASSKEY theo profile (process script, chay trong MOI tien trinh noi dung).
 *
 * Thay navigator.credentials.create / get cua trang bang mot "khoa bao mat mem": khoa bi mat
 * nam trong file lvc-passkeys.json cua CHINH profile do (di theo profile sang may khac), khong
 * dung Windows Hello (kho cua Windows gan voi may, dung chung moi profile, khong chuyen duoc).
 *
 * KHONG goi mang: chi sinh khoa + ky tai cho, doc/ghi file qua tien trinh chinh (qlfppk:*).
 * Phan dau file la ham THUAN (chay duoc bang node de kiem); phan sau chi chay trong Firefox.
 */
"use strict";

var PK_BANG = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_";
var PK_CO_TAO = 0x5D;   // UP | UV | BE | BS | AT
var PK_CO_KY = 0x1D;    // UP | UV | BE | BS

function pkB64(u8) {
  var o = "", i, n;
  for (i = 0; i < u8.length; i += 3) {
    n = (u8[i] << 16) | ((u8[i + 1] || 0) << 8) | (u8[i + 2] || 0);
    o += PK_BANG[(n >> 18) & 63] + PK_BANG[(n >> 12) & 63];
    if (i + 1 < u8.length) { o += PK_BANG[(n >> 6) & 63]; }
    if (i + 2 < u8.length) { o += PK_BANG[n & 63]; }
  }
  return o;
}

function pkTuB64(s) {
  s = String(s || "").replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  var o = [], i, k, n, c, d;
  for (i = 0; i < s.length; i += 4) {
    c = [0, 0, 0, 0]; d = 0;
    for (k = 0; k < 4; k++) {
      if (i + k < s.length) { c[k] = PK_BANG.indexOf(s[i + k]); if (c[k] < 0) { c[k] = 0; } d++; }
    }
    n = (c[0] << 18) | (c[1] << 12) | (c[2] << 6) | c[3];
    o.push((n >> 16) & 255);
    if (d > 2) { o.push((n >> 8) & 255); }
    if (d > 3) { o.push(n & 255); }
  }
  return new Uint8Array(o);
}

function pkUtf8(str) {
  var o = [], i, c;
  str = String(str);
  for (i = 0; i < str.length; i++) {
    c = str.codePointAt(i);
    if (c > 0xFFFF) { i++; }
    if (c < 0x80) { o.push(c); }
    else if (c < 0x800) { o.push(0xC0 | (c >> 6), 0x80 | (c & 63)); }
    else if (c < 0x10000) { o.push(0xE0 | (c >> 12), 0x80 | ((c >> 6) & 63), 0x80 | (c & 63)); }
    else { o.push(0xF0 | (c >> 18), 0x80 | ((c >> 12) & 63), 0x80 | ((c >> 6) & 63), 0x80 | (c & 63)); }
  }
  return new Uint8Array(o);
}

function pkNoi() {
  var n = 0, i, o, p = 0;
  for (i = 0; i < arguments.length; i++) { n += arguments[i].length; }
  o = new Uint8Array(n);
  for (i = 0; i < arguments.length; i++) { o.set(arguments[i], p); p += arguments[i].length; }
  return o;
}

/** Dau CBOR: major (0..7) + do dai / gia tri n. */
function pkCborDau(major, n) {
  var m = major << 5;
  if (n < 24) { return new Uint8Array([m | n]); }
  if (n < 256) { return new Uint8Array([m | 24, n]); }
  return new Uint8Array([m | 25, (n >> 8) & 255, n & 255]);
}
function pkCborBytes(u8) { return pkNoi(pkCborDau(2, u8.length), u8); }
function pkCborChu(s) { var b = pkUtf8(s); return pkNoi(pkCborDau(3, b.length), b); }

/** Khoa cong khai dang COSE (EC2, P-256, ES256) tu x, y (moi cai 32 byte). */
function pkCose(x, y) {
  return pkNoi(new Uint8Array([0xA5, 0x01, 0x02, 0x03, 0x26, 0x20, 0x01, 0x21, 0x58, 0x20]), x,
               new Uint8Array([0x22, 0x58, 0x20]), y);
}

/** authenticatorData. credId/x/y chi co khi TAO (co AT). signCount luon 0 (passkey dong bo duoc). */
function pkAuthData(rpHash, co, credId, x, y) {
  var dau = pkNoi(rpHash, new Uint8Array([co, 0, 0, 0, 0]));
  if (!credId) { return dau; }
  return pkNoi(dau, new Uint8Array(16), new Uint8Array([(credId.length >> 8) & 255, credId.length & 255]),
               credId, pkCose(x, y));
}

/** attestationObject kieu "none". */
function pkAttObj(authData) {
  return pkNoi(new Uint8Array([0xA3]), pkCborChu("fmt"), pkCborChu("none"),
               pkCborChu("attStmt"), new Uint8Array([0xA0]), pkCborChu("authData"), pkCborBytes(authData));
}

function pkSoDer(v) {
  var i = 0;
  while (i < v.length - 1 && v[i] === 0) { i++; }
  v = v.subarray(i);
  if (v[0] & 0x80) { v = pkNoi(new Uint8Array([0]), v); }
  return pkNoi(new Uint8Array([0x02, v.length]), v);
}
/** Chu ky WebCrypto (r||s, 64 byte) -> DER ma WebAuthn doi. */
function pkRawSangDer(sig) {
  var r = pkSoDer(sig.subarray(0, 32)), s = pkSoDer(sig.subarray(32, 64));
  return pkNoi(new Uint8Array([0x30, r.length + s.length]), r, s);
}
function pkDerSangRaw(der) {
  var o = new Uint8Array(64), p = 2, k, n, v;
  for (k = 0; k < 2; k++) {
    n = der[p + 1]; v = der.subarray(p + 2, p + 2 + n); p += 2 + n;
    while (v.length > 32 && v[0] === 0) { v = v.subarray(1); }
    o.set(v, k * 32 + (32 - v.length));
  }
  return o;
}

/** rpId hop le voi ten mien cua trang: trung, hoac la duoi dang ky duoc cua no. */
function pkRpHopLe(host, rpId) {
  host = String(host || "").toLowerCase(); rpId = String(rpId || "").toLowerCase();
  if (!rpId || rpId.indexOf(".") < 0 && rpId !== "localhost") { return false; }
  return host === rpId || host.slice(-(rpId.length + 1)) === "." + rpId;
}

/** Chon passkey trong kho cho rpId; cho phep = danh sach id (b64url) trang yeu cau, rong = bat ky. */
function pkChon(ds, rpId, choPhep) {
  var ung = (ds || []).filter(function (m) {
    return m && m.rp === rpId && m.khoa && (!choPhep || !choPhep.length || choPhep.indexOf(m.id) >= 0);
  });
  ung.sort(function (a, b) { return (b.dung_cuoi || b.tao || 0) - (a.dung_cuoi || a.tao || 0); });
  return ung.length ? ung[0] : null;
}

function pkClientData(kieu, thachB64, origin, cheo) {
  return JSON.stringify({ type: kieu, challenge: thachB64, origin: origin, crossOrigin: !!cheo });
}

if (typeof module !== "undefined" && module.exports) {
  module.exports = { b64: pkB64, tuB64: pkTuB64, utf8: pkUtf8, noi: pkNoi, cose: pkCose,
                     authData: pkAuthData, attObj: pkAttObj, rawSangDer: pkRawSangDer,
                     derSangRaw: pkDerSangRaw, rpHopLe: pkRpHopLe, chon: pkChon,
                     clientData: pkClientData, CO_TAO: PK_CO_TAO, CO_KY: PK_CO_KY };
}

/* ------------------------------------------------------------------ phan chi chay trong Firefox */
(function () {
  if (typeof Services === "undefined" || typeof Cu === "undefined") { return; }

  var SUB = null;
  try { Cu.importGlobalProperties(["crypto"]); SUB = crypto.subtle; } catch (e) { SUB = null; }
  var EC = { name: "ECDSA", namedCurve: "P-256" };
  var KY = { name: "ECDSA", hash: "SHA-256" };

  var NOI_CHROME = {};
  function sub(win) { return SUB || win.crypto.subtle; }

  /** ArrayBuffer / view (cua trang hoac cua chrome) -> Uint8Array cua chrome. */
  function by(win, x, cuaChrome) {
    if (!x) { return new Uint8Array(0); }
    if (cuaChrome) { return new Uint8Array(x.buffer ? x.buffer.slice(x.byteOffset, x.byteOffset + x.byteLength) : x); }
    // Firefox CAM doc tung phan tu TypedArray cua trang qua Xray -> sao nguyen khoi sang phia chrome.
    try { x = Cu.unwaiveXrays(x); } catch (e) {}
    var c = Cu.cloneInto(x, NOI_CHROME);
    return new Uint8Array(c.buffer ? c.buffer.slice(c.byteOffset, c.byteOffset + c.byteLength) : c);
  }
  function kq(win, x) { return by(win, x, !!SUB); }

  function bufVao(win, u8) {
    return Cu.cloneInto(u8.buffer.slice(u8.byteOffset, u8.byteOffset + u8.byteLength), win);
  }
  function ngauNhien(win, n) {
    if (SUB) { return crypto.getRandomValues(new Uint8Array(n)); }
    return by(win, win.crypto.getRandomValues(new win.Uint8Array(n)));
  }
  function bam(win, u8) { return sub(win).digest("SHA-256", u8).then(function (b) { return kq(win, b); }); }

  function docKho() {
    try {
      var t = Services.cpmm.sendSyncMessage("qlfppk:doc")[0];
      var d = JSON.parse(t || "{}");
      return (d && Array.isArray(d.ds)) ? d.ds : [];
    } catch (e) { return []; }
  }
  function themKho(muc) {
    try { return Services.cpmm.sendSyncMessage("qlfppk:them", { muc: muc })[0] === "ok"; } catch (e) { return false; }
  }
  function bao(d) { try { Services.cpmm.sendAsyncMessage("qlfppk:report", d); } catch (e) {} }

  function loiDom(win, ten, chu) {
    try { return new win.DOMException(chu || ten, ten); } catch (e) { return null; }
  }

  /** Doi tuong cua TRANG mang prototype cua lop that (instanceof dung) + thuoc tinh rieng. */
  function doiTuong(win, tenLop, thuoc, ham) {
    var o = Cu.waiveXrays(Cu.createObjectIn(win)), k;
    try {
      var lop = Cu.waiveXrays(win)[tenLop];
      if (lop && lop.prototype) { Object.setPrototypeOf(o, lop.prototype); }
    } catch (e) {}
    for (k in thuoc) {
      Object.defineProperty(o, k, { value: thuoc[k], enumerable: true, configurable: true, writable: false });
    }
    for (k in (ham || {})) {
      Object.defineProperty(o, k, { value: Cu.exportFunction(ham[k], win), enumerable: false,
                                    configurable: true, writable: true });
    }
    return o;
  }

  function chungChi(win, idB64, credId, resp, json, mo) {
    return doiTuong(win, "PublicKeyCredential", {
      id: idB64, rawId: bufVao(win, credId), type: "public-key",
      authenticatorAttachment: "platform", response: resp,
    }, {
      getClientExtensionResults: function () { return Cu.cloneInto(mo || {}, win); },
      toJSON: function () {
        return Cu.cloneInto({ id: idB64, rawId: idB64, type: "public-key", authenticatorAttachment: "platform",
                              response: json, clientExtensionResults: mo || {} }, win);
      },
    });
  }

  async function taoMoi(win, pk, origin, rpId) {
    var S = sub(win);
    var cap = await S.generateKey(EC, true, ["sign", "verify"]);
    var raw = kq(win, await S.exportKey("raw", cap.publicKey));
    var pkcs8 = kq(win, await S.exportKey("pkcs8", cap.privateKey));
    var spki = kq(win, await S.exportKey("spki", cap.publicKey));
    if (raw.length !== 65 || raw[0] !== 4) { throw new Error("khoa cong khai la"); }
    var credId = ngauNhien(win, 32), idB64 = pkB64(credId);
    var thach = pkB64(by(win, pk.challenge));
    var cd = pkUtf8(pkClientData("webauthn.create", thach, origin, false));
    var ad = pkAuthData(await bam(win, pkUtf8(rpId)), PK_CO_TAO, credId, raw.subarray(1, 33), raw.subarray(33, 65));
    var att = pkAttObj(ad);
    var user = pk.user || {};
    var uid = by(win, user.id);
    var muc = { id: idB64, rp: rpId, rp_ten: String((pk.rp && pk.rp.name) || rpId).slice(0, 120),
                user_id: pkB64(uid), user_ten: String(user.name || "").slice(0, 200),
                user_hien: String(user.displayName || "").slice(0, 200),
                khoa: pkB64(pkcs8), cong: pkB64(spki), tao: Date.now(), dung_cuoi: 0 };
    if (!themKho(muc)) { throw new Error("khong ghi duoc kho passkey"); }
    var mo = {};
    try { if (pk.extensions && pk.extensions.credProps) { mo.credProps = { rk: true }; } } catch (e) {}
    var resp = doiTuong(win, "AuthenticatorAttestationResponse", {
      clientDataJSON: bufVao(win, cd), attestationObject: bufVao(win, att),
    }, {
      getTransports: function () { return Cu.cloneInto(["internal"], win); },
      getAuthenticatorData: function () { return bufVao(win, ad); },
      getPublicKey: function () { return bufVao(win, spki); },
      getPublicKeyAlgorithm: function () { return -7; },
    });
    bao({ state: "pk-tao", detail: rpId + " · " + muc.user_ten });
    return chungChi(win, idB64, credId, resp, {
      clientDataJSON: pkB64(cd), attestationObject: pkB64(att), authenticatorData: pkB64(ad),
      transports: ["internal"], publicKey: pkB64(spki), publicKeyAlgorithm: -7,
    }, mo);
  }

  async function kyDangNhap(win, pk, origin, rpId, muc) {
    var S = sub(win);
    var khoa = await S.importKey("pkcs8", pkTuB64(muc.khoa), EC, false, ["sign"]);
    var thach = pkB64(by(win, pk.challenge));
    var cd = pkUtf8(pkClientData("webauthn.get", thach, origin, false));
    var ad = pkAuthData(await bam(win, pkUtf8(rpId)), PK_CO_KY, null);
    var sig = pkRawSangDer(kq(win, await S.sign(KY, khoa, pkNoi(ad, await bam(win, cd)))));
    var credId = pkTuB64(muc.id), uid = pkTuB64(muc.user_id);
    var resp = doiTuong(win, "AuthenticatorAssertionResponse", {
      clientDataJSON: bufVao(win, cd), authenticatorData: bufVao(win, ad),
      signature: bufVao(win, sig), userHandle: bufVao(win, uid),
    });
    try { Services.cpmm.sendAsyncMessage("qlfppk:dung", { id: muc.id, luc: Date.now() }); } catch (e) {}
    bao({ state: "pk-dung", detail: rpId + " · " + (muc.user_ten || "") });
    return chungChi(win, muc.id, credId, resp, {
      clientDataJSON: pkB64(cd), authenticatorData: pkB64(ad), signature: pkB64(sig), userHandle: muc.user_id,
    }, {});
  }

  function hua(win, viec) {
    return new win.Promise(function (ok, hong) {
      viec().then(function (v) { ok(v); }, function (e) {
        bao({ state: "pk-loi", detail: String(e).slice(0, 200) });
        hong(loiDom(win, "NotAllowedError", "The operation is not allowed."));
      });
    });
  }

  function dsId(win, ds) {
    var o = [], i;
    try { for (i = 0; ds && i < ds.length; i++) { o.push(pkB64(by(win, ds[i].id))); } } catch (e) {}
    return o;
  }

  function gan(win) {
    var w = Cu.waiveXrays(win);
    var C = w.CredentialsContainer;
    if (!C || !C.prototype || !w.PublicKeyCredential) { return; }
    var proto = C.prototype, gocTao = proto.create, gocLay = proto.get;
    function goc(ham, opts) { return ham.call(w.navigator.credentials, opts); }
    function rp(pk) {
      var host = win.location.hostname, id = (pk.rp && pk.rp.id) || pk.rpId || host;
      return pkRpHopLe(host, id) ? String(id).toLowerCase() : "";
    }

    var tao = Cu.exportFunction(function create(opts) {
      var o, pk, rpId, algs, i, coEs = false;
      try {
        o = opts ? Cu.waiveXrays(opts) : null; pk = o && o.publicKey;
        if (!pk || win.top !== win) { return goc(gocTao, opts); }
        if (pk.authenticatorSelection && pk.authenticatorSelection.authenticatorAttachment === "cross-platform") {
          return goc(gocTao, opts);
        }
        algs = pk.pubKeyCredParams || [];
        for (i = 0; i < algs.length; i++) { if (algs[i] && algs[i].alg === -7) { coEs = true; } }
        if (algs.length && !coEs) { return goc(gocTao, opts); }
        rpId = rp(pk);
        if (!rpId) { return win.Promise.reject(loiDom(win, "SecurityError", "The operation is insecure.")); }
        var loai = dsId(win, pk.excludeCredentials);
        if (loai.length && pkChon(docKho(), rpId, loai)) {
          return win.Promise.reject(loiDom(win, "InvalidStateError", "An attempt was made to use an object that is not, or is no longer, usable"));
        }
      } catch (e) { return goc(gocTao, opts); }
      return hua(win, function () { return taoMoi(win, pk, win.location.origin, rpId); });
    }, win);

    var lay = Cu.exportFunction(function get(opts) {
      var o, pk, rpId, muc;
      try {
        o = opts ? Cu.waiveXrays(opts) : null; pk = o && o.publicKey;
        if (!pk || win.top !== win || o.mediation === "conditional") { return goc(gocLay, opts); }
        rpId = rp(pk);
        muc = rpId ? pkChon(docKho(), rpId, dsId(win, pk.allowCredentials)) : null;
        if (!muc) { return goc(gocLay, opts); }      // khong co passkey cua tool -> de Firefox lo nhu cu
      } catch (e) { return goc(gocLay, opts); }
      return hua(win, function () { return kyDangNhap(win, pk, win.location.origin, rpId, muc); });
    }, win);

    Object.defineProperty(proto, "create", { value: tao, writable: true, enumerable: true, configurable: true });
    Object.defineProperty(proto, "get", { value: lay, writable: true, enumerable: true, configurable: true });
    try {
      Object.defineProperty(w.PublicKeyCredential, "isUserVerifyingPlatformAuthenticatorAvailable", {
        value: Cu.exportFunction(function isUserVerifyingPlatformAuthenticatorAvailable() { return win.Promise.resolve(true); }, win),
        writable: true, enumerable: true, configurable: true });
    } catch (e) {}
  }

  /* ---------------------------------------------------------------- tu thu (chi khi co lenh qlfp-pk.json) */
  function lenh() {
    try { var t = Services.cpmm.sendSyncMessage("qlfppk:cmd")[0]; return t ? JSON.parse(t) : null; } catch (e) { return null; }
  }
  function ipTrang(win) {
    try { var m = /ip=(\S+)/.exec(win.document.body.textContent || ""); return m ? m[1] : ""; } catch (e) { return ""; }
  }

  /** KHONG tao moi: dang nhap bang passkey DA CO trong kho (mang tu profile / may khac sang) va kiem chu ky
   *  bang khoa cong khai luu kem -> chung minh passkey chuyen sang noi khac van dung duoc. */
  async function kyLai(win, nav, ra) {
    var kho = docKho().filter(function (m) { return m.rp === win.location.hostname; });
    ra.state = "pk-tuthu"; ra.san_co = kho.length;
    if (!kho.length) { ra.loi = "kho khong co passkey nao cua trang nay"; return ra; }
    var kyq = Cu.waiveXrays(await nav.get(Cu.cloneInto({ publicKey: { challenge: ngauNhien(win, 32) } }, win)));
    var muc = kho.filter(function (m) { return m.id === kyq.id; })[0];
    if (!muc) { ra.loi = "passkey ky khong nam trong kho"; return ra; }
    var S = sub(win), khoa = await S.importKey("spki", pkTuB64(muc.cong), EC, false, ["verify"]);
    var ad = by(win, kyq.response.authenticatorData), cd = by(win, kyq.response.clientDataJSON);
    ra.chu_ky = !!(await S.verify(KY, khoa, pkDerSangRaw(by(win, kyq.response.signature)), pkNoi(ad, await bam(win, cd))));
    ra.user = pkB64(by(win, kyq.response.userHandle)) === muc.user_id;
    ra.ok = ra.chu_ky && ra.user;
    return ra;
  }

  async function tuThu(win, chiKy) {
    var w = Cu.waiveXrays(win), nav = w.navigator.credentials, buoc = "tao";
    var ra = { state: "pk-tuthu", ok: false, href: String(win.location.href).slice(0, 120), ip: ipTrang(win),
               crypto: SUB ? "chrome" : "trang", ham: String(nav.create).replace(/\s+/g, " ").slice(0, 60) };
    try {
      if (chiKy) { return bao(await kyLai(win, nav, ra)); }
      var truoc = docKho().length;
      var cred = await nav.create(Cu.cloneInto({ publicKey: {
        rp: { name: "LVC tu thu" }, user: { id: new Uint8Array([9, 8, 7, 6]), name: "tuthu@lvc", displayName: "Tu thu" },
        challenge: ngauNhien(win, 32), pubKeyCredParams: [{ type: "public-key", alg: -7 }],
        authenticatorSelection: { residentKey: "required", userVerification: "required" } } }, win));
      cred = Cu.waiveXrays(cred);      // ket qua ve qua Xray: ham rieng cua doi tuong bi an
      ra.id = String(cred.id).slice(0, 12); ra.la_lop = !!(cred instanceof w.PublicKeyCredential);
      ra.luu = docKho().length - truoc;
      var spki = by(win, cred.response.getPublicKey());
      buoc = "dang-nhap";
      var thach = ngauNhien(win, 32);
      var kyq = await nav.get(Cu.cloneInto({ publicKey: { challenge: thach, userVerification: "required" } }, win));
      kyq = Cu.waiveXrays(kyq);
      buoc = "kiem-chu-ky";
      var ad = by(win, kyq.response.authenticatorData), cd = by(win, kyq.response.clientDataJSON);
      var S = sub(win), khoa = await S.importKey("spki", spki, EC, false, ["verify"]);
      ra.chu_ky = !!(await S.verify(KY, khoa, pkDerSangRaw(by(win, kyq.response.signature)), pkNoi(ad, await bam(win, cd))));
      ra.cung_id = kyq.id === cred.id; ra.co = ad[32];
      ra.user = pkB64(by(win, kyq.response.userHandle)) === pkB64(new Uint8Array([9, 8, 7, 6]));
      ra.ok = ra.chu_ky && ra.cung_id && ra.user && ra.luu === 1 && ra.la_lop;
    } catch (e) { ra.loi = buoc + ": " + String(e).slice(0, 160); }
    bao(ra);
  }

  /** Thu voi may chu THAT theo KICH BAN tu lenh: buoc = [{dien: "css", chu: "..."} | {bam: "regex"} | {cho: "regex"}].
   *  May chu tu kiem attestation + chu ky -> biet dinh dang cua minh co duoc ben ngoai chap nhan khong. */
  function kichBan(win, cmd) {
    var doc = win.document, ds = cmd.buoc || [], vt = 0, nhip = 0, vet = [];
    function chu() { return (doc.body ? doc.body.innerText : "").replace(/\s+/g, " "); }
    function cacNut() {
      var o = [], n = doc.querySelectorAll("button, [role=button], input[type=submit], input[type=button], a.btn, mwc-button, md-filled-button, md-outlined-button, md-text-button"), i, t;
      for (i = 0; i < n.length; i++) {
        t = (n[i].textContent || n[i].value || n[i].getAttribute("aria-label") || "").replace(/\s+/g, " ").trim();
        if (t) { o.push([t, n[i]]); }
      }
      return o;
    }
    function xong(ok, ly) {
      bao({ state: "pk-kichban", ok: ok, detail: ly, vet: vet.join(" > "), href: String(win.location.href).slice(0, 100),
            nut: cacNut().map(function (x) { return x[0].slice(0, 30); }).slice(0, 25).join(" | "),
            o: Array.prototype.map.call(doc.querySelectorAll("input, textarea"), function (e) { return (e.id || e.name || e.type || "?"); }).slice(0, 15).join(","),
            chu: chu().slice(0, cmd.dai || 400) });
    }
    function tick() {
      try {
        if (vt >= ds.length) { return xong(true, "xong kich ban"); }
        var b = ds[vt], re, k, o;
        if (++nhip > (b.han || 25)) { return xong(false, "het gio o buoc " + (vt + 1) + ": " + JSON.stringify(b).slice(0, 80)); }
        if (b.dien) {
          o = doc.querySelector(b.dien);
          if (o) {
            o.focus(); o.value = String(b.chu).replace("{ten}", "lvc" + Date.now());
            o.dispatchEvent(new win.Event("input", { bubbles: true })); o.dispatchEvent(new win.Event("change", { bubbles: true }));
            vet.push("dien"); vt++; nhip = 0;
          }
        } else if (b.bam) {
          re = new RegExp(b.bam, "i"); k = cacNut().filter(function (x) { return re.test(x[0]); });
          if (b.css) { o = doc.querySelector(b.css); if (o) { k = [[b.css, o]]; } }
          if (k.length) { k[0][1].click(); vet.push("bam:" + k[0][0].slice(0, 20)); vt++; nhip = 0; }
        } else if (b.cho) {
          if (b.hong && new RegExp(b.hong, "i").test(chu())) { return xong(false, "may chu TU CHOI o buoc " + (vt + 1)); }
          if (new RegExp(b.cho, "i").test(chu() + " " + win.location.href)) { vet.push("thay:" + b.cho.slice(0, 20)); vt++; nhip = 0; }
        } else { vt++; }
      } catch (e) { return xong(false, "loi buoc " + (vt + 1) + ": " + String(e).slice(0, 120)); }
      win.setTimeout(tick, 1000);
    }
    win.setTimeout(tick, 2000);
  }

  var DA_THU = false;
  function khiTai(win) {
    var cmd, href = "";
    try { href = String(win.document.documentURI || ""); } catch (e) {}
    cmd = lenh();
    if (!cmd || !cmd.action) { return; }
    if (href.indexOf("about:neterror") === 0) {
      bao({ state: "pk-khong-mang", detail: href.slice(0, 160) });
      return;
    }
    if (href.indexOf("https://") !== 0) { return; }
    if (cmd.action === "kichban") {
      if (new RegExp(cmd.host || ".").test(win.location.hostname) && !DA_THU) { DA_THU = true; kichBan(win, cmd); }
      return;
    }
    if (DA_THU) { return; }
    DA_THU = true;
    tuThu(win, cmd.action === "kylai");
  }

  var canh = {
    observe: function (win, chuDe) {
      if (chuDe !== "content-document-global-created" || !win) { return; }
      try {
        var p = win.location && win.location.protocol;
        if (p === "https:") { gan(win); }
        if (win.top === win && (p === "https:" || p === "about:")) {
          win.addEventListener("DOMContentLoaded", function () { try { khiTai(win); } catch (e) {} }, { once: true });
        }
      } catch (e) {}
    },
  };
  try { Services.obs.addObserver(canh, "content-document-global-created"); } catch (e) {}
})();
