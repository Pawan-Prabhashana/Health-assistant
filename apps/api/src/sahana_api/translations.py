"""Sinhala and Tamil versions of the replies that no model writes.

A model answers in the caller's language by itself. Fixed replies, such as an
emergency message or an appointment, are looked up here by their English text, so a
message without a translation is still sent, in English.
"""

from __future__ import annotations

import datetime

from sahana_api.config import DEFAULT_REFUSAL
from sahana_api.graph.safety import CRISIS_MESSAGE, EMERGENCY_MESSAGE
from sahana_api.text import Language
from sahana_api.tools.prompts import (
    DEMO_ENGLISH_ONLY,
    HANDBOOK_UNAVAILABLE,
    NOT_FOUND_MESSAGE,
    RECORDS_UNAVAILABLE,
    SEARCH_UNAVAILABLE,
    SIGN_IN_REQUIRED,
)

_SINHALA = {
    EMERGENCY_MESSAGE: (
        "මෙය හදිසි තත්ත්වයක් විය හැකියි. කරුණාකර දැන්ම 1990 අමතා නොමිලේ සුව සැරිය ගිලන් රථයක් "
        "ඉල්ලන්න, නැතහොත් ළඟම ඇති හදිසි ප්‍රතිකාර ඒකකයට යන්න. අපගේ ඒකකය පැය 24 පුරාම විවෘතයි.\n\n"
        "මම තොරතුරු සහායකයෙක් පමණි. ඒ නිසා රෝග ලක්ෂණ තක්සේරු කිරීමට හෝ බලා සිටීම ආරක්ෂිත බව "
        "කීමට මට නොහැකියි."
    ),
    CRISIS_MESSAGE: (
        "ඔබ මේ තත්ත්වයට මුහුණ දීම ගැන මට ඇත්තටම කණගාටුයි. ඔබ ඒ ගැන කීවා එක හොඳයි. කරුණාකර "
        "දැන්ම කෙනෙක් එක්ක කතා කරන්න: ඕනෑම වේලාවක නොමිලේ 1926 ජාතික මානසික සෞඛ්‍ය උපකාරක "
        "සේවය අමතන්න. ඔබ අනතුරක සිටිනවා නම් 1990 අමතන්න, නැතහොත් ළඟම ඇති හදිසි ප්‍රතිකාර "
        "ඒකකයට යන්න.\n\n"
        "ඔබ විශ්වාස කරන කෙනෙක් ළඟ සිටිනවා නම්, ඔබ කතා කරන අතරේ ළඟින් ඉන්න කියලා ඉල්ලන්න."
    ),
    DEFAULT_REFUSAL: "කණගාටුයි, මට පිළිතුරු දෙන්න පුළුවන් රෝහල් සේවා ගැන ප්‍රශ්නවලට පමණයි.",
    SIGN_IN_REQUIRED: (
        "ඔබ රෝහලේ ලියාපදිංචි කළ දුරකථන අංකයෙන් පිවිසුණාම මට එය බලා දෙන්න පුළුවන්. "
        "ඒකෙන් ඔබේ වාර්තා ඔබට පමණක් පෞද්ගලිකව තියෙනවා."
    ),
    RECORDS_UNAVAILABLE: ("මේ මොහොතේ වාර්තා බලන්න බැහැ. කරුණාකර පසුව උත්සාහ කරන්න, නැතහොත් රෝහල අමතන්න."),
    HANDBOOK_UNAVAILABLE: (
        "මේ මොහොතේ රෝහල් අත්පොත බලන්න බැහැ. කරුණාකර මොහොතකින් නැවත උත්සාහ කරන්න, නැතහොත් රෝහල අමතන්න."
    ),
    NOT_FOUND_MESSAGE: (
        "රෝහල් අත්පොතේ ඒ ගැන තොරතුරක් මට හමු වුණේ නැහැ. කරුණාකර රෝහල අමතන්න, ඔවුන් ඔබට උදව් කරයි."
    ),
    SEARCH_UNAVAILABLE: (
        "මාර්ග තදබදය වැනි සජීවී තොරතුරු මේ මොහොතේ බලන්න බැහැ. නවතම මාර්ග තත්ත්වය සිතියම් යෙදුමකින් "
        "බලන්න පුළුවන්. රෝහල ගැන වෙනත් ඕනෑම දෙයක් අහන්න."
    ),
    DEMO_ENGLISH_ONLY: (
        "මෙය ආදර්ශන ප්‍රකාරයයි. එයට තේරෙන්නේ ඉංග්‍රීසි පමණයි. කරුණාකර ඉංග්‍රීසියෙන් අහන්න. "
        "AI මාදිලි සක්‍රිය කළාම සිංහලෙන් කතා කරන්න පුළුවන්."
    ),
}

