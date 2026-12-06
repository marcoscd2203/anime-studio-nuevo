"""Frases en lenguaje natural → etiquetas de Danbooru, para modelos que solo entienden etiquetas.

Illustrious/NoobAI (CLIP) no entienden «a girl sitting on a bench reading a book»: necesitan
«sitting, bench, reading, book». Anima sí entiende frases y no pasa por acá.

1) Reglas fijas para cámara, encuadre, poses y expresiones (las mismas que tradujeron el catálogo de Escena).
2) Búsqueda en Danbooru de grupos de 1 a 4 palabras seguidas (la más larga primero), solo etiquetas
   generales con suficientes publicaciones. Sin conexión: la frase queda como estaba.
"""
import re
import time

from puente.danbooru import DanbooruError, lookup, to_tag

RULES = [
 # cámara
 (r"high-angle|from_above|top-down|overhead|aerial|from_the_top|directly_above|tilted_down", "from_above"),
 (r"low-angle|low_angle|nadir|from_below|directly_below|ground-level|knee-level|waist-level_camera|from_the_bottom|straight_up|tilted_up|low_camera|below_skirt|under-skirt|visible_from_below|at_water_level", "from_below"),
 (r"under-skirt|below_skirt|underwear-focused|underwear_visible_from_below", "upskirt"),
 (r"rear|from_behind|back_to_camera|three_quarters_from_behind|over-the-shoulder_view", "from_behind"),
 (r"over-the-shoulder|looking_over_shoulder|looking_back", "looking_back"),
 (r"side-view|side_view|profile|from_side", "from_side"),
 (r"profile", "profile"),
 (r"^front_view|from_front|eye-level", "straight-on"),
 (r"tilted_camera|dutch", "dutch_angle"),
 (r"dynamic_perspective|dynamic_movement|dynamic_foreshortening|hand_to_the_camera|in_the_foreground", "foreshortening"),
 (r"hand_to_the_camera", "reaching_towards_viewer"),
 (r"feet_in_the_foreground", "foot_focus"),
 (r"wide-angle|fisheye", "fisheye"),
 (r"waist-up|bust_shot|chest-up|medium_close-up|shoulders-up", "upper_body"),
 (r"mid-thigh|knee-up|medium_shot|mean_plan", "cowboy_shot"),
 (r"full_body|full_length", "full_body"),
 (r"extreme_close-up|close-up_of_eyes|macro", "close-up"),
 (r"close-up_of_eyes|extreme_close-up_of_eyes", "eye_focus"),
 (r"detail_of_hands", "hand_focus"),
 (r"first-person|point_of_view", "pov"),
 (r"long_shot|wide_framing|wide_shot|panoramic|small_figure|wide_landscape|distant_rear|the_distant", "wide_shot"),
 (r"panoramic|wide_landscape|small_figure", "scenery"),
 (r"tracking_shot|panning_shot|slow-motion|motion_blur", "motion_blur"),
 (r"seen_through|blurred_foreground|framed_by|through_a_partly", "blurry_foreground"),
 (r"symmetry|centered_composition", "symmetry"),
 (r"mirror", "reflection"),
 (r"inside_a_vehicle", "car_interior"),
 (r"disc_cover", "album_cover"),
 (r"group_portrait|group_shot|team_formation|multiple_people", "multiple_girls"),
 # pose
 (r"lying_on_back|supine|^on_back", "on_back"),
 (r"lying_face_down|on_stomach", "on_stomach"),
 (r"lying_on_side", "on_side"),
 (r"(^|_)(lying|laying)|supine|reclining", "lying"),
 (r"hands_and_knees", "all_fours"),
 (r"on_one_knee", "on_one_knee"),
 (r"crouching|squatting", "squatting"),
 (r"(sitting|lying|kneeling|knees)_(on|in)_(the_)?bed|on_bed|in_bed", "on_bed"),
 (r"sitting_on_(the_)?floor", "on_floor"),
 (r"on_the_grass|on_grass", "grass"),
 (r"facing_the_camera|to_the_camera", "looking_at_viewer"),
 (r"seen_from_behind|back_to_camera", "from_behind"),
 (r"tiptoe", "tiptoes"),
 (r"peace|^v$", "v"),
 (r"peace_sign_beside_one_eye", "v_over_eye"),
 (r"heart_with_hands|forming_a_heart", "heart_hands"),
 (r"hands_on_the_waist|hands_on_hips", "hands_on_own_hips"),
 (r"hand_on_the_chest", "hand_on_own_chest"),
 (r"palms_pressed_together", "own_hands_together"),
 (r"hands_resting_on_abdomen", "hands_on_own_stomach"),
 (r"hand_on_hat", "hand_on_headwear"),
 (r"arms_spread", "outstretched_arms"),
 (r"weight_on_one_leg", "contrapposto"),
 (r"combat_posture|guard_posture", "fighting_stance"),
 (r"playing_(an|the)_", "playing_instrument"),
 (r"piano", "piano"), (r"violin", "violin"), (r"drums", "drum"), (r"playing_the_keyboard", "keyboard_(instrument)"),
 (r"harp", "harp"), (r"flute", "flute"), (r"guitar", "guitar"), (r"electric_bass", "bass_guitar"),
 (r"taking_a_picture|photographing", "holding_camera"),
 (r"telescope", "telescope"),
 (r"salute", "salute"),
 (r"horizon|distant_gaze|looking_afar", "looking_afar"),
 (r"looking_forward", "looking_ahead"),
 (r"out_the_window", "looking_outside"),
 (r"windblown", "floating_hair"), (r"windblown|in_the_wind", "wind"),
 (r"gathering_hair", "hand_in_own_hair"),
 (r"ballet", "ballet"), (r"ballet_leap|jumping|leap", "jumping"),
 (r"dance|dancing|waltz|breakdanc", "dancing"),
 (r"two_people|each_other|partner|back_to_back|arm_in_arm|another_person", "2girls"),
 (r"back_to_back", "back-to-back"),
 (r"kissing", "kiss"), (r"(^|_)sex($|_)", "sex"), (r"toasting", "drinking_glass"), (r"blowing_a_kiss", "blowing_kiss"),
 (r"hugging_each_other|embracing", "hug"),
 (r"high-fiv", "high_five"),
 (r"hand_in_hand", "holding_hands"),
 (r"toasting", "toasting_(gesture)"),
 (r"shooting_an_arrow|bow_and_arrow", "drawing_bow"),
 (r"with_a_bow|arrow", "bow_(weapon)"),
 (r"spell|invoking_magic", "casting_spell"),
 (r"somersault", "midair"),
 (r"applauding", "clapping"),
 (r"head_tilted_back", "head_back"),
 (r"covering_mouth", "covering_own_mouth"),
 (r"wink", "one_eye_closed"),
 (r"skirt_flaring", "floating_clothes"),
 (r"legs_dangling", "dangling"),
 (r"falling_leaf", "falling_leaves"),
 (r"against_a_wall", "against_wall"),
 (r"selfie", "selfie"),
 (r"lesbian", "yuri"),
 (r"whispering", "whispering"),
 # expresión
 (r"smile", "smile"),
 (r"soft_smile|subtle_smile|faint|slight_smile|discreet|restrained_smile|half-smile|little_smile", "light_smile"),
 (r"mischievous|knowing|wicked|mysterious|challenging|defiant", "smirk"),
 (r"toothy", "grin"),
 (r"astonish|startled|surprise|terror", "surprised"),
 (r"astonish|startled|wide_eyes|awe|admiration", "wide-eyed"),
 (r"awe|admiration", "sparkling_eyes"),
 (r"terror", "scared"),
 (r"joyful|happily|thankful|welcome", "happy"),
 (r"melanchol|nostalgia|sadness|disappointed", "sad"),
 (r"disappointed", "disappointed"),
 (r"dreamy|relaxed_eyes|drooping_eyelids|low_eyelids|tender|loving_gaze|serene|sleepiness|sleepy|tired", "half-closed_eyes"),
 (r"sleepiness|sleepy", "sleepy"), (r"tired", "exhausted"),
 (r"brave|determination|steady_gaze|challenging|firm_look|^focused_expression", "determined"),
 (r"^focused_expression|concentration", "serious"),
 (r"triumph|pride|proud", "smug"),
 (r"skeptical|eyebrow_raised|doubts", "raised_eyebrow"),
 (r"suspicious", "narrowed_eyes"),
 (r"boredom|disregard", "bored"),
 (r"relief|relieved", "smile"),
 
 (r"tears|teary|watery|weeping|verge_of_tears", "tears"),
 (r"weeping|crying", "crying"),
 (r"cold_stare|piercing|fierce|battle_rage", "glaring"),
 (r"cold_stare|neutral|calm_serious", "expressionless"),
 (r"battle_rage|fierce", "angry"),
 (r"averted_gaze", "looking_away"),
 (r"downcast", "looking_down"),
 (r"unfocused_gaze", "empty_eyes"),
 (r"lateral_look|alert_glance", "looking_to_the_side"),
 (r"tight_lips|lips_pressed|lips_closed|closed-mouth", "closed_mouth"),
 (r"agape|wide_open_mouth|laughing_loudly|open-mouth", "open_mouth"),
 (r"laughter|laugh", "laughing"),
 (r"contained|trying_not_to", "covering_own_mouth"),
 (r"embarrass|shyness", "blush"),
 (r"playful_wink", "tongue_out"),
 (r"exhaling|sigh", "sigh"),
 (r"satisfaction_with_closed_eyes|humming", "closed_eyes"),
 (r"concerns|worried", "worried"),
 (r"seductive", "seductive_smile"),
 (r"angelic", "happy"),
]

