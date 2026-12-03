"""AFİ KOD tek başına (afi-kod.exe) testleri.
Çalıştırmak için (isikcirobot_offline klasöründe):  python -m unittest discover tests"""
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from afi_sinif import ortak, tek  # noqa: E402

AC = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class TekTesti(unittest.TestCase):
    def setUp(self):
        self.klasor = tempfile.mkdtemp(prefix="afi-tek-")
        self.app = tek.Tek(self.klasor)
        self.httpd = self.app.baslat(0)
        self.adres = "http://127.0.0.1:%d/" % self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        shutil.rmtree(self.klasor, ignore_errors=True)

    def al(self, yol):
        r = AC.open(self.adres + yol, timeout=5)
        return r.status, r.read()

    def test_gomulu_paket_acilir_ve_sunulur(self):
        self.assertTrue(self.app.surum(), "programın içindeki AFİ KOD paketi kurulmalı")
        kod, govde = self.al("js/version.js")
        self.assertEqual(kod, 200)
        self.assertIn(self.app.surum().encode(), govde)

    def test_giris_sayfasina_nabiz_betigi_body_kapanmadan_once_eklenir(self):
        kod, govde = self.al("")
        metin = govde.decode("utf-8")
        self.assertEqual(kod, 200)
        self.assertIn("afi-tek/nabiz", metin)
        self.assertIn("</script></body>", metin)          # Türkçe harfler yer kaydırmamalı
        self.assertEqual(metin.count("</body>"), 1)
        self.assertNotIn("<<script>", metin)
        self.assertEqual(self.al("index.html")[1], govde)

    def test_sinif_api_yok(self):
        with self.assertRaises(urllib.error.HTTPError) as h:
            self.al("api/v1/bilgi")
        self.assertEqual(h.exception.code, 404)

    def test_klasor_disina_cikilamaz(self):
        with self.assertRaises(urllib.error.HTTPError) as h:
            self.al("../../gunluk.txt")
        self.assertIn(h.exception.code, (403, 404))

    def test_acik_sayfa_sayaci(self):
        b = json.loads(self.al("afi-tek")[1])
        self.assertEqual(b["sistem"], tek.SISTEM)
        self.assertEqual(b["sayfa"], 0)
        self.al("afi-tek/nabiz?id=a")
        self.al("afi-tek/nabiz?id=b")
        self.assertEqual(self.app.acik_sayfa(), 2)
        self.assertTrue(self.app.sayfa_goruldu)
        self.al("afi-tek/kapandi?id=a")
        self.assertEqual(self.app.acik_sayfa(), 1)
        self.app.sayfalar["b"] -= tek.SAYFA_OMRU + 1        # uzun süre haber vermeyen sayfa kapanmış sayılır
        self.assertEqual(self.app.acik_sayfa(), 0)

    def test_calisan_programi_tanir(self):
        self.assertTrue(tek.bizim_mi(self.adres))
        self.assertFalse(tek.bizim_mi("http://127.0.0.1:9/"))

    def test_tarayici_yok_denebilir(self):
        self.assertIsNone(tek.tarayici_bul("yok"))
        self.assertEqual(tek.tarayici_bul("C:/x/msedge.exe"), "C:/x/msedge.exe")


class VeriKlasoruTesti(unittest.TestCase):
    def test_oncelik(self):
        k = tempfile.mkdtemp(prefix="afi-tek-")
        try:
            self.assertEqual(tek.veri_klasoru(os.path.join(k, "a")), os.path.join(k, "a"))
            eski = os.environ.get("AFI_KOD_VERI")
            os.environ["AFI_KOD_VERI"] = os.path.join(k, "b")
            try:
                self.assertEqual(tek.veri_klasoru(), os.path.join(k, "b"))
            finally:
                if eski is None:
                    del os.environ["AFI_KOD_VERI"]
                else:
                    os.environ["AFI_KOD_VERI"] = eski
            yol = tek.veri_klasoru()
            self.assertTrue(os.path.isdir(yol))
            tasinabilir = os.path.join(ortak.program_klasoru(), "afi-kod-veri")
            if not os.path.isdir(tasinabilir):
                self.assertTrue(yol.endswith("afikod"))
        finally:
            shutil.rmtree(k, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
