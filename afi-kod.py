"""AFİ KOD tek başına: sınıf sunucusu olmadan tek bilgisayarda çalışır (ev, laboratuvar, USB).
Python ile çalıştırmak için bu klasörde Komut İstemi'nde:  python afi-kod.py
(Python kurmadan çalışan hali: afi-kod.exe; kurulum gerekmez, çift tıklamak yeter)"""
import sys

from afi_sinif.tek import calistir

if __name__ == "__main__":
    sys.exit(calistir())