# Palabras sueltas que existen en Danbooru pero confunden al modelo fuera de contexto.
BLOCK = set(['back', 'battle', 'between_legs', 'camera', 'cold', 'colors', 'colours', 'cover', 'day', 'drawing', 'expression', 'eyebrows', 'eyes', 'face', 'fashion', 'feet', 'figure', 'first', 'glass', 'glasses', 'heart', 'horizon', 'in_water', 'instrument', 'kiss', 'knees', 'landscape', 'legs', 'light', 'lips', 'mean', 'military', 'moment', 'palms', 'path', 'people', 'perspective', 'piercing', 'plan', 'pointing', 'pose', 'restrained', 'sex', 'shot', 'sideways', 'sign', 'silhouette', 'sky', 'style', 'trembling', 'view', 'weapon', 'winking_(animated)'])
STOP = {"a", "an", "the", "of", "with", "and", "in", "on", "at", "while", "to", "her", "his", "its", "their", "for",
        "from", "by", "into", "onto", "over", "under", "as", "or", "is", "are", "one's", "own", "each", "other", "very",
        "some", "up", "out", "off", "she", "he", "they", "who", "that", "this", "it", "has", "have", "wearing"}
MAX_WORDS = 5
TIMEOUT = 4
_offline_until = 0.0  # sin conexión: no se vuelve a probar por 5 minutos (cada intento demora la imagen)