_TAMIL = {
    EMERGENCY_MESSAGE: (
        "இது அவசர நிலையாக இருக்கலாம். உடனே 1990 ஐ அழைத்து இலவச சுவசெரிய ஆம்புலன்ஸைக் கேளுங்கள், "
        "அல்லது அருகிலுள்ள அவசர சிகிச்சைப் பிரிவுக்குச் செல்லுங்கள். எங்கள் பிரிவு 24 மணி நேரமும் "
        "திறந்திருக்கும்.\n\n"
        "நான் ஒரு தகவல் உதவியாளர் மட்டுமே. அறிகுறிகளை மதிப்பிடவோ, காத்திருப்பது பாதுகாப்பானது "
        "என்று கூறவோ என்னால் முடியாது."
    ),
    CRISIS_MESSAGE: (
        "நீங்கள் இந்த நிலையை எதிர்கொள்வது எனக்கு மிகவும் வருத்தமளிக்கிறது. நீங்கள் அதைச் சொன்னது "
        "நல்லது. தயவுசெய்து இப்போதே ஒருவருடன் பேசுங்கள்: எந்த நேரத்திலும் இலவசமாக 1926 தேசிய "
        "மனநல உதவி எண்ணை அழையுங்கள். நீங்கள் ஆபத்தில் இருந்தால் 1990 ஐ அழையுங்கள், அல்லது "
        "அருகிலுள்ள அவசர சிகிச்சைப் பிரிவுக்குச் செல்லுங்கள்.\n\n"
        "நீங்கள் நம்பும் ஒருவர் அருகில் இருந்தால், நீங்கள் பேசும்போது உடன் இருக்கச் சொல்லுங்கள்."
    ),
    DEFAULT_REFUSAL: (
        "மன்னிக்கவும், மருத்துவமனை சேவைகள் தொடர்பான கேள்விகளுக்கு மட்டுமே என்னால் பதிலளிக்க முடியும்."
    ),
    SIGN_IN_REQUIRED: (
        "மருத்துவமனையில் பதிவு செய்த தொலைபேசி எண்ணுடன் நீங்கள் உள்நுழைந்தால் அதைப் பார்த்துச் சொல்ல "
        "முடியும். இதனால் உங்கள் பதிவுகள் உங்களுக்கு மட்டுமே தெரியும்."
    ),
    RECORDS_UNAVAILABLE: (
        "இப்போது பதிவுகளைப் பார்க்க முடியவில்லை. பின்னர் முயற்சிக்கவும், அல்லது மருத்துவமனையைத் தொடர்பு கொள்ளவும்."
    ),
    HANDBOOK_UNAVAILABLE: (
        "இப்போது மருத்துவமனைக் கையேட்டைப் பார்க்க முடியவில்லை. சிறிது நேரத்தில் மீண்டும் "
        "முயற்சிக்கவும், அல்லது மருத்துவமனையைத் தொடர்பு கொள்ளவும்."
    ),
    NOT_FOUND_MESSAGE: (
        "மருத்துவமனைக் கையேட்டில் அதைப் பற்றிய தகவல் கிடைக்கவில்லை. தயவுசெய்து மருத்துவமனையைத் "
        "தொடர்பு கொள்ளுங்கள், அவர்கள் உதவுவார்கள்."
    ),
    SEARCH_UNAVAILABLE: (
        "போக்குவரத்து போன்ற நேரடித் தகவல்களை இப்போது பார்க்க முடியவில்லை. சமீபத்திய சாலை நிலவரத்தை "
        "வரைபடச் செயலியில் பார்க்கலாம். மருத்துவமனை பற்றி வேறு எதையும் கேளுங்கள்."
    ),
    DEMO_ENGLISH_ONLY: (
        "இது மாதிரிப் பயன்முறை. இதற்கு ஆங்கிலம் மட்டுமே புரியும். தயவுசெய்து ஆங்கிலத்தில் கேளுங்கள். "
        "AI மாதிரிகள் இயக்கப்பட்டால் தமிழில் பேசலாம்."
    ),
}

