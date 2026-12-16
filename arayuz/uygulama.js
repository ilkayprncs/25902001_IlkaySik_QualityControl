/* Üretim hattı kalite kontrol arayüzü — API: aynı sunucu, /api altında. */
"use strict";

const durum = {
  token: localStorage.getItem("kk_token") || null,
  kullanici: null,
  partiler: [],
  hatlar: [],
  secili: { parti: null, karar: "" },
  gorulenBildirim: Number(localStorage.getItem("kk_bildirim") || 0),
  sahteMod: true,
  esikler: null,
};

const $ = (s) => document.querySelector(s);
const $$ = (s) => Array.from(document.querySelectorAll(s));

/* ---------------- API ---------------- */
async function api(yol, secenek = {}) {
  const baslik = { ...(secenek.headers || {}) };
  if (durum.token) baslik.Authorization = `Bearer ${durum.token}`;
  if (secenek.body && !(secenek.body instanceof FormData)) {
    baslik["Content-Type"] = "application/json";
    secenek.body = JSON.stringify(secenek.body);
  }
  const yanit = await fetch(yol, { ...secenek, headers: baslik });
  let govde = null;
  try { govde = await yanit.json(); } catch { /* gövdesiz yanıt */ }

  if (yanit.status === 401 && durum.kullanici) { cikis(); throw new Error("Oturum sona erdi"); }
  if (!yanit.ok) {
    const hata = new Error((govde && govde.hata) || `Hata ${yanit.status}`);
    hata.kod = yanit.status;
    throw hata;
  }
  return { govde, yanit };
}

/* ---------------- Yardımcılar ---------------- */
function tost(mesaj, tur = "bilgi") {
  const el = document.createElement("div");
  el.className = `tost tost-${tur}`;
  el.textContent = mesaj;
  $("#bildirimKutusu").append(el);
  setTimeout(() => el.remove(), 4500);
}

const yuzde = (s) => `${(Number(s) * 100).toFixed(1)}%`;
const tarih = (s) => new Date(s).toLocaleString("tr-TR", { dateStyle: "short", timeStyle: "short" });

function rolAdi(rol) {
  return {
    hat_operatoru: "Hat operatörü",
    kalite_muhendisi: "Kalite mühendisi",
    fabrika_yoneticisi: "Fabrika yöneticisi",
    hat_kamerasi: "Hat kamerası",
  }[rol] || rol;
}

function rolFiltresiUygula() {
  $$("[data-rol]").forEach((el) => {
    const izinli = el.dataset.rol.split(",");
    el.hidden = !durum.kullanici || !izinli.includes(durum.kullanici.rol);
  });
}

function bosMesaj(metin) {
  return `<div class="bos">${metin}</div>`;
}

/* Basit diyalog: alanlar [{ad, etiket, tur, secenekler, deger}] */
function diyalogAc(baslik, alanlar, onayla) {
  const d = $("#diyalog");
  $("#diyalogBaslik").textContent = baslik;
  $("#diyalogHata").hidden = true;
  $("#diyalogIcerik").innerHTML = alanlar.map((a) => {
    if (a.tur === "secim") {
      const secenekler = a.secenekler.map((s) =>
        `<option value="${s.deger}">${s.etiket}</option>`).join("");
      return `<label class="alan"><span>${a.etiket}</span><select name="${a.ad}">${secenekler}</select></label>`;
    }
    return `<label class="alan"><span>${a.etiket}</span>
      <input name="${a.ad}" value="${a.deger || ""}" placeholder="${a.ipucu || ""}"></label>`;
  }).join("");

  d.showModal();
  const form = $("#diyalogFormu");
  form.onsubmit = async (olay) => {
    if (form.returnValue === "iptal") return;
    const dugme = olay.submitter;
    if (dugme && dugme.value === "iptal") return;
    olay.preventDefault();
    const veri = Object.fromEntries(new FormData(form));
    try {
      await onayla(veri);
      d.close();
    } catch (hata) {
      $("#diyalogHata").textContent = hata.message;
      $("#diyalogHata").hidden = false;
    }
  };
}

