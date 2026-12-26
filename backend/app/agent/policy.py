import re

from app.agent.models import Plan
from app.core.runtime import Error
from app.menus.tastes import named_in_text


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
        "order kar do",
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


def requested_kind(text):
    """A dish category is narrower than the set permitted by a profile."""
    t = clean(text)
    if re.search(
        r"\b(no|not|avoid|exclude|without|don't|nahi|nahin|mat|bina|except|only veg|or|and)\b|नहीं|बिना|मत |और|या ",
        t,
    ):
        return None
    if re.search(r"\bnon[ -]?veg(?:etarian)?\b|नॉन[ -]?वेज|मांसाहारी", t):
        return "nonveg"
    if re.fullmatch(
        r"(?:show me |show |find |suggest |i want )?(?:some )?eggs?(?: dishes| options| food| meals)?(?: please)?",
        t,
    ):
        return "egg"
    return None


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
        "peanut": "peanuts?|groundnuts?|moongphali|moongfali|mungphali|mungfali|मू[ंँ]ग ?फली",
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


FREE_SPICE = r"(?:(?:ab |अब )?(?:spice level|स्पाइस लेवल) (?:matter nahi karta|matter नहीं करता|मैटर नहीं करता)|any (?:spice|heat)(?: level)?(?: is (?:fine|ok|okay))?|no spice preference|remove (?:the )?spice (?:limit|filter)|spice (?:level )?doesn['’]t matter)"
FREE_CUISINE = r"(?:any cuisine(?: is (?:fine|ok|okay))?|no cuisine preference|remove (?:the )?cuisine (?:limit|filter))"


def filter_only(text):
    return re.fullmatch(f"(?:{FREE_SPICE}|{FREE_CUISINE})", clean(text))


def reset_search(text, prior):
    # A filter-only follow-up can browse again, never repeat a write.
    if filter_only(text):
        return Plan(
            intent="discover",
            product_category=prior.product_category,
            category_source=prior.category_source,
            temperature=prior.temperature,
            temperature_required=prior.temperature_required,
            meal_type=prior.meal_type,
            taste=prior.taste,
            dish=prior.dish,
            restaurant=prior.restaurant,
            cuisine=prior.cuisine,
            min_spice=prior.min_spice,
            max_spice=prior.max_spice,
        )


def search_preferences(turn, p, prior):
    from app.users.memory import CUISINES

    if p.intent not in {"discover", "restaurant", "menu", "order", "replace"}:
        return
    text = clean(turn.original)
    cues = text + " " + clean(turn.normalized)
    free_spice = re.fullmatch(FREE_SPICE, text) or re.search(
        r"\b" + FREE_SPICE + r"\b", text
    )
    free_cuisine = re.search(r"\b" + FREE_CUISINE + r"\b", text)
    named = [
        c
        for c in CUISINES
        if re.search(r"\b" + re.escape(c.lower().removesuffix("s")) + r"s?\b", cues)
    ]
    follow = bool(
        re.search(
            r"^(?:more|less|same|other|cheaper|another|something (?:cheaper|less|more))\b",
            text,
        )
        or filter_only(text)
    )
    # A fresh topic must not inherit extracted filters from old turns.
    if free_cuisine and not named:
        p.cuisine = None
    elif (
        len(named) == 1
        and named[0]
        in {"Chinese", "South Indian", "North Indian", "Street Food", "Desserts"}
        and not re.search(r"\b(?:no|not|avoid|without)\s+" + named[0].lower(), text)
    ):
        p.cuisine = named[0]
        if (p.dish or "").lower() in {p.cuisine.lower(), p.cuisine.lower() + " food"}:
            p.dish = None
        elif p.dish and p.dish == prior.dish and p.dish.lower() not in cues:
            p.dish = None
    elif (
        not follow
        and p.cuisine
        and p.cuisine.lower() not in cues
        and p.cuisine == prior.cuisine
    ):
        p.cuisine = None
    elif follow and not p.cuisine and not named:
        p.cuisine = prior.cuisine
    apply_spice(
        text,
        cues,
        p,
        prior,
        free_spice,
        follow and (not named or prior.cuisine in named),
    )


