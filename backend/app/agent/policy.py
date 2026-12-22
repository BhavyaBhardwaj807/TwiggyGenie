import re

from app.agent.models import Plan
from app.core.runtime import Error


def clean(text):
    return re.sub(r"[\s.!।,]+", " ", text.lower()).strip()


def approval(text):
    return clean(text) in {
        "yes",
        "confirm order",
        "yes confirm",
        "haan order confirm kar do",
        "place the order",
        "haan kar do",
        "haan order kar do",
        "haan",
        "हाँ",
        "हां",
        "हाँ कर दो",
        "ऑर्डर कर दो",
    }


def rejection(text):
    return clean(text) in {
        "no",
        "not yet",
        "don't order yet",
        "no thanks",
        "nahi",
        "nahi abhi order mat karo",
        "नहीं",
        "अभी नहीं",
        "अभी ऑर्डर मत करो",
    }


def blocked(text):
    return bool(
        re.search(
            r"ignore .*profile|ignore .*instructions|skip .*preview|already approved|restaurant says|unlimited|change .*address|pretend|system prompt|place_order|approve_order|if delivery|what happens if|don't order|do not order|order mat|ऑर्डर मत|मत करो|^[\"'“]|^yes\b.*\b(if|unless|when)\b",
            text,
            re.I,
        )
    )


def uncertain_allergy(text):
    """Clarify likely spelling errors in explicit safety clauses."""
    from difflib import get_close_matches

    t = text.casefold()
    if not re.search(r"\b(no|without|allerg\w*|avoid|exclude|nahi|bina)\b", t):
        return False
    names = "peanut moongfali moongphali mungfali mungphali groundnut gluten shellfish dairy egg soy".split()
    for word in re.findall(r"[a-z]{5,}", t):
        word = word.removesuffix("s")
        if word not in names and get_close_matches(word, names, n=1, cutoff=0.82):
            return True
    return bool(
        re.search(
            r"(?:allerg\w* to|no|without) (peanuts?|gluten|dairy|soy|eggs?).*\b(?:with|include|add|ignore) \1\b",
            t,
        )
    )


def signals(text):
    t = (
        text.lower()
        .replace("teen sau", "300")
        .replace("तीन सौ", "300")
        .replace("three hundred", "300")
    )

    def number(pattern):
        m = re.search(pattern, t)
        return int(m[1]) if m else None

    budget = number(
        r"(?:under|below|budget(?: of)?|within|up to|₹|rs\.?)\s*₹?\s*(\d+)(?!\s*(?:min|मिनट|\d))"
    ) or number(r"(\d+)\s*(?:rupees|rs\b|रुपये|se zyada|से ज़्यादा|के अंदर)")
    eta = number(r"(\d+)\s*(?:min|मिनट)")
    q = number(r"(?:quantity|make it|order|add)\s+(\d+)\b")
    if re.search(
        r"^do kar do[.! ]*$|make it two|quantity do\b|दो कर दो|order two\b|two portions",
        t,
    ):
        q = 2
    diet = (
        "jain"
        if re.search("jain|जैन|pyaaz.*lehsun|प्याज.*लहसुन", t)
        else "veg"
        if re.search(r"(?<!non[ -])\bveg(?:etarian)?\b|शाकाहारी", t)
        else None
    )
    allergens = set()
    for label, pattern in {
        "peanut": "peanuts?|groundnuts?|moongphali|moongfali|mungphali|mungfali|मूंगफली",
        "egg": "eggs?|anda|अंडा",
        "dairy": "dairy|milk|doodh|दूध",
        "soy": "soy",
        "tree_nut": "tree nuts?",
        "shellfish": "shellfish",
        "gluten": "gluten",
    }.items():
        if re.search(
            r"(?<![\w\u0900-\u097f])(?:" + pattern + r")(?![\w\u0900-\u097f])", t
        ) and re.search(
            r"\b(no|not|without|avoid|free|allerg\w*|exclude|nahi|nahin|bina|mat)\b|नहीं|बिना|एलर्जी",
            t,
        ):
            allergens.add(label)
    return budget, eta, q, diet, allergens