/* ---------------- Giriş / çıkış ---------------- */
$("#girisFormu").addEventListener("submit", async (olay) => {
  olay.preventDefault();
  const veri = Object.fromEntries(new FormData(olay.target));
  const hataEl = $("#girisHata");
  hataEl.hidden = true;
  try {
    const { govde } = await api("/api/giris", { method: "POST", body: veri });
    durum.token = govde.token;
    localStorage.setItem("kk_token", govde.token);
    await baslat();
  } catch (hata) {
    hataEl.textContent = hata.kod === 429
      ? "Çok fazla hatalı deneme. Bir dakika bekleyin."
      : hata.message;
    hataEl.hidden = false;
  }
});

function cikis() {
  durum.token = null;
  durum.kullanici = null;
  localStorage.removeItem("kk_token");
  $("#uygulama").hidden = true;
  $("#girisEkrani").hidden = false;
}
$("#cikisDugmesi").addEventListener("click", cikis);

/* ---------------- Sekmeler ---------------- */
$("#sekmeler").addEventListener("click", (olay) => {
  const dugme = olay.target.closest(".sekme");
  if (!dugme) return;
  sekmeyeGec(dugme.dataset.bolum);
});

function sekmeyeGec(ad) {
  $$(".sekme").forEach((s) => s.classList.toggle("etkin", s.dataset.bolum === ad));
  $$(".bolum").forEach((b) => { b.hidden = b.id !== `bolum-${ad}`; });
  if (ad === "hatlar") { hatlariYukle(); partileriYukle(); olaylariYukle(); }
  if (ad === "onay") onayListesiniYukle();
  if (ad === "rapor") raporuYukle();
  if (ad === "model") modelleriYukle();
  if (ad === "muayene") { partileriYukle(); sonuclariYukle(); }
}

/* ---------------- Yapılandırma ---------------- */
async function yapilandirmayiYukle() {
  try {
    const yanit = await fetch("/api/yapilandirma");
    if (!yanit.ok) return;
    const govde = await yanit.json();
    durum.sahteMod = govde.vision_modu !== "gercek";
  } catch {
    /* ulasilamazsa varsayilan korunur */
  }
  const ipucu = $("#sahteIpucu");
  if (ipucu) ipucu.hidden = !durum.sahteMod;
}

/* ---------------- Sağlık ---------------- */
async function saglikDenetle() {
  try {
    const yanit = await fetch("/saglik");
    const govde = await yanit.json();
    const serit = $("#saglikSerit");
    if (yanit.status !== 200) {
      serit.hidden = false;
      serit.textContent =
        `Sistem uyarısı — veritabanı: ${govde.veritabani}, redis: ${govde.redis}`;
    } else {
      serit.hidden = true;
    }
  } catch {
    $("#saglikSerit").hidden = false;
    $("#saglikSerit").textContent = "Sunucuya ulaşılamıyor.";
  }
}

/* ---------------- Hatlar ---------------- */
async function hatlariYukle() {
  try {
    const { govde } = await api("/api/hatlar?boyut=100");
    durum.hatlar = govde.ogeler;
    $("#hatListesi").innerHTML = govde.ogeler.length
      ? govde.ogeler.map((h) => `
        <div class="oge">
          <div class="oge-govde">
            <div class="oge-baslik">${h.ad}</div>
            <div class="oge-alt">${h.aciklama || "—"}</div>
          </div>
        </div>`).join("")
      : bosMesaj("Henüz hat yok.");
  } catch (hata) { tost(hata.message, "hata"); }
}

$("#hatEkleDugmesi").addEventListener("click", () => {
  diyalogAc("Yeni üretim hattı", [
    { ad: "ad", etiket: "Hat adı", ipucu: "Döküm Hattı 2" },
    { ad: "aciklama", etiket: "Açıklama" },
  ], async (veri) => {
    await api("/api/hatlar", { method: "POST", body: veri });
    tost("Hat eklendi", "basarili");
    hatlariYukle();
  });
});

