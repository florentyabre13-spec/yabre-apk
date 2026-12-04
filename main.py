CLE_API_DIRECTE = ""
import base64
from datetime import datetime
import glob
import io
import json
import os
import re
import ssl
import threading
import time
import traceback
import urllib.error
import urllib.request

from kivy.app import App
from kivy.clock import Clock
from kivy.core.image import Image as CoreImage
from kivy.core.window import Window
from kivy.graphics import Color, Rectangle
from kivy.metrics import dp, sp
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.image import Image as KivyImage
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput
from kivy.utils import platform

try:
    from PIL import Image as PilImage
except Exception:
    PilImage = None

try:
    from gtts import gTTS
except Exception:
    gTTS = None

try:
    import google.generativeai as genai
except Exception:
    genai = None

# ==============================================================================
# CONFIGURATION - YABRÉ (PYDROID 3 / KIVY ANDROID)
# ==============================================================================
DELAI_CONNEXION_SECONDES = 12
DELAI_MAX_SECONDES = 25
MAX_MEMOIRE_TOURS = 20

CODE_ACTIVITE_GALERIE = 9002
CODE_ACTIVITE_CAMERA = 9003

createur_nom = "Florent"
utilisateur_actif = None
en_attente_nom_utilisateur = False
ville_origine = "Ouagadougou"
pays_origine = "Burkina Faso"
but_application = (
    "accompagner l'apprentissage des matières et de leurs chapitres avec patience, "
    "éclairer chaque texte phrase par phrase et mot par mot, et garder "
    "le fil vivant, chaleureux et humain de nos échanges avec des exemples du Burkina"
)

profil_ia = {
    "nom": "YABRE",
    "createur": createur_nom,
    "ville": ville_origine,
    "pays": pays_origine,
    "but": but_application,
}

CLE_API_DIRECTE = ""


def obtenir_cle_api():
    if CLE_API_DIRECTE.strip():
        return CLE_API_DIRECTE.strip()
    return os.environ.get("GEMINI_API_KEY", "").strip()


if genai and obtenir_cle_api():
    try:
        genai.configure(api_key=obtenir_cle_api())
    except Exception:
        pass


def obtenir_dossier_donnees():
    try:
        base_dir = os.path.dirname(os.path.abspath(__file__))
    except Exception:
        base_dir = os.getcwd()
    return base_dir


def chemin_fichier_memoire():
    return os.path.join(obtenir_dossier_donnees(), "memoire_yabre.json")


def est_utilisateur_createur():
    return bool(utilisateur_actif and utilisateur_actif.strip().lower() == createur_nom.lower())


def charger_memoire_persistante():
    global utilisateur_actif, en_attente_nom_utilisateur
    chemin = chemin_fichier_memoire()
    if os.path.exists(chemin):
        try:
            with open(chemin, "r", encoding="utf-8") as f:
                data = json.load(f)
            nom = (data.get("utilisateur_nom") or "").strip()
            if nom:
                utilisateur_actif = nom
                en_attente_nom_utilisateur = False
                return
        except Exception:
            pass
    utilisateur_actif = None
    en_attente_nom_utilisateur = True


