"""Editable trial schedule, snapshotted at season creation."""
from copy import deepcopy
import json
from math import isfinite
from pathlib import Path

DEFAULT_TRIALS = Path(__file__).resolve().parent.parent / 'competitions' / 'trials.json'


def load_trials(path=DEFAULT_TRIALS):
    courses = json.loads(Path(path).read_text(encoding='utf-8'))
    if not isinstance(courses,list) or not courses:
        raise ValueError('Uttaksprogrammet må inneholde minst ett løp.')
    for course in courses:
        if not isinstance(course.get('name'),str) or not course['name'].strip():
            raise ValueError('Hvert uttaksløp trenger et navn.')
        if course.get('terrain') not in ('sprint','middle','long','night'):
            raise ValueError('Ukjent løpstype i uttaksprogrammet.')
        for key in ('minutes','km'):
            value = course.get(key)
            if isinstance(value,bool) or not isinstance(value,(int,float)) or not isfinite(value) or value <= 0:
                raise ValueError(f'{key} må være et positivt tall.')
    return courses


def trial_schedule(season):
    if 'trial_courses' in season:
        return season['trial_courses']
    # Existing seasons retain their original three-race schedule.
    return [{'name':f'Uttaksløp {i}','terrain':t,'minutes':m,'km':km}
            for i,(t,m,km) in enumerate([('sprint',18,3),('middle',35,5),('long',55,9)],1)]


def trial_results_by_category(race, runners):
    from .racing import ranked
    categories = {r['id']:r['category'] for r in runners}
    groups = {}
    for row in race['results']:
        groups.setdefault(categories[row['id']],[]).append(deepcopy(row))
    return {category:ranked(rows) for category,rows in groups.items()}