/* ---------------- Partiler ---------------- */
async function partileriYukle() {
  try {
    const { govde } = await api("/api/partiler?boyut=100");
    durum.partiler = govde.ogeler;

    const secici = $("#yuklemePartisi");
    const oncekiDeger = secici.value;
    secici.innerHTML = govde.ogeler.map((p) => {
      const hat = durum.hatlar.find((h) => h.id === p.hat_id);
      return `<option value="${p.id}">${p.kod} — ${hat ? hat.ad : "hat " + p.hat_id} (${p.durum})</option>`;
    }).join("") || `<option value="">Parti yok</option>`;
    if (oncekiDeger) secici.value = oncekiDeger;
    if (!durum.secili.parti && govde.ogeler.length) durum.secili.parti = govde.ogeler[0].id;
    if (durum.secili.parti) secici.value = durum.secili.parti;

    $("#partiListesi").innerHTML = govde.ogeler.length
      ? govde.ogeler.map((p) => {
        const mühendis = durum.kullanici.rol === "kalite_muhendisi";
        const operator = ["kalite_muhendisi", "hat_operatoru"].includes(durum.kullanici.rol);
        return `
        <div class="oge">
          <div class="oge-govde">
            <div class="oge-baslik">${p.kod}</div>
            <div class="oge-alt">${p.durdurma_nedeni || "Açıldı: " + tarih(p.acildi)}</div>
          </div>
          <span class="durum-rozeti durum-${p.durum}">${p.durum}</span>
          <div class="oge-araclar">
            ${p.durum === "durduruldu" && mühendis
              ? `<button class="btn btn-sade btn-kucuk" data-eylem="yeniden-baslat" data-id="${p.id}">Yeniden başlat</button>` : ""}
            ${p.durum !== "kapatildi" && operator
              ? `<button class="btn btn-sade btn-kucuk" data-eylem="kapat" data-id="${p.id}">Kapat</button>` : ""}
            <button class="btn btn-sade btn-kucuk" data-eylem="vardiya" data-id="${p.id}">Vardiya sonu</button>
          </div>
        </div>`;
      }).join("")
      : bosMesaj("Henüz parti yok.");

    partiOzetiniCiz();
  } catch (hata) { tost(hata.message, "hata"); }
}

$("#partiListesi").addEventListener("click", async (olay) => {
  const dugme = olay.target.closest("[data-eylem]");
  if (!dugme) return;
  const { eylem, id } = dugme.dataset;
  try {
    if (eylem === "kapat") {
      await api(`/api/partiler/${id}/kapat`, { method: "POST" });
      tost("Parti kapatıldı", "basarili");
    } else if (eylem === "yeniden-baslat") {
      await api(`/api/partiler/${id}/yeniden-baslat`, { method: "POST" });
      tost("Parti yeniden başlatıldı", "basarili");
    } else if (eylem === "vardiya") {
      await api(`/api/partiler/${id}/vardiya-sonu`, { method: "POST" });
      tost("Vardiya sonu raporu kuyruğa alındı", "basarili");
    }
    partileriYukle();
    olaylariYukle();
  } catch (hata) { tost(hata.message, "hata"); }
});

$("#partiAcDugmesi").addEventListener("click", async () => {
  await hatlariYukle();
  if (!durum.hatlar.length) { tost("Önce bir hat ekleyin", "uyari"); return; }
  diyalogAc("Yeni parti aç", [
    { ad: "hat_id", etiket: "Hat", tur: "secim",
      secenekler: durum.hatlar.map((h) => ({ deger: h.id, etiket: h.ad })) },
    { ad: "kod", etiket: "Parti kodu", ipucu: "LOT-2026-001" },
  ], async (veri) => {
    await api("/api/partiler", { method: "POST", body: { hat_id: Number(veri.hat_id), kod: veri.kod } });
    tost("Parti açıldı", "basarili");
    partileriYukle();
  });
});