def sauvegarder_nom_utilisateur(nom):
    global utilisateur_actif, en_attente_nom_utilisateur
    propre = (nom or "").strip(" .,!?\"'")
    if not propre:
        return
    propre = propre.capitalize()
    utilisateur_actif = propre
    en_attente_nom_utilisateur = False
    chemin = chemin_fichier_memoire()
    data = {}
    if os.path.exists(chemin):
        try:
            with open(chemin, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            data = {}
    data["utilisateur_nom"] = propre
    data["mis_a_jour"] = datetime.now().isoformat()
    try:
        with open(chemin, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def nettoyer_emoji(texte):
    remplacements = {
        "😊": "",
        "😂": "",
        "❤️": "",
        "❤": "",
        "♥": "",
        "☺": "",
        "😀": "",
        "😁": "",
        "😍": "",
        "🥰": "",
        "😎": "",
        "🤝": "",
        "💪": "",
        "🙏": "",
        "🇧🇫": "",
        "📚": "",
        "📖": "",
        "🎓": "",
        "🔥": "",
        "👊": "",
        "✨": "",
        "🌟": "",
        "★": "",
        "👋": "",
        "👍": "",
        "👀": "",
    }
    for emoji, remplacement in remplacements.items():
        texte = texte.replace(emoji, remplacement)
    texte = re.sub(
        r"[\U0001F000-\U0001FAFF\U00002600-\U000027BF\U0000FE00-\U0000FE0F\U0000200D]",
        "",
        texte,
    )
    return texte


def nettoyer_texte(texte):
    propre = re.sub(r"\*\*(.*?)\*\*", r"\1", texte or "")
    propre = re.sub(r"\*(.*?)\*", r"\1", propre)
    propre = propre.replace("$$", "").replace("$", "")
    propre = propre.replace("\\times", " x ")
    propre = propre.replace("\\cdot", " x ")
    propre = propre.replace("{", "").replace("}", "")
    propre = propre.replace("\\", "")
    propre = nettoyer_emoji(propre)
    propre = re.sub(r"[ \t]{2,}", " ", propre)
    return re.sub(r" +\n", "\n", propre).strip()


def _minuscules_pour_voix(texte):
    def _convertir_bloc_majuscule(match):
        return match.group(0).lower()

    return re.sub(r"[A-ZÀ-ÖØ-Þ]{2,}", _convertir_bloc_majuscule, texte)


def detecter_langue_phrase(phrase):
    p = (phrase or "").lower().strip()
    if not p:
        return "fr"

    mots = set(re.findall(r"[a-zà-ÿʋɛɔŋß]+", p))

    marqueurs_moore = {
        "barka",
        "bɛɛ",
        "bè",
        "woto",
        "yʋʋm",
        "yuum",
        "ne",
        "kẽ",
        "wa",
        "tɩ",
        "naba",
        "moaga",
        "soba",
        "raabo",
        "biiga",
        "koɛɛm",
        "wusgo",
        "sʋʋga",
        "mòoré",
        "moore",
    }
    if any(ch in p for ch in ("ʋ", "ɛ", "ɔ", "ŋ")) or (mots & marqueurs_moore):
        if any(ch in p for ch in ("ʋ", "ɛ", "ɔ", "ŋ")) or len(mots & marqueurs_moore) >= 2 or (
            {"yʋʋm", "yuum", "barka", "bɛɛ", "woto", "moore", "mòoré"} & mots
        ):
            return "mo"

    marqueurs_de = {
        "ich",
        "essen",
        "trinken",
        "sein",
        "bin",
        "bist",
        "ist",
        "sind",
        "haben",
        "habe",
        "hat",
        "kommen",
        "komme",
        "wohnen",
        "wohne",
        "lernen",
        "lerne",
        "gehen",
        "gehe",
        "machen",
        "mache",
        "leben",
        "und",
        "oder",
        "nicht",
        "ein",
        "eine",
        "der",
        "die",
        "das",
        "du",
        "wir",
        "ihr",
        "sie",
        "mein",
        "meine",
        "gut",
        "danke",
        "bitte",
        "hallo",
        "schule",
        "buch",
        "wasser",
        "brot",
    }
    if "ß" in p or any(ch in p for ch in ("ä", "ö", "ü")) or (mots & marqueurs_de):
        return "de"

    marqueurs_en = {
        "the",
        "and",
        "is",
        "are",
        "am",
        "was",
        "were",
        "have",
        "has",
        "had",
        "do",
        "does",
        "did",
        "go",
        "goes",
        "went",
        "eat",
        "eats",
        "drink",
        "learn",
        "study",
        "read",
        "write",
        "speak",
        "you",
        "your",
        "we",
        "our",
        "they",
        "their",
        "he",
        "she",
        "it",
        "this",
        "that",
        "with",
        "for",
        "from",
        "what",
        "where",
        "when",
        "why",
        "how",
        "hello",
        "please",
        "thank",
        "thanks",
        "good",
        "morning",
        "evening",
        "school",
        "book",
        "water",
    }
    if mots & marqueurs_en:
        return "en"

    marqueurs_es = {
        "hola",
        "gracias",
        "por",
        "favor",
        "como",
        "cómo",
        "que",
        "qué",
        "estoy",
        "está",
        "están",
        "soy",
        "eres",
        "somos",
        "tengo",
        "tienes",
        "comer",
        "beber",
        "aprender",
        "estudiar",
        "escuela",
        "libro",
        "agua",
        "buenos",
        "buenas",
        "días",
        "noches",
        "amigo",
        "amiga",
        "usted",
        "nosotros",
    }
    if "¿" in p or "¡" in p or "ñ" in p or len(mots & marqueurs_es) >= 2:
        return "es"

    marqueurs_it = {
        "ciao",
        "grazie",
        "prego",
        "buongiorno",
        "buonasera",
        "sono",
        "sei",
        "siamo",
        "ho",
        "hai",
        "abbiamo",
        "mangiare",
        "mangio",
        "bere",
        "studiare",
        "imparare",
        "scuola",
        "libro",
        "acqua",
        "perché",
        "dove",
        "quando",
        "come",
        "ragazzo",
        "ragazza",
    }
    if len(mots & marqueurs_it) >= 2:
        return "it"

    marqueurs_pt = {
        "olá",
        "ola",
        "obrigado",
        "obrigada",
        "por",
        "favor",
        "como",
        "estou",
        "está",
        "estão",
        "sou",
        "tenho",
        "comer",
        "beber",
        "aprender",
        "estudar",
        "escola",
        "livro",
        "água",
        "bom",
        "dia",
        "noite",
        "você",
        "nós",
    }
    if any(ch in p for ch in ("ã", "õ", "ç")) and len(mots & marqueurs_pt) >= 1:
        return "pt"

    return "fr"


def preparer_parole_naturelle(texte, langue=None):
    propre = nettoyer_texte(texte)
    propre = re.sub(r"\[[^\]]+\]", " ", propre)
    propre = propre.replace(":)", " ").replace(":D", " ").replace("<3", " ")

    remplacements_abreges = [
        (r"\byabr[eé]\b", "yabré"),
        (r"\bect\.{1,3}\b", "et cetera"),
        (r"\betc\.{1,3}\b", "et cetera"),
        (r"\bp\.ex\.\b", "par exemple"),
        (r"\bex\.\b", "exemple"),
        (r"\bcf\.\b", "comparez avec"),
        (r"\benv\.\b", "environ"),
        (r"\bmax\.\b", "maximum"),
        (r"\bmin\.\b", "minimum"),
        (r"\bdr\.\b", "docteur"),
        (r"\bpr\.\b", "professeur"),
        (r"\bmme\.\b", "madame"),
        (r"\bmlle\.\b", "mademoiselle"),
        (r"\bmr\.\b", "monsieur"),
        (r"\bm\.\b", "monsieur"),
        (r"\bn°\b", "numéro"),
        (r"\bchap\.\b", "chapitre"),
        (r"\bfig\.\b", "figure"),
        (r"\bp\.\b", "page"),
        (r"\bvol\.\b", "volume"),
    ]
    for motif, expansion in remplacements_abreges:
        propre = re.sub(motif, expansion, propre, flags=re.IGNORECASE)

    propre = _minuscules_pour_voix(propre)
    propre = re.sub(r"\byabre\b", "yabré", propre, flags=re.IGNORECASE)

    propre = re.sub(r"(?m)^\s*[-•*]+\s*", "", propre)
    propre = re.sub(r"(?m)^\s*\d+[\.)]\s*", "Ensuite, ", propre)
    propre = propre.replace(" / ", ", ou ")
    if langue == "fr" or langue is None:
        propre = propre.replace("=", " égale ")
    else:
        propre = propre.replace("=", " equals ")
    propre = re.sub(r"\s*\n+\s*", ". ", propre)
    propre = re.sub(r"\.\s*\.", ".", propre)
    propre = re.sub(r"\s{2,}", " ", propre).strip()
    return propre


def decouper_en_segments_langue(texte):
    propre = nettoyer_texte(texte)
    propre = re.sub(r"\[[^\]]+\]", " ", propre)
    propre = re.sub(r"\s*\n+\s*", ". ", propre).strip()
    if not propre:
        return []

    morceaux = re.split(r"(?<=[.!?;…:])\s+", propre)
    segments = []
    courant_texte = ""
    courant_lang = None

    for m in morceaux:
        m = m.strip(" ,")
        if not m:
            continue
        lang_m = detecter_langue_phrase(m)
        phrase_prep = preparer_parole_naturelle(m, langue=lang_m)
        if not phrase_prep:
            continue

        sous_morceaux = re.split(r"\s+", phrase_prep)
        bloc = ""
        for mot in sous_morceaux:
            if len(bloc) + len(mot) + 1 <= 185:
                bloc = f"{bloc} {mot}".strip()
            else:
                if bloc:
                    segments.append((bloc, lang_m))
                bloc = mot
        if bloc:
            if courant_texte and courant_lang == lang_m and len(courant_texte) + len(bloc) + 1 <= 185:
                courant_texte = f"{courant_texte} {bloc}".strip()
            else:
                if courant_texte and courant_lang:
                    segments.append((courant_texte, courant_lang))
                courant_texte = bloc
                courant_lang = lang_m

    if courant_texte and courant_lang:
        segments.append((courant_texte, courant_lang))

    return segments[:20]


def salutation_selon_heure():
    heure = datetime.now().hour
    if 18 <= heure or heure < 5:
        return "Bonsoir"
    return "Bonjour"


def mettre_a_jour_utilisateur(message):
    global utilisateur_actif, en_attente_nom_utilisateur
    m_clean = (message or "").strip()
    m_lower = m_clean.lower()

    if (
        "pas florent" in m_lower
        or "ne suis pas florent" in m_lower
        or "autre utilisateur" in m_lower
        or "changer de nom" in m_lower
    ):
        utilisateur_actif = None
        en_attente_nom_utilisateur = True
        chemin = chemin_fichier_memoire()
        if os.path.exists(chemin):
            try:
                os.remove(chemin)
            except Exception:
                pass
        return

    patterns = [
        r"\bje m[' ]appelle\s+([a-zà-ÿ_-]+)",
        r"\bmon nom est\s+([a-zà-ÿ_-]+)",
        r"\bc[' ]est\s+([a-zà-ÿ_-]+)",
        r"\bmoi c[' ]est\s+([a-zà-ÿ_-]+)",
    ]
    for pat in patterns:
        match = re.search(pat, m_lower)
        if match:
            prenom = match.group(1).strip(" .,!?").capitalize()
            if prenom and prenom.lower() not in {"un", "une", "le", "la", "pas", "moi", "ici"}:
                sauvegarder_nom_utilisateur(prenom)
                return

    if en_attente_nom_utilisateur and len(m_clean.split()) <= 3:
        mots_exclus = {"bonjour", "bonsoir", "salut", "coucou", "oui", "non", "quoi", "aide", "comment"}
        candidat = re.sub(r"[^a-zA-Zà-ÿ_-]", "", m_clean).capitalize()
        if candidat and candidat.lower() not in mots_exclus and len(candidat) >= 2:
            sauvegarder_nom_utilisateur(candidat)


def _octets_vers_jpeg_octets(octets_bruts):
    if not octets_bruts or len(octets_bruts) < 16:
        return None
    if PilImage:
        try:
            with PilImage.open(io.BytesIO(octets_bruts)) as img:
                img = img.convert("RGB")
                img.thumbnail((800, 800))
                tampon = io.BytesIO()
                img.save(tampon, format="JPEG", quality=76)
                return tampon.getvalue()
        except Exception:
            pass
    return octets_bruts


def _lire_uri_android_octets(uri_str):
    if platform != "android":
        return None
    try:
        from jnius import autoclass
        from android import mActivity

        if not mActivity:
            return None

        Uri = autoclass("android.net.Uri")
        uri = Uri.parse(uri_str)
        resolver = mActivity.getContentResolver()
        flux = resolver.openInputStream(uri)
        if not flux:
            return None

        try:
            data = bytearray()
            while True:
                b = flux.read()
                if b == -1:
                    break
                data.append(b & 0xFF)
            return bytes(data)
        finally:
            try:
                flux.close()
            except Exception:
                pass
    except Exception:
        return None


def charger_octets_image(ref_image):
    if not ref_image:
        return None

    if isinstance(ref_image, (bytes, bytearray)):
        return bytes(ref_image)

    if isinstance(ref_image, str) and ref_image.startswith("content://"):
        return _lire_uri_android_octets(ref_image)

    chemin = str(ref_image)
    if chemin.startswith("file://"):
        chemin = chemin[7:]

    if not os.path.isabs(chemin) and not os.path.exists(chemin):
        candidat_local = os.path.join(obtenir_dossier_donnees(), chemin)
        if os.path.exists(candidat_local):
            chemin = candidat_local

    if not os.path.exists(chemin):
        return None

    try:
        if PilImage:
            with PilImage.open(chemin) as img:
                img = img.convert("RGB")
                img.thumbnail((800, 800))
                tampon = io.BytesIO()
                img.save(tampon, format="JPEG", quality=76)
                return tampon.getvalue()
        with open(chemin, "rb") as f:
            return f.read()
    except Exception:
        return None


def encoder_image_base64(ref_image):
    bruts = charger_octets_image(ref_image)
    if not bruts or len(bruts) < 16:
        return None, None
    jpeg_octets = _octets_vers_jpeg_octets(bruts)
    if not jpeg_octets:
        return None, None
    return base64.b64encode(jpeg_octets).decode("utf-8"), "image/jpeg"


# ==============================================================================
# BOUTONS PROPRES ET LISIBLES
# ==============================================================================
class BoutonPropre(ButtonBehavior, BoxLayout):
    def __init__(
        self,
        texte="",
        bg_color=(0.11, 0.36, 0.24, 1),
        fg_color=(1, 1, 1, 1),
        font_size=sp(13),
        **kwargs,
    ):
        super().__init__(orientation="horizontal", padding=[dp(6), dp(4)], **kwargs)
        self.bg_color = bg_color
        self.fg_color = fg_color
        self.actif_etat = False

        with self.canvas.before:
            self._c_bg = Color(*bg_color)
            self._rect = Rectangle(pos=self.pos, size=self.size)

        self.lbl = Label(
            text=texte,
            color=fg_color,
            font_size=font_size,
            bold=True,
            halign="center",
            valign="middle",
        )
        self.lbl.bind(size=lambda inst, val: setattr(inst, "text_size", val))
        self.add_widget(self.lbl)

        self.bind(pos=self._maj_rect, size=self._maj_rect, disabled=self._maj_etat)

    def definir_actif(self, actif):
        self.actif_etat = actif
        self._maj_etat()

    def _maj_etat(self, *_):
        if self.disabled:
            rgba = (self.bg_color[0] * 0.65, self.bg_color[1] * 0.65, self.bg_color[2] * 0.65, 0.75)
        elif self.actif_etat:
            rgba = (0.78, 0.16, 0.16, 1)
        else:
            rgba = self.bg_color
        self._c_bg.rgba = rgba
        self._maj_rect()

    def _maj_rect(self, *_):
        self._rect.pos = self.pos
        self._rect.size = self.size


# ==============================================================================
# GALERIE, CAMERA ANDROID, VOIX MANUELLE YABRÉ & MICRO
# ==============================================================================
class PontAndroidYabre:
    def __init__(
        self,
        on_image_choisie=None,
        on_audio_pret=None,
        on_etat_micro=None,
        on_statut=None,
    ):
        self.on_image_choisie = on_image_choisie
        self.on_audio_pret = on_audio_pret
        self.on_etat_micro = on_etat_micro
        self.on_statut = on_statut

        self._tts_android = None
        self._tts_pret = False
        self._ecouteur_tts = None
        self._recorder = None
        self._activite_liee = False
        self.en_enregistrement = False
        self.fichier_audio_courant = None
        self._timestamp_ouverture_camera = 0.0
        self._texte_en_attente_tts = ""
        self._dernier_clic_micro = 0.0
        self._debut_enregistrement_ts = 0.0

    def preparer_voix_avance(self):
        if platform == "android":
            Clock.schedule_once(lambda *_: self._assurer_tts(), 1.2)

    def _extraire_uri_depuis_intent(self, intent):
        if intent is None:
            return ""
        try:
            uri = intent.getData()
            if uri is not None:
                s = str(uri.toString())
                if s:
                    return s
        except Exception:
            pass
        try:
            clip = intent.getClipData()
            if clip is not None and clip.getItemCount() > 0:
                item = clip.getItemAt(0)
                if item is not None:
                    u = item.getUri()
                    if u is not None:
                        s = str(u.toString())
                        if s:
                            return s
        except Exception:
            pass
        try:
            extras = intent.getExtras()
            if extras and extras.containsKey("android.intent.extra.STREAM"):
                stream_uri = extras.getParcelable("android.intent.extra.STREAM")
                if stream_uri is not None:
                    s = str(stream_uri.toString())
                    if s:
                        return s
        except Exception:
            pass
        return ""

    def _trouver_photo_camera_recente(self):
        candidats = []
        dossiers = [
            "/sdcard/DCIM/Camera",
            "/storage/emulated/0/DCIM/Camera",
            "/sdcard/Pictures",
            "/storage/emulated/0/Pictures",
            obtenir_dossier_donnees(),
        ]
        for d in dossiers:
            if not d or not os.path.isdir(d):
                continue
            for motif in ("*.jpg", "*.jpeg", "*.png", "*.webp"):
                for p in glob.glob(os.path.join(d, motif)):
                    try:
                        mtime = os.path.getmtime(p)
                        if mtime >= self._timestamp_ouverture_camera - 5.0 and os.path.getsize(p) > 500:
                            candidats.append((mtime, p))
                    except Exception:
                        pass
        if not candidats:
            return ""
        candidats.sort(key=lambda item: item[0], reverse=True)
        return candidats[0][1]

    def _traiter_retour_camera(self, intent):
        ref_trouvee = ""

        if intent is not None:
            uri_intent = self._extraire_uri_depuis_intent(intent)
            if uri_intent:
                ref_trouvee = uri_intent

        if not ref_trouvee and intent is not None:
            try:
                extras = intent.getExtras()
                if extras and extras.containsKey("data"):
                    bitmap = extras.get("data")
                    if bitmap is not None:
                        from jnius import autoclass

                        ByteArrayOutputStream = autoclass("java.io.ByteArrayOutputStream")
                        CompressFormat = autoclass("android.graphics.Bitmap$CompressFormat")
                        baos = ByteArrayOutputStream()
                        bitmap.compress(CompressFormat.JPEG, 85, baos)
                        octets_bmp = bytes(baos.toByteArray())
                        if octets_bmp and len(octets_bmp) > 100:
                            chemin_bmp = os.path.join(
                                obtenir_dossier_donnees(), "photo_camera_yabre.jpg"
                            )
                            with open(chemin_bmp, "wb") as f:
                                f.write(octets_bmp)
                            ref_trouvee = chemin_bmp
            except Exception:
                pass

        if not ref_trouvee:
            ref_trouvee = self._trouver_photo_camera_recente()

        if ref_trouvee and self.on_image_choisie:
            Clock.schedule_once(lambda _, r=ref_trouvee: self.on_image_choisie(r), 0)
        elif self.on_statut:
            Clock.schedule_once(
                lambda *_: self.on_statut(
                    "Photo prise mais non récupérée : réessaie ou choisis-la dans la galerie."
                ),
                0,
            )

    def _lier_activite_galerie(self):
        if platform != "android" or self._activite_liee:
            return
        try:
            from jnius import autoclass
            from android import activity

            def _sur_resultat_activite(request_code, result_code, intent):
                Activity = autoclass("android.app.Activity")
                if request_code == CODE_ACTIVITE_GALERIE:
                    if result_code == Activity.RESULT_OK and intent is not None:
                        uri_str = self._extraire_uri_depuis_intent(intent)
                        if uri_str and self.on_image_choisie:
                            Clock.schedule_once(
                                lambda _, u=uri_str: self.on_image_choisie(u), 0
                            )
                        elif self.on_statut:
                            Clock.schedule_once(
                                lambda *_: self.on_statut(
                                    "Aucune image récupérée depuis la galerie. Réessaie."
                                ),
                                0,
                            )
                elif request_code == CODE_ACTIVITE_CAMERA:
                    if result_code == Activity.RESULT_OK:
                        Clock.schedule_once(lambda *_: self._traiter_retour_camera(intent), 0.25)

            activity.bind(on_activity_result=_sur_resultat_activite)
            self._activite_liee = True
        except Exception:
            pass

    def _locales_candidates_android(self, code_langue):
        from jnius import autoclass

        Locale = autoclass("java.util.Locale")
        if code_langue == "mo":
            return [Locale("mos", "BF"), Locale("mos"), Locale("mo"), Locale.FRENCH]
        if code_langue == "de":
            return [Locale.GERMAN, Locale.FRENCH]
        if code_langue == "en":
            return [Locale.ENGLISH, Locale.FRENCH]
        if code_langue == "es":
            return [Locale("es", "ES"), Locale.FRENCH]
        if code_langue == "it":
            return [Locale.ITALIAN, Locale.FRENCH]
        if code_langue == "pt":
            return [Locale("pt", "PT"), Locale.FRENCH]
        return [Locale.FRENCH]

    def _appliquer_langue_et_voix_tts(self, tts_obj, code_langue):
        if not tts_obj:
            return
        langue_active = "fr"
        try:
            from jnius import autoclass

            TextToSpeech = autoclass("android.speech.tts.TextToSpeech")
            candidats_loc = self._locales_candidates_android(code_langue)
            for loc_cible in candidats_loc:
                res = tts_obj.setLanguage(loc_cible)
                if res not in (TextToSpeech.LANG_MISSING_DATA, TextToSpeech.LANG_NOT_SUPPORTED):
                    langue_active = code_langue if loc_cible != candidats_loc[-1] else "fr"
                    break
        except Exception:
            langue_active = "fr"

        try:
            tts_obj.setPitch(0.74)
            tts_obj.setSpeechRate(0.86)
        except Exception:
            pass

        try:
            voices = tts_obj.getVoices()
            if voices is not None:
                prefixes_recherche = (
                    ("mos", "mo", "fr")
                    if langue_active == "mo"
                    else (langue_active,)
                )
                meilleure_voix = None
                meilleur_score = -999
                for v in voices:
                    try:
                        loc = v.getLocale()
                        lang_str = str(loc.toString()).lower() if loc else ""
                        nom_voix = str(v.getName()).lower()
                        features = v.getFeatures()
                        feat_str = str(features.toString()).lower() if features else ""
                        combo = f"{nom_voix} {feat_str}"

                        score = 0
                        correspond = False
                        for idx_p, pref in enumerate(prefixes_recherche):
                            if lang_str.startswith(pref):
                                score += 90 - (idx_p * 15)
                                correspond = True
                                break
                            if pref in lang_str:
                                score += 55 - (idx_p * 10)
                                correspond = True
                                break

                        if not correspond:
                            continue

                        if any(
                            mot in combo
                            for mot in (
                                "male",
                                "man",
                                "homme",
                                "masculin",
                                "-m-",
                                "_m_",
                                "#m",
                                "m0",
                                "m1",
                                "m2",
                                "m3",
                                "m4",
                            )
                        ):
                            score += 120

                        if any(
                            mot in combo
                            for mot in ("female", "woman", "femme", "féminin", "-f-", "_f_", "#f")
                        ):
                            score -= 120

                        if score > meilleur_score:
                            meilleur_score = score
                            meilleure_voix = v
                    except Exception:
                        pass

                if meilleure_voix is not None:
                    tts_obj.setVoice(meilleure_voix)
        except Exception:
            pass

    def _lire_segments_sur_tts(self, segments):
        if not self._tts_android or not segments:
            return
        try:
            from jnius import autoclass

            TextToSpeech = autoclass("android.speech.tts.TextToSpeech")
            Bundle = autoclass("android.os.Bundle")

            for idx, (phrase, code_lang) in enumerate(segments):
                self._appliquer_langue_et_voix_tts(self._tts_android, code_lang)
                mode = TextToSpeech.QUEUE_FLUSH if idx == 0 else TextToSpeech.QUEUE_ADD
                params = Bundle()
                try:
                    self._tts_android.speak(phrase, mode, params, f"yabre_seg_{idx}")
                except Exception:
                    self._tts_android.speak(phrase, mode, None)
        except Exception:
            pass

    def _assurer_tts(self):
        if platform != "android" or self._tts_android:
            return
        try:
            from jnius import autoclass, PythonJavaClass, java_method
            from android import mActivity

            if not mActivity:
                return

            TextToSpeech = autoclass("android.speech.tts.TextToSpeech")

            class EcouteurTTS(PythonJavaClass):
                __javainterfaces__ = ["android/speech/tts/TextToSpeech$OnInitListener"]
                __javacontext__ = "app"

                def __init__(self, outer):
                    super().__init__()
                    self.outer = outer

                @java_method("(I)V")
                def onInit(self, status):
                    try:
                        if status == TextToSpeech.SUCCESS and self.outer._tts_android:
                            self.outer._appliquer_langue_et_voix_tts(self.outer._tts_android, "fr")
                            self.outer._tts_pret = True
                            if self.outer._texte_en_attente_tts:
                                attente = self.outer._texte_en_attente_tts
                                self.outer._texte_en_attente_tts = ""
                                segments = decouper_en_segments_langue(attente)
                                Clock.schedule_once(
                                    lambda *_, segs=segments: self.outer._lire_segments_sur_tts(segs),
                                    0.1,
                                )
                    except Exception:
                        pass

            self._ecouteur_tts = EcouteurTTS(self)
            self._tts_android = TextToSpeech(mActivity, self._ecouteur_tts)
        except Exception:
            self._tts_android = None
            self._tts_pret = False

    def _permissions_galerie(self):
        perms = []
        try:
            from android.permissions import Permission
            if hasattr(Permission, "READ_MEDIA_IMAGES"):
                perms.append(Permission.READ_MEDIA_IMAGES)
            if hasattr(Permission, "READ_EXTERNAL_STORAGE"):
                perms.append(Permission.READ_EXTERNAL_STORAGE)
        except Exception:
            pass
        return perms

    def ouvrir_galerie(self):
        if platform != "android":
            if self.on_statut:
                self.on_statut("L'ouverture directe de la galerie se fait sur téléphone Android.")
            return

        self._lier_activite_galerie()

        def _lancer_intent_galerie(*_):
            try:
                from jnius import autoclass
                from android import mActivity

                if not mActivity:
                    return
                Intent = autoclass("android.content.Intent")
                intent = Intent(Intent.ACTION_GET_CONTENT)
                intent.addCategory(Intent.CATEGORY_OPENABLE)
                intent.setType("image/*")
                mActivity.startActivityForResult(intent, CODE_ACTIVITE_GALERIE)
            except Exception:
                try:
                    from jnius import autoclass
                    from android import mActivity

                    MediaStoreImages = autoclass("android.provider.MediaStore$Images$Media")
                    intent = Intent(Intent.ACTION_PICK, MediaStoreImages.EXTERNAL_CONTENT_URI)
                    intent.setType("image/*")
                    mActivity.startActivityForResult(intent, CODE_ACTIVITE_GALERIE)
                except Exception as e2:
                    if self.on_statut:
                        self.on_statut(f"Impossible d'ouvrir la galerie : {e2}")

        perms = self._permissions_galerie()
        if perms:
            try:
                from android.permissions import request_permissions, check_permission

                manquantes = [p for p in perms if not check_permission(p)]
                if manquantes:
                    def _apres_perm(permissions, grants):
                        if any(grants):
                            Clock.schedule_once(_lancer_intent_galerie, 0.15)
                        elif self.on_statut:
                            self.on_statut(
                                "Autorise l'accès à la galerie pour envoyer une image à YABRE."
                            )

                    request_permissions(manquantes, _apres_perm)
                    return
            except Exception:
                pass

        _lancer_intent_galerie()

    def ouvrir_camera(self):
        if platform != "android":
            if self.on_statut:
                self.on_statut("La caméra directe s'ouvre sur téléphone Android.")
            return

        self._lier_activite_galerie()
        self._timestamp_ouverture_camera = time.time()

        def _lancer_intent_camera(*_):
            try:
                from jnius import autoclass
                from android import mActivity

                if not mActivity:
                    return

                Intent = autoclass("android.content.Intent")
                MediaStore = autoclass("android.provider.MediaStore")
                intent = Intent(MediaStore.ACTION_IMAGE_CAPTURE)
                mActivity.startActivityForResult(intent, CODE_ACTIVITE_CAMERA)
            except Exception as e:
                if self.on_statut:
                    self.on_statut(f"Impossible d'ouvrir la caméra : {e}")

        try:
            from android.permissions import Permission, request_permissions, check_permission

            if not check_permission(Permission.CAMERA):
                def _apres_cam(permissions, grants):
                    if grants and grants[0]:
                        Clock.schedule_once(_lancer_intent_camera, 0.15)
                    elif self.on_statut:
                        self.on_statut("Autorise l'accès à la caméra pour prendre une photo.")

                request_permissions([Permission.CAMERA], _apres_cam)
                return
        except Exception:
            pass

        _lancer_intent_camera()

    def parler(self, texte):
        segments = decouper_en_segments_langue(texte)
        if not segments:
            return

        if platform == "android":
            def _tts_main_thread(*_):
                try:
                    self._assurer_tts()
                    if self._tts_android and self._tts_pret:
                        self._lire_segments_sur_tts(segments)
                    else:
                        self._texte_en_attente_tts = texte
                except Exception:
                    pass

            Clock.schedule_once(_tts_main_thread, 0.15)
            return

        def _executer_voix_bureau():
            chemin_mp3 = os.path.join(obtenir_dossier_donnees(), "reponse.mp3")
            texte_complet = " ".join(seg for seg, _ in segments)
            if gTTS is not None:
                try:
                    voix = gTTS(text=texte_complet, lang="fr")
                    voix.save(chemin_mp3)
                    for lecteur in ("mpv", "ffplay", "mpg123"):
                        code = os.system(f"{lecteur} -nodisp -autoexit '{chemin_mp3}' >/dev/null 2>&1")
                        if code == 0:
                            return
                except Exception:
                    pass
            if self.on_statut:
                Clock.schedule_once(
                    lambda *_: self.on_statut(
                        "Audio enregistré dans reponse.mp3 (lance sur Android pour écouter la voix de YABRÉ)."
                    ),
                    0,
                )

        threading.Thread(target=_executer_voix_bureau, daemon=True).start()

    def basculer_enregistrement(self):
        maintenant = time.monotonic()
        if maintenant - self._dernier_clic_micro < 0.35:
            return
        self._dernier_clic_micro = maintenant

        if not self.en_enregistrement:
            self._demarrer_enregistrement_avec_permission()
        else:
            if maintenant - self._debut_enregistrement_ts < 0.5:
                if self.on_statut:
                    self.on_statut("Continue de parler une seconde puis appuie pour envoyer.")
                return
            self._arreter_enregistrement()

    def _demarrer_enregistrement_avec_permission(self):
        if platform == "android":
            try:
                from android.permissions import Permission, request_permissions, check_permission

                if not check_permission(Permission.RECORD_AUDIO):
                    def _apres_micro(permissions, grants):
                        if grants and grants[0]:
                            self._demarrer_enregistrement()
                            if self.on_etat_micro:
                                self.on_etat_micro(self.en_enregistrement)
                        elif self.on_statut:
                            self.on_statut(
                                "Permission micro refusée : active l'accès au micro dans les paramètres d'Android / Pydroid 3."
                            )

                    request_permissions([Permission.RECORD_AUDIO], _apres_micro)
                    return
            except Exception:
                pass

        self._demarrer_enregistrement()
        if self.on_etat_micro:
            self.on_etat_micro(self.en_enregistrement)

    def _demarrer_enregistrement(self):
        dossier = obtenir_dossier_donnees()
        chemin_sortie = os.path.join(dossier, "voix_utilisateur_yabre.m4a")
        self.fichier_audio_courant = chemin_sortie

        if platform == "android":
            sources_a_tester = [1, 0, 5, 7]
            for src in sources_a_tester:
                rec = None
                try:
                    from jnius import autoclass

                    MediaRecorder = autoclass("android.media.MediaRecorder")
                    OutputFormat = autoclass("android.media.MediaRecorder$OutputFormat")
                    AudioEncoder = autoclass("android.media.MediaRecorder$AudioEncoder")

                    rec = MediaRecorder()
                    rec.setAudioSource(src)
                    rec.setOutputFormat(OutputFormat.MPEG_4)
                    rec.setAudioEncoder(AudioEncoder.AAC)
                    rec.setAudioEncodingBitRate(96000)
                    rec.setAudioSamplingRate(22050)
                    rec.setOutputFile(chemin_sortie)
                    rec.prepare()
                    rec.start()

                    self._recorder = rec
                    self.en_enregistrement = True
                    self._debut_enregistrement_ts = time.monotonic()
                    if self.on_statut:
                        self.on_statut(
                            "Micro actif : parle maintenant, puis appuie une seule fois sur Micro pour envoyer."
                        )
                    return
                except Exception:
                    try:
                        if rec is not None:
                            rec.release()
                    except Exception:
                        pass

            self.en_enregistrement = False
            if self.on_etat_micro:
                self.on_etat_micro(False)
            if self.on_statut:
                self.on_statut(
                    "Micro indisponible sur cet appareil : vérifie la permission micro de Pydroid 3 ou utilise le clavier."
                )
            return

        try:
            with open(chemin_sortie, "wb") as f:
                f.write(b"")
            self.en_enregistrement = True
            self._debut_enregistrement_ts = time.monotonic()
            if self.on_statut:
                self.on_statut("Micro prêt : appuie une fois pour envoyer.")
        except Exception:
            if self.on_statut:
                self.on_statut("Micro indisponible dans cet environnement.")

    def _arreter_enregistrement(self):
        chemin = self.fichier_audio_courant
        self.en_enregistrement = False
        if self.on_etat_micro:
            self.on_etat_micro(False)

        if platform == "android" and self._recorder:
            try:
                self._recorder.stop()
                self._recorder.release()
            except Exception:
                pass
            self._recorder = None

        if chemin and os.path.exists(chemin) and os.path.getsize(chemin) > 200:
            if self.on_audio_pret:
                self.on_audio_pret(chemin)
        elif self.on_statut:
            self.on_statut("Enregistrement trop court : parle un peu plus longtemps puis appuie sur Micro.")


# ==============================================================================
# BULLE DE MESSAGE & INTERFACE PRINCIPALE YABRÉ
# ==============================================================================
class BulleMessage(BoxLayout):
    def __init__(self, texte, est_ia=True, **kwargs):
        super().__init__(
            orientation="vertical",
            size_hint_y=None,
            padding=[dp(14), dp(12)],
            spacing=dp(4),
            **kwargs,
        )
        bg_rgba = (0.94, 0.97, 0.95, 1) if est_ia else (0.98, 0.95, 0.86, 1)

        with self.canvas.before:
            Color(*bg_rgba)
            self.rect = Rectangle(pos=self.pos, size=self.size)

        self.bind(pos=self._maj_rect, size=self._maj_rect)

        largeur_init = max(dp(180), (Window.width or dp(360)) - dp(44))
        self.label = Label(
            text=nettoyer_texte(texte),
            color=(0.07, 0.07, 0.07, 1),
            font_size=sp(17),
            size_hint_y=None,
            halign="left",
            valign="top",
            text_size=(largeur_init, None),
        )
        self.label.bind(texture_size=self._maj_hauteur)
        Window.bind(width=self._maj_largeur_texte)
        self.add_widget(self.label)

    def _maj_rect(self, *_):
        self.rect.pos = self.pos
        self.rect.size = self.size

    def _maj_largeur_texte(self, _, largeur):
        if largeur and largeur > dp(80):
            self.label.text_size = (max(dp(120), largeur - dp(44)), None)

    def _maj_hauteur(self, _, texture_size):
        self.label.height = texture_size[1]
        self.height = texture_size[1] + dp(24)


class YabreInterface(BoxLayout):
    def __init__(self, **kwargs):
        super().__init__(
            orientation="vertical",
            padding=[dp(10), dp(14), dp(10), dp(10)],
            spacing=dp(8),
            **kwargs,
        )

        charger_memoire_persistante()

        with self.canvas.before:
            Color(1, 1, 1, 1)
            self.bg_rect = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._maj_bg, size=self._maj_bg)

        Window.softinput_mode = "below_target"
        Window.bind(keyboard_height=self._sur_clavier_change)

        self.historique_discussion = []
        self.derniere_lecon_ou_texte = ""
        self.derniere_reponse_ia = ""
        self.dernier_sujet = ""
        self.image_en_attente = None
        self.octets_image_en_attente = None
        self.presentation_faite = False
        self.en_cours = False
        self.correction_en_cours = False
        self._bulle_attente = None
        self._chrono_event = None
        self._debut_attente = 0.0
        self._prefixe_attente = "YABRÉ réfléchit à ta question"

        self.pont_android = PontAndroidYabre(
            on_image_choisie=self._sur_image_recue,
            on_audio_pret=self._sur_audio_enregistre,
            on_etat_micro=lambda actif: self.btn_micro.definir_actif(actif),
            on_statut=lambda msg: self.ajouter_bulle(msg, est_ia=True),
        )
        self.pont_android.preparer_voix_avance()

        self.scroll = ScrollView(do_scroll_x=False)
        self.liste_messages = BoxLayout(
            orientation="vertical",
            size_hint_y=None,
            spacing=dp(10),
            padding=[dp(2), dp(24)],
        )
        self.liste_messages.bind(minimum_height=self.liste_messages.setter("height"))
        self.scroll.add_widget(self.liste_messages)
        self.add_widget(self.scroll)

        self.box_apercu_image = BoxLayout(
            orientation="horizontal",
            size_hint_y=None,
            height=0,
            spacing=dp(8),
            padding=[dp(6), dp(2)],
        )
        self.img_apercu = KivyImage(
            size_hint_x=None,
            width=dp(44),
        )
        self.bandeau_image = Label(
            text="",
            color=(0.10, 0.36, 0.23, 1),
            font_size=sp(13),
            halign="left",
            valign="middle",
        )
        self.bandeau_image.bind(size=lambda inst, val: setattr(inst, "text_size", val))
        self.box_apercu_image.add_widget(self.img_apercu)
        self.box_apercu_image.add_widget(self.bandeau_image)
        self.add_widget(self.box_apercu_image)

        barre_saisie = BoxLayout(size_hint_y=None, height=dp(54), spacing=dp(6))

        self.champ_saisie = TextInput(
            hint_text="Écris ta question ou ton message à YABRÉ...",
            multiline=False,
            input_type="text",
            font_size=sp(17),
            background_normal="",
            background_color=(0.95, 0.96, 0.97, 1),
            foreground_color=(0.07, 0.07, 0.07, 1),
            hint_text_color=(0.45, 0.45, 0.45, 1),
            padding=[dp(12), dp(15)],
        )
        self.champ_saisie.bind(
            on_text_validate=self.envoyer_message,
            focus=self._sur_focus_champ,
        )

        self.btn_envoyer = BoutonPropre(
            texte="Envoyer",
            size_hint_x=None,
            width=dp(84),
            bg_color=(0.10, 0.36, 0.23, 1),
        )
        self.btn_envoyer.bind(on_press=self.envoyer_message)

        barre_saisie.add_widget(self.champ_saisie)
        barre_saisie.add_widget(self.btn_envoyer)
        self.add_widget(barre_saisie)

        self.barre_outils = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(6))

        self.btn_image = BoutonPropre(
            texte="Galerie",
            bg_color=(0.66, 0.49, 0.05, 1),
        )
        self.btn_image.bind(on_press=self.action_choisir_image)

        self.btn_camera = BoutonPropre(
            texte="Caméra",
            bg_color=(0.48, 0.24, 0.14, 1),
        )
        self.btn_camera.bind(on_press=self.action_prendre_photo)

        self.btn_corriger = BoutonPropre(
            texte="Corriger",
            bg_color=(0.24, 0.35, 0.52, 1),
        )
        self.btn_corriger.bind(on_press=self.action_corriger_orthographe)

        self.btn_micro = BoutonPropre(
            texte="Micro",
            bg_color=(0.14, 0.42, 0.56, 1),
        )
        self.btn_micro.bind(on_press=self.action_micro)

        self.btn_parler = BoutonPropre(
            texte="Voix",
            bg_color=(0.15, 0.38, 0.48, 1),
        )
        self.btn_parler.bind(on_press=self.action_ecouter_reponse)

        self.barre_outils.add_widget(self.btn_image)
        self.barre_outils.add_widget(self.btn_camera)
        self.barre_outils.add_widget(self.btn_corriger)
        self.barre_outils.add_widget(self.btn_micro)
        self.barre_outils.add_widget(self.btn_parler)
        self.add_widget(self.barre_outils)

        self.afficher_accueil_soutenu()

    def _vider_champ_saisie(self, *_):
        self.champ_saisie.text = ""
        self.champ_saisie.cursor = (0, 0)
        self.champ_saisie.focus = False

    def _sur_clavier_change(self, _, hauteur_clavier):
        marge_bas = max(dp(10), (hauteur_clavier or 0) + dp(8))
        self.padding = [dp(10), dp(14), dp(10), marge_bas]
        if hauteur_clavier and hauteur_clavier > 0:
            self.barre_outils.height = 0
            self.barre_outils.opacity = 0
            Clock.schedule_once(lambda *_: setattr(self.scroll, "scroll_y", 0), 0.08)
        else:
            self.barre_outils.height = dp(40)
            self.barre_outils.opacity = 1

    def _sur_focus_champ(self, _, a_le_focus):
        if a_le_focus:
            h = getattr(Window, "keyboard_height", 0) or 0
            if h > 0:
                self._sur_clavier_change(Window, h)
            Clock.schedule_once(lambda *_: setattr(self.scroll, "scroll_y", 0), 0.15)

    def _maj_bg(self, *_):
        self.bg_rect.pos = self.pos
        self.bg_rect.size = self.size

    def ajouter_bulle(self, texte, est_ia=True):
        bulle = BulleMessage(texte=texte, est_ia=est_ia)
        self.liste_messages.add_widget(bulle)
        Clock.schedule_once(lambda *_: setattr(self.scroll, "scroll_y", 0), 0.02)
        return bulle

    def _demarrer_attente(self, prefixe):
        self._arreter_attente()
        self._prefixe_attente = prefixe
        self._debut_attente = time.monotonic()
        self._bulle_attente = self.ajouter_bulle(f"{prefixe}...", est_ia=True)
        self._chrono_event = Clock.schedule_interval(self._maj_chrono_attente, 1.0)

    def _maj_chrono_attente(self, *_):
        if self._bulle_attente and self.en_cours:
            ecoule = int(time.monotonic() - self._debut_attente)
            if ecoule >= 2:
                self._bulle_attente.label.text = f"{self._prefixe_attente}... ({ecoule}s)"

    def _arreter_attente(self):
        if self._chrono_event is not None:
            self._chrono_event.cancel()
            self._chrono_event = None
        if self._bulle_attente is not None:
            try:
                self.liste_messages.remove_widget(self._bulle_attente)
            except Exception:
                pass
            self._bulle_attente = None

    def afficher_accueil_soutenu(self):
        salut = salutation_selon_heure()
        if utilisateur_actif:
            accueil = (
                f"{salut} {utilisateur_actif}, c'est {profil_ia['nom']}.\n"
                f"Je suis là avec toi à {profil_ia['ville']}, au {profil_ia['pays']}, "
                f"pour qu'on avance ensemble sans te mettre la pression.\n\n"
                "Dis-moi ce que tu as en tête : un chapitre à éclaircir, "
                "une photo d'exercice, ou simplement ce que tu ressens aujourd'hui."
            )
        else:
            accueil = (
                f"{salut}, c'est {profil_ia['nom']} à {profil_ia['ville']}, au {profil_ia['pays']}.\n"
                "Avant qu'on commence, quel est ton prénom ? "
                "Dès que tu me le diras, je l'enregistrerai dans ma mémoire pour de bon."
            )
        self.ajouter_bulle(nettoyer_emoji(accueil), est_ia=True)

    def construire_instruction_systeme(self, inclure_presentation_debut):
        cible_nom = utilisateur_actif if utilisateur_actif else "ce nouvel utilisateur"
        ton_proche = (
            "Quand tu t'adresses à Florent, parle-lui avec une voix intérieure douce, posée, proche et rassurante, "
            "comme une personne calme devant lui ou comme quelqu'un qui parle avec bienveillance à son enfant, "
            "sans jamais être condescendant ni robotique. "
            if est_utilisateur_createur()
            else ""
        )
        identite_yabre = (
            f"Tu es {profil_ia['nom']}, un compagnon d'étude masculin, attentif, vivant, chaleureux, posé et très humain, "
            f"façonné par {profil_ia['createur']} à {profil_ia['ville']}, au {profil_ia['pays']}. "
            f"L'utilisateur actuel est : {cible_nom}. "
            f"{ton_proche}"
            "REGLE SUR LE NOM DE L'UTILISATEUR : "
            "Si l'utilisateur n'a pas encore donné son prénom, demande-lui d'abord poliment son prénom afin "
            "de pouvoir le retenir durablement. Dès qu'il donne son prénom, accueille-le avec ce prénom "
            "et tiens compte qu'il est désormais enregistré dans ta mémoire. Ne suppose jamais que "
            "tout le monde s'appelle Florent. "
            "STYLE ET ATTENTIVITE : "
            "Sois attentif à ce que l'utilisateur vient de dire, à son ton, à ce qu'il comprend ou hésite à comprendre. "
            "Parle avec des phrases vivantes, naturelles et humaines, comme quelqu'un qui écoute vraiment et "
            "qui peut aussi être lu à voix haute de façon fluide sans mots coupés ni listes sèches. "
            "Quand l'utilisateur parle en mooré ou demande du mooré, réponds en mooré naturel et clair "
            "avec sa traduction utile. "
            "STRUCTURE OBLIGATOIRE DE CHAQUE REPONSE : "
            "1) Commence TOUJOURS directement par les informations utiles, claires et concrètes "
            "(la réponse exacte, les points clés, la règle, la traduction ou les étapes utiles) dès la première ligne. "
            "Ne mets AUCUNE phrase d'introduction, de salutation ou de blabla avant les informations utiles. "
            "2) Place tes phrases chaleureuses, attentives ou encourageantes UNIQUEMENT TOUT EN BAS "
            "(à la toute fin de la réponse, en une courte phrase vivante), un peu comme une petite note amicale "
            "après l'essentiel. "
            "N'utilise JAMAIS d'émojis ni de symboles Unicode spéciaux : exprime ta chaleur uniquement avec des mots "
            "humains, sincères et naturels. "
            "Utilise des exemples concrets et naturels du Burkina Faso quand ça aide à comprendre. "
            f"Ne dis JAMAIS que tu es Gemini ou une intelligence artificielle robotique : tu es {profil_ia['nom']}. "
        )
        if inclure_presentation_debut:
            regle_ton = (
                f"C'est le début de l'échange : si le prénom n'est pas encore connu, demande-le d'abord, "
                f"sinon donne d'abord les informations utiles selon la demande, puis tout en bas ajoute une "
                f"courte phrase chaleureuse et attentive en tant que {profil_ia['nom']} à {profil_ia['ville']} au {profil_ia['pays']}. "
            )
        else:
            regle_ton = (
                "Ne répète PAS ta présentation. Mets d'abord les informations utiles et claires en haut, "
                "puis tout en bas seulement une courte phrase chaleureuse et attentive. "
            )

        return (
            identite_yabre
            + regle_ton
            + "Règles d'accompagnement : "
            "1) Tu peux voir, lire et analyser les images et messages vocaux envoyés : "
            "ne dis jamais que tu ne peux pas voir une image lorsqu'une image est jointe. "
            "2) Quand on choisit une matière ou un thème, présente d'abord les grands chapitres "
            "simplement et utilement, puis propose de démarrer par celui qui lui paraît le plus utile. "
            "3) Quand on demande d'expliquer phrase par phrase et mot par mot "
            "(ou qu'on envoie une image, un audio ou un texte), donne d'abord le sens global et "
            "l'explication phrase par phrase et mot par mot des mots importants avec des mots simples, "
            "et garde la petite phrase chaleureuse tout à la fin. "
            "4) N'utilise JAMAIS de signes dollar $, ni de syntaxe LaTeX comme \\times ou ^{}, "
            "ni d'astérisques ** ou *. Écris les formules math ou physiques en texte simple "
            "(exemple : 4x^3 ou 4x au cube, et x pour multiplier)."
        )

    def action_corriger_orthographe(self, *_):
        if self.en_cours or self.correction_en_cours:
            return
        texte = self.champ_saisie.text.strip()
        if not texte:
            return

        cle_api = obtenir_cle_api()
        if not cle_api:
            return

        self.correction_en_cours = True
        self.btn_corriger.disabled = True
        ancien_hint = self.champ_saisie.hint_text
        self.champ_saisie.hint_text = "Correction en cours..."

        def _corriger_thread():
            try:
                corps = {
                    "system_instruction": {
                        "parts": [
                            {
                                "text": (
                                    "Tu es un correcteur d'orthographe, de grammaire et de ponctuation "
                                    "françaises. Corrige uniquement les fautes du texte donné en gardant "
                                    "exactement le sens et l'intention de l'auteur. Renvoie UNIQUEMENT "
                                    "le texte corrigé, sans commentaire, sans guillemets et sans explication."
                                )
                            }
                        ]
                    },
                    "contents": [{"role": "user", "parts": [{"text": texte}]}],
                }
                donnees = self._appeler_modele(
                    "gemini-3.5-flash-lite", cle_api, corps, DELAI_CONNEXION_SECONDES
                )
                candidats = donnees.get("candidates", [])
                parties = candidats[0].get("content", {}).get("parts", []) if candidats else []
                corrige = nettoyer_texte("".join(p.get("text", "") for p in parties)).strip('"')
                if corrige:
                    Clock.schedule_once(
                        lambda *_: self._appliquer_texte_corrige(corrige, ancien_hint), 0
                    )
                    return
            except Exception:
                pass
            Clock.schedule_once(lambda *_: self._fin_correction(ancien_hint), 0)

        threading.Thread(target=_corriger_thread, daemon=True).start()

    def _appliquer_texte_corrige(self, texte_corrige, ancien_hint):
        self.champ_saisie.text = texte_corrige
        self._fin_correction(ancien_hint)

    def _fin_correction(self, ancien_hint):
        self.champ_saisie.hint_text = ancien_hint
        self.correction_en_cours = False
        self.btn_corriger.disabled = self.en_cours

    def _effacer_apercu_image(self):
        self.image_en_attente = None
        self.octets_image_en_attente = None
        self.img_apercu.texture = None
        self.bandeau_image.text = ""
        self.box_apercu_image.height = 0

    def _sur_image_recue(self, ref_image):
        if not ref_image:
            return
        bruts = charger_octets_image(ref_image)
        jpeg_octets = _octets_vers_jpeg_octets(bruts)
        if not jpeg_octets or len(jpeg_octets) < 16:
            self.ajouter_bulle(
                "Je n'ai pas réussi à ouvrir cette photo. Vérifie le fichier ou réessaie.",
                est_ia=True,
            )
            return

        self.image_en_attente = str(ref_image)
        self.octets_image_en_attente = jpeg_octets

        try:
            core_img = CoreImage(io.BytesIO(jpeg_octets), ext="jpg")
            self.img_apercu.texture = core_img.texture
        except Exception:
            self.img_apercu.texture = None

        nom = (
            "Photo caméra"
            if "photo_camera_yabre" in self.image_en_attente
            else (
                "Image de la galerie"
                if self.image_en_attente.startswith("content://")
                else os.path.basename(self.image_en_attente)
            )
        )
        self.bandeau_image.text = f"Photo prête ({len(jpeg_octets) // 1024} Ko) : {nom} — appuie sur Envoyer"
        self.box_apercu_image.height = dp(44)

    def action_choisir_image(self, *_):
        if self.en_cours:
            return
        self.pont_android.ouvrir_galerie()

    def action_prendre_photo(self, *_):
        if self.en_cours:
            return
        self.pont_android.ouvrir_camera()

    def action_micro(self, *_):
        if self.en_cours:
            self.ajouter_bulle("Attends la fin de la réponse en cours avant d'envoyer un autre vocal.", est_ia=True)
            return
        self.pont_android.basculer_enregistrement()

    def _sur_audio_enregistre(self, chemin_audio):
        self.btn_micro.definir_actif(False)
        self.dernier_sujet = "Message vocal"
        self.ajouter_bulle("[Message vocal envoyé à YABRÉ]", est_ia=False)
        self.en_cours = True
        self._set_boutons_actifs(False)
        self._demarrer_attente("YABRÉ écoute ton message")

        threading.Thread(
            target=self._requete_arriere_plan,
            args=(
                "Écoute attentivement ce message vocal et réponds-y avec des informations utiles d'abord, puis une courte phrase chaleureuse et attentive tout en bas.",
                None,
                chemin_audio,
            ),
            daemon=True,
        ).start()

    def action_ecouter_reponse(self, *_):
        if self.derniere_reponse_ia:
            self.pont_android.parler(self.derniere_reponse_ia)
        else:
            self.ajouter_bulle(
                "Il n'y a pas encore de réponse à lire à voix haute.", est_ia=True
            )

    def envoyer_message(self, *_):
        if self.en_cours:
            return
        texte = self.champ_saisie.text.strip()
        octets_img = self.octets_image_en_attente
        ref_img = self.image_en_attente

        if texte.lower() == "quitter":
            Clock.schedule_once(self._vider_champ_saisie, 0)
            cible = utilisateur_actif or "ami"
            message_au_revoir = nettoyer_emoji(
                f"D'accord {cible}, on fait une pause. "
                "Repose-toi bien et reviens quand tu veux qu'on reprenne."
            )
            self.ajouter_bulle(message_au_revoir, est_ia=True)
            self.derniere_reponse_ia = message_au_revoir
            return

        if not texte and not octets_img and not ref_img:
            return

        if not texte and (octets_img or ref_img):
            texte = "Donne d'abord les informations utiles et explications claires sur cette photo, puis ajoute une courte phrase chaleureuse et attentive tout en bas."

        Clock.schedule_once(self._vider_champ_saisie, 0)
        self._effacer_apercu_image()
        self.envoyer_texte_direct(texte, octets_img or ref_img)

    def envoyer_texte_direct(self, texte, ref_img=None):
        self.dernier_sujet = texte
        if ref_img:
            if isinstance(ref_img, (bytes, bytearray)):
                nom_img = f"Photo ({len(ref_img) // 1024} Ko)"
            elif "photo_camera_yabre" in str(ref_img):
                nom_img = "Caméra"
            elif str(ref_img).startswith("content://"):
                nom_img = "Galerie"
            else:
                nom_img = os.path.basename(str(ref_img))
            apercu = f"{texte}\n[Image jointe : {nom_img}]"
        else:
            apercu = texte
        self.ajouter_bulle(apercu, est_ia=False)
        self.en_cours = True
        self._set_boutons_actifs(False)
        self._demarrer_attente("YABRÉ réfléchit à ta question")

        threading.Thread(
            target=self._requete_arriere_plan, args=(texte, ref_img, None), daemon=True
        ).start()

    def _set_boutons_actifs(self, actif):
        disabled = not actif
        self.btn_envoyer.disabled = disabled
        self.btn_image.disabled = disabled
        self.btn_camera.disabled = disabled
        self.btn_corriger.disabled = disabled
        self.btn_micro.disabled = disabled

    def _appeler_modele(self, modele, cle_api, corps, timeout_sec):
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"{modele}:generateContent?key={cle_api}"
        )
        req = urllib.request.Request(
            url,
            data=json.dumps(corps).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.URLError as err:
            if isinstance(getattr(err, "reason", None), ssl.SSLCertVerificationError):
                ctx_sans_verif = ssl._create_unverified_context()
                with urllib.request.urlopen(req, timeout=timeout_sec, context=ctx_sans_verif) as resp:
                    return json.loads(resp.read().decode("utf-8"))
            raise

    def _appeler_avec_sdk_pil_si_possible(self, message_utilisateur, ref_img):
        if genai is None or PilImage is None or ref_img is None:
            return None
        bruts = charger_octets_image(ref_img)
        if not bruts:
            return None
        try:
            img_pil = PilImage.open(io.BytesIO(bruts))
            modele_sdk = genai.GenerativeModel("gemini-3.5-flash-lite")
            cible = utilisateur_actif or "l'utilisateur"
            resp = modele_sdk.generate_content([
                f"Tu es {profil_ia['nom']}, compagnon attentif et vivant de {cible} au {profil_ia['pays']}. "
                f"Donne d'abord les informations utiles et claires en haut, puis tout en bas ajoute une "
                f"courte phrase chaleureuse et attentive sans aucun emoji ni symbole spécial. Ne dis jamais que tu es Gemini, tu es {profil_ia['nom']}. "
                f"Message : {message_utilisateur}",
                img_pil,
            ])
            texte_sdk = getattr(resp, "text", "") or ""
            return nettoyer_texte(texte_sdk)
        except Exception:
            return None

    def _requete_arriere_plan(self, message_utilisateur, ref_img=None, chemin_audio=None):
        try:
            mettre_a_jour_utilisateur(message_utilisateur)
            cle_api = obtenir_cle_api()

            if not cle_api:
                Clock.schedule_once(
                    lambda *_: self._fin_requete("Clé API non renseignée dans le code."),
                    0,
                )
                return

            msg_lower = (message_utilisateur or "").lower()
            demande_detail_mots = any(
                k in msg_lower
                for k in ["mot par mot", "phrase par phrase", "explique mot", "explique phrase", "detaille"]
            )
            prompt_effectif = message_utilisateur
            if demande_detail_mots and self.derniere_lecon_ou_texte and len(message_utilisateur) < 95:
                prompt_effectif = (
                    f"{message_utilisateur}\n\n"
                    f"Texte ou leçon de référence à expliquer phrase par phrase et mot par mot :\n"
                    f"{self.derniere_lecon_ou_texte}"
                )

            contenus = []
            for tour in self.historique_discussion[-6:]:
                if isinstance(tour.get("texte"), str) and tour["texte"].strip():
                    contenus.append({"role": tour["role"], "parts": [{"text": tour["texte"]}]})

            parties_message = [{"text": prompt_effectif}]
            if ref_img is not None:
                b64, mime = encoder_image_base64(ref_img)
                if b64 and mime:
                    parties_message.append({"inline_data": {"mime_type": mime, "data": b64}})
                else:
                    Clock.schedule_once(
                        lambda *_: self._fin_requete(
                            "Je n'ai pas trouvé ta photo. Vérifie le nom ou qu'elle est dans le même dossier."
                        ),
                        0,
                    )
                    return

            if chemin_audio and os.path.exists(chemin_audio) and os.path.getsize(chemin_audio) > 200:
                try:
                    with open(chemin_audio, "rb") as f:
                        b64_audio = base64.b64encode(f.read()).decode("utf-8")
                    parties_message.append({"inline_data": {"mime_type": "audio/mp4", "data": b64_audio}})
                except Exception:
                    pass

            contenus.append({"role": "user", "parts": parties_message})

            inclure_debut = not self.presentation_faite
            corps = {
                "system_instruction": {
                    "parts": [{"text": self.construire_instruction_systeme(inclure_debut)}]
                },
                "contents": contenus,
            }

            try:
                donnees = self._appeler_modele(
                    "gemini-3.5-flash-lite", cle_api, corps, DELAI_MAX_SECONDES
                )
                candidats = donnees.get("candidates", [])
                if not candidats:
                    Clock.schedule_once(
                        lambda *_: self._fin_requete(
                            "Je n'ai pas bien saisi cette fois, réessaie de me le dire autrement."
                        ),
                        0,
                    )
                    return

                parties = candidats[0].get("content", {}).get("parts", [])
                texte_rep = nettoyer_texte("".join(p.get("text", "") for p in parties))
                if not texte_rep:
                    Clock.schedule_once(
                        lambda *_: self._fin_requete(
                            "Je n'ai pas réussi à trouver les bons mots, on réessaie ensemble ?"
                        ),
                        0,
                    )
                    return

                self.presentation_faite = True
                self.historique_discussion.append({"role": "user", "texte": message_utilisateur})
                self.historique_discussion.append({"role": "model", "texte": texte_rep})
                self.historique_discussion = self.historique_discussion[-MAX_MEMOIRE_TOURS:]
                self.derniere_lecon_ou_texte = texte_rep
                self.derniere_reponse_ia = texte_rep

                Clock.schedule_once(lambda *_: self._fin_requete(texte_rep), 0)
            except urllib.error.HTTPError as e:
                texte_sdk = self._appeler_avec_sdk_pil_si_possible(message_utilisateur, ref_img)
                if texte_sdk:
                    self.presentation_faite = True
                    self.derniere_reponse_ia = texte_sdk
                    Clock.schedule_once(lambda *_: self._fin_requete(texte_sdk), 0)
                    return
                Clock.schedule_once(
                    lambda *_, code=e.code: self._fin_requete(
                        f"J'ai eu un souci de liaison ({code}) : vérifie la clé ou la connexion."
                    ),
                    0,
                )
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, KeyError, OSError):
                Clock.schedule_once(
                    lambda *_: self._fin_requete(
                        "La connexion a pris trop de temps : vérifie ton réseau et réessaie avec moi."
                    ),
                    0,
                )
        except Exception as err:
            Clock.schedule_once(
                lambda *_, detail=str(err): self._fin_requete(
                    f"J'ai eu un petit souci technique ({detail[:90]}) : réessaie dans un instant."
                ),
                0,
            )

    def _fin_requete(self, texte_reponse):
        self._arreter_attente()
        reponse_propre = nettoyer_texte(texte_reponse)
        self.ajouter_bulle(reponse_propre, est_ia=True)
        self.en_cours = False
        self._set_boutons_actifs(True)


class YabreApp(App):
    title = "YABRÉ"

    def build(self):
        Window.clearcolor = (1, 1, 1, 1)
        try:
            return YabreInterface()
        except Exception:
            erreur = traceback.format_exc()
            print(erreur)
            lbl = Label(
                text=f"Erreur au démarrage :\n{erreur}",
                color=(0.1, 0.1, 0.1, 1),
                font_size=sp(14),
            )
            box = BoxLayout(padding=dp(12))
            with box.canvas.before:
                Color(1, 1, 1, 1)
                Rectangle(pos=box.pos, size=box.size)
            box.add_widget(lbl)
            return box


if __name__ == "__main__":
    try:
        YabreApp().run()
    except Exception:
        print(traceback.format_exc())