def apply_spice(text, cues, p, prior, free_spice, carry):
    spice_words = re.sub(FREE_SPICE, "", text)
    exact = re.search(
        r"\b(?:spice|heat)(?: level)?(?: of| is| at)? ([0-5])\b", spice_words
    )
    lower = re.search(
        r"\b(?:spice|heat)(?: level)? (?:at least|min(?:imum)?) ([0-5])\b", spice_words
    )
    upper = re.search(
        r"\b(?:spice|heat)(?: level)? (?:at most|max(?:imum)?|up to) ([0-5])\b",
        spice_words,
    )
    if lower or upper:
        p.min_spice = int(lower[1]) if lower else None
        p.max_spice = int(upper[1]) if upper else None
    elif exact:
        p.min_spice = p.max_spice = int(exact[1])
    elif re.search(r"\b(?:zero spice|no spice|no heat)\b", spice_words):
        p.min_spice, p.max_spice = None, 0
    elif re.search(
        r"\b(?:mild|not spicy|non[- ]spicy|no spicy|avoid spicy)\b", spice_words
    ) and not re.search(r"\b(?:not mild|avoid mild)\b", text):
        p.min_spice = None
        p.max_spice = min(1, p.max_spice if p.max_spice is not None else 1)
    elif re.search(
        r"\b(?:spicy|teekha|tikha|teekhi|tikhi)\b|तीख[ाीे]", spice_words
    ) and not re.search(r"less|not|mild|avoid|no spicy|isn't|without|non.spicy", text):
        p.min_spice = max(4, p.min_spice or 0)
        if p.max_spice == prior.max_spice and not re.search(
            r"\d\s*/\s*5|max|at most", text
        ):
            p.max_spice = None
    elif free_spice and not re.search(r"spic|heat|mild|mirch", spice_words):
        p.min_spice = p.max_spice = None
    elif (
        not re.search(r"spic|hot|mild|teekh|mirch|तीख|मिर्च|heat|chill?i|bland", cues)
        and not p.less_spicy
    ):
        p.min_spice = prior.min_spice if carry else None
        p.max_spice = prior.max_spice if carry else None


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

        if (
            reference_index(turn.original) != reference_index(turn.normalized)
            or negated(turn.original) != negated(turn.normalized)
            or any(x != y and (x or y) for x, y in zip(a, b))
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
    search_preferences(turn, p, prior)
    ground_taste(turn, p, prior)
    ground_category(turn, p, prior)
    for key in ("budget", "max_eta"):
        values = [v for v in (getattr(p, key), getattr(prior, key)) if v is not None]
        if values:
            setattr(p, key, min(values))
    return Plan.model_validate(p.model_dump())


def ground_category(turn, plan, prior):
    """Preserve explicit product intent and keep temperature separate from taste.

    The model handles semantic extraction. These checks ground common explicit
    eating/drinking verbs and prevent a known class of category substitution.
    """
    if plan.intent not in {"discover", "order", "replace", "menu", "restaurant"}:
        return
    text = clean(turn.original)
    follow = bool(
        re.fullmatch(
            r"(?:more|another|other|same|cheaper|less)(?: (?:options?|ones?|please|suggestions?))*",
            text,
        )
        or filter_only(text)
    )
    if follow:
        if not plan.product_category:
            plan.product_category = prior.product_category
            plan.category_source = prior.category_source
        if not plan.temperature:
            plan.temperature = prior.temperature
            plan.temperature_required = prior.temperature_required
        if not plan.meal_type:
            plan.meal_type = prior.meal_type

    patterns = {
        "beverage": r"\b(?:drink|drinks|beverage|beverages|peena|pina|pee(na|ne)|peene)\b|पीना|पीने|पेय",
        "food": r"\b(?:eat|eating|food|khana|khaana|khane|khaane)\b|खाना|खाने|खाऊँ",
    }
    found = set()
    for category, pattern in patterns.items():
        for match in re.finditer(pattern, text, re.I):
            if not re.search(
                r"\b(?:no|not|without|avoid|instead of|rather than)\s+(?:(?:a|an|any)\s+)?$",
                text[: match.start()],
            ):
                found.add(category)
    if len(found) == 1:
        plan.product_category = found.pop()
        plan.category_source = "explicit"
    elif len(found) > 1:
        plan.product_category = plan.category_source = None
    elif plan.product_category and plan.category_source is None:
        # A supplied category is conservative by default. The model can mark
        # a contextual suggestion as inferred, which never becomes a hard filter.
        plan.category_source = "explicit"

    cold = re.search(r"\b(?:cold|chilled|thanda|thandi|thande)\b|ठंड[ाीे]", text)
    hot = re.search(r"\b(?:hot|garam)\b|गरम|गर्म", text)
    if cold or hot:
        plan.temperature = "cold" if cold else "hot"
        if plan.taste == "refreshing" and not re.search(
            r"\brefreshing\b|ताज़गी|ताजगी|tazgi", text
        ):
            plan.taste = None


def ground_taste(turn, plan, prior):
    """Ground broad taste requests while retaining explicitly named dishes."""
    if plan.intent not in {"discover", "order", "replace", "menu", "restaurant"}:
        return
    text = clean(turn.original) + " " + clean(turn.normalized)
    cues = {
        "sweet": r"\b(?:sweet(?:s| food| dishes)?|desserts?|meeth[a-z]*|mith[a-z]*)\b|मीठ[ाीेो]|मिठा|मिठाई",
        "tangy": r"\b(?:tangy|sour|khatta|khatti|khatte)\b|खट्ट[ाीे]",
        "light": r"\b(?:light (?:meal|food|something)|something light|halka|halke|halkee)\b|हल्क[ाीे]",
        "refreshing": r"\b(?:refreshing|tazgi|taaza)\b|ताज़ा|ताजा|ताज़गी",
    }

    def positive(pattern):
        for match in re.finditer(pattern, text, re.I):
            before, after = text[: match.start()], text[match.end() :]
            if not re.search(
                r"\b(?:not|no|avoid|without)\s+$", before
            ) and not re.match(r"\s+(?:nahi|nahin)\b|\s+नहीं", after):
                return True
        return False

    detected = next((key for key, pattern in cues.items() if positive(pattern)), None)
    follow = bool(
        re.fullmatch(
            r"(?:more|another|other|same|cheaper|less)(?: (?:options?|ones?|please|suggestions?))*",
            clean(turn.original),
        )
        or filter_only(clean(turn.original))
    )
    extracted = plan.taste
    plan.taste = (
        detected
        or (prior.taste if follow else None)
        or (extracted if extracted != prior.taste else None)
    )
    if not detected and re.search(
        r"\b(?:not|no|avoid|without)\s+(?:sweet|sour|tangy|refreshing)\b", text
    ):
        plan.taste = None
        detected = None
    spicy = bool(re.search(r"\b(?:spicy|teekha|tikha|teekhi|tikhi)\b|तीख[ाीे]", text))
    named_dish = (
        plan.dish
        and clean(plan.dish)
        not in {
            "sweet",
            "sweets",
            "dessert",
            "desserts",
            "sweet food",
            "something sweet",
            "spicy",
            "light",
            "tangy",
            "refreshing",
            "meetha",
        }
        and named_in_text(plan.dish, text)
    )
    if named_dish:
        # A named dish may contain a taste word without being a category request.
        plan.taste = None
        detected = None
    if detected or plan.taste or (spicy and plan.min_spice):
        # A model can incorrectly turn a general craving into a specific dish.
        if plan.dish and not named_dish:
            plan.dish = None
        if plan.cuisine and plan.cuisine.casefold() == "desserts":
            plan.cuisine = None


def exclusion_only(text):
    """A complete standalone restriction can tighten search, never change a cart."""
    phrase = clean(text)
    if re.fullmatch(
        r"(?:मू[ंँ]ग ?फली|दूध|अंडा) (?:बिल्कुल |बिलकुल )?नहीं (?:होना |होनी )?चाहिए|(?:no|avoid|exclude) (?:eggs?|peanuts?|gluten|dairy|milk|soy|shellfish)(?: please)?",
        phrase,
    ):
        return signals(text)[4]
    return set()


def past_selection(text):
    return re.fullmatch(
        r"(?:i )?(?:ordered|added|selected) (?:the )?(?:first|second|1st|2nd) (?:one|option|item)",
        clean(text),
    )


def cart_phrase(text):
    """Only literal complete commands can skip translation and extraction."""
    phrase = clean(text)
    if re.fullmatch(
        r"(?:please )?(?:add|order) (?:the )?(?:first|second|1st|2nd) (?:one|option|item)(?: please)?",
        phrase,
    ):
        return "select"
    if phrase in {"make it two", "make it 2"}:
        return "two"
    if phrase in {
        "नहीं बस एक ही चाहिए",
        "नहीं बस 1 ही चाहिए",
        "nahi bas ek hi chahiye",
        "बस एक ही चाहिए",
    }:
        return "one"
    if phrase in {"एक और ऐड करो", "1 और add करो", "1 और ऐड करो", "एक और add करो"}:
        return "increment"
    if phrase in {
        "दूसरा वाला ऐड कर दो",
        "दूसरा वाला add कर दो",
        "पहला वाला ऐड कर दो",
        "पहला वाला add कर दो",
    }:
        return "select"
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
    if re.search(r"\b(second|2nd|dusra|doosra)\b|दूसर", text, re.I):
        return 1
    if re.search(r"\b(first|1st|that one|pehla)\b|पहल", text, re.I):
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
        # Normalize script, fused words and ASR plurals without inventing a
        # replacement for a more specific dish (e.g. onion dosa).
        aliases = {
            "डोसा": "Dosa",
            "dosa": "Dosa",
            "dosas": "Dosa",
            "मसालाडोसा": "Masala Dosa",
            "masaladosa": "Masala Dosa",
            "masaladosas": "Masala Dosa",
            "मैसूरमसालाडोसा": "Mysore Masala Dosa",
            "mysoremasaladosa": "Mysore Masala Dosa",
            "mysoremasaladosas": "Mysore Masala Dosa",
        }
        compact = re.sub(r"[ -]", "", (p.dish or "").casefold())
        if compact in aliases:
            p.dish = aliases[compact]
        if re.fullmatch(r"(?:भाई )?(?:मुझे )?डोसा दिखाओ", clean(text)):
            p.dish = "Dosa"
        if re.fullmatch(r"order (?:[1-9]|six) mysore masala ?dosas?", clean(text)):
            p.dish = "Mysore Masala Dosa"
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
        "miss_dish": (
            "The requested dish is unavailable under these limits. Other dishes that fit: {names}.",
            "In limits mein yeh dish nahi mili. Yeh options fit hain: {names}.",
            "इन शर्तों पर यह व्यंजन नहीं मिला। ये विकल्प उपलब्ध हैं: {names}।",
        ),
        "miss_spice": (
            "The spice level rules out available matches. To change it, say “any spice level is fine”.",
            "Spice level ki wajah se match nahi mila. Badalne ke liye “any spice level is fine” bol sakte hain.",
            "तीखेपन की सीमा के कारण मेल नहीं मिला। इसे हटाने के लिए “any spice level is fine” लिखें।",
        ),
        "miss_cuisine": (
            "I couldn’t find {cuisine} food in {city} matching your filters ({diet}). Would you like to see these alternatives from other cuisines? {names}",
            "{city} mein aapke filters ({diet}) ke saath {cuisine} nahi mila. Doosri cuisines se ye options dikhaun? {names}",
            "{city} में आपकी शर्तों ({diet}) के हिसाब से {cuisine} खाना नहीं मिला। क्या मैं दूसरे व्यंजनों के ये विकल्प दिखाऊँ? {names}",
        ),
        "miss_restaurant": (
            "The requested restaurant rules out available matches. You could try another restaurant.",
            "Is restaurant mein match nahi mila. Koi aur restaurant try karein?",
            "इस रेस्तरां में मेल नहीं मिला। कोई और रेस्तरां आज़माएँ?",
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
