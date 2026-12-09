"""Interface languages. tr("English text") returns the text in the chosen language, or the English text
when no translation exists. The language is chosen at start-up (Settings > Appearance, then restart).

Translated: navigation, page titles, buttons, menus, statuses and section headings. Long explanations,
live notes and the activity log stay in English for now (see DEVELOPMENT_ROADMAP.md)."""

LANGUAGES = {"en": "English", "hi": "हिन्दी (Hindi)", "es": "Español (Spanish)"}

_lang = "en"

T = {
    "hi": {
        "Downloads": "डाउनलोड", "Connections": "कनेक्शन", "Insights": "इनसाइट्स", "Settings": "सेटिंग्स",
        "Multi-connection downloader": "कई कनेक्शन वाला डाउनलोडर", "TOTAL SPEED": "कुल स्पीड",
        "COMBINED SPEED": "मिली-जुली स्पीड",
        "Paste a download link, magnet link or .torrent address, then press Enter":
            "डाउनलोड लिंक, मैग्नेट लिंक या .torrent पता पेस्ट करें, फिर Enter दबाएँ",
        "Paste": "पेस्ट", "Open .torrent": ".torrent खोलें", "Download": "डाउनलोड करें", "Add many": "कई जोड़ें",
        "All": "सभी", "Active": "चालू", "Paused": "रुका हुआ", "Completed": "पूरा", "Failed": "विफल",
        "Scheduled": "समय-सारणी पर", "Pause all": "सब रोकें", "Resume all": "सब शुरू करें",
        "Clear completed": "पूरे हुए हटाएँ", "No downloads yet": "अभी कोई डाउनलोड नहीं",
        "Paste any link or magnet above. Every connected network is used together.":
            "ऊपर कोई भी लिंक या मैग्नेट पेस्ट करें। जुड़े हुए सभी नेटवर्क एक साथ इस्तेमाल होंगे।",
        "Slow mode": "धीमा मोड", "Full speed": "पूरी स्पीड", "Rescan": "फिर से खोजें",
        "Test all together": "सबको एक साथ जाँचें", "Test speed": "स्पीड जाँचें",
        "TOTAL LIVE THROUGHPUT": "कुल लाइव स्पीड", "Status": "स्थिति", "Network": "नेटवर्क",
        "IP address": "IP पता", "Gateway": "गेटवे", "Public IP": "पब्लिक IP", "Latency": "लेटेंसी",
        "Link speed": "लिंक स्पीड", "Jitter": "जिटर", "Packet loss": "पैकेट लॉस", "Uptime": "चालू समय",
        "Health": "हालत", "Queued": "कतार में", "Connecting": "जुड़ रहा है", "Downloading": "डाउनलोड हो रहा है",
        "Seeding": "शेयर हो रहा है", "Checking": "जाँच हो रही है", "Fetching metadata": "फ़ाइल सूची आ रही है",
        "Choose files": "फ़ाइलें चुनें", "WHAT'S HAPPENING NOW": "अभी क्या हो रहा है",
        "WHICH INTERNET IS DOWNLOADING": "कौन सा इंटरनेट डाउनलोड कर रहा है", "PIECES": "टुकड़े",
        "PIECES DOWNLOADING NOW": "अभी डाउनलोड हो रहे टुकड़े", "FILES  (untick to skip)": "फ़ाइलें (छोड़ने के लिए टिक हटाएँ)",
        "PEERS": "पीयर", "ACTIVITY": "गतिविधि", "Open": "खोलें", "Show in folder": "फ़ोल्डर में दिखाएँ",
        "Copy link": "लिंक कॉपी करें", "Replace link…": "लिंक बदलें…", "Remove from list": "सूची से हटाएँ",
        "Remove and delete file": "हटाएँ और फ़ाइल मिटाएँ", "Priority": "प्राथमिकता", "High": "ऊँची",
        "Normal": "सामान्य", "Low": "नीची", "Move to top": "सबसे ऊपर", "Move up": "ऊपर करें",
        "Move down": "नीचे करें", "Move to bottom": "सबसे नीचे", "Speed limit…": "स्पीड सीमा…",
        "Verify file (SHA-256)…": "फ़ाइल जाँचें (SHA-256)…", "Start now (ignore schedule)": "अभी शुरू करें",
        "Watch while downloading": "डाउनलोड के साथ देखें", "Re-check pieces": "टुकड़े फिर जाँचें",
        "Choose files…": "फ़ाइलें चुनें…", "When finished": "पूरा होने पर", "Do nothing": "कुछ नहीं",
        "Sleep": "स्लीप", "Shut down": "बंद करें", "Cancel": "रद्द करें", "Save": "सहेजें",
        "Network health": "नेटवर्क की हालत", "Why each connection is used": "हर कनेक्शन क्यों इस्तेमाल हो रहा है",
        "Suggestions": "सुझाव", "Events": "घटनाएँ", "Download history": "डाउनलोड इतिहास",
        "Export report": "रिपोर्ट सेव करें", "Routing strategy": "रूटिंग तरीका", "Speed boost": "स्पीड बढ़ाएँ",
        "Slow mode and schedule": "धीमा मोड और समय-सारणी", "Torrents": "टोरेंट", "General": "सामान्य",
        "Browser and links": "ब्राउज़र और लिंक", "Appearance and language": "रूप और भाषा", "Updates": "अपडेट",
        "Theme": "थीम", "Language": "भाषा", "Dark": "गहरा", "Light": "हल्का", "Show the guide": "गाइड दिखाएँ",
        "Check for updates": "अपडेट जाँचें", "Next": "आगे", "Back": "पीछे", "Skip": "छोड़ें", "Done": "हो गया",
        "Play": "चलाएँ", "Verified": "जाँचा गया", "Use": "इस्तेमाल", "Backup only": "सिर्फ़ बैकअप",
        "Maximum speed": "अधिकतम स्पीड", "Reliability first": "भरोसा पहले", "Save mobile data": "मोबाइल डेटा बचाएँ",
    },
    "es": {
        "Downloads": "Descargas", "Connections": "Conexiones", "Insights": "Análisis", "Settings": "Ajustes",
        "Multi-connection downloader": "Descargas con varias conexiones", "TOTAL SPEED": "VELOCIDAD TOTAL",
        "COMBINED SPEED": "VELOCIDAD COMBINADA",
        "Paste a download link, magnet link or .torrent address, then press Enter":
            "Pega un enlace de descarga, magnet o .torrent y pulsa Intro",
        "Paste": "Pegar", "Open .torrent": "Abrir .torrent", "Download": "Descargar", "Add many": "Añadir varios",
        "All": "Todo", "Active": "Activas", "Paused": "En pausa", "Completed": "Completadas", "Failed": "Fallidas",
        "Scheduled": "Programadas", "Pause all": "Pausar todo", "Resume all": "Reanudar todo",
        "Clear completed": "Quitar completadas", "No downloads yet": "Aún no hay descargas",
        "Paste any link or magnet above. Every connected network is used together.":
            "Pega un enlace o magnet arriba. Se usan todas las redes conectadas a la vez.",
        "Slow mode": "Modo lento", "Full speed": "Velocidad máxima", "Rescan": "Buscar de nuevo",
        "Test all together": "Probar todas juntas", "Test speed": "Probar velocidad",
        "TOTAL LIVE THROUGHPUT": "VELOCIDAD TOTAL EN VIVO", "Status": "Estado", "Network": "Red",
        "IP address": "Dirección IP", "Gateway": "Puerta de enlace", "Public IP": "IP pública", "Latency": "Latencia",
        "Link speed": "Velocidad del enlace", "Jitter": "Jitter", "Packet loss": "Pérdida de paquetes",
        "Uptime": "Tiempo activo", "Health": "Salud", "Queued": "En cola", "Connecting": "Conectando",
        "Downloading": "Descargando", "Seeding": "Compartiendo", "Checking": "Comprobando",
        "Fetching metadata": "Obteniendo lista", "Choose files": "Elegir archivos",
        "WHAT'S HAPPENING NOW": "QUÉ ESTÁ PASANDO", "WHICH INTERNET IS DOWNLOADING": "QUÉ CONEXIÓN DESCARGA",
        "PIECES": "PIEZAS", "PIECES DOWNLOADING NOW": "PIEZAS DESCARGÁNDOSE AHORA",
        "FILES  (untick to skip)": "ARCHIVOS (desmarca para omitir)", "PEERS": "PARES", "ACTIVITY": "ACTIVIDAD",
        "Open": "Abrir", "Show in folder": "Mostrar en carpeta", "Copy link": "Copiar enlace",
        "Replace link…": "Cambiar enlace…", "Remove from list": "Quitar de la lista",
        "Remove and delete file": "Quitar y borrar archivo", "Priority": "Prioridad", "High": "Alta",
        "Normal": "Normal", "Low": "Baja", "Move to top": "Al principio", "Move up": "Subir", "Move down": "Bajar",
        "Move to bottom": "Al final", "Speed limit…": "Límite de velocidad…",
        "Verify file (SHA-256)…": "Verificar archivo (SHA-256)…", "Start now (ignore schedule)": "Empezar ahora",
        "Watch while downloading": "Ver mientras descarga", "Re-check pieces": "Recomprobar piezas",
        "Choose files…": "Elegir archivos…", "When finished": "Al terminar", "Do nothing": "No hacer nada",
        "Sleep": "Suspender", "Shut down": "Apagar", "Cancel": "Cancelar", "Save": "Guardar",
        "Network health": "Salud de la red", "Why each connection is used": "Por qué se usa cada conexión",
        "Suggestions": "Sugerencias", "Events": "Eventos", "Download history": "Historial de descargas",
        "Export report": "Exportar informe", "Routing strategy": "Estrategia de rutas", "Speed boost": "Más velocidad",
        "Slow mode and schedule": "Modo lento y horario", "Torrents": "Torrents", "General": "General",
        "Browser and links": "Navegador y enlaces", "Appearance and language": "Apariencia e idioma",
        "Updates": "Actualizaciones", "Theme": "Tema", "Language": "Idioma", "Dark": "Oscuro", "Light": "Claro",
        "Show the guide": "Mostrar la guía", "Check for updates": "Buscar actualizaciones", "Next": "Siguiente",
        "Back": "Atrás", "Skip": "Saltar", "Done": "Listo", "Play": "Reproducir", "Verified": "Verificado",
        "Use": "Usar", "Backup only": "Solo respaldo", "Maximum speed": "Máxima velocidad",
        "Reliability first": "Fiabilidad primero", "Save mobile data": "Ahorrar datos móviles",
    },
}


def set_language(code):
    global _lang
    _lang = code if code in LANGUAGES else "en"


def language():
    return _lang


def tr(text):
    return T.get(_lang, {}).get(text, text)