_CATALOG: dict[Language, dict[str, str]] = {"en": {}, "si": _SINHALA, "ta": _TAMIL}


def translate(text: str, language: Language) -> str:
    """Return the fixed reply ``text`` in ``language``, or unchanged if there is none."""
    return _CATALOG[language].get(text, text)


_SINHALA_DAYS = (
    "සඳුදා",
    "අඟහරුවාදා",
    "බදාදා",
    "බ්‍රහස්පතින්දා",
    "සිකුරාදා",
    "සෙනසුරාදා",
    "ඉරිදා",
)
_SINHALA_MONTHS = (
    "ජනවාරි",
    "පෙබරවාරි",
    "මාර්තු",
    "අප්‍රේල්",
    "මැයි",
    "ජූනි",
    "ජූලි",
    "අගෝස්තු",
    "සැප්තැම්බර්",
    "ඔක්තෝබර්",
    "නොවැම්බර්",
    "දෙසැම්බර්",
)
_TAMIL_DAYS = (
    "திங்கட்கிழமை",
    "செவ்வாய்க்கிழமை",
    "புதன்கிழமை",
    "வியாழக்கிழமை",
    "வெள்ளிக்கிழமை",
    "சனிக்கிழமை",
    "ஞாயிற்றுக்கிழமை",
)
_TAMIL_MONTHS = (
    "ஜனவரி",
    "பிப்ரவரி",
    "மார்ச்",
    "ஏப்ரல்",
    "மே",
    "ஜூன்",
    "ஜூலை",
    "ஆகஸ்ட்",
    "செப்டம்பர்",
    "அக்டோபர்",
    "நவம்பர்",
    "டிசம்பர்",
)


def _clock(when: datetime.datetime) -> str:
    return when.strftime("%I:%M").lstrip("0")


def appointment_sentence(
    department: str | None, when: datetime.datetime, today: datetime.date, language: Language
) -> str:
    """Answer "do I have an appointment?" in one or two sentences.

    ``when`` is already on the hospital's clock. It is ignored without a department,
    which means that nothing is booked.
    """
    days = (when.date() - today).days
    morning = when.hour < 12

    if language == "si":
        if department is None:
            return "ඔබට ඉදිරියට වෙන් කළ හමුවීම් කිසිවක් සටහන් වී නැහැ."
        time = f"{'පෙ.ව.' if morning else 'ප.ව.'} {_clock(when)}"
        if days == 0:
            return f"ඔබට අද {time} ට {department} හමුවීමක් තියෙනවා."
        month = _SINHALA_MONTHS[when.month - 1]
        day = "හෙට" if days == 1 else f"{month} {when.day} {_SINHALA_DAYS[when.weekday()]}"
        return f"අද තවත් හමුවීම් නැහැ. ඔබේ මීළඟ හමුවීම {department}, {day}, {time} ට."

    if language == "ta":
        if department is None:
            return "உங்களுக்கு வரவிருக்கும் சந்திப்புகள் எதுவும் பதிவில் இல்லை."
        time = f"{'மு.ப.' if morning else 'பி.ப.'} {_clock(when)}"
        if days == 0:
            return f"இன்று {time} மணிக்கு உங்களுக்கு {department} சந்திப்பு உள்ளது."
        month = _TAMIL_MONTHS[when.month - 1]
        day = "நாளை" if days == 1 else f"{month} {when.day}, {_TAMIL_DAYS[when.weekday()]}"
        return f"இன்று வேறு சந்திப்புகள் இல்லை. உங்கள் அடுத்த சந்திப்பு: {department}, {day}, {time}."

    if department is None:
        return "You have no upcoming appointments on record."
    time = f"{_clock(when)} {'AM' if morning else 'PM'}"
    if days == 0:
        return f"You have a {department} appointment today at {time}."
    day = "tomorrow" if days == 1 else f"on {when.strftime('%A')} {when.day} {when.strftime('%B')}"
    return (
        "You have nothing else booked today. Your next appointment is "
        f"{department} {day} at {time}."
    )
