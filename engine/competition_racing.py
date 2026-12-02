"""Profile-based individual performance and bounded pack interaction.

All times are integer seconds. Every variant uses minutes*60 as its common
reference time. Fork variants change contact opportunities, never course length.
"""
from .models import Runner
from .randomization import rng
from .competition_dynamics import day_adjustment


def skill_weights(leg, simulation):
    terrain = simulation['terrain_profiles'][leg['terrain_profile']]
    weights = dict(simulation['skill_profiles'][leg['profile']])
    # Terrain changes skill relevance, not the common reference time.
    modifiers = {'running': 1 + .5*terrain['runnability'] + .3*terrain['physical'],
                 'technique': 1 + .6*terrain['technical'] + .3*terrain['coastal'],
                 'stability': 1 + .5*(1-terrain['visibility']),
                 'long': 1 + .5*terrain['physical'], 'night': 1 + .6*terrain['night']}
    weights = {key: value * modifiers.get(key, 1) for key, value in weights.items()}
    total = sum(weights.values())
    return {key: value/total for key, value in weights.items()}


def profile_performance(runner, leg, simulation, seed, event_key):
    r = Runner(**runner)
    terrain = simulation['terrain_profiles'][leg['terrain_profile']]
    weights = skill_weights(leg, simulation)
    ability = sum(getattr(r, key)*value for key, value in weights.items())
    ability += r.form + (r.confidence-50)*.02 - r.fatigue*.04
    reference = round(leg['minutes']*60)
    def clean_time(value):
        return max(1, round(reference * max(simulation['min_time_factor'], 1+(simulation['reference_ability']-value)*simulation['ability_factor'])))
    expected = clean_time(ability)
    g = rng(seed, event_key, r.id)
    dynamics = simulation.get('dynamics')
    ability += day_adjustment(r, g, dynamics)
    ability += g.gauss((r.pressure-70)*weights.get('pressure', 0)*.25,
                       (100-r.pressure)*weights.get('pressure', 0)*.2)
    risk = simulation['major_error_base'] + simulation['major_error_scale']*(1-r.technique/100)*(.5+terrain['error_risk']+terrain['night']*.25+(1-terrain['visibility'])*.2)
    risk = max(0, min(.65, risk*(dynamics['mistake_risk_multiplier'] if dynamics else 1)))
    mistakes = int(g.random() < risk)
    loss = round(mistakes*g.uniform(simulation['loss_min_seconds'], simulation['loss_max_seconds'])*(1.3-r.stability/200)*(1+terrain['technical']*.3+terrain['night']*.2))
    if dynamics:
        loss = round(loss*dynamics['mistake_loss_multiplier'])
    clean = clean_time(ability)
    return {'id':r.id, 'name':r.name, 'seconds':clean+loss, 'clean_seconds':clean,
            'mistakes':mistakes, 'loss':loss, 'expected_seconds':expected,
            'reference_seconds':reference, 'variant':g.randrange(simulation['fork_variants']) if leg['forked'] else 0,
            'pack_size':1, 'following_gain':0}


def apply_pack_effects(rows, starts, simulation):
    """Same-start, same-variant runners may follow similarly paced peers.

    Benefit = min(max fraction of clean time, strength * time to fastest peer).
    Only clean running benefits; mistakes and their losses are never erased.
    Read from immutable raw times to avoid iteration-order effects.
    """
    raw = {row['team']: row['clean_seconds'] for row in rows}
    for row in rows:
        peers = [other for other in rows if other['variant'] == row['variant']
                 and abs(starts[other['team']]-starts[row['team']]) <= simulation['pack_window_seconds']
                 and abs(raw[other['team']]-raw[row['team']]) <= simulation['pack_pace_window_seconds']]
        row['pack_size'] = len(peers)
        if len(peers) > 1:
            gain = round(min(raw[row['team']]*simulation['pack_max_fraction'],
                             (raw[row['team']]-min(raw[p['team']] for p in peers))*simulation['pack_strength']))
            row['following_gain'] = gain
            row['seconds'] -= gain
