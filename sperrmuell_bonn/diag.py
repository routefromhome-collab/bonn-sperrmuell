"""Диагностика: «найдено только одно другое место»."""
import re
from .diag_probe import probe

for street, n in (("Synagogenplatz", 1), ("Kuhgasse", 1)):
    page = probe(street, n)[1]
    print("=====", street)
    print("SELECTED:", re.findall(r'(?i)<option[^>]*selected[^>]*>[^<]*', page))
    for tag in re.findall(r'(?is)<input\b[^>]*>', page):
        if re.search(r'(?i)hausn|strasse|standort', tag):
            print(" ".join(tag.split()))
    i = page.find('Hausnummer"')
    i = page.find('id="Hausnummer') if i < 0 else i
    m = re.search(r'(?is)(<(?:span|label)[^>]*Hausnummer.{0,2500})', page)
    print("AREA:", " ".join(m.group(1).split()) if m else "")