$("#yuklemePartisi").addEventListener("change", (olay) => {
  durum.secili.parti = Number(olay.target.value) || null;
  partiOzetiniCiz();
  sonuclariYukle();
});
$("#partiYenile").addEventListener("click", () => { partileriYukle(); sonuclariYukle(); });

async function esikleriAl() {
  if (durum.esikler) return durum.esikler;
  const { govde } = await api("/api/rapor?parti_id=0");
  durum.esikler = govde.esikler;
  return durum.esikler;
}

/* Parti özeti canlı sonuçlardan hesaplanır (rapor ucu önbellekli olduğu için
   oradaki değerler birkaç saniye eski kalabilir). Kayan pencere oranı,
   partiyi durduran kuralın birebir aynısıdır: son PENCERE karar, yalnızca
   "saglam" ve "hatali" sayılır. */
async function partiOzetiniCiz() {
  const kutu = $("#partiOzeti");
  const parti = durum.partiler.find((p) => p.id === durum.secili.parti);
  if (!parti) { kutu.className = "parti-ozeti bos"; kutu.textContent = "Bir parti seçin."; return; }

  try {
    const esik = await esikleriAl();
    const { govde } = await api(`/api/sonuclar?parti_id=${parti.id}&boyut=100`);
    const sonuclar = govde.ogeler;              // en yeniden eskiye
    const toplam = govde.toplam;
    const say = (k) => sonuclar.filter((s) => s.karar === k).length;
    const saglam = say("saglam"), hatali = say("hatali"), belirsiz = say("belirsiz");
    const pay = (n) => (sonuclar.length ? (n / sonuclar.length) * 100 : 0);

    const pencere = sonuclar
      .filter((s) => s.karar === "saglam" || s.karar === "hatali")
      .slice(0, esik.pencere);
    const pencereHatali = pencere.filter((s) => s.karar === "hatali").length;
    const pencereOrani = pencere.length ? pencereHatali / pencere.length : 0;
    const asildi = pencereOrani > esik.hata_orani_esigi;

    kutu.className = "parti-ozeti";
    kutu.innerHTML = `
      <div class="ozet-ust">
        <strong>${parti.kod}</strong>
        <span class="durum-rozeti durum-${parti.durum}">${parti.durum}</span>
        <span class="oge-alt">${toplam} muayene</span>
      </div>
      ${parti.durdurma_nedeni ? `<div class="uyari-kutu">⚠ ${parti.durdurma_nedeni}</div>` : ""}
      <div class="oran-cubuk">
        <i class="oran-saglam" style="width:${pay(saglam)}%"></i>
        <i class="oran-hatali" style="width:${pay(hatali)}%"></i>
        <i class="oran-belirsiz" style="width:${pay(belirsiz)}%"></i>
      </div>
      <div class="oran-aciklama">
        <span><i class="oran-saglam"></i>Sağlam ${saglam}</span>
        <span><i class="oran-hatali"></i>Hatalı ${hatali}</span>
        <span><i class="oran-belirsiz"></i>Belirsiz ${belirsiz}</span>
      </div>
      <div class="olcu-izgara">
        <div class="olcu">
          <div class="olcu-etiket">Kayan pencere hata oranı</div>
          <div class="olcu-deger" style="color:${asildi ? "var(--hatali)" : "inherit"}">
            ${yuzde(pencereOrani)}</div>
          <div class="olcu-alt">
            Son ${pencere.length}/${esik.pencere} kararın ${pencereHatali} tanesi hatalı ·
            eşik ${yuzde(esik.hata_orani_esigi)}
          </div>
        </div>
        <div class="olcu">
          <div class="olcu-etiket">Belirsiz oranı</div>
          <div class="olcu-deger">${yuzde(sonuclar.length ? belirsiz / sonuclar.length : 0)}</div>
          <div class="olcu-alt">Karar eşiği: ${esik.karar_esigi}</div>
        </div>
      </div>`;
  } catch (hata) { kutu.className = "parti-ozeti bos"; kutu.textContent = hata.message; }
}

