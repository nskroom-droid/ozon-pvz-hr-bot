#!/usr/bin/env python3
"""
Скрипт загрузки реальных адресов ПВЗ Ozon из OpenStreetMap (Overpass API)
для Свердловской области.

Использование: python3 fetch_pvz.py
Результат: обновлённый файл data/pvz_sverdlovsk.json
"""

import json
import urllib.request
import urllib.parse
import os
import time

OVERPASS_URL = "https://overpass-api.de/api/interpreter"

# Упрощённый запрос к Overpass API
OVERPASS_QUERY = """
[out:json][timeout:300];
area["name"="Свердловская область"]["admin_level"=4]->.searchArea;
(
  node["shop"="parcel_pickup"]["brand"~"Ozon",i](area.searchArea);
  way["shop"="parcel_pickup"]["brand"~"Ozon",i](area.searchArea);
);
out body center;
"""

def fetch_from_overpass(retries=3):
    """Получить данные ПВЗ из Overpass API с повторными попытками"""
    for attempt in range(retries):
        try:
            print(f"📡 Запрос к OpenStreetMap (попытка {attempt + 1}/{retries})...")
            
            data = urllib.parse.urlencode({"data": OVERPASS_QUERY}).encode("utf-8")
            req = urllib.request.Request(OVERPASS_URL, data=data)
            req.add_header("User-Agent", "OzonPVZHRBot/1.0")
            
            with urllib.request.urlopen(req, timeout=300) as resp:
                result = json.loads(resp.read().decode("utf-8"))
            
            return result.get("elements", [])
        except Exception as e:
            print(f"⚠️  Попытка {attempt + 1} не удалась: {e}")
            if attempt < retries - 1:
                print(f"   Ждём 5 секунд и пробуем снова...")
                time.sleep(5)
            else:
                raise


def extract_address(tags):
    """Извлечь адрес из тегов OSM"""
    street = tags.get("addr:street", "")
    housenumber = tags.get("addr:housenumber", "")
    city = tags.get("addr:city", "")
    
    if street and housenumber:
        return f"ул. {street}, {housenumber}", city
    elif tags.get("addr:full"):
        return tags["addr:full"], city
    elif tags.get("name"):
        return tags["name"], city
    return None, None


def process_elements(elements):
    """Обработать элементы OSM и создать список ПВЗ"""
    pvz_list = []
    seen = set()
    counter = 0
    
    for el in elements:
        lat = el.get("lat") or el.get("center", {}).get("lat")
        lon = el.get("lon") or el.get("center", {}).get("lon")
        tags = el.get("tags", {})
        
        if not lat or not lon:
            continue
        
        address, city = extract_address(tags)
        if not address:
            continue
        
        # Уникальность по координатам (округляем до 3 знаков)
        key = (round(lat, 3), round(lon, 3))
        if key in seen:
            continue
        seen.add(key)
        
        counter += 1
        pvz_list.append({
            "city": city or "Екатеринбург",
            "address": address,
            "lat": round(lat, 6),
            "lon": round(lon, 6),
            "ozon_code": f"PVZ-{counter:04d}"
        })
    
    return pvz_list


def main():
    print("🚀 Загрузка реальных ПВЗ Ozon из OpenStreetMap...")
    print()
    
    # Получаем данные из OSM
    try:
        elements = fetch_from_overpass(retries=3)
    except Exception as e:
        print(f"❌ Не удалось получить данные из OpenStreetMap: {e}")
        print()
        print("💡 Альтернатива: используйте данные из файла data/pvz_sverdlovsk.json")
        print("   (90+ точек, загружены ранее)")
        return
    
    print(f"✅ Найдено элементов в OSM: {len(elements)}")
    
    if not elements:
        print("⚠️  В OpenStreetMap не найдено ПВЗ Ozon для Свердловской области.")
        print("   Используйте данные из файла data/pvz_sverdlovsk.json")
        return
    
    # Обрабатываем
    pvz_list = process_elements(elements)
    print(f"✅ Уникальных ПВЗ с адресами: {len(pvz_list)}")
    
    if not pvz_list:
        print("⚠️  Не удалось извлечь адреса из найденных элементов.")
        print("   Используйте данные из файла data/pvz_sverdlovsk.json")
        return
    
    # Сортируем по городу, затем по адресу
    pvz_list.sort(key=lambda x: (x["city"], x["address"]))
    
    # Перенумеровываем
    for i, pvz in enumerate(pvz_list, 1):
        pvz["ozon_code"] = f"PVZ-{i:04d}"
    
    # Сохраняем
    output_path = os.path.join(os.path.dirname(__file__), "data", "pvz_sverdlovsk.json")
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(pvz_list, f, ensure_ascii=False, indent=2)
    
    print(f"✅ Сохранено в {output_path}")
    print()
    
    # Статистика по городам
    cities = {}
    for pvz in pvz_list:
        city = pvz["city"]
        cities[city] = cities.get(city, 0) + 1
    
    print("📊 Статистика по городам:")
    for city, count in sorted(cities.items(), key=lambda x: -x[1]):
        print(f"   {city}: {count} ПВЗ")
    
    print()
    print(f"💚 Всего: {len(pvz_list)} ПВЗ с реальными адресами")
    print()
    print("🔄 Теперь перезапустите бота: systemctl restart ozon-bot")


if __name__ == "__main__":
    main()
