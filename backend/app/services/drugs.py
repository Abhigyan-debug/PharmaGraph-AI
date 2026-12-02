import re
import unicodedata

from sqlalchemy import text

SEARCH_LIMIT = 20
TYPO_THRESHOLD = 0.4

# Names that start with the query or look like it (`%`, trigram similarity of at least 0.3), found
# through the trigram index on drug_terms, then ranked per drug: own name starting with the query
# first, then any name starting with it, then the closest. `matched`: the synonym that found the
# drug when its own name didn't.
SEARCH_SQL = text("""
    WITH hits AS (
        SELECT drug_id, term, is_name, key LIKE :prefix AS prefix, similarity(key, :q) AS score
        FROM drug_terms
        WHERE key LIKE :prefix OR key % :q
    )
    SELECT d.drug_id, d.name, d.description,
           CASE WHEN bool_or(h.is_name AND h.prefix)
                     OR (NOT bool_or(NOT h.is_name AND h.prefix)
                         AND COALESCE(max(h.score) FILTER (WHERE h.is_name), 0)
                             >= COALESCE(max(h.score) FILTER (WHERE NOT h.is_name), 0))
                THEN NULL
                ELSE (array_agg(h.term ORDER BY h.prefix DESC, h.score DESC) FILTER (WHERE NOT h.is_name))[1]
           END AS matched
    FROM hits h
    JOIN drugs d ON d.drug_id = h.drug_id
    GROUP BY d.drug_id
    HAVING bool_or(h.prefix) OR max(h.score) > :threshold
    ORDER BY bool_or(h.is_name AND h.prefix) DESC, bool_or(h.prefix) DESC, max(h.score) DESC, d.name
    LIMIT :limit
""")


# For text read from a prescription photo: the closest drug names or synonyms to each word. Every
# drug tied for the best score is kept, so a combination brand ("Percocet") finds each ingredient.
# Short words must match almost exactly ("after" is 0.62 from a brand "Aftera"); longer ones may
# carry an OCR slip ("Metformn" is 0.58 from "metformin").
MATCH_SQL = text("""
    SELECT word, drug_id, name, description, term, is_name
    FROM (
        SELECT w.word, d.drug_id, d.name, d.description, t.term, t.is_name, similarity(t.key, w.word) AS score,
               rank() OVER (PARTITION BY w.word ORDER BY similarity(t.key, w.word) DESC) AS place
        FROM unnest(CAST(:words AS text[])) AS w(word)
        JOIN drug_terms t ON t.key % w.word
        JOIN drugs d ON d.drug_id = t.drug_id
    ) ranked
    WHERE place = 1 AND score >= CASE WHEN length(word) <= 6 THEN 0.8 ELSE 0.5 END
    ORDER BY name
""")
MAX_WORDS = 80
# Words every prescription has; some are also junk synonyms in the source data ("empty").
PRESCRIPTION_WORDS = {
    "after", "before", "with", "empty", "stomach", "food", "meal", "meals", "breakfast", "lunch", "dinner",
    "morning", "evening", "night", "bedtime", "daily", "once", "twice", "thrice", "times", "days", "weeks",
    "week", "month", "months", "tablet", "tablets", "capsule", "capsules", "syrup", "injection", "drops",
    "cream", "ointment", "take", "apply", "dose", "units", "review", "patient", "doctor", "date", "name",
    "address", "signature", "hospital", "clinic", "male", "female", "years", "advice", "follow",
}


def match_text(db, text_in):
    words = []
    for word in re.findall(r"[a-z][a-z-]{3,}", normalize(text_in)):
        if word not in PRESCRIPTION_WORDS and word not in words:
            words.append(word)
    if not words:
        return []
    found = {}
    use_trigram_index(db)
    for r in db.execute(MATCH_SQL, {"words": words[:MAX_WORDS]}):
        if r.drug_id not in found:  # the first word that found a drug is the one shown
            found[r.drug_id] = {"id": r.drug_id, "name": r.name, "summary": first_sentence(r.description),
                                "matched": None if r.is_name else r.term, "read_as": r.word}
    order = {w: i for i, w in enumerate(words)}
    return sorted(found.values(), key=lambda d: order[d["read_as"]])  # in the order they appear on the page


def normalize(q):
    return " ".join(unicodedata.normalize("NFKC", q).split()).lower()


def use_trigram_index(db):
    # The planner counts the trigram test as nearly free, so it reads all 25,679 names one by one
    # (46–200 ms) instead of using ix_drug_terms_key_trgm (4–18 ms). SET LOCAL ends with this
    # request's transaction. Raising similarity_op's COST would fix the estimate, but only the
    # extension's owner (postgres) may do that.
    db.execute(text("SET LOCAL enable_seqscan = off"))


def search_drugs(db, q):
    q = normalize(q)
    prefix = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    use_trigram_index(db)
    rows = db.execute(SEARCH_SQL, {"q": q, "prefix": prefix,
                                   "threshold": TYPO_THRESHOLD, "limit": SEARCH_LIMIT})
    return [{"id": r.drug_id, "name": r.name, "summary": first_sentence(r.description), "matched": r.matched}
            for r in rows]


def first_sentence(text):
    if not text:
        return None
    # Split at the first ". " followed by a capital letter, so "e.g." or "4.5 mg" doesn't cut it short.
    match = re.search(r"^(.+?\.)\s+(?=[A-Z])", text)
    return match.group(1) if match else text
