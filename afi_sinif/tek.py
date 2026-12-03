r"""AFİ KOD tek başına: sınıf sunucusu olmadan, tek bilgisayarda (evde, laboratuvarda, USB'den) çalışan program.

Ne yapar?
- Program içindeki AFİ KOD paketini açar ve yalnızca bu bilgisayara sunar: http://127.0.0.1:8780
  (adres hep aynı olduğu için öğrencinin yıldızları ve projeleri bir sonraki açılışta yerinde durur).
- Edge ya da Chrome'u "uygulama penceresi" olarak açar: adres çubuğu, sekmeler yok; ayrı bir tarayıcı profili kullanır.
- Pencere kapanınca program da kendini kapatır. Edge/Chrome yoksa varsayılan tarayıcıda açar; sekme kapanınca kapanır.
- İnternet gerekmez, kurulum gerekmez, yönetici izni gerekmez.

Kayıtlar: %LOCALAPPDATA%\afikod  (paket, tarayıcı profili, gunluk.txt)
Taşınabilir kullanım: programın yanına "afi-kod-veri" adlı bir klasör açılırsa kayıtlar orada tutulur (USB ile taşınır).
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from http.server import ThreadingHTTPServer

from . import ortak
from .ortak import Hata

TEK_PORT = 8780
UYG = "afi-kod"
SAYFA_OMRU = 180          # sn: bu kadar süre haber vermeyen sayfa kapanmış sayılır (arka plandaki sekme dakikada bir haber verir)
ILK_BEKLEME = 90          # sn: ilk sayfa bu süre içinde açılmazsa program kapanır
YENIDEN_YUKLEME = 6       # sn: sayfa kapanınca yenileme olabilir diye bu kadar beklenir
SISTEM = "afi-kod-tek"

# Sayfaya eklenen küçük betik: pencerenin açık olduğunu programa bildirir (yalnızca 127.0.0.1'e gider).
NABIZ_BETIGI = (
    "<script>/* afi kod tek başına: pencere açık mı */(function(){var id=Math.random().toString(36).slice(2);"
    "function n(){try{fetch('/afi-tek/nabiz?id='+id,{cache:'no-store'}).catch(function(){});}catch(e){}}"
    "n();setInterval(n,15000);addEventListener('pageshow',n);"
    "addEventListener('pagehide',function(){try{navigator.sendBeacon('/afi-tek/kapandi?id='+id);}catch(e){}});})();</script>"
)


def veri_klasoru(istenen=None):
    """Öncelik: --veri > AFI_KOD_VERI ortam değişkeni > programın yanındaki afi-kod-veri klasörü > %LOCALAPPDATA%\\afikod"""
    yol = istenen or os.environ.get("AFI_KOD_VERI")
    if not yol:
        tasinabilir = os.path.join(ortak.program_klasoru(), "afi-kod-veri")
        if os.path.isdir(tasinabilir):
            yol = tasinabilir
        else:
            yerel = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".local", "share")
            yol = os.path.join(yerel, "afikod")
    os.makedirs(yol, exist_ok=True)
    return yol


class Tek:
    def __init__(self, veri):
        self.veri = veri
        self.paketler = ortak.PaketDeposu(os.path.join(veri, "paketler"))
        self.kilit = threading.Lock()
        self.sayfalar = {}          # sayfa kimliği -> son haber zamanı
        self.sayfa_goruldu = False
        self.son_kapanis = 0
        for k in self.paketler.gomulu_paketleri_kur():
            self.gunluk("Program içindeki paket kuruldu: " + k)
        try:
            for s in self.paketler.temizle(UYG, sakla=2):
                self.gunluk("Eski sürüm silindi: " + s)
        except OSError:
            pass

    def gunluk(self, satir):
        try:
            yol = os.path.join(self.veri, "gunluk.txt")
            with open(yol, "a", encoding="utf-8") as f:
                f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + satir + "\n")
            if os.path.getsize(yol) > 1024 * 1024:
                os.replace(yol, yol + ".eski")
        except OSError:
            pass

    def kok(self):
        surum, yol = self.paketler.aktif(UYG)
        if not yol:
            raise Hata(500, "AFİ KOD paketi bulunamadı.")
        return yol

    def surum(self):
        return self.paketler.aktif(UYG)[0]

    def bilgi(self):
        return {"sistem": SISTEM, "program": ortak.PLATFORM_SURUM, "uygulama": UYG, "surum": self.surum(), "sayfa": len(self.sayfalar)}

    def nabiz(self, kimlik):
        with self.kilit:
            self.sayfalar[str(kimlik)[:40] or "?"] = time.time()
            self.sayfa_goruldu = True

    def kapandi(self, kimlik):
        with self.kilit:
            self.sayfalar.pop(str(kimlik)[:40] or "?", None)
            self.son_kapanis = time.time()

    def acik_sayfa(self):
        simdi = time.time()
        with self.kilit:
            for k in [k for k, t in self.sayfalar.items() if simdi - t > SAYFA_OMRU]:
                del self.sayfalar[k]
            return len(self.sayfalar)

    def giris_sayfasi(self):
        with open(os.path.join(self.kok(), "index.html"), "r", encoding="utf-8") as f:
            metin = f.read()
        # lower() kullanılmaz: Türkçe "İ" küçülünce iki harf olur ve yer kayar
        son = [m.start() for m in re.finditer(r"</body\s*>", metin, re.IGNORECASE)]
        return (metin[:son[-1]] + NABIZ_BETIGI + metin[son[-1]:]) if son else metin + NABIZ_BETIGI

    def baslat(self, port):
        tek = self

        class Isleyici(TekIsleyici):
            app = tek
        httpd = ThreadingHTTPServer(("127.0.0.1", port), Isleyici)
        httpd.daemon_threads = True
        httpd.gunluk = None             # her isteği günlüğe yazmasın
        return httpd


class TekIsleyici(ortak.TemelIsleyici):
    app = None

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        self._yonet()

    def do_POST(self):
        self._yonet()

    def _yonet(self):
        try:
            if not self.yerelden_mi():
                raise Hata(403, "Yalnızca bu bilgisayardan erişilebilir.")
            parca = urllib.parse.urlsplit(self.path)
            yol, q = parca.path, dict(urllib.parse.parse_qsl(parca.query))
            app = self.app
            if yol in ("/afi-tek", "/afi-tek/"):
                return self.json_gonder(app.bilgi())
            if yol == "/afi-tek/nabiz":
                app.nabiz(q.get("id", ""))
                return self.json_gonder({"tamam": True})
            if yol == "/afi-tek/kapandi":
                app.kapandi(q.get("id", ""))
                return self.json_gonder({"tamam": True})
            if yol.startswith("/api/"):
                # sınıf sunucusu yok: AFİ KOD bunu görünce tek başına (GitHub sayfasındaki gibi) çalışır
                raise Hata(404, "Sınıf sunucusu yok.")
            if yol in ("/", "/index.html"):
                return self.gonder(200, app.giris_sayfasi(), tur="text/html; charset=utf-8")
            return self.dosya_gonder(app.kok(), yol)
        except Hata as e:
            self.hata_gonder(e.kod, e.mesaj)
        except (ConnectionError, BrokenPipeError):
            pass
        except Exception as e:          # noqa: BLE001 - beklenmeyen hata programı düşürmesin
            self.app.gunluk("Hata: %r (%s)" % (e, self.path))
            self.hata_gonder(500, "Beklenmeyen hata.")


# ---------------------------------------------------------------- tarayıcı
def _kayitli_yol(exe):
    """Windows kayıt defterindeki 'App Paths' kaydından programın yolunu bulur."""
    try:
        import winreg
    except ImportError:
        return None
    for kok in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(kok, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths" + "\\" + exe) as k:
                yol = winreg.QueryValue(k, None)
                if yol and os.path.isfile(yol.strip('"')):
                    return yol.strip('"')
        except OSError:
            continue
    return None


def tarayici_bul(istenen=None):
    """Uygulama penceresi açabilen tarayıcı: Edge (Windows'ta hep vardır), yoksa Chrome. Bulamazsa None."""
    istenen = istenen or os.environ.get("AFI_TARAYICI")
    if istenen:
        return None if istenen.lower() in ("yok", "varsayilan") else istenen
    if sys.platform == "win32":
        adaylar = []
        for exe, alt in (("msedge.exe", r"Microsoft\Edge\Application"), ("chrome.exe", r"Google\Chrome\Application")):
            adaylar.append(_kayitli_yol(exe))
            for ortam in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
                if os.environ.get(ortam):
                    adaylar.append(os.path.join(os.environ[ortam], alt, exe))
        for a in adaylar:
            if a and os.path.isfile(a):
                return a
        return None
    for ad in ("microsoft-edge", "google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome"):
        yol = shutil.which(ad)
        if yol:
            return yol
    return None


def pencere_ac(tarayici, adres, profil, ek=()):
    """Tarayıcıyı adres çubuğu olmayan uygulama penceresi olarak açar. Açılan süreci döndürür."""
    argv = [tarayici, "--app=" + adres, "--user-data-dir=" + profil, "--no-first-run", "--no-default-browser-check",
            "--start-maximized", "--disable-features=Translate"] + list(ek)
    bayrak = 0x08000000 if sys.platform == "win32" else 0      # CREATE_NO_WINDOW: siyah pencere açılmasın
    return subprocess.Popen(argv, close_fds=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            creationflags=bayrak)


def bizim_mi(adres):
    try:
        b = ortak.http_json(adres + "afi-tek", zaman_asimi=1.0)
        return bool(b and b.get("sistem") == SISTEM)
    except (OSError, ValueError, urllib.error.URLError):
        return False


def ac(adres, veri, tarayici_yolu=None, ek=()):
    """Pencereyi açar; Edge/Chrome yoksa ya da açılamazsa varsayılan tarayıcıyı kullanır."""
    tarayici = tarayici_bul(tarayici_yolu)
    if tarayici:
        try:
            return pencere_ac(tarayici, adres, os.path.join(veri, "tarayici"), ek), tarayici
        except OSError:
            pass
    webbrowser.open(adres)
    return None, "varsayılan tarayıcı"


def _deneme(adres):
    """CI ve elle deneme için: sayfaları ister, sonucu yazar."""
    sonuc = {}

    def al(yol):
        r = urllib.request.build_opener(urllib.request.ProxyHandler({})).open(adres + yol, timeout=5)
        return r.status, r.read()
    kod, govde = al("")
    sonuc["giris"] = kod == 200 and b"<html" in govde.lower() and b"</script></body>" in govde and b"afi-tek/nabiz" in govde
    kod, govde = al("js/app.js")
    sonuc["app_js"] = kod == 200 and len(govde) > 10000
    b = ortak.http_json(adres + "afi-tek")
    sonuc["bilgi"] = b
    try:
        al("api/v1/bilgi")
        sonuc["api_yok"] = False
    except urllib.error.HTTPError as e:
        sonuc["api_yok"] = e.code == 404
    ortak.http_json(adres + "afi-tek/nabiz?id=deneme")
    sonuc["nabiz"] = ortak.http_json(adres + "afi-tek").get("sayfa") == 1
    return sonuc, all(v for k, v in sonuc.items() if k != "bilgi") and b.get("surum")


def calistir(argv=None):
    for akim in (sys.stdout, sys.stderr):
        try:
            akim.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    if sys.stdout is None:                    # pencere olmadan (--noconsole) çalışırken print hata vermesin
        sys.stdout = sys.stderr = open(os.devnull, "w")
    p = argparse.ArgumentParser(description="AFİ KOD tek başına (sınıf sunucusu olmadan)")
    p.add_argument("--port", type=int, default=int(os.environ.get("AFI_KOD_PORT") or TEK_PORT))
    p.add_argument("--veri", default=None, help="kayıt klasörü (paket, tarayıcı profili, günlük)")
    p.add_argument("--tarayici", default=None, help="tarayıcı programının yolu; 'yok' yazılırsa varsayılan tarayıcı")
    p.add_argument("--tarayici-acma", action="store_true", help="pencere açmadan yalnızca sun (Ctrl+C ile kapanır)")
    p.add_argument("--deneme", action="store_true", help="başlat, kendini dene ve kapan")
    p.add_argument("--tarayici-ek", action="append", default=[], help=argparse.SUPPRESS)     # testler için
    args = p.parse_args(argv)

    veri = veri_klasoru(args.veri)
    app = None
    # Zaten açıksa yalnızca yeni bir pencere aç (adres aynı kalsın diye aynı port)
    for port in range(args.port, args.port + 10):
        adres = "http://127.0.0.1:%d/" % port
        if not args.deneme and bizim_mi(adres):
            if not args.tarayici_acma:
                ac(adres, veri, args.tarayici, args.tarayici_ek)
            return 0
        if app is None:
            try:
                app = Tek(veri)
                app.kok()
            except (Hata, ortak.PaketHatasi, OSError) as e:
                ortak.uyari("AFİ KOD", "AFİ KOD paketi açılamadı: %s\nKayıt klasörü: %s" % (getattr(e, "mesaj", e), veri))
                return 3
        try:
            httpd = app.baslat(port)
            break
        except OSError as e:
            app.gunluk("Port %d kullanılıyor (%s), sonraki deneniyor" % (port, e))
    else:
        ortak.uyari("AFİ KOD", "Bu bilgisayarda %d-%d portlarının hepsi kullanılıyor. Bilgisayarı yeniden başlatıp tekrar deneyin." % (args.port, args.port + 9))
        return 1
    if port != args.port:
        app.gunluk("Not: %d yerine %d portu kullanıldı; bu açılıştaki kayıtlar ayrı tutulur." % (args.port, port))
    app.gunluk("AFİ KOD %s açıldı: %s (kayıtlar: %s)" % (app.surum(), adres, veri))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()

    if args.deneme:
        try:
            sonuc, tamam = _deneme(adres)
        finally:
            httpd.shutdown()
        print("DENEME:", json.dumps(sonuc, ensure_ascii=False))
        return 0 if tamam else 2

    if args.tarayici_acma:
        print("AFİ KOD hazır: " + adres + "  (kapatmak için Ctrl+C)")
        try:
            while True:
                time.sleep(3600)
        except KeyboardInterrupt:
            pass
        httpd.shutdown()
        return 0

    surec, ne = ac(adres, veri, args.tarayici, args.tarayici_ek)
    app.gunluk("Pencere: " + ne)
    baslangic = time.time()
    yedek_acildi = False
    try:
        while True:
            time.sleep(2)
            if surec is not None and surec.poll() is None:
                continue                                 # pencere açık
            if app.acik_sayfa():
                continue                                 # başka pencere/sekme açık
            simdi = time.time()
            if not app.sayfa_goruldu:
                # Tarayıcı hemen kapandıysa ve sayfa hiç açılmadıysa bir kez varsayılan tarayıcıyı dene
                if surec is not None and not yedek_acildi and simdi - baslangic > 15:
                    yedek_acildi = True
                    app.gunluk("Pencere açılamadı, varsayılan tarayıcı deneniyor")
                    webbrowser.open(adres)
                    baslangic = simdi
                if simdi - baslangic < ILK_BEKLEME:
                    continue
            elif simdi - app.son_kapanis < YENIDEN_YUKLEME:
                continue                                 # sayfa yenileniyor olabilir
            break
    except KeyboardInterrupt:
        pass
    app.gunluk("AFİ KOD kapandı")
    httpd.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(calistir())
