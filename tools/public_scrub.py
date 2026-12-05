"""What never ships in a public extract (screener/owners*.js, screener/dossiers*.js): email addresses, phone numbers, local
file paths and the name of the licensed target list. The builders pass every record through scrub() before json.dumps.
People stay by name and role; a contact whose "name" is only a phone or an email is dropped; a source label that pointed at
a path on this Mac becomes "a local research file"."""
import re

EMAIL_RE = re.compile(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}')
PHONE_RE = re.compile(r'(?<!\d)(?:\+?1[\s.-]?)?\(?\d{3}\)?[\s.-]\d{3}[\s.-]\d{4}(?!\d)(?:\s*(?:x|xt|ext\.?|extension)\s*\.?\s*\d{1,5})?', re.I)
PATH_RE = re.compile(r'/(?:Users|private/tmp|tmp|var/folders|home)(?:/[^\s"\')\],;]*)?(?![A-Za-z0-9_-])')   # a bare /Users at the end of a cut-off label counts too
TARGETS_RE = re.compile(r'costar[_ ]?targets(?:\.csv)?', re.I)
TIDY_RE = re.compile(r'\s*[-·,;]\s*(?=[-·,;]|$)|\(\s*\)|\s{2,}')


def scrub_text(s):
    t = EMAIL_RE.sub('(email withheld)', s)
    t = PHONE_RE.sub('(phone withheld)', t)
    t = PATH_RE.sub('a local research file', t)
    t = TARGETS_RE.sub('the batch target list', t)
    if t != s:
        t = TIDY_RE.sub(lambda m: ' ' if m.group(0).isspace() else '', t).strip(' -·,;')
    return t


def scrub(obj):
    """Deep copy with every string cleaned. A dict whose 'name' is emptied by the clean is dropped from its list."""
    if isinstance(obj, str):
        return scrub_text(obj)
    if isinstance(obj, list):
        out = []
        for v in obj:
            w = scrub(v)
            if isinstance(v, dict) and isinstance(v.get('name'), str) and v['name'].strip() and (EMAIL_RE.fullmatch(v['name'].strip()) or PHONE_RE.fullmatch(v['name'].strip())):
                continue
            out.append(w)
        return out
    if isinstance(obj, dict):
        return {(scrub_text(k) if isinstance(k, str) else k): scrub(v) for k, v in obj.items()}
    return obj
