import re
from hashlib import sha256
from app.domain.errors import BusinessError
from app.domain.policy import PRIORITY_CODE

def sheet_code(code):
    # Historical worksheet aliases may merge; source codes resembling the priority code never reroute.
    match = re.fullmatch(r'Error(?:\s+Code)?\s+(\d+)', code, re.I)
    if match and match[1].lstrip("0") != PRIORITY_CODE.lstrip("0"):
        return str(int(match[1])).zfill(2)
    return code


def sheet_names(codes, mapping=None):
    result, used = {}, set()
    for code in sorted(codes):
        raw = (mapping or {}).get(code, 'Error ' + code)
        name = re.sub(r'[\x00-\x1f\\/*?:\[\]]', '_', raw).strip().strip("'")[:31] or 'Error'
        if name.casefold() in used:
            suffix = '_' + sha256(code.encode()).hexdigest()[:8]
            name = name[:31-len(suffix)] + suffix
        if name.casefold() in used:
            raise BusinessError('sheet_name_conflict')
        used.add(name.casefold())
        result[code] = name
    return result


