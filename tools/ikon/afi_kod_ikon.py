"""afi-kod.ico simgesini çizer (AFİ KOD tek başına programı için). Pillow gerekir.
Kullanım (isikcirobot_offline klasöründe, Komut İstemi; yönetici izni gerekmez):
    python tools/ikon/afi_kod_ikon.py
Çıktı: tools/ikon/afi-kod.ico ve afi-kod.png (sunucu yeşil, istemci mavi, AFİ KOD mor)."""
import os

from PIL import Image, ImageDraw

KOK = os.path.dirname(os.path.abspath(__file__))
MOR = (124, 77, 214)
LAMBA = (245, 165, 36)
MUREKKEP = (26, 34, 48)
BEYAZ = (255, 255, 255)


def ciz(boy=1024):
    k = boy / 256.0
    im = Image.new("RGBA", (boy, boy), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    def r(x0, y0, x1, y1):
        return (x0 * k, y0 * k, x1 * k, y1 * k)

    d.rounded_rectangle(r(12, 10, 246, 246), radius=44 * k, fill=MOR)
    d.rounded_rectangle(r(124, 58, 132, 86), radius=3 * k, fill=BEYAZ)            # anten
    d.ellipse(r(105, 22, 151, 68), fill=LAMBA)                                      # lamba
    d.rounded_rectangle(r(50, 82, 206, 196), radius=30 * k, fill=BEYAZ)            # kafa
    d.ellipse(r(83, 116, 111, 144), fill=MUREKKEP)                                  # gözler
    d.ellipse(r(145, 116, 173, 144), fill=MUREKKEP)
    d.arc(r(104, 142, 152, 178), 20, 160, fill=MUREKKEP, width=int(7 * k))          # gülümseme
    # alt kenarda iki blok parçası (blok kodlama)
    d.rounded_rectangle(r(60, 206, 122, 228), radius=6 * k, fill=LAMBA)
    d.rounded_rectangle(r(134, 206, 196, 228), radius=6 * k, fill=(255, 211, 107))
    return im


if __name__ == "__main__":
    buyuk = ciz().resize((256, 256), Image.LANCZOS)
    buyuk.save(os.path.join(KOK, "afi-kod.png"))
    buyuk.save(os.path.join(KOK, "afi-kod.ico"), sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("yazildi:", os.path.join(KOK, "afi-kod.ico"))
