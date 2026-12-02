from .models import Runner
from .randomization import rng
from .trials import trial_schedule
from .incidents import pending_incident, draw_incident

def performance(runner, course, seed, event):
    """Seconds = common course time × ability factor + navigation loss.

    Ability = 45% running + 35% technique + 20% terrain skill.
    Reference ability 75; each ability point changes clean time by 0.6%.
    Season form, confidence and fatigue adjust ability. Day variation has
    standard deviation 0.8–3.3 points depending on stability. A major error has probability 4–24%,
    depending on technique; its loss is 20–140 seconds, scaled by stability.
    """
    r = Runner(**runner)
    g = rng(seed, event, r.id)
    ability = .45*r.running + .35*r.technique + .20*getattr(r, course['terrain'])
    ability += r.form + (r.confidence-50)*.02 - r.fatigue*.04
    ability += g.gauss(0, .8 + (100-r.stability)*.05)
    mistakes = int(g.random() < .04 + (100-r.technique)*.002)
    loss = round(mistakes*g.uniform(20, 140)*(1.3-r.stability/200))
    seconds = max(1, round(course['minutes']*60*max(.55, 1+(75-ability)*.006)) + loss)
    return {'id': r.id, 'name': r.name, 'seconds': seconds, 'mistakes': mistakes, 'loss': loss}



def trial_performance(runner, course, seed, event):
    """Trial only: independent 3% chance to save 120 seconds (minimum 1 s).

    A separate local RNG preserves the underlying performance draw and makes
    following reproducible per season seed, trial and runner.
    """
    result = performance(runner, course, seed, event)
    following = rng(seed, event, runner['id'], 'following').random() < .03
    result['following_bonus'] = min(120, result['seconds'] - 1) if following else 0
    result['seconds'] -= result['following_bonus']
    return result


def ranked(rows, key='seconds'):
    rows = sorted(rows, key=lambda row: (row[key], row.get('id', row.get('team', ''))))
    for row in rows:
        row['rank'] = 1 + sum(other[key] < row[key] for other in rows)
        row['behind'] = row[key] - rows[0][key]
    return rows


def simulate_trial(season):
    if pending_incident(season):
        raise ValueError('Svar på hendelsen før neste uttaksløp.')
    index = len(season['races'])
    schedule = trial_schedule(season)
    if index >= len(schedule):
        raise ValueError('Alle uttaksløp er gjennomført.')
    course = dict(schedule[index], round=index+1)
    course['results'] = ranked([trial_performance(r, course, season['seed'], f'trial-{index}') for r in season['runners'] if r['active'] and r['club'] == 'NTNUI'])
    if not course['results']:
        raise ValueError('Ingen aktive NTNUI-løpere.')
    season['races'].append(course)
    draw_incident(season)
    return course