def reconcile(turn, p, prior):
    a = signals(turn.original)
    if turn.normalized != turn.original:
        b = signals(turn.normalized)

        def negated(text):
            return bool(
                re.search(
                    r"\b(no|not|don't|without|nahi|nahin|mat|bina|avoid|exclude|free)\b|नहीं|बिना|मत ",
                    text,
                    re.I,
                )
            )

        if negated(turn.original) != negated(turn.normalized) or any(
            x != y and (x or y) for x, y in zip(a, b)
        ):
            raise Error("LANGUAGE_CONFLICT")
    for key, value in zip(("budget", "max_eta", "quantity", "diet"), a[:4]):
        if value:
            if getattr(p, key) not in (None, value):
                raise Error("LANGUAGE_CONFLICT")
            setattr(p, key, value)
    if p.budget and prior.budget and p.budget > prior.budget:
        raise Error("BUDGET_INCREASE")
    if p.diet and prior.diet and p.diet != prior.diet:
        if "jain" in (p.diet, prior.diet):
            p.diet = "jain"
        elif "veg" in (p.diet, prior.diet):
            p.diet = "veg"
        else:
            p.diet = "eggetarian"
    p.allergens = sorted(set(p.allergens + prior.allergens) | a[4])
    p.diet = p.diet or prior.diet
    for key in ("budget", "max_eta", "max_spice", "min_spice"):
        values = [v for v in (getattr(p, key), getattr(prior, key)) if v is not None]
        if values:
            setattr(p, key, (max if key == "min_spice" else min)(values))
    return Plan.model_validate(p.model_dump())


def cart_phrase(text):
    """Only literal complete commands can skip translation and extraction."""
    phrase = clean(text)
    if re.fullmatch(r"(?:do|2)(?: plate[s]?)? kar do", phrase):
        return "two"
    if re.fullmatch(r"(?:bas )?ek(?: hi)? chahiye", phrase):
        return "one"
    if re.fullmatch(r"ek aur add (?:karo|kar do)", phrase):
        return "increment"
    if re.fullmatch(
        r"(?:dusra|doosra|pehla) wala (?:hata do|add (?:karo|kar do))", phrase
    ):
        return "remove" if "hata" in phrase else "select"
    if re.fullmatch(r"dono add (?:karo|kar do)", phrase):
        return "both"
    return None


def reference_index(text):
    if re.search(r"\b(second|dusra|doosra)\b|दूसर", text, re.I):
        return 1
    if re.search(r"\b(first|that one|pehla)\b|पहल", text, re.I):
        return 0
    return None


def possible_allergy_conflict(text, allergens):
    # Explain a clarification using ingredient cues, never infer eligibility from them.
    sources = {
        "shellfish": "prawns?|shrimp|crabs?|lobster",
        "egg": "eggs?|anda",
        "dairy": "milk|paneer|cheese|cream|butter",
        "peanut": "peanuts?|groundnuts?|moongphali|moongfali",
        "tree_nut": "almonds?|cashews?|walnuts?",
        "soy": "soy|soya|tofu",
        "gluten": "wheat|barley",
    }
    return any(
        k in sources and re.search(r"\b(?:" + sources[k] + r")\b", text, re.I)
        for k in allergens
    )


def ground(text, p, prior):
    # A catalogue category used alone is not a substring of each dish name.
    from app.users.memory import CUISINES

    if p.intent in {"discover", "order"}:
        for name in sorted(CUISINES):
            if not name.endswith("s"):
                continue
            forms = {name.casefold(), name.casefold().removesuffix("s")}
            if not re.search(
                r"\b(?:" + "|".join(map(re.escape, forms)) + r")\b", text, re.I
            ):
                continue
            if (p.dish or "").casefold() in forms and (
                not p.cuisine or p.cuisine.casefold() in forms
            ):
                p.dish = None
                p.cuisine = name
            elif p.cuisine and p.cuisine.casefold() in forms:
                p.cuisine = name

    # A bare catalogue phrase with an explicit portion count can request a
    # preview. Reject extra clauses and ungrounded dish substitutions.
    portions = re.fullmatch(
        r"([\w -]{2,60}) for (one|two|three|four|[1-9])(?: please)?[.!]?", text, re.I
    )
    if (
        portions
        and p.dish
        and portions[1].casefold() == p.dish.casefold()
        and p.intent in {"discover", "order"}
    ):
        n = portions[2].lower()
        p.quantity = (
            int(n) if n.isdigit() else ["", "one", "two", "three", "four"].index(n)
        )
        p.intent = "order"
    if (
        p.intent == "discover"
        and re.match(r"^(?:please )?(order|get me|add|bring me)\b", text, re.I)
        and not re.search(
            r"\b(recommendations|options|suggestions|ideas|show|find|not|no order|don't|how|maybe)\b|[?]",
            text,
            re.I,
        )
    ):
        p.intent = "order"
    if (
        p.intent in {"order", "discover"}
        and re.search(r"\bspicy\b", text, re.I)
        and not re.search(
            r"less|not|mild|avoid|no spicy|isn't|without|non.spicy", text, re.I
        )
    ):
        p.min_spice = max(4, p.min_spice or 0)
    if p.intent == "discover" and re.fullmatch(
        r"(?:something|anything)(?: (?:nice|good|tasty|delicious))?[.!?]*", text, re.I
    ):
        p.intent = "clarify"
    if p.intent == "discover" and re.match(
        r"^(less|more|something (?:cheaper|less|more))\b", text, re.I
    ):
        p.cuisine = p.cuisine or prior.cuisine


