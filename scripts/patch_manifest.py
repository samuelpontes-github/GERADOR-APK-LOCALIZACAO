import glob
import xml.etree.ElementTree as ET

ANDROID_NS = "http://schemas.android.com/apk/res/android"
ET.register_namespace("android", ANDROID_NS)

manifests = glob.glob("build/flutter/android/app/src/main/AndroidManifest.xml") + glob.glob("**/AndroidManifest.xml", recursive=True)
manifests = [m for m in manifests if "src/main/AndroidManifest.xml" in m.replace("\\", "/")]

if not manifests:
    raise FileNotFoundError("AndroidManifest.xml não encontrado após flet build!")

manifest_path = manifests[0]
print("Atualizando:", manifest_path)

tree = ET.parse(manifest_path)
root = tree.getroot()
application = root.find("application")

target_activity = None
for act in application.findall("activity"):
    name = act.get(f"{{{ANDROID_NS}}}name", "")
    if "MainActivity" in name:
        target_activity = act
        break

if target_activity is None:
    raise RuntimeError("MainActivity não encontrada no AndroidManifest.xml")

target_activity.set(f"{{{ANDROID_NS}}}exported", "true")

def add_intent_filter(actions, categories, data_specs):
    inf = ET.SubElement(target_activity, "intent-filter")
    for a in actions:
        el = ET.SubElement(inf, "action")
        el.set(f"{{{ANDROID_NS}}}name", a)
    for c in categories:
        el = ET.SubElement(inf, "category")
        el.set(f"{{{ANDROID_NS}}}name", c)
    for d in data_specs:
        el = ET.SubElement(inf, "data")
        for k, v in d.items():
            el.set(f"{{{ANDROID_NS}}}{k}", v)

# 1. geo:latitude,longitude (ao tocar na localização enviada no WhatsApp)
add_intent_filter(
    ["android.intent.action.VIEW"],
    ["android.intent.category.DEFAULT", "android.intent.category.BROWSABLE"],
    [{"scheme": "geo"}]
)

# 2. Links http/https do Google Maps e Waze enviados no WhatsApp
for host, prefix in [
    ("maps.google.com", None),
    ("www.google.com", "/maps"),
    ("google.com", "/maps"),
    ("maps.app.goo.gl", None),
    ("goo.gl", "/maps"),
    ("waze.com", "/ul"),
    ("www.waze.com", "/ul"),
]:
    for scheme in ["http", "https"]:
        spec = {"scheme": scheme, "host": host}
        if prefix:
            spec["pathPrefix"] = prefix
        add_intent_filter(
            ["android.intent.action.VIEW"],
            ["android.intent.category.DEFAULT", "android.intent.category.BROWSABLE"],
            [spec]
        )

# 3. Menu Compartilhar do Android (ACTION_SEND text/plain)
add_intent_filter(
    ["android.intent.action.SEND"],
    ["android.intent.category.DEFAULT"],
    [{"mimeType": "text/plain"}]
)

tree.write(manifest_path, encoding="utf-8", xml_declaration=True)
print("Intent filters de localização e links adicionados com sucesso!")