/* ---------------- Görüntü yükleme ---------------- */
const birakma = $("#birakmaAlani");
birakma.addEventListener("click", () => $("#dosyaSecici").click());
birakma.addEventListener("dragover", (o) => { o.preventDefault(); birakma.classList.add("uzerinde"); });
birakma.addEventListener("dragleave", () => birakma.classList.remove("uzerinde"));
birakma.addEventListener("drop", (o) => {
  o.preventDefault();
  birakma.classList.remove("uzerinde");
  dosyalariGonder(o.dataTransfer.files);
});
$("#dosyaSecici").addEventListener("change", (o) => dosyalariGonder(o.target.files));

async function dosyalariGonder(dosyalar) {
  const partiId = Number($("#yuklemePartisi").value);
  if (!partiId) { tost("Önce bir parti seçin", "uyari"); return; }
  const kutu = $("#yuklemeDurumu");

  for (const dosya of dosyalar) {
    const satir = document.createElement("div");
    satir.className = "satir";
    satir.innerHTML = `<span>⏳</span><span>${dosya.name} gönderiliyor…</span>`;
    kutu.prepend(satir);

    const form = new FormData();
    form.append("dosya", dosya);
    try {
      const { govde } = await api(`/api/partiler/${partiId}/goruntuler`, { method: "POST", body: form });
      satir.innerHTML = `<span>⏳</span><span>${dosya.name} — sınıflandırılıyor…</span>`;
      sonucuBekle(govde.id, satir, dosya.name);
    } catch (hata) {
      satir.innerHTML = `<span>✕</span><span>${dosya.name} — ${hata.message}</span>`;
      if (hata.kod === 409) partileriYukle();
    }
  }
}

async function sonucuBekle(goruntuId, satir, ad) {
  for (let deneme = 0; deneme < 40; deneme++) {
    await new Promise((r) => setTimeout(r, 700));
    try {
      const { govde } = await api(`/api/goruntuler/${goruntuId}`);
      if (govde.is_durumu === "tamamlandi") {
        const sonuclar = await api(`/api/sonuclar?parti_id=${govde.parti_id}&boyut=100`);
        const sonuc = sonuclar.govde.ogeler.find((s) => s.goruntu_id === goruntuId);
        if (sonuc) {
          satir.innerHTML = `<span class="karar-rozeti karar-${sonuc.karar}">${sonuc.karar}</span>
            <span>${ad} — güven ${sonuc.guven.toFixed(2)}</span>`;
        }
        sonuclariYukle();
        partileriYukle();
        bildirimleriYukle();
        return;
      }
      if (govde.is_durumu === "hata") {
        satir.innerHTML = `<span>✕</span><span>${ad} — ${govde.is_hatasi || "sınıflandırma hatası"}</span>`;
        return;
      }
    } catch { /* yeniden dene */ }
  }
  satir.innerHTML = `<span>⏱</span><span>${ad} — sonuç beklenirken zaman aşımı</span>`;
}

/* ---------------- Sonuçlar ---------------- */
$$(".suzgecler .cip").forEach((cip) => cip.addEventListener("click", () => {
  $$(".suzgecler .cip").forEach((c) => c.classList.remove("etkin"));
  cip.classList.add("etkin");
  durum.secili.karar = cip.dataset.karar;
  sonuclariYukle();
}));