def _singular(word):
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith("es") and word[:-2].endswith(("sh", "ch", "x", "ss")):
        return word[:-2]
    if word.endswith("s") and not word.endswith("ss") and len(word) > 3:
        return word[:-1]
    return word


def _words(part):
    return [w for w in re.split(r"[^a-z0-9'\-]+", part.lower()) if w]


FILLER = {"a", "an", "the", "her", "his", "their", "its", "my", "your"}


def _forms(group):
    """«looking at the viewer» → looking_at_the_viewer, looking_at_viewer (+ singular de la última palabra)."""
    out = []
    for words in (group, [w for w in group if w not in FILLER]):
        if words:
            out += ["_".join(words), "_".join(words[:-1] + [_singular(words[-1])])]
    return list(dict.fromkeys(out))


def _candidates(words):
    out = []
    for i in range(len(words)):
        for n in range(1, min(MAX_WORDS, len(words) - i) + 1):
            group = words[i:i + n]
            if group[0] in STOP or group[-1] in STOP:
                continue
            out += _forms(group)
    return out


def to_tags(part, timeout=TIMEOUT):
    """Etiquetas de Danbooru de una frase (lista vacía si no encuentra o no hay conexión)."""
    key = to_tag(part)
    tags = [tag for pattern, tag in RULES if re.search(pattern, key)]
    words = _words(part)
    global _offline_until
    found = {}
    if time.monotonic() >= _offline_until:
        try:
            found = lookup(_candidates(words), timeout)
        except DanbooruError:
            _offline_until = time.monotonic() + 300

    def good(tag, n):
        info = found.get(tag)
        return info and info[0] == 0 and tag not in BLOCK and info[1] >= (3000 if n == 1 else 300)

    i = 0
    while i < len(words):
        for n in range(min(MAX_WORDS, len(words) - i), 0, -1):
            group = words[i:i + n]
            if group[0] in STOP or group[-1] in STOP:
                continue
            hit = next((t for t in _forms(group) if good(t, len([w for w in group if w not in FILLER]))), None)
            if hit:
                tags.append(hit)
                i += n
                break
        else:
            i += 1
    return list(dict.fromkeys(tags))
