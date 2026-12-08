"""Feste Werte der Integration."""
DOMAIN = "govee_lokal"

CONF_GERAET = "geraet"          # Kennung der Lampe (sieht aus wie eine lange MAC-Adresse)
CONF_IP = "ip"
CONF_SKU = "sku"
CONF_API_KEY = "api_key"
CONF_AUSDUENNEN = "ausduennen"   # von Szenen mit gleicher Bewegung nur eine anbieten

PORT_SUCHE = 4001               # dorthin geht die Suche (Multicast)
PORT_ANTWORT = 4002             # dort antworten die Lampen
PORT_BEFEHL = 4003              # dort nehmen sie Befehle an
MULTICAST = "239.255.255.250"

TAKT_S = 10                     # so oft wird der Zustand lokal abgefragt
AUSFALL_NACH = 3                # so viele unbeantwortete Abfragen: Lampe gilt als nicht erreichbar
NACHFRAGE_S = 0.8               # so lange nach einem Befehl wird der Zustand nachgelesen
LISTEN_S = 6 * 3600             # so oft werden die Listen aus der Cloud erneuert (eigene Szenen, Schnappschuesse)
KATALOG_S = 7 * 86400           # so oft wird der Szenenkatalog erneuert

KATALOG_URL = "https://app2.govee.com/appsku/v1/light-effect-libraries?sku={sku}"
APP_VERSION = "6.5.02"
APP_KENNUNG = f"GoveeHome/{APP_VERSION} (com.ihoment.GoVeeSensor; build:2; iOS 16.5.0) Alamofire/5.6.4"
CLOUD_URL = "https://openapi.api.govee.com/router/api/v1"

PRAEFIX_MUSIK = "Musik: "
PRAEFIX_DIY = "Eigene: "
PRAEFIX_SCHNAPPSCHUSS = "Schnappschuss: "