async function sonuclariYukle() {
  const kutu = $("#sonucListesi");
  if (!durum.secili.parti) { kutu.innerHTML = bosMesaj("Bir parti seçin."); return; }
  try {
    let yol = `/api/sonuclar?parti_id=${durum.secili.parti}&boyut=50`;
    if (durum.secili.karar) yol += `&karar=${durum.secili.karar}`;
    const { govde } = await api(yol);
    kutu.innerHTML = govde.ogeler.length
      ? govde.ogeler.map((s) => `
        <div class="oge">
          <span class="karar-rozeti karar-${s.karar}">${s.karar}</span>
          <div class="oge-govde">
            <div class="oge-baslik">Sonuç #${s.id} · görüntü #${s.goruntu_id}</div>
            <div class="oge-alt">${tarih(s.olusturuldu)} · model ${s.model_surumu_etiketi}${
              s.ham_karar !== s.karar ? ` · ham karar: ${s.ham_karar}` : ""}</div>
          </div>
          <div class="guven-cubuk"><div class="guven-dolgu" style="width:${s.guven * 100}%"></div></div>
          <span class="oge-alt">${s.guven.toFixed(2)}</span>
        </div>`).join("")
      : bosMesaj("Bu partide sonuç yok.");
  } catch (hata) { kutu.innerHTML = bosMesaj(hata.message); }
}

/* ---------------- Onay listesi ---------------- */
$("#onayYenile").addEventListener("click", onayListesiniYukle);

async function onayListesiniYukle() {
  const kutu = $("#onayListesi");
  try {
    const { govde } = await api("/api/onay-listesi?boyut=50");
    const duzeltebilir = durum.kullanici.rol === "kalite_muhendisi";
    kutu.innerHTML = govde.ogeler.length
      ? govde.ogeler.map((s) => `
        <div class="oge">
          <span class="karar-rozeti karar-belirsiz">belirsiz</span>
          <div class="oge-govde">
            <div class="oge-baslik">${s.dosya_adi || "görüntü #" + s.goruntu_id}</div>
            <div class="oge-alt">Güven ${s.guven.toFixed(2)} (eşik ${s.karar_esigi}) ·
              model tahmini: ${s.ham_karar} · ${tarih(s.olusturuldu)}</div>
          </div>
          ${duzeltebilir ? `<div class="oge-araclar">
            <button class="btn btn-sade btn-kucuk" data-duzelt="${s.id}" data-karar="saglam">Sağlam</button>
            <button class="btn btn-sade btn-kucuk" data-duzelt="${s.id}" data-karar="hatali">Hatalı</button>
          </div>` : ""}
        </div>`).join("")
      : bosMesaj("Onay bekleyen sonuç yok.");
  } catch (hata) { kutu.innerHTML = bosMesaj(hata.message); }
}

$("#onayListesi").addEventListener("click", (olay) => {
  const dugme = olay.target.closest("[data-duzelt]");
  if (!dugme) return;
  const { duzelt, karar } = dugme.dataset;
  diyalogAc(`Düzeltme — karar: ${karar}`, [
    { ad: "gerekce", etiket: "Gerekçe (zorunlu)", ipucu: "Gözle kontrol edildi, yüzey kusuru yok" },
  ], async (veri) => {
    await api(`/api/sonuclar/${duzelt}/duzeltmeler`, {
      method: "POST",
      body: { duzeltilmis_karar: karar, gerekce: veri.gerekce },
    });
    tost("Düzeltme kaydedildi (sonuç değişmedi, ayrı kayıt eklendi)", "basarili");
    onayListesiniYukle();
    sonuclariYukle();
  });
});

/* ---------------- Rapor ---------------- */
$("#raporYenile").addEventListener("click", raporuYukle);