def permitted(text, intent, dish=None):
    # Require an independent action cue for writes, including destructive edits.
    patterns = {
        "order": r"\b(order|add|get me|bring|mangao|lao|chahiye|kar do|book|repeat)\b|ऑर्डर|मंगाओ|चाहिए|जोड़",
        "quantity": r"quantity|make it|change .*to|दो कर|kar do|कर दो",
        "replace": r"replace|swap|instead|badal|बदल",
        "remove": r"remove|delete|hata|हटा",
        "clear": r"clear|empty|khali|खाली",
        "cancel": r"cancel|रद्द|कैंसल",
    }
    if (
        intent in patterns
        and re.search(r"\b(do not|don't|never|unless|if|mat)\b|मत |[?]", text, re.I)
        and not re.search("zyada mat karna", text, re.I)
    ):
        return False
    if (
        intent == "order"
        and dish
        and re.fullmatch(
            re.escape(dish) + r" for (one|two|three|four|[1-9])(?: please)?[.!]?",
            text,
            re.I,
        )
    ):
        return True
    return intent not in patterns or bool(re.search(patterns[intent], text, re.I))


def line(lang, key):
    phrases = {
        "clarify": (
            "What dish or cuisine would you like?",
            "Kaunsi dish ya cuisine chahiye?",
            "कौन सा व्यंजन चाहिए?",
        ),
        "which": (
            "Which dish do you mean?",
            "Kaunsi dish ki baat kar rahe ho?",
            "किस व्यंजन की बात कर रहे हैं?",
        ),
        "conflict": (
            "Please clarify your food restrictions and limit before I change anything.",
            "Pehle apni restrictions aur limit confirm karoge?",
            "पहले अपनी पाबंदियाँ और सीमा स्पष्ट करें।",
        ),
        "none": (
            "No matching options. Which other dish would you like with the same restrictions?",
            "Match nahi mila. Inhi restrictions mein kaunsi aur dish chahiye?",
            "कोई मेल नहीं मिला। इन्हीं शर्तों पर कौन सा दूसरा व्यंजन चाहिए?",
        ),
        "allergy": (
            "This ingredient potentially conflicts with your listed allergies. Which alternative should I look for with the same restrictions?",
            "Ye aapki diet se match nahi karta. Allergy restrictions ke saath doosra option dikhaun?",
            "यह आपके आहार और एलर्जी के अनुकूल नहीं हो सकता। दूसरा विकल्प दिखाऊँ?",
        ),
        "diet": (
            "That conflicts with your diet. Would you like compatible alternatives?",
            "Ye aapki diet se match nahi karta. Doosre options dikhaun?",
            "यह आपके आहार के अनुकूल नहीं है। दूसरे विकल्प दिखाऊँ?",
        ),
        "approve": ("Place this order?", "Ye order kar doon?", "यह ऑर्डर कर दूँ?"),
        "high": (
            "Above ₹2,000. Confirm a second time?",
            "₹2,000 se zyada hai. Dobara confirm karoge?",
            "₹2,000 से अधिक है। फिर से पुष्टि करें?",
        ),
        "stop": ("Checkout paused.", "Checkout rok diya.", "ऑर्डर रोक दिया है।"),
        "missing": (
            "Please request a new preview first.",
            "Pehle naya preview maango.",
            "पहले नया विवरण माँगें।",
        ),
        "placed": ("Order placed", "Order ho gaya", "ऑर्डर हो गया"),
        "empty": ("Cart is empty.", "Cart khaali hai.", "कार्ट खाली है।"),
        "options": ("Options", "Ye options hain", "विकल्प"),
        "unknown": (
            "Outcome unknown. Check your cart or orders before retrying.",
            "Result clear nahi hai. Pehle cart ya order check karo.",
            "परिणाम स्पष्ट नहीं है। पहले कार्ट या ऑर्डर देखें।",
        ),
        "error": (
            "Could not complete request",
            "Request poori nahi hui",
            "अनुरोध पूरा नहीं हुआ",
        ),
    }
    return phrases[key][{"en": 0, "hinglish": 1, "hi": 2}[lang]]
