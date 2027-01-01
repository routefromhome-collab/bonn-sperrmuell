"""Диагностика: какие поля предлагает портал, когда номер дома не подошёл."""
import re
from .diag_probe import probe

for street, n in (("Welckerstr.", 1), ("Synagogenplatz", 1)):
    page = probe(street, n)[1]
    print("=====", street, len(page))
    for m in re.finditer(r"(?is)<select\b.*?</select>", page):
        opts = re.findall(r'(?is)<option[^>]*?(?:value="([^"]*)")?[^>]*>(.*?)</option>', m.group(0))
        print("SELECT", re.search(r"<select[^>]*>", m.group(0), re.I).group(0), len(opts), opts[:15])
    for tag in re.findall(r'(?is)<(?:input|button|a)\b[^>]*>', page):
        if 'type="hidden"' not in tag.lower():
            print(" ".join(tag.split())[:300])
    i = page.find("passende")
    print("HTML:", " ".join(page[i - 200:i + 2500].split()) if i > 0 else "")