async function raporuYukle() {
  try {
    const { govde, yanit } = await api("/api/rapor");
    durum.esikler = govde.esikler;
    const onbellek = yanit.headers.get("X-Cache") || "—";
    const rozet = $("#onbellekRozeti");
    rozet.textContent = `Önbellek: ${onbellek}`;
    rozet.className = `onbellek-rozeti onbellek-${onbellek}`;

    $("#raporOzet").innerHTML = `
      <div class="olcu">
        <div class="olcu-etiket">Toplam muayene</div>
        <div class="olcu-deger">${govde.genel.toplam_muayene}</div>
      </div>
      <div class="olcu">
        <div class="olcu-etiket">Genel hata oranı</div>
        <div class="olcu-deger">${yuzde(govde.genel.hata_orani)}</div>
        <div class="olcu-alt">Durdurma eşiği: ${yuzde(govde.esikler.hata_orani_esigi)}</div>
      </div>
      <div class="olcu">
        <div class="olcu-etiket">Belirsiz oranı</div>
        <div class="olcu-deger">${yuzde(govde.genel.belirsiz_orani)}</div>
        <div class="olcu-alt">Karar eşiği: ${govde.esikler.karar_esigi}</div>
      </div>
      <div class="olcu">
        <div class="olcu-etiket">Kayan pencere</div>
        <div class="olcu-deger">${govde.esikler.pencere}</div>
        <div class="olcu-alt">son karar üzerinden hesaplanır</div>
      </div>`;

    $("#raporHatlar").innerHTML = govde.hatlar.length
      ? govde.hatlar.map((h) => `
        <div class="oge">
          <div class="oge-govde">
            <div class="oge-baslik">${h.hat_adi}</div>
            <div class="oge-alt">${h.toplam_muayene} muayene · belirsiz ${yuzde(h.belirsiz_orani)}</div>
          </div>
          <span class="karar-rozeti ${h.hata_orani > govde.esikler.hata_orani_esigi ? "karar-hatali" : "karar-saglam"}">
            ${yuzde(h.hata_orani)}</span>
        </div>`).join("")
      : bosMesaj("Veri yok.");

    $("#raporPartiler").innerHTML = govde.partiler.length
      ? govde.partiler.map((p) => `
        <div class="oge">
          <div class="oge-govde">
            <div class="oge-baslik">${p.parti_kodu}</div>
            <div class="oge-alt">${p.toplam_muayene} muayene · belirsiz ${yuzde(p.belirsiz_orani)}</div>
          </div>
          <span class="durum-rozeti durum-${p.durum}">${p.durum}</span>
          <span class="karar-rozeti ${p.hata_orani > govde.esikler.hata_orani_esigi ? "karar-hatali" : "karar-saglam"}">
            ${yuzde(p.hata_orani)}</span>
        </div>`).join("")
      : bosMesaj("Veri yok.");

    $("#raporModeller").innerHTML = govde.model_surumleri.length
      ? govde.model_surumleri.map((m) => `
        <div class="oge">
          <div class="oge-govde">
            <div class="oge-baslik">${m.model_surumu}</div>
            <div class="oge-alt">${m.toplam_sonuc} sonuç · ${m.duzeltilen_sonuc} düzeltme</div>
          </div>
          <span class="karar-rozeti ${m.duzeltme_orani > 0.1 ? "karar-belirsiz" : "karar-saglam"}">
            ${yuzde(m.duzeltme_orani)}</span>
        </div>`).join("")
      : bosMesaj("Veri yok.");
  } catch (hata) { tost(hata.message, "hata"); }
}

/* ---------------- Model sürümleri ---------------- */
$("#modelYenile").addEventListener("click", modelleriYukle);

async function modelleriYukle() {
  try {
    const { govde } = await api("/api/model-surumleri?boyut=50");
    $("#modelListesi").innerHTML = govde.ogeler.length
      ? govde.ogeler.map((m) => `
        <div class="oge ${m.aktif ? "secili" : ""}">
          <div class="oge-govde">
            <div class="oge-baslik">${m.etiket}</div>
            <div class="oge-alt">${m.notlar || "—"} · ${tarih(m.yuklendi)}</div>
          </div>
          <span class="durum-rozeti ${m.aktif ? "durum-acik" : ""}">${m.aktif ? "aktif" : "pasif"}</span>
        </div>`).join("")
      : bosMesaj("Henüz model sürümü yok.");
  } catch (hata) { $("#modelListesi").innerHTML = bosMesaj(hata.message); }
}

$("#modelYukleDugmesi").addEventListener("click", async () => {
  const dosya = $("#modelDosyasi").files[0];
  const kutu = $("#modelDurumu");
  if (!dosya) { tost("Bir .onnx dosyası seçin", "uyari"); return; }
  const form = new FormData();
  form.append("dosya", dosya);
  if ($("#modelEtiketi").value) form.append("etiket", $("#modelEtiketi").value);
  if ($("#modelNotlari").value) form.append("notlar", $("#modelNotlari").value);
  kutu.innerHTML = `<div class="satir"><span>⏳</span><span>${dosya.name} yükleniyor…</span></div>`;
  try {
    const { govde } = await api("/api/model-surumleri", { method: "POST", body: form });
    kutu.innerHTML = `<div class="satir"><span>✓</span><span>${govde.etiket} yüklendi ve etkinleştirildi.</span></div>`;
    tost("Model sürümü etkinleştirildi", "basarili");
    modelleriYukle();
  } catch (hata) {
    kutu.innerHTML = `<div class="satir"><span>✕</span><span>${hata.message}</span></div>`;
  }
});

/* ---------------- Olaylar ve bildirimler ---------------- */
async function olaylariYukle() {
  try {
    const { govde } = await api("/api/olaylar?boyut=20");
    $("#olayListesi").innerHTML = govde.ogeler.length
      ? govde.ogeler.map((o) => `
        <div class="oge">
          <div class="oge-govde">
            <div class="oge-baslik">${o.tur.replace(/_/g, " ")}</div>
            <div class="oge-alt">${o.ayrinti || ""} · ${tarih(o.olusturuldu)}</div>
          </div>
        </div>`).join("")
      : bosMesaj("Olay yok.");
  } catch { /* yok say */ }
}

async function bildirimleriYukle() {
  try {
    const { govde } = await api("/api/bildirimler?boyut=30");
    const sayac = $("#bildirimSayaci");
    const okunmamis = govde.ogeler.filter((b) => b.id > durum.gorulenBildirim).length;
    sayac.hidden = okunmamis === 0;
    sayac.textContent = okunmamis;

    $("#bildirimListesi").innerHTML = govde.ogeler.length
      ? govde.ogeler.map((b) => `
        <div class="oge">
          <div class="oge-govde">
            <div class="oge-baslik">${b.baslik}</div>
            <div class="oge-alt">${b.govde ? b.govde.slice(0, 160) : ""} · ${tarih(b.olusturuldu)}</div>
          </div>
        </div>`).join("")
      : bosMesaj("Bildirim yok.");
  } catch { /* yok say */ }
}

$("#bildirimDugmesi").addEventListener("click", async () => {
  const panel = $("#bildirimPaneli");
  panel.hidden = !panel.hidden;
  if (!panel.hidden) {
    await bildirimleriYukle();
    const { govde } = await api("/api/bildirimler?boyut=1");
    if (govde.ogeler.length) {
      durum.gorulenBildirim = govde.ogeler[0].id;
      localStorage.setItem("kk_bildirim", durum.gorulenBildirim);
    }
    $("#bildirimSayaci").hidden = true;
  }
});
$("#bildirimKapat").addEventListener("click", () => { $("#bildirimPaneli").hidden = true; });

/* ---------------- Başlangıç ---------------- */
async function baslat() {
  try {
    const { govde } = await api("/api/ben");
    durum.kullanici = govde;
  } catch { cikis(); return; }

  $("#girisEkrani").hidden = true;
  $("#uygulama").hidden = false;
  $("#kullaniciAdi").textContent = durum.kullanici.kullanici_adi;
  $("#kullaniciRol").textContent = rolAdi(durum.kullanici.rol);
  rolFiltresiUygula();

  await yapilandirmayiYukle();
  await saglikDenetle();
  await hatlariYukle();
  await partileriYukle();
  sekmeyeGec("muayene");
  await sonuclariYukle();
  await bildirimleriYukle();

  setInterval(saglikDenetle, 30000);
  setInterval(bildirimleriYukle, 20000);
}

if (durum.token) baslat(); else $("#girisEkrani").hidden = false;
